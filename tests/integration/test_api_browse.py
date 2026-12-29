"""Read endpoints of the web interface (K-121): incidents, one incident, findings, row issues,
report preview and settings. Expected values come from the fixtures' documented results
(guide 7 rows, T-38, T-39) and the report itself; nothing is computed again here.
"""

import json
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from prooftrail.config import load_config
from tests.integration.api_support import API, Api, error_of, start_api
from tests.integration.blocking_plugin import GATE_ENV, release, started_count
from tests.integration.core_support import BLOCKING, GUIDE, RAISES, wait_until
from tests.support import FIXTURES, ROOT

SERVICE_ACCOUNTS = load_config(ROOT / "config.toml").analysis.service_accounts

INPUTS = FIXTURES / "inputs"
T38 = INPUTS / "t38_burst_then_critical.csv"
T39 = INPUTS / "t39_sequence_then_critical.csv"
HEADER = "event_id,timestamp,source,asset_id,event_type,severity,actor\n"
SEQUENCE_DESCRIPTION = "Başarısız girişlerin ardından 60 sn içinde başarılı giriş."


@pytest.fixture
def api(tmp_path: Path) -> Iterator[Api]:
    application, client = start_api(tmp_path)
    try:
        yield client
    finally:
        application.shutdown()


def analysed(api: Api, path: Path, name: str | None = None, data: bytes | None = None) -> str:
    response = api.upload(name or path.name, data if data is not None else path.read_bytes())
    assert response.status_code == 202, response.text
    job_id: str = response.json()["job_id"]
    assert api.wait_finished(job_id)["status"] == "completed"
    return job_id


def get(api: Api, path: str) -> Any:
    response = api.client.get(f"{API}/{path}")
    assert response.status_code == 200, response.text
    return response.json()


def keys_deep(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in keys_deep(v)}
    if isinstance(value, list):
        return {k for v in value for k in keys_deep(v)}
    return set()


# --- incidents across analyses ------------------------------------------------------------


def test_t39_incident_row_headline_and_marks(api: Api) -> None:
    job_id = analysed(api, T39)
    body = get(api, "incidents")
    assert body["total"] == 1 and body["next_offset"] is None
    (row,) = body["incidents"]
    assert row["job_id"] == job_id and row["incident_no"] == 1
    assert row["filename"] == T39.name
    assert (row["score"], row["level"], row["event_count"]) == ("91.00", "high", 5)
    assert (row["actor"], row["asset_id"]) == ("u1", "LAB-01")
    assert row["finding_count"] == 3
    # TASARIM §4.1: the finding with the highest standalone score (sequence, 74.00).
    assert row["headline"] == SEQUENCE_DESCRIPTION
    assert row["duration_seconds"] == "300"
    marks = [(e["event_id"], e["mark"]) for e in row["trail"]["events"]]
    assert marks == [
        ("E01", "other"),
        ("E02", "other"),
        ("E03", "other"),
        ("E04", "sequence"),
        ("E05", "critical"),
    ]
    assert row["trail"]["hidden_count"] == 0 and row["trail"]["split_after"] is None
    assert set(row["trail"]["events"][0]) == {"event_id", "mark"}  # the row carries no more
    assert "id" not in keys_deep(body)  # K-55: no database ids


def test_order_by_score_and_paging(api: Api) -> None:
    t38 = analysed(api, T38)
    body = get(api, "incidents")
    assert [(r["incident_no"], r["score"]) for r in body["incidents"]] == [
        (2, "70.00"),
        (1, "51.25"),
    ]
    first = get(api, "incidents?limit=1")
    assert first["total"] == 2 and first["next_offset"] == 1
    second = get(api, "incidents?limit=1&offset=1")
    assert second["incidents"][0]["incident_no"] == 1 and second["next_offset"] is None
    assert get(api, f"incidents?job_id={t38}&latest_only=false")["total"] == 2
    assert get(api, "incidents?offset=5")["incidents"] == []


def test_latest_only_hides_repeated_analyses(api: Api) -> None:
    old = analysed(api, GUIDE)
    new = analysed(api, GUIDE)
    latest = get(api, "incidents")
    assert [r["job_id"] for r in latest["incidents"]] == [new]
    everything = get(api, "incidents?latest_only=false")
    assert [r["job_id"] for r in everything["incidents"]] == [new, old]
    assert get(api, f"incidents?job_id={old}&latest_only=false")["total"] == 1
    assert get(api, f"incidents?job_id={old}")["total"] == 0  # not the latest of its kind
    detail = get(api, f"analyses/{old}/incidents/1")
    assert detail["job"]["same_input_jobs"] == 1


def test_long_incident_trail_shows_first_and_last_six(api: Api) -> None:
    rows = "".join(
        f"E{i:03d},2026-01-01T10:{i // 60:02d}:{i % 60:02d}Z,auth,LAB-01,login_failed,2,u1\n"
        for i in range(20)
    )
    job_id = analysed(api, GUIDE, "twenty.csv", (HEADER + rows).encode())
    trail = get(api, f"analyses/{job_id}/incidents/1")["trail"]
    ids = [e["event_id"] for e in trail["events"]]
    assert ids == [f"E{i:03d}" for i in (*range(6), *range(14, 20))]
    assert (trail["hidden_count"], trail["split_after"]) == (8, 5)
    assert all(e["finding_nos"] == [1] for e in trail["events"])


# --- one incident ---------------------------------------------------------------------------


def test_t39_incident_detail(api: Api) -> None:
    job_id = analysed(api, T39)
    body = get(api, f"analyses/{job_id}/incidents/1")
    job = body["job"]
    assert job["job_id"] == job_id and job["filename"] == T39.name
    assert job["same_input_jobs"] == 0
    assert set(job) >= {"dataset_hash", "config_hash", "rule_set_version", "risk_model_version"}
    assert body["incident"]["score"] == "91.00" and body["incident"]["finding_count"] == 3
    report = api.client.get(f"{API}/analyses/{job_id}/findings").json()["incidents"][0]
    for name in ("S", "F", "Q"):  # the same stored values as the report
        mine, theirs = body["components"][name], report["components"][name]
        assert mine["value"] == theirs["value"]
        assert mine["score_without"] == theirs["score_without"]
        assert mine["level_without"] == theirs["level_without"]
        assert mine["contributing_count"] == len(theirs["contributing"])
        assert mine["context_count"] == len(theirs["context"])
    assert body["components"]["S"]["first_severity"] == 4
    assert body["components"]["F"]["contributing_count"] == 3  # the densest window
    events = body["trail"]["events"]
    assert [e["event_type"] for e in events][-2:] == ["login_success", "file_changed"]
    assert events[0]["finding_nos"] == [1, 2] and events[-1]["finding_nos"] == [3]
    assert [f["finding_no"] for f in body["findings"]["items"]] == [1, 2, 3]
    assert body["findings"]["total"] == 3
    # Highest standalone score first (proje sahibinin kararı, 4. oturum); the report keeps
    # finding order.
    by_score = sorted(
        report["findings"], key=lambda f: (-Decimal(f["standalone_score"]), f["finding_no"])
    )
    assert body["importance"] == list(dict.fromkeys(f["importance"] for f in by_score))
    assert body["importance"] != list(dict.fromkeys(f["importance"] for f in report["findings"]))
    full = api.client.get(f"{API}/analyses/{job_id}/report").json()
    assert body["unknown"] == full["technical_analysis"]["incidents"][0]["unknown"]
    assert body["unknown"]
    types = [(r["finding_a"], r["finding_b"], r["type"]) for r in body["relations"]["items"]]
    assert (1, 2, "shared_evidence") in types and (2, 3, "behavioral_sequence") in types
    shared = next(r for r in body["relations"]["items"] if r["type"] == "shared_evidence")
    assert shared["shared_event_ids"] == ["E01", "E02", "E03"] and shared["shared_count"] == 3
    assert body["proximity"] == []


def test_t38_proximity_note(api: Api) -> None:
    job_id = analysed(api, T38)
    first = get(api, f"analyses/{job_id}/incidents/1")
    assert first["proximity"] == [{"incident_no": 2, "gap_seconds": "120"}]
    assert first["relations"]["items"] == []
    second = get(api, f"analyses/{job_id}/incidents/2")
    assert second["proximity"] == [{"incident_no": 1, "gap_seconds": "120"}]


# --- findings -------------------------------------------------------------------------------


def test_finding_list_and_detail(api: Api) -> None:
    job_id = analysed(api, T39)
    body = get(api, f"analyses/{job_id}/finding-list")
    assert body["job_id"] == job_id and body["total"] == 3 and body["next_offset"] is None
    summary = [
        (f["finding_no"], f["plugin_name"], f["standalone_score"], f["incident_no"])
        for f in body["findings"]
    ]
    assert summary == [
        (1, "FailedLoginBurst", "51.25", 1),
        (2, "FailedThenSuccessfulLogin", "74.00", 1),
        (3, "CriticalSeverity", "70.00", 1),
    ]
    assert (body["findings"][1]["contributing_count"], body["findings"][1]["context_count"]) == (
        1,
        3,
    )
    paged = get(api, f"analyses/{job_id}/finding-list?limit=2&offset=1")
    assert [f["finding_no"] for f in paged["findings"]] == [2, 3]

    detail = get(api, f"analyses/{job_id}/findings/2?evidence_limit=2")
    assert detail["finding"]["description"] == SEQUENCE_DESCRIPTION
    assert detail["finding"]["importance"] and detail["finding"]["missing_context"]
    evidence = detail["evidence"]
    assert evidence["total"] == 4 and evidence["next_offset"] == 2
    assert [(e["role"], e["event_id"]) for e in evidence["items"]] == [
        ("context", "E01"),
        ("context", "E02"),
    ]
    rest = get(api, f"analyses/{job_id}/findings/2?evidence_limit=2&evidence_offset=2")
    assert [(e["role"], e["event_id"]) for e in rest["evidence"]["items"]] == [
        ("context", "E03"),
        ("contributing", "E04"),
    ]
    assert rest["evidence"]["next_offset"] is None
    assert set(rest["evidence"]["items"][0]) == {
        "role",
        "event_id",
        "timestamp",
        "source",
        "event_type",
        "severity",
    }
    relations = {(r["finding_a"], r["finding_b"], r["type"]) for r in detail["relations"]["items"]}
    assert relations == {(1, 2, "shared_evidence"), (2, 3, "behavioral_sequence")}


# --- row issues, preview, settings ------------------------------------------------------------


def test_row_issues_of_guide(api: Api) -> None:
    job_id = analysed(api, GUIDE)
    body = get(api, f"analyses/{job_id}/issues")
    assert body["total"] == 2 and body["next_offset"] is None
    assert body["issues"] == [
        {
            "kind": "invalid",
            "line": 8,
            "event_id": "E06",
            "field": "timestamp",
            "code": "INVALID_TIMESTAMP",
        },
        {
            "kind": "invalid",
            "line": 8,
            "event_id": "E06",
            "field": "severity",
            "code": "INVALID_SEVERITY",
        },
    ]
    assert get(api, f"analyses/{job_id}/issues?limit=1&offset=1")["issues"][0]["field"] == (
        "severity"
    )


def test_report_preview_is_cut_from_the_report(api: Api) -> None:
    job_id = analysed(api, GUIDE)
    report = get(api, f"analyses/{job_id}/report")
    first = api.client.get(f"{API}/analyses/{job_id}/report-preview")
    assert first.status_code == 200
    preview = first.json()
    assert preview["executive_summary"] == report["executive_summary"]
    assert preview["technical_analysis"]["incidents"] == report["technical_analysis"]["incidents"]
    assert preview["technical_analysis"]["total"] == 1
    verification = preview["verification"]
    assert verification["versions"] == report["verification"]["versions"]
    assert verification["invalid_rows"] == report["verification"]["invalid_rows"]
    assert verification["invalid_rows_count"] == 2 and verification["relation_count"] == 1
    s = verification["incidents"][0]["components"]["S"]
    assert s["contributing"] == ["E01", "E02", "E03"] and s["contributing_count"] == 3
    for table, rows in preview["csv_rows"].items():
        csv_text = api.client.get(
            f"{API}/analyses/{job_id}/report?format=csv&table={table}"
        ).content.decode("utf-8-sig")
        assert len(csv_text.splitlines()) - 1 == rows, table
    assert api.client.get(f"{API}/analyses/{job_id}/report-preview").content == first.content


def test_report_preview_cache_is_bounded(api: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    import prooftrail.core.browse as browse
    from prooftrail.reporting import build_report

    built: list[str] = []
    original = build_report

    def counting(data: Any) -> Any:
        built.append(data.job_id)
        return original(data)

    monkeypatch.setattr(browse, "build_report", counting)
    monkeypatch.setattr(browse, "PREVIEW_CACHE", 1)
    first, second = analysed(api, GUIDE), analysed(api, T39)
    for job_id in (first, first, second, first):
        assert api.client.get(f"{API}/analyses/{job_id}/report-preview").status_code == 200
    assert built == [first, second, first]  # the second read of `first` came from memory


def test_settings_show_only_safe_fields(api: Api) -> None:
    body = get(api, "settings")
    assert body["analysis"] == {
        "failed_login_threshold": 3,
        "window_seconds": 300,
        "correlation_window_seconds": 300,
        "file_change_threshold": 20,
        "file_change_window_seconds": 60,
        "escalation_min_sources": 3,
        "escalation_window_seconds": 300,
        "web_error_threshold": 30,
        "web_error_window_seconds": 60,
        "service_accounts": list(SERVICE_ACCOUNTS),
        "new_account_window_seconds": 3600,
    }
    assert body["limits"] == {"max_upload_mb": 10, "max_queued_jobs": 10, "max_report_mb": 512}
    assert [p["name"] for p in body["plugins"]] == [
        "CriticalSeverity",
        "FailedLoginBurst",
        "FailedThenSuccessfulLogin",
        "MassFileChange",
        "NewAccountPrivilege",
        "ScanAlert",
        "ServiceAccountPrivilege",
        "SourceEscalation",
        "WebErrorBurst",
    ]
    assert body["risk"] == {"model_version": "1.0.0", "medium_from": "40", "high_from": "70"}
    assert len(body["config_hash"]) == 64
    text = json.dumps(body)
    # "port" as a key: max_report_mb (K-138) contains the letters
    for secret in ("host", '"port"', "127.0.0.1", "sqlite", "prooftrail.db", "prooftrail.plugins"):
        assert secret not in text


# --- untrusted text and errors -----------------------------------------------------------------


def test_untrusted_text_is_returned_as_data(api: Api) -> None:
    name = "<img src=x onerror=alert(1)>.csv"
    actor = '<script>alert("a")</script>'
    rows = "".join(
        f"E{i},2026-01-01T10:0{i}:00Z,auth,<b>LAB</b>,login_failed,2,{actor}\n" for i in range(3)
    )
    analysed(api, GUIDE, name, (HEADER + rows).encode())
    (row,) = get(api, "incidents")["incidents"]
    assert row["filename"] == name
    assert (row["actor"], row["asset_id"]) == (actor, "<b>LAB</b>")


def test_errors(api: Api) -> None:
    job_id = analysed(api, GUIDE)
    unknown = "00000000-0000-4000-8000-000000000000"
    for path in (
        f"analyses/{unknown}/incidents/1",
        f"analyses/{unknown}/finding-list",
        f"analyses/{unknown}/findings/1",
        f"analyses/{unknown}/issues",
        f"analyses/{unknown}/report-preview",
        f"incidents?job_id={unknown}",
    ):
        response = api.client.get(f"{API}/{path}")
        assert error_of(response) == (404, "JOB_NOT_FOUND"), path
        assert response.json()["error"]["job_id"] == unknown
    not_uuid = api.client.get(f"{API}/analyses/<x>/incidents/1")
    assert error_of(not_uuid) == (404, "JOB_NOT_FOUND")
    assert not_uuid.json()["error"]["job_id"] is None  # path text is not reflected
    for path in (f"analyses/{job_id}/incidents/9", f"analyses/{job_id}/findings/9"):
        response = api.client.get(f"{API}/{path}")
        assert error_of(response) == (404, "NOT_FOUND")
        assert response.json()["error"]["job_id"] == job_id
    for path in (
        f"analyses/{job_id}/incidents/0",
        f"analyses/{job_id}/findings/x",
        "incidents?limit=0",
        "incidents?limit=101",
        "incidents?offset=-1",
        "incidents?latest_only=maybe",
        f"analyses/{job_id}/findings/1?evidence_limit=201",
        f"analyses/{job_id}/finding-list?limit=101",
    ):
        assert error_of(api.client.get(f"{API}/{path}")) == (422, "VALIDATION_ERROR"), path


@pytest.fixture
def gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    folder = tmp_path / "gate"
    folder.mkdir()
    monkeypatch.setenv(GATE_ENV, str(folder))
    yield folder
    release(folder)


def test_running_job_is_not_finished(tmp_path: Path, gate: Path) -> None:
    application, api = start_api(tmp_path, (BLOCKING,))
    try:
        job_id = api.upload(GUIDE.name, GUIDE.read_bytes()).json()["job_id"]
        wait_until(lambda: started_count(gate) == 1, what="job in the plugin")
        for path in (
            f"analyses/{job_id}/incidents/1",
            f"analyses/{job_id}/finding-list",
            f"analyses/{job_id}/findings/1",
            f"analyses/{job_id}/report-preview",
            f"incidents?job_id={job_id}",
        ):
            assert error_of(api.client.get(f"{API}/{path}")) == (409, "JOB_NOT_FINISHED"), path
        # Transaction 1 is written before the plugins run: row issues are already there.
        assert get(api, f"analyses/{job_id}/issues")["total"] == 2
        assert get(api, "incidents")["total"] == 0
        release(gate)
        assert api.wait_finished(job_id)["status"] == "completed"
    finally:
        application.shutdown()


def test_failed_job(tmp_path: Path) -> None:
    application, api = start_api(tmp_path, (RAISES,))
    try:
        job_id = api.upload(GUIDE.name, GUIDE.read_bytes()).json()["job_id"]
        assert api.wait_finished(job_id)["status"] == "failed"
        for path in (f"analyses/{job_id}/incidents/1", f"analyses/{job_id}/finding-list"):
            assert error_of(api.client.get(f"{API}/{path}")) == (409, "JOB_FAILED"), path
        assert get(api, f"analyses/{job_id}/issues")["total"] == 2  # K-01: the import stays
        assert get(api, "incidents")["total"] == 0
    finally:
        application.shutdown()


# --- K-123: the owner's case and rows left out ----------------------------------------------


def test_k123_guide_then_t39_gives_91_with_a_reuse_notice(api: Api) -> None:
    guide = analysed(api, GUIDE)
    t39 = analysed(api, T39)
    job = get(api, f"analyses/{t39}")
    assert job["counters"]["conflict_rows"] == 0 and job["counters"]["variant_events"] == 1
    assert job["notices"]["id_reuses"] == {"count": 1, "first": ["E05"]}
    assert job["notices"]["critical"] == {"count": 0, "first": []}
    detail = get(api, f"analyses/{t39}/incidents/1")
    assert detail["incident"]["score"] == "91.00"
    assert detail["excluded"] == {"items": [], "total": 0}
    assert get(api, f"analyses/{guide}")["notices"]["id_reuses"]["count"] == 0
    listed = {j["job_id"]: j for j in get(api, "analyses")["jobs"]}
    assert listed[t39]["notices"] == job["notices"]


def test_k123_excluded_critical_conflict_shows_in_the_matching_group(api: Api) -> None:
    rows = [
        "E01,2026-01-01T10:00:00Z,auth,LAB-01,login_failed,2,u1",
        "E02,2026-01-01T10:01:00Z,auth,LAB-01,login_failed,2,u1",
        "E03,2026-01-01T10:02:00Z,auth,LAB-01,login_failed,2,u1",
        "E07,2026-01-01T10:05:00Z,file,LAB-01,file_changed,4,u1",
        "E07,2026-01-01T10:06:00Z,file,LAB-01,file_changed,2,u1",
        "E08,2026-01-01T10:07:00Z,file,LAB-09,file_changed,4,svc",
        "E08,2026-01-01T10:08:00Z,file,LAB-09,file_changed,3,svc",
    ]
    job_id = analysed(api, GUIDE, "c.csv", (HEADER + "\n".join(rows) + "\n").encode())
    notices = get(api, f"analyses/{job_id}")["notices"]
    assert notices["conflicts"] == {
        "count": 2,
        "first": [{"event_id": "E07", "lines": [5, 6]}, {"event_id": "E08", "lines": [7, 8]}],
    }
    assert notices["critical"]["count"] == 2
    assert [(r["line"], r["event_id"]) for r in notices["critical"]["first"]] == [
        (5, "E07"),
        (7, "E08"),
    ]
    incidents = get(api, f"incidents?job_id={job_id}")["incidents"]
    (u1,) = [i for i in incidents if i["actor"] == "u1"]
    detail = get(api, f"analyses/{job_id}/incidents/{u1['incident_no']}")
    # only E07 is u1 on LAB-01; E08 (svc, LAB-09) does not belong to this group
    assert detail["excluded"] == {
        "items": [
            {"line": 5, "event_id": "E07", "code": "ID_CONFLICT", "severity": 4},
            {"line": 6, "event_id": "E07", "code": "ID_CONFLICT", "severity": 2},
        ],
        "total": 2,
    }


def test_list_row_notes_a_severity_4_event_the_headline_does_not_carry(api: Api) -> None:
    """80,50 and 91,00 carry the same headline (the sequence finding); only t39 holds a
    severity 4 event (E05), outside the headline finding's evidence. The interface adds
    "Severity 4 olay da var." (4. oturum, proje sahibinin kararı); the report is unchanged."""
    guide = analysed(api, GUIDE)
    t39 = analysed(api, T39)
    critical_only = analysed(
        api,
        GUIDE,
        "k.csv",
        (HEADER + "K1,2026-01-01T10:00:00Z,file,LAB-07,file_changed,4,u9\n").encode(),
    )
    rows = {
        (r["job_id"], r["incident_no"]): r
        for r in get(api, "incidents?latest_only=false")["incidents"]
    }
    assert rows[(t39, 1)]["headline"] == rows[(guide, 1)]["headline"] == SEQUENCE_DESCRIPTION
    assert rows[(t39, 1)]["critical_not_in_headline"] is True
    assert rows[(guide, 1)]["critical_not_in_headline"] is False
    # the headline is the critical finding itself: nothing to add
    assert rows[(critical_only, 1)]["critical_not_in_headline"] is False


T66 = FIXTURES / "inputs/t66_same_asset.csv"


def test_t66_other_groups_on_the_same_asset(api: Api) -> None:
    """K-131: same analysis, same asset, another actor, gap <= 24 h (ends included); smallest
    gap first, at most five rows, the rest counted. Shown only."""
    job = analysed(api, T66)
    listed = get(api, f"incidents?job_id={job}&limit=50")["incidents"]
    numbers = {(i["actor"], i["asset_id"], i["first_ts"][:16]): i["incident_no"] for i in listed}
    base = numbers[("u1", "LAB-01", "2026-01-01T10:00")]
    near = get(api, f"analyses/{job}/incidents/{base}")["same_asset"]
    shown = [(o["actor"], o["side"], o["gap_seconds"]) for o in near["items"]]
    assert shown == [
        ("u9", "overlap", "0"),
        ("u5", "after", "1800"),
        ("u6", "after", "1860"),
        ("u7", "after", "1920"),
        ("u8", "after", "1980"),
    ]
    assert near["total"] == 7  # u2 (2400 s before) and u3 (exactly 24 h after) not shown
    first = near["items"][0]
    assert first["incident_no"] == numbers[("u9", "LAB-01", "2026-01-01T10:00")]
    assert first["headline"] and first["score"] == "70.00" and first["level"] == "high"
    # u4 (24 h + 1 s), u1 on LAB-02 and u1's other group on LAB-01 are never listed
    u3 = get(api, f"analyses/{job}/incidents/{numbers[('u3', 'LAB-01', '2026-01-02T10:00')]}")
    others = [(o["actor"], o["side"], o["gap_seconds"]) for o in u3["same_asset"]["items"]]
    assert others[0] == ("u4", "after", "1")
    # u1's two groups are 23 h and exactly 24 h earlier; u2 (24 h 40 min) is not counted
    assert ("u1", "before", "82800") in others
    assert u3["same_asset"]["total"] == 8 and "u2" not in [o[0] for o in others]
    lone = get(api, f"analyses/{job}/incidents/{numbers[('u1', 'LAB-02', '2026-01-01T10:00')]}")
    assert lone["same_asset"] == {"items": [], "total": 0}
    # the report and the scores do not know about it
    report = api.client.get(f"{API}/analyses/{job}/report?format=json")
    assert report.status_code == 200 and '"same_asset"' not in report.text  # key, not file name
    assert all(i["score"] == "70.00" for i in listed) and len(listed) == 11
