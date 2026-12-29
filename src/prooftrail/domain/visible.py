"""Invisible characters and their visible form (K-137). Pure functions, no I/O.

A value is stored and analysed exactly as read; only what people read shows it visibly.
"""

import unicodedata
from collections.abc import Iterable

from prooftrail.domain.codes import WarningCode
from prooftrail.domain.events import Event
from prooftrail.domain.imports import ImportWarning

INVISIBLE_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp"})
SHOWN_VALUES = 5  # values named per field in a warning; the full list is in verification


def is_invisible(char: str) -> bool:
    return unicodedata.category(char) in INVISIBLE_CATEGORIES


def has_invisible(text: str) -> bool:
    return any(is_invisible(c) for c in text)


def visible(text: str) -> str:
    """``alice\\x00ops``; a value without invisible characters is returned unchanged
    (``SIRKET\\idil`` stays as it is). With one, ``\\`` becomes ``\\\\`` so the form reads
    back without doubt."""
    if not has_invisible(text):
        return text
    out = []
    for c in text:
        code = ord(c)
        if c == "\\":
            out.append("\\\\")
        elif not is_invisible(c):
            out.append(c)
        elif code <= 0x7F:
            out.append(f"\\x{code:02x}")
        elif code <= 0xFFFF:
            out.append(f"\\u{code:04x}")
        else:
            out.append(f"\\U{code:08x}")
    return "".join(out)


INVISIBLE_FIELDS: tuple[str, ...] = ("event_id", "source", "asset_id", "event_type", "actor")


def invisible_entries(events: Iterable[Event]) -> list[tuple[str, Event]]:
    """Every (field, event) whose value holds an invisible character: fields in schema
    order, events in (timestamp, event_id) order. The full list of the verification layer."""
    ordered = sorted(events, key=lambda e: (e.timestamp, e.event_id))
    return [
        (name, event)
        for name in INVISIBLE_FIELDS
        for event in ordered
        if has_invisible(getattr(event, name))
    ]


def invisible_warnings(events: Iterable[Event]) -> tuple[ImportWarning, ...]:
    """One INVISIBLE_CHARACTER warning per field that has such values: how many distinct
    values, and the first SHOWN_VALUES of them in (timestamp, event_id) order."""
    values: dict[str, dict[str, None]] = {}
    for name, event in invisible_entries(events):
        values.setdefault(name, {})[getattr(event, name)] = None
    return tuple(
        ImportWarning(
            WarningCode.INVISIBLE_CHARACTER, name, len(found), tuple(found)[:SHOWN_VALUES]
        )
        for name, found in values.items()
    )
