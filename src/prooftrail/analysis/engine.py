"""Analysis Engine: run plugins in a fixed order and check their findings (K-13, K-36, K-81).

Events reach plugins sorted by (timestamp, event_id); plugins run sorted by name; findings
are returned in a fixed order, so the result depends neither on row nor on plugin order (T-13).
"""

from collections.abc import Mapping, Sequence
from itertools import pairwise

from prooftrail.domain import Event, Finding, Signal, SignalType, Window
from prooftrail.plugins.base import AnalysisPlugin, PluginConfig


class PluginError(Exception):
    """A plugin raised an exception or returned an invalid finding (PLUGIN_ERROR, K-36).

    Carries only the plugin's name, version and the exception class. The original message may
    hold event data, so it is never kept, logged or chained (K-18, K-82).
    """

    def __init__(self, plugin_name: str, plugin_version: str, error_class: str) -> None:
        super().__init__(f"{plugin_name} {plugin_version}: {error_class}")
        self.plugin_name = plugin_name
        self.plugin_version = plugin_version
        self.error_class = error_class


class InvalidFindingError(Exception):
    """Used as the error class when a plugin returns a finding that breaks K-81."""


def run_analysis(
    events: Sequence[Event], plugins: Sequence[AnalysisPlugin], config: PluginConfig
) -> tuple[Finding, ...]:
    ordered = tuple(sorted(events, key=lambda e: (e.timestamp, e.event_id)))
    index = {event.event_id: event for event in ordered}
    findings: list[Finding] = []
    for plugin in sorted(plugins, key=lambda p: p.name):
        try:
            result = plugin.analyze(ordered, config)
        except Exception as exc:  # not BaseException: Ctrl+C and SystemExit pass through
            raise PluginError(plugin.name, plugin.version, type(exc).__name__) from None
        if not isinstance(result, list) or not all(
            isinstance(f, Finding) and _is_valid(f, plugin, index) for f in result
        ):
            raise PluginError(plugin.name, plugin.version, InvalidFindingError.__name__)
        findings.extend(result)
    return tuple(sorted(findings, key=lambda f: _order_key(f, index)))


def _order_key(finding: Finding, index: Mapping[str, Event]) -> tuple[object, ...]:
    """(actor, asset_id, first contributing time, plugin_name, first contributing id, ...)."""
    first = min((index[e] for e in finding.contributing_event_ids), key=_event_key)
    return (
        finding.actor,
        finding.asset_id,
        first.timestamp,
        finding.plugin_name,
        first.event_id,
        finding.contributing_event_ids,
        finding.context_event_ids,
    )


def _event_key(event: Event) -> tuple[object, ...]:
    return (event.timestamp, event.event_id)


def _is_valid(finding: Finding, plugin: AnalysisPlugin, index: Mapping[str, Event]) -> bool:
    """K-81: the rules a finding must meet; any failure is a PLUGIN_ERROR."""
    if finding.plugin_name != plugin.name or finding.plugin_version != plugin.version:
        return False
    if not all(isinstance(v, str) and v for v in (finding.actor, finding.asset_id)):
        return False
    if not isinstance(finding.description, str) or not _str_tuple(finding.missing_context):
        return False
    if not isinstance(finding.importance, str) or not finding.importance.strip():  # K-114
        return False
    contributing, context = finding.contributing_event_ids, finding.context_event_ids
    if not _str_tuple(contributing) or not _str_tuple(context) or not contributing:
        return False
    evidence = contributing + context
    if len(set(evidence)) != len(evidence):  # duplicates, or contributing ∩ context (K-13)
        return False
    for event_id in evidence:
        event = index.get(event_id)
        if event is None or (event.actor, event.asset_id) != (finding.actor, finding.asset_id):
            return False
    keys = [_event_key(index[event_id]) for event_id in contributing]
    if any(a >= b for a, b in pairwise(keys)):  # contributing sorted by (time, id), K-90
        return False
    position = {event_id: k for k, event_id in enumerate(contributing)}  # built once
    if not isinstance(finding.windows, tuple) or not all(
        isinstance(w, Window) and _window_ok(w, position, index) for w in finding.windows
    ):
        return False
    return _signal_ok(finding.signal, finding.windows)


def _str_tuple(value: object) -> bool:
    return isinstance(value, tuple) and all(isinstance(v, str) for v in value)


def _window_ok(window: Window, position: Mapping[str, int], index: Mapping[str, Event]) -> bool:
    """Ends are contributing events; count = contributing events from first to last (K-90)."""
    start = position.get(window.first_event_id)
    end = position.get(window.last_event_id)
    if start is None or end is None or start > end:
        return False
    if type(window.count) is not int or window.count != end - start + 1:
        return False
    first, last = index[window.first_event_id], index[window.last_event_id]
    return window.first_ts == first.timestamp and window.last_ts == last.timestamp


def _signal_ok(signal: object, windows: tuple[Window, ...]) -> bool:
    if not isinstance(signal, Signal) or not isinstance(signal.type, SignalType):
        return False
    if signal.type is SignalType.FREQUENCY:
        return (
            bool(windows)
            and type(signal.n) is int
            and signal.n == max(window.count for window in windows)
        )
    return signal.n is None
