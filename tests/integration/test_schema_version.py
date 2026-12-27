"""T-54, K-118: the schema version in PRAGMA user_version; another version is refused untouched."""

import hashlib
import sqlite3
from pathlib import Path

import pytest

from prooftrail.core.errors import StartupError
from prooftrail.core.startup import (
    EXIT_STARTUP_ERROR,
    LOCK_NAME,
    StartupLock,
    start_application,
    start_or_exit,
)
from prooftrail.persistence import (
    SCHEMA_VERSION,
    Database,
    SchemaVersionError,
    check_schema_version,
)
from tests.integration.core_support import config_text, settings_for


def user_version(path: Path) -> int:
    connection = sqlite3.connect(f"{path.absolute().as_uri()}?mode=ro", uri=True)
    try:
        return int(connection.execute("PRAGMA user_version").fetchone()[0])
    finally:
        connection.close()


def set_user_version(path: Path, version: int) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.execute(f"PRAGMA user_version = {version}")
        connection.commit()
    finally:
        connection.close()


def digest(folder: Path) -> dict[str, str]:
    """Every file in the folder and its content: nothing may change."""
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir())
        if p.is_file()
    }  # fmt: skip


def old_database(path: Path, version: int) -> str:
    """A database with tables, one running job, then the given user_version."""
    path.parent.mkdir(parents=True, exist_ok=True)
    db = Database(path)
    db.create_schema()
    job_id = db.create_job()
    db.start_job(job_id, "rules", "1.0.0", "c" * 64)
    db.close()
    set_user_version(path, version)
    return job_id


def job_status(path: Path, job_id: str) -> str:
    connection = sqlite3.connect(f"{path.absolute().as_uri()}?mode=ro", uri=True)
    try:
        query = "SELECT status FROM analysis_job WHERE job_id = ?"
        return str(connection.execute(query, (job_id,)).fetchone()[0])
    finally:
        connection.close()


def test_new_file_gets_the_schema_version(tmp_path: Path) -> None:
    path = tmp_path / "new.db"
    db = Database(path)
    db.create_schema()
    db.close()
    assert user_version(path) == SCHEMA_VERSION == 2  # 2: K-123 (event_id + content_hash)


def test_empty_file_is_set_up_normally(tmp_path: Path) -> None:
    path = tmp_path / "empty.db"
    path.write_bytes(b"")
    db = Database(path)
    db.create_schema()
    db.create_job()
    db.close()
    assert user_version(path) == SCHEMA_VERSION


def test_current_version_opens_again(tmp_path: Path) -> None:
    path = tmp_path / "x.db"
    job_id = old_database(path, SCHEMA_VERSION)
    db = Database(path)
    db.create_schema()
    assert db.get_job(job_id).status.value == "running"
    db.close()


@pytest.mark.parametrize("version", [0, 1, SCHEMA_VERSION + 1])  # 1: before K-123
def test_other_version_is_refused_without_touching_the_file(tmp_path: Path, version: int) -> None:
    path = tmp_path / "data" / "prooftrail.db"
    old_database(path, version)
    before = digest(path.parent)
    with pytest.raises(SchemaVersionError) as excinfo:
        Database(path).create_schema()
    assert excinfo.value.found == version and excinfo.value.path == path
    with pytest.raises(SchemaVersionError):
        check_schema_version(path)
    assert digest(path.parent) == before  # no WAL, no -shm, no change


def crashed_copy(tmp_path: Path, version: int) -> Path:
    """Database and WAL copied while a connection is open: everything is still in the WAL."""
    live = tmp_path / "live" / "prooftrail.db"
    live.parent.mkdir(parents=True)
    connection = sqlite3.connect(live)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA wal_autocheckpoint=0")
    connection.execute("CREATE TABLE analysis_job (job_id TEXT, status TEXT)")
    connection.execute("INSERT INTO analysis_job VALUES ('j1', 'running')")
    connection.execute(f"PRAGMA user_version = {version}")
    connection.commit()
    copy = tmp_path / "copy" / "prooftrail.db"
    copy.parent.mkdir(parents=True)
    for suffix in ("", "-wal"):
        source = live.with_name(live.name + suffix)
        copy.with_name(copy.name + suffix).write_bytes(source.read_bytes())
    connection.close()
    assert copy.with_name("prooftrail.db-wal").stat().st_size > 0
    return copy


def test_after_a_crash_the_version_in_the_wal_is_read(tmp_path: Path) -> None:
    current = crashed_copy(tmp_path / "a", SCHEMA_VERSION)
    check_schema_version(current)  # accepted: the version is read through the WAL
    old = crashed_copy(tmp_path / "b", 0)  # tables only in the WAL, version 0
    files = {s: old.with_name(old.name + s).read_bytes() for s in ("", "-wal")}
    with pytest.raises(SchemaVersionError):
        check_schema_version(old)
    assert {s: old.with_name(old.name + s).read_bytes() for s in ("", "-wal")} == files


def test_startup_stops_with_a_clear_message_and_touches_nothing(tmp_path: Path) -> None:
    data = tmp_path / "data"
    path = data / "prooftrail.db"
    job_id = old_database(path, 0)  # tables, version 0: made before K-118
    (data / "tmp").mkdir()
    (data / "tmp" / "upload-left.tmp").write_text("x", encoding="utf-8")
    before = digest(data)
    with pytest.raises(StartupError) as excinfo:
        start_application(settings_for(path))
    message = str(excinfo.value)
    assert str(path.absolute()) in message
    assert "şema sürümü yazılmamış" in message and f"beklenen {SCHEMA_VERSION}" in message
    assert "taşıyın ya da silin" in message and "yeniden başlatın" in message
    assert "Dosyaya dokunulmadı" in message
    # K-123 (proje sahibinin isteği): how to set the file aside, and the Docker volume
    assert f'mv "{path.absolute()}"' in message and "eski-veritabani" in message
    assert "Docker" in message and "-v prooftrail-data-yeni:/data" in message
    assert "silmez ve değiştirmez" in message
    after = digest(data)
    assert {k: v for k, v in after.items() if k != LOCK_NAME} == before  # file not deleted
    assert job_status(path, job_id) == "running"  # no recovery ran
    assert (data / "tmp" / "upload-left.tmp").exists()  # no clean-up ran
    StartupLock.acquire(data / LOCK_NAME).release()  # the lock was released


def test_start_or_exit_gives_exit_code_2_for_an_old_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "data" / "prooftrail.db"
    old_database(path, SCHEMA_VERSION + 1)
    config = tmp_path / "config.toml"
    config.write_text(config_text(path), encoding="utf-8")
    with pytest.raises(SystemExit) as excinfo:
        start_or_exit(config)
    assert excinfo.value.code == EXIT_STARTUP_ERROR == 2
    err = capsys.readouterr().err
    assert str(path.absolute()) in err and f"şema sürümü {SCHEMA_VERSION + 1}" in err
    assert path.exists()


def test_a_file_that_is_not_a_database_is_a_database_error(tmp_path: Path) -> None:
    data = tmp_path / "data"
    data.mkdir()
    (data / "prooftrail.db").write_bytes(b"not a database at all, just some bytes" * 10)
    with pytest.raises(StartupError, match="Veritabanı açılamadı"):
        start_application(settings_for(data / "prooftrail.db"))
    assert (data / "prooftrail.db").read_bytes().startswith(b"not a database")
