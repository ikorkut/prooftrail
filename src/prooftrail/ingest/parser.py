"""Pre-check and parsing of an uploaded file (§4 steps 2 and 5)."""

from pathlib import Path

from prooftrail.domain import ExcludedRow, FileFormat, ImportWarning, RowIssue, WarningCode
from prooftrail.ingest.csv_reader import read_csv
from prooftrail.ingest.decoding import read_text
from prooftrail.ingest.json_reader import read_json
from prooftrail.ingest.models import ParsedFile, RawFile, ValidRow
from prooftrail.ingest.normalizer import display_field_name
from prooftrail.ingest.validator import critical_invalid, validate


def read_raw(path: Path, fmt: FileFormat) -> RawFile:
    text = read_text(path)
    return read_csv(text) if fmt is FileFormat.CSV else read_json(text)


def precheck(path: Path, fmt: FileFormat) -> None:
    """Raise FileRejectedError if the whole file must be refused at POST (K-26, K-54, K-77).

    Core runs this in a threadpool so the event loop is not blocked.
    """
    read_raw(path, fmt)


def parse_file(path: Path, fmt: FileFormat) -> ParsedFile:
    """Read, validate and normalize every row (§6.1 steps 1-2). No database access (K-51)."""
    raw = read_raw(path, fmt)
    valid: list[ValidRow] = []
    issues: list[RowIssue] = []
    critical: list[ExcludedRow] = []
    invalid_rows = 0
    for row in raw.rows:
        result = validate(row, fmt)
        if isinstance(result, ValidRow):
            valid.append(result)
        else:
            invalid_rows += 1
            issues.extend(result)
            excluded = critical_invalid(row, fmt, result)
            if excluded is not None:
                critical.append(excluded)
    warnings = [
        ImportWarning(WarningCode.EXTRA_FIELD, display_field_name(name))
        for name in sorted(raw.extra_fields)  # one per distinct full name (K-67, K-75)
    ]
    if not raw.rows:
        warnings.append(ImportWarning(WarningCode.NO_EVENTS))  # K-69
    return ParsedFile(
        format=fmt,
        data_row_count=len(raw.rows),
        valid_rows=tuple(valid),
        invalid_issues=tuple(issues),
        invalid_row_count=invalid_rows,
        warnings=tuple(warnings),
        critical_invalid=tuple(critical),
    )
