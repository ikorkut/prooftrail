"""T-37 and the report service (K-55, K-104, K-109): reports through the real worker."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from prooftrail.core.errors import JobFailedError
from prooftrail.domain import CsvTable, JobStatus, ReportFormat
from prooftrail.persistence import JobNotFoundError
from tests.integration.core_support import GUIDE, RAISES, REAL_PLUGINS
from tests.integration.test_core_jobs import Core

COUNTS_TEXT = re.compile(r"\(\d+ yeni, \d+ daha önce kayıtlı\)")
JOB_FIELDS = ("job_id", "created_at", "started_at", "finished_at")


def make(tmp_path: Path, plugins: tuple[str, ...] = REAL_PLUGINS) -> Core:
    return Core(tmp_path / "data", plugins)


def without_job_values(report: dict[str, Any]) -> dict[str, Any]:
    """K-55: drop job_id, times, new_events and reused_events (also where the text says them)."""
    report = dict(json.loads(json.dumps(report)))
    del report["job"]
    for layer in ("executive_summary", "verification"):
        del report[layer]["counters"]["new_events"], report[layer]["counters"]["reused_events"]
    text = report["executive_summary"]["text"]
    report["executive_summary"]["text"] = [COUNTS_TEXT.sub("(…)", line) for line in text]
    for record in report["executive_summary"]["records"]:  # the same sentences (K-123)
        record["text"] = COUNTS_TEXT.sub("(…)", record["text"])
    return report


def database_ids_absent(node: object) -> bool:
    if isinstance(node, dict):
        return "id" not in node and all(database_ids_absent(v) for v in node.values())
    if isinstance(node, list):
        return all(database_ids_absent(v) for v in node)
    return True


def test_t37_same_file_twice_gives_the_same_report(tmp_path: Path) -> None:
    core = make(tmp_path)
    try:
        first, _ = core.submit(GUIDE)
        assert core.wait(first).status is JobStatus.COMPLETED
        second, _ = core.submit(GUIDE)
        assert core.wait(second).status is JobStatus.COMPLETED
        one = json.loads(core.service.report(first, ReportFormat.JSON))
        two = json.loads(core.service.report(second, ReportFormat.JSON))
    finally:
        core.close()
    assert one["job"]["job_id"] == first and two["job"]["job_id"] == second
    assert one["verification"]["counters"]["new_events"] == 5
    assert two["verification"]["counters"]["reused_events"] == 5
    assert without_job_values(one) == without_job_values(two)
    assert one["verification"]["versions"] == two["verification"]["versions"]
    assert [i["incident_no"] for i in one["verification"]["incidents"]] == [1]
    findings = one["verification"]["incidents"][0]["findings"]
    assert [f["finding_no"] for f in findings] == [1, 2]
    assert database_ids_absent(one)


def test_csv_report_through_the_service(tmp_path: Path) -> None:
    core = make(tmp_path)
    try:
        job_id, _ = core.submit(GUIDE)
        core.wait(job_id)
        default = core.service.report(job_id, ReportFormat.CSV)
        tables = {t: core.service.report(job_id, ReportFormat.CSV, t) for t in CsvTable}
    finally:
        core.close()
    assert default == tables[CsvTable.FINDINGS]  # K-116: findings by default
    assert default.startswith(b"\xef\xbb\xbfjob_id,incident_no,finding_no,")
    for table, data in tables.items():
        lines = data.decode("utf-8-sig").splitlines()[1:]
        if table is CsvTable.INVISIBLE_CHARACTERS:
            assert lines == []  # K-137: the guide has no invisible character
            continue
        assert lines and all(line.startswith(f"{job_id},") for line in lines)


def test_report_of_failed_or_unknown_job_is_refused(tmp_path: Path) -> None:
    core = make(tmp_path, (RAISES,))
    try:
        job_id, _ = core.submit(GUIDE)
        assert core.wait(job_id).status is JobStatus.FAILED
        with pytest.raises(JobFailedError):
            core.service.report(job_id, ReportFormat.JSON)
        with pytest.raises(JobNotFoundError):
            core.service.report("no-such-job", ReportFormat.CSV)
    finally:
        core.close()
