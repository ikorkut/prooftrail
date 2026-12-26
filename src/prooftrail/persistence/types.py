"""Column types: exact text storage for times and decimals (K-50, K-97)."""

import re
from datetime import datetime
from decimal import Decimal

from sqlalchemy import String
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

from prooftrail.domain import format_utc


class UtcText(TypeDecorator[datetime]):
    """A UTC datetime stored as K-50 text: ``YYYY-MM-DDTHH:MM:SS.ffffffZ``."""

    impl = String(27)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> str | None:
        return None if value is None else format_utc(value)

    def process_result_value(self, value: str | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return parse_utc_text(value)


# K-50 exactly; re.ASCII: without it \d also matches non-ASCII digits such as '٣'.
# The hour is 00-23 here: fromisoformat reads "24:00:00.000000" as the next midnight.
_K50 = re.compile(r"\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):\d{2}:\d{2}\.\d{6}Z", re.ASCII)


def parse_utc_text(value: str) -> datetime:
    """Exactly ``YYYY-MM-DDTHH:MM:SS.ffffffZ`` (K-50), as ``format_utc`` writes it.

    ``fromisoformat`` is several times faster than ``strptime`` but looser (a space for T, an
    offset, fewer fraction digits, no Z, hour 24), so the exact shape is matched first; other
    ranges (month 13, 30 February, minute 60) are still rejected by ``fromisoformat``.
    Stricter than the earlier ``strptime``, which also took unpadded fields such as
    ``2026-1-1``.
    """
    if _K50.fullmatch(value) is None:
        raise ValueError("not a K-50 UTC timestamp")  # no value: may be event data (K-18)
    return datetime.fromisoformat(value)


class DecimalText(TypeDecorator[Decimal]):
    """A Decimal stored as its exact text; SQLite NUMERIC would turn it into a float (K-97)."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value: Decimal | None, dialect: Dialect) -> str | None:
        return None if value is None else str(value)

    def process_result_value(self, value: str | None, dialect: Dialect) -> Decimal | None:
        return None if value is None else Decimal(value)
