"""Measure the two new plugins on ~10 MB data sets (K-124, K-125; §6.9 targets).

Data sets (one actor and asset; generated in a temporary directory, deleted afterwards, never
in the repository):

  a            login_failed, severity 2, one per second (T-34's data; no new finding)
  two-sources  every row in one window, sources a, b, a, b, ... after one c; severity 1-4
               in turn; one microsecond apart (walking back would be O(n·w))
  ten-sources  every row in one 300 s window, 10 sources at random (fixed seed),
               severity 1-4 in turn: very many chains
  files        file_changed, severity 3, three per second (one MassFileChange finding)

For each data set, in its own process:

* each new plugin alone, on the ingested events (Analysis Engine included), 3 runs;
* the whole job through the real worker (ingest, plugins, correlation, risk, both
  transactions) with the five plugins of config.toml, 3 runs; for (a) also with the three
  old plugins, so the increase can be read.

Targets (§6.9): on (a) the job takes at most 10 % longer; SourceEscalation alone at most
10 s on every data set. Medians are compared; the minimum, median and maximum are printed.

Usage: .venv/bin/python scripts/measure_plugins.py [--runs N] [data set ...]
"""

import json
import random
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from prooftrail.analysis import run_analysis
from prooftrail.config import parse_config
from prooftrail.core.startup import start_application
from prooftrail.domain import FileFormat, JobStatus
from prooftrail.ingest import classify, parse_file, precheck
from prooftrail.plugins.manager import load_plugins

ROOT = Path(__file__).resolve().parents[1]
HEADER = "event_id,timestamp,source,asset_id,event_type,severity,actor\n"
SIZE_BYTES = 10 * 1024 * 1024
DATA_SETS = ("a", "two-sources", "ten-sources", "files")
NEW = ("MassFileChange", "SourceEscalation")
OLD_ONLY = (
    "mass_file_change:MassFileChange",
    "source_escalation:SourceEscalation",
    "web_error_burst:WebErrorBurst",
    "scan_alert:ScanAlert",
    "service_account_privilege:ServiceAccountPrivilege",
)  # removed for the "three old plugins" job
PLUGIN_LIMIT = 10.0  # SourceEscalation alone, seconds
JOB_INCREASE = 0.10  # on (a)


def row(kind: str, number: int, rng: random.Random) -> str:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    if kind == "a":
        ts, source, etype, severity = start + timedelta(seconds=number), "auth", "login_failed", 2
    elif kind == "two-sources":
        ts = start + timedelta(microseconds=number)
        source = "c" if number == 0 else ("a", "b")[number % 2]
        etype, severity = "app_event", 1 + number % 4
    elif kind == "ten-sources":
        ts = start + timedelta(seconds=number % 300)
        source, etype, severity = f"s{rng.randint(0, 9)}", "app_event", 1 + number % 4
    else:  # files
        ts, source = start + timedelta(seconds=number // 3), "file"
        etype, severity = "file_changed", 3
    # A fraction only where rows share a second; (a) is then byte for byte T-34's data.
    stamp = ts.strftime("%Y-%m-%dT%H:%M:%S.%fZ" if kind == "two-sources" else "%Y-%m-%dT%H:%M:%SZ")
    return f"E{number:07d},{stamp},{source},LAB-01,{etype},{severity},u1\n"


def generate(kind: str, path: Path) -> int:
    rng = random.Random(125)
    lines, written, rows = [HEADER], len(HEADER), 0
    while True:
        line = row(kind, rows, rng)
        if written + len(line) > SIZE_BYTES:
            break
        lines.append(line)
        written += len(line)
        rows += 1
    path.write_text("".join(lines), encoding="utf-8")
    return rows


def config_text(db_path: Path, old_plugins: bool) -> str:
    text = (ROOT / "config.toml").read_text(encoding="utf-8")
    text = text.replace('"sqlite:///./data/prooftrail.db"', f'"sqlite:///{db_path}"', 1)
    if old_plugins:
        lines = [
            line for line in text.splitlines() if not line.strip().strip('",').endswith(OLD_ONLY)
        ]
        text = "\n".join(lines) + "\n"
    return text


def job_seconds(folder: Path, source: Path, old_plugins: bool) -> tuple[float, str]:
    app = start_application(parse_config(config_text(folder / "prooftrail.db", old_plugins)))
    try:
        upload = app.service.new_upload_path()
        upload.write_bytes(source.read_bytes())
        started = time.perf_counter()
        job_id = app.service.create_job(upload, source.name, FileFormat.CSV)
        while app.service.job_status(job_id).status not in (JobStatus.COMPLETED, JobStatus.FAILED):
            time.sleep(0.05)
        elapsed = time.perf_counter() - started
        record = app.service.job_status(job_id)
        return elapsed, str(record.status.value) + (
            f" {record.error_code}" if record.error_code else ""
        )
    finally:
        app.shutdown()


def spread(values: list[float]) -> dict[str, float]:
    return {
        "min": round(min(values), 2),
        "median": round(statistics.median(values), 2),
        "max": round(max(values), 2),
    }


def measure(kind: str, runs: int, with_jobs: bool = True) -> dict[str, object]:
    settings = parse_config(config_text(Path("unused.db"), old_plugins=False))
    plugins = {p.name: p for p in load_plugins(settings.plugins.enabled)}
    with tempfile.TemporaryDirectory(prefix="prooftrail-plugins-") as tmp:
        folder = Path(tmp)
        source = folder / f"{kind}.csv"
        rows = generate(kind, source)
        precheck(source, FileFormat.CSV)
        events = classify(parse_file(source, FileFormat.CSV), {}).events
        alone: dict[str, object] = {}
        for name in NEW:
            times, found = [], 0
            for _ in range(runs):
                started = time.perf_counter()
                found = len(run_analysis(events, [plugins[name]], settings.analysis))
                times.append(time.perf_counter() - started)
            alone[name] = {**spread(times), "findings": found}
        jobs: dict[str, object] = {}
        for label, old in (("five plugins", False), ("three old plugins", True)):
            if not with_jobs or (old and kind != "a"):
                continue
            times, status = [], ""
            for k in range(runs):
                seconds, status = job_seconds(folder / f"{label}-{k}", source, old)
                times.append(seconds)
            jobs[label] = {**spread(times), "status": status}
    return {
        "data_set": kind,
        "rows": rows,
        "size_bytes": source.stat().st_size if source.exists() else SIZE_BYTES,
        "alone": alone,
        "jobs": jobs,
    }


def main() -> int:
    args = sys.argv[1:]
    if args[:1] == ["--one"]:
        print(json.dumps(measure(args[1], int(args[2]))))
        return 0
    runs = 3
    if args[:1] == ["--runs"]:
        runs, args = int(args[1]), args[2:]
    kinds = args or list(DATA_SETS)
    print(f"Python {sys.version.split()[0]}; {runs} runs; times in seconds (min / median / max)")
    failed = False
    for kind in kinds:
        out = subprocess.run(
            [sys.executable, __file__, "--one", kind, str(runs)],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        result = json.loads(out)
        print(f"\n{kind}: {result['rows']} rows")
        for name, value in result["alone"].items():
            print(f"  {name:18} alone  {value}")
        for label, value in result["jobs"].items():
            print(f"  job, {label:18} {value}")
        escalation = result["alone"]["SourceEscalation"]["median"]
        if escalation > PLUGIN_LIMIT:
            print(f"  TARGET MISSED: SourceEscalation median {escalation} s > {PLUGIN_LIMIT} s")
            failed = True
        if kind == "a":
            five = result["jobs"]["five plugins"]["median"]
            three = result["jobs"]["three old plugins"]["median"]
            increase = (five - three) / three
            print(f"  job increase on (a): {increase:+.1%} (target <= {JOB_INCREASE:.0%})")
            failed |= increase > JOB_INCREASE
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
