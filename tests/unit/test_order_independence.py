"""K-123: a file's analysis depends only on the file and the settings (T-55, T-56).

The owner found the problem in real use: with guide_7rows.csv stored, t39's critical E05 met
the stored E05 (other content), was left out, and t39 scored 80,50 instead of 91,00.
"""

import random
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from prooftrail.core.report import render_report, report_input
from prooftrail.domain import CsvTable, ReportFormat
from prooftrail.ingest import FileRejectedError, precheck
from prooftrail.persistence import Database
from prooftrail.persistence.models import (
    AnalysisJobEventRow,
    EventRow,
    FindingEvidenceRow,
    FindingRow,
)
from tests.support import FIXTURES, DatabaseRun, file_format, run_with_database

GUIDE = FIXTURES / "inputs/guide_7rows.csv"
T39 = FIXTURES / "inputs/t39_sequence_then_critical.csv"
# Every completed fixture input (CSV and JSON); rejected and empty files have no analysis.
INPUTS = sorted(
    p
    for p in (FIXTURES / "inputs").iterdir()
    if p.suffix in {".csv", ".json"} and p.stat().st_size > 0
)


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(tmp_path / "prooftrail.db")
    database.create_schema()
    yield database
    database.close()


def fresh(tmp_path: Path, path: Path) -> DatabaseRun:
    database = Database(tmp_path / f"fresh-{path.name}.db")
    database.create_schema()
    try:
        return run_with_database(database, path)
    finally:
        database.close()


def outcome(db: Database, run: DatabaseRun) -> tuple[object, ...]:
    """Everything that must not depend on what was stored before (K-123)."""
    return (
        run.correlation,
        run.risk,
        db.get_job(run.job_id).dataset_hash,
        db.load_events(run.job_id),
        run.result.counters.conflict_rows,
        run.result.counters.invalid_rows,
        run.result.row_issues,
    )


def analysable(path: Path) -> bool:
    try:
        precheck(path, file_format(path.name))
    except FileRejectedError:  # rejected at POST (T-12, T-22, T-23, T-35): nothing to compare
        return False
    return True


def test_t55_the_owners_case_guide_then_t39_scores_91(db: Database) -> None:
    """Exactly what the owner did: guide first, then t39 (K-123)."""
    guide = run_with_database(db, GUIDE)
    t39 = run_with_database(db, T39)
    assert [str(r.score) for r in t39.risk.incidents] == ["91.00"]
    assert [(r.line, r.event_id) for r in t39.result.id_reuses] == [(6, "E05")]
    assert t39.result.counters.conflict_rows == 0
    with db.engine.connect() as c:
        severities = sorted(
            c.execute(select(EventRow.severity).where(EventRow.event_id == "E05")).scalars()
        )
    assert severities == [3, 4]  # both versions stored
    assert {e.event_id: e.severity for e in db.load_events(guide.job_id)}["E05"] == 3
    assert {e.event_id: e.severity for e in db.load_events(t39.job_id)}["E05"] == 4


def test_t55_both_orders_give_the_empty_database_result(db: Database, tmp_path: Path) -> None:
    alone = {p: fresh(tmp_path, p) for p in (GUIDE, T39)}
    for order in ((GUIDE, T39), (T39, GUIDE)):
        database = Database(tmp_path / f"{order[0].stem}-first.db")
        database.create_schema()
        try:
            for path in order:
                run = run_with_database(database, path)
                reference = Database(tmp_path / f"fresh-{path.name}.db")
                try:
                    assert outcome(database, run) == outcome(reference, alone[path])
                finally:
                    reference.close()
        finally:
            database.close()


@pytest.mark.parametrize("seed", range(4))
def test_every_fixture_gives_the_same_result_on_a_full_database(tmp_path: Path, seed: int) -> None:
    """Each file, uploaded after all the other fixtures in a random order, gives the same
    findings, scores, dataset_hash and events as on an empty database (K-123)."""
    inputs = [p for p in INPUTS if analysable(p)]
    random.Random(seed).shuffle(inputs)
    database = Database(tmp_path / "full.db")
    database.create_schema()
    try:
        for path in inputs:
            run_with_database(database, path)
        for path in inputs[: 12 if seed else len(inputs)]:
            again = run_with_database(database, path)
            alone = fresh(tmp_path, path)
            reference = Database(tmp_path / f"fresh-{path.name}.db")
            try:
                assert outcome(database, again) == outcome(reference, alone), path.name
            finally:
                reference.close()
    finally:
        database.close()


def report_bytes(db: Database, job_id: str) -> list[bytes]:
    data = report_input(db, db.get_job(job_id))
    return [render_report(data, ReportFormat.JSON)] + [
        render_report(data, ReportFormat.CSV, table) for table in CsvTable
    ]


def test_t56_an_old_report_stays_byte_for_byte_the_same(db: Database) -> None:
    guide = run_with_database(db, GUIDE)
    before = report_bytes(db, guide.job_id)
    run_with_database(db, T39)  # brings another E05
    assert report_bytes(db, guide.job_id) == before


def test_same_content_again_adds_no_event(db: Database) -> None:
    run_with_database(db, GUIDE)
    with db.engine.connect() as c:
        before = c.execute(select(EventRow.event_id, EventRow.content_hash)).all()
    run_with_database(db, GUIDE)
    with db.engine.connect() as c:
        assert c.execute(select(EventRow.event_id, EventRow.content_hash)).all() == before


def test_the_database_keeps_evidence_inside_the_findings_own_job(db: Database) -> None:
    """K-123: finding_evidence.job_id must be the finding's job, and the event an event of
    that job; the database refuses anything else."""
    guide = run_with_database(db, GUIDE)
    t39 = run_with_database(db, T39)
    with db.engine.connect() as c:
        finding_id = (
            c.execute(select(FindingRow.id).where(FindingRow.job_id == guide.job_id))
            .scalars()
            .first()
        )
        only_in_t39 = (
            c.execute(
                select(AnalysisJobEventRow.event_id).where(AnalysisJobEventRow.job_id == t39.job_id)
            )
            .scalars()
            .all()
        )
    assert finding_id is not None and only_in_t39
    wrong_job = {"finding_id": finding_id, "job_id": t39.job_id, "event_id": "E01"}
    not_in_job = {"finding_id": finding_id, "job_id": guide.job_id, "event_id": "NOPE"}
    for row in (wrong_job, not_in_job):
        with pytest.raises(IntegrityError), db.engine.begin() as c:
            c.execute(insert(FindingEvidenceRow), [{**row, "role": "context", "position": 99}])
