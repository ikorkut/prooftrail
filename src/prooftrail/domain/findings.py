"""Findings produced by analysis plugins (ARCHITECTURE §5, K-10, K-13, K-32, K-52)."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class SignalType(StrEnum):
    """The standard signal a finding carries; the Risk Engine reads only this (K-32)."""

    NONE = "none"  # contributes to S only
    FREQUENCY = "frequency"  # contributes to F; carries n
    SEQUENCE = "sequence"  # contributes to Q


@dataclass(frozen=True, slots=True)
class Signal:
    type: SignalType
    n: int | None = None  # FREQUENCY: event count of the densest window


@dataclass(frozen=True, slots=True)
class Window:
    """A triggering window. No event list is stored, only its ends and size (K-52)."""

    first_event_id: str
    last_event_id: str
    first_ts: datetime
    last_ts: datetime
    count: int


@dataclass(frozen=True, slots=True)
class Finding:
    plugin_name: str
    plugin_version: str
    actor: str
    asset_id: str
    signal: Signal
    contributing_event_ids: tuple[str, ...]
    context_event_ids: tuple[str, ...]
    windows: tuple[Window, ...]
    description: str  # Turkish, for people (K-43)
    missing_context: tuple[str, ...]  # feeds the UNKNOWN section (K-14)
    importance: str  # why it matters, a plugin constant (K-114); risk and correlation ignore it
