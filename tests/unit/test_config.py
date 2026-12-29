"""config.toml validation and config_hash (K-39, K-44, K-79, K-80)."""

import re
from pathlib import Path

import pytest

from prooftrail.config import ConfigError, load_config, parse_config

ROOT = Path(__file__).resolve().parents[2]
VALID = (ROOT / "config.toml").read_text(encoding="utf-8")


def with_line(old: str, new: str) -> str:
    assert VALID.count(old) == 1, old
    return VALID.replace(old, new)


def test_repository_config_loads() -> None:
    settings = load_config(ROOT / "config.toml")
    assert settings.analysis.window_seconds == 300
    assert settings.analysis.failed_login_threshold == 3
    assert settings.server.host == "127.0.0.1"
    assert settings.server.max_queued_jobs == 10
    assert settings.server.max_report_mb == 512  # K-138
    assert settings.database.path == Path("data/prooftrail.db")
    assert re.fullmatch(r"[0-9a-f]{64}", settings.config_hash)


def test_config_hash_ignores_plugin_order_and_server() -> None:
    base = parse_config(VALID)
    lines = VALID.splitlines()
    i = next(k for k, line in enumerate(lines) if "failed_login_burst" in line)
    lines[i], lines[i + 1] = lines[i + 1], lines[i]
    assert parse_config("\n".join(lines)).config_hash == base.config_hash
    other_port = parse_config(with_line("port = 8000", "port = 8001"))
    assert other_port.config_hash == base.config_hash
    other_queue = parse_config(with_line("max_queued_jobs = 10", "max_queued_jobs = 3"))
    assert other_queue.config_hash == base.config_hash  # K-103: not result-affecting
    other_report = parse_config(with_line("max_report_mb = 512", "max_report_mb = 64"))
    assert other_report.config_hash == base.config_hash  # K-138: not result-affecting


def test_config_hash_follows_analysis_settings() -> None:
    changed = parse_config(with_line("\nwindow_seconds = 300", "\nwindow_seconds = 301"))
    assert changed.config_hash != parse_config(VALID).config_hash
    window = "new_account_window_seconds = 3600"
    changed = parse_config(with_line(window, "new_account_window_seconds = 3601"))  # K-139
    assert changed.config_hash != parse_config(VALID).config_hash


def test_correlation_window_is_hashed_and_independent() -> None:
    """K-84: its own setting; window_seconds stays as it was."""
    old, new = "correlation_window_seconds = 300", "correlation_window_seconds = 600"
    changed = parse_config(with_line(old, new))
    assert changed.analysis.correlation_window_seconds == 600
    assert changed.analysis.window_seconds == 300
    assert changed.config_hash != parse_config(VALID).config_hash


def test_new_plugin_settings_are_read_and_hashed() -> None:
    """K-124, K-125: four [analysis] keys, each one part of config_hash."""
    analysis = parse_config(VALID).analysis
    assert analysis.file_change_window_seconds == 60
    assert analysis.file_change_threshold == 20
    assert analysis.escalation_window_seconds == 300
    assert analysis.escalation_min_sources == 3
    assert analysis.web_error_window_seconds == 60  # K-128
    assert analysis.web_error_threshold == 30
    base = parse_config(VALID).config_hash
    for old, new in (
        ("file_change_window_seconds = 60", "file_change_window_seconds = 61"),
        ("file_change_threshold = 20", "file_change_threshold = 21"),
        ("escalation_window_seconds = 300", "escalation_window_seconds = 301"),
        ("escalation_min_sources = 3", "escalation_min_sources = 4"),
        ("web_error_window_seconds = 60", "web_error_window_seconds = 61"),
        ("web_error_threshold = 30", "web_error_threshold = 31"),
    ):
        assert parse_config(with_line(old, new)).config_hash != base, old


BAD = {
    "threshold_1": ("failed_login_threshold = 3", "failed_login_threshold = 1"),
    "threshold_bool": ("failed_login_threshold = 3", "failed_login_threshold = true"),
    "threshold_float": ("failed_login_threshold = 3", "failed_login_threshold = 3.0"),
    "window_0": ("\nwindow_seconds = 300", "\nwindow_seconds = 0"),
    "window_negative": ("\nwindow_seconds = 300", "\nwindow_seconds = -5"),
    "window_text": ("\nwindow_seconds = 300", '\nwindow_seconds = "300"'),
    "correlation_0": ("correlation_window_seconds = 300", "correlation_window_seconds = 0"),
    "correlation_negative": (
        "correlation_window_seconds = 300",
        "correlation_window_seconds = -1",
    ),
    "correlation_float": ("correlation_window_seconds = 300", "correlation_window_seconds = 300.0"),
    "correlation_bool": ("correlation_window_seconds = 300", "correlation_window_seconds = true"),
    "correlation_missing": ("correlation_window_seconds = 300", ""),
    "file_window_0": ("file_change_window_seconds = 60", "file_change_window_seconds = 0"),
    "file_threshold_1": ("file_change_threshold = 20", "file_change_threshold = 1"),
    "file_threshold_missing": ("file_change_threshold = 20", ""),
    "escalation_window_0": ("escalation_window_seconds = 300", "escalation_window_seconds = 0"),
    "escalation_sources_2": ("escalation_min_sources = 3", "escalation_min_sources = 2"),
    "escalation_sources_5": ("escalation_min_sources = 3", "escalation_min_sources = 5"),
    "escalation_sources_bool": ("escalation_min_sources = 3", "escalation_min_sources = true"),
    "escalation_missing": ("escalation_min_sources = 3", ""),
    "web_window_0": ("web_error_window_seconds = 60", "web_error_window_seconds = 0"),
    "web_threshold_1": ("web_error_threshold = 30", "web_error_threshold = 1"),
    "web_threshold_float": ("web_error_threshold = 30", "web_error_threshold = 30.0"),
    "web_threshold_missing": ("web_error_threshold = 30", ""),
    "unknown_key": ("\nwindow_seconds = 300", "\nwindow_seconds = 300\nwindow = 5"),
    "unknown_section": ("\n[analysis]\n", "\n[extra]\nx = 1\n\n[analysis]\n"),
    "missing_key": ("\nwindow_seconds = 300\n", "\n"),
    "missing_section": ("[server]", "[serverx]"),
    "port_0": ("port = 8000", "port = 0"),
    "port_high": ("port = 8000", "port = 70000"),
    "upload_0": ("max_upload_mb = 10", "max_upload_mb = 0"),
    "queued_0": ("max_queued_jobs = 10", "max_queued_jobs = 0"),
    "queued_bool": ("max_queued_jobs = 10", "max_queued_jobs = true"),
    "queued_float": ("max_queued_jobs = 10", "max_queued_jobs = 10.0"),
    "queued_missing": ("max_queued_jobs = 10", ""),
    "report_0": ("max_report_mb = 512", "max_report_mb = 0"),
    "report_bool": ("max_report_mb = 512", "max_report_mb = true"),
    "report_float": ("max_report_mb = 512", "max_report_mb = 512.0"),
    "report_missing": ("max_report_mb = 512", ""),
    "new_account_0": ("new_account_window_seconds = 3600", "new_account_window_seconds = 0"),
    "new_account_bool": ("new_account_window_seconds = 3600", "new_account_window_seconds = true"),
    "new_account_missing": ("new_account_window_seconds = 3600", ""),
    "host_empty": ('host = "127.0.0.1"', 'host = " "'),
    "url_memory": ('"sqlite:///./data/prooftrail.db"', '"sqlite:///:memory:"'),
    "url_empty_path": ('"sqlite:///./data/prooftrail.db"', '"sqlite:///"'),
    "url_folder": ('"sqlite:///./data/prooftrail.db"', '"sqlite:///./data/"'),
    "url_dot": ('"sqlite:///./data/prooftrail.db"', '"sqlite:///."'),
    "url_query": ('"sqlite:///./data/prooftrail.db"', '"sqlite:///x.db?mode=ro"'),
    "url_other_db": ('"sqlite:///./data/prooftrail.db"', '"postgresql://h/db"'),
    "url_no_path": ('"sqlite:///./data/prooftrail.db"', '"sqlite://"'),
}


@pytest.mark.parametrize(("old", "new"), list(BAD.values()), ids=list(BAD))
def test_invalid_settings_are_rejected(old: str, new: str) -> None:
    with pytest.raises(ConfigError):
        parse_config(with_line(old, new))


@pytest.mark.parametrize(
    "plugins",
    [
        "enabled = []",
        'enabled = "prooftrail.plugins.failed_login_burst:FailedLoginBurst"',
        'enabled = ["no_colon_here"]',
        'enabled = ["a.b:C", "a.b:C"]',
        'enabled = ["a.b:C:D"]',
        "enabled = [1]",
    ],
)
def test_invalid_plugin_lists_are_rejected(plugins: str) -> None:
    head = VALID[: VALID.index("enabled = [")]
    with pytest.raises(ConfigError):
        parse_config(head + plugins + "\n")


ACCOUNTS_START = "service_accounts = ["
ACCOUNTS = VALID[VALID.index(ACCOUNTS_START) : VALID.index("]", VALID.index(ACCOUNTS_START)) + 1]


def test_service_accounts_are_read_and_hashed_but_not_ordered() -> None:
    """K-130: names as written; order does not change config_hash, content does."""
    analysis = parse_config(VALID).analysis
    assert analysis.service_accounts[:3] == ("daemon", "bin", "sys")
    assert "www-data" in analysis.service_accounts
    base = parse_config(VALID).config_hash
    reordered = parse_config(VALID.replace(ACCOUNTS, 'service_accounts = ["' + '", "'.join(
        reversed(analysis.service_accounts)) + '"]'))  # fmt: skip
    assert reordered.config_hash == base
    fewer = parse_config(VALID.replace(ACCOUNTS, 'service_accounts = ["www-data"]'))
    assert fewer.analysis.service_accounts == ("www-data",)
    assert fewer.config_hash != base


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("[]", "boş olmayan bir liste"),
        ('"www-data"', "boş olmayan bir liste"),
        ('["www-data", "www-data"]', "iki kez"),
        ('["www data"]', "geçersiz servis hesabı"),
        ('[""]', "geçersiz servis hesabı"),
        ('["data:jhall"]', "geçersiz servis hesabı"),
        ("[1]", "geçersiz servis hesabı"),
    ],
)
def test_invalid_service_accounts_are_rejected(value: str, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        parse_config(VALID.replace(ACCOUNTS, f"service_accounts = {value}"))
    with pytest.raises(ConfigError, match="eksik anahtar: service_accounts"):
        parse_config(VALID.replace(ACCOUNTS, ""))


def test_broken_toml_and_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        parse_config("[server\nhost=")
    with pytest.raises(ConfigError):
        load_config(tmp_path / "absent.toml")
