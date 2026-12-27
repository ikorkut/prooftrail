"""Persistence with a real SQLite file (§4, §7, §9; K-01, K-36, K-47, K-83, K-95…K-99)."""

import dataclasses
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from prooftrail.domain import (
    CorrelationResult,
    Counters,
    Event,
    FileFormat,
    ImportRecord,
    JobErrorCode,
    JobStatus,
    Window,
)
from prooftrail.ingest import classify, parse_file
from prooftrail.persistence import (
    HASH_CHUNK,
    WINDOW_LIMIT,
    Database,
    InvalidTransitionError,
    stored_windows,
)
from prooftrail.persistence import database as database_module
from prooftrail.persistence.models import (
    AnalysisJobEventRow,
    EventRow,
    FindingEvidenceRow,
    FindingRelationRow,
    FindingRow,
    IncidentRow,
    RiskBreakdownRow,
)
from tests.support import (
    FIXTURES,
    expected_files,
    import_record,
    load_expected,
    run_with_database,
)

T0 = datetime(2026, 1, 1, 10, tzinfo=UTC)
GUIDE = FIXTURES / "inputs/guide_7rows.csv"
SECRET_ACTOR = "secret-actor-value"
RESULT_TABLES = (IncidentRow, FindingRow, FindingEvidenceRow, FindingRelationRow, RiskBreakdownRow)


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(tmp_path / "prooftrail.db")
    database.create_schema()
    yield database
    database.close()


def count(db: Database, model: type[Any], **where: object) -> int:
    with db.engine.connect() as conn:
        query = select(func.count()).select_from(model)
        for column, value in where.items():
            query = query.where(getattr(model, column) == value)
        return int(conn.scalar(query) or 0)


def record(events: list[Event], new: bool = True) -> ImportRecord:
    return ImportRecord(
        filename="x.csv",
        file_format=FileFormat.CSV,
        size_bytes=1,
        counters=Counters(new_events=len(events) if new else 0),
        row_issues=(),
        warnings=(),
        converted_timestamp_count=0,
        dataset_hash="0" * 64,
        new_events=tuple(events) if new else (),
        content_hashes={e.event_id: f"h-{e.event_id}" for e in events},
        event_ids=tuple(e.event_id for e in events),
    )


def running_job(db: Database) -> str:
    job_id = db.create_job()
    db.start_job(job_id, "rules", "1.0.0", "c" * 64)
    return job_id


def ev(eid: str, second: int, actor: str = "u1") -> Event:
    return Event(eid, T0 + timedelta(seconds=second), "auth", "LAB-01", "login_failed", 2, actor)


# --- connection settings (K-47) --------------------------------------------------------------


def test_every_connection_has_wal_busy_timeout_and_foreign_keys(db: Database) -> None:
    connections = [db.engine.connect() for _ in range(3)]  # three pooled DBAPI connections
    try:
        for conn in connections:
            assert conn.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
            assert conn.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000
            assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    finally:
        for conn in connections:
            conn.close()


def test_foreign_keys_are_enforced(db: Database) -> None:
    job_id = running_job(db)
    with pytest.raises(IntegrityError):
        db.save_import(job_id, dataclasses.replace(record([ev("E1", 0)], new=False)))


def test_database_error_does_not_show_event_data(db: Database) -> None:
    """Addition 1 (K-18): hide_parameters keeps SQL parameters out of the message."""
    event = ev("E1", 0, actor=SECRET_ACTOR)
    db.save_import(running_job(db), record([event]))
    with pytest.raises(IntegrityError) as excinfo:
        db.save_import(running_job(db), record([event]))  # the same event as "new" again
    message = str(excinfo.value)
    assert SECRET_ACTOR not in message and "2026-01-01" not in message
    assert "hide_parameters" in message


def test_times_and_decimals_are_stored_as_exact_text(db: Database) -> None:
    run = run_with_database(db, GUIDE)
    with db.engine.connect() as conn:
        assert conn.execute(
            text("SELECT timestamp FROM event WHERE event_id = 'E01'")
        ).scalar() == ("2026-01-01T10:00:00.000000Z")
        # E05 has severity 3: no critical finding, one incident (guide example).
        assert conn.execute(text("SELECT score FROM incident")).scalars().all() == ["80.50"]
        started = conn.execute(
            text("SELECT started_at FROM analysis_job WHERE job_id = :j"), {"j": run.job_id}
        ).scalar()
    assert isinstance(started, str) and started.endswith("Z") and len(started) == 27


# --- job states (addition 2, K-95) -----------------------------------------------------------


def test_allowed_transitions(db: Database) -> None:
    completed = run_with_database(db, GUIDE).job_id
    assert db.get_job(completed).status is JobStatus.COMPLETED
    queued = db.create_job()
    db.fail_job(queued, JobErrorCode.INTERRUPTED, None)
    assert db.get_job(queued).status is JobStatus.FAILED
    running = running_job(db)
    db.fail_job(running, JobErrorCode.PLUGIN_ERROR, "Plugin 1.0.0: ValueError")
    job = db.get_job(running)
    assert (job.status, job.error_code, job.error_detail) == (
        JobStatus.FAILED,
        "PLUGIN_ERROR",
        "Plugin 1.0.0: ValueError",
    )


def test_refused_transitions_change_nothing(db: Database) -> None:
    run = run_with_database(db, GUIDE)
    failed = db.create_job()
    db.fail_job(failed, JobErrorCode.INTERRUPTED, None)
    queued = db.create_job()
    before = {j: db.get_job(j) for j in (run.job_id, failed, queued)}
    attempts: list[Callable[[], object]] = [
        lambda: db.start_job(run.job_id, "r", "v", "c"),  # completed -> running
        lambda: db.fail_job(run.job_id, JobErrorCode.INTERNAL_ERROR, None),  # completed -> failed
        lambda: db.start_job(failed, "r", "v", "c"),  # failed -> running
        lambda: db.fail_job(failed, JobErrorCode.INTERNAL_ERROR, None),  # failed -> failed
        lambda: db.save_results(queued, run.correlation, run.risk),  # queued -> completed
        lambda: db.save_import(queued, record([ev("Z1", 0)])),  # import needs running
    ]
    for attempt in attempts:
        with pytest.raises(InvalidTransitionError):
            attempt()
    assert {j: db.get_job(j) for j in before} == before
    assert count(db, IncidentRow, job_id=queued) == 0
    assert count(db, EventRow, event_id="Z1") == 0


def test_update_uses_the_current_state_as_condition(db: Database) -> None:
    """A second start of the same job finds it no longer queued and changes nothing."""
    job_id = running_job(db)
    started = db.get_job(job_id)
    with pytest.raises(InvalidTransitionError):
        db.start_job(job_id, "other", "other", "other")
    assert db.get_job(job_id) == started


def test_list_jobs_newest_first(db: Database) -> None:
    older = db.create_job(now=T0)
    newer = db.create_job(now=T0 + timedelta(seconds=1))
    same = sorted([db.create_job(now=T0 + timedelta(seconds=2)) for _ in range(2)])
    assert [j.job_id for j in db.list_jobs()] == [*same, newer, older]


def test_interrupt_queued_leaves_running_and_finished_jobs(db: Database) -> None:
    """Graceful shutdown closes only queued jobs (K-101)."""
    completed = run_with_database(db, GUIDE).job_id
    running = running_job(db)
    queued = sorted([db.create_job(), db.create_job()])
    before = {j: db.get_job(j) for j in (completed, running)}
    assert db.interrupt_queued(now=T0) == tuple(queued)
    for job_id in queued:
        job = db.get_job(job_id)
        assert (job.status, job.error_code, job.finished_at) == ("failed", "INTERRUPTED", T0)
    assert {j: db.get_job(j) for j in before} == before
    assert db.interrupt_queued() == ()


def test_interrupt_unfinished_closes_queued_and_running(db: Database) -> None:
    """Startup recovery (K-15, T-15 database part)."""
    completed = run_with_database(db, GUIDE).job_id
    failed = db.create_job()
    db.fail_job(failed, JobErrorCode.PLUGIN_ERROR, "P 1.0.0: ValueError")
    running, queued = running_job(db), db.create_job()
    before = {j: db.get_job(j) for j in (completed, failed)}
    assert db.interrupt_unfinished() == tuple(sorted([running, queued]))
    for job_id in (running, queued):
        assert db.get_job(job_id).error_code == "INTERRUPTED"
    assert {j: db.get_job(j) for j in before} == before


# --- T-02, T-11 ------------------------------------------------------------------------------


def test_t02_same_file_twice(db: Database) -> None:
    first = run_with_database(db, GUIDE)
    second = run_with_database(db, GUIDE)
    assert second.result.counters == Counters(0, 5, 1, 1, 0)
    assert count(db, EventRow) == 5
    assert count(db, AnalysisJobEventRow, job_id=first.job_id) == 5
    assert count(db, AnalysisJobEventRow, job_id=second.job_id) == 5
    one, two = db.load_analysis(first.job_id), db.load_analysis(second.job_id)
    assert one.correlation == two.correlation and one.risk == two.risk
    assert [str(r.score) for r in two.risk.incidents] == ["80.50"]
    assert db.get_job(first.job_id).dataset_hash == db.get_job(second.job_id).dataset_hash


def test_t11_other_content_is_a_second_version(db: Database) -> None:
    """K-123 (was K-03: a conflict, E01 left out): both versions are stored, the first job
    keeps its own, the second job uses the file's E01."""
    first = run_with_database(db, FIXTURES / "inputs/t11_first_upload.csv")
    before = db.load_events(first.job_id)
    second = run_with_database(db, FIXTURES / "inputs/t11_second_upload.csv")
    assert second.result.counters == Counters(2, 0, 0, 0, 0)
    assert db.load_events(first.job_id) == before
    assert {e.event_id: e.severity for e in before} == {"E01": 2}
    batch = db.get_batch(db.get_job(second.job_id).batch_id or 0)
    assert batch.row_issues == ()
    assert [(r.line, r.event_id) for r in batch.id_reuses] == [(2, "E01")]
    assert {e.event_id: e.severity for e in db.load_events(second.job_id)} == {"E01": 3, "E02": 2}
    assert count(db, EventRow, event_id="E01") == 2


# --- transaction 2 rollback (K-36) -----------------------------------------------------------


def test_failure_in_transaction_2_leaves_no_result_rows(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    reference = run_with_database(db, GUIDE)  # a completed job with results
    job_id = running_job(db)
    result = classify(
        parse_file(GUIDE, FileFormat.CSV), db.stored_hashes(["E01", "E02", "E03", "E04", "E05"])
    )
    db.save_import(job_id, import_record(GUIDE, result))
    before = {model: count(db, model) for model in RESULT_TABLES}

    def broken(*args: object) -> Iterator[dict[str, object]]:
        raise RuntimeError("disk full")
        yield {}

    # Incidents, findings, evidence and relations are already inserted when this runs.
    monkeypatch.setattr(database_module, "_breakdown_values", broken)
    with pytest.raises(RuntimeError):
        db.save_results(job_id, reference.correlation, reference.risk)
    assert {model: count(db, model) for model in RESULT_TABLES} == before
    assert db.get_job(job_id).status is JobStatus.RUNNING
    assert count(db, AnalysisJobEventRow, job_id=job_id) == 5  # transaction 1 stays
    assert count(db, EventRow) == 5
    db.fail_job(job_id, JobErrorCode.DATABASE_ERROR, None)
    assert db.get_job(job_id).status is JobStatus.FAILED


# --- stored hashes (K-98) --------------------------------------------------------------------


def test_stored_hashes_with_more_than_40000_ids(db: Database) -> None:
    assert HASH_CHUNK < 999
    events = [ev(f"E{k:06d}", k) for k in range(45_000)]
    db.save_import(running_job(db), record(events))
    asked = [e.event_id for e in events] + [f"X{k}" for k in range(5_000)]
    found = db.stored_hashes(asked)
    assert len(found) == 45_000
    assert found["E000000"] == {"h-E000000"} and found["E044999"] == {"h-E044999"}
    assert db.stored_hashes([]) == {}


# --- K-83 window list ------------------------------------------------------------------------


def windows(counts: list[int]) -> list[Window]:
    return [
        Window(f"E{k:04d}", f"E{k:04d}", T0 + timedelta(seconds=k), T0 + timedelta(seconds=k), c)
        for k, c in enumerate(counts)
    ]


def test_stored_windows_first_100_plus_densest() -> None:
    many = windows([3] * 120 + [9] + [3] * 29)  # densest is the 121st by time
    kept = stored_windows(list(reversed(many)))
    assert len(kept) == WINDOW_LIMIT + 1
    assert list(kept[:WINDOW_LIMIT]) == many[:WINDOW_LIMIT] and kept[-1] == many[120]


def test_densest_inside_first_100_is_not_written_twice() -> None:
    many = windows([3] * 50 + [9] + [3] * 99)
    assert stored_windows(many) == tuple(many[:WINDOW_LIMIT])


def test_densest_tie_takes_the_earliest() -> None:
    many = windows([3] * 110 + [9] + [3] * 9 + [9])
    assert stored_windows(many)[-1] == many[110]


def test_few_windows_are_kept_whole() -> None:
    few = windows([3] * WINDOW_LIMIT + [3])
    assert stored_windows(few) == tuple(few[:WINDOW_LIMIT])
    assert stored_windows(few[:WINDOW_LIMIT]) == tuple(few[:WINDOW_LIMIT])


def test_truncated_finding_round_trip(tmp_path: Path, db: Database) -> None:
    """450 failures one second apart: 150 windows; 100 stored, count and flag kept."""
    path = tmp_path / "dense.csv"
    rows = ["event_id,timestamp,source,asset_id,event_type,severity,actor"]
    rows += [
        f"E{k:04d},{(T0 + timedelta(seconds=k)).strftime('%Y-%m-%dT%H:%M:%SZ')},auth,LAB-01,"
        "login_failed,2,u1"
        for k in range(450)
    ]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    run = run_with_database(db, path)
    stored = db.load_analysis(run.job_id)
    (finding,) = run.correlation.findings
    assert len(finding.windows) == 150
    assert stored.window_counts == (150,) and stored.windows_truncated == (True,)
    assert stored.correlation.findings[0].windows == stored_windows(finding.windows)
    assert stored.correlation == expected_after_storage(run.correlation)


# --- save and load gives the same result (addition 3) ----------------------------------------


def expected_after_storage(correlation: CorrelationResult) -> CorrelationResult:
    """Untruncated findings unchanged; truncated ones with the K-83 rule applied."""
    return dataclasses.replace(
        correlation,
        findings=tuple(
            dataclasses.replace(f, windows=stored_windows(f.windows)) for f in correlation.findings
        ),
    )


def database_cases() -> list[Any]:
    params = []
    for path in expected_files():
        data = load_expected(path)
        for case in data["cases"]:
            uploads = case.get("uploads", [])
            if uploads and all(u.get("status") == "completed" for u in uploads):
                params.append(pytest.param(case, id=f"{data['test']}-{case['name']}"))
    return params


@pytest.mark.parametrize("case", database_cases())
def test_save_and_load_gives_the_same_result(case: dict[str, Any], tmp_path: Path) -> None:
    db = Database(tmp_path / "prooftrail.db")
    db.create_schema()
    try:
        for upload in case["uploads"]:
            run = run_with_database(db, FIXTURES / upload["file"])
            assert dataclasses.asdict(run.result.counters) == upload["counters"]
            stored = db.load_analysis(run.job_id)
            assert stored.correlation == expected_after_storage(run.correlation)
            assert stored.risk == run.risk
            assert [i.event_count for i in stored.correlation.incidents] == [
                i.event_count for i in run.correlation.incidents
            ]
            assert stored.window_counts == tuple(len(f.windows) for f in run.correlation.findings)
            assert db.load_events(run.job_id) == run.result.events
            batch = db.get_batch(db.get_job(run.job_id).batch_id or 0)
            assert batch.counters == run.result.counters
            assert batch.row_issues == run.result.row_issues
            assert batch.warnings == run.result.warnings
            assert db.get_job(run.job_id).dataset_hash == run.result.dataset_hash
    finally:
        db.close()
