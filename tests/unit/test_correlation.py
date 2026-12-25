"""Correlation Engine details beyond the expected files (K-29, K-55, K-58, K-84…K-89)."""

import random
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from prooftrail.correlation import UnionFind
from prooftrail.correlation import correlate as _correlate
from prooftrail.domain import CorrelationResult, Event, Finding, RelationType, Signal, SignalType

T0 = datetime(2026, 1, 1, 10, tzinfo=UTC)
SHARED = RelationType.SHARED_EVIDENCE
BEHAVIORAL = RelationType.BEHAVIORAL_SEQUENCE
REPEATED = RelationType.REPEATED_CRITICAL_BEHAVIOR
TEMPORAL = RelationType.TEMPORAL_PROXIMITY


def correlate(events: list[Event], findings: list[Finding]) -> CorrelationResult:
    """The repository default limit, 300 s (config.toml)."""
    return _correlate(events, findings, 300)


def ev(eid: str, second: float, sev: int = 2, etype: str = "file_changed") -> Event:
    return Event(eid, T0 + timedelta(seconds=second), "s", "LAB-01", etype, sev, "u1")


def fd(
    plugin: str,
    contributing: tuple[str, ...],
    context: tuple[str, ...] = (),
    signal: SignalType = SignalType.NONE,
) -> Finding:
    return Finding(
        plugin, "1.0.0", "u1", "LAB-01", Signal(signal), contributing, context, (), "d", (), "i"
    )


def seq(
    contributing: tuple[str, ...], context: tuple[str, ...] = (), plugin: str = "Seq"
) -> Finding:
    return fd(plugin, contributing, context, SignalType.SEQUENCE)


def relations(events: list[Event], findings: list[Finding]) -> list[tuple[str, str, str, object]]:
    """(plugin of a, plugin of b, type, gap or shared ids) in the engine's order."""
    result = correlate(events, findings)
    return [
        (
            result.finding(r.finding_a).plugin_name,
            result.finding(r.finding_b).plugin_name,
            r.type.value,
            r.gap_seconds if r.gap_seconds is not None else r.shared_event_ids,
        )
        for r in result.relations
    ]


def test_union_find_has_no_recursion_on_a_deep_chain() -> None:
    """K-87: a parent chain far deeper than the recursion limit is resolved by a loop."""
    depth = sys.getrecursionlimit() * 50
    union = UnionFind(depth)
    union.parent = [max(k - 1, 0) for k in range(depth)]  # k -> k-1 -> ... -> 0
    assert union.find(depth - 1) == 0
    union.union(depth - 1, 0)  # already joined: no change
    assert union.find(depth // 2) == 0


def test_very_long_chain_of_repeated_critical_events() -> None:
    """60 000 critical events 1 minute apart: one incident, one relation per consecutive pair."""
    count = 60_000
    events = [ev(f"E{k:05d}", 60 * k, sev=4) for k in range(count)]
    findings = [fd("K", (e.event_id,)) for e in events]
    result = correlate(events, findings)
    assert len(result.incidents) == 1
    assert result.incidents[0].finding_nos == tuple(range(1, count + 1))
    assert len(result.relations) == count - 1
    assert {r.type for r in result.relations} == {REPEATED}


def test_relations_sorted_by_finding_pair_then_type() -> None:
    """K-55: T-52 shape: relation list is ordered by (a, b, type), not grouped by type."""
    events = [
        ev("F1", 0, etype="login_failed"),
        ev("S1", 60, sev=1, etype="login_success"),
        ev("K1", 120, sev=4),
        ev("K2", 360, sev=4),
    ]
    result = correlate(events, [fd("K", ("K2",)), fd("K", ("K1",)), seq(("S1",), ("F1",))])
    keys = [(r.finding_a, r.finding_b, list(RelationType).index(r.type)) for r in result.relations]
    assert keys == sorted(keys)
    # K1 is 60 s and K2 exactly 300 s after S1 (included); K1 -> K2 is 240 s.
    assert keys == [(1, 2, 1), (1, 3, 1), (2, 3, 2)]
    assert [r.type for r in result.relations] == [BEHAVIORAL, BEHAVIORAL, REPEATED]


def test_result_does_not_depend_on_input_order() -> None:
    events = [ev(f"E{k}", 100 * k, sev=4 if k % 3 else 2) for k in range(30)]
    findings = [fd(f"P{k % 4}", (e.event_id,)) for k, e in enumerate(events)]
    findings += [seq((f"E{k}",), (f"E{k - 1}",)) for k in range(1, 30, 5)]
    baseline = correlate(events, findings)
    rng = random.Random(7)
    for _ in range(10):
        rng.shuffle(events)
        rng.shuffle(findings)
        assert correlate(events, findings) == baseline


def test_behavioral_same_start_time_takes_larger_event_id() -> None:
    """K-85: two SEQUENCE starts in the same second; the larger event_id is the nearer one."""
    events = [ev("S1", 0, sev=1), ev("S2", 0, sev=1), ev("K", 60, sev=4)]
    result = relations(
        events, [seq(("S1",), plugin="A"), seq(("S2",), plugin="B"), fd("C", ("K",))]
    )
    assert [r for r in result if r[2] == BEHAVIORAL] == [("B", "C", BEHAVIORAL, Decimal(60))]


def test_behavioral_same_start_event_takes_first_finding() -> None:
    events = [ev("S1", 0, sev=1), ev("X", 1), ev("K", 60, sev=4)]
    findings = [seq(("S1",), ("X",), plugin="B"), seq(("S1",), plugin="A"), fd("C", ("K",))]
    result = relations(events, findings)
    assert [r for r in result if r[2] == BEHAVIORAL] == [("A", "C", BEHAVIORAL, Decimal(60))]


def test_behavioral_start_is_latest_contributing_event() -> None:
    """The start is the latest contributing event, whatever its event_type (user decision)."""
    events = [ev("A", 0, sev=1), ev("B", 200, sev=1), ev("K", 450, sev=4)]
    # From A the gap would be 450 s (> 300); from B, the latest contributing event, it is 250 s.
    assert relations(events, [seq(("A", "B")), fd("C", ("K",))]) == [
        ("Seq", "C", BEHAVIORAL, Decimal(250))
    ]


def test_behavioral_needs_strictly_later_and_at_most_300s() -> None:
    same = [ev("S", 0, sev=1), ev("K", 0, sev=4)]
    assert [r[2] for r in relations(same, [seq(("S",)), fd("C", ("K",))])] == [TEMPORAL]
    edge = [ev("S", 0, sev=1), ev("K", 300, sev=4)]
    assert [r[2] for r in relations(edge, [seq(("S",)), fd("C", ("K",))])] == [BEHAVIORAL]


def test_one_relation_per_pair_and_type_with_smallest_gap() -> None:
    """K-84: two consecutive critical pairs between the same findings give one relation."""
    events = [ev("A1", 0, sev=4), ev("B1", 100, sev=4), ev("A2", 150, sev=4)]
    assert relations(events, [fd("A", ("A1", "A2")), fd("B", ("B1",))]) == [
        ("A", "B", REPEATED, Decimal(50))
    ]


def test_shared_ids_only_where_contributing_in_one() -> None:
    events = [ev("X", 0), ev("C", 10), ev("Y", 20)]
    findings = [fd("A", ("X",), ("C", "Y")), fd("B", ("Y",), ("C",))]
    assert relations(events, findings) == [("A", "B", SHARED, ("Y",))]


def test_no_repeated_relation_for_pair_linked_by_shared_evidence() -> None:
    """K-86: a burst holding every critical event does not get repeated relations as well."""
    events = [ev(f"E{k}", 60 * k, sev=4, etype="login_failed") for k in range(3)]
    findings = [fd("Burst", ("E0", "E1", "E2"), signal=SignalType.NONE)]
    findings += [fd("K", (f"E{k}",)) for k in range(3)]
    kinds = sorted((r[2], r[0], r[1]) for r in relations(events, findings))
    assert kinds.count((SHARED, "Burst", "K")) == 3
    assert [k for k in kinds if k[0] == REPEATED] == [(REPEATED, "K", "K")] * 2


def test_repeated_links_every_holder_of_consecutive_events() -> None:
    """K-86: an event held by two findings links both to the next event's finding."""
    events = [ev("E1", 0, sev=4), ev("E2", 100, sev=4)]
    found = relations(events, [fd("A", ("E1",)), fd("B", ("E1",)), fd("C", ("E2",))])
    assert sorted((a, b, t) for a, b, t, _ in found) == [
        ("A", "B", SHARED),
        ("A", "C", REPEATED),
        ("B", "C", REPEATED),
    ]


def test_repeated_301_seconds_is_no_link() -> None:
    events = [ev("E1", 0, sev=4), ev("E2", 301, sev=4)]
    assert relations(events, [fd("A", ("E1",)), fd("B", ("E2",))]) == []


def test_temporal_endpoints_latest_and_earliest_findings() -> None:
    """K-88: A's finding with the latest evidence, B's with the earliest; gap from incidents."""
    # Two incidents, each joined by repeated critical events of its own event_type.
    events = [
        ev("A1", 0, sev=4, etype="x"),
        ev("A2", 50, sev=4, etype="x"),
        ev("B1", 100, sev=4, etype="y"),
        ev("B2", 350, sev=4, etype="y"),
    ]
    findings = [
        fd("Early", ("A1",)),
        fd("Late", ("A2",)),
        fd("First", ("B1",)),
        fd("Last", ("B2",)),
    ]
    result = correlate(events, findings)
    assert [inc.finding_nos for inc in result.incidents] == [(1, 2), (3, 4)]
    temporal = [r for r in relations(events, findings) if r[2] == TEMPORAL]
    assert temporal == [("Late", "First", TEMPORAL, Decimal(50))]


def test_numbers_follow_first_evidence_including_context() -> None:
    """K-89: a finding whose context starts earlier gets the smaller number."""
    events = [ev("C", 0), ev("X", 100), ev("Y", 50)]
    result = correlate(events, [fd("Z", ("Y",)), fd("A", ("X",), ("C",))])
    assert [f.plugin_name for f in result.findings] == ["A", "Z"]
    assert result.incidents[0].first_ts == T0


def test_gap_keeps_microseconds() -> None:
    events = [ev("E1", 0, sev=4), ev("E2", 1.5, sev=4)]
    result = correlate(events, [fd("A", ("E1",)), fd("B", ("E2",))])
    assert str(result.relations[0].gap_seconds) == "1.5"
    assert str(result.incidents[0].duration_seconds) == "1.5"


def test_other_actor_or_asset_is_never_related() -> None:
    a = ev("E1", 0, sev=4)
    b = Event("E2", T0 + timedelta(seconds=10), "s", "LAB-02", "file_changed", 4, "u1")
    finding_b = Finding(
        "B", "1.0.0", "u1", "LAB-02", Signal(SignalType.NONE), ("E2",), (), (), "d", (), "i"
    )
    result = correlate([a, b], [fd("A", ("E1",)), finding_b])
    assert len(result.incidents) == 2 and result.relations == ()


def test_gap_ignores_global_decimal_context() -> None:
    import decimal

    events = [ev("E1", 0, sev=4), ev("E2", 1.5, sev=4)]
    with decimal.localcontext(prec=1):
        gap = correlate(events, [fd("A", ("E1",)), fd("B", ("E2",))]).relations[0].gap_seconds
    assert str(gap) == "1.5"


def test_limit_comes_from_the_caller() -> None:
    """K-84: 400 s apart is no link with 300, a link with correlation_window_seconds = 600."""
    events = [ev("E1", 0, sev=4), ev("E2", 400, sev=4)]
    findings = [fd("A", ("E1",)), fd("B", ("E2",))]
    assert _correlate(events, findings, 300).relations == ()
    assert [r.type for r in _correlate(events, findings, 600).relations] == [REPEATED]
