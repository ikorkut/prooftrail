"""SourceEscalation: severity rises step by step across different sources (K-125, §6.9).

A chain is e_1 ... e_k of one actor and asset: time and severity strictly rise, every event
has another source (compared with casefold; the report keeps the original spelling), at
least ``escalation_min_sources`` events, and t_k - t_1 <= ``escalation_window_seconds``.
Severity 0 is not a step, so k <= 4. Events in between neither break a chain nor count.

Chains share no event and do not depend on row order:

1. End candidates are taken by (-severity, timestamp, event_id).
2. For an unused end, the longest chain of unused events is chosen; ties are compared from
   the end backwards, the larger (timestamp, event_id) wins.
3. Its events become used.

When this finishes no valid chain can be built from the unused events. It is not the largest
possible number of chains; that is a deliberate choice (K-125).

Per level only the latest event of each of 4 sources needs to be tried (§6.9: the rest of a
chain has at most 3 sources). ``LatestBySource`` answers that in O(log n), so the whole run
is O(n log n) even when every event is in one window and in two sources.
"""

from bisect import bisect_left
from collections.abc import Sequence
from datetime import datetime, timedelta

from prooftrail.domain import Event, Finding, Signal, SignalType, seconds_between
from prooftrail.plugins.base import PluginConfig
from prooftrail.plugins.latest_by_source import LatestBySource
from prooftrail.plugins.windows import group_by_actor_asset

LEVELS = (1, 2, 3, 4)  # severity 0 is information, not a step (K-125)
CANDIDATES = 4  # the other events of a chain hold at most 3 sources

Key = tuple[datetime, str]


def _key(event: Event) -> Key:
    return (event.timestamp, event.event_id)


class SourceEscalation:
    name = "SourceEscalation"
    version = "1.0.0"
    importance = (
        "Belirli bir sürede, farklı kaynaklarda, severity'si yükselen bir olay dizisi gözlendi. "
        "Bu, kötü niyetli bir işlemin doğrulandığı anlamına gelmez; yetki ya da etki genişlemesine "
        "de olağan bir iş akışına da işaret edebilir."
    )
    missing_context: tuple[str, ...] = (
        "Kaynakların severity ölçeklerinin karşılaştırılabilir olup olmadığı bilinmiyor.",
        "Olayların aynı oturuma ya da kişiye ait olup olmadığı bilinmiyor.",
    )

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        window = timedelta(seconds=config.escalation_window_seconds)
        findings: list[Finding] = []
        for (actor, asset_id), group in group_by_actor_asset(events).items():
            for chain in find_chains(group, window, config.escalation_min_sources):
                findings.append(
                    Finding(
                        plugin_name=self.name,
                        plugin_version=self.version,
                        actor=actor,
                        asset_id=asset_id,
                        signal=Signal(SignalType.SEQUENCE),
                        contributing_event_ids=tuple(e.event_id for e in chain),
                        context_event_ids=(),
                        windows=(),
                        description=describe(chain),
                        missing_context=self.missing_context,
                        importance=self.importance,
                    )
                )
        return findings


def find_chains(
    events: Sequence[Event], window: timedelta, min_sources: int
) -> list[tuple[Event, ...]]:
    """Chains of one actor/asset; ``events`` sorted by (timestamp, event_id)."""
    steps = [e for e in events if e.severity in LEVELS]
    if len({e.source.casefold() for e in steps}) < min_sources:
        return []  # cheap exit: not enough sources at all
    levels = {level: [e for e in steps if e.severity == level] for level in LEVELS}
    times = {level: [e.timestamp for e in items] for level, items in levels.items()}
    trees = {
        level: LatestBySource([e.source.casefold() for e in items], CANDIDATES)
        for level, items in levels.items()
    }
    position = {e.event_id: k for items in levels.values() for k, e in enumerate(items)}
    used: set[str] = set()
    chains: list[tuple[Event, ...]] = []
    ends = sorted(
        (e for e in steps if e.severity >= min_sources),  # a chain of k needs severity >= k
        key=lambda e: (-e.severity, e.timestamp, e.event_id),
    )
    for end in ends:
        if end.event_id in used:
            continue
        search = _Search(end, levels, times, trees, window, min_sources)
        chain = search.best()
        if chain is None:
            continue
        chains.append(chain)
        for event in chain:
            used.add(event.event_id)
            trees[event.severity].mark_used(position[event.event_id])
    return sorted(chains, key=lambda c: _key(c[0]))


class _Search:
    """The best chain that ends at ``end``: longest, then larger keys from the end backwards.

    A depth-first search walks back from the end. At every step the candidates (the latest
    unused event of up to 4 sources on each lower level, in the window, strictly earlier)
    are tried latest first, so complete chains of one length are met in the tie-break order.
    It stops at the first chain of the greatest possible length and skips branches that
    cannot become longer than the best one found.
    """

    def __init__(
        self,
        end: Event,
        levels: dict[int, list[Event]],
        times: dict[int, list[datetime]],
        trees: dict[int, LatestBySource],
        window: timedelta,
        min_sources: int,
    ) -> None:
        self._levels, self._times, self._trees = levels, times, trees
        self._start = end.timestamp - window
        self._min = min_sources
        self._end = end
        self._longest = end.severity  # one event per level 1..severity at most
        self._best: tuple[Event, ...] | None = None

    def best(self) -> tuple[Event, ...] | None:
        self._walk([self._end])
        return self._best

    def _walk(self, back: list[Event]) -> bool:
        """``back`` is the chain from its end backwards; True when nothing better can exist."""
        if len(back) >= self._min:
            chain = tuple(reversed(back))
            if self._best is None or _rank(chain) > _rank(self._best):
                self._best = chain
            if len(self._best) == self._longest:
                return True
        top = back[-1]
        if self._best is not None and len(back) + top.severity - 1 <= len(self._best):
            return False  # even one event per remaining level would not be longer
        taken = {e.source.casefold() for e in back}
        candidates: list[tuple[Key, Event]] = []
        for level in range(top.severity - 1, 0, -1):
            lo = bisect_left(self._times[level], self._start)
            hi = bisect_left(self._times[level], top.timestamp)  # strictly earlier
            if lo >= hi:
                continue
            for k in self._trees[level].latest(lo, hi):
                event = self._levels[level][k]
                if event.source.casefold() not in taken:
                    candidates.append((_key(event), event))
        for _, event in sorted(candidates, key=lambda c: c[0], reverse=True):
            if self._walk([*back, event]):
                return True
        return False


def _rank(chain: tuple[Event, ...]) -> tuple[int, list[Key]]:
    return (len(chain), [_key(e) for e in reversed(chain)])


def describe(chain: tuple[Event, ...]) -> str:
    """Says which behaviour the score comes from; sources keep their original spelling."""
    seconds = str(seconds_between(chain[0].timestamp, chain[-1].timestamp)).replace(".", ",")
    sources = " → ".join(e.source for e in chain)
    severities = " → ".join(str(e.severity) for e in chain)
    return (
        f"Kaynaklar arası tırmanma: {seconds} sn içinde {sources}, severity {severities}. "
        "Bu dizi sıra sinyali (Q) verir."
    )
