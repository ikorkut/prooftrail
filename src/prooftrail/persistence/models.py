"""Tables (ARCHITECTURE §7; K-01, K-05, K-13, K-55, K-60, K-83, K-97, K-123).

Created with ``create_all``; no migration tool (K-20). Foreign keys are enforced with
``PRAGMA foreign_keys=ON`` on every connection (K-47).
"""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from prooftrail.persistence.types import DecimalText, UtcText


class Base(DeclarativeBase):
    pass


class EventRow(Base):
    """Never updated (§7). The identity is event_id + content_hash (K-123): the same id may
    be stored with several contents, each from the file that brought it.

    WITHOUT ROWID: the key lookup itself holds the row; with a rowid table every lookup through
    the two-column key descends the key index and then the table (measured: the incident list
    on 175 thousand evidence events took 0.30 -> 0.68 s before this, K-123)."""

    __tablename__ = "event"
    __table_args__ = ({"sqlite_with_rowid": False},)
    event_id: Mapped[str] = mapped_column(String, primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(UtcText)
    source: Mapped[str] = mapped_column(String)
    asset_id: Mapped[str] = mapped_column(String)
    event_type: Mapped[str] = mapped_column(String)
    severity: Mapped[int] = mapped_column(Integer)
    actor: Mapped[str] = mapped_column(String)
    content_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    first_batch_id: Mapped[int] = mapped_column(ForeignKey("import_batch.id"))


class ImportBatchRow(Base):
    __tablename__ = "import_batch"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str] = mapped_column(String)
    format: Mapped[str] = mapped_column(String(4))
    size_bytes: Mapped[int] = mapped_column(Integer)
    new_events: Mapped[int] = mapped_column(Integer)
    reused_events: Mapped[int] = mapped_column(Integer)
    duplicate_rows: Mapped[int] = mapped_column(Integer)
    invalid_rows: Mapped[int] = mapped_column(Integer)
    conflict_rows: Mapped[int] = mapped_column(Integer)
    warning_count: Mapped[int] = mapped_column(Integer)
    converted_timestamp_count: Mapped[int] = mapped_column(Integer)
    row_issues: Mapped[list[Any]] = mapped_column(JSON)  # line, event_id, field, code, kind
    warnings: Mapped[list[Any]] = mapped_column(JSON)  # code, field (K-97)
    id_reuses: Mapped[list[Any]] = mapped_column(JSON)  # line, event_id (K-123)
    # line, event_id, code, severity, actor, asset_id (K-123, K-42)
    excluded_rows: Mapped[list[Any]] = mapped_column(JSON)


class AnalysisJobRow(Base):
    __tablename__ = "analysis_job"
    job_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batch.id"))
    status: Mapped[str] = mapped_column(String(9))
    created_at: Mapped[datetime] = mapped_column(UtcText)
    started_at: Mapped[datetime | None] = mapped_column(UtcText)
    finished_at: Mapped[datetime | None] = mapped_column(UtcText)
    error_code: Mapped[str | None] = mapped_column(String)
    error_detail: Mapped[str | None] = mapped_column(String)
    dataset_hash: Mapped[str | None] = mapped_column(String(64))
    rule_set_version: Mapped[str | None] = mapped_column(String)
    risk_model_version: Mapped[str | None] = mapped_column(String)
    config_hash: Mapped[str | None] = mapped_column(String(64))


class AnalysisJobEventRow(Base):
    """One version of each id per analysis (K-123): (job_id, event_id) is the key, and the
    content hash says which stored event it is."""

    __tablename__ = "analysis_job_event"
    __table_args__ = (
        ForeignKeyConstraint(
            ["event_id", "content_hash"], ["event.event_id", "event.content_hash"]
        ),
        {"sqlite_with_rowid": False},  # the (job, id) lookup gives the content hash (see event)
    )
    job_id: Mapped[str] = mapped_column(ForeignKey("analysis_job.job_id"), primary_key=True)
    event_id: Mapped[str] = mapped_column(String, primary_key=True)
    content_hash: Mapped[str] = mapped_column(String(64))


class IncidentRow(Base):
    __tablename__ = "incident"
    __table_args__ = (UniqueConstraint("job_id", "incident_no"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("analysis_job.job_id"))
    incident_no: Mapped[int] = mapped_column(Integer)
    actor: Mapped[str] = mapped_column(String)
    asset_id: Mapped[str] = mapped_column(String)
    first_ts: Mapped[datetime] = mapped_column(UtcText)
    last_ts: Mapped[datetime] = mapped_column(UtcText)
    event_count: Mapped[int] = mapped_column(Integer)
    score: Mapped[Decimal] = mapped_column(DecimalText)
    level: Mapped[str] = mapped_column(String(6))


class FindingRow(Base):
    __tablename__ = "finding"
    __table_args__ = (
        UniqueConstraint("job_id", "finding_no"),
        UniqueConstraint("id", "job_id"),  # target of finding_evidence's (finding, job) key
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("analysis_job.job_id"))
    finding_no: Mapped[int] = mapped_column(Integer)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incident.id"))
    plugin_name: Mapped[str] = mapped_column(String)
    plugin_version: Mapped[str] = mapped_column(String)
    signal_type: Mapped[str] = mapped_column(String(9))
    signal_n: Mapped[int | None] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(String)
    windows: Mapped[list[Any]] = mapped_column(JSON)  # K-83: first 100 by time + densest
    window_count: Mapped[int] = mapped_column(Integer)
    windows_truncated: Mapped[bool] = mapped_column()
    missing_context: Mapped[list[Any]] = mapped_column(JSON)
    importance: Mapped[str] = mapped_column(String)  # K-114
    standalone_score: Mapped[Decimal] = mapped_column(DecimalText)


class FindingEvidenceRow(Base):
    """K-13, K-123: the database enforces that evidence is an event of the finding's own
    analysis: (finding_id, job_id) must be the finding and its job, and (job_id, event_id)
    must be an event of that job."""

    __tablename__ = "finding_evidence"
    __table_args__ = (
        ForeignKeyConstraint(["finding_id", "job_id"], ["finding.id", "finding.job_id"]),
        ForeignKeyConstraint(
            ["job_id", "event_id"],
            ["analysis_job_event.job_id", "analysis_job_event.event_id"],
        ),
    )
    finding_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(String, primary_key=True)
    job_id: Mapped[str] = mapped_column(String(36))
    role: Mapped[str] = mapped_column(String(12))  # contributing / context
    position: Mapped[int] = mapped_column(Integer)  # order within its role (K-97)


class FindingRelationRow(Base):
    __tablename__ = "finding_relation"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("analysis_job.job_id"))
    finding_a_id: Mapped[int] = mapped_column(ForeignKey("finding.id"))
    finding_b_id: Mapped[int] = mapped_column(ForeignKey("finding.id"))
    relation_type: Mapped[str] = mapped_column(String(26))
    merges: Mapped[bool] = mapped_column()
    shared_event_ids: Mapped[list[Any] | None] = mapped_column(JSON)  # shared_evidence only
    gap_seconds: Mapped[Decimal | None] = mapped_column(DecimalText)  # the other types


class RiskBreakdownRow(Base):
    __tablename__ = "risk_breakdown"
    incident_id: Mapped[int] = mapped_column(ForeignKey("incident.id"), primary_key=True)
    component: Mapped[str] = mapped_column(String(1), primary_key=True)  # S / F / Q
    value: Mapped[Decimal] = mapped_column(DecimalText)
    contributing_event_ids: Mapped[list[Any]] = mapped_column(JSON)
    context_event_ids: Mapped[list[Any]] = mapped_column(JSON)
    score_without_component: Mapped[Decimal] = mapped_column(DecimalText)
