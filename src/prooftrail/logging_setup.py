"""Central logging (K-18, K-105).

Log lines carry the job id, an event name and codes or class names only: never an exception
message, a traceback, a variable's value or raw row content, because those may hold event data.
Every value passes through ``log_event``, which accepts only short code-like text.
"""

import logging
import re
import sys
from pathlib import Path
from types import TracebackType

import prooftrail

LOGGER_NAME = "prooftrail"
FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
# Codes, class names, UUIDs, numbers and "path/file.py:12:function" locations.
_SAFE_VALUE = re.compile(r"[A-Za-z0-9_.:/<>@-]{1,200}")
_PACKAGE_ROOT = Path(prooftrail.__file__).resolve().parent.parent  # .../src


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Send the application's log to stderr once; calling it again changes nothing."""
    logger = logging.getLogger(LOGGER_NAME)
    if not any(getattr(h, "_prooftrail", False) for h in logger.handlers):
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter(FORMAT))
        handler._prooftrail = True  # type: ignore[attr-defined]
        logger.addHandler(handler)
    logger.setLevel(level)
    return logger


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"{LOGGER_NAME}.{name}")


def log_event(
    logger: logging.Logger, level: int, event: str, job_id: str | None = None, **fields: str
) -> None:
    """``event job_id=... key=value ...``; a value that is not code-like is replaced, not logged."""
    parts = [event]
    if job_id is not None:
        parts.append(f"job_id={_safe(job_id)}")
    parts.extend(f"{key}={_safe(value)}" for key, value in fields.items())
    logger.log(level, " ".join(parts))


def error_location(tb: TracebackType | None) -> str:
    """Where an exception was raised: ``file:line:function`` of the innermost frame (K-105).

    Only the code position is read: no source line, no local variable, no message. Files of
    this package are shown relative to ``src`` (``prooftrail/risk/engine.py``), others by name.
    """
    last = None
    while tb is not None:
        last = tb
        tb = tb.tb_next
    if last is None:
        return "unknown"
    code = last.tb_frame.f_code
    path = Path(code.co_filename)
    try:
        shown = path.resolve().relative_to(_PACKAGE_ROOT).as_posix()
    except ValueError:
        shown = path.name
    return f"{shown}:{last.tb_lineno}:{code.co_qualname}"


def _safe(value: str) -> str:
    return value if _SAFE_VALUE.fullmatch(value) else "<redacted>"
