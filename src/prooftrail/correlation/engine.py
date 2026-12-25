"""Correlation Engine (ARCHITECTURE §6.5; K-09…K-11, K-29, K-55, K-58…K-61, K-84…).

Findings are never compared pair by pair. Each rule uses its own index:

* shared_evidence: event -> findings holding it;
* behavioral_sequence: per actor/asset, SEQUENCE starts sorted by (time, id), searched with bisect;
* repeated_critical_behavior: per actor/asset/event_type, critical evidence sorted by (time, id),
  only consecutive events are compared;
* temporal_proximity: per actor/asset, incidents sorted by (first_ts, incident_no).

Merging relations are joined with an iterative union-find; every component is an incident.
All rules work inside one actor + asset_id only. The limit (300 s by default) is
``[analysis].correlation_window_seconds``, independent of ``window_seconds``; it is included (K-84).
"""

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime, timedelta
from decimal import Decimal
from itertools import pairwise

from prooftrail.domain import (
    CorrelationResult,
    Event,
    Finding,
    FindingRelation,
    Incident,
    RelationType,
    SignalType,
    seconds_between,
)

CRITICAL_SEVERITY = 4
_TYPE_ORDER = {relation_type: number for number, relation_type in enumerate(RelationType)}

EventKey = tuple[datetime, str]


class UnionFind:
    """Disjoint sets with union by size and path halving. No recursion (K-87)."""

    def __init__(self, size: int) -> None:
        self.parent = list(range(size))
        self.size = [1] * size

    def find(self, item: int) -> int:
        parent = self.parent
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    def union(self, a: int, b: int) -> None:
        root_a, root_b = self.find(a), self.find(b)
        if root_a == root_b:
            return
        if self.size[root_a] < self.size[root_b]:
            root_a, root_b = root_b, root_a
        self.parent[root_b] = root_a
        self.size[root_a] += self.size[root_b]


def correlate(
    events: Sequence[Event], findings: Sequence[Finding], window_seconds: int
) -> CorrelationResult:
    """Build relations, incidents and analysis-local numbers for validated findings.

    ``window_seconds`` is ``[analysis].correlation_window_seconds`` (K-84); no default, so a
    caller cannot bypass the configuration.
    """
    limit = timedelta(seconds=window_seconds)
    index = {event.event_id: event for event in events}
    items = list(findings)
    evidence = [
        _sorted_events(f.contributing_event_ids + f.context_event_ids, index) for f in items
    ]
    rank = _ranks(items, evidence)

    shared = _shared_evidence(items)
    behavioral = _behavioral_sequence(items, index, rank, limit)
    repeated = _repeated_critical(items, index, set(shared), limit)

    union = UnionFind(len(items))
    for pair in (*shared, *behavioral, *repeated):
        union.union(*pair)
    components: dict[int, list[int]] = defaultdict(list)
    for i in range(len(items)):
        components[union.find(i)].append(i)

    groups = sorted(
        components.values(),
        key=lambda members: (
            min(evidence[i][0].timestamp for i in members),
            items[members[0]].actor,
            items[members[0]].asset_id,
            min(rank[i] for i in members),
        ),
    )
    order: list[int] = []  # local finding index by finding number
    incident_of: list[int] = []
    for incident_no, members in enumerate(groups, start=1):
        for i in sorted(members, key=lambda i: rank[i]):
            order.append(i)
            incident_of.append(incident_no)
    number = {i: finding_no for finding_no, i in enumerate(order, start=1)}

    incidents = tuple(
        _incident(incident_no, sorted(number[i] for i in members), items, evidence, order)
        for incident_no, members in enumerate(groups, start=1)
    )

    relations: list[FindingRelation] = []
    for (i, j), event_ids in shared.items():
        ids = tuple(e.event_id for e in sorted((index[e] for e in event_ids), key=_key))
        relations.append(_relation(number[i], number[j], RelationType.SHARED_EVIDENCE, ids))
    for (i, j), gap in behavioral.items():
        relations.append(_relation(number[i], number[j], RelationType.BEHAVIORAL_SEQUENCE, gap=gap))
    for (i, j), gap in repeated.items():
        relations.append(
            _relation(number[i], number[j], RelationType.REPEATED_CRITICAL_BEHAVIOR, gap=gap)
        )
    relations.extend(_temporal_proximity(incidents, items, evidence, order, limit))
    relations.sort(key=lambda r: (r.finding_a, r.finding_b, _TYPE_ORDER[r.type]))

    return CorrelationResult(
        findings=tuple(items[i] for i in order),
        incident_of=tuple(incident_of),
        incidents=incidents,
        relations=tuple(relations),
    )


def _key(event: Event) -> EventKey:
    return (event.timestamp, event.event_id)


def _sorted_events(event_ids: tuple[str, ...], index: dict[str, Event]) -> list[Event]:
    return sorted((index[e] for e in event_ids), key=_key)


def _ranks(items: list[Finding], evidence: list[list[Event]]) -> list[int]:
    """Total order of findings (K-55, K-89): actor, asset, first evidence, plugin, first id, …"""

    def sort_key(i: int) -> tuple[object, ...]:
        f, first = items[i], evidence[i][0]
        n = -1 if f.signal.n is None else f.signal.n
        return (
            f.actor,
            f.asset_id,
            first.timestamp,
            f.plugin_name,
            first.event_id,
            f.contributing_event_ids,
            f.context_event_ids,
            f.plugin_version,
            f.signal.type.value,
            n,
            f.description,
        )

    rank = [0] * len(items)
    for position, i in enumerate(sorted(range(len(items)), key=sort_key)):
        rank[i] = position
    return rank


def _pair(i: int, j: int) -> tuple[int, int]:
    return (i, j) if i < j else (j, i)


def _keep_min(store: dict[tuple[int, int], Decimal], pair: tuple[int, int], gap: Decimal) -> None:
    if pair not in store or gap < store[pair]:
        store[pair] = gap


def _shared_evidence(items: list[Finding]) -> dict[tuple[int, int], set[str]]:
    """Shared event that is contributing in at least one of the two findings (K-29, K-84)."""
    holders: dict[str, list[tuple[int, bool]]] = defaultdict(list)
    for i, f in enumerate(items):
        for event_id in f.contributing_event_ids:
            holders[event_id].append((i, True))
        for event_id in f.context_event_ids:
            holders[event_id].append((i, False))
    shared: dict[tuple[int, int], set[str]] = defaultdict(set)
    for event_id, held in holders.items():
        for x in range(len(held)):
            for y in range(x + 1, len(held)):
                (i, contributing_i), (j, contributing_j) = held[x], held[y]
                if i != j and (contributing_i or contributing_j):
                    shared[_pair(i, j)].add(event_id)
    return dict(shared)


def _critical(items: list[Finding], index: dict[str, Event]) -> list[tuple[int, Event]]:
    """(finding, event) for every contributing event with severity 4; context never counts."""
    return [
        (i, index[event_id])
        for i, f in enumerate(items)
        for event_id in f.contributing_event_ids
        if index[event_id].severity == CRITICAL_SEVERITY
    ]


def _behavioral_sequence(
    items: list[Finding], index: dict[str, Event], rank: list[int], limit: timedelta
) -> dict[tuple[int, int], Decimal]:
    """Critical evidence t_s < t_e <= t_s + limit after the nearest preceding SEQUENCE start.

    Start = the latest contributing event of the SEQUENCE finding (by time, id). Plugin names
    and event types are not read. Same start time: larger event_id is nearer; same start event:
    the finding first in the total order (K-85).
    """
    starts: dict[tuple[str, str], dict[EventKey, int]] = defaultdict(dict)
    for i, f in enumerate(items):
        if f.signal.type is SignalType.SEQUENCE:
            start = max((index[e] for e in f.contributing_event_ids), key=_key)
            by_event = starts[(f.actor, f.asset_id)]
            if _key(start) not in by_event or rank[i] < rank[by_event[_key(start)]]:
                by_event[_key(start)] = i
    lookup = {
        group: (sorted(by_event), [by_event[k] for k in sorted(by_event)])
        for group, by_event in starts.items()
    }
    found: dict[tuple[int, int], Decimal] = {}
    for i, event in _critical(items, index):
        group = lookup.get((items[i].actor, items[i].asset_id))
        if group is None:
            continue
        keys, owners = group
        position = bisect_left(keys, (event.timestamp, "")) - 1  # strictly earlier time
        if position < 0:
            continue
        start_ts, _ = keys[position]
        j = owners[position]
        if j != i and event.timestamp - start_ts <= limit:
            _keep_min(found, _pair(i, j), seconds_between(start_ts, event.timestamp))
    return found


def _repeated_critical(
    items: list[Finding],
    index: dict[str, Event],
    shared_pairs: set[tuple[int, int]],
    limit: timedelta,
) -> dict[tuple[int, int], Decimal]:
    """Consecutive critical events of one event_type, <= limit apart, in different findings.

    Every finding holding the first event is linked to every finding holding the second; pairs
    already linked by shared_evidence are not written again (K-86).
    """
    holders: dict[tuple[str, str, str], dict[EventKey, list[int]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for i, event in _critical(items, index):
        holders[(event.actor, event.asset_id, event.event_type)][_key(event)].append(i)
    found: dict[tuple[int, int], Decimal] = {}
    for by_event in holders.values():
        keys = sorted(by_event)
        for previous, current in pairwise(keys):
            if current[0] - previous[0] > limit:
                continue
            gap = seconds_between(previous[0], current[0])
            for i in by_event[previous]:
                for j in by_event[current]:
                    if i != j and _pair(i, j) not in shared_pairs:
                        _keep_min(found, _pair(i, j), gap)
    return found


def _incident(
    incident_no: int,
    finding_nos: list[int],
    items: list[Finding],
    evidence: list[list[Event]],
    order: list[int],
) -> Incident:
    members = [order[k - 1] for k in finding_nos]
    first = items[members[0]]
    return Incident(
        incident_no=incident_no,
        actor=first.actor,
        asset_id=first.asset_id,
        finding_nos=tuple(finding_nos),
        first_ts=min(evidence[i][0].timestamp for i in members),
        last_ts=max(evidence[i][-1].timestamp for i in members),
        event_count=len({e.event_id for i in members for e in evidence[i]}),
    )


def _temporal_proximity(
    incidents: tuple[Incident, ...],
    items: list[Finding],
    evidence: list[list[Event]],
    order: list[int],
    limit: timedelta,
) -> list[FindingRelation]:
    """Time-adjacent incidents of one actor/asset, gap <= limit; does not merge (K-58, K-88)."""
    by_group: dict[tuple[str, str], list[Incident]] = defaultdict(list)
    for incident in incidents:
        by_group[(incident.actor, incident.asset_id)].append(incident)
    found: list[FindingRelation] = []
    for group in by_group.values():
        group.sort(key=lambda inc: (inc.first_ts, inc.incident_no))
        for a, b in pairwise(group):
            if b.first_ts - a.last_ts > limit:
                continue
            gap = seconds_between(a.last_ts, b.first_ts) if b.first_ts > a.last_ts else Decimal(0)
            latest = max(a.finding_nos, key=lambda k: (evidence[order[k - 1]][-1].timestamp, -k))
            earliest = min(b.finding_nos, key=lambda k: (evidence[order[k - 1]][0].timestamp, k))
            found.append(_relation(latest, earliest, RelationType.TEMPORAL_PROXIMITY, gap=gap))
    return found


def _relation(
    a: int,
    b: int,
    relation_type: RelationType,
    shared: tuple[str, ...] = (),
    gap: Decimal | None = None,
) -> FindingRelation:
    low, high = (a, b) if a < b else (b, a)
    return FindingRelation(
        finding_a=low,
        finding_b=high,
        type=relation_type,
        merges=relation_type is not RelationType.TEMPORAL_PROXIMITY,
        shared_event_ids=shared,
        gap_seconds=gap,
    )
