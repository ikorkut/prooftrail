"""Measure K-123's worst case: a 10 MiB file whose every id is already stored with other content.

Data set (a) of measure_core.py is analysed first (~175 thousand events). Then the same ids come
again with other content (severity 3 instead of 2): every event is a new version, so the batch
holds one id reuse per event and the report's verification layer names all of them. Both
uploads run through the real worker; the read endpoints are then called ``runs`` times through
the real application (TestClient) and the minimum, median and maximum time and the body size
are printed, with the database size after each upload.

Files and the database live in a temporary directory and are deleted afterwards.

Usage: PYTHONPATH=src:scripts .venv/bin/python scripts/measure_variants.py [runs]
"""

import json
import statistics
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from measure_core import generate
from starlette.testclient import TestClient

from prooftrail.api.app import create_app
from prooftrail.config import parse_config
from prooftrail.core.startup import Application, start_application
from prooftrail.domain import FileFormat, JobStatus

ROOT = Path(__file__).resolve().parents[1]
SIZE_BYTES = 10 * 1024 * 1024
API = "/api/v1"


def config_text(db_path: Path) -> str:
    text = (ROOT / "config.toml").read_text(encoding="utf-8")
    return text.replace('"sqlite:///./data/prooftrail.db"', f'"sqlite:///{db_path}"', 1)


def analyse(app: Application, source: Path) -> tuple[str, float]:
    upload = app.service.new_upload_path()
    upload.write_bytes(source.read_bytes())
    started = time.perf_counter()
    job_id = app.service.create_job(upload, source.name, FileFormat.CSV)
    while app.service.job_status(job_id).status not in (JobStatus.COMPLETED, JobStatus.FAILED):
        time.sleep(0.05)
    if app.service.job_status(job_id).status is not JobStatus.COMPLETED:
        raise SystemExit("the job failed")
    return job_id, time.perf_counter() - started


def timed(call: Callable[[], bytes], runs: int) -> tuple[list[float], int]:
    times, size = [], 0
    for _ in range(runs):
        started = time.perf_counter()
        size = len(call())
        times.append(time.perf_counter() - started)
    return times, size


def mib(path: Path) -> float:
    wal = path.with_name(path.name + "-wal")
    return round((path.stat().st_size + (wal.stat().st_size if wal.exists() else 0)) / 2**20, 1)


def main() -> None:
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    with tempfile.TemporaryDirectory(prefix="prooftrail-variants-") as tmp:
        folder = Path(tmp)
        db_path = folder / "prooftrail.db"
        first, second = folder / "a.csv", folder / "a_other_content.csv"
        rows = generate("a", first, SIZE_BYTES)
        text = first.read_text(encoding="utf-8")
        second.write_text(text.replace(",login_failed,2,u1\n", ",login_failed,3,u1\n"), "utf-8")
        app = start_application(parse_config(config_text(db_path)))
        try:
            first_job, first_s = analyse(app, first)
            first_db = mib(db_path)
            job_id, second_s = analyse(app, second)
            second_db = mib(db_path)
            client = TestClient(create_app(app), base_url="http://127.0.0.1:8000")
            job = client.get(f"{API}/analyses/{job_id}").json()
            print(f"{rows} rows per file; {runs} runs per endpoint")
            print(f"first upload (empty database): {first_s:.2f} s, database {first_db} MiB")
            print(
                f"second upload (every id other content): {second_s:.2f} s, "
                f"database {second_db} MiB"
            )
            print("counters:", json.dumps(job["counters"]))
            print("notices.id_reuses:", json.dumps(job["notices"]["id_reuses"]))
            calls: list[tuple[str, Callable[[], bytes]]] = [
                ("GET /analyses (list)", lambda: client.get(f"{API}/analyses").content),
                ("GET /analyses/{id}", lambda: client.get(f"{API}/analyses/{job_id}").content),
                (
                    "GET /analyses/{id}/incidents/1",
                    lambda: client.get(f"{API}/analyses/{job_id}/incidents/1").content,
                ),
                (
                    "GET .../report-preview",
                    lambda: client.get(f"{API}/analyses/{job_id}/report-preview").content,
                ),
                (
                    "GET .../report (JSON)",
                    lambda: client.get(f"{API}/analyses/{job_id}/report?format=json").content,
                ),
                (
                    "GET .../report (CSV issues)",
                    lambda: (
                        client.get(
                            f"{API}/analyses/{job_id}/report?format=csv&table=issues"
                        ).content
                    ),
                ),
                (
                    "GET first job's report (JSON)",
                    lambda: client.get(f"{API}/analyses/{first_job}/report?format=json").content,
                ),
            ]
            print(f"{'endpoint':34}{'min':>8}{'median':>8}{'max':>8}{'bytes':>12}")
            for label, call in calls:
                times, size = timed(call, runs)
                print(
                    f"{label:34}{min(times):8.3f}{statistics.median(times):8.3f}"
                    f"{max(times):8.3f}{size:12d}"
                )
            report = client.get(f"{API}/analyses/{job_id}/report?format=json").json()
            print("executive text with the reuse sentence:")
            print(" ", [t for t in report["executive_summary"]["text"] if "kimliği" in t])
            print("verification.id_reuses:", len(report["verification"]["id_reuses"]))
        finally:
            app.shutdown()


if __name__ == "__main__":
    main()
