"""The real server: ``python -m prooftrail`` as a separate process (T-16; K-101, K-106, K-119).

Upload, status, findings and report over HTTP; SIGTERM -> graceful shutdown with exit code 0;
a second copy exits with code 3; the jobs a shutdown cuts off end as INTERRUPTED.
"""

import csv
import io
import os
import signal
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import httpx2 as httpx
import pytest

from prooftrail.core.startup import EXIT_LOCKED, LOCK_NAME, StartupLock
from prooftrail.persistence import Database
from tests.integration.api_support import API, free_port
from tests.integration.blocking_plugin import GATE_ENV, release, started_count
from tests.integration.core_support import BLOCKING, GUIDE, REAL_PLUGINS, config_text, wait_until
from tests.support import ROOT

TIMEOUT = 60.0


class Server:
    def __init__(self, root: Path, plugins: tuple[str, ...] = REAL_PLUGINS) -> None:
        self.data = root / "data"
        self.db = self.data / "prooftrail.db"
        self.gate = root / "gate"
        self.gate.mkdir(exist_ok=True)
        self.port = free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.config = root / "config.toml"
        self.config.write_text(config_text(self.db, plugins, port=self.port), encoding="utf-8")
        self.procs: list[subprocess.Popen[str]] = []

    def start(self) -> subprocess.Popen[str]:
        proc = subprocess.Popen(
            [sys.executable, "-m", "prooftrail", "--config", str(self.config)],
            cwd=ROOT,
            env={**os.environ, GATE_ENV: str(self.gate)},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.procs.append(proc)
        return proc

    def wait_ready(self, proc: subprocess.Popen[str]) -> None:
        def answers() -> bool:
            assert proc.poll() is None, proc.communicate()
            try:
                return httpx.get(f"{self.url}{API}/health", timeout=1).status_code == 200
            except httpx.TransportError:
                return False

        wait_until(answers, TIMEOUT, "server")

    def stop(self, proc: subprocess.Popen[str]) -> tuple[int, str]:
        proc.send_signal(signal.SIGTERM)
        _, err = proc.communicate(timeout=TIMEOUT)
        return proc.returncode, err


@pytest.fixture
def server(tmp_path: Path) -> Iterator[Server]:
    srv = Server(tmp_path, (*REAL_PLUGINS, BLOCKING))
    yield srv
    release(srv.gate)
    for proc in srv.procs:
        if proc.poll() is None:
            proc.kill()
            proc.communicate()


def test_t16_end_to_end_with_a_real_server(server: Server) -> None:
    release(server.gate)  # the blocking plugin lets every job pass
    proc = server.start()
    server.wait_ready(proc)
    with httpx.Client(base_url=server.url, timeout=30) as client:
        created = client.post(
            f"{API}/analyses", files={"file": ("guide_7rows.csv", GUIDE.read_bytes())}
        )
        assert created.status_code == 202
        job_id = created.json()["job_id"]

        def completed() -> bool:
            status: str = client.get(f"{API}/analyses/{job_id}").json()["status"]
            return status == "completed"

        wait_until(completed, TIMEOUT, "job")
        status = client.get(f"{API}/analyses/{job_id}").json()
        assert status["counters"]["data_rows"] == 7
        findings = client.get(f"{API}/analyses/{job_id}/findings").json()
        report = client.get(f"{API}/analyses/{job_id}/report?format=json").json()
        assert findings["incidents"] == report["verification"]["incidents"]
        summary = client.get(f"{API}/analyses/{job_id}/report?format=csv&table=summary")
        rows = {r["key"]: r["value"] for r in csv.DictReader(io.StringIO(summary.text[1:]))}
        assert rows["data_rows"] == "7" and rows["incident_count"] == str(
            report["executive_summary"]["incident_count"]
        )
        assert "server" not in summary.headers
        assert summary.headers["x-content-type-options"] == "nosniff"
    code, err = server.stop(proc)
    assert code == 0, err
    assert "server_stopped" in err and "Traceback" not in err
    StartupLock.acquire(server.data / LOCK_NAME).release()  # the lock was released
    assert list((server.data / "tmp").iterdir()) == []


def test_second_copy_exits_with_code_3(server: Server) -> None:
    first = server.start()
    server.wait_ready(first)
    second = server.start()
    _, err = second.communicate(timeout=TIMEOUT)
    assert second.returncode == EXIT_LOCKED and "başka bir ProofTrail kopyası" in err
    assert httpx.get(f"{server.url}{API}/health").status_code == 200  # the first still serves
    assert server.stop(first)[0] == 0


def test_graceful_shutdown_interrupts_running_and_queued_jobs(server: Server) -> None:
    proc = server.start()
    server.wait_ready(proc)
    with httpx.Client(base_url=server.url, timeout=30) as client:
        ids = [
            client.post(f"{API}/analyses", files={"file": ("g.csv", GUIDE.read_bytes())}).json()[
                "job_id"
            ]
            for _ in range(2)
        ]
    wait_until(lambda: started_count(server.gate) == 1, TIMEOUT, "first job in the plugin")
    proc.send_signal(signal.SIGTERM)
    wait_until(lambda: _status(server, ids[1]) == "failed", TIMEOUT, "queued job interrupted")
    release(server.gate)  # the running job reaches its next step and closes itself (K-101)
    _, err = proc.communicate(timeout=TIMEOUT)
    assert proc.returncode == 0, err
    db = Database(server.db)
    try:
        for job_id in ids:
            record = db.get_job(job_id)
            assert (record.status.value, record.error_code) == ("failed", "INTERRUPTED")
    finally:
        db.close()
    assert list((server.data / "tmp").iterdir()) == []
    StartupLock.acquire(server.data / LOCK_NAME).release()


def _status(server: Server, job_id: str) -> str:
    db = Database(server.db)
    try:
        return db.get_job(job_id).status.value
    finally:
        db.close()
