"""Measure the web interface's read endpoints on data set (a) (4. oturum, 2. parça; K-121).

Data set (a) of measure_core.py: ~10 MiB, one actor and asset, a login_failed every second.
Its single incident holds one burst finding with ~174 thousand evidence events, the largest
group the interface has to open. One job runs through the real worker; then every endpoint is
called ``runs`` times through the real application (TestClient: routing, JSON, headers) and
the minimum, median and maximum time and the body size are printed.

The report preview is timed twice: the first call builds the full report (uncached), later
calls come from memory. ``/report`` and ``/findings`` are timed for comparison.

Usage: .venv/bin/python scripts/measure_ui.py [runs] [--keep DIR]
  --keep DIR  keep the database in DIR (reused if it already holds the analysis)
"""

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


def analysed_job(app: Application, folder: Path) -> tuple[str, float | None]:
    done = [r for r in app.service.list_jobs() if r.status is JobStatus.COMPLETED]
    if done:
        return done[0].job_id, None
    source = folder / "a.csv"
    generate("a", source, SIZE_BYTES)
    upload = app.service.new_upload_path()
    upload.write_bytes(source.read_bytes())
    source.unlink()
    started = time.perf_counter()
    job_id = app.service.create_job(upload, "a.csv", FileFormat.CSV)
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


def main() -> None:
    args = sys.argv[1:]
    keep = Path(args[args.index("--keep") + 1]) if "--keep" in args else None
    numbers = [a for a in args if a.isdigit()]
    runs = int(numbers[0]) if numbers else 3
    with tempfile.TemporaryDirectory(prefix="prooftrail-ui-") as tmp:
        folder = keep or Path(tmp)
        folder.mkdir(parents=True, exist_ok=True)
        app = start_application(parse_config(config_text(folder / "prooftrail.db")))
        try:
            job_id, job_seconds = analysed_job(app, folder)
            client = TestClient(create_app(app), base_url="http://127.0.0.1")

            def get(path: str) -> Callable[[], bytes]:
                def call() -> bytes:
                    response = client.get(f"{API}/{path}")
                    assert response.status_code == 200, (path, response.text[:200])
                    return response.content

                return call

            detail = client.get(f"{API}/analyses/{job_id}/incidents/1").json()
            evidence_total = client.get(f"{API}/analyses/{job_id}/findings/1").json()["evidence"][
                "total"
            ]
            print(f"job {job_id}: incident 1 has {detail['incident']['event_count']} events")
            print(f"finding 1 has {evidence_total} evidence events")
            if job_seconds is not None:
                print(f"analysis: {job_seconds:.2f} s")
            last_page = max(0, evidence_total - 50)
            calls = [
                ("incidents (page of 20)", get("incidents")),
                ("incidents?job_id", get(f"incidents?job_id={job_id}&latest_only=false&limit=1")),
                ("incident detail", get(f"analyses/{job_id}/incidents/1")),
                ("finding-list", get(f"analyses/{job_id}/finding-list")),
                ("finding detail, first 50", get(f"analyses/{job_id}/findings/1")),
                (
                    "finding detail, last 50",
                    get(f"analyses/{job_id}/findings/1?evidence_offset={last_page}"),
                ),
                ("issues", get(f"analyses/{job_id}/issues")),
                ("settings", get("settings")),
                ("analyses (list)", get("analyses?limit=20")),
            ]
            print(f"{'endpoint':32} {'min':>7} {'median':>7} {'max':>7}  bytes")
            for label, call in calls:
                times, size = timed(call, runs)
                print(
                    f"{label:32} {min(times):7.3f} {statistics.median(times):7.3f} "
                    f"{max(times):7.3f}  {size}"
                )
            first, size = timed(get(f"analyses/{job_id}/report-preview"), 1)
            print(f"{'report-preview (built)':32} {first[0]:7.3f} {'':7} {'':7}  {size}")
            times, size = timed(get(f"analyses/{job_id}/report-preview"), runs)
            print(
                f"{'report-preview (cached)':32} {min(times):7.3f} "
                f"{statistics.median(times):7.3f} {max(times):7.3f}  {size}"
            )
            for label, path in (
                ("/report (json), comparison", f"analyses/{job_id}/report"),
                ("/findings, comparison", f"analyses/{job_id}/findings"),
            ):
                once, size = timed(get(path), 1)
                print(f"{label:32} {once[0]:7.3f} {'':7} {'':7}  {size}")
        finally:
            app.shutdown()


if __name__ == "__main__":
    main()
