"""Shared body of the "many events of one type" rules (MassFileChange, WebErrorBurst; K-128).

For one event type, per actor and asset, it uses FailedLoginBurst's window (K-28):
W_i = {e : t_i <= t_e <= t_i + window}. Each chain of kept windows is one FREQUENCY finding,
with n the densest window. Only the type, window, threshold and title change between rules.
"""

from collections.abc import Callable, Sequence
from typing import Protocol

from prooftrail.domain import Event, Finding, Signal, SignalType
from prooftrail.plugins.windows import find_bursts, group_by_actor_asset


class BurstPlugin(Protocol):
    """Attributes and texts a burst rule gives (``name`` to ``importance``)."""

    name: str
    version: str
    importance: str
    missing_context: tuple[str, ...]


def burst_findings(
    plugin: BurstPlugin,
    events: Sequence[Event],
    event_type: str,
    window: int,
    threshold: int,
    describe: Callable[[int, int, int], str],
) -> list[Finding]:
    """``describe(window, n, window_count)`` is the finding's short title."""
    findings: list[Finding] = []
    for (actor, asset_id), matching in group_by_actor_asset(events, event_type).items():
        for burst in find_bursts(matching, window, threshold):
            findings.append(
                Finding(
                    plugin_name=plugin.name,
                    plugin_version=plugin.version,
                    actor=actor,
                    asset_id=asset_id,
                    signal=Signal(SignalType.FREQUENCY, burst.n),
                    contributing_event_ids=tuple(e.event_id for e in burst.events),
                    context_event_ids=(),
                    windows=burst.windows,
                    description=describe(window, burst.n, len(burst.windows)),
                    missing_context=plugin.missing_context,
                    importance=plugin.importance,
                )
            )
    return findings


def window_note(text: str, window_count: int) -> str:
    """FailedLoginBurst's note for chained windows (K-113), so n is not read as the whole."""
    if window_count > 1:
        text += f" (en yoğun pencere; toplam {window_count:,} pencere)".replace(",", ".")
    return text + "."
