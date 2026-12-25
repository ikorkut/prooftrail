"""JSON and CSV output of a built report (K-41, K-49, K-112).

The CSV is written from the same report object as the JSON, so both carry the same values.
"""

import csv
import io
import json
from collections.abc import Iterator, Sequence
from decimal import Decimal
from typing import Any

from prooftrail.domain import RelationType
from prooftrail.reporting import text as t

CSV_CELL_LIMIT = 32_000  # Excel keeps at most 32,767 characters in a cell
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")

COLUMNS = (
    "record_type", "key", "value",
    "incident_no", "actor", "asset_id", "first_ts", "last_ts", "duration_seconds", "event_count",
    "score", "level", "s_value", "f_value", "q_value",
    "score_without_s", "score_without_f", "score_without_q",
    "finding_no", "plugin_name", "plugin_version", "signal_type", "signal_n", "standalone_score",
    "description",
    "contributing_event_ids", "contributing_count", "contributing_truncated",
    "context_event_ids", "context_count", "context_truncated",
    "window_count", "windows_truncated",
    "finding_a", "finding_b", "relation_type", "merges",
    "shared_event_ids", "shared_count", "shared_truncated", "gap_seconds",
    "line", "event_id", "field", "code",
    "text",
)  # fmt: skip

type Row = dict[str, object]


def render_json(report: dict[str, Any]) -> bytes:
    return json.dumps(report, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"


def render_csv(report: dict[str, Any]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(COLUMNS)
    for row in _rows(report):
        writer.writerow([cell(row.get(column)) for column in COLUMNS])
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")  # BOM: Excel reads UTF-8 (K-112)


def cell(item: object) -> str:
    """Text cells starting like a formula get a leading quote (K-49); other values do not."""
    if item is None:
        return ""
    if isinstance(item, bool):
        return "true" if item else "false"
    if isinstance(item, (int, Decimal)):
        return str(item)
    assert isinstance(item, str), type(item)
    return "'" + item if item.startswith(FORMULA_STARTS) else item


def id_cell(event_ids: Sequence[str]) -> tuple[str, int, bool]:
    """A JSON array, cut at a whole id so the cell stays valid JSON and under the limit."""
    size, kept = 2, 0  # the brackets
    for event_id in event_ids:
        size += len(json.dumps(event_id, ensure_ascii=False)) + (1 if kept else 0)
        if size > CSV_CELL_LIMIT:
            break
        kept += 1
    shown = json.dumps(list(event_ids[:kept]), ensure_ascii=False, separators=(",", ":"))
    return shown, len(event_ids), kept < len(event_ids)


def _ids(prefix: str, event_ids: Sequence[str]) -> Row:
    shown, count, truncated = id_cell(event_ids)
    return {
        f"{prefix}_event_ids": shown,
        f"{prefix}_count": count,
        f"{prefix}_truncated": truncated,
    }


def _rows(report: dict[str, Any]) -> Iterator[Row]:
    job, executive = report["job"], report["executive_summary"]
    verification, technical = report["verification"], report["technical_analysis"]
    summary: list[tuple[str, object]] = [
        *job.items(),
        ("source_file", verification["source_file"]["filename"]),
        ("format", verification["source_file"]["format"]),
        ("size_bytes", verification["source_file"]["size_bytes"]),
        *verification["versions"].items(),
        *verification["counters"].items(),
        ("converted_timestamp_count", verification["converted_timestamp_count"]),
        ("incident_count", executive["incident_count"]),
        *((f"incidents_{level}", n) for level, n in executive["incidents_by_level"].items()),
        ("highest_score", executive["highest_score"]),
        ("highest_level", executive["highest_level"]),
    ]
    for key, value in summary:
        yield {"record_type": "summary", "key": key, "value": value}
    for warning in verification["warnings"]:
        yield {"record_type": "summary", "key": "warning", "value": warning["code"],
               "field": warning["field"]}  # fmt: skip
    for line in executive["text"]:
        yield {"record_type": "summary", "key": "executive_summary", "text": line}

    incident_of: dict[int, int] = {}
    for incident, tech in zip(verification["incidents"], technical["incidents"], strict=True):
        no = incident["incident_no"]
        components = incident["components"]
        yield {
            "record_type": "incident",
            **{key: incident[key] for key in ("incident_no", "actor", "asset_id", "first_ts",
                                              "last_ts", "duration_seconds", "event_count",
                                              "score", "level")},
            **{f"{n.lower()}_value": components[n]["value"] for n in "SFQ"},
            **{f"score_without_{n.lower()}": components[n]["score_without"] for n in "SFQ"},
            "text": "\n".join([tech["heading"], "GÖZLENEN", *tech["observed"], "ÇIKARIM",
                               *tech["inferred"], "İLİŞKİLER", *tech["relations"],
                               *tech["proximity"], "BİLİNMEYEN", *tech["unknown"]]),
        }  # fmt: skip
        for finding in incident["findings"]:
            incident_of[finding["finding_no"]] = no
            yield {
                "record_type": "finding",
                "incident_no": no,
                **{key: finding[key] for key in ("finding_no", "plugin_name", "plugin_version",
                                                 "signal_type", "signal_n", "standalone_score",
                                                 "description", "window_count",
                                                 "windows_truncated")},
                **_ids("contributing", finding["contributing_event_ids"]),
                **_ids("context", finding["context_event_ids"]),
            }  # fmt: skip

    for relation in verification["relations"]:
        a, b = relation["finding_a"], relation["finding_b"]
        kind = RelationType(relation["type"])
        shared = relation["shared_event_ids"]
        gap = None if relation["gap_seconds"] is None else Decimal(relation["gap_seconds"])
        yield {
            "record_type": "relation",
            "incident_no": incident_of[a],
            "finding_a": a,
            "finding_b": b,
            "relation_type": relation["type"],
            "merges": relation["merges"],
            **(_ids("shared", shared) if shared is not None else {}),
            "gap_seconds": relation["gap_seconds"],
            "text": t.relation_sentence(
                kind, a, b, shared or (), gap, incident_of[a], incident_of[b]
            ),
        }

    for issue in verification["invalid_rows"]:
        yield {"record_type": "invalid_row", **issue}
    for issue in verification["conflicts"]:
        yield {"record_type": "conflict", **issue}
