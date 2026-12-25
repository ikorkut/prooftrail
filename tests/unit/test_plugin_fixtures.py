"""Plugin findings against the committed expected results (K-46).

Only the finding part is compared: plugin, signal type, n, contributing, context and the
number of windows (where the fixture gives it). Labels and order are ignored. Only findings
of the plugins enabled in config.toml are expected; others are filtered out.
"""

import itertools
from collections import Counter
from typing import Any

import pytest

from prooftrail.analysis import run_analysis
from prooftrail.config import load_config
from prooftrail.domain import Finding
from prooftrail.plugins.manager import load_plugins
from tests.support import ROOT, expected_files, ingest_uploads, load_expected

SETTINGS = load_config(ROOT / "config.toml")
PLUGINS = load_plugins(SETTINGS.plugins.enabled)
ENABLED = {p.name for p in PLUGINS}

Key = tuple[str, str, int | None, tuple[str, ...], tuple[str, ...], int | None]


def cases() -> list[Any]:
    params = []
    for path in expected_files():
        data = load_expected(path)
        for case in data["cases"]:
            uploads = case.get("uploads", [])
            if any("analysis" in u for u in uploads) and all("status" in u for u in uploads):
                params.append(pytest.param(case, id=f"{data['test']}-{case['name']}"))
    return params


def expected_key(finding: dict[str, Any]) -> Key:
    windows = finding.get("windows")
    return (
        finding["plugin"],
        finding["signal"]["type"],
        finding["signal"]["n"],
        tuple(finding["contributing"]),
        tuple(finding["context"]),
        windows,
    )


def actual_key(finding: Finding, with_windows: bool) -> Key:
    return (
        finding.plugin_name,
        finding.signal.type.value,
        finding.signal.n,
        finding.contributing_event_ids,
        finding.context_event_ids,
        len(finding.windows) if with_windows else None,
    )


@pytest.mark.parametrize("case", cases())
def test_findings_match_expected(case: dict[str, Any]) -> None:
    for upload, result in ingest_uploads(case):
        if "analysis" not in upload:
            continue
        expected = [f for f in upload["analysis"]["findings"] if f["plugin"] in ENABLED]
        with_windows = {f["plugin"] for f in expected if "windows" in f}
        findings = run_analysis(result.events, PLUGINS, SETTINGS.analysis)
        actual = [actual_key(f, f.plugin_name in with_windows) for f in findings]
        assert Counter(actual) == Counter(expected_key(f) for f in expected)


def test_t13_plugin_order_permutations() -> None:
    """T-13: every plugin order gives the same findings on the shuffled T-52 data."""
    case = load_expected(ROOT / "tests/fixtures/expected/t13.json")["cases"][1]
    ((_, result),) = list(ingest_uploads(case))
    baseline = run_analysis(result.events, PLUGINS, SETTINGS.analysis)
    for order in itertools.permutations(PLUGINS):
        assert run_analysis(result.events, list(order), SETTINGS.analysis) == baseline


def test_every_fixture_plugin_is_enabled() -> None:
    """After commit B all findings in the fixtures are expected (only T-45 is hand-built)."""
    in_fixtures = {
        f["plugin"]
        for path in expected_files()
        for case in load_expected(path)["cases"]
        if all("status" in u for u in case.get("uploads", []))
        for u in case.get("uploads", [])
        for f in u.get("analysis", {}).get("findings", [])
    }
    assert in_fixtures == ENABLED
