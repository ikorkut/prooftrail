"""Render the real analysis result in the vocabulary of the expected files (K-46)."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from prooftrail.domain import (
    ComponentEvidence,
    CorrelationResult,
    Event,
    Finding,
    RiskResult,
    Signal,
    SignalType,
    format_utc,
)

FindingKey = tuple[str, str, int | None, tuple[str, ...], tuple[str, ...]]


def expected_finding_key(finding: dict[str, Any]) -> FindingKey:
    return (
        finding["plugin"],
        finding["signal"]["type"],
        finding["signal"]["n"],
        tuple(finding["contributing"]),
        tuple(finding["context"]),
    )


def finding_key(finding: Finding) -> FindingKey:
    return (
        finding.plugin_name,
        finding.signal.type.value,
        finding.signal.n,
        finding.contributing_event_ids,
        finding.context_event_ids,
    )


def render(
    result: CorrelationResult, risk: RiskResult, labels: dict[FindingKey, str]
) -> dict[str, Any]:
    """Findings, relations, incidents and risk with expected-file labels in place of numbers."""
    label = [labels[finding_key(f)] for f in result.findings]
    findings = [
        {
            "label": label[k],
            "plugin": f.plugin_name,
            "signal": {"type": f.signal.type.value, "n": f.signal.n},
            "contributing": list(f.contributing_event_ids),
            "context": list(f.context_event_ids),
            "windows": len(f.windows),
            "standalone_score": str(risk.standalone_scores[k]),
        }
        for k, f in enumerate(result.findings)
    ]
    relations = []
    for r in result.relations:
        item: dict[str, Any] = {
            "a": label[r.finding_a - 1],
            "b": label[r.finding_b - 1],
            "type": r.type.value,
            "merges": r.merges,
        }
        if r.gap_seconds is None:
            item["shared_event_ids"] = list(r.shared_event_ids)
        else:
            item["gap_seconds"] = r.gap_seconds
        relations.append(item)
    incidents = [
        {
            "findings": [label[k - 1] for k in inc.finding_nos],
            "first_ts": format_utc(inc.first_ts),
            "last_ts": format_utc(inc.last_ts),
            "duration_seconds": inc.duration_seconds,
            "event_count": inc.event_count,
            "score": str(r.score),
            "level": r.level.value,
            "score_without": {
                "S": str(r.score_without_s),
                "F": str(r.score_without_f),
                "Q": str(r.score_without_q),
            },
            "risk_evidence": {"S": _component(r.s), "F": _component(r.f), "Q": _component(r.q)},
        }
        for inc, r in zip(result.incidents, risk.incidents, strict=True)
    ]
    return {"findings": findings, "relations": relations, "incidents": incidents}


def same(expected: Any, actual: Any) -> bool:
    """Expected numbers are JSON numbers or decimal strings; compare them as Decimal."""
    if isinstance(actual, Decimal) and not isinstance(expected, bool):
        return isinstance(expected, int | float | str) and Decimal(str(expected)) == actual
    return bool(expected == actual)


def assert_matches(expected: Any, actual: Any, where: str = "analysis") -> None:
    """Every key the expected file gives must match; keys it leaves out are not compared."""
    if isinstance(expected, dict):
        assert isinstance(actual, dict), where
        for key, value in expected.items():
            if key == "label" or (key == "windows" and "windows" not in actual):
                continue
            assert key in actual, f"{where}.{key}: not produced"
            assert_matches(value, actual[key], f"{where}.{key}")
    elif where.startswith("analysis.incidents[") and where.endswith("].findings"):
        # Membership is the contract; the files list labels grouped by plugin.
        assert isinstance(actual, list) and sorted(actual) == sorted(expected), (
            f"{where}: expected {expected}, got {actual}"
        )
    elif where == "analysis.relations" and isinstance(expected, list):
        # The files group relations by type; their order is checked by a unit test (K-55).
        assert isinstance(actual, list) and len(actual) == len(expected), (
            f"{where}: {len(expected)} expected, {len(actual)} produced: {actual}"
        )
        remaining = list(actual)
        for e in expected:
            match = next((a for a in remaining if _matches(e, a)), None)
            assert match is not None, f"{where}: {e} not produced; produced: {actual}"
            remaining.remove(match)
    elif where == "analysis.findings" and isinstance(expected, list):
        # Finding lists are matched by label: the files list them by plugin, not by number.
        assert isinstance(actual, list) and len(actual) == len(expected), where
        by_label = {a["label"]: a for a in actual}
        for e in expected:
            assert e["label"] in by_label, f"{where}: {e['label']} not produced"
            assert_matches(e, by_label[e["label"]], f"{where}[{e['label']}]")
    elif isinstance(expected, list) and expected and isinstance(expected[0], dict):
        assert isinstance(actual, list) and len(actual) == len(expected), (
            f"{where}: {len(expected)} expected, {len(actual)} produced: {actual}"
        )
        for k, (e, a) in enumerate(zip(expected, actual, strict=True)):
            assert_matches(e, a, f"{where}[{k}]")
    else:
        assert same(expected, actual), f"{where}: expected {expected!r}, got {actual!r}"


def manual_findings(data: dict[str, Any], case: str) -> tuple[list[Event], list[Finding]]:
    """T-45: hand-built findings from tests/fixtures/inputs/t45_findings.json."""
    events = [
        Event(
            e["event_id"],
            datetime.fromisoformat(e["timestamp"]),
            e["source"],
            e["asset_id"],
            e["event_type"],
            e["severity"],
            e["actor"],
        )
        for e in data["events"]
    ]
    findings = [
        Finding(
            plugin_name=f["plugin"],
            plugin_version="1.0.0",
            actor="u1",
            asset_id="LAB-01",
            signal=Signal(SignalType(f["signal"]["type"]), f["signal"]["n"]),
            contributing_event_ids=tuple(f["contributing"]),
            context_event_ids=tuple(f["context"]),
            windows=(),
            description="manual",
            missing_context=(),
            importance="i",
        )
        for f in data["cases"][case]
    ]
    return events, findings


def _matches(expected: Any, actual: Any) -> bool:
    try:
        assert_matches(expected, actual)
    except AssertionError:
        return False
    return True


def _component(component: ComponentEvidence) -> dict[str, Any]:
    return {
        "value": str(component.value),
        "contributing": list(component.contributing),
        "context": list(component.context),
    }
