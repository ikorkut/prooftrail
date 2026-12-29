"""Ingest against the committed expected results (K-46).

Only the ingest part of each expected upload is compared: rejection code, counters, converted
timestamps, warnings, row issues, stored events and hash claims. ``analysis`` is not touched.
Uploads of one case share a simulated store; stored hashes are passed as a parameter (K-51).
"""

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

import pytest

from prooftrail.domain import Event, FileFormat
from prooftrail.ingest import FileRejectedError, classify, parse_file, precheck

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def ingest_cases() -> list[Any]:
    params = []
    for path in sorted((FIXTURES / "expected").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for case in data["cases"]:
            uploads = case.get("uploads", [])
            if uploads and all("status" in u for u in uploads):
                params.append(pytest.param(case, id=f"{data['test']}-{case['name']}"))
    return params


def file_format(name: str) -> FileFormat:
    return FileFormat(Path(name).suffix.lstrip("."))


def as_dicts(items: tuple[Any, ...]) -> list[dict[str, Any]]:
    out = []
    for item in items:
        d = {k: (str(v) if hasattr(v, "value") else v) for k, v in asdict(item).items()}
        if "field" in d and d["field"] is None and "line" not in d:
            del d["field"]  # warnings without a field (NO_EVENTS)
        if d.get("count") == 0 and d.get("first") == ():
            del d["count"], d["first"]  # K-137: only INVISIBLE_CHARACTER warnings carry them
        out.append(d)
    return out


def stored_value(event: Event, field: str) -> object:
    return event.timestamp_text if field == "timestamp" else getattr(event, field)


@pytest.mark.parametrize("case", ingest_cases())
def test_ingest_matches_expected(case: dict[str, Any]) -> None:
    # simulated persistence: id -> {hash: event}; K-123: an id may have several versions
    store: dict[str, dict[str, Event]] = {}
    for upload in case["uploads"]:
        path = FIXTURES / upload["file"]
        fmt = file_format(upload["file"])

        if upload["status"] == "rejected":
            with pytest.raises(FileRejectedError) as excinfo:
                precheck(path, fmt)
            assert excinfo.value.code == upload["error_code"]
            continue

        precheck(path, fmt)
        parsed = parse_file(path, fmt)
        stored_hashes = {eid: frozenset(store[eid]) for eid in parsed.event_ids if eid in store}
        result = classify(parsed, stored_hashes)

        assert asdict(result.counters) == upload["counters"]
        if "converted_timestamp_count" in upload:
            assert result.converted_timestamp_count == upload["converted_timestamp_count"]
        if "warnings" in upload:
            assert as_dicts(result.warnings) == upload["warnings"]
        if "row_issues" in upload:
            assert as_dicts(result.row_issues) == upload["row_issues"]
        if "id_reuses" in upload:
            assert as_dicts(result.id_reuses) == upload["id_reuses"]
        if "same_content_hash_lines" in upload:
            lines = set(upload["same_content_hash_lines"])
            hashes = {r.content_hash for r in parsed.valid_rows if r.line in lines}
            assert {r.line for r in parsed.valid_rows} >= lines
            assert len(hashes) == 1
        if "same_content_hash_as" in upload:
            base_path = FIXTURES / upload["same_content_hash_as"]
            base = parse_file(base_path, file_format(upload["same_content_hash_as"]))
            mine = {r.event.event_id: r.content_hash for r in parsed.valid_rows}
            assert mine == {r.event.event_id: r.content_hash for r in base.valid_rows}

        for event in result.new_events:  # persistence stores only new events (K-02)
            store.setdefault(event.event_id, {})[result.content_hashes[event.event_id]] = event

        if "stored_event_ids" in upload:
            assert sorted(store) == upload["stored_event_ids"]
        for event_id, fields in upload.get("stored_events", {}).items():
            (only,) = store[event_id].values()
            for field, value in fields.items():
                assert stored_value(only, field) == value
        for event_id, versions in upload.get("stored_versions", {}).items():
            # K-123: every stored version of the id, in any order
            stored = [
                {f: stored_value(e, f) for f in version}
                for e in store[event_id].values()
                for version in versions[:1]
            ]
            assert sorted(stored, key=repr) == sorted(versions, key=repr)
