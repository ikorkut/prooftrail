"""Measure one whole AIT-ADS scenario in memory (K-133; the method of the third round).

This is the method used on the five development scenarios (docs/dis_veri.md, third round),
written into the repository and frozen before the final scenarios are opened (K-133). It does
not touch any database and never reads another scenario's label rows.

1. The scenario's ``<scenario>_wazuh.json`` and ``<scenario>_aminer.json`` are converted with
   ``scripts/convert_ait_ads.py`` (K-126, K-127, K-129, K-130), every alert, no time range.
   An event id seen twice (AMiner repeats the same raw line) is kept once, the first in
   (timestamp, event_id) order, as ProofTrail stores one event per identity (K-01).
2. **Attack windows:** every labelled phase widened by 15 minutes on each side; windows that
   touch or overlap are merged. Each window is one analysis.
3. **Calm days:** whole UTC days on which no labelled phase falls, without the first and the
   last day of the data (those are partial). Each day is one analysis.
4. Every analysis runs ``run_analysis``, ``correlate`` and ``assess`` with config.toml.
5. **Automatic criterion per phase** (as in ``evaluate_ait_ads.py``): ``caught`` if an
   incident has a contributing event inside the phase, ``partly`` if only an incident's time
   span overlaps it, ``missed`` otherwise.
6. **K-131 neighbours:** inside each analysis, for each incident the incidents on the same
   asset with another actor whose time ranges are at most 24 h apart.
7. If dirb and privilege_escalation fall in different windows, one more analysis covers
   both (dirb start - 15 min to privilege_escalation end + 15 min) and reports the
   ServiceAccountPrivilege incidents with their neighbours (only for the K-131 question).

Reading the evidence by hand is a separate step, written in docs/dis_veri.md.

Usage::

    python scripts/measure_ait_ads.py --scenario fox --wazuh W.json --aminer A.json \\
        --labels labels.csv --out result.json
"""

import argparse
import bisect
import csv
import json
import resource
import sys
import time
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from prooftrail.analysis import run_analysis
from prooftrail.config import Settings, load_config
from prooftrail.correlation import correlate
from prooftrail.domain import Event
from prooftrail.plugins.base import AnalysisPlugin
from prooftrail.plugins.manager import load_plugins, rule_set_version
from prooftrail.risk import assess

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts import convert_ait_ads as convert  # noqa: E402

MARGIN = timedelta(minutes=15)
DAY = timedelta(hours=24)
FAR = (datetime(1970, 1, 1, tzinfo=UTC), datetime(2100, 1, 1, tzinfo=UTC))

type Phase = tuple[str, datetime, datetime]


def phases(labels: Path, scenario: str) -> list[Phase]:
    with labels.open(newline="") as handle:
        return [
            (
                row["attack"],
                datetime.fromtimestamp(float(row["start"]), UTC),
                datetime.fromtimestamp(float(row["end"]), UTC),
            )
            for row in csv.DictReader(handle)
            if row["scenario"] == scenario  # other scenarios are never read further
        ]


def _lines(path: Path) -> Iterator[str]:
    with path.open(encoding="utf-8") as handle:
        yield from handle


def converted(wazuh: Path, aminer: Path) -> tuple[list[convert.Row], dict[str, object]]:
    summary = convert.new_summary()
    rows = convert.convert(_lines(wazuh), _lines(wazuh), _lines(aminer), *FAR, summary)
    seen: set[str] = set()
    kept: list[convert.Row] = []
    for row in rows:  # already in (timestamp, event_id) order
        if row.event_id not in seen:
            seen.add(row.event_id)
            kept.append(row)
    return kept, summary.as_dict()


def windows_of(labelled: Sequence[Phase]) -> list[tuple[datetime, datetime]]:
    merged: list[list[datetime]] = []
    for _, start, end in sorted(labelled, key=lambda p: p[1]):
        start, end = start - MARGIN, end + MARGIN
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(a, b) for a, b in merged]


def calm_days_of(labelled: Sequence[Phase], days: Sequence[date]) -> list[date]:
    attack: set[date] = set()
    for _, start, end in labelled:
        day = start.date()
        while day <= end.date():
            attack.add(day)
            day += timedelta(days=1)
    return [d for d in days if d not in attack and d not in (days[0], days[-1])]


@dataclass
class Measure:
    rows: list[convert.Row]
    settings: Settings
    plugins: Sequence[AnalysisPlugin]

    def __post_init__(self) -> None:
        self.times = [r.timestamp for r in self.rows]

    def between(self, start: datetime, end: datetime) -> list[convert.Row]:
        low, high = bisect.bisect_left(self.times, start), bisect.bisect_left(self.times, end)
        return self.rows[low:high]

    def analyse(self, rows: Sequence[convert.Row], check: Sequence[Phase]) -> list[dict[str, Any]]:
        events = [
            Event(r.event_id, r.timestamp, r.source, r.asset_id, r.event_type, r.severity, r.actor)
            for r in rows
        ]
        index = {e.event_id: e for e in events}
        analysis = self.settings.analysis
        findings = run_analysis(events, self.plugins, analysis)
        correlation = correlate(events, findings, analysis.correlation_window_seconds)
        risk = assess(events, correlation)
        incidents: list[dict[str, Any]] = []
        for incident, scored in zip(correlation.incidents, risk.incidents, strict=True):
            own = [correlation.finding(n) for n in incident.finding_nos]
            moments = sorted(index[e].timestamp for f in own for e in f.contributing_event_ids)
            incidents.append(
                {
                    "no": incident.incident_no,
                    "actor": incident.actor,
                    "asset": incident.asset_id,
                    "first": incident.first_ts,
                    "last": incident.last_ts,
                    "score": str(scored.score),
                    "level": scored.level.value,
                    "plugins": sorted({f.plugin_name for f in own}),
                    "descriptions": sorted({f.description for f in own}),
                    "evidence": len(moments),
                    "inside": [
                        name
                        for name, start, end in check
                        if bisect.bisect_left(moments, start) < bisect.bisect_left(moments, end)
                    ],
                    "overlap": [
                        name
                        for name, start, end in check
                        if incident.first_ts < end and incident.last_ts >= start
                    ],
                }
            )
        for item in incidents:  # K-131, as the browse layer computes it
            near = []
            for other in incidents:
                if other["asset"] != item["asset"] or other["actor"] == item["actor"]:
                    continue
                if other["last"] < item["first"]:
                    gap = item["first"] - other["last"]
                elif other["first"] > item["last"]:
                    gap = other["first"] - item["last"]
                else:
                    gap = timedelta(0)
                if gap <= DAY:
                    near.append(
                        [gap.total_seconds(), other["no"], other["plugins"], other["actor"]]
                    )
            item["near"] = sorted(near)
        return incidents


def _plain(item: dict[str, Any]) -> dict[str, Any]:
    return {**item, "first": item["first"].isoformat(), "last": item["last"].isoformat()}


def measure(scenario: str, wazuh: Path, aminer: Path, labels: Path) -> dict[str, Any]:
    started = time.monotonic()
    labelled = phases(labels, scenario)
    if not labelled:
        raise SystemExit(f"no label rows for {scenario}")
    rows, summary = converted(wazuh, aminer)
    settings = load_config(ROOT / "config.toml")
    plugins = load_plugins(settings.plugins.enabled)
    m = Measure(rows, settings, plugins)
    days = sorted({r.timestamp.date() for r in rows})
    criterion = {name: "missed" for name, _, _ in labelled}
    attack = []
    windows = windows_of(labelled)
    for start, end in windows:
        inside = [p for p in labelled if p[1] < end and p[2] > start]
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
                "incidents": [_plain(i) for i in found],
            }
        )
    span = None
    named = {name: (s, e) for name, s, e in labelled}
    if "dirb" in named and "privilege_escalation" in named:
        first, last = named["dirb"][0] - MARGIN, named["privilege_escalation"][1] + MARGIN
        if not any(a <= first and last <= b for a, b in windows):
            found = m.analyse(m.between(first, last), [])
            span = {
                "start": first.isoformat(),
                "end": last.isoformat(),
                "events": len(m.between(first, last)),
                "service_account": [
                    _plain(i) for i in found if "ServiceAccountPrivilege" in i["plugins"]
                ],
            }
    calm = {}
    for day in calm_days_of(labelled, days):
        start = datetime(day.year, day.month, day.day, tzinfo=UTC)
        found = m.analyse(m.between(start, start + DAY), [])
        calm[day.isoformat()] = {
            "weekday": day.strftime("%A"),
            "events": len(m.between(start, start + DAY)),
            "groups": len(found),
            "per_rule": dict(Counter(p for i in found for p in i["plugins"])),
            "incidents": [_plain(i) for i in found],
        }
    return {
        "scenario": scenario,
        "rule_set_version": rule_set_version(plugins),
        "config_hash": settings.config_hash,
        "rows": len(rows),
        "summary": summary,
        "phases": [[n, s.isoformat(), e.isoformat()] for n, s, e in labelled],
        "calm_days": list(calm),
        "criterion": criterion,
        "attack": attack,
        "span": span,
        "calm": calm,
        "seconds": round(time.monotonic() - started, 1),
        "max_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--wazuh", type=Path, required=True)
    parser.add_argument("--aminer", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    result = measure(args.scenario, args.wazuh, args.aminer, args.labels)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(args.scenario, result["rows"], "rows", result["criterion"])
    print(result["seconds"], "s", result["max_rss_mb"], "MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
