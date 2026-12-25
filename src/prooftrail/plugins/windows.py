"""Shared window helpers for plugins (K-28, K-52).

For each event i the window is W_i = {e : t_i <= t_e <= t_i + window}. Two pointers move only
forward, so the work is O(n) after sorting. A window is kept if it holds at least ``threshold``
events and its last index moved past the last kept window's; otherwise it is a subset.
Kept windows that share an event (new i <= previous j) form one chain.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta

from prooftrail.domain import Event, Window


@dataclass(frozen=True, slots=True)
class Burst:
    """One chain of kept windows and the events it covers, in (timestamp, event_id) order."""

    events: tuple[Event, ...]
    windows: tuple[Window, ...]

    @property
    def n(self) -> int:
        """Event count of the densest window (K-28)."""
        return max(window.count for window in self.windows)


def group_by_actor_asset(
    events: Iterable[Event], event_type: str | None = None
) -> dict[tuple[str, str], list[Event]]:
    """Events per (actor, asset_id), each list in (timestamp, event_id) order; keys sorted."""
    groups: dict[tuple[str, str], list[Event]] = defaultdict(list)
    for event in events:
        if event_type is None or event.event_type == event_type:
            groups[(event.actor, event.asset_id)].append(event)
    return {
        key: sorted(groups[key], key=lambda e: (e.timestamp, e.event_id)) for key in sorted(groups)
    }


def find_bursts(events: list[Event], window_seconds: int, threshold: int) -> list[Burst]:
    """Chains of kept windows over ``events`` (one actor/asset, sorted, one event type)."""
    span = timedelta(seconds=window_seconds)
    count_total = len(events)
    bursts: list[Burst] = []
    chain_start = -1
    chain_windows: list[Window] = []
    last_j = -1
    j = 0
    for i in range(count_total):
        j = max(j, i)
        limit = events[i].timestamp + span
        while j + 1 < count_total and events[j + 1].timestamp <= limit:
            j += 1
        count = j - i + 1
        if count < threshold or j <= last_j:
            continue  # too small, or a subset of the last kept window
        window = Window(
            first_event_id=events[i].event_id,
            last_event_id=events[j].event_id,
            first_ts=events[i].timestamp,
            last_ts=events[j].timestamp,
            count=count,
        )
        if chain_windows and i <= last_j:
            chain_windows.append(window)
        else:
            if chain_windows:
                bursts.append(Burst(tuple(events[chain_start : last_j + 1]), tuple(chain_windows)))
            chain_start, chain_windows = i, [window]
        last_j = j
    if chain_windows:
        bursts.append(Burst(tuple(events[chain_start : last_j + 1]), tuple(chain_windows)))
    return bursts
