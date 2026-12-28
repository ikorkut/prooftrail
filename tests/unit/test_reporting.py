"""Reporting: three layers from one input, five CSV tables (K-109…K-117), T-31, fixtures."""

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
from prooftrail.domain import CsvTable, format_utc
from prooftrail.persistence import Database
from prooftrail.reporting import COLUMNS, build_report, cell, render_csv, render_json, version
from prooftrail.reporting import text as t
from tests.support import FIXTURES, expected_files, load_expected, run_with_database

REPORTS = FIXTURES / "expected" / "reports"
# K-111: no attack or causality claim; K-110: an empty result is never called safe.
FORBIDDEN_WORDS = (
    "saldırı", "saldırgan", "ele geçir", "kaba kuvvet", "brute", "attack", "hack", "ihlal",
    "neden oldu", "yol açtı", "sonucunda", "çünkü", "kanıtlıyor", "güvenli", "sorun yok",
)  # fmt: skip

type Tables = dict[CsvTable, bytes]


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(tmp_path / "prooftrail.db")
    database.create_schema()
    yield database
    database.close()


def report_of(db: Database, path: Path) -> tuple[dict[str, Any], Tables, str]:
    run = run_with_database(db, path)
    report = build_report(report_input(db, db.get_job(run.job_id)))
    return report, {table: render_csv(report, table) for table in CsvTable}, run.job_id


def masked(db: Database, data: bytes, job_id: str) -> bytes:
    job = db.get_job(job_id)
    data = data.replace(job_id.encode(), b"<job_id>")
    for moment in (job.created_at, job.started_at, job.finished_at):
        assert moment is not None
        data = data.replace(format_utc(moment).encode(), b"<time>")
    return data


def rows_of(data: bytes, table: CsvTable) -> list[dict[str, str]]:
    assert data.startswith(b"\xef\xbb\xbf")  # BOM (K-112)
    text = data.decode("utf-8-sig")
    assert text.splitlines()[0] == ",".join(COLUMNS[table]) and text.endswith("\r\n")
    return list(csv.DictReader(io.StringIO(text, newline="")))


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


@pytest.mark.parametrize("table", list(CsvTable))
def test_e01_e04_csv_tables_match_expected_bytes(db: Database, table: CsvTable) -> None:
    _, tables, job_id = report_of(db, FIXTURES / "inputs/t04_e01_e04.csv")
    expected = (REPORTS / f"t04_e01_e04.{table}.csv").read_bytes()
    assert masked(db, tables[table], job_id) == expected


def test_json_output_is_compact_utf8_and_round_trips(db: Database) -> None:
    report, _, _ = report_of(db, FIXTURES / "inputs/t04_e01_e04.csv")
    data = render_json(report)
    assert "başarısız".encode() in data and b"\n  " not in data
    assert json.loads(data) == report
    assert json.loads(data)["executive_summary"]["highest_score"] == "80.50"  # text (K-112)


def test_default_csv_table_is_findings(db: Database) -> None:
    report, tables, _ = report_of(db, FIXTURES / "inputs/t04_e01_e04.csv")
    assert render_csv(report) == tables[CsvTable.FINDINGS]


# --- every fixture: the layers and the CSV tables agree with the expected values ----------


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
def test_layers_and_csv_agree_for_every_fixture(db: Database, uploads: list[Any]) -> None:
    for upload in uploads:
        report, tables, job_id = report_of(db, FIXTURES / upload["file"])
        executive = report["executive_summary"]
        technical = report["technical_analysis"]["incidents"]
        verification = report["verification"]
        verified = verification["incidents"]

        # 1. the three JSON layers
        counters = executive["counters"]
        assert counters == verification["counters"]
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

        # 2. against the committed expected values
        if "analysis" in upload:
            expected = upload["analysis"]
            assert len(scores) == len(expected["incidents"])
            for field, position in (("score", 1), ("level", 2)):
                wanted = [i[field] for i in expected["incidents"] if field in i]
                if len(wanted) == len(scores):  # only values the fixture writes (README)
                    assert sorted(s[position] for s in scores) == sorted(wanted)
            assert len(verification["relations"]) == len(expected["relations"])

        # 3. JSON and CSV: scores, counters, findings, evidence, relations, issues (K-116)
        summary = {
            r["key"]: r["value"] for r in rows_of(tables[CsvTable.SUMMARY], CsvTable.SUMMARY)
        }
        assert {k: int(summary[k]) for k in counters} == counters
        assert summary["incident_count"] == str(len(verified))
        assert summary["highest_score"] == (executive["highest_score"] or "")
        findings = rows_of(tables[CsvTable.FINDINGS], CsvTable.FINDINGS)
        json_findings = [(i, f) for i in verified for f in i["findings"]]
        assert len(findings) == len(json_findings)
        for row, (incident, finding) in zip(findings, json_findings, strict=True):
            assert int(row["incident_no"]) == incident["incident_no"]
            assert int(row["finding_no"]) == finding["finding_no"]
            assert (row["incident_score"], row["incident_level"]) == (
                incident["score"], incident["level"],
            )  # fmt: skip
            assert row["standalone_score"] == finding["standalone_score"]
            assert int(row["contributing_count"]) == len(finding["contributing_event_ids"])
            assert int(row["context_count"]) == len(finding["context_event_ids"])
        incident_rows = {
            (r["incident_no"], r["incident_score"], r["incident_level"]) for r in findings
        }
        assert incident_rows == {(str(n), s, lv) for n, s, lv in scores}
        evidence = rows_of(tables[CsvTable.EVIDENCE], CsvTable.EVIDENCE)
        assert Counter((r["finding_no"], r["role"]) for r in evidence) == Counter(
            {
                (str(f["finding_no"]), role): len(f[f"{role}_event_ids"])
                for _, f in json_findings
                for role in ("contributing", "context")
                if f[f"{role}_event_ids"]
            }
        )
        relations = rows_of(tables[CsvTable.RELATIONS], CsvTable.RELATIONS)
        assert len({r["relation_no"] for r in relations}) == len(verification["relations"])
        assert len(relations) == sum(
            len(r["shared_event_ids"] or [None]) for r in verification["relations"]
        )
        issues = rows_of(tables[CsvTable.ISSUES], CsvTable.ISSUES)
        assert Counter(r["kind"] for r in issues) == Counter(
            {"invalid_row": len(verification["invalid_rows"]),
             "conflict": len(verification["conflicts"]),
             "warning": len(verification["warnings"]),
             "id_reuse": len(verification["id_reuses"])}  # K-123
        ) - Counter()  # fmt: skip
        # K-123: the full lists in verification, the count and first ids in the summary
        assert executive["id_reuses"]["count"] == len(verification["id_reuses"])
        assert executive["id_reuses"]["first"] == [
            r["event_id"] for r in verification["id_reuses"][:5]
        ]
        # the record sentences are the text's lines just before the score note (K-123)
        records = [r["text"] for r in executive["records"]]
        tail = executive["text"][-len(records) - 1 : -1] if verified else executive["text"][1:]
        assert records == tail and records[0].startswith("Dosyada ")
        critical = [r for r in verification["excluded_rows"] if r["severity"] == 4]
        assert executive["attention"] == {"count": len(critical), "first": critical[:5]}
        for data in tables.values():
            assert masked(db, data, job_id).count(b"<job_id>") == data.count(b"\r\n") - 1

        # 4. language (K-111) and no long texts in the CSV (K-116)
        for item in strings(report):
            low = item.casefold()
            assert not any(word in low for word in FORBIDDEN_WORDS), item
        for data in tables.values():
            text = data.decode("utf-8-sig")
            assert "doğrulama bölümünde" not in text and "\n" not in text.replace("\r\n", "")


def test_t38_proximity_in_json_and_csv(db: Database) -> None:
    report, tables, _ = report_of(db, FIXTURES / "inputs/t38_burst_then_critical.csv")
    technical = report["technical_analysis"]["incidents"]
    assert technical[0]["proximity"] == [
        "Incident 2 ile yakın zamanda oldu (120 sn), ilişkisi kanıtlanmadı."
    ]
    assert technical[1]["proximity"] == [
        "Incident 1 ile yakın zamanda oldu (120 sn), ilişkisi kanıtlanmadı."
    ]
    (relation,) = report["verification"]["relations"]
    assert relation["type"] == "temporal_proximity" and relation["merges"] is False
    (row,) = rows_of(tables[CsvTable.RELATIONS], CsvTable.RELATIONS)
    assert (row["relation_type"], row["merges"], row["gap_seconds"]) == (
        "temporal_proximity", "false", "120",
    )  # fmt: skip
    assert (row["incident_a"], row["incident_b"], row["shared_event_id"]) == ("1", "2", "")


def test_t25_relation_texts(db: Database) -> None:
    report, _, _ = report_of(db, FIXTURES / "inputs/t25_transitive_chain.csv")
    (incident,) = report["technical_analysis"]["incidents"]
    assert incident["relations"] == [
        "Bulgu 1 – Bulgu 2: ortak kanıt E01, E02, E03.",  # noqa: RUF001
        "Bulgu 2 – Bulgu 3: sıra sinyalinin son kanıtından 120 sn sonra kritik kanıt.",  # noqa: RUF001
        "Bulgu 3 – Bulgu 4: aynı türde kritik kanıtlar arasında 240 sn.",  # noqa: RUF001
        t.NOT_CAUSAL,
    ]


# --- empty result, truncated windows, executive summary order ----------------------------


def test_no_findings_is_not_called_safe(db: Database) -> None:
    report, tables, _ = report_of(db, FIXTURES / "inputs/t07_two_failed_one_success.csv")
    executive = report["executive_summary"]
    assert executive["incident_count"] == 0 and executive["highest_score"] is None
    assert executive["text"][0] == "Tanımlı kurallara uyan bulgu yok."
    assert executive["text"][1].startswith("Dosyada 3 veri satırı var")
    assert executive["to_verify"] == [] and report["technical_analysis"]["incidents"] == []
    summary = rows_of(tables[CsvTable.SUMMARY], CsvTable.SUMMARY)
    assert {r["key"]: r["value"] for r in summary}["highest_score"] == ""
    assert rows_of(tables[CsvTable.FINDINGS], CsvTable.FINDINGS) == []


def test_executive_order_and_importance_once_per_group(db: Database) -> None:
    report, _, _ = report_of(db, FIXTURES / "inputs/t52_two_sequences.csv")
    executive = report["executive_summary"]
    text = executive["text"]
    order = [
        text.index(line)
        for line in (
            next(x for x in text if x.startswith("İncelenecek")),
            next(x for x in text if x.startswith("Olay grubu 1 (Incident 1) · ")),
            t.WHY_HEADING,
            t.VERIFY_HEADING,
            next(x for x in text if x.startswith("Dosyada")),
            t.ENDEX,
        )
    ]
    assert order == sorted(order)
    (item,) = executive["top_incidents"]
    # two sequence findings and more: each sentence once (K-114)
    assert len(item["importance"]) == len(set(item["importance"])) == 3
    why = text[text.index(t.WHY_HEADING) + 1 : text.index(t.VERIFY_HEADING)]
    assert why == ["Olay grubu 1 (Incident 1):", *(t.BULLET + x for x in item["importance"])]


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
    report, tables, _ = report_of(db, FIXTURES / "inputs/t31_formula_fields.json")
    verified = report["verification"]
    assert verified["incidents"][0]["actor"] == "=1+1"  # JSON unchanged
    assert verified["incidents"][0]["asset_id"] == "@A"
    assert verified["incidents"][0]["events"][0]["source"] == "+A"
    assert [w["field"] for w in verified["warnings"]] == ["\tx", "\ry"]
    assert verified["invalid_rows"][0]["event_id"] == "-A9"

    (finding,) = rows_of(tables[CsvTable.FINDINGS], CsvTable.FINDINGS)
    assert finding["actor"] == "'=1+1" and finding["asset_id"] == "'@A"
    assert finding["incident_score"] == "51.25" and finding["incident_event_count"] == "3"
    evidence = rows_of(tables[CsvTable.EVIDENCE], CsvTable.EVIDENCE)
    assert [r["event_id"] for r in evidence] == ["'-A1", "'-A2", "'-A3"]
    assert {r["source"] for r in evidence} == {"'+A"} and {r["severity"] for r in evidence} == {"2"}
    issues = rows_of(tables[CsvTable.ISSUES], CsvTable.ISSUES)
    assert [(r["kind"], r["event_id"], r["field"]) for r in issues] == [
        ("invalid_row", "'-A9", "severity"),
        ("warning", "", "'\tx"),
        ("warning", "", "'\ry"),
    ]
    for data in tables.values():  # no cell anywhere starts like a formula
        for row in csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")):
            assert not any(v.startswith(("=", "+", "-", "@", "\t", "\r")) for v in row), row


@pytest.mark.parametrize("start", ["=", "+", "-", "@", "\t", "\r"])
def test_cell_neutralizes_each_formula_start(start: str) -> None:
    assert cell(start + "A") == "'" + start + "A"


def test_cell_leaves_numbers_and_flags() -> None:
    assert cell(Decimal("80.50")) == "80.50" and cell(-1) == "-1"
    assert cell(True) == "true" and cell(None) == "" and cell("A=1") == "A=1"


def test_versions_get_a_v_in_csv_only(db: Database) -> None:
    report, tables, _ = report_of(db, FIXTURES / "inputs/t04_e01_e04.csv")
    assert version("1.2.0") == "v1.2.0"
    assert report["verification"]["incidents"][0]["findings"][0]["plugin_version"] == "1.2.0"
    findings = rows_of(tables[CsvTable.FINDINGS], CsvTable.FINDINGS)
    assert {r["plugin_version"] for r in findings} == {"v1.2.0"}
    summary = {r["key"]: r["value"] for r in rows_of(tables[CsvTable.SUMMARY], CsvTable.SUMMARY)}
    assert summary["risk_model_version"] == "v1.0.0"
    assert summary["rule_set_version"] == report["verification"]["versions"]["rule_set_version"]


def test_guide_issues_table(db: Database) -> None:
    _, tables, _ = report_of(db, FIXTURES / "inputs/guide_7rows.csv")
    issues = rows_of(tables[CsvTable.ISSUES], CsvTable.ISSUES)
    assert [(r["kind"], r["line"], r["event_id"], r["field"], r["code"]) for r in issues] == [
        ("invalid_row", "8", "E06", "timestamp", "INVALID_TIMESTAMP"),
        ("invalid_row", "8", "E06", "severity", "INVALID_SEVERITY"),
    ]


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


@pytest.mark.parametrize(
    ("file", "title", "reason"),
    [
        (
            "t58_mass_file_change.csv",
            "60 sn içinde 20 dosya değişikliği.",
            "Sıklık (F) = ≈ 0,9986: en yoğun pencerede 20 olay.",
        ),
        (
            "t59_source_escalation.csv",
            "120 sn içinde auth → app → file, severity 1 → 2 → 3.",
            ": sıra sinyali var; 3 kanıt olayı, 0 bağlam olayı.",
        ),
    ],
)
def test_new_plugin_titles_are_short_and_the_risk_breakdown_names_the_signal(
    db: Database, file: str, title: str, reason: str
) -> None:
    """K-124, K-125: the finding title carries no signal sentence; the score's source is in the
    report's risk breakdown, which this change does not touch."""
    report, _, _ = report_of(db, FIXTURES / "inputs" / file)
    text = render_json(report).decode()
    assert title in text and reason in text
    assert "sinyali (F) verir" not in text and "sinyali (Q) verir" not in text


def test_t63_report_writes_every_one_of_ten_thousand_evidence_rows(
    db: Database, tmp_path: Path
) -> None:
    """K-128: the report cuts nothing; T-63 is generated here, never stored."""
    start = datetime(2026, 1, 1, 10, tzinfo=UTC)
    rows = "".join(
        f"W{k:05d},{format_utc(start + timedelta(milliseconds=5 * k))},web,LAB-01,web_error,2,u1\n"
        for k in range(10_000)
    )
    path = tmp_path / "t63_ten_thousand_web_errors.csv"
    path.write_text("event_id,timestamp,source,asset_id,event_type,severity,actor\n" + rows)
    report, tables, _ = report_of(db, path)
    assert report["executive_summary"]["highest_score"] == "67.50"
    evidence = rows_of(tables[CsvTable.EVIDENCE], CsvTable.EVIDENCE)
    assert len(evidence) == 10_000
