"""Text and timestamp normalization (K-22, K-23, K-50, K-72, K-75)."""

import re
import unicodedata
from datetime import UTC, datetime, timedelta, timezone

_SURROGATE = re.compile("[\\ud800-\\udfff]")
# K-72: a narrow ISO 8601 subset, ASCII digits only.
_TIMESTAMP = re.compile(
    r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?(Z|([+-])(\d{2}):(\d{2}))",
    re.ASCII,
)
MAX_DISPLAY_NAME = 100


def has_surrogate(text: str) -> bool:
    """True if the text holds an unpaired surrogate and is not valid Unicode text (K-71)."""
    return _SURROGATE.search(text) is not None


def normalize_text(text: str) -> str:
    """Trim surrounding whitespace, then Unicode NFC (K-23, K-50). Case is kept."""
    return unicodedata.normalize("NFC", text.strip())


def parse_timestamp(text: str) -> tuple[datetime, bool] | None:
    """Return (UTC datetime, converted) or None if invalid (K-22, K-50, K-72).

    ``converted`` is True when the offset is non-zero (K-66). Invalid: no offset, date only,
    more than six fraction digits, offsets beyond 23:59, hour 24, second 60, impossible dates
    and values that leave the datetime range once converted to UTC.
    """
    match = _TIMESTAMP.fullmatch(text)
    if match is None:
        return None
    year, month, day, hour, minute, second = (int(g) for g in match.group(1, 2, 3, 4, 5, 6))
    micro = int((match.group(7) or "").ljust(6, "0"))
    offset = timedelta(0)
    if match.group(8) != "Z":
        off_hours, off_minutes = int(match.group(10)), int(match.group(11))
        if off_hours > 23 or off_minutes > 59:
            return None
        offset = timedelta(hours=off_hours, minutes=off_minutes)
        if match.group(9) == "-":
            offset = -offset
    try:
        local = datetime(year, month, day, hour, minute, second, micro, tzinfo=timezone(offset))
        moment = local.astimezone(UTC)
    except ValueError, OverflowError:
        return None
    return moment, offset != timedelta(0)


def display_field_name(name: str) -> str:
    """K-75: a UTF-8-safe (escaped) field name, at most 100 characters, for warnings."""
    return name.encode("utf-8", "backslashreplace").decode("utf-8")[:MAX_DISPLAY_NAME]
