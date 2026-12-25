"""Measure the core from ingest to the database on ~10 MB data sets (K-57; T-34 is a later test).

Data sets (one actor and asset; the timestamp advances one second per row):

  a        login_failed, severity 2
  b        login_failed, severity 4
  c        5 x login_failed (severity 2), then 1 x login_success (severity 1), repeated
  c-prime  as c, but each group starts 301 s after the previous group's success
           (separate chains; proposed by Claude Code to load the correlation)

The database (SQLite, WAL) lives in the same temporary directory.
Each data set runs in its own process, so peak RSS (ru_maxrss) is not carried over. Files are
generated in a temporary directory and deleted afterwards; they never enter the repository.
No report or API time is included.

Usage: .venv/bin/python scripts/measure_core.py [size_mb] [data set ...]
"""

import json
import resource
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from prooftrail.analysis import run_analysis
from prooftrail.config import load_config
from prooftrail.correlation import correlate
from prooftrail.domain import FileFormat, ImportRecord
from prooftrail.ingest import IngestResult, classify, parse_file, precheck
from prooftrail.persistence import Database, stored_windows
from prooftrail.plugins.manager import load_plugins, rule_set_version
from prooftrail.risk import RISK_MODEL_VERSION, assess

ROOT = Path(__file__).resolve().parents[1]
HEADER = "event_id,timestamp,source,asset_id,event_type,severity,actor\n"
DATA_SETS = ("a", "b", "c", "c-prime")
STEPS = (
    "precheck",
    "parse_file",
    "db: stored hashes",
    "classify",
    "db: transaction 1",
    "plugins",
    "correlation",
    "risk",
    "db: transaction 2",
)


def peak_rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # Linux: KiB


def row(kind: str, number: int) -> tuple[int, str, int]:
    """(second offset, event_type, severity) of row ``number``."""
    if kind == "a":
        return number, "login_failed", 2
    if kind == "b":
        return number, "login_failed", 4
    group, position = divmod(number, 6)
    etype, severity = ("login_success", 1) if position == 5 else ("login_failed", 2)
    if kind == "c":
        return number, etype, severity
    return group * (5 + 301) + position, etype, severity  # c-prime: last row +301 s -> next group


def generate(kind: str, path: Path, size_bytes: int) -> int:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    rows = 0
    written = len(HEADER)
    with path.open("w", encoding="utf-8", newline="") as fh:
        fh.write(HEADER)
        while True:
            offset, etype, severity = row(kind, rows)
            ts = (start + timedelta(seconds=offset)).strftime("%Y-%m-%dT%H:%M:%SZ")
            line = f"E{rows:07d},{ts},auth,LAB-01,{etype},{severity},u1\n"
            if written + len(line) > size_bytes:
                return rows
            fh.write(line)
            written += len(line)
            rows += 1


def timed[**P, T](
    times: dict[str, float], label: str, fn: Callable[P, T], *args: P.args, **kwargs: P.kwargs
) -> T:
    started = time.perf_counter()
    value = fn(*args, **kwargs)
    times[label] = time.perf_counter() - started
    return value


def import_record(path: Path, result: IngestResult) -> ImportRecord:
    """What core will build in session 3 (K-96)."""
    return ImportRecord(
        filename=path.name,
        file_format=FileFormat.CSV,
        size_bytes=path.stat().st_size,
        counters=result.counters,
        row_issues=result.row_issues,
        warnings=result.warnings,
        converted_timestamp_count=result.converted_timestamp_count,
        dataset_hash=result.dataset_hash,
        new_events=result.new_events,
        content_hashes=result.content_hashes,
        event_ids=tuple(e.event_id for e in result.events),
    )


def mib(path: Path) -> float:
    return round(path.stat().st_size / 1024 / 1024, 2) if path.exists() else 0.0


def measure(kind: str, size_mb: float) -> dict[str, object]:
    settings = load_config(ROOT / "config.toml")
    plugins = load_plugins(settings.plugins.enabled)
    times: dict[str, float] = {}
    with tempfile.TemporaryDirectory(prefix="prooftrail-measure-") as tmp:
        path = Path(tmp) / f"{kind}.csv"
        db_path = Path(tmp) / "prooftrail.db"
        rows = generate(kind, path, int(size_mb * 1024 * 1024))
        size = path.stat().st_size
        db = Database(db_path)
        db.create_schema()
        job_id = db.create_job()
        db.start_job(job_id, rule_set_version(plugins), RISK_MODEL_VERSION, settings.config_hash)
        timed(times, "precheck", precheck, path, FileFormat.CSV)
        parsed = timed(times, "parse_file", parse_file, path, FileFormat.CSV)
        stored = timed(times, "db: stored hashes", db.stored_hashes, parsed.event_ids)
        result = timed(times, "classify", classify, parsed, stored)
        timed(times, "db: transaction 1", db.save_import, job_id, import_record(path, result))
        events = result.events
        findings = timed(times, "plugins", run_analysis, events, plugins, settings.analysis)
        correlation = timed(
            times,
            "correlation",
            correlate,
            events,
            findings,
            settings.analysis.correlation_window_seconds,
        )
        risk = timed(times, "risk", assess, events, correlation)
        timed(times, "db: transaction 2", db.save_results, job_id, correlation, risk)
        wal_mib = mib(db_path.with_name(db_path.name + "-wal"))
        db.close()  # the last connection checkpoints the WAL into the database file
        db_mib = mib(db_path)
    widest = max(findings, key=lambda f: len(f.windows), default=None)
    return {
        "data_set": kind,
        "size_mib": round(size / 1024 / 1024, 2),
        "rows": rows,
        "events": len(events),
        "times": times,
        "peak_rss_mib": round(peak_rss_mb(), 1),
        "findings": len(findings),
        "evidence_rows": sum(
            len(f.contributing_event_ids) + len(f.context_event_ids) for f in findings
        ),
        "incidents": len(correlation.incidents),
        "relations": len(correlation.relations),
        "max_windows": len(widest.windows) if widest else 0,
        "stored_windows": len(stored_windows(widest.windows)) if widest else 0,
        "db_mib": db_mib,
        "wal_mib_before_close": wal_mib,
        "top_score": str(max((r.score for r in risk.incidents), default="-")),
    }


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ["--one"]:
        print(json.dumps(measure(args[1], float(args[2]))))
        return
    size_mb = float(args[0]) if args else 10.0
    kinds = args[1:] or list(DATA_SETS)
    print(f"Python {sys.version.split()[0]}; {size_mb:g} MiB per data set")
    results = []
    for kind in kinds:
        output = subprocess.run(
            [sys.executable, __file__, "--one", kind, str(size_mb)],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        results.append(json.loads(output))
    head = f"{'':22}" + "".join(f"{r['data_set']:>12}" for r in results)
    print(head)
    for label in ("rows", "events"):
        print(f"{label:22}" + "".join(f"{r[label]:>12}" for r in results))
    for step in STEPS:
        print(f"{step + ' (s)':22}" + "".join(f"{r['times'][step]:>12.2f}" for r in results))
    print(f"{'TOTAL (s)':22}" + "".join(f"{sum(r['times'].values()):>12.2f}" for r in results))
    for label in (
        "peak_rss_mib",
        "findings",
        "evidence_rows",
        "incidents",
        "relations",
        "max_windows",
        "stored_windows",
        "db_mib",
        "wal_mib_before_close",
        "top_score",
    ):
        print(f"{label:22}" + "".join(f"{r[label]:>12}" for r in results))
    print("K-57: 30 s for data set a, database included; b is the reported worst case.")


if __name__ == "__main__":
    main()
