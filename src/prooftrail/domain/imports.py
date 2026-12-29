"""Import results shared by ingest, persistence and reporting (K-27, K-42, K-68)."""

from collections.abc import Mapping
from dataclasses import dataclass

from prooftrail.domain.codes import FileFormat, RowIssueCode, WarningCode
from prooftrail.domain.events import Event


@dataclass(frozen=True, slots=True)
class Counters:
    """Each data row is counted exactly once (K-27)."""

    new_events: int = 0
    reused_events: int = 0
    duplicate_rows: int = 0
    invalid_rows: int = 0
    conflict_rows: int = 0

    @property
    def total(self) -> int:
        return (
            self.new_events
            + self.reused_events
            + self.duplicate_rows
            + self.invalid_rows
            + self.conflict_rows
        )


@dataclass(frozen=True, slots=True)
class RowIssue:
    """One problem in one row. No raw row content is kept (K-42).

    ``event_id`` is None when it cannot be read as valid text (K-74); ``field`` is None for
    MALFORMED_ROW and ID_CONFLICT (K-68).
    """

    line: int
    event_id: str | None
    field: str | None
    code: RowIssueCode


@dataclass(frozen=True, slots=True)
class IdReuse:
    """K-123: the id is stored with other content (from another file); this file's event, a
    new version, was used. The stored event does not change."""

    line: int  # the first line of this event in the file
    event_id: str


@dataclass(frozen=True, slots=True)
class ExcludedRow:
    """K-123, K-42: a row left out of the analysis, kept so that a critical one stays visible.

    Conflicting rows (ID_CONFLICT) and invalid rows whose severity reads as 4. The values are
    normalized; a value that could not be read is None.
    """

    line: int
    event_id: str | None
    code: RowIssueCode  # ID_CONFLICT, or the row's first invalid field code
    severity: int | None
    actor: str | None
    asset_id: str | None


@dataclass(frozen=True, slots=True)
class ImportWarning:
    code: WarningCode
    field: str | None = None
    # K-137 (INVISIBLE_CHARACTER only): distinct values with an invisible character in the
    # field, and the first of them in (timestamp, event_id) order, as stored (not visible form)
    count: int = 0
    first: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ImportRecord:
    """What persistence stores in transaction 1 (§4 step 8, K-96).

    Persistence may import only the domain (§3.3), so core builds this from the ingest result.
    """

    filename: str
    file_format: FileFormat
    size_bytes: int
    counters: Counters
    row_issues: tuple[RowIssue, ...]
    warnings: tuple[ImportWarning, ...]
    converted_timestamp_count: int
    dataset_hash: str
    new_events: tuple[Event, ...]
    content_hashes: Mapping[str, str]  # every event of the analysis (new + reused)
    event_ids: tuple[str, ...]  # the analysis' events: new + reused (AnalysisJobEvent)
    id_reuses: tuple[IdReuse, ...] = ()  # K-123
    excluded_rows: tuple[ExcludedRow, ...] = ()  # K-123
