"""Helpers for the API tests: an application per test, a live uvicorn server, multipart bodies."""

import socket
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import uvicorn
from starlette.testclient import TestClient

from prooftrail.api.app import create_app
from prooftrail.api.server import uvicorn_config
from prooftrail.core.startup import Application, start_application
from tests.integration.core_support import REAL_PLUGINS, settings_for, wait_until

BASE = "http://127.0.0.1"
API = "/api/v1"
BOUNDARY = "PtBoundary7"


@dataclass
class Api:
    application: Application
    client: TestClient

    @property
    def temp_dir(self) -> Path:
        return self.application.temp_dir

    def leftovers(self) -> list[str]:
        return sorted(p.name for p in self.temp_dir.iterdir())

    def upload(self, name: str, data: bytes, **kw: Any) -> Any:
        return self.client.post(f"{API}/analyses", files={"file": (name, data)}, **kw)

    def wait_finished(self, job_id: str, timeout: float = 30.0) -> dict[str, Any]:
        result: dict[str, Any] = {}

        def finished() -> bool:
            result.update(self.client.get(f"{API}/analyses/{job_id}").json())
            return result["status"] in ("completed", "failed")

        wait_until(finished, timeout, f"job {job_id}")
        return result


def start_api(
    folder: Path, plugins: Sequence[str] = REAL_PLUGINS, **settings: Any
) -> tuple[Application, Api]:
    application = start_application(
        settings_for(folder / "data" / "prooftrail.db", plugins, **settings)
    )
    client = TestClient(create_app(application), base_url=BASE, raise_server_exceptions=False)
    return application, Api(application, client)


def error_of(response: Any) -> tuple[int, str]:
    body = response.json()
    assert set(body) == {"error"} and set(body["error"]) == {"code", "message", "job_id"}, body
    return response.status_code, body["error"]["code"]


def multipart(parts: Sequence[tuple[str, bytes]], boundary: str = BOUNDARY) -> bytes:
    """Hand-made body: each part is (header lines, content)."""
    out = b""
    for headers, content in parts:
        out += f"--{boundary}\r\n{headers}\r\n\r\n".encode() + content + b"\r\n"
    return out + f"--{boundary}--\r\n".encode()


def file_part(name: str = "a.csv", field: str = "file") -> str:
    return f'Content-Disposition: form-data; name="{field}"; filename="{name}"'


MULTIPART_TYPE = f"multipart/form-data; boundary={BOUNDARY}"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@contextmanager
def live_server(application: Application) -> Iterator[str]:
    """uvicorn with the real configuration (server.uvicorn_config) in a thread."""
    server = uvicorn.Server(uvicorn_config(application))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline or not thread.is_alive():
            raise AssertionError("uvicorn did not start")
        time.sleep(0.01)
    try:
        yield f"http://127.0.0.1:{application.settings.server.port}"
    finally:
        server.should_exit = True
        thread.join(10)


def run_concurrently(calls: Sequence[Callable[[], Any]]) -> list[Any]:
    results: list[Any] = [None] * len(calls)

    def run(i: int) -> None:
        results[i] = calls[i]()

    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(calls))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    return results
