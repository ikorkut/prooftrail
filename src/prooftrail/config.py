"""config.toml loading (tomllib), validation and config_hash (K-39, K-44, K-78…K-80).

Every section and key is required; unknown keys are rejected. Invalid settings stop the
application at startup with a clear message (ConfigError). config.toml is a local, trusted
file, so messages may name its keys and values.
"""

import hashlib
import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SQLITE_PREFIX = "sqlite:///"
MIN_THRESHOLD = 2
# K-130: a POSIX-style account name (shadow-utils accept upper case and a final "$" too).
_ACCOUNT = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*\$?")
_PLUGIN_PATH = re.compile(
    r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*:[A-Za-z_][A-Za-z0-9_]*"
)


class ConfigError(Exception):
    """config.toml cannot be used; the message says which setting and why."""


@dataclass(frozen=True, slots=True)
class ServerSettings:
    host: str
    port: int
    max_upload_mb: int
    max_queued_jobs: int  # K-103: jobs waiting for the worker; not in config_hash
    max_report_mb: int  # K-138: memory a report may need (estimated); not in config_hash


@dataclass(frozen=True, slots=True)
class DatabaseSettings:
    url: str
    path: Path  # the database file; lock and temp dir live in its folder (K-53, K-62)


@dataclass(frozen=True, slots=True)
class AnalysisSettings:
    """Settings every plugin receives (PluginConfig, K-78)."""

    window_seconds: int
    failed_login_threshold: int
    correlation_window_seconds: int  # correlation only, independent of window_seconds (K-84)
    file_change_window_seconds: int  # MassFileChange (K-124)
    file_change_threshold: int
    escalation_window_seconds: int  # SourceEscalation (K-125)
    escalation_min_sources: int  # 3 or 4
    web_error_window_seconds: int  # WebErrorBurst (K-128)
    web_error_threshold: int
    service_accounts: tuple[str, ...]  # ServiceAccountPrivilege (K-130), as written
    new_account_window_seconds: int  # NewAccountPrivilege (K-139)


@dataclass(frozen=True, slots=True)
class PluginSettings:
    enabled: tuple[str, ...]  # "module.path:ClassName", as written


@dataclass(frozen=True, slots=True)
class Settings:
    server: ServerSettings
    database: DatabaseSettings
    analysis: AnalysisSettings
    plugins: PluginSettings
    config_hash: str


_SCHEMA: dict[str, frozenset[str]] = {
    "server": frozenset({"host", "port", "max_upload_mb", "max_queued_jobs", "max_report_mb"}),
    "database": frozenset({"url"}),
    "analysis": frozenset(
        {
            "window_seconds",
            "failed_login_threshold",
            "correlation_window_seconds",
            "file_change_window_seconds",
            "file_change_threshold",
            "escalation_window_seconds",
            "escalation_min_sources",
            "web_error_window_seconds",
            "web_error_threshold",
            "service_accounts",
            "new_account_window_seconds",
        }
    ),
    "plugins": frozenset({"enabled"}),
}


def load_config(path: Path) -> Settings:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Ayar dosyası okunamadı: {path} ({type(exc).__name__})") from None
    except UnicodeDecodeError:
        raise ConfigError(f"Ayar dosyası UTF-8 değil: {path}") from None
    return parse_config(text)


def parse_config(text: str) -> Settings:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"config.toml sözdizimi bozuk: {exc}") from None
    _check_keys(data)
    server = ServerSettings(
        host=_text(data, "server", "host"),
        port=_integer(data, "server", "port", low=1, high=65535),
        max_upload_mb=_integer(data, "server", "max_upload_mb", low=1),
        max_queued_jobs=_integer(data, "server", "max_queued_jobs", low=1),
        max_report_mb=_integer(data, "server", "max_report_mb", low=1),
    )
    url = _text(data, "database", "url")
    database = DatabaseSettings(url=url, path=_database_path(url))
    analysis = AnalysisSettings(
        window_seconds=_integer(data, "analysis", "window_seconds", low=1),
        failed_login_threshold=_integer(
            data, "analysis", "failed_login_threshold", low=MIN_THRESHOLD
        ),
        correlation_window_seconds=_integer(data, "analysis", "correlation_window_seconds", low=1),
        file_change_window_seconds=_integer(data, "analysis", "file_change_window_seconds", low=1),
        file_change_threshold=_integer(
            data, "analysis", "file_change_threshold", low=MIN_THRESHOLD
        ),
        escalation_window_seconds=_integer(data, "analysis", "escalation_window_seconds", low=1),
        # Severity 1-4 can rise at most three times, so a chain has 3 or 4 sources (K-125).
        escalation_min_sources=_integer(data, "analysis", "escalation_min_sources", low=3, high=4),
        web_error_window_seconds=_integer(data, "analysis", "web_error_window_seconds", low=1),
        web_error_threshold=_integer(data, "analysis", "web_error_threshold", low=MIN_THRESHOLD),
        service_accounts=_accounts(data["analysis"]["service_accounts"]),
        new_account_window_seconds=_integer(data, "analysis", "new_account_window_seconds", low=1),
    )
    plugins = PluginSettings(enabled=_plugin_paths(data["plugins"]["enabled"]))
    return Settings(server, database, analysis, plugins, config_hash(analysis, plugins))


def config_hash(analysis: AnalysisSettings, plugins: PluginSettings) -> str:
    """SHA-256 of the canonical JSON of the result-affecting sections (K-44).

    The plugin list is sorted: its order does not change results (T-13, K-80).
    """
    canonical = {
        "analysis": {
            "correlation_window_seconds": analysis.correlation_window_seconds,
            "escalation_min_sources": analysis.escalation_min_sources,
            "escalation_window_seconds": analysis.escalation_window_seconds,
            "failed_login_threshold": analysis.failed_login_threshold,
            "file_change_threshold": analysis.file_change_threshold,
            "file_change_window_seconds": analysis.file_change_window_seconds,
            "new_account_window_seconds": analysis.new_account_window_seconds,
            "web_error_threshold": analysis.web_error_threshold,
            "service_accounts": sorted(analysis.service_accounts),
            "web_error_window_seconds": analysis.web_error_window_seconds,
            "window_seconds": analysis.window_seconds,
        },
        "plugins": {"enabled": sorted(plugins.enabled)},
    }
    text = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _check_keys(data: dict[str, Any]) -> None:
    unknown = sorted(set(data) - set(_SCHEMA))
    if unknown:
        raise ConfigError(f"config.toml: bilinmeyen bölüm: {', '.join(unknown)}")
    for section, keys in _SCHEMA.items():
        table = data.get(section)
        if not isinstance(table, dict):
            raise ConfigError(f"config.toml: [{section}] bölümü eksik")
        missing = sorted(keys - set(table))
        if missing:
            raise ConfigError(
                f"config.toml: [{section}] içinde eksik anahtar: {', '.join(missing)}"
            )
        extra = sorted(set(table) - keys)
        if extra:
            raise ConfigError(
                f"config.toml: [{section}] içinde bilinmeyen anahtar: {', '.join(extra)}"
            )


def _text(data: dict[str, Any], section: str, key: str) -> str:
    value = data[section][key]
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"config.toml: {section}.{key} boş olmayan bir metin olmalı")
    return value


def _integer(
    data: dict[str, Any], section: str, key: str, *, low: int, high: int | None = None
) -> int:
    value = data[section][key]
    # bool is a subclass of int in Python; reject it explicitly (K-79).
    if type(value) is not int or value < low or (high is not None and value > high):
        bounds = f"{low}-{high}" if high is not None else f">= {low}"
        raise ConfigError(f"config.toml: {section}.{key} tam sayı olmalı ({bounds}): {value!r}")
    return value


def _database_path(url: str) -> Path:
    """K-79: only a file database; in-memory and empty paths are refused (K-53, K-62)."""
    if not url.startswith(SQLITE_PREFIX):
        raise ConfigError(f"config.toml: database.url '{SQLITE_PREFIX}' ile başlamalı")
    raw = url[len(SQLITE_PREFIX) :]
    if not raw.strip() or raw == ":memory:" or "?" in raw or raw.startswith("file:"):
        raise ConfigError("config.toml: database.url bir veritabanı dosyasının yolunu içermeli")
    path = Path(raw)
    if raw.endswith(("/", "\\")) or path.name in {"", ".", ".."}:
        raise ConfigError("config.toml: database.url bir klasör değil, dosya yolu olmalı")
    return path


def _accounts(value: object) -> tuple[str, ...]:
    """K-130: a non-empty list of distinct account names; compared exactly (Linux names are
    case-sensitive). The order does not change results and is sorted for config_hash."""
    if not isinstance(value, list) or not value:
        raise ConfigError("config.toml: analysis.service_accounts boş olmayan bir liste olmalı")
    names: list[str] = []
    for item in value:
        if not isinstance(item, str) or not _ACCOUNT.fullmatch(item):
            raise ConfigError(f"config.toml: geçersiz servis hesabı adı: {item!r}")
        if item in names:
            raise ConfigError(f"config.toml: servis hesabı iki kez yazılmış: {item}")
        names.append(item)
    return tuple(names)


def _plugin_paths(value: object) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise ConfigError("config.toml: plugins.enabled boş olmayan bir liste olmalı")
    paths: list[str] = []
    for item in value:
        if not isinstance(item, str) or not _PLUGIN_PATH.fullmatch(item):
            raise ConfigError(
                f"config.toml: eklenti yolu 'modül.yolu:SınıfAdı' biçiminde olmalı: {item!r}"
            )
        if item in paths:
            raise ConfigError(f"config.toml: eklenti iki kez yazılmış: {item}")
        paths.append(item)
    return tuple(paths)
