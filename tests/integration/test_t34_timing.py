"""T-34 (K-52, K-57): ~10 MB dense CSV, analysis including ingest, median of 3 runs <= 30 s.

Data set (a) of scripts/measure_core.py, generated during the test and never stored: one actor
and asset, a login_failed (severity 2) every second, as many rows as fit into 10 MiB. Each run
uses a new, empty database, so every event is new. Time = from create_job to COMPLETED, through
the real worker (ingest, plugins, correlation, risk, both transactions). The reports' time is not
part of T-34. The minimum, median and maximum are printed for TEST_REPORT.md.

Run alone: .venv/bin/pytest -m slow
"""

import statistics
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from prooftrail.core.startup import start_application
from prooftrail.domain import FileFormat, JobStatus
from tests.integration.core_support import settings_for

LIMIT_SECONDS = 30.0
RUNS = 3
SIZE_BYTES = 10 * 1024 * 1024
HEADER = "event_id,timestamp,source,asset_id,event_type,severity,actor\n"


def generate(path: Path) -> int:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    lines, written, rows = [HEADER], len(HEADER), 0
    while True:
        ts = (start + timedelta(seconds=rows)).strftime("%Y-%m-%dT%H:%M:%SZ")
        line = f"E{rows:07d},{ts},auth,LAB-01,login_failed,2,u1\n"
        if written + len(line) > SIZE_BYTES:
            break
        lines.append(line)
        written += len(line)
        rows += 1
    path.write_text("".join(lines), encoding="utf-8")
    return rows


def one_run(data: Path, source: Path) -> float:
    app = start_application(settings_for(data / "prooftrail.db"))
    try:
        upload = app.service.new_upload_path()
        upload.write_bytes(source.read_bytes())
        started = time.perf_counter()
        job_id = app.service.create_job(upload, source.name, FileFormat.CSV)
        while app.service.job_status(job_id).status not in (JobStatus.COMPLETED, JobStatus.FAILED):
            if time.perf_counter() - started > 10 * LIMIT_SECONDS:
                raise AssertionError("T-34: the job did not finish in 300 s")
            time.sleep(0.05)
        elapsed = time.perf_counter() - started
        record = app.service.job_status(job_id)
        assert record.status is JobStatus.COMPLETED, record.error_code
        return elapsed
    finally:
        app.shutdown()


@pytest.mark.slow
def test_t34_dense_10mb_median_of_three_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "t34_a.csv"
    rows = generate(source)
    assert 9 * 1024 * 1024 < source.stat().st_size <= SIZE_BYTES
    times = [one_run(tmp_path / f"run{k}", source) for k in range(1, RUNS + 1)]
    median = statistics.median(times)
    with capsys.disabled():
        print(
            f"\nT-34: {rows} rows, {source.stat().st_size} bytes; "
            f"min {min(times):.2f} s, median {median:.2f} s, max {max(times):.2f} s "
            f"(runs: {', '.join(f'{t:.2f}' for t in times)}; Python {sys.version.split()[0]})",
        )
    assert median <= LIMIT_SECONDS
