"""Core in one process: pipeline, worker, job services, shutdown (T-14, T-30, T-49, T-53;
K-101…K-107). Startup, lock and crash tests with separate processes: test_core_process.py."""

import logging
import threading
from collections.abc import Callable, Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.exc import OperationalError

from prooftrail.core import service as service_module
from prooftrail.core.errors import (
    JobFailedError,
    JobNotFinishedError,
    QueueFullError,
    ServiceErrorCode,
    ShuttingDownError,
)
from prooftrail.core.service import JobService
from prooftrail.domain import ComponentEvidence, FileErrorCode, FileFormat, JobErrorCode, JobStatus
from prooftrail.ingest import FileRejectedError
from prooftrail.persistence import Database, JobRecord
from prooftrail.persistence.models import AnalysisJobEventRow, AnalysisJobRow, EventRow
from prooftrail.plugins.manager import load_plugins
from prooftrail.risk import engine as risk_engine
from tests.integration.blocking_plugin import GATE_ENV, release, started_count
from tests.integration.core_support import (
    BLOCKING,
    GUIDE,
    RAISES,
    REAL_PLUGINS,
    copy_upload,
    count,
    dense_csv,
    result_rows_of,
    settings_for,
    wait_until,
)
from tests.unit.fake_plugins import SECRET

FINISHED = (JobStatus.COMPLETED, JobStatus.FAILED)


class Core:
    """A JobService on a temporary database, as startup will build it (commit 2)."""

    def __init__(self, data: Path, plugins: tuple[str, ...], max_queued_jobs: int = 10) -> None:
        self.settings = settings_for(
            data / "prooftrail.db", plugins, max_queued_jobs=max_queued_jobs
        )
        self.temp_dir = data / "tmp"
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.db = Database(self.settings.database.path)
        self.db.create_schema()
        self.service = JobService(
            self.settings, load_plugins(self.settings.plugins.enabled), self.db, self.temp_dir
        )
        self.closed = False

    def submit(self, source: Path = GUIDE) -> tuple[str, Path]:
        path = copy_upload(source, self.service.new_upload_path())
        fmt = FileFormat(source.suffix.lstrip("."))
        return self.service.create_job(path, source.name, fmt), path

    def wait(self, job_id: str, statuses: tuple[JobStatus, ...] = FINISHED) -> JobRecord:
        wait_until(lambda: self.service.job_status(job_id).status in statuses, what=job_id)
        return self.service.job_status(job_id)

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.service.shutdown()
            self.db.close()


@pytest.fixture
def make_core(tmp_path: Path) -> Iterator[Callable[..., Core]]:
    cores: list[Core] = []

    def make(plugins: tuple[str, ...] = REAL_PLUGINS, **kw: Any) -> Core:
        core = Core(tmp_path / "data", plugins, **kw)
        cores.append(core)
        return core

    yield make
    for core in cores:
        core.close()


@pytest.fixture
def gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    folder = tmp_path / "gate"
    folder.mkdir()
    monkeypatch.setenv(GATE_ENV, str(folder))
    yield folder
    release(folder)  # never leave a worker waiting


@pytest.fixture
def logs(caplog: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    caplog.set_level(logging.INFO, logger="prooftrail")
    return caplog


def events_in(logs: pytest.LogCaptureFixture, job_id: str) -> list[str]:
    return [r.getMessage().split()[0] for r in logs.records if f"job_id={job_id}" in r.getMessage()]


def operational_error() -> OperationalError:
    return OperationalError("UPDATE ...", None, Exception("database or disk is full"))


# --- the pipeline ---------------------------------------------------------------------------


def test_job_runs_to_completed(
    make_core: Callable[..., Core], logs: pytest.LogCaptureFixture
) -> None:
    core = make_core()
    job_id, upload = core.submit()
    record = core.wait(job_id)
    assert record.status is JobStatus.COMPLETED and record.error_code is None
    assert record.rule_set_version and record.config_hash == core.settings.config_hash
    # Deleted at the end of the job (K-16), just after the final status is written.
    wait_until(lambda: not upload.exists(), what="upload deleted")
    stored = core.db.load_analysis(job_id)
    assert [r.score for r in stored.risk.incidents] == [Decimal("80.50")]
    assert core.db.get_batch(record.batch_id or 0).counters.new_events == 5
    assert events_in(logs, job_id) == ["job_queued", "job_started", "job_completed"]


def test_t49_plugin_error_keeps_events_then_reupload_completes(
    make_core: Callable[..., Core], logs: pytest.LogCaptureFixture
) -> None:
    """T-49: failed + PLUGIN_ERROR; events and links kept, no results; re-upload is a new job."""
    failing = make_core((*REAL_PLUGINS, RAISES))
    first, _ = failing.submit()
    record = failing.wait(first)
    assert record.status is JobStatus.FAILED
    assert record.error_code == JobErrorCode.PLUGIN_ERROR
    assert record.error_detail == "Raises 1.0.0: ValueError"  # name, version, class (K-82)
    assert count(failing.db, EventRow) == 5
    assert count(failing.db, AnalysisJobEventRow, job_id=first) == 5
    assert result_rows_of(failing.db, first) == 0
    failing.close()

    healthy = make_core()
    second, _ = healthy.submit()
    record = healthy.wait(second)
    assert second != first and record.status is JobStatus.COMPLETED
    counters = healthy.db.get_batch(record.batch_id or 0).counters
    assert (counters.new_events, counters.reused_events) == (0, 5)
    assert [r.score for r in healthy.db.load_analysis(second).risk.incidents] == [Decimal("80.50")]
    assert count(healthy.db, EventRow) == 5  # not duplicated
    assert SECRET not in logs.text  # the plugin's message holds event data (K-18)


@pytest.mark.parametrize("method", ["start_job", "stored_hashes", "save_import", "save_results"])
def test_t14_database_error_fails_the_job(
    make_core: Callable[..., Core],
    monkeypatch: pytest.MonkeyPatch,
    logs: pytest.LogCaptureFixture,
    method: str,
) -> None:
    """T-14 (database part): never reported as success; no results for the job (K-36)."""
    core = make_core()

    def broken(*args: object, **kwargs: object) -> None:
        raise operational_error()

    monkeypatch.setattr(core.db, method, broken)
    job_id, upload = core.submit()
    record = core.wait(job_id)
    assert record.status is JobStatus.FAILED
    assert (record.error_code, record.error_detail) == ("DATABASE_ERROR", "OperationalError")
    assert result_rows_of(core.db, job_id) == 0
    wait_until(lambda: not upload.exists(), what="upload deleted")
    assert "disk is full" not in logs.text and "UPDATE" not in logs.text


def fake_component(kind: str) -> Callable[..., ComponentEvidence]:
    def component(findings: list[Any], index: object) -> ComponentEvidence:
        if kind == "outside":
            return ComponentEvidence(Decimal(1), ("NOT-IN-THIS-ANALYSIS",), ())
        own = findings[0].contributing_event_ids[0]
        return ComponentEvidence(Decimal(1), (own,), (own,))

    return component


@pytest.mark.parametrize(("target", "kind"), [("_s", "outside"), ("_q", "both_roles")])
def test_t53_risk_evidence_violation_is_internal_error(
    make_core: Callable[..., Core],
    monkeypatch: pytest.MonkeyPatch,
    logs: pytest.LogCaptureFixture,
    target: str,
    kind: str,
) -> None:
    """T-53: an outside event, or one event in both roles of a component -> INTERNAL_ERROR."""
    monkeypatch.setattr(risk_engine, target, fake_component(kind))
    core = make_core()
    job_id, _ = core.submit()
    record = core.wait(job_id)
    assert record.status is JobStatus.FAILED
    assert (record.error_code, record.error_detail) == ("INTERNAL_ERROR", "RiskEvidenceError")
    assert result_rows_of(core.db, job_id) == 0
    failed = next(r.getMessage() for r in logs.records if r.getMessage().startswith("job_failed"))
    # K-105: class and code position; no message, no event id, no variable value.
    assert "error_class=RiskEvidenceError" in failed
    assert "location=prooftrail/risk/engine.py:" in failed and failed.endswith(":validate_evidence")
    assert "NOT-IN-THIS-ANALYSIS" not in logs.text and "outside" not in logs.text


def test_rejected_file_creates_no_job(make_core: Callable[..., Core]) -> None:
    core = make_core()
    path = core.service.new_upload_path()
    path.write_bytes(b"")
    with pytest.raises(FileRejectedError) as excinfo:
        core.service.create_job(path, "empty.csv", FileFormat.CSV)
    assert excinfo.value.code is FileErrorCode.EMPTY_FILE
    assert not path.exists() and count(core.db, AnalysisJobRow) == 0


# --- T-30: the API writes and reads while a job runs ------------------------------------------


def test_t30_writes_and_reads_while_a_job_runs(
    make_core: Callable[..., Core], tmp_path: Path
) -> None:
    """T-30 (database part): new job records and status reads during transaction 1 and the
    analysis of a large job; no 'database is locked', and the first job completes (K-47)."""
    core = make_core()
    big = dense_csv(tmp_path / "dense.csv", 15_000)
    first, _ = core.submit(big)
    created: list[str] = []
    reads_while_running = 0
    while core.service.job_status(first).status not in FINISHED:
        status = core.service.job_status(first).status
        core.service.list_jobs()
        if status is JobStatus.RUNNING:
            reads_while_running += 1
            if len(created) < 5:
                created.append(core.submit()[0])
    assert core.wait(first).status is JobStatus.COMPLETED
    assert reads_while_running > 0 and created
    for job_id in created:
        assert core.wait(job_id).status is JobStatus.COMPLETED


# --- queue limit and shutdown refusals (K-102, K-103) -----------------------------------------


def test_queue_limit_refuses_with_queue_full(make_core: Callable[..., Core], gate: Path) -> None:
    core = make_core((*REAL_PLUGINS, BLOCKING), max_queued_jobs=2)
    running, _ = core.submit()
    wait_until(lambda: started_count(gate) == 1, what="first job in the plugin")
    queued = [core.submit()[0] for _ in range(2)]
    path = copy_upload(GUIDE, core.service.new_upload_path())
    with pytest.raises(QueueFullError) as excinfo:
        core.service.create_job(path, "x.csv", FileFormat.CSV)
    assert excinfo.value.code is ServiceErrorCode.QUEUE_FULL
    assert not path.exists() and count(core.db, AnalysisJobRow) == 3
    with pytest.raises(QueueFullError):
        core.service.check_accepting()
    release(gate)
    for job_id in (running, *queued):
        assert core.wait(job_id).status is JobStatus.COMPLETED
    core.service.check_accepting()  # room again


def test_no_new_job_after_shutdown_started(make_core: Callable[..., Core]) -> None:
    core = make_core()
    core.close()
    path = copy_upload(GUIDE, core.service.new_upload_path())
    with pytest.raises(ShuttingDownError) as excinfo:
        core.service.create_job(path, "x.csv", FileFormat.CSV)
    assert excinfo.value.code is ServiceErrorCode.SHUTTING_DOWN
    assert not path.exists()
    with pytest.raises(ShuttingDownError):
        core.service.check_accepting()


def test_record_not_handed_to_worker_does_not_stay_queued(
    make_core: Callable[..., Core], monkeypatch: pytest.MonkeyPatch
) -> None:
    core = make_core()

    def refuse(*args: object, **kwargs: object) -> None:
        raise RuntimeError("cannot schedule")

    monkeypatch.setattr(core.service._executor, "submit", refuse)
    path = copy_upload(GUIDE, core.service.new_upload_path())
    with pytest.raises(RuntimeError):
        core.service.create_job(path, "x.csv", FileFormat.CSV)
    (record,) = core.service.list_jobs()
    assert record.status is JobStatus.FAILED
    assert (record.error_code, record.error_detail) == ("INTERNAL_ERROR", "RuntimeError")
    assert not path.exists()


# --- graceful shutdown (K-101) ----------------------------------------------------------------


def test_graceful_shutdown_closes_queued_now_and_running_at_next_step(
    make_core: Callable[..., Core], gate: Path
) -> None:
    core = make_core((*REAL_PLUGINS, BLOCKING))
    running, running_upload = core.submit()
    wait_until(lambda: started_count(gate) == 1, what="first job in the plugin")
    queued, queued_upload = core.submit()
    stopper = threading.Thread(target=core.close)
    stopper.start()
    # The queued job is closed at once; the running one is still in its step.
    assert core.wait(queued).error_code == JobErrorCode.INTERRUPTED
    wait_until(lambda: not queued_upload.exists(), what="queued upload deleted")
    assert core.service.job_status(running).status is JobStatus.RUNNING
    release(gate)
    stopper.join(timeout=30)
    assert not stopper.is_alive()
    record = core.db.get_job(running)
    assert (record.status, record.error_code) == (JobStatus.FAILED, JobErrorCode.INTERRUPTED)
    assert not running_upload.exists()
    assert result_rows_of(core.db, running) == 0
    assert started_count(gate) == 1  # the queued job never reached the plugins


def test_worker_leaves_a_job_closed_by_shutdown_alone(
    make_core: Callable[..., Core],
    monkeypatch: pytest.MonkeyPatch,
    logs: pytest.LogCaptureFixture,
) -> None:
    """The race of K-101: the worker has taken the job, shutdown closes it as queued before the
    worker starts it. The worker exits quietly, deletes the upload, overwrites nothing."""
    core = make_core()
    at_start, may_start, interrupted = threading.Event(), threading.Event(), threading.Event()
    real_start, real_interrupt = core.db.start_job, core.db.interrupt_queued
    fail_calls: list[str] = []

    def paused_start(*args: Any, **kwargs: Any) -> None:
        at_start.set()
        assert may_start.wait(30)
        real_start(*args, **kwargs)

    def interrupt(*args: Any, **kwargs: Any) -> tuple[str, ...]:
        closed = real_interrupt(*args, **kwargs)
        interrupted.set()
        return closed

    monkeypatch.setattr(core.db, "start_job", paused_start)
    monkeypatch.setattr(core.db, "interrupt_queued", interrupt)
    monkeypatch.setattr(core.db, "fail_job", lambda *a, **k: fail_calls.append("x"))
    job_id, upload = core.submit()
    assert at_start.wait(30)  # the worker holds the job, the record is still queued
    stopper = threading.Thread(target=core.close)
    stopper.start()
    assert interrupted.wait(30)
    closed_by_shutdown = core.db.get_job(job_id)
    assert closed_by_shutdown.error_code == JobErrorCode.INTERRUPTED
    may_start.set()
    stopper.join(timeout=30)
    assert not stopper.is_alive()
    assert core.db.get_job(job_id) == closed_by_shutdown  # nothing overwritten
    assert fail_calls == [] and not upload.exists()
    assert events_in(logs, job_id) == ["job_queued", "job_skipped"]


# --- a failure that cannot be written (K-104) -------------------------------------------------


def test_unrecorded_failure_is_shown_by_every_reader(
    make_core: Callable[..., Core],
    monkeypatch: pytest.MonkeyPatch,
    logs: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(service_module, "FAIL_RETRY_DELAY_SECONDS", 0.0)
    core = make_core((*REAL_PLUGINS, RAISES))
    attempts: list[str] = []

    def disk_full(job_id: str, *args: object, **kwargs: object) -> None:
        attempts.append(job_id)
        raise operational_error()

    monkeypatch.setattr(core.db, "fail_job", disk_full)
    job_id, upload = core.submit()
    wait_until(lambda: len(attempts) == 2, what="two write attempts")
    wait_until(lambda: not upload.exists(), what="upload deleted")
    assert core.db.get_job(job_id).status is JobStatus.RUNNING  # the database never heard
    shown = core.service.job_status(job_id)
    assert (shown.status, shown.error_code) == (JobStatus.FAILED, JobErrorCode.DATABASE_ERROR)
    assert shown.error_detail and "PLUGIN_ERROR" in shown.error_detail
    assert core.service.list_jobs() == (shown,)
    with pytest.raises(JobFailedError) as excinfo:
        core.service.require_completed(job_id)
    assert excinfo.value.error_code == JobErrorCode.DATABASE_ERROR
    critical = [r for r in logs.records if r.levelno == logging.CRITICAL]
    assert [r.getMessage() for r in critical] == [
        f"job_failure_not_recorded job_id={job_id} error_code=PLUGIN_ERROR "
        "write_error_class=OperationalError"
    ]
    # The worker goes on with the next job.
    monkeypatch.setattr(core.db, "fail_job", Database.fail_job.__get__(core.db))
    second, _ = core.submit()
    assert core.wait(second).error_code == JobErrorCode.PLUGIN_ERROR


def test_failure_write_succeeds_on_retry(
    make_core: Callable[..., Core], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service_module, "FAIL_RETRY_DELAY_SECONDS", 0.0)
    core = make_core((*REAL_PLUGINS, RAISES))
    real_fail, attempts = core.db.fail_job, []

    def once_full(*args: Any, **kwargs: Any) -> None:
        attempts.append(1)
        if len(attempts) == 1:
            raise operational_error()
        real_fail(*args, **kwargs)

    monkeypatch.setattr(core.db, "fail_job", once_full)
    job_id, _ = core.submit()
    record = core.wait(job_id)
    assert record.error_code == JobErrorCode.PLUGIN_ERROR and len(attempts) == 2
    assert core.db.get_job(job_id) == record  # recorded in the database, not only in memory


def test_require_completed(make_core: Callable[..., Core], gate: Path) -> None:
    core = make_core((*REAL_PLUGINS, BLOCKING))
    job_id, _ = core.submit()
    wait_until(lambda: started_count(gate) == 1, what="job in the plugin")
    with pytest.raises(JobNotFinishedError):
        core.service.require_completed(job_id)
    release(gate)
    core.wait(job_id)
    assert core.service.require_completed(job_id).status is JobStatus.COMPLETED
