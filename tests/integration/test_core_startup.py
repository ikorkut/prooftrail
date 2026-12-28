"""Startup order and refusals that need no second process (K-53, K-62, K-106).
The lock and crash behaviour between processes is in test_core_process.py."""

import logging
from pathlib import Path

import pytest

from prooftrail.config import load_config, parse_config
from prooftrail.core.errors import ShuttingDownError, StartupError
from prooftrail.core.startup import (
    EXIT_STARTUP_ERROR,
    LOCK_NAME,
    StartupLock,
    start_application,
    start_or_exit,
)
from prooftrail.persistence import Database
from tests.integration.core_support import REAL_PLUGINS, config_text, settings_for
from tests.support import ROOT


def test_startup_order_recovers_jobs_and_cleans_tmp(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="prooftrail")
    data = tmp_path / "data"
    data.mkdir()
    db = Database(data / "prooftrail.db")
    db.create_schema()
    queued = db.create_job()
    db.close()
    (data / "tmp").mkdir()
    (data / "tmp" / "upload-old.tmp").write_text("x", encoding="utf-8")

    app = start_application(settings_for(data / "prooftrail.db"))
    try:
        assert app.db.get_job(queued).error_code == "INTERRUPTED"
        assert not (data / "tmp" / "upload-old.tmp").exists()
        assert (data / LOCK_NAME).exists()
    finally:
        app.shutdown()
    messages = [r.getMessage() for r in caplog.records]
    assert f"job_interrupted_at_startup job_id={queued}" in messages
    assert "startup_finished temp_files_removed=1" in messages


def test_shutdown_releases_the_lock_and_refuses_new_jobs(tmp_path: Path) -> None:
    app = start_application(settings_for(tmp_path / "data" / "prooftrail.db"))
    app.shutdown()
    app.shutdown()  # a second call changes nothing
    StartupLock.acquire(tmp_path / "data" / LOCK_NAME).release()  # free again
    with pytest.raises(ShuttingDownError):
        app.service.check_accepting()


@pytest.mark.parametrize("kind", ["symlink", "file"])
def test_bad_temp_folder_stops_startup_before_the_database(tmp_path: Path, kind: str) -> None:
    data = tmp_path / "data"
    data.mkdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "upload-x.tmp").write_text("not ours", encoding="utf-8")
    if kind == "symlink":
        (data / "tmp").symlink_to(elsewhere, target_is_directory=True)
    else:
        (data / "tmp").write_text("a file", encoding="utf-8")
    with pytest.raises(StartupError, match="Geçici klasör"):
        start_application(settings_for(data / "prooftrail.db"))
    assert not (data / "prooftrail.db").exists()  # checked before the database is touched
    assert (elsewhere / "upload-x.tmp").exists()
    StartupLock.acquire(data / LOCK_NAME).release()  # the lock was released


def test_plugin_error_stops_startup_before_anything_on_disk(tmp_path: Path) -> None:
    data = tmp_path / "data"
    settings = settings_for(data / "prooftrail.db", (*REAL_PLUGINS, "no.such.module:Plugin"))
    with pytest.raises(StartupError, match=r"no\.such\.module"):
        start_application(settings)
    assert not data.exists()


def test_start_or_exit_gives_a_message_and_exit_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "config.toml"
    config.write_text(
        config_text(tmp_path / "data" / "prooftrail.db").replace("port = 8000", "port = 0"),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit) as excinfo:
        start_or_exit(config)
    assert excinfo.value.code == EXIT_STARTUP_ERROR
    assert "server.port" in capsys.readouterr().err
    assert not (tmp_path / "data").exists()


def test_config_text_helper_matches_repository_config(tmp_path: Path) -> None:
    """The helper changes only the database path, the queue limit and the plugin list."""
    settings = parse_config(config_text(tmp_path / "x.db"))
    assert settings.database.path == tmp_path / "x.db"
    assert settings.plugins.enabled == REAL_PLUGINS
    # REAL_PLUGINS is the repository's own list, so integration tests run every plugin.
    assert load_config(ROOT / "config.toml").plugins.enabled == REAL_PLUGINS
