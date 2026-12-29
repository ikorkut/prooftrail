"""Integrity checks for tests/fixtures (K-46, K-64).

These tests check the fixture data itself, not ProofTrail's analysis: every expected file is
well formed, every value is marked doc or derived, counters add up to the data rows, the guide's
7 rows are identical in CSV and JSON, and findings reference real events.
"""

import csv
import json
import unicodedata
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
EXPECTED = sorted((FIXTURES / "expected").glob("*.json"))
COUNTERS = ("new_events", "reused_events", "duplicate_rows", "invalid_rows", "conflict_rows")
PROVENANCE = {"doc", "derived"}
LEVELS = {"low", "medium", "high"}  # K-34: code/API values
SIGNALS = {"none", "frequency", "sequence"}
RELATIONS = {
    "shared_evidence",
    "behavioral_sequence",
    "repeated_critical_behavior",
    "temporal_proximity",
}
ROW_CODES = {
    "MISSING_VALUE",
    "INVALID_TIMESTAMP",
    "INVALID_SEVERITY",
    "INVALID_TYPE",
    "MALFORMED_ROW",
    "ID_CONFLICT",
}  # K-68
WARNING_CODES = {"EXTRA_FIELD", "NO_EVENTS"}  # K-67, K-69
REJECT_CODES = {"EMPTY_FILE", "INVALID_FILE", "MISSING_COLUMNS"}  # ARCHITECTURE §9

# Session 2 tests that need input data (REQUIREMENTS §7; T-36 needs none).
SESSION_2 = (
    [f"T-{n:02d}" for n in range(1, 14)]
    + [f"T-{n:02d}" for n in range(17, 27)]
    + ["T-29", "T-33"]
    + [f"T-{n:02d}" for n in range(38, 47)]
    + ["T-50", "T-51", "T-52"]
    + ["T-55"]  # 4. oturum, K-123: the result depends only on the file and the settings
    + ["T-58", "T-59", "T-60", "T-61"]  # 4. oturum, K-124, K-125: two new plugins
    + ["T-62"]  # 4. oturum, K-128: WebErrorBurst
    + ["T-64"]  # 4. oturum, K-129: ScanAlert
    + ["T-65"]  # 4. oturum, K-130: ServiceAccountPrivilege
    + ["T-69"]  # 4. oturum, K-139: NewAccountPrivilege
)


def load(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def uploads(case: dict[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = case.get("uploads", [])
    return result


# Structural upload keys: they name the input or the run, they are not expected values.
STRUCTURAL = {"file", "input_case", "status"}


def leaf_paths(value: Any, prefix: str = "") -> list[str]:
    if isinstance(value, dict) and value:
        items = [(k, v) for k, v in value.items() if k not in STRUCTURAL]
        return [p for k, v in items for p in leaf_paths(v, f"{prefix}{k}.")]
    if isinstance(value, list) and value:
        return [p for i, v in enumerate(value) for p in leaf_paths(v, f"{prefix}{i}.")]
    return [prefix.rstrip(".")]


def read_rows(path: Path) -> list[dict[str, Any]]:
    """Data rows of an input file, as stored on disk (no validation)."""
    if path.suffix == ".csv":
        with path.open(encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):  # T-45: hand-built correlation input
        events: list[dict[str, Any]] = data["events"]
        return events
    assert isinstance(data, list)
    return data


def event_ids(path: Path) -> set[str]:
    return {str(row["event_id"]) for row in read_rows(path)}


def test_every_session_2_test_has_expected_file() -> None:
    found = {load(p)["test"] for p in EXPECTED}
    assert sorted(found) == sorted(SESSION_2)


@pytest.mark.parametrize("path", EXPECTED, ids=lambda p: p.stem)
def test_expected_file_is_well_formed(path: Path) -> None:
    data = load(path)
    assert path.stem == data["test"].lower().replace("-", "")
    assert data["title"]
    assert data["decisions"]
    assert all(k.startswith("K-") for k in data["decisions"])
    names = [c["name"] for c in data["cases"]]
    assert len(names) == len(set(names)) > 0


@pytest.mark.parametrize("path", EXPECTED, ids=lambda p: p.stem)
def test_every_value_is_marked_doc_or_derived(path: Path) -> None:
    """K-64: each leaf is covered by exactly one longest provenance prefix."""
    for case in load(path)["cases"]:
        provenance: dict[str, str] = case["provenance"]
        assert set(provenance.values()) <= PROVENANCE
        body = {k: v for k, v in case.items() if k not in {"name", "note", "provenance"}}
        leaves = leaf_paths(body)
        for leaf in leaves:
            covering = [p for p in provenance if leaf == p or leaf.startswith(p + ".")]
            assert covering, f"{case['name']}: {leaf} is not marked doc/derived"
        for prefix in provenance:
            assert any(leaf == prefix or leaf.startswith(prefix + ".") for leaf in leaves), (
                f"{case['name']}: provenance path {prefix} matches nothing"
            )


@pytest.mark.parametrize("path", EXPECTED, ids=lambda p: p.stem)
def test_inputs_exist_and_counters_sum_to_rows(path: Path) -> None:
    for case in load(path)["cases"]:
        for upload in uploads(case):
            file = FIXTURES / upload["file"]
            assert file.is_file(), file
            if upload.get("status") == "rejected":
                assert upload["error_code"] in REJECT_CODES
                assert upload["job_created"] is False
                continue
            if "counters" not in upload:
                continue
            counters = upload["counters"]
            assert tuple(counters) == COUNTERS
            assert sum(counters.values()) == len(read_rows(file)), file.name


@pytest.mark.parametrize("path", EXPECTED, ids=lambda p: p.stem)
def test_codes_and_enums_are_known(path: Path) -> None:
    for case in load(path)["cases"]:
        for level in case.get("levels", []):
            assert level["level"] in LEVELS
        for upload in uploads(case):
            for row_issue in upload.get("row_issues", []):
                assert row_issue["code"] in ROW_CODES
                assert (row_issue["field"] is None) == (row_issue["code"] == "ID_CONFLICT")
            for warning in upload.get("warnings", []):
                assert warning["code"] in WARNING_CODES
            result = upload.get("analysis")
            if result is None:
                continue
            for finding in result["findings"]:
                assert finding["signal"]["type"] in SIGNALS
                assert (finding["signal"]["n"] is not None) == (
                    finding["signal"]["type"] == "frequency"
                )
            for relation in result["relations"]:
                assert relation["type"] in RELATIONS
                assert relation["merges"] == (relation["type"] != "temporal_proximity")
            for incident in result["incidents"]:
                if "level" in incident:
                    assert incident["level"] in LEVELS


@pytest.mark.parametrize("path", EXPECTED, ids=lambda p: p.stem)
def test_findings_reference_real_events_and_labels(path: Path) -> None:
    for case in load(path)["cases"]:
        for upload in uploads(case):
            result = upload.get("analysis")
            if result is None:
                continue
            ids = event_ids(FIXTURES / upload["file"])
            labels = [f["label"] for f in result["findings"]]
            assert len(labels) == len(set(labels))
            for finding in result["findings"]:
                evidence = finding["contributing"] + finding["context"]
                assert set(evidence) <= ids
                # K-13: no event is both contributing and context in one finding.
                assert not set(finding["contributing"]) & set(finding["context"])
            for relation in result["relations"]:
                assert {relation["a"], relation["b"]} <= set(labels)
            # Every finding is in exactly one incident (K-10, K-11).
            in_incidents = [label for i in result["incidents"] for label in i["findings"]]
            assert sorted(in_incidents) == sorted(labels)
            for incident in result["incidents"]:
                for component in incident.get("risk_evidence", {}).values():
                    assert set(component["contributing"]) <= ids
                    assert not set(component["contributing"]) & set(component["context"])


def test_guide_rows_are_the_same_in_csv_and_json() -> None:
    """T-01: the guide's 7 rows (rehber p. 3) are identical in both formats."""
    csv_rows = read_rows(FIXTURES / "inputs/guide_7rows.csv")
    json_rows = read_rows(FIXTURES / "inputs/guide_7rows.json")
    assert len(csv_rows) == len(json_rows) == 7
    for c, j in zip(csv_rows, json_rows, strict=True):
        assert c == {k: str(v) for k, v in j.items()}
        assert isinstance(j["severity"], int)


def test_unicode_fixture_really_mixes_nfc_and_nfd() -> None:
    """T-33: the actor appears both composed and decomposed on disk."""
    actors = [row["actor"] for row in read_rows(FIXTURES / "inputs/t33_unicode_actor.csv")]
    forms = {unicodedata.is_normalized("NFC", a) for a in actors}
    assert forms == {True, False}
    assert len({unicodedata.normalize("NFC", a) for a in actors}) == 1


def test_zero_byte_fixtures_are_empty() -> None:
    for name in ("t12_empty.json", "t23_empty.csv"):
        assert (FIXTURES / "inputs" / name).stat().st_size == 0
