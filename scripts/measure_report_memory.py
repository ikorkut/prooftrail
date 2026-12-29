"""Memory of report generation at growing sizes (B3, before K-138 sets a budget).

The input of the audit: N actor/asset pairs, each with 24 severity 4 ``file_changed`` events
one second apart. Every pair is analysed (24 CriticalSeverity findings and a MassFileChange
finding per pair, with their relations), then the report is produced as the API does
(``JobService.report``), each in its own process so that peaks do not add up.

    python scripts/measure_report_memory.py prepare N DIR      # database for N pairs in DIR
    python scripts/measure_report_memory.py measure DIR WHAT   # WHAT: json, preview or a table
    python scripts/measure_report_memory.py run DIR N [N ...]  # both, for every N, one at a time
    python scripts/measure_report_memory.py prepare t34 DIR    # T-34's data (a) instead

``t34`` is the dense data (a) of T-34: one actor and asset, a ``login_failed`` (severity 2)
every second, as many rows as fit into 10 MiB; a second shape to check the estimate of K-138.

Memory is the resident set (RSS) the kernel reports. The peak is reset (``clear_refs``) before
each stage; for every stage the peak above the RSS before it is printed (events read, stored
analysis read, report built, bytes rendered), and ``peak_mib`` is the highest RSS of all stages
above the process's RSS before the report (the application started, nothing read).
``prepare`` prints the analysis process's own peak RSS. One job at a time: the
parent watches ``MemAvailable`` and stops the child when it falls below 1 GiB. The database is
a new one under DIR (never the user's); DIR should be under data/external (tmpfs is memory).
"""

import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

EVENTS_PER_PAIR = 24
FLOOR_MIB = 1024


def rss_mib(key: str = "VmRSS") -> float:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith(key + ":"):
            return int(line.split()[1]) / 1024
    raise SystemExit(f"{key} not in /proc/self/status")


def reset_peak() -> None:
    Path("/proc/self/clear_refs").write_text("5")


def available_mib() -> float:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) / 1024
    raise SystemExit("MemAvailable not in /proc/meminfo")


def config_text(folder: Path) -> str:
    text = (ROOT / "config.toml").read_text(encoding="utf-8")
    return text.replace(
        '"sqlite:///./data/prooftrail.db"', f'"sqlite:///{folder / "prooftrail.db"}"', 1
    )


def t34_rows() -> bytes:
    from datetime import UTC, datetime, timedelta

    start, size = datetime(2026, 1, 1, tzinfo=UTC), 10 * 1024 * 1024
    header = "event_id,timestamp,source,asset_id,event_type,severity,actor\n"
    lines, written, n = [header], len(header), 0
    while True:
        ts = (start + timedelta(seconds=n)).strftime("%Y-%m-%dT%H:%M:%SZ")
        line = f"E{n:07d},{ts},auth,LAB-01,login_failed,2,u1\n"
        if written + len(line) > size:
            return "".join(lines).encode()
        lines.append(line)
        written += len(line)
        n += 1


def rows(pairs: int) -> bytes:
    lines = ["event_id,timestamp,source,asset_id,event_type,severity,actor"]
    for p in range(pairs):
        for i in range(EVENTS_PER_PAIR):
            lines.append(
                f"P{p:04d}-{i:02d},2026-01-01T10:00:{i:02d}Z,file,A{p:04d},file_changed,4,u{p:04d}"
            )
    return ("\n".join(lines) + "\n").encode()


def service(folder: Path) -> Any:
    from prooftrail.config import parse_config
    from prooftrail.core.startup import start_application

    return start_application(parse_config(config_text(folder)))


def prepare(pairs: int | None, folder: Path) -> None:
    from prooftrail.domain import FileFormat, JobStatus

    folder.mkdir(parents=True, exist_ok=False)
    application = service(folder)
    try:
        jobs = application.service
        data = t34_rows() if pairs is None else rows(pairs)
        path = jobs.new_upload_path()
        path.write_bytes(data)
        start = time.monotonic()
        job_id = jobs.create_job(path, f"olcum_{pairs}.csv", FileFormat.CSV)
        while jobs.job_status(job_id).status not in (JobStatus.COMPLETED, JobStatus.FAILED):
            time.sleep(0.2)
        record = jobs.job_status(job_id)
        assert record.status is JobStatus.COMPLETED, record
        rows_read = application.db.report_rows(job_id)
        from sqlalchemy import func, select

        from prooftrail.persistence.models import (
            FindingEvidenceRow,
            FindingRelationRow,
            FindingRow,
            IncidentRow,
        )

        db = application.db
        with db.engine.connect() as conn:
            counts = {
                name: int(conn.scalar(select(func.count()).select_from(model)) or 0)
                for name, model in (
                    ("incidents", IncidentRow),
                    ("findings", FindingRow),
                    ("evidence", FindingEvidenceRow),
                    ("relations", FindingRelationRow),
                )
            }
        print(
            json.dumps(
                {
                    "pairs": pairs if pairs is not None else "t34",
                    "job_id": job_id,
                    "upload_bytes": len(data),
                    "analysis_seconds": round(time.monotonic() - start, 1),
                    "analysis_peak_mib": round(rss_mib("VmHWM"), 1),
                    **counts,
                    "report_rows": rows_read,
                }
            )
        )
        (folder / "job.json").write_text(json.dumps({"job_id": job_id, **counts}))
    finally:
        application.shutdown()


def measure(folder: Path, what: str) -> None:
    from prooftrail.core.report import report_input
    from prooftrail.domain import CsvTable
    from prooftrail.reporting import build_preview, build_report, render_csv, render_json

    job_id = json.loads((folder / "job.json").read_text())["job_id"]
    application = service(folder)
    try:
        jobs = application.service
        record = jobs.require_completed(job_id)
        db = application.db
        base = rss_mib()
        stages: dict[str, Any] = {"base_mib": round(base, 1)}
        peaks: list[float] = []
        start = time.monotonic()

        def stage(name: str, work: Any) -> Any:
            before = rss_mib()
            reset_peak()
            result = work()
            peak = rss_mib("VmHWM")
            peaks.append(peak)
            stages[name] = round(peak - before, 1)
            return result

        # report_input reads events and the stored analysis; read them first on their own so
        # each has its stage (the second read inside report_input reuses nothing: no cache).
        events = stage("events_mib", lambda: db.load_events(record.job_id))
        del events
        stored = stage("analysis_mib", lambda: db.load_analysis(record.job_id))
        del stored
        data = stage("input_mib", lambda: report_input(db, record))
        stages["after_input_mib"] = round(rss_mib() - base, 1)
        report = stage("build_mib", lambda: build_report(data))
        stages["after_build_mib"] = round(rss_mib() - base, 1)
        if what == "json":
            body = stage("render_mib", lambda: render_json(report))
        elif what == "preview":
            body = stage("render_mib", lambda: render_json(build_preview(report)))
        else:
            body = stage("render_mib", lambda: render_csv(report, CsvTable(what)))
        stages["peak_mib"] = round(max(peaks[2:]) - base, 1)
        stages["seconds"] = round(time.monotonic() - start, 1)
        stages["bytes"] = len(body)
        stages["what"] = what
        print(json.dumps(stages))
    finally:
        application.shutdown()


def guarded(args: list[str]) -> str:
    """Run this script with ``args`` in a child process; stop it below the memory floor."""
    child = subprocess.Popen(
        [sys.executable, "-I", __file__, *args], stdout=subprocess.PIPE, text=True
    )
    lowest = [available_mib()]

    def watch() -> None:
        while child.poll() is None:
            free = available_mib()
            lowest[0] = min(lowest[0], free)
            if free < FLOOR_MIB:
                child.kill()
                return
            time.sleep(0.2)

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    out, _ = child.communicate()
    watcher.join()
    if child.returncode != 0:
        raise SystemExit(
            f"{args}: stopped (exit {child.returncode}; lowest available {lowest[0]:.0f} MiB)"
        )
    line = out.strip().splitlines()[-1]
    return json.dumps({**json.loads(line), "lowest_available_mib": round(lowest[0])})


def main() -> int:
    command, *rest = sys.argv[1:]
    if command == "prepare":
        prepare(None if rest[0] == "t34" else int(rest[0]), Path(rest[1]))
    elif command == "measure":
        measure(Path(rest[0]), rest[1])
    elif command == "run":
        base, sizes = Path(rest[0]), [int(n) for n in rest[1:]]
        whats = ["json", "preview", "summary", "findings", "evidence", "relations", "issues"]
        for pairs in sizes:
            folder = base / f"pairs_{pairs}"
            print(guarded(["prepare", str(pairs), str(folder)]), flush=True)
            for what in whats:
                print(guarded(["measure", str(folder), what]), flush=True)
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
