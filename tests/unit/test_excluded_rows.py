"""T-57 (K-123): rows left out of the analysis stay visible, above all severity 4 rows; ids
stored with other content are counted, the first five named, the full list in verification."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from prooftrail.core.report import report_input
from prooftrail.domain import CsvTable, ExcludedRow, RowIssueCode
from prooftrail.persistence import Database
from prooftrail.reporting import build_report, render_csv
from tests.support import run_with_database

HEADER = "event_id,timestamp,source,asset_id,event_type,severity,actor\n"


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(tmp_path / "prooftrail.db")
    database.create_schema()
    yield database
    database.close()


def csv_file(tmp_path: Path, name: str, rows: list[str]) -> Path:
    path = tmp_path / name
    path.write_text(HEADER + "".join(r + "\n" for r in rows), encoding="utf-8")
    return path


def report_for(db: Database, path: Path) -> dict[str, Any]:
    run = run_with_database(db, path)
    return build_report(report_input(db, db.get_job(run.job_id)))


def test_in_file_conflict_with_a_critical_row_is_named(db: Database, tmp_path: Path) -> None:
    path = csv_file(
        tmp_path,
        "conflict.csv",
        [
            "E01,2026-01-01T10:00:00Z,auth,LAB-01,login_failed,2,u1",
            "E07,2026-01-01T10:05:00Z,file,LAB-01,file_changed,4,u1",
            "E07,2026-01-01T10:06:00Z,file,LAB-01,file_changed,2,u1",
        ],
    )
    run = run_with_database(db, path)
    assert run.result.counters.conflict_rows == 2
    assert run.result.excluded_rows == (
        ExcludedRow(3, "E07", RowIssueCode.ID_CONFLICT, 4, "u1", "LAB-01"),
        ExcludedRow(4, "E07", RowIssueCode.ID_CONFLICT, 2, "u1", "LAB-01"),
    )
    batch = db.get_batch(db.get_job(run.job_id).batch_id or 0)
    assert batch.excluded_rows == run.result.excluded_rows  # stored as they were
    report = build_report(report_input(db, db.get_job(run.job_id)))
    text = report["executive_summary"]["text"]
    assert (
        "E07 bu dosyada farklı içeriklerle geçiyor (3. ve 4. satır); hangisinin doğru olduğu "
        "bilinmediği için analize girmedi."
    ) in text
    assert (
        "Dikkat: severity 4 bir satır (E07, 3. satır) çakışma yüzünden analize girmedi; "
        "sonuç bu olayı içermiyor."
    ) in text
    assert report["executive_summary"]["attention"]["count"] == 1
    marked = [r["text"] for r in report["executive_summary"]["records"] if r["attention"]]
    assert marked == [t for t in text if t.startswith("Dikkat:")] and len(marked) == 1
    issues = render_csv(report, CsvTable.ISSUES).decode("utf-8-sig").splitlines()
    assert sum(",conflict,3,E07,,ID_CONFLICT,4" in line for line in issues) == 1
    assert sum(",conflict,4,E07,,ID_CONFLICT,2" in line for line in issues) == 1


def test_critical_row_with_an_invalid_timestamp_is_named(db: Database, tmp_path: Path) -> None:
    path = csv_file(
        tmp_path,
        "invalid.csv",
        [
            "E01,2026-01-01T10:00:00Z,auth,LAB-01,login_failed,2,u1",
            "E09,yesterday,file,LAB-01,file_changed,4,u1",
            "E10,yesterday,app,LAB-02,error,7,svc",  # severity 7 is not 4: not "Dikkat"
        ],
    )
    report = report_for(db, path)
    verification = report["verification"]
    assert [(r["line"], r["event_id"], r["severity"]) for r in verification["excluded_rows"]] == [
        (3, "E09", 4)
    ]
    assert (
        "Dikkat: severity 4 bir satır (E09, 3. satır) başka bir alanı geçersiz olduğu için "
        "analize girmedi; sonuç bu olayı içermiyor."
    ) in report["executive_summary"]["text"]


def test_many_reused_ids_show_the_count_and_the_first_five(db: Database, tmp_path: Path) -> None:
    ids = [f"E{n:02d}" for n in range(1, 9)]
    first = csv_file(
        tmp_path,
        "first.csv",
        [f"{i},2026-01-01T10:{n:02d}:00Z,auth,LAB-01,login_failed,2,u1" for n, i in enumerate(ids)],
    )
    second = csv_file(
        tmp_path,
        "second.csv",
        [f"{i},2026-01-01T11:{n:02d}:00Z,auth,LAB-01,login_failed,3,u1" for n, i in enumerate(ids)],
    )
    run_with_database(db, first)
    report = report_for(db, second)
    summary = report["executive_summary"]
    assert summary["counters"]["new_events"] == 8 and summary["counters"]["variant_events"] == 8
    assert summary["id_reuses"] == {"count": 8, "first": ids[:5]}
    assert [r["event_id"] for r in report["verification"]["id_reuses"]] == ids  # full list
    assert (
        "8 olay kimliği daha önce başka içerikle kaydedilmiş: "
        "E01, E02, E03, E04, E05 ve 3 tane daha. "
        "Kayıtlı olaylar değişmedi; bu analizde dosyadakiler kullanıldı. "
        "Tam liste doğrulama bölümünde."
    ) in summary["text"]


def test_one_reused_id_is_one_sentence(db: Database, tmp_path: Path) -> None:
    run_with_database(
        db, csv_file(tmp_path, "a.csv", ["E05,2026-01-01T11:00:00Z,file,LAB-02,file_changed,3,svc"])
    )
    report = report_for(
        db, csv_file(tmp_path, "b.csv", ["E05,2026-01-01T10:05:00Z,file,LAB-01,file_changed,4,u1"])
    )
    assert (
        "E05 bu dosyada başka bir içerikle geldi; aynı kimlikle kayıtlı eski olay değişmedi, bu "
        "analizde dosyadaki kullanıldı."
    ) in report["executive_summary"]["text"]
    assert report["executive_summary"]["attention"]["count"] == 0  # nothing was left out


def test_batch_notices_count_and_name_the_first_five(db: Database, tmp_path: Path) -> None:
    """K-123: the listing reads counts and the first ids with SQLite's JSON functions."""
    rows = [f"C{n:02d},2026-01-01T10:00:00Z,auth,LAB-01,login_failed,4,u1" for n in range(7)]
    rows += [f"C{n:02d},2026-01-01T10:01:00Z,auth,LAB-01,login_failed,2,u1" for n in range(7)]
    rows += ["E09,yesterday,file,LAB-01,file_changed,4,u1"]
    run = run_with_database(db, csv_file(tmp_path, "many.csv", rows))
    batch_id = db.get_job(run.job_id).batch_id or 0
    notices = db.batch_summaries([batch_id])[batch_id].notices
    assert notices.conflict_id_count == 7
    assert notices.conflict_first == tuple((f"C{n:02d}", (n + 2, n + 9)) for n in range(5))
    assert notices.critical_count == 8  # seven conflicting copies with severity 4, and E09
    assert [(r.line, r.event_id) for r in notices.critical_first] == [
        (n + 2, f"C{n:02d}") for n in range(5)
    ]
    assert notices.id_reuse_count == 0 and notices.id_reuse_first == ()
    ids = [f"E{n:02d}" for n in range(1, 9)]
    for minute, severity in ((0, 2), (30, 3)):
        path = csv_file(
            tmp_path,
            f"r{minute}.csv",
            [
                f"{i},2026-01-01T11:{minute + n:02d}:00Z,auth,LAB-01,x,{severity},u1"
                for n, i in enumerate(ids)
            ],
        )
        second = run_with_database(db, path)
    batch_id = db.get_job(second.job_id).batch_id or 0
    notices = db.batch_summaries([batch_id])[batch_id].notices
    assert (notices.id_reuse_count, notices.id_reuse_first) == (8, tuple(ids[:5]))
