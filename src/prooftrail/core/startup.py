"""Startup and shutdown of the application (ARCHITECTURE §9; K-15, K-53, K-62, K-101, K-106).

Order:
  1. config.toml and the plugins are loaded: an error stops the application before anything on
     disk is touched;
  2. the database folder is created if missing;
  3. the startup lock: ``flock(LOCK_EX | LOCK_NB)`` on ``prooftrail.lock`` in that folder; if
     another copy holds it, stop without touching the database or the temp files;
  4. the temp folder ``tmp/`` is checked (a symbolic link or a non-folder stops startup) before
     the database is changed;
  5. the schema version is checked read-only (K-118: another version stops startup and the
     file is not touched), then ``create_all`` and ``user_version``;
  6. queued and running jobs -> failed + INTERRUPTED;
  7. ``tmp/upload-*.tmp`` files are deleted, nothing else; 8. the worker starts.

The lock is held through a raw file descriptor (an int), not a Python file object, so the
garbage collector can never close it and drop the lock: it lives until ``release`` (graceful
shutdown, after the worker stopped) or until the process ends. The lock file is never deleted.
"""

import contextlib
import fcntl
import logging
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from prooftrail.config import ConfigError, Settings, load_config
from prooftrail.core.errors import AlreadyRunningError, StartupError
from prooftrail.core.service import UPLOAD_PREFIX, UPLOAD_SUFFIX, JobService
from prooftrail.logging_setup import get_logger, log_event
from prooftrail.persistence import DATABASE_ERRORS, SCHEMA_VERSION, Database, SchemaVersionError
from prooftrail.plugins.manager import PluginLoadError, load_plugins

LOCK_NAME = "prooftrail.lock"
TEMP_DIR_NAME = "tmp"
EXIT_STARTUP_ERROR = 2
EXIT_LOCKED = 3

_log = get_logger("startup")


class StartupLock:
    def __init__(self, path: Path, fd: int) -> None:
        self.path = path
        self.fd: int | None = fd

    @classmethod
    def acquire(cls, path: Path) -> StartupLock:
        """Whether the file exists does not matter; only whether the lock can be taken (K-62)."""
        try:
            fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)  # not inherited by children
        except OSError as exc:
            raise StartupError(
                f"Kilit dosyası açılamadı: {path.absolute()} ({type(exc).__name__})"
            ) from None
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            raise AlreadyRunningError(str(path.absolute())) from None
        except OSError as exc:
            os.close(fd)
            raise StartupError(
                f"Kilit alınamadı: {path.absolute()} ({type(exc).__name__})"
            ) from None
        return cls(path, fd)

    def release(self) -> None:
        """Closing the descriptor releases the lock; the file stays (K-62)."""
        if self.fd is not None:
            fd, self.fd = self.fd, None
            os.close(fd)


@dataclass
class Application:
    settings: Settings
    db: Database
    service: JobService
    lock: StartupLock
    temp_dir: Path
    _closed: bool = field(default=False, init=False)

    def shutdown(self) -> None:
        """Graceful shutdown (K-101); the lock is released only after the worker stopped."""
        if self._closed:
            return
        self._closed = True
        try:
            self.service.shutdown()
            self.db.close()
        finally:
            self.lock.release()


def start_application(settings: Settings) -> Application:
    try:
        plugins = load_plugins(settings.plugins.enabled)
    except PluginLoadError as exc:
        raise StartupError(str(exc)) from None
    folder = settings.database.path.parent
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise StartupError(
            f"Veritabanı klasörü oluşturulamadı: {folder.absolute()} ({type(exc).__name__})"
        ) from None
    lock = StartupLock.acquire(folder / LOCK_NAME)
    db: Database | None = None
    try:
        temp_dir = _checked_temp_dir(folder / TEMP_DIR_NAME)
        db = Database(settings.database.path)
        try:
            db.create_schema()
            recovered = db.interrupt_unfinished()
        except SchemaVersionError as exc:
            raise StartupError(_old_database_message(exc)) from None
        except DATABASE_ERRORS as exc:
            raise StartupError(
                f"Veritabanı açılamadı: {settings.database.path.absolute()} ({type(exc).__name__})"
            ) from None
        removed = _clean_temp_dir(temp_dir)
        service = JobService(settings, plugins, db, temp_dir)
    except BaseException:
        if db is not None:
            db.close()
        lock.release()
        raise
    for job_id in recovered:
        log_event(_log, logging.WARNING, "job_interrupted_at_startup", job_id)
    log_event(_log, logging.INFO, "startup_finished", temp_files_removed=str(removed))
    return Application(settings, db, service, lock, temp_dir)


def start_or_exit(config_path: Path) -> Application:
    """For the entry point: a clear message on stderr and a non-zero exit code on failure.

    Exit codes: 2 = settings, plugins, folders or database; 3 = another copy holds the lock.
    """
    try:
        return start_application(load_config(config_path))
    except AlreadyRunningError as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(EXIT_LOCKED) from None
    except (ConfigError, StartupError) as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(EXIT_STARTUP_ERROR) from None


def _old_database_message(exc: SchemaVersionError) -> str:
    """K-118: which file, why, and what to do; the file itself is never deleted."""
    path = exc.path.absolute()
    found = (
        "şema sürümü yazılmamış (eski bir ProofTrail sürümü)"
        if exc.found == 0
        else f"şema sürümü {exc.found}"
    )
    aside = path.parent / "eski-veritabani"
    return (
        f"Veritabanı dosyası bu ProofTrail sürümüyle uyumlu değil: {path} ({found}; beklenen "
        f"{SCHEMA_VERSION}). Dosyaya dokunulmadı; ProofTrail eski dosyayı silmez ve değiştirmez. "
        f"Dosyayı (varsa yanındaki {path.name}-wal ve {path.name}-shm dosyalarıyla birlikte) "
        "başka bir klasöre taşıyın ya da silin, sonra ProofTrail'i yeniden başlatın; yeni ve boş "
        "bir veritabanı kurulur. Kenara almak için örneğin: "
        f'mkdir "{aside}" && mv "{path}" "{path}-wal" "{path}-shm" "{aside}/" '
        "(-wal ve -shm yoksa yalnızca veritabanı dosyasını taşıyın). "
        "Docker'da veritabanı /data volume'undadır: eski volume'u silmeden yeni bir volume'la "
        "başlatın (örneğin docker volume create prooftrail-data-yeni, sonra "
        "-v prooftrail-data-yeni:/data); eski volume olduğu gibi kalır."
    )


def _checked_temp_dir(path: Path) -> Path:
    """K-53: a symbolic link (even to a folder) or a non-folder stops startup."""
    if path.is_symlink():
        raise StartupError(f"Geçici klasör sembolik bağ olamaz: {path.absolute()}")
    if path.exists() and not path.is_dir():
        raise StartupError(f"Geçici klasör bir klasör değil: {path.absolute()}")
    try:
        path.mkdir(exist_ok=True)
    except OSError as exc:
        raise StartupError(
            f"Geçici klasör oluşturulamadı: {path.absolute()} ({type(exc).__name__})"
        ) from None
    return path


def _clean_temp_dir(temp_dir: Path) -> int:
    """Delete leftover uploads: only ``upload-*.tmp`` files (or links) directly in ``tmp/``."""
    removed = 0
    for entry in temp_dir.iterdir():
        name = entry.name
        if not (name.startswith(UPLOAD_PREFIX) and name.endswith(UPLOAD_SUFFIX)):
            continue
        if entry.is_symlink() or entry.is_file():  # a link is removed itself, never its target
            with contextlib.suppress(FileNotFoundError):
                entry.unlink()
                removed += 1
    return removed
