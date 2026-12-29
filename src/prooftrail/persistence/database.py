"""Database Manager (ARCHITECTURE §4, §7, §9; K-01, K-36, K-47, K-51, K-83, K-95…K-99).

Every public method opens its own Session and transaction and returns only domain objects or
plain values; ORM objects never leave this module, so Sessions are never shared between
threads (K-47). Only the Engine (connection pool) is shared.

Connection settings were checked against the SQLAlchemy 2.1.10 documentation shipped with the
installed package (``sqlalchemy.dialects.sqlite.pysqlite``, "Threading/Pooling Behavior";
``sqlalchemy.dialects.sqlite.base``, "Foreign Key Support"): a file database uses QueuePool and
``check_same_thread=False`` by default; both are stated explicitly here. PRAGMAs are set in a
``connect`` event with the driver's autocommit switched on, as the documentation shows.
"""

import json
import sqlite3
import uuid
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import (
    Engine,
    Row,
    Table,
    and_,
    bindparam,
    create_engine,
    event,
    func,
    insert,
    or_,
    select,
    text,
    update,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import ConnectionPoolEntry, QueuePool

from prooftrail.domain import (
    JOB_TRANSITIONS,
    MAX_SEVERITY,
    ComponentEvidence,
    CorrelationResult,
    Counters,
    Event,
    ExcludedRow,
    FileFormat,
    Finding,
    FindingRelation,
    IdReuse,
    ImportRecord,
    ImportWarning,
    Incident,
    IncidentRisk,
    JobErrorCode,
    JobStatus,
    RelationType,
    RiskLevel,
    RiskResult,
    RowIssue,
    RowIssueCode,
    Signal,
    SignalType,
    WarningCode,
    Window,
    format_utc,
)
from prooftrail.persistence.models import (
    AnalysisJobEventRow,
    AnalysisJobRow,
    Base,
    EventRow,
    FindingEvidenceRow,
    FindingRelationRow,
    FindingRow,
    ImportBatchRow,
    IncidentRow,
    RiskBreakdownRow,
)

HASH_CHUNK = 500  # bound parameters per query; below SQLite's oldest limit (999), K-98
WINDOW_LIMIT = 100  # K-83: first 100 windows by time, plus the densest one
BUSY_TIMEOUT_MS = 5000
# K-118: written to PRAGMA user_version. Raise it whenever a table changes; there is no
# migration tool (K-20), so a file with another version is refused, never changed.
SCHEMA_VERSION = 2  # 2: event identity is event_id + content_hash (K-123)
CONTRIBUTING, CONTEXT = "contributing", "context"
_TYPE_ORDER = {relation_type: number for number, relation_type in enumerate(RelationType)}


# What a failing database operation can raise. Core catches these as DATABASE_ERROR without
# importing SQLAlchemy itself (§3.3, K-107).
DATABASE_ERRORS: tuple[type[Exception], ...] = (SQLAlchemyError, sqlite3.Error)


class InvalidTransitionError(Exception):
    """A job state change outside K-95; nothing was changed."""


class SchemaVersionError(Exception):
    """The database file was made by another schema version (K-118). The file is untouched."""

    def __init__(self, path: Path, found: int) -> None:
        super().__init__(f"schema version {found}, expected {SCHEMA_VERSION}")
        self.path = path
        self.found = found


def check_schema_version(path: Path) -> None:
    """Read-only check before any connection that could write (WAL, tables, version; K-118).

    A missing or empty file, or one without tables and with version 0, is a new database.
    A file with tables and version 0 (made before K-118) or another version is refused.
    """
    if not path.exists() or path.stat().st_size == 0:
        return
    wal = path.with_name(path.name + "-wal")
    if wal.exists() and wal.stat().st_size > 0:
        # After a crash the tables and the version may still be only in the WAL: read through
        # it. Read-only: the database and the WAL are not changed; SQLite may update -shm.
        uri = f"{path.absolute().as_uri()}?mode=ro"
    else:
        # immutable: SQLite creates no -wal or -shm file, nothing on disk changes.
        uri = f"{path.absolute().as_uri()}?mode=ro&immutable=1"
    connection = sqlite3.connect(uri, uri=True)
    try:
        (found,) = connection.execute("PRAGMA user_version").fetchone()
        (tables,) = connection.execute(
            "SELECT count(*) FROM sqlite_master WHERE type = 'table'"
        ).fetchone()
    finally:
        connection.close()
    if found == SCHEMA_VERSION or (found == 0 and tables == 0):
        return
    raise SchemaVersionError(path, found)


class JobNotFoundError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class JobRecord:
    job_id: str
    status: JobStatus
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_code: str | None
    error_detail: str | None
    dataset_hash: str | None
    rule_set_version: str | None
    risk_model_version: str | None
    config_hash: str | None
    batch_id: int | None


@dataclass(frozen=True, slots=True)
class BatchRecord:
    """Transaction 1 as read back (no events)."""

    filename: str
    file_format: FileFormat
    size_bytes: int
    counters: Counters
    row_issues: tuple[RowIssue, ...]
    warnings: tuple[ImportWarning, ...]
    converted_timestamp_count: int
    id_reuses: tuple[IdReuse, ...] = ()  # K-123
    excluded_rows: tuple[ExcludedRow, ...] = ()  # K-123


@dataclass(frozen=True, slots=True)
class BatchNotices:
    """K-123: what the interface says about rows and ids, as counts and the first few; the
    full lists stay in the batch (and in the report's verification layer)."""

    id_reuse_count: int = 0
    id_reuse_first: tuple[str, ...] = ()
    conflict_id_count: int = 0  # distinct ids with differing content inside the file
    conflict_first: tuple[tuple[str, tuple[int, ...]], ...] = ()  # (event_id, lines)
    critical_count: int = 0  # severity 4 rows left out (conflict or invalid)
    critical_first: tuple[ExcludedRow, ...] = ()
    invisible: tuple[ImportWarning, ...] = ()  # K-137: one per field, count and first values


@dataclass(frozen=True, slots=True)
class BatchSummary:
    """The batch fields a job listing shows; row issues and warnings are not read."""

    filename: str
    file_format: FileFormat
    size_bytes: int
    counters: Counters
    notices: BatchNotices = BatchNotices()


@dataclass(frozen=True, slots=True)
class StoredAnalysis:
    """Transaction 2 as read back. ``findings`` carry the stored (K-83) window list."""

    correlation: CorrelationResult
    risk: RiskResult
    window_counts: tuple[int, ...]  # [k - 1] for finding number k
    windows_truncated: tuple[bool, ...]


def stored_windows(windows: Sequence[Window]) -> tuple[Window, ...]:
    """K-83: the first 100 windows by (first_ts, first_event_id), plus the densest window
    (ties: the earliest) if it is not already among them; never written twice."""
    ordered = sorted(windows, key=lambda w: (w.first_ts, w.first_event_id))
    kept = ordered[:WINDOW_LIMIT]
    if len(ordered) > WINDOW_LIMIT:
        densest = min(ordered, key=lambda w: (-w.count, w.first_ts, w.first_event_id))
        if densest not in kept:
            kept.append(densest)
    return tuple(kept)


class Database:
    def __init__(self, path: Path) -> None:
        """``path`` is the database file; its folder must exist (created at startup, K-62)."""
        self.path = path
        self.engine: Engine = create_engine(
            f"sqlite:///{path}",
            poolclass=QueuePool,  # the documented default for a file database
            connect_args={"check_same_thread": False},  # likewise the documented default
            hide_parameters=True,  # SQL parameters are event data: keep them out of errors (K-18)
            json_serializer=lambda value: json.dumps(value, ensure_ascii=False),
        )
        event.listen(self.engine, "connect", _set_pragmas)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)

    def create_schema(self) -> None:
        """Checks the schema version first, so a refused file is never written to (K-118)."""
        check_schema_version(self.path)
        Base.metadata.create_all(self.engine)
        with self.engine.begin() as connection:
            connection.exec_driver_sql(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def close(self) -> None:
        self.engine.dispose()

    @contextmanager
    def _transaction(self) -> Iterator[Session]:
        with self._sessions.begin() as session:
            yield session

    # --- jobs -------------------------------------------------------------------------------

    def create_job(self, now: datetime | None = None) -> str:
        job_id = str(uuid.uuid4())
        with self._transaction() as session:
            session.add(
                AnalysisJobRow(job_id=job_id, status=JobStatus.QUEUED, created_at=_now(now))
            )
        return job_id

    def start_job(
        self,
        job_id: str,
        rule_set_version: str,
        risk_model_version: str,
        config_hash: str,
        now: datetime | None = None,
    ) -> None:
        """queued -> running; the versions are written with it (§4 step 4, K-05)."""
        with self._transaction() as session:
            _transition(
                session,
                job_id,
                JobStatus.QUEUED,
                JobStatus.RUNNING,
                started_at=_now(now),
                rule_set_version=rule_set_version,
                risk_model_version=risk_model_version,
                config_hash=config_hash,
            )

    def fail_job(
        self, job_id: str, error_code: str, error_detail: str | None, now: datetime | None = None
    ) -> None:
        """queued or running -> failed. Results are never written for a failed job (K-36)."""
        with self._transaction() as session:
            current = _status(session, job_id)
            _transition(
                session,
                job_id,
                current,
                JobStatus.FAILED,
                finished_at=_now(now),
                error_code=error_code,
                error_detail=error_detail,
            )

    def get_job(self, job_id: str) -> JobRecord:
        with self._transaction() as session:
            row = session.get(AnalysisJobRow, job_id)
            if row is None:
                raise JobNotFoundError(job_id)
            return _job_record(row)

    def list_jobs(self) -> tuple[JobRecord, ...]:
        """All jobs, newest first (§8); ties broken by job_id so the order is stable."""
        with self._transaction() as session:
            rows = session.scalars(
                select(AnalysisJobRow).order_by(
                    AnalysisJobRow.created_at.desc(), AnalysisJobRow.job_id
                )
            ).all()
            return tuple(_job_record(row) for row in rows)

    def list_jobs_page(self, limit: int, before: str | None) -> tuple[JobRecord, ...]:
        """Up to ``limit`` jobs in list_jobs order, after the job ``before`` (keyset; §8).

        Raises JobNotFoundError if ``before`` is not a job.
        """
        with self._transaction() as session:
            query = select(AnalysisJobRow).order_by(
                AnalysisJobRow.created_at.desc(), AnalysisJobRow.job_id
            )
            if before is not None:
                cursor = session.get(AnalysisJobRow, before)
                if cursor is None:
                    raise JobNotFoundError(before)
                query = query.where(
                    or_(
                        AnalysisJobRow.created_at < cursor.created_at,
                        and_(
                            AnalysisJobRow.created_at == cursor.created_at,
                            AnalysisJobRow.job_id > cursor.job_id,
                        ),
                    )
                )
            rows = session.scalars(query.limit(limit)).all()
            return tuple(_job_record(row) for row in rows)

    def batch_summaries(self, batch_ids: Sequence[int]) -> dict[int, BatchSummary]:
        """Filename, format, size and counters of the given batches, in one query."""
        if not batch_ids:
            return {}
        columns = (
            ImportBatchRow.id,
            ImportBatchRow.filename,
            ImportBatchRow.format,
            ImportBatchRow.size_bytes,
            ImportBatchRow.new_events,
            ImportBatchRow.reused_events,
            ImportBatchRow.duplicate_rows,
            ImportBatchRow.invalid_rows,
            ImportBatchRow.conflict_rows,
        )
        found: dict[int, BatchSummary] = {}
        with self._transaction() as session:
            for start in range(0, len(batch_ids), HASH_CHUNK):
                chunk = list(batch_ids[start : start + HASH_CHUNK])
                notices = _notices(session, chunk)
                for row in session.execute(select(*columns).where(ImportBatchRow.id.in_(chunk))):
                    found[row[0]] = BatchSummary(
                        row[1], FileFormat(row[2]), row[3], Counters(*row[4:9]), notices[row[0]]
                    )
        return found

    def interrupt_queued(self, now: datetime | None = None) -> tuple[str, ...]:
        """Graceful shutdown: every queued job -> failed + INTERRUPTED, in one statement.

        Running jobs are left alone; the worker closes its own job (K-101).
        """
        return self._interrupt((JobStatus.QUEUED,), now)

    def interrupt_unfinished(self, now: datetime | None = None) -> tuple[str, ...]:
        """Startup recovery: queued and running jobs -> failed + INTERRUPTED (K-15)."""
        return self._interrupt((JobStatus.QUEUED, JobStatus.RUNNING), now)

    def _interrupt(self, states: tuple[JobStatus, ...], now: datetime | None) -> tuple[str, ...]:
        # queued -> failed and running -> failed are both allowed transitions (K-95).
        assert all((state, JobStatus.FAILED) in JOB_TRANSITIONS for state in states)
        with self._transaction() as session:
            ids = session.scalars(
                update(AnalysisJobRow)
                .where(AnalysisJobRow.status.in_(states))
                .values(
                    status=JobStatus.FAILED,
                    finished_at=_now(now),
                    error_code=JobErrorCode.INTERRUPTED,
                    error_detail=None,
                )
                .returning(AnalysisJobRow.job_id)
            ).all()
        return tuple(sorted(ids))

    # --- ingest -----------------------------------------------------------------------------

    def stored_hashes(self, event_ids: Iterable[str]) -> dict[str, frozenset[str]]:
        """{event_id: stored content hashes} for the stored ones among ``event_ids`` (§4 step 6,
        K-51). An id may be stored with several contents (K-123).

        Read in chunks so a large file never exceeds SQLite's bound-parameter limit (K-98).
        """
        ids = sorted(set(event_ids))
        found: dict[str, set[str]] = {}
        with self._transaction() as session:
            for start in range(0, len(ids), HASH_CHUNK):
                chunk = ids[start : start + HASH_CHUNK]
                rows = session.execute(
                    select(EventRow.event_id, EventRow.content_hash).where(
                        EventRow.event_id.in_(chunk)
                    )
                )
                for event_id, content_hash in rows:
                    found.setdefault(event_id, set()).add(content_hash)
        return {event_id: frozenset(hashes) for event_id, hashes in found.items()}

    def save_import(self, job_id: str, record: ImportRecord) -> int:
        """Transaction 1 (§4 step 8): batch, new events, AnalysisJobEvent links, dataset_hash."""
        with self._transaction() as session:
            if _status(session, job_id) is not JobStatus.RUNNING:
                raise InvalidTransitionError("import needs a running job")
            batch_id = session.execute(
                insert(ImportBatchRow).returning(ImportBatchRow.id),
                [_batch_values(record)],
            ).scalar_one()
            # Core inserts (no ORM bulk layer): the same rows, about half the time on 10 MB.
            connection = session.connection()
            if record.new_events:
                connection.execute(
                    insert(_table(EventRow)),
                    [_event_values(e, record.content_hashes, batch_id) for e in record.new_events],
                )
            if record.event_ids:
                connection.execute(
                    insert(_table(AnalysisJobEventRow)),
                    [
                        {"job_id": job_id, "event_id": e, "content_hash": record.content_hashes[e]}
                        for e in record.event_ids
                    ],
                )
            changed = session.execute(
                update(AnalysisJobRow)
                .where(
                    AnalysisJobRow.job_id == job_id,
                    AnalysisJobRow.status == JobStatus.RUNNING,
                    AnalysisJobRow.batch_id.is_(None),
                )
                .values(batch_id=batch_id, dataset_hash=record.dataset_hash)
            )
            if changed.rowcount != 1:  # type: ignore[attr-defined]
                raise InvalidTransitionError("job already has an import")
        return batch_id

    def get_batch(self, batch_id: int) -> BatchRecord:
        with self._transaction() as session:
            row = session.get(ImportBatchRow, batch_id)
            if row is None:
                raise LookupError(batch_id)
            return BatchRecord(
                filename=row.filename,
                file_format=FileFormat(row.format),
                size_bytes=row.size_bytes,
                counters=Counters(
                    row.new_events,
                    row.reused_events,
                    row.duplicate_rows,
                    row.invalid_rows,
                    row.conflict_rows,
                ),
                row_issues=tuple(
                    RowIssue(i["line"], i["event_id"], i["field"], RowIssueCode(i["code"]))
                    for i in row.row_issues
                ),
                warnings=tuple(_warning(w) for w in row.warnings),
                converted_timestamp_count=row.converted_timestamp_count,
                id_reuses=tuple(IdReuse(r["line"], r["event_id"]) for r in row.id_reuses),
                excluded_rows=tuple(_excluded_row(r) for r in row.excluded_rows),
            )

    def load_events(self, job_id: str) -> tuple[Event, ...]:
        """The analysis' events (AnalysisJobEvent), in (timestamp, event_id) order.

        A plain column query, not ORM objects: the report reads every event of the job.
        """
        with self._transaction() as session:
            rows = session.connection().execute(
                select(
                    EventRow.event_id,
                    EventRow.timestamp,
                    EventRow.source,
                    EventRow.asset_id,
                    EventRow.event_type,
                    EventRow.severity,
                    EventRow.actor,
                )
                .join(
                    AnalysisJobEventRow,
                    and_(
                        AnalysisJobEventRow.event_id == EventRow.event_id,
                        AnalysisJobEventRow.content_hash == EventRow.content_hash,
                    ),
                )
                .where(AnalysisJobEventRow.job_id == job_id)
            )
            events = [Event(*row) for row in rows]
        return tuple(sorted(events, key=lambda e: (e.timestamp, e.event_id)))

    # --- results ----------------------------------------------------------------------------

    def save_results(
        self,
        job_id: str,
        correlation: CorrelationResult,
        risk: RiskResult,
        now: datetime | None = None,
    ) -> None:
        """Transaction 2 (§4 step 12): all results and ``completed`` together, or nothing."""
        with self._transaction() as session:
            # Checked first: the evidence keys (K-123) would otherwise refuse the rows of a job
            # that is not running with a foreign key error instead of the transition error.
            if _status(session, job_id) is not JobStatus.RUNNING:
                raise InvalidTransitionError("results need a running job")
            incident_rows = [
                _incident_values(job_id, incident, risk.incidents[incident.incident_no - 1])
                for incident in correlation.incidents
            ]
            incident_ids = _insert_returning_ids(session, IncidentRow, incident_rows)
            finding_rows = [
                _finding_values(
                    job_id,
                    number,
                    finding,
                    incident_ids[correlation.incident_of[number - 1] - 1],
                    risk.standalone_scores[number - 1],
                )
                for number, finding in enumerate(correlation.findings, start=1)
            ]
            finding_ids = _insert_returning_ids(session, FindingRow, finding_rows)
            evidence = [
                row
                for finding_id, finding in zip(finding_ids, correlation.findings, strict=True)
                for row in _evidence_values(job_id, finding_id, finding)
            ]
            if evidence:
                session.connection().execute(insert(_table(FindingEvidenceRow)), evidence)
            if correlation.relations:
                session.execute(
                    insert(FindingRelationRow),
                    [_relation_values(job_id, r, finding_ids) for r in correlation.relations],
                )
            breakdown = [
                row
                for incident_id, item in zip(incident_ids, risk.incidents, strict=True)
                for row in _breakdown_values(incident_id, item)
            ]
            if breakdown:
                session.execute(insert(RiskBreakdownRow), breakdown)
            _transition(
                session, job_id, JobStatus.RUNNING, JobStatus.COMPLETED, finished_at=_now(now)
            )

    def report_rows(self, job_id: str) -> int:
        """K-138: the rows a report reads: the analysis's events, findings, evidence rows and
        relations. Counted, not loaded (each count uses a key or index of its table, but the
        relations count reads the relation table, as ``load_analysis`` does)."""
        with self.engine.connect() as conn:
            counts = [
                conn.scalar(select(func.count()).select_from(model).where(column == job_id))
                for model, column in (
                    (AnalysisJobEventRow, AnalysisJobEventRow.job_id),
                    (FindingRow, FindingRow.job_id),
                    (FindingEvidenceRow, FindingEvidenceRow.job_id),
                    (FindingRelationRow, FindingRelationRow.job_id),
                )
            ]
        return sum(int(n or 0) for n in counts)

    def load_analysis(self, job_id: str) -> StoredAnalysis:
        """K-138: rows are read as plain column rows, not ORM objects. The values (and their
        column types) are the same; the identity map of tens of thousands of objects is not
        built (1,500 groups: 255 MiB to 149 MiB at the peak of this read, olcumler.md)."""
        with self._transaction() as session:
            job = session.get(AnalysisJobRow, job_id)
            if job is None:
                raise JobNotFoundError(job_id)
            incidents = session.execute(
                select(*IncidentRow.__table__.columns)
                .where(IncidentRow.job_id == job_id)
                .order_by(IncidentRow.incident_no)
            ).all()
            findings = session.execute(
                select(*FindingRow.__table__.columns)
                .where(FindingRow.job_id == job_id)
                .order_by(FindingRow.finding_no)
            ).all()
            incident_by_id = {row.id: row for row in incidents}
            number_by_id = {row.id: row.finding_no for row in findings}
            evidence: dict[int, dict[str, list[tuple[int, str]]]] = {
                row.id: {CONTRIBUTING: [], CONTEXT: []} for row in findings
            }
            for finding_id, event_id, role, position in session.execute(
                select(
                    FindingEvidenceRow.finding_id,
                    FindingEvidenceRow.event_id,
                    FindingEvidenceRow.role,
                    FindingEvidenceRow.position,
                )
                .join(FindingRow, FindingRow.id == FindingEvidenceRow.finding_id)
                .where(FindingRow.job_id == job_id)
            ):
                evidence[finding_id][role].append((position, event_id))
            relations = session.execute(
                select(*FindingRelationRow.__table__.columns).where(
                    FindingRelationRow.job_id == job_id
                )
            ).all()
            breakdown = {
                (row.incident_id, row.component): row
                for row in session.execute(
                    select(*RiskBreakdownRow.__table__.columns)
                    .join(IncidentRow, IncidentRow.id == RiskBreakdownRow.incident_id)
                    .where(IncidentRow.job_id == job_id)
                )
            }
            members: dict[int, list[int]] = {row.id: [] for row in incidents}
            for row in findings:
                members[row.incident_id].append(row.finding_no)

            correlation = CorrelationResult(
                findings=tuple(
                    _finding(row, incident_by_id[row.incident_id], evidence[row.id])
                    for row in findings
                ),
                incident_of=tuple(incident_by_id[row.incident_id].incident_no for row in findings),
                incidents=tuple(
                    Incident(
                        incident_no=row.incident_no,
                        actor=row.actor,
                        asset_id=row.asset_id,
                        finding_nos=tuple(sorted(members[row.id])),
                        first_ts=row.first_ts,
                        last_ts=row.last_ts,
                        event_count=row.event_count,
                    )
                    for row in incidents
                ),
                relations=tuple(
                    sorted(
                        (_relation(row, number_by_id) for row in relations),
                        key=lambda r: (r.finding_a, r.finding_b, _TYPE_ORDER[r.type]),
                    )
                ),
            )
            risk = RiskResult(
                risk_model_version=job.risk_model_version or "",
                incidents=tuple(_incident_risk(row, breakdown) for row in incidents),
                standalone_scores=tuple(row.standalone_score for row in findings),
            )
            return StoredAnalysis(
                correlation=correlation,
                risk=risk,
                window_counts=tuple(row.window_count for row in findings),
                windows_truncated=tuple(row.windows_truncated for row in findings),
            )


def _set_pragmas(dbapi_connection: sqlite3.Connection, record: ConnectionPoolEntry) -> None:
    """WAL, busy_timeout and foreign keys on every new connection (K-47)."""
    autocommit = dbapi_connection.autocommit
    dbapi_connection.autocommit = True
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()
    dbapi_connection.autocommit = autocommit


def _job_record(row: AnalysisJobRow) -> JobRecord:
    return JobRecord(
        job_id=row.job_id,
        status=JobStatus(row.status),
        created_at=row.created_at,
        started_at=row.started_at,
        finished_at=row.finished_at,
        error_code=row.error_code,
        error_detail=row.error_detail,
        dataset_hash=row.dataset_hash,
        rule_set_version=row.rule_set_version,
        risk_model_version=row.risk_model_version,
        config_hash=row.config_hash,
        batch_id=row.batch_id,
    )


def _table(model: type[Base]) -> Table:
    """The model's Core table, for inserts that skip the ORM bulk layer (same rows)."""
    table = model.__table__
    assert isinstance(table, Table)
    return table


def _now(now: datetime | None) -> datetime:
    return now if now is not None else datetime.now(UTC)


def _status(session: Session, job_id: str) -> JobStatus:
    status = session.scalar(select(AnalysisJobRow.status).where(AnalysisJobRow.job_id == job_id))
    if status is None:
        raise JobNotFoundError(job_id)
    return JobStatus(status)


def _transition(
    session: Session, job_id: str, current: JobStatus, new: JobStatus, **values: Any
) -> None:
    """K-95: only the allowed changes; the update is conditional on the current state."""
    if (current, new) not in JOB_TRANSITIONS:
        raise InvalidTransitionError(f"{current} -> {new}")
    changed = session.execute(
        update(AnalysisJobRow)
        .where(AnalysisJobRow.job_id == job_id, AnalysisJobRow.status == current)
        .values(status=new, **values)
    )
    if changed.rowcount != 1:  # type: ignore[attr-defined]
        raise InvalidTransitionError(f"job is not {current}")


def _insert_returning_ids(
    session: Session, model: type[IncidentRow] | type[FindingRow], rows: list[dict[str, Any]]
) -> list[int]:
    """Bulk insert; ids come back in parameter order (``sort_by_parameter_order``, K-99)."""
    if not rows:
        return []
    statement = insert(model).returning(model.id, sort_by_parameter_order=True)
    return list(session.execute(statement, rows).scalars())


# K-123: counts and the first NOTICE_FIRST items, read with SQLite's JSON functions so a
# listing does not turn a 100 000-item list into Python objects.
_NOTICES = text(
    "SELECT b.id, json_array_length(b.id_reuses), "
    "(SELECT json_group_array(v) FROM (SELECT json_extract(value, '$.event_id') AS v "
    "  FROM json_each(b.id_reuses) ORDER BY key LIMIT :n)), "
    "(SELECT COUNT(DISTINCT json_extract(value, '$.event_id')) FROM json_each(b.excluded_rows) "
    "  WHERE json_extract(value, '$.code') = :conflict), "
    "(SELECT json_group_array(json_array(v, json(ls))) FROM ("
    "  SELECT v, json_group_array(line) AS ls, MIN(line) AS first FROM ("
    "    SELECT json_extract(value, '$.event_id') AS v, json_extract(value, '$.line') AS line "
    "    FROM json_each(b.excluded_rows) WHERE json_extract(value, '$.code') = :conflict "
    "    ORDER BY line) GROUP BY v ORDER BY first LIMIT :n)), "
    "(SELECT COUNT(*) FROM json_each(b.excluded_rows) "
    "  WHERE json_extract(value, '$.severity') = :critical), "
    "(SELECT json_group_array(json(value)) FROM (SELECT value FROM json_each(b.excluded_rows) "
    "  WHERE json_extract(value, '$.severity') = :critical ORDER BY key LIMIT :n)), "
    "(SELECT json_group_array(json(value)) FROM (SELECT value FROM json_each(b.warnings) "
    "  WHERE json_extract(value, '$.code') = :invisible ORDER BY key)) "
    "FROM import_batch b WHERE b.id IN :ids"
).bindparams(bindparam("ids", expanding=True))
NOTICE_FIRST = 5


def _notices(session: Session, batch_ids: Sequence[int]) -> dict[int, BatchNotices]:
    params = {
        "ids": list(batch_ids),
        "n": NOTICE_FIRST,
        "conflict": RowIssueCode.ID_CONFLICT.value,
        "critical": MAX_SEVERITY,
        "invisible": WarningCode.INVISIBLE_CHARACTER.value,
    }
    out: dict[int, BatchNotices] = {}
    for (
        batch_id,
        reuses,
        reuse_first,
        conflicts,
        conflict_first,
        critical,
        critical_first,
        invisible,
    ) in session.execute(_NOTICES, params):
        out[batch_id] = BatchNotices(
            reuses,
            tuple(json.loads(reuse_first)),
            conflicts,
            tuple((event_id, tuple(lines)) for event_id, lines in json.loads(conflict_first)),
            critical,
            tuple(_excluded_row(r) for r in json.loads(critical_first)),
            tuple(_warning(w) for w in json.loads(invisible)),
        )
    return out


def _warning(w: Mapping[str, Any]) -> ImportWarning:
    """K-137: ``count`` and ``first`` exist only for INVISIBLE_CHARACTER (older rows: none)."""
    return ImportWarning(
        WarningCode(w["code"]), w["field"], w.get("count", 0), tuple(w.get("first", ()))
    )


def _warning_values(w: ImportWarning) -> dict[str, Any]:
    values: dict[str, Any] = {"code": w.code.value, "field": w.field}
    if w.code is WarningCode.INVISIBLE_CHARACTER:
        values |= {"count": w.count, "first": list(w.first)}
    return values


def _excluded_row(r: Mapping[str, Any]) -> ExcludedRow:
    return ExcludedRow(
        r["line"], r["event_id"], RowIssueCode(r["code"]), r["severity"], r["actor"], r["asset_id"]
    )


def _batch_values(record: ImportRecord) -> dict[str, Any]:
    c = record.counters
    issues = [
        {
            "line": i.line,
            "event_id": i.event_id,
            "field": i.field,
            "code": i.code.value,
            "kind": "conflict" if i.code is RowIssueCode.ID_CONFLICT else "invalid",
        }
        for i in record.row_issues
    ]
    return {
        "filename": record.filename,
        "format": record.file_format.value,
        "size_bytes": record.size_bytes,
        "new_events": c.new_events,
        "reused_events": c.reused_events,
        "duplicate_rows": c.duplicate_rows,
        "invalid_rows": c.invalid_rows,
        "conflict_rows": c.conflict_rows,
        "warning_count": len(record.warnings),
        "converted_timestamp_count": record.converted_timestamp_count,
        "row_issues": issues,
        "warnings": [_warning_values(w) for w in record.warnings],
        "id_reuses": [{"line": r.line, "event_id": r.event_id} for r in record.id_reuses],
        "excluded_rows": [
            {
                "line": r.line,
                "event_id": r.event_id,
                "code": r.code.value,
                "severity": r.severity,
                "actor": r.actor,
                "asset_id": r.asset_id,
            }
            for r in record.excluded_rows
        ],
    }


def _event_values(event: Event, hashes: Mapping[str, str], batch_id: int) -> dict[str, Any]:
    return {
        "event_id": event.event_id,
        "timestamp": event.timestamp,
        "source": event.source,
        "asset_id": event.asset_id,
        "event_type": event.event_type,
        "severity": event.severity,
        "actor": event.actor,
        "content_hash": hashes[event.event_id],
        "first_batch_id": batch_id,
    }


def _incident_values(job_id: str, incident: Incident, risk: IncidentRisk) -> dict[str, Any]:
    return {
        "job_id": job_id,
        "incident_no": incident.incident_no,
        "actor": incident.actor,
        "asset_id": incident.asset_id,
        "first_ts": incident.first_ts,
        "last_ts": incident.last_ts,
        "event_count": incident.event_count,
        "score": risk.score,
        "level": risk.level.value,
    }


def _window_json(window: Window) -> dict[str, Any]:
    return {
        "first_event_id": window.first_event_id,
        "last_event_id": window.last_event_id,
        "first_ts": format_utc(window.first_ts),
        "last_ts": format_utc(window.last_ts),
        "count": window.count,
    }


def _finding_values(
    job_id: str, number: int, finding: Finding, incident_id: int, standalone: Decimal
) -> dict[str, Any]:
    kept = stored_windows(finding.windows)
    return {
        "job_id": job_id,
        "finding_no": number,
        "incident_id": incident_id,
        "plugin_name": finding.plugin_name,
        "plugin_version": finding.plugin_version,
        "signal_type": finding.signal.type.value,
        "signal_n": finding.signal.n,
        "description": finding.description,
        "windows": [_window_json(w) for w in kept],
        "window_count": len(finding.windows),
        "windows_truncated": len(kept) < len(finding.windows),
        "missing_context": list(finding.missing_context),
        "importance": finding.importance,
        "standalone_score": standalone,
    }


def _evidence_values(job_id: str, finding_id: int, finding: Finding) -> Iterator[dict[str, Any]]:
    for role, ids in (
        (CONTRIBUTING, finding.contributing_event_ids),
        (CONTEXT, finding.context_event_ids),
    ):
        for position, event_id in enumerate(ids):
            yield {
                "finding_id": finding_id,
                "job_id": job_id,  # K-123: the finding's own job; the database checks it
                "event_id": event_id,
                "role": role,
                "position": position,
            }


def _relation_values(
    job_id: str, relation: FindingRelation, finding_ids: list[int]
) -> dict[str, Any]:
    shared = relation.type is RelationType.SHARED_EVIDENCE
    return {
        "job_id": job_id,
        "finding_a_id": finding_ids[relation.finding_a - 1],
        "finding_b_id": finding_ids[relation.finding_b - 1],
        "relation_type": relation.type.value,
        "merges": relation.merges,
        "shared_event_ids": list(relation.shared_event_ids) if shared else None,
        "gap_seconds": relation.gap_seconds,
    }


def _breakdown_values(incident_id: int, risk: IncidentRisk) -> Iterator[dict[str, Any]]:
    for name, component, without in (
        ("S", risk.s, risk.score_without_s),
        ("F", risk.f, risk.score_without_f),
        ("Q", risk.q, risk.score_without_q),
    ):
        yield {
            "incident_id": incident_id,
            "component": name,
            "value": component.value,
            "contributing_event_ids": list(component.contributing),
            "context_event_ids": list(component.context),
            "score_without_component": without,
        }


# K-138: the helpers below read column rows (``Row``) with the names of the ORM attributes.
type _Columns = Row[Any]


def _finding(
    row: _Columns, incident: _Columns, evidence: dict[str, list[tuple[int, str]]]
) -> Finding:
    return Finding(
        plugin_name=row.plugin_name,
        plugin_version=row.plugin_version,
        actor=incident.actor,
        asset_id=incident.asset_id,
        signal=Signal(SignalType(row.signal_type), row.signal_n),
        contributing_event_ids=tuple(e for _, e in sorted(evidence[CONTRIBUTING])),
        context_event_ids=tuple(e for _, e in sorted(evidence[CONTEXT])),
        windows=tuple(
            Window(
                w["first_event_id"],
                w["last_event_id"],
                _parse_ts(w["first_ts"]),
                _parse_ts(w["last_ts"]),
                w["count"],
            )
            for w in row.windows
        ),
        description=row.description,
        missing_context=tuple(row.missing_context),
        importance=row.importance,
    )


def _parse_ts(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)


def _relation(row: _Columns, number_by_id: Mapping[int, int]) -> FindingRelation:
    return FindingRelation(
        finding_a=number_by_id[row.finding_a_id],
        finding_b=number_by_id[row.finding_b_id],
        type=RelationType(row.relation_type),
        merges=row.merges,
        shared_event_ids=tuple(row.shared_event_ids or ()),
        gap_seconds=row.gap_seconds,
    )


def _incident_risk(row: _Columns, breakdown: Mapping[tuple[int, str], _Columns]) -> IncidentRisk:
    def component(name: str) -> ComponentEvidence:
        item = breakdown[(row.id, name)]
        return ComponentEvidence(
            item.value, tuple(item.contributing_event_ids), tuple(item.context_event_ids)
        )

    return IncidentRisk(
        incident_no=row.incident_no,
        score=row.score,
        level=RiskLevel(row.level),
        s=component("S"),
        f=component("F"),
        q=component("Q"),
        score_without_s=breakdown[(row.id, "S")].score_without_component,
        score_without_f=breakdown[(row.id, "F")].score_without_component,
        score_without_q=breakdown[(row.id, "Q")].score_without_component,
    )
