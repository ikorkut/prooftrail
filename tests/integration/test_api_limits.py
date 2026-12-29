"""Upload limits, multipart rules, Host/Origin, resource gates, logging (K-37, K-53, K-119; T-27).

Every refusal is checked for leftovers: the application's temp folder must be empty.
"""

import asyncio
import contextlib
import logging
import select
import socket
import tempfile
import threading
import time
from collections.abc import Iterator, MutableMapping
from pathlib import Path
from typing import Any

import httpx2 as httpx
import pytest

from prooftrail.api.app import MAX_UPLOADS, create_app
from prooftrail.api.server import uvicorn_config
from prooftrail.api.upload import MIB, OVERHEAD_LIMIT
from tests.integration.api_support import (
    API,
    MULTIPART_TYPE,
    Api,
    error_of,
    file_part,
    free_port,
    live_server,
    multipart,
    run_concurrently,
    start_api,
)
from tests.integration.blocking_plugin import GATE_ENV, release, started_count
from tests.integration.core_support import BLOCKING, GUIDE, wait_until

HEADER = b"event_id,timestamp,source,asset_id,event_type,severity,actor\n"
ROW = b"E1,2026-01-01T10:00:00Z,auth,LAB-01,login_failed,2,u1\n"


def csv_of_size(size: int) -> bytes:
    """A valid CSV of exactly ``size`` bytes (the last row's actor is padded)."""
    body = HEADER + ROW
    assert size >= len(body)
    return body[:-2] + b"1" * (size - len(body)) + b"1\n"


@pytest.fixture
def api(tmp_path: Path) -> Iterator[Api]:
    application, client = start_api(tmp_path, max_upload_mb=1)
    try:
        yield client
    finally:
        application.shutdown()


def post_raw(api: Api, body: Any, content_type: str = MULTIPART_TYPE, **headers: str) -> Any:
    return api.client.post(
        f"{API}/analyses", content=body, headers={"Content-Type": content_type, **headers}
    )


# --- T-27 and the byte limit -------------------------------------------------------------


def test_exact_limit_is_accepted_one_byte_more_is_refused(api: Api) -> None:
    exact = api.upload("exact.csv", csv_of_size(MIB))
    assert exact.status_code == 202
    assert api.wait_finished(exact.json()["job_id"])["source_file"]["size_bytes"] == MIB
    over = api.upload("over.csv", csv_of_size(MIB + 1))
    assert error_of(over) == (413, "FILE_TOO_LARGE")
    assert "1 MB" in over.json()["error"]["message"]
    assert api.leftovers() == []


def test_t27_default_limit_and_unsupported_extension(tmp_path: Path) -> None:
    application, api = start_api(tmp_path)  # max_upload_mb = 10 as in config.toml
    try:
        response = api.upload("big.csv", csv_of_size(10 * MIB + 1))
        assert error_of(response) == (413, "FILE_TOO_LARGE")
        for name in ("a.txt", "a.csv.exe", "noext", ".csv.", "a.xml"):
            assert error_of(api.upload(name, HEADER + ROW)) == (415, "UNSUPPORTED_FORMAT"), name
        assert api.upload("UPPER.CSV", HEADER + ROW).status_code == 202
        assert api.leftovers() == [] or all(n.startswith("upload-") for n in api.leftovers())
    finally:
        application.shutdown()


def test_no_content_length_chunked_body_is_cut_at_the_limit(api: Api) -> None:
    sent = 0

    def chunks() -> Iterator[bytes]:
        nonlocal sent
        yield f"--PtBoundary7\r\n{file_part()}\r\n\r\n".encode() + HEADER
        for _ in range(64):  # 4 MiB offered in 64 KiB pieces
            sent += 1
            yield b"x" * 65536
        yield b"\r\n--PtBoundary7--\r\n"

    response = post_raw(api, chunks())
    assert error_of(response) == (413, "FILE_TOO_LARGE")
    assert api.leftovers() == []


def test_declared_length_above_the_limit_is_refused_early(api: Api) -> None:
    body = multipart([(file_part(), csv_of_size(MIB + OVERHEAD_LIMIT + 10))])
    declared_big = post_raw(api, body)  # httpx sends the true length, above limit + 64 KiB
    assert error_of(declared_big) == (413, "FILE_TOO_LARGE")  # refused before reading
    assert api.leftovers() == []


def test_overhead_above_64_kib_is_refused(api: Api) -> None:
    big_field = 'Content-Disposition: form-data; name="file"; filename="a.csv"\r\nX-Pad: '
    body = multipart([(big_field + "p" * 70000, HEADER + ROW)])
    assert error_of(post_raw(api, body))[0] in (413, 422)
    preamble = b"z" * (OVERHEAD_LIMIT + 10) + b"\r\n" + multipart([(file_part(), HEADER + ROW)])
    assert error_of(post_raw(api, preamble)) == (413, "FILE_TOO_LARGE")
    assert api.leftovers() == []


def test_upload_never_touches_the_system_temp_dir(
    api: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    system = tmp_path / "system-tmp"
    system.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(system))
    response = api.upload("spool.csv", csv_of_size(MIB - 100))  # above Starlette's 1 MB spool
    assert response.status_code == 202
    api.wait_finished(response.json()["job_id"])
    assert list(system.iterdir()) == []


# --- multipart rules ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "parts",
    [
        pytest.param([], id="no-parts"),
        pytest.param([('Content-Disposition: form-data; name="other"', b"x")], id="other-field"),
        pytest.param([(file_part(), HEADER), (file_part("b.csv"), HEADER)], id="two-files"),
        pytest.param(
            [(file_part(), HEADER), ('Content-Disposition: form-data; name="note"', b"x")],
            id="file-then-field",
        ),
        pytest.param(
            [('Content-Disposition: form-data; name="note"', b"x"), (file_part(), HEADER)],
            id="field-then-file",
        ),
        pytest.param([('Content-Disposition: form-data; name="file"', HEADER)], id="no-filename"),
        pytest.param(
            [('Content-Disposition: attachment; name="file"; filename="a.csv"', HEADER)],
            id="not-form-data",
        ),
        pytest.param([("Content-Type: text/csv", HEADER)], id="no-disposition"),
    ],
)
def test_exactly_one_file_part(api: Api, parts: list[tuple[str, bytes]]) -> None:
    assert error_of(post_raw(api, multipart(parts))) == (422, "VALIDATION_ERROR")
    assert api.leftovers() == []


@pytest.mark.parametrize(
    ("body", "content_type", "expected"),
    [
        (b'{"a": 1}', "application/json", (415, "UNSUPPORTED_MEDIA_TYPE")),
        (b"a=1", "application/x-www-form-urlencoded", (415, "UNSUPPORTED_MEDIA_TYPE")),
        (HEADER, "text/csv", (415, "UNSUPPORTED_MEDIA_TYPE")),
        (b"x", "multipart/form-data", (422, "VALIDATION_ERROR")),  # no boundary
        (b"garbage without any boundary", MULTIPART_TYPE, (422, "VALIDATION_ERROR")),
        (b"--PtBoundary7\r\nbroken", MULTIPART_TYPE, (422, "VALIDATION_ERROR")),
        (b"", MULTIPART_TYPE, (422, "VALIDATION_ERROR")),
    ],
)
def test_media_type_and_broken_multipart(
    api: Api, body: bytes, content_type: str, expected: tuple[int, str]
) -> None:
    assert error_of(post_raw(api, body, content_type)) == expected
    assert api.leftovers() == []


def test_truncated_body_after_file_data(api: Api) -> None:
    body = multipart([(file_part(), HEADER + ROW)])
    assert error_of(post_raw(api, body[:-30])) == (422, "VALIDATION_ERROR")
    assert api.leftovers() == []


# --- client disconnect, concurrent uploads (raw ASGI) ------------------------------------


def asgi_request(body_chunks: list[bytes], hang: asyncio.Event | None = None) -> dict[str, Any]:
    return {"chunks": body_chunks, "hang": hang}


async def call(app: Any, chunks: list[bytes], hang: asyncio.Event | None = None,
               disconnect: bool = False) -> list[dict[str, Any]]:  # fmt: skip
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": f"{API}/analyses",
        "raw_path": f"{API}/analyses".encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(b"host", b"127.0.0.1:8000"), (b"content-type", MULTIPART_TYPE.encode())],
        "client": ("127.0.0.1", 5000),
        "server": ("127.0.0.1", 8000),
        "state": {},
    }
    queue = list(chunks)
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        if queue:
            return {"type": "http.request", "body": queue.pop(0), "more_body": True}
        if hang is not None:
            await hang.wait()
        if disconnect:
            return {"type": "http.disconnect"}
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    await app(scope, receive, send)
    return sent


def status_of(sent: list[dict[str, Any]]) -> int:
    return int(next(m["status"] for m in sent if m["type"] == "http.response.start"))


def test_disconnect_mid_upload_leaves_nothing(api: Api) -> None:
    app = create_app(api.application)
    head = f"--PtBoundary7\r\n{file_part()}\r\n\r\n".encode() + HEADER + b"x" * 1000
    asyncio.run(call(app, [head, b"y" * 5000], disconnect=True))
    assert api.leftovers() == []
    assert api.client.get(f"{API}/analyses").json()["jobs"] == []


def test_third_concurrent_upload_is_refused(api: Api) -> None:
    app = create_app(api.application)
    head = f"--PtBoundary7\r\n{file_part()}\r\n\r\n".encode() + HEADER

    async def scenario() -> tuple[int, int]:
        hang = asyncio.Event()
        waiting = [
            asyncio.create_task(call(app, [head], hang, disconnect=True))
            for _ in range(MAX_UPLOADS)
        ]
        await asyncio.sleep(0.05)
        third = await call(app, [head + ROW + b"\r\n--PtBoundary7--\r\n"])
        health = await call_get(app, f"{API}/health")
        hang.set()
        await asyncio.gather(*waiting)
        return status_of(third), status_of(health)

    third, health = asyncio.run(scenario())
    assert (third, health) == (503, 200)
    assert api.leftovers() == []


async def call_get(app: Any, path: str) -> list[dict[str, Any]]:
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(b"host", b"127.0.0.1:8000")],
        "client": ("127.0.0.1", 5000),
        "server": ("127.0.0.1", 8000),
        "state": {},
    }
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    await app(scope, receive, send)
    return sent


# --- queue full ------------------------------------------------------------------------------


def test_queue_full_is_503_and_deletes_the_upload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate = tmp_path / "gate"
    gate.mkdir()
    monkeypatch.setenv(GATE_ENV, str(gate))
    application, api = start_api(tmp_path, (BLOCKING,), max_queued_jobs=1)
    try:
        assert api.upload("a.csv", GUIDE.read_bytes()).status_code == 202
        wait_until(lambda: started_count(gate) == 1, what="first job running")
        assert api.upload("b.csv", GUIDE.read_bytes()).status_code == 202  # waits in the queue
        before = api.leftovers()
        full = api.upload("c.csv", GUIDE.read_bytes())
        assert error_of(full) == (503, "QUEUE_FULL")
        # the running and the queued job's files; the refused upload is gone
        assert api.leftovers() == before and len(before) == 2
    finally:
        release(gate)
        application.shutdown()


def test_shutting_down_is_503(api: Api) -> None:
    api.application.service.shutdown()
    assert error_of(api.upload("a.csv", GUIDE.read_bytes())) == (503, "SHUTTING_DOWN")
    assert api.leftovers() == []


# --- Host and Origin -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "host",
    ["evil.com", "127.0.0.2", "localhost.evil.com", "[::1]:8000", "127.0.0.1:99999", "",
     "127.0.0.1:8000:1", "LOCALHOST:8000 "],
)  # fmt: skip
def test_foreign_host_is_refused(api: Api, host: str) -> None:
    response = api.client.get(f"{API}/health", headers={"Host": host})
    assert error_of(response) == (400, "INVALID_HOST")
    assert response.headers["x-content-type-options"] == "nosniff"


def test_two_host_headers_are_refused(api: Api) -> None:
    app = create_app(api.application)

    async def two_hosts() -> int:
        sent: list[dict[str, Any]] = []
        scope = {
            "type": "http", "method": "GET", "path": f"{API}/health", "raw_path": b"",
            "query_string": b"", "root_path": "", "scheme": "http", "http_version": "1.1",
            "asgi": {"version": "3.0"}, "client": None, "server": None, "state": {},
            "headers": [(b"host", b"127.0.0.1"), (b"host", b"evil.com")],
        }  # fmt: skip

        async def receive() -> dict[str, Any]:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message: MutableMapping[str, Any]) -> None:
            sent.append(dict(message))

        await app(scope, receive, send)
        return status_of(sent)

    assert asyncio.run(two_hosts()) == 400


@pytest.mark.parametrize(
    ("host", "origin", "allowed"),
    [
        ("127.0.0.1:8000", "http://127.0.0.1:8000", True),
        ("localhost:8000", "HTTP://LocalHost:8000", True),
        ("LOCALHOST:8000", "http://localhost:8000", True),
        ("127.0.0.1", "http://127.0.0.1:80", True),
        ("127.0.0.1:80", "http://127.0.0.1", True),
        ("127.0.0.1:8000", "null", False),
        ("127.0.0.1:8000", "https://127.0.0.1:8000", False),
        ("127.0.0.1:8000", "http://127.0.0.1:8001", False),
        ("127.0.0.1:8000", "http://localhost:8000", False),
        ("127.0.0.1:8000", "http://evil.com", False),
        ("127.0.0.1:8000", "http://127.0.0.1:8000/", False),
        ("127.0.0.1:8000", "file://", False),
        ("127.0.0.1", "http://127.0.0.1:8000", False),
    ],
)
def test_origin_must_be_the_request_origin(api: Api, host: str, origin: str, allowed: bool) -> None:
    response = api.client.get(f"{API}/health", headers={"Host": host, "Origin": origin})
    if allowed:
        assert response.status_code == 200
    else:
        assert error_of(response) == (403, "FORBIDDEN_ORIGIN")


def test_cross_origin_upload_is_refused_before_reading(api: Api) -> None:
    response = api.client.post(
        f"{API}/analyses",
        files={"file": ("a.csv", HEADER + ROW)},
        headers={"Origin": "http://evil.com"},
    )
    assert error_of(response) == (403, "FORBIDDEN_ORIGIN")
    assert api.client.get(f"{API}/analyses").json()["jobs"] == []


def test_two_origin_headers_are_refused(api: Api) -> None:
    headers = [("Host", "127.0.0.1:8000"), ("Origin", "http://127.0.0.1:8000")] * 1 + [
        ("Origin", "http://127.0.0.1:8000")
    ]
    response = api.client.get(f"{API}/health", headers=httpx.Headers(headers))
    assert error_of(response) == (403, "FORBIDDEN_ORIGIN")


# --- live uvicorn: gates, headers, logging --------------------------------------------------


@pytest.fixture
def live(tmp_path: Path) -> Iterator[tuple[Api, str]]:
    application, api = start_api(tmp_path, port=free_port())
    try:
        with live_server(application) as url:
            yield api, url
    finally:
        application.shutdown()


def test_uvicorn_settings(live: tuple[Api, str]) -> None:
    config = uvicorn_config(live[0].application)
    assert (config.proxy_headers, config.server_header, config.access_log) == (False, False, False)
    assert config.log_config is None and config.workers == 1


def raw_exchange(url: str, head: bytes, body: bytes, close_early: bool = False) -> bytes:
    """Send in 64 KiB pieces and stop as soon as the server answers (it stops reading after a
    refusal; writing on would only end in a reset)."""
    host, port = url.removeprefix("http://").split(":")
    with socket.create_connection((host, int(port)), timeout=10) as sock:
        sock.sendall(head)
        data = memoryview(body)
        while data:
            readable, _, _ = select.select([sock], [], [], 0)
            if readable:
                break
            try:
                sock.sendall(data[:65536])
            except BrokenPipeError, ConnectionResetError:
                break
            data = data[65536:]
        if close_early:
            return b""
        answer = b""
        with contextlib.suppress(ConnectionResetError, TimeoutError):
            while b"\r\n\r\n" not in answer or not answer.rstrip().endswith(b"}"):
                chunk = sock.recv(65536)
                if not chunk:
                    break
                answer += chunk
        return answer


def test_wrong_content_length_on_a_real_server(live: tuple[Api, str]) -> None:
    api, url = live
    body = multipart([(file_part(), csv_of_size(2 * MIB))])

    def head(length: int) -> bytes:
        return (
            f"POST {API}/analyses HTTP/1.1\r\nHost: 127.0.0.1\r\n"
            f"Content-Type: {MULTIPART_TYPE}\r\nContent-Length: {length}\r\n\r\n"
        ).encode()

    # Declares 1000 bytes, sends 2 MiB: only 1000 are read, the multipart is incomplete.
    short = raw_exchange(url, head(1000), body)
    assert short.startswith(b"HTTP/1.1 422 ") and b"VALIDATION_ERROR" in short
    # Declares 900 KiB, sends 10 KiB and hangs up: nothing stays on disk.
    raw_exchange(url, head(900 * 1024), body[: 10 * 1024], close_early=True)
    wait_until(lambda: api.leftovers() == [], 5, "partial upload deleted")
    # Over the limit with no Content-Length at all (chunked).
    chunked = (
        f"POST {API}/analyses HTTP/1.1\r\nHost: 127.0.0.1\r\n"
        f"Content-Type: {MULTIPART_TYPE}\r\nTransfer-Encoding: chunked\r\n\r\n"
    ).encode()
    piece = multipart([(file_part(), csv_of_size(12 * MIB))])  # limit here: 10 MiB
    encoded = f"{len(piece):x}\r\n".encode() + piece + b"\r\n0\r\n\r\n"
    answer = raw_exchange(url, chunked, encoded)
    assert answer.startswith(b"HTTP/1.1 413 ") and b"FILE_TOO_LARGE" in answer
    assert api.leftovers() == []
    assert api.client.get(f"{API}/analyses").json()["jobs"] == []


def test_report_and_precheck_run_one_at_a_time_and_health_answers(
    live: tuple[Api, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    api, url = live
    service = api.application.service
    job_id = api.upload("g.csv", GUIDE.read_bytes()).json()["job_id"]
    api.wait_finished(job_id)
    release_work = threading.Event()
    active = {"report": 0, "precheck": 0}
    peak = {"report": 0, "precheck": 0}
    lock = threading.Lock()
    real_report, real_create = service.report, service.create_job

    def tracked(kind: str, real: Any) -> Any:
        def run(*args: Any) -> Any:
            with lock:
                active[kind] += 1
                peak[kind] = max(peak[kind], active[kind])
            try:
                release_work.wait(20)
                return real(*args)
            finally:
                with lock:
                    active[kind] -= 1

        return run

    monkeypatch.setattr(service, "report", tracked("report", real_report))
    monkeypatch.setattr(service, "findings", tracked("report", service.findings))
    browse = service.browse  # K-138: the preview builds the full report under the same gate
    monkeypatch.setattr(browse, "report_preview", tracked("report", browse.report_preview))
    monkeypatch.setattr(service, "create_job", tracked("precheck", real_create))
    with httpx.Client(base_url=url, timeout=30) as client:
        calls = [
            lambda: client.get(f"{API}/analyses/{job_id}/report?format=json"),
            lambda: client.get(f"{API}/analyses/{job_id}/report?format=csv"),
            lambda: client.get(f"{API}/analyses/{job_id}/findings"),
            lambda: client.get(f"{API}/analyses/{job_id}/report-preview"),
            lambda: client.post(f"{API}/analyses", files={"file": ("a.csv", HEADER + ROW)}),
            lambda: client.post(f"{API}/analyses", files={"file": ("b.csv", HEADER + ROW)}),
        ]
        results: list[Any] = []
        worker = threading.Thread(target=lambda: results.extend(run_concurrently(calls)))
        worker.start()
        wait_until(lambda: active["report"] == 1 and active["precheck"] == 1, 10, "both gates")
        time.sleep(0.2)
        started = time.monotonic()
        health = client.get(f"{API}/health")
        assert health.status_code == 200 and time.monotonic() - started < 2
        release_work.set()
        worker.join(60)
    assert peak == {"report": 1, "precheck": 1}
    assert [r.status_code for r in results] == [200, 200, 200, 200, 202, 202]


def test_live_headers_and_logging_of_an_unexpected_error(
    live: tuple[Api, str], monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    api, url = live

    def broken(*args: Any) -> None:
        raise ValueError("SECRET-ROW actor=u1 /home/kali/x.csv")

    monkeypatch.setattr(api.application.service, "list_page", broken)
    with caplog.at_level(logging.DEBUG), httpx.Client(base_url=url) as client:
        ok = client.get(f"{API}/health", headers={"X-Forwarded-For": "10.0.0.1"})
        assert "server" not in ok.headers
        response = client.get(f"{API}/analyses")
    assert error_of(response) == (500, "INTERNAL_ERROR")
    assert "SECRET" not in response.text
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "request_failed error_class=ValueError" in text
    assert "SECRET" not in text and "Exception in ASGI application" not in text
    assert all(r.exc_info is None for r in caplog.records)
