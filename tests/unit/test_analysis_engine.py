"""Analysis Engine: order, validation of findings, plugin errors (K-13, K-36, K-81, K-82)."""

import itertools
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from prooftrail.analysis import PluginError, run_analysis
from prooftrail.config import AnalysisSettings
from prooftrail.domain import Event, Signal, SignalType, Window
from prooftrail.plugins.base import AnalysisPlugin
from prooftrail.plugins.critical_severity import CriticalSeverity
from prooftrail.plugins.failed_login_burst import FailedLoginBurst
from tests.unit.fake_plugins import SECRET, Good, Interrupts, Mutates, Raises, ReturnsTuple

CONFIG = AnalysisSettings(
    window_seconds=300,
    failed_login_threshold=3,
    correlation_window_seconds=300,
    file_change_window_seconds=60,
    file_change_threshold=20,
    escalation_window_seconds=300,
    escalation_min_sources=3,
    web_error_window_seconds=60,
    web_error_threshold=30,
    service_accounts=("www-data",),
    new_account_window_seconds=3600,
)
T0 = datetime(2026, 1, 1, 10, tzinfo=UTC)


def ev(
    eid: str, second: int, etype: str = "login_failed", sev: int = 2, actor: str = "u1"
) -> Event:
    return Event(eid, T0 + timedelta(seconds=second), "auth", "LAB-01", etype, sev, actor)


EVENTS = (ev("E1", 0), ev("E2", 60), ev("E3", 120, sev=4), ev("E4", 30, actor="u2", sev=4))


def test_plugin_exception_becomes_plugin_error_without_message() -> None:
    with pytest.raises(PluginError) as excinfo:
        run_analysis(EVENTS, [Raises()], CONFIG)
    err = excinfo.value
    assert (err.plugin_name, err.plugin_version, err.error_class) == (
        "Raises",
        "1.0.0",
        "ValueError",
    )
    assert SECRET not in str(err)
    assert err.__cause__ is None and err.__suppress_context__


def test_keyboard_interrupt_is_not_swallowed() -> None:
    with pytest.raises(KeyboardInterrupt):
        run_analysis(EVENTS, [Interrupts()], CONFIG)


def test_non_list_result_is_invalid() -> None:
    with pytest.raises(PluginError) as excinfo:
        run_analysis(EVENTS, [ReturnsTuple()], CONFIG)
    assert excinfo.value.error_class == "InvalidFindingError"


WINDOW_E1_E2 = Window("E1", "E2", T0, T0 + timedelta(seconds=60), 2)
INVALID: dict[str, dict[str, Any]] = {
    "wrong_name": {"plugin_name": "Other"},
    "wrong_version": {"plugin_version": "9"},
    "empty_actor": {"actor": ""},
    "no_contributing": {"contributing_event_ids": ()},
    "list_not_tuple": {"contributing_event_ids": ["E1"]},
    "unknown_event": {"contributing_event_ids": ("E1", "E99")},
    "other_actor_event": {"contributing_event_ids": ("E1", "E4")},
    "duplicate_id": {"contributing_event_ids": ("E1", "E1")},
    "contributing_and_context": {"contributing_event_ids": ("E1",), "context_event_ids": ("E1",)},
    "description_not_text": {"description": None},
    "missing_context_list": {"missing_context": ["x"]},
    "importance_empty": {"importance": " "},
    "importance_not_text": {"importance": None},
    "frequency_without_window": {"signal": Signal(SignalType.FREQUENCY, 2)},
    "frequency_wrong_n": {
        "signal": Signal(SignalType.FREQUENCY, 3),
        "contributing_event_ids": ("E1", "E2"),
        "windows": (WINDOW_E1_E2,),
    },
    "none_with_n": {"signal": Signal(SignalType.NONE, 1)},
    "signal_not_signal": {"signal": "none"},
    "window_outside_evidence": {"windows": (WINDOW_E1_E2,)},
    "window_wrong_time": {
        "contributing_event_ids": ("E1", "E2"),
        "windows": (Window("E1", "E2", T0, T0, 2),),
    },
    "window_reversed": {
        "contributing_event_ids": ("E1", "E2"),
        "windows": (Window("E2", "E1", T0 + timedelta(seconds=60), T0, 2),),
    },
    "contributing_unsorted": {"contributing_event_ids": ("E2", "E1")},
    "window_count_not_slice": {
        "signal": Signal(SignalType.FREQUENCY, 3),
        "contributing_event_ids": ("E1", "E2", "E3"),
        "windows": (Window("E1", "E2", T0, T0 + timedelta(seconds=60), 3),),
    },
    "window_end_in_context": {
        "signal": Signal(SignalType.FREQUENCY, 2),
        "contributing_event_ids": ("E1",),
        "context_event_ids": ("E2",),
        "windows": (WINDOW_E1_E2,),
    },
    "window_zero_count": {
        "contributing_event_ids": ("E1", "E2"),
        "windows": (Window("E1", "E2", T0, T0 + timedelta(seconds=60), 0),),
    },
}


@pytest.mark.parametrize("change", list(INVALID.values()), ids=list(INVALID))
def test_invalid_findings_are_plugin_errors(change: dict[str, Any]) -> None:
    plugin = Mutates()
    plugin.change = change
    with pytest.raises(PluginError) as excinfo:
        run_analysis(EVENTS, [plugin], CONFIG)
    assert excinfo.value.error_class == "InvalidFindingError"


def test_valid_frequency_finding_is_accepted() -> None:
    plugin = Mutates()
    plugin.change = {
        "signal": Signal(SignalType.FREQUENCY, 2),
        "contributing_event_ids": ("E1", "E2"),
        "windows": (WINDOW_E1_E2,),
    }
    assert len(run_analysis(EVENTS, [plugin], CONFIG)) == 1


def test_results_do_not_depend_on_plugin_or_event_order() -> None:
    """T-13 (plugins): every permutation of plugins and a reversed event list."""
    plugins: list[AnalysisPlugin] = [FailedLoginBurst(), CriticalSeverity(), Good()]
    baseline = run_analysis(EVENTS, plugins, CONFIG)
    for order in itertools.permutations(plugins):
        assert run_analysis(EVENTS, list(order), CONFIG) == baseline
        assert run_analysis(tuple(reversed(EVENTS)), list(order), CONFIG) == baseline


def test_findings_order() -> None:
    findings = run_analysis(EVENTS, [FailedLoginBurst(), CriticalSeverity()], CONFIG)
    assert [(f.actor, f.plugin_name, f.contributing_event_ids) for f in findings] == [
        ("u1", "FailedLoginBurst", ("E1", "E2", "E3")),
        ("u1", "CriticalSeverity", ("E3",)),
        ("u2", "CriticalSeverity", ("E4",)),
    ]
