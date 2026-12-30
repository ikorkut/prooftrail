"""NewAccountPrivilege (K-139, §6.13) on hand-built events."""

import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from prooftrail.analysis import run_analysis
from prooftrail.config import load_config
from prooftrail.correlation import correlate
from prooftrail.domain import Event, SignalType
from prooftrail.plugins.new_account_privilege import NewAccountPrivilege
from prooftrail.risk import assess
from tests.support import ROOT

SETTINGS = load_config(ROOT / "config.toml").analysis
T0 = datetime(2026, 1, 1, 10, tzinfo=UTC)


def created(eid: str, actor: str, second: float = 0, asset: str = "LAB-01") -> Event:
    return Event(eid, T0 + timedelta(seconds=second), "auth", asset, "account_created", 3, actor)


def change(
    eid: str, actor: str, second: float, asset: str = "LAB-01", kind: str = "privilege_change"
) -> Event:
    return Event(eid, T0 + timedelta(seconds=second), "auth", asset, kind, 1, actor)


def findings(events: list[Event], window: int = 3600) -> list[tuple[str, tuple[str, ...], str]]:
    config = replace(SETTINGS, new_account_window_seconds=window)
    found = run_analysis(events, [NewAccountPrivilege()], config)
    assert all(f.signal.type is SignalType.SEQUENCE and not f.windows for f in found)
    out = []
    for f in found:
        assert f.context_event_ids and len(f.contributing_event_ids) == 1
        out.append((f.contributing_event_ids[0], f.context_event_ids, f.description))
    return out


def test_the_default_window_is_one_hour() -> None:
    assert SETTINGS.new_account_window_seconds == 3600


def test_first_successful_change_after_the_creation_is_the_evidence() -> None:
    events = [
        created("C1", "webadmin"),
        change("P1", "webadmin", 158),
        change("P2", "webadmin", 300),
    ]
    assert findings(events) == [
        ("P1", ("C1",), "Hesap açıldıktan 158 sn sonra ilk yetki değişikliği.")
    ]


def test_change_before_the_creation_or_at_the_same_instant_is_not_a_finding() -> None:
    assert findings([change("P1", "late", 0), created("C1", "late", 60)]) == []
    assert findings([created("C1", "same", 60), change("P1", "same", 60)]) == []


def test_other_asset_or_other_account_is_not_a_finding() -> None:
    assert findings([created("C1", "u1"), change("P1", "u1", 60, asset="LAB-02")]) == []
    assert findings([created("C1", "u1"), change("P1", "u2", 60)]) == []


def test_only_privilege_change_counts() -> None:
    # failed sudo and su are never privilege_change (K-130); other types do not count either
    for kind in ("login_success", "login_failed", "privilege_failed", "Privilege_change"):
        assert findings([created("C1", "u1"), change("P1", "u1", 60, kind=kind)]) == []


def test_window_end_is_included() -> None:
    assert findings([created("C1", "u1"), change("P1", "u1", 3600)])[0][0] == "P1"
    assert findings([created("C1", "u1"), change("P1", "u1", 3600.5)]) == []
    assert findings([created("C1", "u1"), change("P1", "u1", 3601)]) == []
    assert findings([created("C1", "u1"), change("P1", "u1", 10)], window=5) == []


def test_two_creations_before_one_change_give_one_finding_with_the_later() -> None:
    events = [created("C1", "u1"), created("C2", "u1", 30), change("P1", "u1", 60)]
    assert findings(events) == [
        ("P1", ("C2",), "Hesap açıldıktan 30 sn sonra ilk yetki değişikliği.")
    ]
    # recreated after its first change: a second finding with the next change
    events = [
        created("C1", "u1"),
        change("P1", "u1", 60),
        created("C2", "u1", 90),
        change("P2", "u1", 91.5),
    ]
    assert [f[:2] for f in findings(events)] == [("P1", ("C1",)), ("P2", ("C2",))]
    assert findings(events)[1][2] == "Hesap açıldıktan 1,5 sn sonra ilk yetki değişikliği."


def test_score_is_81_for_an_attacker_and_a_new_employee_alike() -> None:
    """S = 3/4 from the creation (context), Q = 1, F = 0: 100 * (1 - 0.475 * 0.4) = 81.00."""
    for account in ("webadmin", "yeni.calisan"):
        events = [created("C1", account), change("P1", account, 158)]
        found = run_analysis(events, [NewAccountPrivilege()], SETTINGS)
        correlation = correlate(events, found, SETTINGS.correlation_window_seconds)
        risk = assess(events, correlation)
        assert risk.standalone_scores == (Decimal("81.00"),)
        assert risk.incidents[0].score == Decimal("81.00")
    assert "yeni bir çalışan" in NewAccountPrivilege.importance.lower()
    assert "aynı puanı alır" in NewAccountPrivilege.importance


def test_the_texts_carry_no_score_because_severity_comes_from_the_data() -> None:
    """K-140: a severity 4 creation (a user's own CSV) scores 88,00, not 81,00; no text of the
    finding may name a score, or it would contradict the page."""
    events = [
        Event("C1", T0, "auth", "LAB-01", "account_created", 4, "webadmin"),
        change("P1", "webadmin", 158),
    ]
    found = run_analysis(events, [NewAccountPrivilege()], SETTINGS)
    risk = assess(events, correlate(events, found, SETTINGS.correlation_window_seconds))
    assert risk.incidents[0].score == Decimal("88.00")  # S = 1: 100 * (1 - 0.3 * 0.4)
    texts = (found[0].importance, found[0].description, *found[0].missing_context)
    assert not [t for t in texts if re.search(r"\d+,\d{2}|yüksek|orta|düşük", t)]
