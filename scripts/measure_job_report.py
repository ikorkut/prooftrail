"""Measure one job and its reports on data set (a) (4. oturum, 1. parça B; docs/olcumler.md).

Data set (a) of measure_core.py: ~10 MiB, one actor and asset, a login_failed every second.
Each run is a separate process with a new, empty database in a temporary directory:

  job          create_job -> COMPLETED, through the real worker (as T-34)
  report_json  the three-layer JSON report
  report_csv   the CSV evidence table
  findings     GET /findings body

Steps inside them (parse_file, save_import, save_results, load_events, ...) are timed by
wrapping the functions. The job id and the clock are fixed, so the outputs of every run (and of
two code versions) are byte-comparable: their SHA-256 and a digest of the result tables are
printed. Nothing is written to the repository; --save DIR keeps the outputs for ``cmp``.

Usage: .venv/bin/python scripts/measure_job_report.py [runs] [--save DIR]
"""

import hashlib
import json
import resource
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest import mock

from measure_core import generate

from prooftrail.config import parse_config
from prooftrail.core import pipeline, report
from prooftrail.core.startup import start_application
from prooftrail.domain import CsvTable, FileFormat, JobStatus, ReportFormat
from prooftrail.persistence import database

ROOT = Path(__file__).resolve().parents[1]
SIZE_BYTES = 10 * 1024 * 1024
FIXED_JOB_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
FIXED_NOW = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
RESULT_TABLES = (
    "event",
    "incident",
    "finding",
    "finding_evidence",
    "finding_relation",
    "risk_breakdown",
)
STEPS = (
    ("job: parse_file", pipeline, "parse_file"),
    ("job: classify", pipeline, "classify"),
    ("job: run_analysis", pipeline, "run_analysis"),
    ("job: correlate", pipeline, "correlate"),
    ("job: assess", pipeline, "assess"),
    ("db: stored_hashes", database.Database, "stored_hashes"),
    ("db: save_import", database.Database, "save_import"),
    ("db: save_results", database.Database, "save_results"),
    ("db: load_events", database.Database, "load_events"),
    ("db: load_analysis", database.Database, "load_analysis"),
    ("report: build_report", report, "build_report"),
    ("report: build_findings", report, "build_findings"),
    ("report: render_json", report, "render_json"),
    ("report: render_csv", report, "render_csv"),
)
OUTPUTS = ("report_json", "report_csv", "findings")


def fix_job_id_and_clock() -> None:
    """One job per process, so the module-level patches touch nothing else."""
    mock.patch("uuid.uuid4", return_value=FIXED_JOB_ID).start()  # persistence: uuid.uuid4()
    mock.patch.object(database, "_now", lambda now: FIXED_NOW if now is None else now).start()


def time_steps(times: dict[str, float]) -> None:
    for label, owner, name in STEPS:
        original = getattr(owner, name)

        def timed(*args: Any, _f: Callable[..., Any] = original, _l: str = label, **kw: Any) -> Any:
            started = time.perf_counter()
            try:
                return _f(*args, **kw)
            finally:
                times[_l] = times.get(_l, 0.0) + time.perf_counter() - started

        setattr(owner, name, timed)


def config_text(db_path: Path) -> str:
    text = (ROOT / "config.toml").read_text(encoding="utf-8")
    return text.replace('"sqlite:///./data/prooftrail.db"', f'"sqlite:///{db_path}"', 1)


def tables_digest(db_path: Path, job_id: str) -> str:
    digest = hashlib.sha256()
    with sqlite3.connect(db_path) as conn:
        for table in RESULT_TABLES:
            for row in conn.execute(f"SELECT * FROM {table} ORDER BY 1"):
                digest.update(repr(row).replace(job_id, "JOB").encode())
    return digest.hexdigest()


def one_run(source: Path, save: Path | None) -> dict[str, Any]:
    fix_job_id_and_clock()
    times: dict[str, float] = {}
    time_steps(times)
    totals: dict[str, float] = {}
    hashes: dict[str, str] = {}
    with tempfile.TemporaryDirectory(prefix="prooftrail-measure-") as tmp:
        db_path = Path(tmp) / "prooftrail.db"
        app = start_application(parse_config(config_text(db_path)))
        try:
            upload = app.service.new_upload_path()
            upload.write_bytes(source.read_bytes())
            started = time.perf_counter()
            job_id = app.service.create_job(upload, source.name, FileFormat.CSV)
            finished = (JobStatus.COMPLETED, JobStatus.FAILED)
            while app.service.job_status(job_id).status not in finished:
                time.sleep(0.02)
            totals["job"] = time.perf_counter() - started
            if app.service.job_status(job_id).status is not JobStatus.COMPLETED:
                raise SystemExit("the job failed")
            calls: dict[str, Callable[[], bytes]] = {
                "report_json": lambda: app.service.report(job_id, ReportFormat.JSON),
                "report_csv": lambda: app.service.report(
                    job_id, ReportFormat.CSV, CsvTable.EVIDENCE
                ),
                "findings": lambda: app.service.findings(job_id),
            }
            for label, call in calls.items():
                started = time.perf_counter()
                body = call()
                totals[label] = time.perf_counter() - started
                hashes[label] = hashlib.sha256(body).hexdigest()
                if save is not None:
                    (save / f"{label}.out").write_bytes(body)
        finally:
            app.shutdown()
        hashes["result_tables"] = tables_digest(db_path, job_id)
    return {
        "totals": totals,
        "steps": times,
        "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,  # Linux: KiB
        "sha256": hashes,
    }


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ["--one"]:
        save = Path(args[2]) if len(args) > 2 else None
        print(json.dumps(one_run(Path(args[1]), save)))
        return
    save_dir = None
    if "--save" in args:
        at = args.index("--save")
        save_dir = Path(args[at + 1]).resolve()
        save_dir.mkdir(parents=True, exist_ok=True)
        del args[at : at + 2]
    runs = int(args[0]) if args else 3
    with tempfile.TemporaryDirectory(prefix="prooftrail-data-") as tmp:
        source = Path(tmp) / "a.csv"
        rows = generate("a", source, SIZE_BYTES)
        print(
            f"Python {sys.version.split()[0]}; data set a: {rows} rows, {source.stat().st_size} B"
        )
        results = []
        for _ in range(runs):
            command = [sys.executable, __file__, "--one", str(source)]
            if save_dir is not None:
                command.append(str(save_dir))
            output = subprocess.run(command, check=True, capture_output=True, text=True).stdout
            results.append(json.loads(output))

    def line(label: str, values: list[float], unit: str = "s") -> None:
        cells = " / ".join(f"{v:.2f}" for v in values)
        print(f"{label:24} {cells:30} median {statistics.median(values):7.2f} {unit}")

    for label in ("job", *OUTPUTS):
        line(label, [r["totals"][label] for r in results])
    for label, _, _ in STEPS:
        line("  " + label, [r["steps"].get(label, 0.0) for r in results])
    line("peak RSS", [r["peak_rss_mib"] for r in results], "MiB")
    print("load_events runs once per report output (3 per run).")
    for name in (*OUTPUTS, "result_tables"):
        found = {r["sha256"][name] for r in results}
        same = "same in every run" if len(found) == 1 else "DIFFERENT between runs"
        print(f"sha256 {name:14} {', '.join(sorted(found))}  ({same})")


if __name__ == "__main__":
    main()
