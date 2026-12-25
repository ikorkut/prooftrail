"""Import results shared by ingest, persistence and reporting (K-27, K-42, K-68)."""

from dataclasses import dataclass

from prooftrail.domain.codes import RowIssueCode, WarningCode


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
class ImportWarning:
    code: WarningCode
    field: str | None = None
