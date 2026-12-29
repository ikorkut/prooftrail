"""Job services and the single worker (§4 steps 2-4 and 13, §9; K-15, K-21, K-101…K-105).

One ``ThreadPoolExecutor(max_workers=1)`` runs the jobs in order. A lock guards the service's
own state (closing flag, waiting jobs, unrecorded failures); it is never held during a database
call that can wait long, apart from creating one job record.

The status of a job is read through ``job_status`` only, so a failure that could not be written
to the database is shown the same way by every reader (K-104).
"""

import contextlib
import logging
import threading
import time
import uuid
from collections.abc import Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

from prooftrail.config import Settings
from prooftrail.core.browse import BrowseService
from prooftrail.core.errors import (
    JobFailedError,
    JobFailure,
    JobNotFinishedError,
    QueueFullError,
    ShuttingDownError,
    UnknownCursorError,
)
from prooftrail.core.pipeline import Pipeline, Upload
from prooftrail.core.report import check_budget, render_findings, render_report, report_input
from prooftrail.domain import CsvTable, FileFormat, JobErrorCode, JobStatus, ReportFormat
from prooftrail.ingest import precheck
from prooftrail.logging_setup import error_location, get_logger, log_event
from prooftrail.persistence import (
    DATABASE_ERRORS,
    BatchSummary,
    Database,
    InvalidTransitionError,
    JobNotFoundError,
    JobRecord,
)
from prooftrail.plugins.base import AnalysisPlugin
from prooftrail.plugins.manager import rule_set_version
from prooftrail.risk import RISK_MODEL_VERSION

UPLOAD_PREFIX, UPLOAD_SUFFIX = "upload-", ".tmp"  # the only files startup may delete (K-53)
FAIL_RETRY_DELAY_SECONDS = 0.5  # K-104: one retry when the failed state cannot be written
UNRECORDED_DETAIL = "Hata durumu veritabanına yazılamadı; asıl hata kodu: {code}"

_log = get_logger("jobs")


@dataclass(frozen=True, slots=True)
class JobView:
    """A job as the API shows it; ``batch`` is None until transaction 1 is written."""

    record: JobRecord
    batch: BatchSummary | None


@dataclass(slots=True)
class _Waiting:
    """A submitted job the worker has not taken yet; counted against max_queued_jobs."""

    future: Future[None]
    upload: Upload


class JobService:
    def __init__(
        self,
        settings: Settings,
        plugins: Sequence[AnalysisPlugin],
        db: Database,
        temp_dir: Path,
    ) -> None:
        self._settings = settings
        self._db = db
        self._temp_dir = temp_dir
        self._rule_set_version = rule_set_version(plugins)
        self._stop = threading.Event()
        self._pipeline = Pipeline(settings, plugins, db, self._stop)
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="prooftrail-worker")
        self._lock = threading.Lock()
        self._closing = False
        self._waiting: dict[str, _Waiting] = {}
        self._unrecorded: dict[str, str] = {}  # job_id -> original error code (K-104)
        self.browse = BrowseService(settings, plugins, db, self)  # web interface reads (K-121)

    @property
    def rule_set_version(self) -> str:
        return self._rule_set_version

    # --- creating jobs ------------------------------------------------------------------------

    def new_upload_path(self) -> Path:
        """Where the API streams an upload: the application's own temp folder (K-53)."""
        return self._temp_dir / f"{UPLOAD_PREFIX}{uuid.uuid4().hex}{UPLOAD_SUFFIX}"

    def check_accepting(self) -> None:
        """Cheap early refusal before an upload is streamed (K-102, K-103)."""
        with self._lock:
            self._refuse_if_needed()

    def create_job(self, upload_path: Path, filename: str, file_format: FileFormat) -> str:
        """§4 steps 2-3: precheck, job record (queued), hand-over to the worker.

        The upload is deleted on every refusal: FileRejectedError (400), QueueFullError and
        ShuttingDownError (503). Precheck reads the whole file; the API calls this in its
        threadpool (K-54).
        """
        upload = Upload(upload_path, filename, file_format)
        try:
            self.check_accepting()
            precheck(upload_path, file_format)
            with self._lock:
                self._refuse_if_needed()  # again: the state may have changed during precheck
                job_id = self._db.create_job()
                # Logged before the hand-over, so it always precedes the worker's job_started.
                log_event(_log, logging.INFO, "job_queued", job_id)
                try:
                    future = self._executor.submit(self._run, job_id, upload)
                except Exception as exc:
                    not_handed_over: Exception | None = exc
                else:
                    not_handed_over = None
                    self._waiting[job_id] = _Waiting(future, upload)
            if not_handed_over is not None:
                # K-102: a record the worker never received must not stay queued. Written
                # outside the lock: the write may retry and wait.
                error = not_handed_over
                self._record_failure(
                    job_id, JobFailure(JobErrorCode.INTERNAL_ERROR, type(error).__name__, error)
                )
                raise error
        except BaseException:
            _delete(upload_path)
            raise
        return job_id

    def _refuse_if_needed(self) -> None:
        """Called with the lock held."""
        if self._closing:
            raise ShuttingDownError()
        if len(self._waiting) >= self._settings.server.max_queued_jobs:
            raise QueueFullError(self._settings.server.max_queued_jobs)

    # --- reading jobs -------------------------------------------------------------------------

    def job_status(self, job_id: str) -> JobRecord:
        """The one place a job's status is read (K-104); raises JobNotFoundError."""
        return self._effective(self._db.get_job(job_id))

    def list_jobs(self) -> tuple[JobRecord, ...]:
        return tuple(self._effective(record) for record in self._db.list_jobs())

    def job_view(self, job_id: str) -> JobView:
        record = self.job_status(job_id)
        return JobView(record, self._summaries((record,)).get(record.job_id))

    def list_page(self, limit: int, before: str | None) -> tuple[tuple[JobView, ...], str | None]:
        """Newest first; ``next_before`` is None on the last page (§8). One extra row is read
        to know whether another page follows."""
        try:
            records = self._db.list_jobs_page(limit + 1, before)
        except JobNotFoundError:
            raise UnknownCursorError() from None
        page = tuple(self._effective(r) for r in records[:limit])
        summaries = self._summaries(page)
        views = tuple(JobView(r, summaries.get(r.job_id)) for r in page)
        return views, (page[-1].job_id if len(records) > limit else None)

    def _summaries(self, records: Sequence[JobRecord]) -> dict[str, BatchSummary]:
        ids = {r.job_id: r.batch_id for r in records if r.batch_id is not None}
        found = self._db.batch_summaries(sorted(set(ids.values())))
        return {job_id: found[batch_id] for job_id, batch_id in ids.items() if batch_id in found}

    def findings(self, job_id: str) -> bytes:
        """§8 findings of a completed job as compact JSON; 409 cases as require_completed."""
        record = self.require_completed(job_id)
        self.check_report_budget(job_id)
        return render_findings(report_input(self._db, record))

    def check_report_budget(self, job_id: str) -> None:
        """K-138: 409 REPORT_TOO_LARGE before anything is read (the job must be completed)."""
        check_budget(self._db, job_id, self._settings.server.max_report_mb)

    def require_completed(self, job_id: str) -> JobRecord:
        """For findings and report: 409 JOB_NOT_FINISHED / JOB_FAILED otherwise (K-40)."""
        record = self.job_status(job_id)
        if record.status is JobStatus.FAILED:
            raise JobFailedError(job_id, record.error_code)
        if record.status is not JobStatus.COMPLETED:
            raise JobNotFinishedError(job_id)
        return record

    def report(
        self, job_id: str, report_format: ReportFormat, table: CsvTable = CsvTable.FINDINGS
    ) -> bytes:
        """The three-layer JSON report or one CSV table (K-109, K-110, K-116); 409 as above."""
        record = self.require_completed(job_id)
        self.check_report_budget(job_id)
        return render_report(report_input(self._db, record), report_format, table)

    def _effective(self, record: JobRecord) -> JobRecord:
        with self._lock:
            original = self._unrecorded.get(record.job_id)
        if original is None or record.status in (JobStatus.COMPLETED, JobStatus.FAILED):
            return record
        return replace(
            record,
            status=JobStatus.FAILED,
            error_code=JobErrorCode.DATABASE_ERROR,
            error_detail=UNRECORDED_DETAIL.format(code=original),
        )

    # --- the worker ---------------------------------------------------------------------------

    def _run(self, job_id: str, upload: Upload) -> None:
        with self._lock:
            self._waiting.pop(job_id, None)
        try:
            if not self._start(job_id):
                return
            log_event(_log, logging.INFO, "job_started", job_id)
            self._pipeline.run(job_id, upload)
            log_event(_log, logging.INFO, "job_completed", job_id)
        except JobFailure as failure:
            self._record_failure(job_id, failure)
        except Exception as exc:  # a bug outside the pipeline; never lose the job silently
            self._record_failure(
                job_id, JobFailure(JobErrorCode.INTERNAL_ERROR, type(exc).__name__, exc)
            )
        finally:
            _delete(upload.path)

    def _start(self, job_id: str) -> bool:
        """queued -> running. False if the record is no longer queued (K-101): the job was
        closed meanwhile (graceful shutdown); its state is not overwritten."""
        try:
            self._db.start_job(
                job_id,
                self._rule_set_version,
                RISK_MODEL_VERSION,
                self._settings.config_hash,
            )
        except InvalidTransitionError:
            record = self._db.get_job(job_id)
            log_event(
                _log,
                logging.INFO,
                "job_skipped",
                job_id,
                status=record.status,
                error_code=record.error_code or "-",
            )
            return False
        except DATABASE_ERRORS as exc:
            raise JobFailure(JobErrorCode.DATABASE_ERROR, type(exc).__name__, exc) from None
        return True

    def _record_failure(self, job_id: str, failure: JobFailure) -> None:
        """Write failed + code; one retry; else keep it in memory and log CRITICAL (K-104)."""
        self._log_failure(job_id, failure)
        write_error: Exception | None = None
        for attempt in range(2):
            try:
                self._db.fail_job(job_id, failure.code, failure.detail)
                return
            except InvalidTransitionError:
                # Already finished elsewhere (e.g. shutdown closed the queued record): keep it.
                log_event(_log, logging.WARNING, "job_failure_not_applied", job_id)
                return
            except Exception as exc:
                write_error = exc
                if attempt == 0:
                    time.sleep(FAIL_RETRY_DELAY_SECONDS)
        with self._lock:
            self._unrecorded[job_id] = failure.code
        log_event(
            _log,
            logging.CRITICAL,
            "job_failure_not_recorded",
            job_id,
            error_code=failure.code,
            write_error_class=type(write_error).__name__,
        )

    def _log_failure(self, job_id: str, failure: JobFailure) -> None:
        fields = {"error_code": str(failure.code)}
        cause = failure.cause
        if cause is not None:
            fields["error_class"] = type(cause).__name__
        if failure.code is JobErrorCode.INTERNAL_ERROR and cause is not None:
            fields["location"] = error_location(cause.__traceback__)  # K-105
        level = logging.WARNING if failure.code is JobErrorCode.INTERRUPTED else logging.ERROR
        log_event(_log, level, "job_failed", job_id, **fields)

    # --- shutdown -----------------------------------------------------------------------------

    def shutdown(self) -> None:
        """Graceful shutdown (K-101): refuse new jobs, close only the queued ones, let the
        running job end at its next step boundary, then wait for the worker."""
        with self._lock:
            if self._closing:
                return
            self._closing = True
            self._stop.set()
            waiting = dict(self._waiting)
        log_event(_log, logging.INFO, "shutdown_started")
        self._executor.shutdown(wait=False, cancel_futures=True)
        try:
            closed = self._db.interrupt_queued()
            log_event(_log, logging.INFO, "queued_jobs_interrupted", count=str(len(closed)))
        except Exception as exc:  # startup recovery closes them on the next start (K-15)
            log_event(
                _log,
                logging.CRITICAL,
                "queued_jobs_not_interrupted",
                error_class=type(exc).__name__,
            )
        for job_id, item in waiting.items():
            if item.future.cancelled():  # never reached the worker, so nobody else deletes it
                _delete(item.upload.path)
                with self._lock:
                    self._waiting.pop(job_id, None)
        self._executor.shutdown(wait=True)
        log_event(_log, logging.INFO, "shutdown_finished")


def _delete(path: Path) -> None:
    with contextlib.suppress(FileNotFoundError):
        path.unlink()
