"""API endpoints and error mapping in one process (§8-9, K-40, K-119).

T-12, T-16 (in process), T-22, T-23, T-30, T-32 and the API parts of T-35.
"""

import csv
import io
import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from prooftrail import __version__
from prooftrail.api.upload import display_name
from tests.integration.api_support import (
    API,
    MULTIPART_TYPE,
    Api,
    error_of,
    multipart,
    start_api,
)
from tests.integration.blocking_plugin import GATE_ENV, release, started_count
from tests.integration.core_support import BLOCKING, GUIDE, RAISES, wait_until
from tests.support import FIXTURES

INPUTS = FIXTURES / "inputs"


@pytest.fixture
def api(tmp_path: Path) -> Iterator[Api]:
    application, client = start_api(tmp_path)
    try:
        yield client
    finally:
        application.shutdown()


@pytest.fixture
def gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    folder = tmp_path / "gate"
    folder.mkdir()
    monkeypatch.setenv(GATE_ENV, str(folder))
    yield folder
    release(folder)  # never leave a worker waiting


def upload_file(api: Api, path: Path, name: str | None = None) -> Any:
    return api.upload(name or path.name, path.read_bytes())


# --- health, headers, unknown routes ----------------------------------------------------


def test_health_and_safe_headers(api: Api) -> None:
    response = api.client.get(f"{API}/health")
    assert response.status_code == 200 and response.json() == {"status": "ok"}
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"
    assert "access-control-allow-origin" not in response.headers
    error = api.client.get("/nowhere")
    assert error_of(error) == (404, "NOT_FOUND")
    assert error.headers["x-content-type-options"] == "nosniff"
    assert error.headers["cache-control"] == "no-store"


def test_unknown_route_method_and_no_docs(api: Api) -> None:
    assert error_of(api.client.delete(f"{API}/health")) == (405, "METHOD_NOT_ALLOWED")
    preflight = api.client.options(f"{API}/analyses", headers={"Origin": "http://127.0.0.1"})
    assert error_of(preflight) == (405, "METHOD_NOT_ALLOWED")
    assert "access-control-allow-origin" not in preflight.headers  # CORS is off
    for path in ("/docs", "/redoc"):  # their pages would load a CDN
        assert error_of(api.client.get(path)) == (404, "NOT_FOUND")
    schema = api.client.get("/openapi.json").json()
    assert schema["info"]["version"] == __version__ == "0.1.0"
    body = schema["paths"][f"{API}/analyses"]["post"]["requestBody"]
    assert "file" in body["content"]["multipart/form-data"]["schema"]["properties"]


# --- T-16 in process: upload, status, findings, report ------------------------------------


def test_t16_upload_status_findings_report(api: Api) -> None:
    created = upload_file(api, GUIDE)
    assert created.status_code == 202
    job_id = created.json()["job_id"]
    assert created.json() == {"job_id": job_id, "status": "queued"}
    status = api.wait_finished(job_id)
    assert status["status"] == "completed" and status["error"] is None
    assert status["source_file"] == {
        "filename": "guide_7rows.csv",
        "format": "csv",
        "size_bytes": GUIDE.stat().st_size,
    }
    assert status["counters"]["data_rows"] == 7 and status["counters"]["invalid_rows"] == 1

    findings = api.client.get(f"{API}/analyses/{job_id}/findings")
    assert findings.status_code == 200
    report = api.client.get(f"{API}/analyses/{job_id}/report?format=json").json()
    verification = report["verification"]
    assert findings.json() == {
        "job_id": job_id,
        "incidents": verification["incidents"],
        "relations": verification["relations"],
    }
    default = api.client.get(f"{API}/analyses/{job_id}/report")  # format defaults to json
    assert default.json() == report

    csv_response = api.client.get(f"{API}/analyses/{job_id}/report?format=csv&table=evidence")
    assert csv_response.headers["content-type"] == "text/csv; charset=utf-8"
    assert csv_response.headers["content-disposition"] == (
        f'attachment; filename="prooftrail-{job_id}-evidence.csv"'
    )
    rows = list(csv.DictReader(io.StringIO(csv_response.content.decode("utf-8-sig"))))
    assert len(rows) == sum(
        len(f["contributing_event_ids"]) + len(f["context_event_ids"])
        for i in verification["incidents"]
        for f in i["findings"]
    )
    plain = api.client.get(f"{API}/analyses/{job_id}/report?format=csv")
    assert plain.content.decode("utf-8-sig").startswith("job_id,incident_no,finding_no,")

    listing = api.client.get(f"{API}/analyses").json()
    assert listing == {"jobs": [status], "next_before": None}


# --- T-12, T-22, T-23: file problems ------------------------------------------------------


@pytest.mark.parametrize(
    ("fixture", "code"),
    [
        ("t12_empty.json", "EMPTY_FILE"),
        ("t23_empty.csv", "EMPTY_FILE"),
        ("t12_broken.json", "INVALID_FILE"),
        ("t22_missing_actor.csv", "MISSING_COLUMNS"),
    ],
)
def test_rejected_files_create_no_job(api: Api, fixture: str, code: str) -> None:
    response = upload_file(api, INPUTS / fixture)
    assert error_of(response) == (400, code)
    assert response.json()["error"]["job_id"] is None
    assert api.client.get(f"{API}/analyses").json()["jobs"] == []
    assert api.leftovers() == []


def test_t12_severity_7_is_an_invalid_row_not_a_crash(api: Api) -> None:
    status = api.wait_finished(upload_file(api, INPUTS / "t12_severity_7.csv").json()["job_id"])
    assert status["status"] == "completed" and status["counters"]["invalid_rows"] == 1


def test_t22_extra_columns_are_a_warning(api: Api) -> None:
    job_id = upload_file(api, INPUTS / "t22_extra_fields.csv").json()["job_id"]
    assert api.wait_finished(job_id)["status"] == "completed"
    report = api.client.get(f"{API}/analyses/{job_id}/report").json()
    assert {w["code"] for w in report["verification"]["warnings"]} == {"EXTRA_FIELD"}


def test_t23_header_only_completes_with_zero_counters(api: Api) -> None:
    job_id = upload_file(api, INPUTS / "t23_header_only.csv").json()["job_id"]
    status = api.wait_finished(job_id)
    assert status["status"] == "completed" and set(status["counters"].values()) == {0}
    report = api.client.get(f"{API}/analyses/{job_id}/report").json()
    assert [w["code"] for w in report["verification"]["warnings"]] == ["NO_EVENTS"]


# --- T-35 (API part): depth, nested values ------------------------------------------------

ROW = {
    "event_id": "N1",
    "timestamp": "2026-01-01T10:00:00Z",
    "source": "auth",
    "asset_id": "LAB-01",
    "event_type": "login_failed",
    "severity": 2,
    "actor": "u1",
}


def test_t35_depth_33_is_refused_before_parsing(api: Api) -> None:
    deep = "[" + "[" * 32 + "]" * 32 + "]"  # depth 33
    response = api.upload("deep.json", deep.encode())
    assert error_of(response) == (400, "INVALID_FILE")
    assert api.client.get(f"{API}/analyses").json()["jobs"] == []


def test_t35_nested_values_in_required_and_extra_fields(api: Api) -> None:
    rows = [
        {**ROW, "event_id": "N1", "actor": {"name": "u1"}},  # required field nested: invalid
        {**ROW, "event_id": "N2", "extra": {"a": [1, {"b": 2}]}},  # extra key nested: warning
        {**ROW, "event_id": "N3"},
    ]
    job_id = api.upload("nested.json", json.dumps(rows).encode()).json()["job_id"]
    status = api.wait_finished(job_id)
    assert status["counters"]["invalid_rows"] == 1 and status["counters"]["new_events"] == 2
    report = api.client.get(f"{API}/analyses/{job_id}/report").json()
    assert report["verification"]["warnings"] == [{"code": "EXTRA_FIELD", "field": "extra"}]


# --- T-32 and the other error codes --------------------------------------------------------


def test_t32_post_without_file_field(api: Api) -> None:
    body = multipart([('Content-Disposition: form-data; name="other"', b"x")])
    response = api.client.post(
        f"{API}/analyses",
        content=body,
        headers={"Content-Type": "multipart/form-data; boundary=PtBoundary7"},
    )
    assert error_of(response) == (422, "VALIDATION_ERROR")
    empty = api.client.post(f"{API}/analyses", files={})
    assert error_of(empty)[0] in (415, 422)  # httpx sends no multipart body at all here


def test_t32_running_and_failed_jobs(tmp_path: Path, gate: Path) -> None:
    application, api = start_api(tmp_path, (BLOCKING,))
    try:
        running = upload_file(api, GUIDE).json()["job_id"]
        wait_until(lambda: started_count(gate) == 1, what="job in the plugin")
        queued = upload_file(api, GUIDE).json()["job_id"]
        for job_id in (running, queued):
            for path in ("findings", "report", "report?format=csv"):
                response = api.client.get(f"{API}/analyses/{job_id}/{path}")
                assert error_of(response) == (409, "JOB_NOT_FINISHED")
                assert response.json()["error"]["job_id"] == job_id
        # T-30: a new upload and a status read while a job runs
        assert upload_file(api, GUIDE).status_code == 202
        assert api.client.get(f"{API}/analyses/{running}").json()["status"] == "running"
        release(gate)
        assert api.wait_finished(running)["status"] == "completed"
    finally:
        application.shutdown()


def test_failed_job_shows_code_and_plugin_detail_only(tmp_path: Path) -> None:
    application, api = start_api(tmp_path, (RAISES,))
    try:
        job_id = upload_file(api, GUIDE).json()["job_id"]
        status = api.wait_finished(job_id)
        assert status["error"] == {"code": "PLUGIN_ERROR", "detail": "Raises 1.0.0: ValueError"}
        response = api.client.get(f"{API}/analyses/{job_id}/report")
        assert error_of(response) == (409, "JOB_FAILED")
        assert "PLUGIN_ERROR" in response.json()["error"]["message"]
        assert "secret" not in response.text.lower()
    finally:
        application.shutdown()


def test_unknown_job_format_and_table(api: Api) -> None:
    missing = "00000000-0000-0000-0000-000000000000"
    for path in ("", "/findings", "/report"):
        response = api.client.get(f"{API}/analyses/{missing}{path}")
        assert error_of(response) == (404, "JOB_NOT_FOUND")
        assert response.json()["error"]["job_id"] == missing
    reflected = api.client.get(f"{API}/analyses/%3Cscript%3E")
    assert error_of(reflected) == (404, "JOB_NOT_FOUND")
    assert reflected.json()["error"]["job_id"] is None  # path text is not echoed
    job_id = upload_file(api, GUIDE).json()["job_id"]
    api.wait_finished(job_id)
    report = f"{API}/analyses/{job_id}/report"
    assert error_of(api.client.get(f"{report}?format=xml")) == (400, "INVALID_FORMAT")
    assert error_of(api.client.get(f"{report}?format=json&format=csv")) == (400, "INVALID_FORMAT")
    assert error_of(api.client.get(f"{report}?format=csv&table=rows")) == (400, "INVALID_TABLE")
    assert error_of(api.client.get(f"{report}?format=json&table=summary")) == (
        400,
        "INVALID_TABLE",
    )
    assert error_of(api.client.get(f"{report}?table=summary")) == (400, "INVALID_TABLE")


# --- job list paging ----------------------------------------------------------------------


def test_job_list_pages_newest_first(api: Api) -> None:
    ids = [upload_file(api, GUIDE).json()["job_id"] for _ in range(5)]
    for job_id in ids:
        api.wait_finished(job_id)
    everything = api.client.get(f"{API}/analyses?limit=500").json()["jobs"]
    order = [j["job_id"] for j in everything]
    assert sorted(order) == sorted(ids)
    keys = [(j["created_at"], j["job_id"]) for j in everything]
    assert keys == sorted(keys, key=lambda k: (_desc(k[0]), k[1]))
    seen, before = [], None
    while True:
        query = f"?limit=2&before={before}" if before else "?limit=2"
        page = api.client.get(f"{API}/analyses{query}").json()
        seen += [j["job_id"] for j in page["jobs"]]
        before = page["next_before"]
        if before is None:
            break
    assert seen == order
    assert error_of(api.client.get(f"{API}/analyses?before=nope")) == (422, "VALIDATION_ERROR")
    for bad in ("limit=0", "limit=501", "limit=x"):
        assert error_of(api.client.get(f"{API}/analyses?{bad}")) == (422, "VALIDATION_ERROR")


def _desc(text: str) -> tuple[int, ...]:
    return tuple(-ord(c) for c in text)


# --- 500: fixed body, and nothing but the class in the log (K-18, K-105) -------------------


def test_unexpected_error_is_a_fixed_500_without_details(
    api: Api, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(job_id: str) -> None:
        raise RuntimeError("SECRET-ROW actor=u1 /home/kali/data.csv")

    monkeypatch.setattr(api.application.service, "job_view", broken)
    with caplog.at_level(logging.DEBUG):
        response = api.client.get(f"{API}/analyses/abc")
    assert error_of(response) == (500, "INTERNAL_ERROR")
    assert "SECRET" not in response.text and "/home" not in response.text
    assert response.headers["cache-control"] == "no-store"
    lines = [r.getMessage() for r in caplog.records]
    assert any(
        line.startswith("request_failed error_class=RuntimeError location=") for line in lines
    )
    assert all(r.exc_info is None for r in caplog.records)
    assert not any("SECRET" in line or "/home/kali/data" in line for line in lines)


# --- file name: display only ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "shown"),
    [
        (b"guide.csv", "guide.csv"),
        (b"../../etc/x.csv", "x.csv"),
        (b"C:\\Users\\u\\x.json", "x.json"),
        (b"a\r\nb\x00c\x1b[31m.csv", "abc[31m.csv"),
        ("ev\u202eil\u200b.csv".encode(), "evil.csv"),
        (b"\xff\xfe.csv", "\ufffd\ufffd.csv"),
        (b"x" * 400 + b".csv", "x" * 251 + ".csv"),
        (b"y" * 400, "y" * 255),
    ],
)
def test_display_name(raw: bytes, shown: str) -> None:
    assert display_name(raw) == shown


def test_file_name_is_cleaned_before_storage(api: Api) -> None:
    # httpx would percent-encode line breaks, so the body is written by hand (raw bytes).
    headers = 'Content-Disposition: form-data; name="file"; filename="../../tmp/a\x1bb\u202e.csv"'
    body = multipart([(headers, GUIDE.read_bytes())])
    response = api.client.post(
        f"{API}/analyses", content=body, headers={"Content-Type": MULTIPART_TYPE}
    )
    job_id = response.json()["job_id"]
    status = api.wait_finished(job_id)
    assert status["source_file"]["filename"] == "ab.csv"
    report = api.client.get(f"{API}/analyses/{job_id}/report").json()
    assert report["verification"]["source_file"]["filename"] == "ab.csv"
    assert not (api.temp_dir.parent.parent / "tmp" / "ab.csv").exists()
