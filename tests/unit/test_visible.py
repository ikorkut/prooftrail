"""T-67 (K-137): the visible form of invisible characters, and where it is counted."""

import json
from datetime import UTC, datetime, timedelta

from prooftrail.domain import Event, ImportWarning, WarningCode, has_invisible, visible
from prooftrail.domain.visible import invisible_entries, invisible_warnings
from tests.support import FIXTURES

VECTORS = json.loads((FIXTURES / "visible_vectors.json").read_text(encoding="utf-8"))["cases"]


def test_shared_vectors() -> None:
    # The same file is checked against web/js/visible.js in scripts/ui_check.py.
    assert len(VECTORS) >= 20
    for case in VECTORS:
        assert visible(case["in"]) == case["out"], case


def test_ordinary_values_do_not_change() -> None:
    for text in (
        "SIRKET\\idil",
        "C:\\Users\\a b",
        "\\x00 literal",
        "şehir İdil",
        "a\u00a0b",
        "e\u0301",
    ):
        assert not has_invisible(text)
        assert visible(text) is text  # not even copied


def test_backslash_doubles_only_beside_an_invisible_character() -> None:
    assert visible("SIRKET\\idil\x00") == "SIRKET\\\\idil\\x00"
    assert visible("alice\x00ops") == "alice\\x00ops"
    assert visible("a\tb") == "a\\x09b"
    assert visible("ca\u200brol") == "ca\\u200brol"
    assert visible("da\u202eve") == "da\\u202eve"
    assert visible("tag\U000e0041") == "tag\\U000e0041"


def event(no: int, actor: str, asset: str = "LAB", event_type: str = "login_failed") -> Event:
    moment = datetime(2026, 1, 1, 10, tzinfo=UTC) + timedelta(seconds=no)
    return Event(f"E{no:02d}", moment, "auth", asset, event_type, 2, actor)


def test_warnings_count_distinct_values_in_time_order() -> None:
    events = [
        event(3, "bob\u200b"),
        event(1, "alice\x00ops"),
        event(2, "alice\x00ops"),  # the same value twice is one value
        event(4, "carol", asset="LAB\x1b"),
        event(5, "dave"),
        *(event(10 + i, f"u{i}\u202e") for i in range(5)),
    ]
    assert invisible_warnings(events) == (
        ImportWarning(WarningCode.INVISIBLE_CHARACTER, "asset_id", 1, ("LAB\x1b",)),
        ImportWarning(
            WarningCode.INVISIBLE_CHARACTER,
            "actor",
            7,
            ("alice\x00ops", "bob\u200b", "u0\u202e", "u1\u202e", "u2\u202e"),
        ),
    )
    entries = [(name, e.event_id) for name, e in invisible_entries(events)]
    assert entries[:3] == [("asset_id", "E04"), ("actor", "E01"), ("actor", "E02")]
    assert len(entries) == 9
    assert invisible_warnings([event(1, "alice")]) == ()
