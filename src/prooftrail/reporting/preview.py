"""A small preview of a built report for the web interface (K-121).

The preview is cut from the report object that ``build_report`` made; nothing is written or
computed again. It keeps the whole executive summary, the technical analysis of the incidents
the summary names (at most ``TOP_INCIDENTS``), the verification headers with at most
``PREVIEW_LIMIT`` items per list (plus the full counts), and the number of rows of every CSV
table, counted with the same row generators that write the tables.
"""

from typing import Any

from prooftrail.domain import CsvTable
from prooftrail.reporting.render import table_rows

PREVIEW_LIMIT = 20

type Json = dict[str, Any]


def build_preview(report: Json) -> Json:
    executive = report["executive_summary"]
    verification = report["verification"]
    top = [item["incident_no"] for item in executive["top_incidents"]]
    technical = {item["incident_no"]: item for item in report["technical_analysis"]["incidents"]}
    verified = {item["incident_no"]: item for item in verification["incidents"]}
    return {
        "job": report["job"],
        "executive_summary": executive,
        "technical_analysis": {
            "incidents": [technical[no] for no in top],
            "total": len(technical),
        },
        "verification": {
            "source_file": verification["source_file"],
            "versions": verification["versions"],
            "counters": verification["counters"],
            "converted_timestamp_count": verification["converted_timestamp_count"],
            **_cut("warnings", verification["warnings"]),
            **_cut("invalid_rows", verification["invalid_rows"]),
            **_cut("conflicts", verification["conflicts"]),
            **_cut("id_reuses", verification["id_reuses"]),  # K-123
            **_cut("excluded_rows", verification["excluded_rows"]),  # K-123
            "incidents": [_components(verified[no]) for no in top],
            "incident_count": len(verified),
            "relation_count": len(verification["relations"]),
        },
        "csv_rows": {str(table): sum(1 for _ in table_rows(report, table)) for table in CsvTable},
    }


def _cut(name: str, items: list[Any]) -> Json:
    return {name: items[:PREVIEW_LIMIT], f"{name}_count": len(items)}


def _components(incident: Json) -> Json:
    return {
        "incident_no": incident["incident_no"],
        "score": incident["score"],
        "level": incident["level"],
        "components": {
            name: {
                "value": c["value"],
                "score_without": c["score_without"],
                "level_without": c["level_without"],
                **_cut("contributing", c["contributing"]),
                **_cut("context", c["context"]),
            }
            for name, c in incident["components"].items()
        },
    }
