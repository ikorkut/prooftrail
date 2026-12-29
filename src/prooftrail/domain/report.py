"""Report input built by core from stored records (K-109). Reporting imports only the domain."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from prooftrail.domain.codes import FileFormat, RiskLevel
from prooftrail.domain.correlation import CorrelationResult
from prooftrail.domain.events import Event
from prooftrail.domain.imports import Counters, ExcludedRow, IdReuse, ImportWarning, RowIssue
from prooftrail.domain.risk import RiskResult


class ReportFormat(StrEnum):
    JSON = "json"
    CSV = "csv"


class CsvTable(StrEnum):
    """The CSV tables (K-116; the sixth, K-137); the API's ``table`` parameter, default
    ``findings``."""

    SUMMARY = "summary"
    FINDINGS = "findings"
    EVIDENCE = "evidence"
    RELATIONS = "relations"
    ISSUES = "issues"
    INVISIBLE_CHARACTERS = "invisible_characters"  # K-137: empty when there are none


@dataclass(frozen=True, slots=True)
class ComponentLevels:
    """Levels of the "had it not been" scores, set by core with the Risk Engine (K-109)."""

    without_s: RiskLevel
    without_f: RiskLevel
    without_q: RiskLevel


@dataclass(frozen=True, slots=True)
class ReportInput:
    """Everything a report shows; nothing in it is computed again by reporting (K-110)."""

    job_id: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    dataset_hash: str
    rule_set_version: str
    risk_model_version: str
    config_hash: str
    filename: str
    file_format: FileFormat
    size_bytes: int
    counters: Counters
    row_issues: tuple[RowIssue, ...]
    warnings: tuple[ImportWarning, ...]
    converted_timestamp_count: int
    events: tuple[Event, ...]  # the analysis' events, (timestamp, event_id) order
    correlation: CorrelationResult  # findings carry the stored (K-83) window list
    risk: RiskResult
    window_counts: tuple[int, ...]  # [k - 1] for finding number k
    windows_truncated: tuple[bool, ...]
    levels_without: tuple[ComponentLevels, ...]  # [k - 1] for incident number k
    id_reuses: tuple[IdReuse, ...] = ()  # K-123: ids stored with other content
    excluded_rows: tuple[ExcludedRow, ...] = ()  # K-123: conflicts and critical invalid rows
