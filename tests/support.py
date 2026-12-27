"""Shared test helpers: run the committed fixtures through ingest with a simulated store."""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from prooftrail.analysis import run_analysis
from prooftrail.config import load_config
from prooftrail.correlation import correlate
from prooftrail.domain import CorrelationResult, Event, FileFormat, ImportRecord, RiskResult
from prooftrail.ingest import IngestResult, classify, parse_file, precheck
from prooftrail.persistence import Database
from prooftrail.plugins.manager import load_plugins, rule_set_version
from prooftrail.risk import RISK_MODEL_VERSION, assess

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
    store: dict[str, set[str]] = {}  # id -> stored content hashes (K-123: several per id)
    for upload in case["uploads"]:
        if upload["status"] != "completed":
            continue
        path = FIXTURES / upload["file"]
        fmt = file_format(upload["file"])
        precheck(path, fmt)
        parsed = parse_file(path, fmt)
        result = classify(parsed, {e: frozenset(store[e]) for e in parsed.event_ids if e in store})
        for event in result.new_events:
            store.setdefault(event.event_id, set()).add(result.content_hashes[event.event_id])
        yield upload, result


def events_of(result: IngestResult) -> tuple[Event, ...]:
    return result.events


def import_record(path: Path, result: IngestResult) -> ImportRecord:
    """What core will build from the ingest result in session 3 (K-96)."""
    return ImportRecord(
        filename=path.name,
        file_format=file_format(path.name),
        size_bytes=path.stat().st_size,
        counters=result.counters,
        row_issues=result.row_issues,
        warnings=result.warnings,
        converted_timestamp_count=result.converted_timestamp_count,
        dataset_hash=result.dataset_hash,
        new_events=result.new_events,
        content_hashes=result.content_hashes,
        event_ids=tuple(e.event_id for e in result.events),
        id_reuses=result.id_reuses,
        excluded_rows=result.excluded_rows,
    )


@dataclass(frozen=True)
class DatabaseRun:
    job_id: str
    result: IngestResult
    correlation: CorrelationResult
    risk: RiskResult


def run_with_database(db: Database, path: Path) -> DatabaseRun:
    """§4 steps 4-13 without API or worker: stored hashes come from the real database."""
    settings = load_config(ROOT / "config.toml")
    plugins = load_plugins(settings.plugins.enabled)
    fmt = file_format(path.name)
    precheck(path, fmt)
    parsed = parse_file(path, fmt)
    result = classify(parsed, db.stored_hashes(parsed.event_ids))
    job_id = db.create_job()
    db.start_job(job_id, rule_set_version(plugins), RISK_MODEL_VERSION, settings.config_hash)
    db.save_import(job_id, import_record(path, result))
    findings = run_analysis(result.events, plugins, settings.analysis)
    correlation = correlate(result.events, findings, settings.analysis.correlation_window_seconds)
    risk = assess(result.events, correlation)
    db.save_results(job_id, correlation, risk)
    return DatabaseRun(job_id, result, correlation, risk)
