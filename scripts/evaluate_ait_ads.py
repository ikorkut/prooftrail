"""Run one converted AIT-ADS part through ProofTrail and compare it with the labels (K-126).

Each part runs alone in a new temporary database with the rules and thresholds in
config.toml; the user's database is never opened. The output is JSON: every incident with
its score and findings, and per labelled attack phase the automatic criterion:

* ``caught``: an incident has an evidence (contributing) event inside the phase;
* ``partly``: no evidence event inside, but an incident's time span overlaps the phase;
* ``missed``: neither.

Reading the evidence by hand is a separate step and is written in docs/dis_veri.md.

Usage::

    python scripts/evaluate_ait_ads.py --part part.csv --labels labels.csv \\
        --scenario russellmitchell --out result.json
"""

import argparse
import csv
import json
import tempfile
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from prooftrail.analysis import run_analysis
from prooftrail.config import load_config
from prooftrail.core.pipeline import Upload, _import_record
from prooftrail.core.report import report_input
from prooftrail.correlation import correlate
from prooftrail.domain import CsvTable, FileFormat, format_utc
from prooftrail.ingest import classify, parse_file, precheck
from prooftrail.persistence import Database
from prooftrail.plugins.manager import load_plugins, rule_set_version
from prooftrail.reporting import build_report, render_csv, render_json
from prooftrail.risk import RISK_MODEL_VERSION, assess

ROOT = Path(__file__).resolve().parent.parent


def phases(labels: Path, scenario: str) -> list[tuple[str, datetime, datetime]]:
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


def evaluate(part: Path, labels: Path, scenario: str) -> dict[str, object]:
    settings = load_config(ROOT / "config.toml")
    plugins = load_plugins(settings.plugins.enabled)
    precheck(part, FileFormat.CSV)
    with tempfile.TemporaryDirectory() as folder:
        db = Database(Path(folder) / "ait.db")
        db.create_schema()
        try:
            parsed = parse_file(part, FileFormat.CSV)
            result = classify(parsed, db.stored_hashes(parsed.event_ids))
            job_id = db.create_job()
            db.start_job(
                job_id, rule_set_version(plugins), RISK_MODEL_VERSION, settings.config_hash
            )
            # the same import record the worker stores (K-96), so evidence rows have events
            upload = Upload(part, part.name, FileFormat.CSV)
            db.save_import(job_id, _import_record(upload, result))
            events = result.events
            findings = run_analysis(events, plugins, settings.analysis)
            correlation = correlate(events, findings, settings.analysis.correlation_window_seconds)
            risk = assess(events, correlation)
            db.save_results(job_id, correlation, risk)  # the real persistence path, then dropped
            started = time.perf_counter()
            report = build_report(report_input(db, db.get_job(job_id)))
            json_bytes = len(render_json(report))
            evidence_bytes = len(render_csv(report, CsvTable.EVIDENCE))
            report_seconds = round(time.perf_counter() - started, 3)
        finally:
            db.close()
    when = {e.event_id: e.timestamp for e in events}
    kind = {e.event_id: (e.source, e.event_type, e.severity) for e in events}
    incidents = []
    for incident, scored in zip(correlation.incidents, risk.incidents, strict=True):
        items = []
        for no in incident.finding_nos:
            finding = correlation.finding(no)
            evidence = finding.contributing_event_ids
            items.append(
                {
                    "finding_no": no,
                    "plugin": finding.plugin_name,
                    "signal": finding.signal.type.value,
                    "description": finding.description,
                    "standalone_score": str(risk.standalone_scores[no - 1]),
                    "evidence_count": len(evidence),
                    "evidence_first": format_utc(min(when[i] for i in evidence)),
                    "evidence_last": format_utc(max(when[i] for i in evidence)),
                    "evidence_kinds": sorted(
                        {f"{s} {t} sev{v}" for s, t, v in (kind[i] for i in evidence)}
                    ),
                }
            )
        incidents.append(
            {
                "incident_no": incident.incident_no,
                "actor": incident.actor,
                "asset_id": incident.asset_id,
                "first": format_utc(incident.first_ts),
                "last": format_utc(incident.last_ts),
                "score": str(scored.score),
                "level": scored.level.value,
                "findings": items,
            }
        )
    evidence_times = [
        (incident.incident_no, when[i])
        for incident in correlation.incidents
        for no in incident.finding_nos
        for i in correlation.finding(no).contributing_event_ids
    ]
    first, last = (min(when.values()), max(when.values())) if when else (None, None)
    automatic = []
    for name, start, end in phases(labels, scenario):
        if first is None or last is None or end < first or start > last:
            continue  # the phase is outside this part
        inside = sorted({no for no, t in evidence_times if start <= t < end})
        overlap = sorted(
            {
                i.incident_no
                for i in correlation.incidents
                if i.first_ts < end and i.last_ts >= start
            }
        )
        state = "caught" if inside else "partly" if overlap else "missed"
        automatic.append(
            {
                "phase": name,
                "start": format_utc(start),
                "end": format_utc(end),
                "events_in_phase": sum(1 for t in when.values() if start <= t < end),
                "state": state,
                "incidents_with_evidence": inside,
                "incidents_overlapping": overlap,
            }
        )
    levels = Counter(i["level"] for i in incidents)
    plugins_seen = Counter(f["plugin"] for i in incidents for f in i["findings"])  # type: ignore[attr-defined]
    return {
        "part": part.name,
        "rows": result.counters.total,
        "duplicate_rows": result.counters.duplicate_rows,
        "events": len(events),
        "row_issues": len(result.row_issues),
        "first": format_utc(first) if first else None,
        "last": format_utc(last) if last else None,
        "findings": len(correlation.findings),
        "incidents": len(incidents),
        "levels": dict(levels),
        "findings_by_plugin": dict(plugins_seen),
        "report": {
            "seconds": report_seconds,
            "json_bytes": json_bytes,
            "evidence_csv_bytes": evidence_bytes,
        },
        "automatic": automatic,
        "incident_list": incidents,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--part", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    report = evaluate(args.part, args.labels, args.scenario)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
