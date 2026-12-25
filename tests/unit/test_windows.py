"""Shared window function (K-28, K-52)."""

from datetime import UTC, datetime, timedelta

from prooftrail.domain import Event
from prooftrail.plugins.windows import find_bursts, group_by_actor_asset

T0 = datetime(2026, 1, 1, 10, tzinfo=UTC)


def failed(*seconds: int, actor: str = "u1", asset: str = "LAB-01") -> list[Event]:
    return [
        Event(f"E{i:02d}", T0 + timedelta(seconds=s), "auth", asset, "login_failed", 2, actor)
        for i, s in enumerate(seconds, start=1)
    ]


def shape(events: list[Event], threshold: int = 3) -> list[tuple[list[str], list[int]]]:
    return [
        ([e.event_id for e in b.events], [w.count for w in b.windows])
        for b in find_bursts(events, 300, threshold)
    ]


def test_300th_second_is_inside_301st_is_not() -> None:
    assert shape(failed(0, 120, 300)) == [(["E01", "E02", "E03"], [3])]
    assert shape(failed(0, 120, 301)) == []


def test_subset_windows_are_dropped() -> None:
    """T-18: five attempts in one window give one window, n = 5."""
    bursts = find_bursts(failed(0, 60, 120, 180, 240), 300, 3)
    assert [w.count for w in bursts[0].windows] == [5]
    assert bursts[0].n == 5


def test_chain_of_windows() -> None:
    """T-09: {0,2,4}, {2,4,6}, {4,6,8} minutes: one chain, three windows, n = 3."""
    bursts = find_bursts(failed(0, 120, 240, 360, 480), 300, 3)
    assert len(bursts) == 1
    assert [(w.first_event_id, w.last_event_id, w.count) for w in bursts[0].windows] == [
        ("E01", "E03", 3),
        ("E02", "E04", 3),
        ("E03", "E05", 3),
    ]


def test_windows_without_shared_event_make_separate_chains() -> None:
    assert shape(failed(0, 60, 120, 3600, 3660, 3720)) == [
        (["E01", "E02", "E03"], [3]),
        (["E04", "E05", "E06"], [3]),
    ]


def test_threshold_is_a_parameter() -> None:
    assert shape(failed(0, 60), threshold=2) == [(["E01", "E02"], [2])]
    assert shape(failed(0, 60, 120), threshold=4) == []


def test_same_second_events_ordered_by_id() -> None:
    events = failed(0, 0, 0)
    assert shape(events) == [(["E01", "E02", "E03"], [3])]


def test_group_by_actor_asset_filters_and_sorts() -> None:
    events = failed(60, 0, actor="u2") + failed(5, asset="LAB-02")
    groups = group_by_actor_asset(events, "login_failed")
    assert list(groups) == [("u1", "LAB-02"), ("u2", "LAB-01")]
    assert [e.timestamp.second for e in groups[("u2", "LAB-01")]] == [0, 0]
    assert group_by_actor_asset(events, "login_success") == {}
