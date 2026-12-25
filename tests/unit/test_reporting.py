"""Reporting: three layers from one input (K-109…K-113), E01-E04 full report, T-31, fixtures."""

import csv
import io
import json
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from prooftrail.core.report import report_input
from prooftrail.domain import format_utc
from prooftrail.persistence import Database
from prooftrail.reporting import (
    COLUMNS,
    CSV_CELL_LIMIT,
    build_report,
    cell,
    id_cell,
    render_csv,
    render_json,
)
from prooftrail.reporting import text as t
from tests.support import FIXTURES, expected_files, load_expected, run_with_database

REPORTS = FIXTURES / "expected" / "reports"
RECORD_TYPES = {"summary", "incident", "finding", "relation", "invalid_row", "conflict"}
# K-111: no attack or causality claim; K-110: an empty result is never called safe.
FORBIDDEN_WORDS = (
    "saldırı", "saldırgan", "ele geçir", "kaba kuvvet", "brute", "attack", "hack", "ihlal",
    "neden oldu", "yol açtı", "sonucunda", "çünkü", "kanıtlıyor", "güvenli", "sorun yok",
)  # fmt: skip


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(tmp_path / "prooftrail.db")
    database.create_schema()
    yield database
    database.close()


def report_of(db: Database, path: Path) -> tuple[dict[str, Any], bytes, str]:
    run = run_with_database(db, path)
    report = build_report(report_input(db, db.get_job(run.job_id)))
    return report, render_csv(report), run.job_id


def masked_csv(db: Database, data: bytes, job_id: str) -> bytes:
    job = db.get_job(job_id)
    data = data.replace(job_id.encode(), b"<job_id>")
    for moment in (job.created_at, job.started_at, job.finished_at):
        assert moment is not None
        data = data.replace(format_utc(moment).encode(), b"<time>")
    return data


def csv_rows(data: bytes) -> list[dict[str, str]]:
    assert data.startswith(b"\xef\xbb\xbf")  # BOM (K-112)
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline="")))
    assert rows and all(row["record_type"] in RECORD_TYPES for row in rows)
    return rows


def strings(node: object) -> Iterator[str]:
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for item in node.values():
            yield from strings(item)
    elif isinstance(node, list):
        for item in node:
            yield from strings(item)


# --- E01-E04: the full report, written before the code (K-46) ----------------------------


def test_e01_e04_json_report_matches_expected(db: Database) -> None:
    report, _, _ = report_of(db, FIXTURES / "inputs/t04_e01_e04.csv")
    report["job"] = {key: "<job_id>" if key == "job_id" else "<time>" for key in report["job"]}
    expected = json.loads((REPORTS / "t04_e01_e04.report.json").read_text(encoding="utf-8"))
    assert report == expected


def test_e01_e04_csv_report_matches_expected_bytes(db: Database) -> None:
    _, data, job_id = report_of(db, FIXTURES / "inputs/t04_e01_e04.csv")
    expected = (REPORTS / "t04_e01_e04.report.csv").read_bytes()
    assert masked_csv(db, data, job_id) == expected


def test_json_output_is_compact_utf8_and_round_trips(db: Database) -> None:
    report, _, _ = report_of(db, FIXTURES / "inputs/t04_e01_e04.csv")
    data = render_json(report)
    assert "başarısız".encode() in data and b"\n  " not in data
    assert json.loads(data) == report
    assert json.loads(data)["executive_summary"]["highest_score"] == "80.50"  # text (K-112)


# --- every fixture: the three layers agree with each other and with the expected values ---


def analysis_uploads() -> list[Any]:
    cases = []
    for path in expected_files():
        data = load_expected(path)
        for case in data["cases"]:
            uploads = case.get("uploads", [])
            if any("analysis" in u for u in uploads) and all(
                u.get("status") == "completed" for u in uploads
            ):
                cases.append(pytest.param(uploads, id=f"{data['test']}-{case['name']}"))
    return cases


@pytest.mark.parametrize("uploads", analysis_uploads())
def test_three_layers_agree_for_every_fixture(db: Database, uploads: list[Any]) -> None:
    for upload in uploads:
        report, data, _ = report_of(db, FIXTURES / upload["file"])
        executive = report["executive_summary"]
        technical = report["technical_analysis"]["incidents"]
        verified = report["verification"]["incidents"]

        counters = executive["counters"]
        assert counters == report["verification"]["counters"]
        assert {k: counters[k] for k in upload["counters"]} == upload["counters"]
        assert counters["data_rows"] == sum(upload["counters"].values())

        scores = [(i["incident_no"], i["score"], i["level"]) for i in verified]
        assert [(i["incident_no"], i["score"], i["level"]) for i in technical] == scores
        assert executive["incident_count"] == len(technical) == len(verified)
        assert executive["incidents_by_level"] == {
            level: sum(1 for _, _, lv in scores if lv == level)
            for level in ("high", "medium", "low")
        }
        if scores:
            top = max(scores, key=lambda s: (Decimal(s[1]), -s[0]))
            assert (executive["highest_score"], executive["highest_level"]) == top[1:]
        for item in executive["top_incidents"]:
            assert (item["incident_no"], item["score"], item["level"]) in scores

        if "analysis" in upload:
            expected = upload["analysis"]
            assert len(scores) == len(expected["incidents"])
            for field, position in (("score", 1), ("level", 2)):
                wanted = [i[field] for i in expected["incidents"] if field in i]
                if len(wanted) == len(scores):  # only values the fixture writes (README)
                    assert sorted(s[position] for s in scores) == sorted(wanted)
            assert len(report["verification"]["relations"]) == len(expected["relations"])

        rows = csv_rows(data)
        kinds = Counter(row["record_type"] for row in rows)
        assert kinds["incident"] == len(verified)
        assert kinds["finding"] == sum(len(i["findings"]) for i in verified)
        assert kinds["relation"] == len(report["verification"]["relations"])
        issues = len(report["verification"]["invalid_rows"]) + len(
            report["verification"]["conflicts"]
        )
        assert kinds["invalid_row"] + kinds["conflict"] == issues
        summary = {r["key"]: r["value"] for r in rows if r["record_type"] == "summary"}
        assert {k: int(summary[k]) for k in counters} == counters
        assert summary["incident_count"] == str(len(verified))
        assert [(int(r["incident_no"]), r["score"], r["level"])
                for r in rows if r["record_type"] == "incident"] == scores  # fmt: skip

        for item in [*strings(report), *(r["text"] for r in rows)]:
            low = item.casefold()
            assert not any(word in low for word in FORBIDDEN_WORDS), item


def test_t38_proximity_in_json_and_csv(db: Database) -> None:
    report, data, _ = report_of(db, FIXTURES / "inputs/t38_burst_then_critical.csv")
    technical = report["technical_analysis"]["incidents"]
    assert technical[0]["proximity"] == [
        "Incident 2 ile yakın zamanda oldu (120 sn), ilişkisi kanıtlanmadı."
    ]
    assert technical[1]["proximity"] == [
        "Incident 1 ile yakın zamanda oldu (120 sn), ilişkisi kanıtlanmadı."
    ]
    (relation,) = report["verification"]["relations"]
    assert relation["type"] == "temporal_proximity" and relation["merges"] is False
    (row,) = [r for r in csv_rows(data) if r["record_type"] == "relation"]
    assert row["relation_type"] == "temporal_proximity" and row["merges"] == "false"
    assert row["gap_seconds"] == "120"
    assert (
        row["text"]
        == "Incident 1 – Incident 2: yakın zamanda oldu (120 sn), ilişkisi kanıtlanmadı."  # noqa: RUF001
    )


def test_t25_relation_texts(db: Database) -> None:
    report, _, _ = report_of(db, FIXTURES / "inputs/t25_transitive_chain.csv")
    (incident,) = report["technical_analysis"]["incidents"]
    assert incident["relations"] == [
        "Bulgu 1 – Bulgu 2: ortak kanıt E01, E02, E03.",  # noqa: RUF001
        "Bulgu 2 – Bulgu 3: sıra sinyalinin son kanıtından 120 sn sonra kritik kanıt.",  # noqa: RUF001
        "Bulgu 3 – Bulgu 4: aynı türde kritik kanıtlar arasında 240 sn.",  # noqa: RUF001
        t.NOT_CAUSAL,
    ]


# --- empty result, truncated windows ------------------------------------------------------


def test_no_findings_is_not_called_safe(db: Database) -> None:
    report, data, _ = report_of(db, FIXTURES / "inputs/t07_two_failed_one_success.csv")
    executive = report["executive_summary"]
    assert executive["incident_count"] == 0 and executive["highest_score"] is None
    assert "Tanımlı kurallara uyan bulgu yok." in executive["text"]
    assert executive["to_verify"] == [] and report["technical_analysis"]["incidents"] == []
    assert {r["key"]: r["value"] for r in csv_rows(data)}["highest_score"] == ""


def test_window_note_only_when_the_list_was_cut(db: Database, tmp_path: Path) -> None:
    start = datetime(2026, 1, 1, 10, tzinfo=UTC)
    lines = ["event_id,timestamp,source,asset_id,event_type,severity,actor"] + [
        f"E{i:04d},{(start + timedelta(seconds=i)).strftime('%Y-%m-%dT%H:%M:%SZ')},auth,LAB-01,"
        "login_failed,2,u1"
        for i in range(500)
    ]
    path = tmp_path / "dense.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    report, _, _ = report_of(db, path)
    (finding,) = report["verification"]["incidents"][0]["findings"]
    assert finding["windows_truncated"] is True and finding["window_count"] > 100
    assert len(finding["windows"]) == 100  # equal counts: densest is the earliest (K-100)
    assert len(finding["contributing_event_ids"]) == 500  # evidence is never cut in JSON
    line = report["technical_analysis"]["incidents"][0]["inferred"][0]
    assert f"toplam {finding['window_count']} pencere var" in line
    assert "doğrulama bölümünde 100 pencere gösteriliyor" in line
    assert (
        f"(en yoğun pencere; toplam {finding['window_count']} pencere)." in finding["description"]
    )

    plain, _, _ = report_of(db, FIXTURES / "inputs/t04_e01_e04.csv")
    assert not any("Pencere listesi" in s for s in strings(plain))


# --- T-31: CSV formula neutralization (K-49) ----------------------------------------------


def test_t31_formula_cells_get_a_quote_and_json_keeps_values(db: Database) -> None:
    report, data, _ = report_of(db, FIXTURES / "inputs/t31_formula_fields.json")
    verified = report["verification"]
    assert verified["incidents"][0]["actor"] == "=1+1"  # JSON unchanged
    assert verified["incidents"][0]["asset_id"] == "@A"
    assert verified["incidents"][0]["events"][0]["source"] == "+A"
    assert [w["field"] for w in verified["warnings"]] == ["\tx", "\ry"]
    assert verified["invalid_rows"][0]["event_id"] == "-A9"

    rows = csv_rows(data)
    (incident,) = [r for r in rows if r["record_type"] == "incident"]
    assert incident["actor"] == "'=1+1" and incident["asset_id"] == "'@A"
    assert incident["score"] == "51.25" and incident["event_count"] == "3"  # numbers untouched
    warnings = [r["field"] for r in rows if r["key"] == "warning"]
    assert warnings == ["'\tx", "'\ry"]
    (invalid,) = [r for r in rows if r["record_type"] == "invalid_row"]
    assert invalid["event_id"] == "'-A9" and invalid["line"] == "4"
    (finding,) = [r for r in rows if r["record_type"] == "finding"]
    assert json.loads(finding["contributing_event_ids"]) == ["-A1", "-A2", "-A3"]
    for row in rows:  # no text cell anywhere starts like a formula
        for value in row.values():
            assert not value.startswith(("=", "+", "-", "@", "\t", "\r")), (row, value)


@pytest.mark.parametrize("start", ["=", "+", "-", "@", "\t", "\r"])
def test_cell_neutralizes_each_formula_start(start: str) -> None:
    assert cell(start + "A") == "'" + start + "A"


def test_cell_leaves_numbers_and_flags() -> None:
    assert cell(Decimal("80.50")) == "80.50" and cell(-1) == "-1"
    assert cell(True) == "true" and cell(None) == "" and cell("A=1") == "A=1"


# --- CSV id lists (K-112) -----------------------------------------------------------------


def test_id_cell_is_cut_at_a_whole_id_and_stays_valid_json() -> None:
    ids = [f"EVENT-{i:06d}" for i in range(10_000)]
    shown, count, truncated = id_cell(ids)
    assert count == 10_000 and truncated
    assert len(shown) <= CSV_CELL_LIMIT
    kept = json.loads(shown)
    assert kept == ids[: len(kept)]
    one_more = json.dumps(ids[: len(kept) + 1], ensure_ascii=False, separators=(",", ":"))
    assert len(one_more) > CSV_CELL_LIMIT
    assert id_cell(["E01", "E02"]) == ('["E01","E02"]', 2, False)
    assert id_cell([]) == ("[]", 0, False)


def test_csv_header_and_line_endings(db: Database) -> None:
    _, data, _ = report_of(db, FIXTURES / "inputs/guide_7rows.csv")
    text = data.decode("utf-8-sig")
    assert text.splitlines()[0] == ",".join(COLUMNS)
    assert text.endswith("\r\n")
    rows = csv_rows(data)
    assert [(r["line"], r["event_id"], r["field"], r["code"]) for r in rows
            if r["record_type"] == "invalid_row"] == [
        ("8", "E06", "timestamp", "INVALID_TIMESTAMP"),
        ("8", "E06", "severity", "INVALID_SEVERITY"),
    ]  # fmt: skip


# --- number and time texts (K-111) --------------------------------------------------------


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        ("0.5", "0,5"),
        ("1", "1"),
        ("180", "180"),
        ("174760", "174.760"),
        ("1.2E+2", "120"),
        ("0.6464466094067262377995778189", "≈ 0,6464"),
        ("0.000001", "≈ 0,0000"),
    ],
)
def test_value_text(number: str, expected: str) -> None:
    assert t.value(Decimal(number)) == expected


def test_score_and_time_text() -> None:
    assert t.score(Decimal("70.00")) == "70,00" and t.integer(174461) == "174.461"
    assert t.when(datetime(2026, 1, 1, 10, tzinfo=UTC)) == "2026-01-01 10:00:00 UTC"
    moment = datetime(2026, 1, 1, 10, 0, 0, 500, tzinfo=UTC)
    assert t.when(moment) == "2026-01-01 10:00:00.000500 UTC"
