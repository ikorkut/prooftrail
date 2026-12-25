"""Measure ingest and plugin time on ~10 MB of dense data (K-57; T-34 is a later test).

Data: one actor and asset, one login_failed per second. The file is generated in a temporary
directory and deleted afterwards; it never enters the repository.

Usage: .venv/bin/python scripts/measure_core.py [size_mb]
"""

import json
import resource
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from prooftrail.analysis import run_analysis
from prooftrail.config import load_config
from prooftrail.domain import FileFormat, Finding, format_utc
from prooftrail.ingest import classify, parse_file, precheck
from prooftrail.plugins.manager import load_plugins

ROOT = Path(__file__).resolve().parents[1]
HEADER = "event_id,timestamp,source,asset_id,event_type,severity,actor\n"


def peak_rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # Linux: KiB


def generate(path: Path, size_bytes: int) -> int:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    rows = 0
    written = len(HEADER)
    with path.open("w", encoding="utf-8", newline="") as fh:
        fh.write(HEADER)
        while True:
            ts = (start + timedelta(seconds=rows)).strftime("%Y-%m-%dT%H:%M:%SZ")
            line = f"E{rows:07d},{ts},auth,LAB-01,login_failed,2,u1\n"
            if written + len(line) > size_bytes:
                return rows
            fh.write(line)
            written += len(line)
            rows += 1


def timed[**P, T](
    label: str,
    results: list[tuple[str, float, float]],
    fn: Callable[P, T],
    *args: P.args,
    **kwargs: P.kwargs,
) -> T:
    started = time.perf_counter()
    value = fn(*args, **kwargs)
    results.append((label, time.perf_counter() - started, peak_rss_mb()))
    return value


def main() -> None:
    size_mb = float(sys.argv[1]) if len(sys.argv) > 1 else 10.0
    settings = load_config(ROOT / "config.toml")
    plugins = load_plugins(settings.plugins.enabled)
    steps: list[tuple[str, float, float]] = []
    with tempfile.TemporaryDirectory(prefix="prooftrail-measure-") as tmp:
        path = Path(tmp) / "dense.csv"
        rows = generate(path, int(size_mb * 1024 * 1024))
        size = path.stat().st_size
        print(f"Python {sys.version.split()[0]}; file {size / 1024 / 1024:.2f} MiB, {rows} rows")
        print(f"start: peak RSS {peak_rss_mb():.1f} MiB")
        timed("precheck", steps, precheck, path, FileFormat.CSV)
        parsed = timed("ingest: parse_file", steps, parse_file, path, FileFormat.CSV)
        result = timed("ingest: classify", steps, classify, parsed, {})
        events = result.events
        findings: list[Finding] = []
        for plugin in plugins:
            findings += timed(
                f"plugin: {plugin.name}", steps, run_analysis, events, [plugin], settings.analysis
            )
        timed(
            "analysis engine (all plugins)", steps, run_analysis, events, plugins, settings.analysis
        )

    print(f"{'step':34} {'seconds':>8} {'peak RSS MiB':>13}")
    for label, seconds, rss in steps:
        print(f"{label:34} {seconds:8.2f} {rss:13.1f}")
    ingest = sum(s for label, s, _ in steps if label.startswith(("precheck", "ingest")))
    engine = steps[-1][1]
    print(f"{'ingest total (incl. precheck)':34} {ingest:8.2f}")
    print(f"{'ingest + engine':34} {ingest + engine:8.2f}   (budget 30 s incl. correlation, DB)")

    print(f"events: {len(events)}, findings: {len(findings)}")
    for finding in findings:
        windows_json = json.dumps(
            [
                {
                    "first_event_id": w.first_event_id,
                    "last_event_id": w.last_event_id,
                    "first_ts": format_utc(w.first_ts),
                    "last_ts": format_utc(w.last_ts),
                    "count": w.count,
                }
                for w in finding.windows
            ],
            separators=(",", ":"),
        )
        print(
            f"  {finding.plugin_name}: n={finding.signal.n}, windows={len(finding.windows)}, "
            f"windows JSON={len(windows_json) / 1024 / 1024:.2f} MiB, "
            f"contributing={len(finding.contributing_event_ids)}"
        )


if __name__ == "__main__":
    main()
