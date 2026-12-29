"""Plugins + correlation + risk against the analysis part of every expected file (K-46).

Findings are matched to their labels by (plugin, signal, contributing, context) and compared by
label, not by position. Relations are compared as a set (the files group them by type; the
K-55 order is checked in test_correlation). Incidents are compared in number order (K-55).
"""

import json
from decimal import Decimal
from typing import Any

import pytest

from prooftrail.analysis import run_analysis
from prooftrail.config import load_config
from prooftrail.correlation import correlate
from prooftrail.plugins.manager import load_plugins
from prooftrail.risk import assess, level_for
from tests.analysis_view import (
    assert_matches,
    expected_finding_key,
    manual_findings,
    render,
)
from tests.support import FIXTURES, ROOT, expected_files, ingest_uploads, load_expected

SETTINGS = load_config(ROOT / "config.toml")
PLUGINS = load_plugins(SETTINGS.plugins.enabled)
LIMIT = SETTINGS.analysis.correlation_window_seconds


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
        correlation = correlate(result.events, findings, LIMIT)
        actual = render(correlation, assess(result.events, correlation), labels)
        assert_matches(expected, actual)


@pytest.mark.parametrize("name", ["context_only", "contributing_once"])
def test_t45_hand_built_findings(name: str) -> None:
    data = json.loads((FIXTURES / "inputs/t45_findings.json").read_text(encoding="utf-8"))
    case = next(
        c for c in load_expected(FIXTURES / "expected/t45.json")["cases"] if c["name"] == name
    )
    expected = case["uploads"][0]["analysis"]
    events, findings = manual_findings(data, name)
    labels = {expected_finding_key(f): f["label"] for f in expected["findings"]}
    correlation = correlate(events, findings, LIMIT)
    actual = render(correlation, assess(events, correlation), labels)
    assert_matches(expected, actual)


def test_t29_level_bounds() -> None:
    (case,) = load_expected(FIXTURES / "expected/t29.json")["cases"]
    for item in case["levels"]:
        assert level_for(Decimal(item["score"])).value == item["level"]


@pytest.mark.parametrize(
    ("test", "scores"),
    [
        ("t58", {"MassFileChange": "76.22"}),
        ("t59", {"SourceEscalation": "81.00"}),
        ("t60", {"CriticalSeverity": "70.00", "SourceEscalation": "88.00"}),
        ("t61", {"MassFileChange": "76.22", "SourceEscalation": "81.00"}),
        ("t62", {"WebErrorBurst": "67.50"}),
        ("t64", {"ScanAlert": "52.50"}),
        ("t65", {"ServiceAccountPrivilege": "17.50"}),
        ("t69", {"NewAccountPrivilege": "81.00"}),
    ],
)
def test_new_plugins_standalone_scores(test: str, scores: dict[str, str]) -> None:
    """K-31 for T-58…T-61: each finding's own score (REQUIREMENTS §7)."""
    case = load_expected(FIXTURES / f"expected/{test}.json")["cases"][0]
    ((_, result),) = list(ingest_uploads(case))
    findings = run_analysis(result.events, PLUGINS, SETTINGS.analysis)
    correlation = correlate(result.events, findings, LIMIT)
    risk = assess(result.events, correlation)
    own = {
        f.plugin_name: s for f, s in zip(correlation.findings, risk.standalone_scores, strict=True)
    }
    assert own == {name: Decimal(score) for name, score in scores.items()}
