"""Measure one CAM-LDS v2 run from the victims' raw logs, without Wazuh (K-135).

The same frozen method as ``scripts/measure_cam_lds.py`` (K-133, K-134): the same steps from
``attacker/logs/attackmate.json``, phases widened by 15 minutes, one analysis per window,
the automatic criterion and the per-step trace. Only the events differ: they come from
``scripts/convert_raw_logs.py`` instead of Wazuh's alerts.

**Files** (fixed before the first run), for every host folder except ``attacker`` (the
attacker's own logs never enter the analysis):

* auth: ``logs/log/auth.log*`` and ``logs/log/secure*``;
* web: ``logs/log/apache2/*access.log*``, ``logs/log/nginx/*access.log*`` and
  ``logs/access.log*`` (the web root's log folder, ``/var/www/default/log/`` in K-134).

The asset is the host folder's name. Squid's and Puppet Server's access logs, the journal,
Docker's container logs and mail logs are not read by default. ``--extra ASSET:PATH`` (a path
inside the run) adds a file; it was added with K-136, after the first run, for a mail log that
is not in a standard place (scenario_7's ``docker/configs/nextcloud/log/mail.log``).

**Time.** CAM-LDS's syslog lines carry no year and no offset. The offset is UTC (checked on
scenario_1: ``sudo cat /etc/shadow`` is labelled 06:46:38.96 and logged 06:46:39), and a
yearless line is put in the latest year not after a week past the last labelled step (the
logs were collected after the run; a line from a week later would still be placed right).

Usage::

    python scripts/measure_raw_logs.py --run RUN_DIR --out result.json [--extra ASSET:PATH]
"""

import argparse
import json
import resource
import sys
import time
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts import convert_ait_ads as ait  # noqa: E402
from scripts import convert_raw_logs as raw  # noqa: E402
from scripts import measure_ait_ads as frozen  # noqa: E402
from scripts import measure_cam_lds as cam_measure  # noqa: E402

from prooftrail.config import load_config  # noqa: E402
from prooftrail.plugins.manager import load_plugins, rule_set_version  # noqa: E402

ATTACKER = "attacker"
COLLECTED_WITHIN = timedelta(days=7)
AUTH_GLOBS = ("logs/log/auth.log*", "logs/log/secure*")
WEB_GLOBS = ("logs/log/apache2/*access.log*", "logs/log/nginx/*access.log*", "logs/access.log*")


def inputs_of(run: Path) -> list[tuple[str, Path]]:
    found: list[tuple[str, Path]] = []
    for host in sorted(p for p in run.iterdir() if p.is_dir() and p.name != ATTACKER):
        for pattern in (*AUTH_GLOBS, *WEB_GLOBS):
            found.extend((host.name, path) for path in sorted(host.glob(pattern)) if path.is_file())
    return found


def as_rows(rows: list[raw.Row]) -> list[ait.Row]:
    return [
        ait.Row(
            r.event_id, r.timestamp, r.source, r.asset_id, r.event_type, r.severity, r.actor, "raw"
        )
        for r in rows
    ]


def measure(run: Path, extra: Sequence[tuple[str, Path]] = ()) -> dict[str, Any]:
    started = time.monotonic()
    steps = cam_measure.read_steps(run)
    if not steps:
        raise SystemExit(f"no labelled steps in {run}")
    inputs = inputs_of(run) + [(asset, run / path) for asset, path in extra]
    clock = raw.Clock(UTC, max(s.start for s in steps).date() + COLLECTED_WITHIN)
    converted, summary = raw.convert(inputs, clock)
    rows = as_rows(converted)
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
        "inputs": [f"{asset}:{path.relative_to(run)}" for asset, path in inputs],
        "rows": len(rows),
        "first": rows[0].timestamp.isoformat() if rows else None,
        "last": rows[-1].timestamp.isoformat() if rows else None,
        "summary": summary,
        "steps": [
            {"name": s.name, "start": s.start.isoformat(), "end": s.end.isoformat()} for s in steps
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
    parser.add_argument("--extra", type=raw._input, action="append", default=[])
    args = parser.parse_args(argv)
    result = measure(args.run, args.extra)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(args.run.name, result["rows"], "rows", result["seconds"], "s", result["max_rss_mb"], "MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
