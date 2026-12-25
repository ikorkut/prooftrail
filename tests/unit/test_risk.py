"""Risk Engine details beyond the expected files (K-13, K-30…K-34, K-91…K-94)."""

import decimal
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from prooftrail.correlation import correlate as _correlate
from prooftrail.domain import (
    ComponentEvidence,
    CorrelationResult,
    Event,
    Finding,
    Signal,
    SignalType,
    Window,
)
from prooftrail.risk import (
    RISK_MODEL_VERSION,
    RiskEvidenceError,
    assess,
    frequency_value,
    level_for,
    risk_score,
    validate_evidence,
)

T0 = datetime(2026, 1, 1, 10, tzinfo=UTC)
NONE = Signal(SignalType.NONE)


def correlate(events: list[Event], findings: list[Finding]) -> CorrelationResult:
    """The repository default limit, 300 s (config.toml)."""
    return _correlate(events, findings, 300)


def ev(eid: str, second: int, sev: int = 2) -> Event:
    return Event(eid, T0 + timedelta(seconds=second), "s", "LAB-01", "x", sev, "u1")


def fd(
    contributing: tuple[str, ...],
    context: tuple[str, ...] = (),
    signal: Signal = NONE,
    windows: tuple[Window, ...] = (),
    plugin: str = "P",
) -> Finding:
    return Finding(
        plugin, "1.0.0", "u1", "LAB-01", signal, contributing, context, windows, "d", (), "i"
    )


EVENTS = [ev("E1", 0), ev("E2", 60), ev("E3", 120, sev=4), ev("E4", 180)]
INDEX = {e.event_id: e for e in EVENTS}
GOOD = ComponentEvidence(Decimal("0.5"), ("E1",), ())


@pytest.mark.parametrize(
    ("component", "name", "message"),
    [
        (ComponentEvidence(Decimal(1), ("E1", "E1"), ()), "S", "repeated"),
        (ComponentEvidence(Decimal(1), ("E1",), ("E2", "E1")), "Q", "both contributing"),
        (ComponentEvidence(Decimal(1), ("E99",), ()), "F", "outside this analysis"),
        (ComponentEvidence(Decimal(1), ("E4",), ()), "S", "not in this incident"),
        (ComponentEvidence(Decimal(1), ("E1",), ("E2",)), "F", "context must be empty"),
    ],
    ids=["repeated", "contributing_and_context", "outside_analysis", "other_incident", "f_context"],
)
def test_evidence_violations_are_program_errors(
    component: ComponentEvidence, name: str, message: str
) -> None:
    """T-50…T-53 (validation part): the job outcome (INTERNAL_ERROR) belongs to session 3."""
    with pytest.raises(RiskEvidenceError, match=message) as excinfo:
        validate_evidence({"E1", "E2", "E3"}, INDEX, {"S": GOOD, name: component})
    assert "E9" not in str(excinfo.value) and "E1" not in str(excinfo.value)


def test_valid_evidence_passes() -> None:
    q = ComponentEvidence(Decimal(1), ("E3",), ("E1", "E2"))
    validate_evidence({"E1", "E2", "E3"}, INDEX, {"S": GOOD, "F": GOOD, "Q": q})


def burst(window: Window) -> Finding:
    return fd(
        ("E1", "E2", "E3"), signal=Signal(SignalType.FREQUENCY, window.count), windows=(window,)
    )


def test_f_window_inconsistent_with_evidence_is_last_safeguard() -> None:
    """K-90 / K-92: the engine refuses this first; the Risk Engine refuses it too."""
    bad = Window("E1", "E2", T0, T0 + timedelta(seconds=60), 3)  # 2 events, count 3
    correlation = correlate(EVENTS, [burst(bad)])
    with pytest.raises(RiskEvidenceError, match="F: window count"):
        assess(EVENTS, correlation)
    outside = Window("E1", "E4", T0, T0 + timedelta(seconds=180), 3)
    with pytest.raises(RiskEvidenceError, match="F: window end"):
        assess(EVENTS, correlate(EVENTS, [burst(outside)]))


def test_f_takes_densest_then_earliest_window() -> None:
    events = [ev(f"E{k}", 60 * k) for k in range(1, 6)]
    windows = (
        Window("E1", "E3", T0 + timedelta(seconds=60), T0 + timedelta(seconds=180), 3),
        Window("E3", "E5", T0 + timedelta(seconds=180), T0 + timedelta(seconds=300), 3),
    )
    finding = fd(
        tuple(f"E{k}" for k in range(1, 6)), signal=Signal(SignalType.FREQUENCY, 3), windows=windows
    )
    risk = assess(events, correlate(events, [finding]))
    assert risk.incidents[0].f == ComponentEvidence(Decimal("0.5"), ("E1", "E2", "E3"), ())


def test_q_context_excludes_q_contributing() -> None:
    """K-93: a success that is another SEQUENCE finding's context stays contributing only."""
    events = [ev("F1", 0), ev("S1", 60, sev=1), ev("S2", 120, sev=1)]
    q1 = fd(("S1",), ("F1",), Signal(SignalType.SEQUENCE), plugin="A")
    q2 = fd(("S2",), ("S1",), Signal(SignalType.SEQUENCE), plugin="B")
    risk = assess(events, correlate(events, [q1, q2]))
    assert risk.incidents[0].q == ComponentEvidence(Decimal(1), ("S1", "S2"), ("F1",))


def test_s_counts_context_severity() -> None:
    """K-30: S uses all evidence, context included; contributing = events with that severity."""
    events = [ev("A", 0), ev("C", 30, sev=3)]
    risk = assess(events, correlate(events, [fd(("A",), ("C",))]))
    assert risk.incidents[0].s == ComponentEvidence(Decimal("0.75"), ("C",), ())


def test_standalone_uses_only_own_signal_and_events() -> None:
    """K-31: E01-E04 gives 51.25 for the burst and 74.00 for the sequence (§6.6)."""
    events = [ev("E1", 0), ev("E2", 60), ev("E3", 120), ev("E4", 180, sev=1)]
    window = Window("E1", "E3", T0, T0 + timedelta(seconds=120), 3)
    b = fd(
        ("E1", "E2", "E3"), signal=Signal(SignalType.FREQUENCY, 3), windows=(window,), plugin="B"
    )
    q = fd(("E4",), ("E1", "E2", "E3"), Signal(SignalType.SEQUENCE), plugin="Q")
    risk = assess(events, correlate(events, [q, b]))
    assert [str(s) for s in risk.standalone_scores] == ["51.25", "74.00"]
    assert str(risk.incidents[0].score) == "80.50"
    assert risk.risk_model_version == RISK_MODEL_VERSION == "1.0.0"


def test_result_ignores_global_decimal_context() -> None:
    """K-91: an explicit context; a changed global precision or rounding changes nothing."""
    expected = risk_score(Decimal("0.5"), frequency_value(4), Decimal(1))
    with decimal.localcontext(prec=3, rounding=decimal.ROUND_DOWN):
        assert risk_score(Decimal("0.5"), frequency_value(4), Decimal(1)) == expected
    assert str(expected) == "82.40"


def test_half_up_rounding() -> None:
    """K-33: S = 0.25, n = 3 gives exactly 38.125: HALF_UP 38.13 (HALF_EVEN would give 38.12)."""
    assert str(risk_score(Decimal("0.25"), frequency_value(3), Decimal(0))) == "38.13"


@pytest.mark.parametrize(
    ("score", "level"),
    [("0", "low"), ("39.99", "low"), ("40.00", "medium"), ("69.99", "medium"), ("70.00", "high"),
     ("100.00", "high")],
)  # fmt: skip
def test_levels(score: str, level: str) -> None:
    assert level_for(Decimal(score)).value == level


def test_order_does_not_change_scores() -> None:
    findings = [fd(("E3",), plugin="K"), fd(("E1", "E2"), ("E4",), plugin="A")]
    one = assess(EVENTS, correlate(EVENTS, findings))
    two = assess(list(reversed(EVENTS)), correlate(list(reversed(EVENTS)), findings[::-1]))
    assert one == two


def test_frequency_value_needs_two_events() -> None:
    assert frequency_value(0) == frequency_value(1) == Decimal(0)
    assert frequency_value(3) == Decimal("0.5")
    assert frequency_value(5) == Decimal("0.75")
