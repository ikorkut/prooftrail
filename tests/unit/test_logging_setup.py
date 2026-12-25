"""Central logging (K-18, K-105): only codes and class names reach the log."""

import logging

import pytest

from prooftrail.config import ConfigError, parse_config
from prooftrail.logging_setup import configure_logging, error_location, get_logger, log_event


def raise_here(value: str) -> None:
    raise ValueError(value)


def test_log_event_writes_codes_and_redacts_anything_else(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="prooftrail")
    log_event(get_logger("t"), logging.INFO, "job_failed", "abc-123", error_code="PLUGIN_ERROR")
    log_event(get_logger("t"), logging.INFO, "job_failed", "x", detail="actor u1 at 10:00, E01")
    assert [r.getMessage() for r in caplog.records] == [
        "job_failed job_id=abc-123 error_code=PLUGIN_ERROR",
        "job_failed job_id=x detail=<redacted>",
    ]


def test_error_location_has_no_message_or_values() -> None:
    try:
        raise_here("secret-row-content")
    except ValueError as exc:
        location = error_location(exc.__traceback__)
    file, line, function = location.split(":")
    assert (file, function) == ("test_logging_setup.py", "raise_here")
    assert line.isdigit() and "secret" not in location


def test_error_location_inside_the_package_is_relative_to_src() -> None:
    try:
        parse_config("[server")
    except ConfigError as exc:
        location = error_location(exc.__traceback__)
    assert location.startswith("prooftrail/config.py:")
    assert location.endswith(":parse_config")
    assert error_location(None) == "unknown"


def test_configure_logging_adds_one_handler() -> None:
    logger = configure_logging()
    try:
        handlers = list(logger.handlers)
        configure_logging()
        assert logger.handlers == handlers
    finally:
        for handler in logger.handlers:
            logger.removeHandler(handler)
