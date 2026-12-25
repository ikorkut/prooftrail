"""Startup lock, crash and shutdown with real, separate processes (T-15, T-47, T-48; K-15,
K-53, K-62, K-101, K-106). Each application runs in ``core_harness`` via ``subprocess``."""

import gc
import hashlib
import json
import os
import signal
import sqlite3
import subprocess
import sys
import textwrap
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from prooftrail.core.startup import EXIT_LOCKED, LOCK_NAME, StartupLock
from tests.integration.blocking_plugin import GATE_ENV, release, started_count
from tests.integration.core_support import BLOCKING, GUIDE, REAL_PLUGINS, config_text, wait_until
from tests.support import ROOT

TIMEOUT = 60.0


class World:
    """One test's folders: data (database, lock, tmp), gate and config."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.data = root / "data"
        self.db = self.data / "prooftrail.db"
        self.tmp = self.data / "tmp"
        self.gate = root / "gate"
        self.gate.mkdir()
        self.config = root / "config.toml"
        self.config.write_text(config_text(self.db, (*REAL_PLUGINS, BLOCKING)), encoding="utf-8")
        self.processes: list[subprocess.Popen[str]] = []
        self._count = 0

    def start(self, *sources: Path) -> tuple[subprocess.Popen[str], Path]:
        self._count += 1
        ready = self.root / f"ready-{self._count}.json"
        env = {**os.environ, GATE_ENV: str(self.gate)}
        command = [sys.executable, "-m", "tests.integration.core_harness", str(self.config)]
        proc = subprocess.Popen(
            [*command, str(ready), *map(str, sources)],
            cwd=ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.processes.append(proc)
        return proc, ready

    def start_ready(self, *sources: Path) -> tuple[subprocess.Popen[str], list[str]]:
        proc, ready = self.start(*sources)

        def is_ready() -> bool:
            if proc.poll() is not None:
                _, err = proc.communicate()
                raise AssertionError(f"exited with {proc.returncode}: {err}")
            return ready.exists()

        wait_until(is_ready, TIMEOUT, "application ready")
        job_ids: list[str] = json.loads(ready.read_text(encoding="utf-8"))["job_ids"]
        return proc, job_ids

    def statuses(self) -> dict[str, tuple[str, str | None]]:
        """Read-only look at the jobs; never checkpoints or changes the database."""
        with sqlite3.connect(f"file:{self.db}?mode=ro", uri=True) as conn:
            rows = conn.execute("SELECT job_id, status, error_code FROM analysis_job").fetchall()
        return {job_id: (status, code) for job_id, status, code in rows}

    def uploads(self) -> list[str]:
        """Upload files in tmp/ (a folder with a matching name is not one)."""
        return sorted(p.name for p in self.tmp.glob("upload-*.tmp") if not p.is_dir())


def finish(proc: subprocess.Popen[str], sig: int | None = signal.SIGTERM) -> tuple[int, str]:
    if sig is not None:
        proc.send_signal(sig)
    _, err = proc.communicate(timeout=TIMEOUT)
    return proc.returncode, err


def snapshot(world: World) -> dict[str, object]:
    """Bytes of the database files and the temp folder listing."""
    files = {}
    for path in [*sorted(world.data.glob("prooftrail.db*")), world.data / LOCK_NAME]:
        files[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    listing = sorted((p.name, p.stat().st_size) for p in world.tmp.iterdir())
    return {"files": files, "tmp": listing}


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    w = World(tmp_path)
    yield w
    release(w.gate)
    for proc in w.processes:
        if proc.poll() is None:
            proc.kill()
            proc.communicate(timeout=TIMEOUT)


def test_t15_crash_then_startup_recovers_and_cleans_only_tmp(world: World) -> None:
    """T-15: after SIGKILL with one job running and one queued, the next startup marks both
    failed + INTERRUPTED and deletes leftover uploads only in tmp/ (K-15, K-53)."""
    proc, (running, queued) = world.start_ready(GUIDE, GUIDE)
    wait_until(lambda: started_count(world.gate) == 1, TIMEOUT, "first job in the plugin")
    (world.tmp / "upload-stale.tmp").write_text("left over", encoding="utf-8")
    (world.tmp / "notes.txt").write_text("not ours", encoding="utf-8")
    (world.tmp / "upload-folder.tmp").mkdir()
    (world.data / "upload-outside.tmp").write_text("outside tmp", encoding="utf-8")
    (world.root / "keep.txt").write_text("outside data", encoding="utf-8")
    assert len(world.uploads()) == 3  # two job uploads + the stale one
    finish(proc, signal.SIGKILL)
    assert world.statuses() == {running: ("running", None), queued: ("queued", None)}

    second, _ = world.start_ready()
    assert world.statuses() == {
        running: ("failed", "INTERRUPTED"),
        queued: ("failed", "INTERRUPTED"),
    }
    assert world.uploads() == []
    assert (world.tmp / "notes.txt").exists() and (world.tmp / "upload-folder.tmp").is_dir()
    assert (world.data / "upload-outside.tmp").exists() and (world.root / "keep.txt").exists()
    assert finish(second)[0] == 0


def test_t47_second_copy_exits_and_changes_nothing(world: World) -> None:
    """T-47: while one copy runs a job, a second copy on the same database exits with a clear
    message and a non-zero code; database files, jobs and temp files stay as they were."""
    first, (job_id,) = world.start_ready(GUIDE)
    wait_until(lambda: started_count(world.gate) == 1, TIMEOUT, "job in the plugin")
    (world.tmp / "upload-stale.tmp").write_text("would be deleted by a startup", encoding="utf-8")
    before = snapshot(world)
    assert len(world.uploads()) == 2

    second, ready = world.start()
    code, err = finish(second, sig=None)
    assert code == EXIT_LOCKED
    assert "Bu veritabanını başka bir ProofTrail kopyası kullanıyor" in err
    assert str(world.data / LOCK_NAME) in err
    assert not ready.exists()
    assert snapshot(world) == before
    assert world.statuses() == {job_id: ("running", None)}

    release(world.gate)
    wait_until(lambda: world.statuses()[job_id][0] == "completed", TIMEOUT, "job completed")
    assert finish(first)[0] == 0


def test_t48_reopens_after_graceful_shutdown_and_after_sigkill(world: World) -> None:
    """T-48: the application opens again in both cases; the lock file stays (K-62)."""
    lock_file = world.data / LOCK_NAME
    proc, _ = world.start_ready()
    code, err = finish(proc)
    assert code == 0, err
    assert lock_file.exists()

    proc, _ = world.start_ready()
    finish(proc, signal.SIGKILL)
    assert lock_file.exists()

    proc, _ = world.start_ready()
    assert finish(proc)[0] == 0
    assert lock_file.exists()


def test_sigterm_closes_queued_at_once_and_running_after_its_step(world: World) -> None:
    """K-101 in a real process: graceful shutdown with one job running and one queued."""
    proc, (running, queued) = world.start_ready(GUIDE, GUIDE)
    wait_until(lambda: started_count(world.gate) == 1, TIMEOUT, "first job in the plugin")
    proc.send_signal(signal.SIGTERM)
    wait_until(
        lambda: world.statuses()[queued] == ("failed", "INTERRUPTED"), TIMEOUT, "queued closed"
    )
    assert world.statuses()[running] == ("running", None)  # its step is not cut short
    time.sleep(0.2)
    assert proc.poll() is None  # shutdown waits for the worker
    release(world.gate)
    code, err = finish(proc, sig=None)
    assert code == 0, err
    assert world.statuses()[running] == ("failed", "INTERRUPTED")
    assert world.uploads() == []
    assert started_count(world.gate) == 1


def test_lock_survives_garbage_collection(tmp_path: Path) -> None:
    """The lock is held through a raw descriptor: dropping every reference and collecting
    garbage does not release it; another process still cannot take it."""
    path = tmp_path / LOCK_NAME
    lock = StartupLock.acquire(path)
    fd = lock.fd
    assert fd is not None
    del lock
    gc.collect()
    probe = textwrap.dedent(
        """
        import fcntl, os, sys
        fd = os.open(sys.argv[1], os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit(7)
        sys.exit(0)
        """
    )
    held = subprocess.run([sys.executable, "-c", probe, str(path)], timeout=TIMEOUT, check=False)
    assert held.returncode == 7
    os.close(fd)
    free = subprocess.run([sys.executable, "-c", probe, str(path)], timeout=TIMEOUT, check=False)
    assert free.returncode == 0
