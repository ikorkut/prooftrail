"""JSON output and the CSV tables of a built report (K-49, K-112, K-116, K-137).

The CSV tables are written from the same report object as the JSON, so both carry the same
values. Every table starts with ``job_id``; tables join on ``job_id``, ``incident_no``,
``finding_no`` and ``relation_no``. No cell holds a list of ids and nothing is cut: evidence and
shared events are rows. Long report texts stay in the JSON.
"""

import csv
import io
import json
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

from prooftrail.domain import CsvTable, WarningCode

FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")

COLUMNS: dict[CsvTable, tuple[str, ...]] = {
    CsvTable.SUMMARY: ("job_id", "key", "value"),
    CsvTable.FINDINGS: (
        "job_id", "incident_no", "finding_no", "actor", "asset_id",
        "incident_first_ts", "incident_last_ts", "incident_duration_seconds",
        "incident_event_count", "incident_score", "incident_level",
        "s_value", "f_value", "q_value",
        "score_without_s", "level_without_s", "score_without_f", "level_without_f",
        "score_without_q", "level_without_q",
        "plugin_name", "plugin_version", "signal_type", "signal_n", "standalone_score",
        "description", "contributing_count", "context_count", "window_count", "windows_truncated",
    ),
    CsvTable.EVIDENCE: (
        "job_id", "incident_no", "finding_no", "role", "position", "event_id", "timestamp",
        "source", "event_type", "severity",
    ),
    CsvTable.RELATIONS: (
        "job_id", "relation_no", "incident_a", "incident_b", "finding_a", "finding_b",
        "relation_type", "merges", "gap_seconds", "shared_event_id",
    ),
    CsvTable.ISSUES: ("job_id", "kind", "line", "event_id", "field", "code", "severity"),
    CsvTable.INVISIBLE_CHARACTERS: ("job_id", "field", "event_id", "value", "visible"),
}  # fmt: skip

type Row = dict[str, object]


def render_json(report: dict[str, Any]) -> bytes:
    """K-138: written as UTF-8 into one byte buffer, not built as text and encoded (the text and
    its copies were the peak of a large report); the bytes are those of ``json.dumps``."""
    buffer = io.BytesIO()
    with _utf8(buffer) as out:
        json.dump(report, out, ensure_ascii=False, separators=(",", ":"))
        out.write("\n")
    return buffer.getvalue()


def render_csv(report: dict[str, Any], table: CsvTable = CsvTable.FINDINGS) -> bytes:
    buffer = io.BytesIO(b"\xef\xbb\xbf")  # BOM: Excel reads UTF-8 (K-112)
    buffer.seek(0, io.SEEK_END)
    with _utf8(buffer) as out:  # K-138: bytes as they are written, as for the JSON
        writer = csv.writer(out, lineterminator="\r\n")
        columns = COLUMNS[table]
        writer.writerow(columns)
        job_id = report["job"]["job_id"]
        for row in _TABLES[table](report):
            writer.writerow([cell(job_id if c == "job_id" else row.get(c)) for c in columns])
    return buffer.getvalue()


class _utf8:
    """A text stream writing UTF-8 into ``buffer`` (no newline translation); the buffer stays
    open, so its bytes can be taken after the stream is flushed."""

    def __init__(self, buffer: io.BytesIO) -> None:
        self._out = io.TextIOWrapper(buffer, encoding="utf-8", newline="", write_through=True)

    def __enter__(self) -> io.TextIOWrapper:
        return self._out

    def __exit__(self, *_: object) -> None:
        self._out.flush()
        self._out.detach()


def table_rows(report: dict[str, Any], table: CsvTable) -> Iterator[Row]:
    """The rows of one CSV table before they become cells (used to count them, K-121)."""
    return _TABLES[table](report)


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


def version(text: str) -> str:
    """K-116: v1.2.0, so that a spreadsheet does not read the version as a date."""
    return "v" + text


def _summary(report: dict[str, Any]) -> Iterator[Row]:
    job, executive, verification = (
        report["job"],
        report["executive_summary"],
        report["verification"],
    )
    versions = dict(verification["versions"])
    versions["risk_model_version"] = version(versions["risk_model_version"])
    pairs: list[tuple[str, object]] = [
        *((k, v) for k, v in job.items() if k != "job_id"),
        ("source_file", verification["source_file"]["filename"]),
        ("format", verification["source_file"]["format"]),
        ("size_bytes", verification["source_file"]["size_bytes"]),
        *versions.items(),
        *verification["counters"].items(),
        ("converted_timestamp_count", verification["converted_timestamp_count"]),
        ("incident_count", executive["incident_count"]),
        *((f"incidents_{level}", n) for level, n in executive["incidents_by_level"].items()),
        ("highest_score", executive["highest_score"]),
        ("highest_level", executive["highest_level"]),
    ]
    for key, value in pairs:
        yield {"key": key, "value": value}


def _findings(report: dict[str, Any]) -> Iterator[Row]:
    for incident in report["verification"]["incidents"]:
        components = incident["components"]
        shared: Row = {
            "incident_no": incident["incident_no"],
            "actor": incident["actor"],
            "asset_id": incident["asset_id"],
            "incident_first_ts": incident["first_ts"],
            "incident_last_ts": incident["last_ts"],
            "incident_duration_seconds": incident["duration_seconds"],
            "incident_event_count": incident["event_count"],
            "incident_score": incident["score"],
            "incident_level": incident["level"],
            **{f"{n.lower()}_value": components[n]["value"] for n in "SFQ"},
            **{f"score_without_{n.lower()}": components[n]["score_without"] for n in "SFQ"},
            **{f"level_without_{n.lower()}": components[n]["level_without"] for n in "SFQ"},
        }
        for finding in incident["findings"]:
            yield {
                **shared,
                "finding_no": finding["finding_no"],
                "plugin_name": finding["plugin_name"],
                "plugin_version": version(finding["plugin_version"]),
                "signal_type": finding["signal_type"],
                "signal_n": finding["signal_n"],
                "standalone_score": finding["standalone_score"],
                "description": finding["description"],
                "contributing_count": len(finding["contributing_event_ids"]),
                "context_count": len(finding["context_event_ids"]),
                "window_count": finding["window_count"],
                "windows_truncated": finding["windows_truncated"],
            }


def _evidence(report: dict[str, Any]) -> Iterator[Row]:
    for incident in report["verification"]["incidents"]:
        events = {e["event_id"]: e for e in incident["events"]}
        for finding in incident["findings"]:
            for role, key in (("contributing", "contributing_event_ids"),
                              ("context", "context_event_ids")):  # fmt: skip
                for position, event_id in enumerate(finding[key], start=1):
                    event = events[event_id]
                    yield {
                        "incident_no": incident["incident_no"],
                        "finding_no": finding["finding_no"],
                        "role": role,
                        "position": position,
                        "event_id": event_id,
                        "timestamp": event["timestamp"],
                        "source": event["source"],
                        "event_type": event["event_type"],
                        "severity": event["severity"],
                    }


def _relations(report: dict[str, Any]) -> Iterator[Row]:
    verification = report["verification"]
    incident_of = {
        f["finding_no"]: i["incident_no"] for i in verification["incidents"] for f in i["findings"]
    }
    for relation in verification["relations"]:
        row: Row = {
            "relation_no": relation["relation_no"],
            "incident_a": incident_of[relation["finding_a"]],
            "incident_b": incident_of[relation["finding_b"]],
            "finding_a": relation["finding_a"],
            "finding_b": relation["finding_b"],
            "relation_type": relation["type"],
            "merges": relation["merges"],
            "gap_seconds": relation["gap_seconds"],
        }
        shared = relation["shared_event_ids"]
        if shared is None:
            yield row
        else:  # one row per shared event (K-116)
            for event_id in shared:
                yield {**row, "shared_event_id": event_id}


def _issues(report: dict[str, Any]) -> Iterator[Row]:
    """K-123: ``severity`` is filled for the rows left out that kept it (conflicts, and invalid
    rows whose severity reads as 4); ``id_reuse`` rows name ids stored with other content."""
    verification = report["verification"]
    severity = {r["line"]: r["severity"] for r in verification["excluded_rows"]}
    for issue in verification["invalid_rows"]:
        yield {"kind": "invalid_row", **issue, "severity": severity.get(issue["line"])}
    for issue in verification["conflicts"]:
        yield {"kind": "conflict", **issue, "severity": severity.get(issue["line"])}
    for warning in verification["warnings"]:
        yield {"kind": "warning", "field": warning["field"], "code": warning["code"]}
    for reuse in verification["id_reuses"]:
        yield {"kind": "id_reuse", **reuse, "code": str(WarningCode.ID_REUSED_DIFFERENT_CONTENT)}


def _invisible(report: dict[str, Any]) -> Iterator[Row]:
    """K-137: every value with an invisible character, stored and in visible form."""
    yield from report["verification"].get("invisible_characters", [])


_TABLES = {
    CsvTable.SUMMARY: _summary,
    CsvTable.FINDINGS: _findings,
    CsvTable.EVIDENCE: _evidence,
    CsvTable.RELATIONS: _relations,
    CsvTable.ISSUES: _issues,
    CsvTable.INVISIBLE_CHARACTERS: _invisible,
}
