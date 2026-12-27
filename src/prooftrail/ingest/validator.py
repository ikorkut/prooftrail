"""Row validation and normalization (K-22…K-24, K-50, K-68, K-71…K-74).

All problems of a row are reported in schema order; the row counts once as invalid (K-68).
A malformed row reports only MALFORMED_ROW (K-68).
"""

import re
from datetime import datetime

from prooftrail.domain import (
    EVENT_FIELDS,
    MAX_SEVERITY,
    Event,
    ExcludedRow,
    FileFormat,
    RowIssue,
    RowIssueCode,
)
from prooftrail.ingest.hashing import content_hash
from prooftrail.ingest.json_reader import OversizedNumber
from prooftrail.ingest.models import RawRow, ValidRow
from prooftrail.ingest.normalizer import has_surrogate, normalize_text, parse_timestamp

_CSV_SEVERITY = re.compile(r"[0-4]", re.ASCII)  # K-73: exactly one ASCII digit 0-4
_ABSENT = object()


def validate(row: RawRow, fmt: FileFormat) -> ValidRow | tuple[RowIssue, ...]:
    if row.malformed:
        return (RowIssue(row.line, None, None, RowIssueCode.MALFORMED_ROW),)
    texts: dict[str, str] = {}
    severity: int | None = None
    moment: datetime | None = None
    converted = False
    problems: list[tuple[str, RowIssueCode]] = []
    for name in EVENT_FIELDS:
        value = row.values.get(name, _ABSENT)
        if name == "severity":
            checked_severity = _severity(value, fmt)
            if isinstance(checked_severity, RowIssueCode):
                problems.append((name, checked_severity))
            else:
                severity = checked_severity
            continue
        checked = _text(value)
        if isinstance(checked, RowIssueCode):
            problems.append((name, checked))
            continue
        if name == "timestamp":
            parsed = parse_timestamp(checked)
            if parsed is None:
                problems.append((name, RowIssueCode.INVALID_TIMESTAMP))
                continue
            moment, converted = parsed
        texts[name] = checked
    if problems or severity is None or moment is None:
        # K-74: event_id only if it was read as valid text; otherwise null.
        event_id = texts.get("event_id")
        return tuple(RowIssue(row.line, event_id, name, code) for name, code in problems)
    event = Event(
        event_id=texts["event_id"],
        timestamp=moment,
        source=texts["source"],
        asset_id=texts["asset_id"],
        event_type=texts["event_type"],
        severity=severity,
        actor=texts["actor"],
    )
    return ValidRow(row.line, event, content_hash(event), converted)


def critical_invalid(
    row: RawRow, fmt: FileFormat, issues: tuple[RowIssue, ...]
) -> ExcludedRow | None:
    """K-123: an invalid row whose severity still reads as 4 (another field is invalid).

    The row stays invalid and out of the analysis; this only keeps it visible. A malformed
    row is not read further (K-68).
    """
    if row.malformed or not issues:
        return None
    if _severity(row.values.get("severity", _ABSENT), fmt) != MAX_SEVERITY:
        return None

    def readable(name: str) -> str | None:
        value = _text(row.values.get(name, _ABSENT))
        return None if isinstance(value, RowIssueCode) else value

    return ExcludedRow(
        line=row.line,
        event_id=issues[0].event_id,
        code=issues[0].code,
        severity=MAX_SEVERITY,
        actor=readable("actor"),
        asset_id=readable("asset_id"),
    )


def _text(value: object) -> str | RowIssueCode:
    if value is _ABSENT or value is None:
        return RowIssueCode.MISSING_VALUE
    if not isinstance(value, str) or has_surrogate(value):
        return RowIssueCode.INVALID_TYPE  # K-68, K-71
    text = normalize_text(value)
    return text if text else RowIssueCode.MISSING_VALUE


def _severity(value: object, fmt: FileFormat) -> int | RowIssueCode:
    if value is _ABSENT or value is None:
        return RowIssueCode.MISSING_VALUE
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return RowIssueCode.MISSING_VALUE
        if fmt is FileFormat.CSV and _CSV_SEVERITY.fullmatch(stripped):
            return int(stripped)
        return RowIssueCode.INVALID_SEVERITY  # JSON "2" is invalid (K-23)
    if isinstance(value, bool | OversizedNumber):
        return RowIssueCode.INVALID_SEVERITY
    if isinstance(value, int) and 0 <= value <= 4:
        return value
    return RowIssueCode.INVALID_SEVERITY
