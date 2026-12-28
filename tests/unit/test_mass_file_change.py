"""MassFileChange details beyond the fixtures (K-124, §6.8)."""

import random
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from prooftrail.analysis import run_analysis
from prooftrail.config import load_config
from prooftrail.domain import Event, SignalType
from prooftrail.plugins.mass_file_change import MassFileChange
from tests.support import ROOT

CONFIG = load_config(ROOT / "config.toml").analysis  # 60 s, 20 events
T0 = datetime(2026, 1, 1, 10, tzinfo=UTC)


def ev(
    eid: str, second: int, etype: str = "file_changed", actor: str = "u1", asset: str = "LAB-01"
) -> Event:
    return Event(eid, T0 + timedelta(seconds=second), "file", asset, etype, 3, actor)


def changes(count: int, step: int = 3, start: int = 0) -> list[Event]:
    return [ev(f"F{start + k:04d}", start + k * step) for k in range(count)]


def run(events: list[Event]) -> list[tuple[int | None, tuple[str, ...]]]:
    findings = run_analysis(events, [MassFileChange()], CONFIG)
    assert all(f.signal.type is SignalType.FREQUENCY and not f.context_event_ids for f in findings)
    return [(f.signal.n, f.contributing_event_ids) for f in findings]


def test_the_threshold_itself_is_enough() -> None:
    assert [n for n, _ in run(changes(20))] == [20]
    assert run(changes(19)) == []


def test_description_is_a_short_title() -> None:
    """One window: the user's wording. Chained windows: n is the densest window, not the
    whole finding, and the title says so (same note as FailedLoginBurst, K-113)."""
    (one,) = run_analysis(changes(20), [MassFileChange()], CONFIG)
    assert one.description == "60 sn içinde 20 dosya değişikliği."
    (chained,) = run_analysis(changes(120, step=1), [MassFileChange()], CONFIG)
    assert len(chained.windows) == 60
    assert chained.description == (
        "60 sn içinde 61 dosya değişikliği (en yoğun pencere; toplam 60 pencere)."
    )
    for finding in (one, chained):
        assert "sinyal" not in finding.description and "(F)" not in finding.description


def test_window_end_is_included_one_second_later_is_not() -> None:
    """20 events: the last at exactly t_0 + 60 counts; at t_0 + 61 it does not."""
    exact = [*changes(19, step=1), ev("LAST", 60)]
    assert [n for n, _ in run(exact)] == [20]
    late = [*changes(19, step=1), ev("LAST", 61)]
    assert run(late) == []


def test_events_in_the_same_second_all_count() -> None:
    same = [ev(f"F{k:02d}", 0) for k in range(20)]
    ((n, ids),) = run(same)
    assert n == 20 and ids == tuple(sorted(ids))


def test_split_over_two_actors_or_assets_is_no_finding() -> None:
    by_actor = [replace(e, actor="u2") if k % 2 else e for k, e in enumerate(changes(20))]
    by_asset = [replace(e, asset_id="LAB-02") if k % 2 else e for k, e in enumerate(changes(20))]
    assert run(by_actor) == [] and run(by_asset) == []


def test_only_the_exact_event_type_counts() -> None:
    for other in ("File_Changed", "file_created", "file_changed_x"):
        assert run([replace(e, event_type=other) for e in changes(20)]) == []


def test_source_is_not_read() -> None:
    mixed = [
        replace(e, source=("file", "backup", "FILE")[k % 3]) for k, e in enumerate(changes(20))
    ]
    assert [n for n, _ in run(mixed)] == [20]


def test_a_regular_backup_still_gives_a_finding_and_says_what_it_may_be() -> None:
    """False alarm scenario: 120 changes, one per second; the report names backup/update/sync."""
    (finding,) = run_analysis(changes(120, step=1), [MassFileChange()], CONFIG)
    assert finding.signal.n == 61  # a 60 s window with both ends: t, t + 1, ..., t + 60
    text = finding.importance + " ".join(finding.missing_context)
    assert all(word in text for word in ("yedekleme", "güncelleme", "eşitleme"))


def test_row_order_does_not_change_the_result() -> None:
    events = [*changes(25, step=2), *changes(5, step=1, start=500)]
    expected = run(events)
    rng = random.Random(124)
    for _ in range(20):
        rng.shuffle(events)
        assert run(events) == expected
