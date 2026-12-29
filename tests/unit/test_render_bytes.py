"""K-138: the renderers write UTF-8 bytes directly; the bytes are those of the text versions."""

import csv
import io
import json
from typing import Any

from prooftrail.domain import CsvTable
from prooftrail.reporting.render import _TABLES, COLUMNS, cell, render_csv, render_json

REPORT: dict[str, Any] = {
    "job": {"job_id": "j-1", "created_at": "2026-01-01T00:00:00.000Z"},
    "text": ["şğüıİç € 😀", "satır\nsonu\r\n", "\\x00", "\u202e\u0000"],
    "n": 1,
    "none": None,
    "flag": True,
}


def test_json_bytes_equal_dumps() -> None:
    old = json.dumps(REPORT, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
    assert render_json(REPORT) == old


def old_csv(report: dict[str, Any], table: CsvTable) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    columns = COLUMNS[table]
    writer.writerow(columns)
    for row in _TABLES[table](report):
        writer.writerow(
            [cell(report["job"]["job_id"] if c == "job_id" else row.get(c)) for c in columns]
        )
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


def test_csv_bytes_equal_the_text_version() -> None:
    report = {
        "job": {"job_id": "j-1"},
        "verification": {
            "invisible_characters": [
                {"field": "actor", "event_id": "E1", "value": 'a\nb,"c" ş', "visible": "=x"},
                {"field": "asset_id", "event_id": "E2", "value": "\r\n😀", "visible": "-1"},
            ]
        },
    }
    data = render_csv(report, CsvTable.INVISIBLE_CHARACTERS)
    assert data == old_csv(report, CsvTable.INVISIBLE_CHARACTERS)
    assert data.startswith(b"\xef\xbb\xbfjob_id,") and data.count(b"\xef\xbb\xbf") == 1
