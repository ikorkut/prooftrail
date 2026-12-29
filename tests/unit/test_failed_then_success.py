"""FailedThenSuccessfulLogin details beyond the fixtures (K-08, §6.4)."""

from datetime import UTC, datetime, timedelta

from prooftrail.analysis import run_analysis
from prooftrail.config import AnalysisSettings
from prooftrail.domain import Event
from prooftrail.plugins.failed_then_success import FailedThenSuccessfulLogin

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


def ev(eid: str, second: int, etype: str, asset: str = "LAB-01") -> Event:
    sev = 1 if etype == "login_success" else 2
    return Event(eid, T0 + timedelta(seconds=second), "auth", asset, etype, sev, "u1")


def run(*events: Event) -> list[tuple[tuple[str, ...], tuple[str, ...]]]:
    findings = run_analysis(events, [FailedThenSuccessfulLogin()], CONFIG)
    return [(f.contributing_event_ids, f.context_event_ids) for f in findings]


F, S = "login_failed", "login_success"


def test_basic_sequence() -> None:
    """T-04 shape: context is the failed logins in [L - 300, L]."""
    assert run(ev("F1", 0, F), ev("F2", 60, F), ev("F3", 120, F), ev("S1", 180, S)) == [
        (("S1",), ("F1", "F2", "F3"))
    ]


def test_only_first_success_per_chain() -> None:
    events = [ev("F1", 0, F), ev("F2", 60, F), ev("F3", 120, F), ev("S1", 180, S), ev("S2", 200, S)]
    assert run(*events) == [(("S1",), ("F1", "F2", "F3"))]


def test_success_more_than_300s_after_last_failure() -> None:
    assert run(ev("F1", 0, F), ev("F2", 60, F), ev("F3", 120, F), ev("S1", 421, S)) == []
    assert run(ev("F1", 0, F), ev("F2", 60, F), ev("F3", 120, F), ev("S1", 420, S)) != []


def test_latest_qualifying_candidate_is_taken() -> None:
    """F4 at 200 s qualifies ([-100 s, 200 s] holds F1-F4), so it is L; context grows to F4."""
    events = [ev("F1", 0, F), ev("F2", 60, F), ev("F3", 120, F), ev("F4", 200, F), ev("S1", 250, S)]
    assert run(*events) == [(("S1",), ("F1", "F2", "F3", "F4"))]


def test_non_qualifying_latest_candidate_falls_back() -> None:
    """The last failure before s does not qualify on its own window; an earlier one does."""
    events = [ev("F1", 0, F), ev("F2", 10, F), ev("F3", 20, F), ev("F4", 400, F), ev("S1", 410, S)]
    # Candidates for S1 (110..410): F4 at 400 -> [100, 400] holds only F4: does not qualify.
    # F1-F3 are outside [110, 410): no finding.
    assert run(*events) == []


def test_separate_chains_each_get_a_finding() -> None:
    events = [
        ev("A1", 0, F), ev("A2", 60, F), ev("A3", 120, F), ev("S1", 180, S),
        ev("B1", 1000, F), ev("B2", 1060, F), ev("B3", 1120, F), ev("S2", 1180, S),
    ]  # fmt: skip
    assert [c for c, _ in run(*events)] == [("S1",), ("S2",)]


def test_other_asset_failures_do_not_count() -> None:
    events = [ev("F1", 0, F), ev("F2", 60, F), ev("F3", 120, F, asset="LAB-02"), ev("S1", 180, S)]
    assert run(*events) == []
