"""The event data contract (REQUIREMENTS §3) and its normalized form (K-50)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

# Schema order: also the order in which row issues are reported (K-68).
EVENT_FIELDS: tuple[str, ...] = (
    "event_id",
    "timestamp",
    "source",
    "asset_id",
    "event_type",
    "severity",
    "actor",
)
TEXT_FIELDS: frozenset[str] = frozenset(EVENT_FIELDS) - {"severity"}
MIN_SEVERITY = 0
MAX_SEVERITY = 4


def format_utc(moment: datetime) -> str:
    """K-50: ``YYYY-MM-DDTHH:MM:SS.ffffffZ``, always six fraction digits."""
    if moment.utcoffset() != timedelta(0):
        raise ValueError("timestamp must be in UTC")
    return (
        f"{moment.year:04d}-{moment.month:02d}-{moment.day:02d}"
        f"T{moment.hour:02d}:{moment.minute:02d}:{moment.second:02d}"
        f".{moment.microsecond:06d}Z"
    )


@dataclass(frozen=True, slots=True)
class Event:
    """A validated, normalized event. Text is trimmed and NFC; timestamp is UTC (K-50)."""

    event_id: str
    timestamp: datetime
    source: str
    asset_id: str
    event_type: str
    severity: int
    actor: str

    def __post_init__(self) -> None:
        if self.timestamp.utcoffset() != timedelta(0):
            raise ValueError("Event.timestamp must be timezone-aware UTC")
        if not MIN_SEVERITY <= self.severity <= MAX_SEVERITY:
            raise ValueError("Event.severity must be between 0 and 4")

    @property
    def timestamp_text(self) -> str:
        return format_utc(self.timestamp)

    def canonical_fields(self) -> dict[str, str | int]:
        """The seven normalized fields, as stored and hashed (K-44, K-50)."""
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp_text,
            "source": self.source,
            "asset_id": self.asset_id,
            "event_type": self.event_type,
            "severity": self.severity,
            "actor": self.actor,
        }


__all__ = [
    "EVENT_FIELDS",
    "MAX_SEVERITY",
    "MIN_SEVERITY",
    "TEXT_FIELDS",
    "Event",
    "format_utc",
]
