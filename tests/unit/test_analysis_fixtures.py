"""Plugins + correlation against the analysis part of every expected file (K-46).

Findings are matched to their labels by (plugin, signal, contributing, context) and compared by
label, not by position. Relations are compared as a set (the files group them by type; the
K-55 order is checked in test_correlation). Incidents are compared in number order (K-55).
"""

import json
from typing import Any

import pytest

from prooftrail.analysis import run_analysis
from prooftrail.config import load_config
from prooftrail.correlation import correlate
from prooftrail.plugins.manager import load_plugins
from tests.analysis_view import (
    assert_matches,
    expected_finding_key,
    manual_findings,
    render,
)
from tests.support import FIXTURES, ROOT, expected_files, ingest_uploads, load_expected

SETTINGS = load_config(ROOT / "config.toml")
PLUGINS = load_plugins(SETTINGS.plugins.enabled)
RISK_KEYS = {"score", "level", "score_without", "risk_evidence", "standalone_score"}


def without_risk(value: Any) -> Any:
    """Commit C compares correlation only; risk keys are compared from commit D on."""
    if isinstance(value, dict):
        return {k: without_risk(v) for k, v in value.items() if k not in RISK_KEYS}
    if isinstance(value, list):
        return [without_risk(v) for v in value]
    return value


def plugin_cases() -> list[Any]:
    params = []
    for path in expected_files():
        data = load_expected(path)
        for case in data["cases"]:
            uploads = case.get("uploads", [])
            if any("analysis" in u for u in uploads) and all("status" in u for u in uploads):
                params.append(pytest.param(case, id=f"{data['test']}-{case['name']}"))
    return params


@pytest.mark.parametrize("case", plugin_cases())
def test_analysis_matches_expected(case: dict[str, Any]) -> None:
    for upload, result in ingest_uploads(case):
        if "analysis" not in upload:
            continue
        expected = upload["analysis"]
        labels = {expected_finding_key(f): f["label"] for f in expected["findings"]}
        assert len(labels) == len(expected["findings"])
        findings = run_analysis(result.events, PLUGINS, SETTINGS.analysis)
        actual = render(correlate(result.events, findings), labels)
        assert_matches(without_risk(expected), actual)


@pytest.mark.parametrize("name", ["context_only", "contributing_once"])
def test_t45_hand_built_findings(name: str) -> None:
    data = json.loads((FIXTURES / "inputs/t45_findings.json").read_text(encoding="utf-8"))
    case = next(
        c for c in load_expected(FIXTURES / "expected/t45.json")["cases"] if c["name"] == name
    )
    expected = case["uploads"][0]["analysis"]
    events, findings = manual_findings(data, name)
    labels = {expected_finding_key(f): f["label"] for f in expected["findings"]}
    actual = render(correlate(events, findings), labels)
    assert_matches(without_risk(expected), actual)
