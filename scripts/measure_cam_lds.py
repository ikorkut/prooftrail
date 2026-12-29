"""Measure one CAM-LDS v2 run with the frozen method of K-133 (K-134).

The rules, thresholds and the risk formula are those frozen in K-133. The conversion is
``scripts/convert_ait_ads.py`` behind the format adapter ``scripts/convert_cam_lds.py``. The
measurement is ``scripts/measure_ait_ads.py``'s: phases widened by 15 minutes, touching
windows merged, one analysis per window, the automatic criterion (caught / partly / missed)
and the K-131 neighbours. CAM-LDS has no normal user behaviour, so there are no calm days
and no false alarm rate.

**Steps** come from ``attacker/logs/attackmate.json``, one record per command with its
start time (UTC, without an offset in the file) and, for attack steps, MITRE ATT&CK
techniques in ``parameters.metadata``. A step has no end time in the file, so:

* a step lasts until the next record that is not a ``sleep``: the wait after a command
  belongs to it (a command such as linpeas keeps running while AttackMate waits);
* if only sleeps follow, until the last of them ends (start + ``seconds``);
* if nothing follows, 60 seconds.

Only records with techniques are steps; the others (``cd /tmp``, ``shell``, ``exit`` …)
only end the step before them. Records are read in start order: AttackMate writes an
``include`` record after the commands it holds (scenario_3_ssh_apt). For every step the
output also counts the converted events inside it per event type and asset, the "trace in
the data" before any rule.

Usage::

    python scripts/measure_cam_lds.py --run RUN_DIR --out result.json
"""

import argparse
import json
import resource
import sys
import time
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts import convert_cam_lds as cam  # noqa: E402
from scripts import measure_ait_ads as frozen  # noqa: E402

from prooftrail.config import load_config  # noqa: E402
from prooftrail.plugins.manager import load_plugins, rule_set_version  # noqa: E402

LAST_STEP = timedelta(seconds=60)
SKIP_WORDS = frozenset({"sudo", "chmod", "+x", "&&", "cd"})


@dataclass(frozen=True, slots=True)
class Step:
    number: int
    name: str
    start: datetime
    end: datetime
    techniques: str
    tactics: str
    command: str


def _start(record: dict[str, Any]) -> datetime:
    moment = datetime.fromisoformat(str(record["start-datetime"]))
    if moment.tzinfo is not None:
        return moment.astimezone(UTC)
    return moment.replace(tzinfo=UTC)


def _tool(record: dict[str, Any]) -> str:
    command = str(record.get("cmd", ""))
    if record.get("type") == "msf-module":
        return command.rsplit("/", 1)[-1]
    for word in command.replace(";", " ").split():
        if word not in SKIP_WORDS and not word.startswith(("-", "/", "./")):
            return word.rsplit("/", 1)[-1][:24]
        if word.startswith("./"):
            return word[2:][:24]
    return str(record.get("type"))


def steps_of(records: list[dict[str, Any]]) -> list[Step]:
    # an ``include`` record is written after the commands it holds, with its own start time:
    # records are put in start order (file order among equal times) before steps are read
    records = sorted(records, key=_start)
    starts = [_start(r) for r in records]
    steps: list[Step] = []
    for i, record in enumerate(records):
        metadata = (record.get("parameters") or {}).get("metadata") or {}
        if not metadata.get("techniques"):
            continue
        later = [k for k in range(i + 1, len(records)) if records[k].get("type") != "sleep"]
        if later:
            end = starts[later[0]]
        elif i + 1 < len(records):
            last = records[-1]
            end = starts[-1] + timedelta(seconds=float(last["parameters"].get("seconds") or 0))
        else:
            end = starts[i] + LAST_STEP
        steps.append(
            Step(
                number=len(steps) + 1,
                name=f"{len(steps) + 1:02d} {_tool(record)}",
                start=starts[i],
                end=end,
                techniques=str(metadata.get("techniques")),
                tactics=str(metadata.get("tactics")),
                command=str(record.get("cmd", ""))[:160],
            )
        )
    return steps


def read_steps(run: Path) -> list[Step]:
    path = run / "attacker" / "logs" / "attackmate.json"
    with path.open(encoding="utf-8") as handle:
        records = [json.loads(line) for line in handle if line.strip()]
    return steps_of(records)


def measure(run: Path) -> dict[str, Any]:
    started = time.monotonic()
    steps = read_steps(run)
    if not steps:
        raise SystemExit(f"no labelled steps in {run}")
    rows, summary = cam.converted(run)
    settings = load_config(ROOT / "config.toml")
    plugins = load_plugins(settings.plugins.enabled)
    m = frozen.Measure(rows, settings, plugins)
    phases = [(s.name, s.start, s.end) for s in steps]
    criterion = {s.name: "missed" for s in steps}
    attack = []
    for start, end in frozen.windows_of(phases):
        inside = [p for p in phases if p[1] < end and p[2] > start]
        found = m.analyse(m.between(start, end), inside)
        for item in found:
            for name in item["overlap"]:
                if criterion[name] == "missed":
                    criterion[name] = "partly"
            for name in item["inside"]:
                criterion[name] = "caught"
        attack.append(
            {
                "start": start.isoformat(),
                "end": end.isoformat(),
                "events": len(m.between(start, end)),
                "incidents": [frozen._plain(i) for i in found],
            }
        )
    trace = {}
    for s in steps:
        here = m.between(s.start, s.end)
        trace[s.name] = {
            "events": len(here),
            "by_type": dict(Counter(f"{r.asset_id} {r.event_type}" for r in here).most_common()),
        }
    return {
        "run": run.name,
        "rule_set_version": rule_set_version(plugins),
        "config_hash": settings.config_hash,
        "rows": len(rows),
        "first": rows[0].timestamp.isoformat() if rows else None,
        "last": rows[-1].timestamp.isoformat() if rows else None,
        "summary": summary,
        "steps": [
            {
                "name": s.name,
                "start": s.start.isoformat(),
                "end": s.end.isoformat(),
                "techniques": s.techniques,
                "tactics": s.tactics,
                "command": s.command,
            }
            for s in steps
        ],
        "criterion": criterion,
        "trace": trace,
        "attack": attack,
        "seconds": round(time.monotonic() - started, 1),
        "max_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    result = measure(args.run)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(args.run.name, result["rows"], "rows", result["seconds"], "s", result["max_rss_mb"], "MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
