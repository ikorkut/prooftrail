"""Ingest rules not covered by the acceptance fixtures (K-70…K-77, K-22, K-23, K-68)."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from prooftrail.domain import FileErrorCode, FileFormat, RowIssueCode, WarningCode
from prooftrail.ingest import (
    FileRejectedError,
    IngestResult,
    classify,
    content_hash,
    dataset_hash,
    parse_file,
    precheck,
)
from prooftrail.ingest.normalizer import display_field_name, parse_timestamp

HEADER = "event_id,timestamp,source,asset_id,event_type,severity,actor"
ROW = "E1,2026-01-01T10:00:00Z,auth,LAB-01,login_failed,2,u1"
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "inputs"


def record(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "event_id": "E1",
        "timestamp": "2026-01-01T10:00:00Z",
        "source": "auth",
        "asset_id": "LAB-01",
        "event_type": "login_failed",
        "severity": 2,
        "actor": "u1",
    }
    base.update(overrides)
    return base


def write(tmp_path: Path, name: str, content: str | bytes) -> Path:
    path = tmp_path / name
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


def ingest(path: Path) -> IngestResult:
    fmt = FileFormat(path.suffix.lstrip("."))
    precheck(path, fmt)
    return classify(parse_file(path, fmt), {})


def ingest_csv(tmp_path: Path, text: str) -> IngestResult:
    return ingest(write(tmp_path, "f.csv", text))


def ingest_json(tmp_path: Path, raw: str) -> IngestResult:
    return ingest(write(tmp_path, "f.json", raw))


def rejected(path: Path) -> FileErrorCode:
    with pytest.raises(FileRejectedError) as excinfo:
        precheck(path, FileFormat(path.suffix.lstrip(".")))
    return excinfo.value.code


def codes(result: IngestResult) -> list[tuple[int, str | None, RowIssueCode]]:
    return [(i.line, i.field, i.code) for i in result.row_issues]


# --- K-70: CSV header, long cells, quoted line breaks, blank lines -----------------------


def test_csv_repeated_required_column_rejects_file(tmp_path: Path) -> None:
    path = write(tmp_path, "f.csv", HEADER + ",actor\n" + ROW + ",u2\n")
    assert rejected(path) == FileErrorCode.INVALID_FILE


def test_csv_repeated_extra_column_is_one_warning(tmp_path: Path) -> None:
    result = ingest_csv(tmp_path, HEADER + ",note,note\n" + ROW + ",a,b\n")
    assert result.counters.new_events == 1
    assert [(w.code, w.field) for w in result.warnings] == [(WarningCode.EXTRA_FIELD, "note")]


def test_csv_header_names_are_trimmed_case_kept(tmp_path: Path) -> None:
    header = " event_id , timestamp,source,asset_id,event_type,severity,actor "
    assert ingest_csv(tmp_path, header + "\n" + ROW + "\n").counters.new_events == 1
    path = write(tmp_path, "upper.csv", HEADER.replace("actor", "Actor") + "\n" + ROW + "\n")
    assert rejected(path) == FileErrorCode.MISSING_COLUMNS


def test_csv_long_cell_is_valid(tmp_path: Path) -> None:
    actor = "a" * 200_000  # above the csv module's default 131072 limit
    result = ingest_csv(tmp_path, f"{HEADER}\n{ROW[:-2]}{actor}\n")
    assert result.counters.new_events == 1
    assert result.new_events[0].actor == actor


def test_csv_quoted_line_break_keeps_line_numbers(tmp_path: Path) -> None:
    text = (
        f"{HEADER}\n"
        'E1,2026-01-01T10:00:00Z,auth,LAB-01,login_failed,2,"line one\nline two"\n'
        "E2,2026-01-01T10:01:00Z,auth,LAB-01,login_failed,9,u1\n"
    )
    result = ingest_csv(tmp_path, text)
    assert result.new_events[0].actor == "line one\nline two"
    assert codes(result) == [(4, "severity", RowIssueCode.INVALID_SEVERITY)]


def test_csv_blank_lines_are_not_rows(tmp_path: Path) -> None:
    text = f"{HEADER}\n{ROW}\n\nE2,bad,auth,LAB-01,login_failed,2,u1\n\n"
    result = ingest_csv(tmp_path, text)
    assert result.counters.total == 2
    assert codes(result) == [(4, "timestamp", RowIssueCode.INVALID_TIMESTAMP)]


def test_csv_malformed_row_reports_only_malformed(tmp_path: Path) -> None:
    result = ingest_csv(tmp_path, f"{HEADER}\nE1,bad,auth,LAB-01,login_failed,9,u1,extra\n")
    assert [(i.line, i.event_id, i.field, i.code) for i in result.row_issues] == [
        (2, None, None, RowIssueCode.MALFORMED_ROW)
    ]
    assert result.counters.invalid_rows == 1


def test_csv_not_utf8_rejects_file(tmp_path: Path) -> None:
    path = write(tmp_path, "f.csv", (HEADER + "\nE1,").encode() + b"\xed\xa0\x80\n")
    assert rejected(path) == FileErrorCode.INVALID_FILE


def test_csv_bom_is_tolerated(tmp_path: Path) -> None:
    path = write(tmp_path, "f.csv", "\ufeff" + HEADER + "\n" + ROW + "\n")
    assert ingest(path).counters.new_events == 1


# --- K-73: CSV severity is exactly one ASCII digit 0-4 ----------------------------------


@pytest.mark.parametrize("cell", ["0", "4", " 2 ", '" 3 "'])
def test_csv_severity_valid(tmp_path: Path, cell: str) -> None:
    result = ingest_csv(tmp_path, f"{HEADER}\nE1,2026-01-01T10:00:00Z,auth,LAB-01,x,{cell},u1\n")
    assert result.counters.new_events == 1


@pytest.mark.parametrize("cell", ["02", "5", "-1", "+2", "2.0", "22", "\u00b2", "\u0662", "two"])
def test_csv_severity_invalid(tmp_path: Path, cell: str) -> None:
    result = ingest_csv(tmp_path, f"{HEADER}\nE1,2026-01-01T10:00:00Z,auth,LAB-01,x,{cell},u1\n")
    assert codes(result) == [(2, "severity", RowIssueCode.INVALID_SEVERITY)]


@pytest.mark.parametrize("cell", ["", "   "])
def test_csv_severity_empty_is_missing(tmp_path: Path, cell: str) -> None:
    result = ingest_csv(tmp_path, f"{HEADER}\nE1,2026-01-01T10:00:00Z,auth,LAB-01,x,{cell},u1\n")
    assert codes(result) == [(2, "severity", RowIssueCode.MISSING_VALUE)]


# --- K-71: JSON structure, duplicate keys, huge numbers, surrogates --------------------


def test_json_non_object_record_is_malformed(tmp_path: Path) -> None:
    result = ingest_json(tmp_path, json.dumps([record(), 7, "x", [1]]))
    assert [i.code for i in result.row_issues] == [RowIssueCode.MALFORMED_ROW] * 3
    assert [i.line for i in result.row_issues] == [2, 3, 4]
    assert all(i.event_id is None and i.field is None for i in result.row_issues)


def test_json_repeated_required_key_is_malformed(tmp_path: Path) -> None:
    raw = '[{"event_id": "E1", "actor": "u1", "actor": "u2", "timestamp": "2026-01-01T10:00:00Z",'
    raw += ' "source": "auth", "asset_id": "LAB-01", "event_type": "x", "severity": 2}]'
    result = ingest_json(tmp_path, raw)
    assert codes(result) == [(1, None, RowIssueCode.MALFORMED_ROW)]


def test_json_repeated_extra_key_is_one_warning(tmp_path: Path) -> None:
    raw = json.dumps([record()])[:-2] + ', "note": 1, "note": 2}]'
    result = ingest_json(tmp_path, raw)
    assert result.counters.new_events == 1
    assert [(w.code, w.field) for w in result.warnings] == [(WarningCode.EXTRA_FIELD, "note")]


@pytest.mark.parametrize("digits", ["9" * 5000, "-" + "9" * 5000])
def test_json_huge_integer(tmp_path: Path, digits: str) -> None:
    """K-71: no ValueError; the value is invalid only where the contract needs it."""
    rows = [
        json.dumps(record(event_id="E1", extra="@")).replace('"@"', digits),
        json.dumps(record(event_id="E2", severity="@")).replace('"@"', digits),
        json.dumps(record(event_id="E3", actor="@")).replace('"@"', digits),
    ]
    result = ingest_json(tmp_path, "[" + ",".join(rows) + "]")
    assert result.counters.new_events == 1
    assert codes(result) == [
        (2, "severity", RowIssueCode.INVALID_SEVERITY),
        (3, "actor", RowIssueCode.INVALID_TYPE),
    ]


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity", "1e999", "2.0", "true"])
def test_json_non_integer_severity(tmp_path: Path, literal: str) -> None:
    raw = json.dumps([record(severity=0)]).replace('"severity": 0', f'"severity": {literal}')
    assert codes(ingest_json(tmp_path, raw)) == [(1, "severity", RowIssueCode.INVALID_SEVERITY)]


def test_json_surrogate_in_text_field_is_invalid_type(tmp_path: Path) -> None:
    raw = json.dumps([record(actor="u1\ud800")])  # json.dumps escapes it as \ud800
    assert codes(ingest_json(tmp_path, raw)) == [(1, "actor", RowIssueCode.INVALID_TYPE)]


def test_json_surrogate_in_event_id_gives_null_event_id(tmp_path: Path) -> None:
    """K-74: the bad character does not reach the report."""
    result = ingest_json(tmp_path, json.dumps([record(event_id="E\ud800", severity=9)]))
    assert [(i.event_id, i.field, i.code) for i in result.row_issues] == [
        (None, "event_id", RowIssueCode.INVALID_TYPE),
        (None, "severity", RowIssueCode.INVALID_SEVERITY),
    ]


def test_json_surrogate_in_extra_key_is_escaped_in_warning(tmp_path: Path) -> None:
    raw = json.dumps([record()])[:-2] + ', "n\\ud800": 1}]'
    result = ingest_json(tmp_path, raw)
    assert result.counters.new_events == 1
    (warning,) = result.warnings
    assert warning.field == "n\\ud800"
    assert warning.field.encode("utf-8")


def test_json_root_must_be_array(tmp_path: Path) -> None:
    assert rejected(write(tmp_path, "f.json", json.dumps(record()))) == FileErrorCode.INVALID_FILE


def test_json_depth_limit(tmp_path: Path) -> None:
    ok = "[" + json.dumps(record())[:-1] + ', "x": ' + "[" * 30 + "]" * 30 + "}]"  # depth 32
    assert ingest_json(tmp_path, ok).counters.new_events == 1
    deep = "[" + json.dumps(record())[:-1] + ', "x": ' + "[" * 31 + "]" * 31 + "}]"  # depth 33
    assert rejected(write(tmp_path, "deep.json", deep)) == FileErrorCode.INVALID_FILE


def test_json_brackets_inside_strings_do_not_count(tmp_path: Path) -> None:
    raw = json.dumps([record(actor="[[[[" * 20 + '"\\{')])
    assert ingest_json(tmp_path, raw).counters.new_events == 1


@pytest.mark.parametrize(
    ("value", "code"),
    [
        (None, RowIssueCode.MISSING_VALUE),
        ("", RowIssueCode.MISSING_VALUE),
        ("   ", RowIssueCode.MISSING_VALUE),
        (7, RowIssueCode.INVALID_TYPE),
        (["u1"], RowIssueCode.INVALID_TYPE),
        ({"a": 1}, RowIssueCode.INVALID_TYPE),
        (True, RowIssueCode.INVALID_TYPE),
    ],
)
def test_json_text_field_types(tmp_path: Path, value: object, code: RowIssueCode) -> None:
    assert codes(ingest_json(tmp_path, json.dumps([record(actor=value)]))) == [(1, "actor", code)]


def test_json_missing_key_and_empty_severity(tmp_path: Path) -> None:
    rec = record(severity="")
    del rec["source"]
    assert codes(ingest_json(tmp_path, json.dumps([rec]))) == [
        (1, "source", RowIssueCode.MISSING_VALUE),
        (1, "severity", RowIssueCode.MISSING_VALUE),
    ]


def test_all_row_problems_in_schema_order(tmp_path: Path) -> None:
    rec = record(actor="", severity=9, timestamp="bad", source=1)
    assert codes(ingest_json(tmp_path, json.dumps([rec]))) == [
        (1, "timestamp", RowIssueCode.INVALID_TIMESTAMP),
        (1, "source", RowIssueCode.INVALID_TYPE),
        (1, "severity", RowIssueCode.INVALID_SEVERITY),
        (1, "actor", RowIssueCode.MISSING_VALUE),
    ]


# --- K-72: timestamps ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "0001-01-01T00:00:00+03:00",  # leaves the datetime range in UTC
        "9999-12-31T23:00:00-03:00",
        "2026-01-01T10:00:00+99:99",
        "2026-01-01T10:00:00+24:00",
        "2026-01-01T10:00:00+23:60",
        "2026-01-01T24:00:00Z",
        "2026-01-01T10:00:60Z",
        "2026-02-30T10:00:00Z",
        "0000-01-01T10:00:00Z",
        "2026-01-01T10:00:00z",
        "2026-01-01t10:00:00Z",
        "2026-01-01 10:00:00Z",
        "2026-01-01T10:00:00+0300",
        "2026-01-01T10:00Z",
        "2026-01-01T10:00:00",
        "2026-01-01",
        "2026-01-01T10:00:00.1234567Z",
        "\uff12\uff10\uff12\uff16-01-01T10:00:00Z",  # full-width digits
        "\u0662\u0660\u0662\u0666-01-01T10:00:00Z",  # Arabic-Indic digits
        "2026-01-01T10:00:00Z ",  # internal value is trimmed before this; raw space is invalid
    ],
)
def test_timestamp_invalid(text: str) -> None:
    assert parse_timestamp(text) is None


@pytest.mark.parametrize(
    ("text", "expected", "converted"),
    [
        ("2026-01-01T10:00:00Z", datetime(2026, 1, 1, 10, tzinfo=UTC), False),
        ("2026-01-01T10:00:00+00:00", datetime(2026, 1, 1, 10, tzinfo=UTC), False),
        ("2026-01-01T10:00:00-00:00", datetime(2026, 1, 1, 10, tzinfo=UTC), False),
        ("2026-01-01T15:30:00+05:30", datetime(2026, 1, 1, 10, tzinfo=UTC), True),
        ("2026-01-01T10:00:00.5Z", datetime(2026, 1, 1, 10, 0, 0, 500000, tzinfo=UTC), False),
        ("2026-01-02T09:59:00+23:59", datetime(2026, 1, 1, 10, tzinfo=UTC), True),
        ("9999-12-31T23:59:59.999999Z", datetime(9999, 12, 31, 23, 59, 59, 999999, UTC), False),
    ],
)
def test_timestamp_valid(text: str, expected: datetime, converted: bool) -> None:
    assert parse_timestamp(text) == (expected, converted)


def test_timestamp_whitespace_trimmed_in_file(tmp_path: Path) -> None:
    result = ingest_json(tmp_path, json.dumps([record(timestamp=" 2026-01-01T13:00:00+03:00 ")]))
    assert result.new_events[0].timestamp_text == "2026-01-01T10:00:00.000000Z"
    assert result.converted_timestamp_count == 1


# --- K-75: EXTRA_FIELD names ------------------------------------------------------------


def test_extra_field_name_truncated_but_counted_in_full(tmp_path: Path) -> None:
    long_a, long_b = "x" * 150 + "a", "x" * 150 + "b"
    result = ingest_csv(tmp_path, f"{HEADER},{long_a},{long_b}\n{ROW},1,2\n")
    assert [w.field for w in result.warnings] == ["x" * 100, "x" * 100]


def test_display_field_name_is_utf8_safe() -> None:
    assert display_field_name("a\ud800b") == "a\\ud800b"
    assert display_field_name("é" * 120) == "é" * 100


# --- K-76: hashes; K-02, K-03, K-27: classification ----------------------------------------


def test_content_hash_canonical_form() -> None:
    result = ingest(FIXTURES / "t03_e01_e03.csv")
    e01 = next(e for e in result.new_events if e.event_id == "E01")
    canonical = (
        '{"actor":"u1","asset_id":"LAB-01","event_id":"E01","event_type":"login_failed",'
        '"severity":2,"source":"auth","timestamp":"2026-01-01T10:00:00.000000Z"}'
    )
    assert content_hash(e01) == hashlib.sha256(canonical.encode()).hexdigest()


def test_dataset_hash_form_and_order() -> None:
    hashes = {"E2": "b", "E1": "a"}
    assert dataset_hash(hashes) == hashlib.sha256(b"E1:a\nE2:b").hexdigest()
    assert dataset_hash({}) == hashlib.sha256(b"").hexdigest()


def test_csv_and_json_give_identical_events() -> None:
    """T-01 (ingest part): same content in both formats, same hashes."""
    from_csv = ingest(FIXTURES / "guide_7rows.csv")
    from_json = ingest(FIXTURES / "guide_7rows.json")
    assert from_csv.new_events == from_json.new_events
    assert from_csv.content_hashes == from_json.content_hashes
    assert from_csv.dataset_hash == from_json.dataset_hash


def test_row_order_does_not_change_result() -> None:
    """T-13 (ingest part)."""
    base = ingest(FIXTURES / "guide_7rows.csv")
    shuffled = ingest(FIXTURES / "t13_guide_shuffled.csv")
    assert base.counters == shuffled.counters
    assert base.new_events == shuffled.new_events
    assert base.dataset_hash == shuffled.dataset_hash


def test_stored_hash_classification(tmp_path: Path) -> None:
    path = FIXTURES / "guide_7rows.csv"
    parsed = parse_file(path, FileFormat.CSV)
    first = classify(parsed, {})
    again = classify(parsed, {e: frozenset({h}) for e, h in first.content_hashes.items()})
    assert (again.counters.new_events, again.counters.reused_events) == (0, 5)
    assert again.dataset_hash == first.dataset_hash  # same events, same dataset (K-55)
    # K-123 (was: both copies of E05 conflict, K-27): E05 stored with other content is a new
    # version; its in-file copy is a duplicate, and the analysis is the same as on an empty store.
    other = classify(parsed, {"E05": frozenset({"0" * 64})})
    assert other.counters.conflict_rows == 0
    assert (other.counters.new_events, other.counters.reused_events) == (5, 0)
    assert other.counters.duplicate_rows == 1
    assert [(r.line, r.event_id) for r in other.id_reuses] == [(6, "E05")]
    assert other.events == first.events and other.dataset_hash == first.dataset_hash
