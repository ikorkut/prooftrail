"""Shared test helpers: run the committed fixtures through ingest with a simulated store."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from prooftrail.domain import Event, FileFormat
from prooftrail.ingest import IngestResult, classify, parse_file, precheck

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def expected_files() -> list[Path]:
    return sorted((FIXTURES / "expected").glob("*.json"))


def load_expected(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def file_format(name: str) -> FileFormat:
    return FileFormat(Path(name).suffix.lstrip("."))


def ingest_uploads(case: dict[str, Any]) -> Iterator[tuple[dict[str, Any], IngestResult]]:
    """Yield (expected upload, ingest result) for completed uploads, sharing one store (K-51)."""
    store: dict[str, str] = {}
    for upload in case["uploads"]:
        if upload["status"] != "completed":
            continue
        path = FIXTURES / upload["file"]
        fmt = file_format(upload["file"])
        precheck(path, fmt)
        parsed = parse_file(path, fmt)
        result = classify(parsed, {e: store[e] for e in parsed.event_ids if e in store})
        for event in result.new_events:
            store[event.event_id] = result.content_hashes[event.event_id]
        yield upload, result


def events_of(result: IngestResult) -> tuple[Event, ...]:
    return result.events
