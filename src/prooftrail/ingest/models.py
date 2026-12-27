"""Intermediate results of the Data Collector."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from prooftrail.domain import (
    Counters,
    Event,
    ExcludedRow,
    FileFormat,
    IdReuse,
    ImportWarning,
    RowIssue,
)


@dataclass(frozen=True, slots=True)
class RawRow:
    """One data row as read from the file, before validation.

    ``values`` holds only the seven contract fields that are present. ``malformed`` marks a row
    whose fields cannot be mapped reliably (K-68, K-71).
    """

    line: int
    values: Mapping[str, object]
    malformed: bool = False


@dataclass(frozen=True, slots=True)
class RawFile:
    format: FileFormat
    rows: tuple[RawRow, ...]
    extra_fields: frozenset[str]  # raw names, counted in full (K-67, K-75)


@dataclass(frozen=True, slots=True)
class ValidRow:
    line: int
    event: Event
    content_hash: str
    converted: bool  # the timestamp had a non-zero offset (K-66)


@dataclass(frozen=True, slots=True)
class ParsedFile:
    """Steps 1-2 of §6.1: read, validate, normalize. No database knowledge (K-51)."""

    format: FileFormat
    data_row_count: int
    valid_rows: tuple[ValidRow, ...]
    invalid_issues: tuple[RowIssue, ...]
    invalid_row_count: int
    warnings: tuple[ImportWarning, ...]
    critical_invalid: tuple[ExcludedRow, ...] = ()  # K-123: invalid rows with severity 4

    @property
    def event_ids(self) -> frozenset[str]:
        """IDs whose stored hashes core must look up (§4 step 6)."""
        return frozenset(row.event.event_id for row in self.valid_rows)

    @property
    def converted_timestamp_count(self) -> int:
        return sum(row.converted for row in self.valid_rows)


@dataclass(frozen=True, slots=True)
class IngestResult:
    """Steps 3-6 of §6.1: classification against the stored hashes."""

    counters: Counters
    new_events: tuple[Event, ...]
    reused_events: tuple[Event, ...]
    row_issues: tuple[RowIssue, ...]
    warnings: tuple[ImportWarning, ...]
    converted_timestamp_count: int
    content_hashes: Mapping[str, str] = field(default_factory=dict)  # new + reused events
    dataset_hash: str = ""
    id_reuses: tuple[IdReuse, ...] = ()  # K-123: stored with other content, new version used
    excluded_rows: tuple[ExcludedRow, ...] = ()  # K-123: conflicts and critical invalid rows

    @property
    def events(self) -> tuple[Event, ...]:
        """Events of this analysis (new + reused), in (timestamp, event_id) order."""
        return tuple(
            sorted(
                self.new_events + self.reused_events,
                key=lambda e: (e.timestamp, e.event_id),
            )
        )
