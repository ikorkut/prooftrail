"""ServiceAccountPrivilege (K-130, §6.12)."""

import random
import tomllib
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from prooftrail.analysis import run_analysis
from prooftrail.config import load_config
from prooftrail.correlation import correlate
from prooftrail.domain import Event, SignalType
from prooftrail.plugins.service_account_privilege import ServiceAccountPrivilege
from prooftrail.risk import assess
from tests.support import ROOT

SETTINGS = load_config(ROOT / "config.toml").analysis
T0 = datetime(2026, 1, 1, 10, tzinfo=UTC)


def ev(eid: str, actor: str, second: float = 0, severity: int = 1, asset: str = "LAB-01") -> Event:
    return Event(
        eid, T0 + timedelta(seconds=second), "auth", asset, "privilege_change", severity, actor
    )


def findings(events: list[Event]) -> list[tuple[str, str, tuple[str, ...], str]]:
    found = run_analysis(events, [ServiceAccountPrivilege()], SETTINGS)
    assert all(f.signal.type is SignalType.NONE and not f.windows for f in found)
    return [(f.actor, f.asset_id, f.contributing_event_ids, f.description) for f in found]


def test_the_default_list_holds_known_service_accounts_and_no_people() -> None:
    names = set(SETTINGS.service_accounts)
    assert {"www-data", "apache", "nginx", "nobody", "daemon", "mysql", "postgres"} <= names
    assert not names & {"root", "admin", "jhall", "ubuntu", "kali"}
    docker = tomllib.loads((ROOT / "docker/config.toml").read_text(encoding="utf-8"))
    assert tuple(docker["analysis"]["service_accounts"]) == SETTINGS.service_accounts


def test_service_account_change_is_a_finding_a_person_is_not() -> None:
    events = [ev("P1", "www-data"), ev("P2", "jhall", 18), ev("P3", "root", 20)]
    assert findings(events) == [
        ("www-data", "LAB-01", ("P1",), "Servis hesabıyla 1 ayrıcalık değişikliği.")
    ]


def test_names_are_compared_exactly() -> None:
    for other in ("WWW-DATA", "www", "www-data ", "data:jhall", "www-data2"):
        assert findings([ev("P1", other)]) == []


def test_only_privilege_change_counts() -> None:
    for other in ("login_success", "Privilege_Change", "wazuh:5402", "wazuh:5501"):
        assert findings([replace(ev("P1", "www-data"), event_type=other)]) == []


def test_one_finding_per_actor_and_asset_whatever_the_time() -> None:
    events = [ev("P1", "nginx"), ev("P2", "nginx", 86_400), ev("P3", "nginx", 5, asset="LAB-02")]
    assert findings(events) == [
        ("nginx", "LAB-01", ("P1", "P2"), "Servis hesabıyla 2 ayrıcalık değişikliği."),
        ("nginx", "LAB-02", ("P3",), "Servis hesabıyla 1 ayrıcalık değişikliği."),
    ]


def test_the_list_comes_from_the_settings() -> None:
    own = replace(SETTINGS, service_accounts=("deploy-bot",))
    found = run_analysis(
        [ev("P1", "deploy-bot"), ev("P2", "www-data")], [ServiceAccountPrivilege()], own
    )
    assert [f.actor for f in found] == ["deploy-bot"]


def test_score_is_the_source_severity_only() -> None:
    """Severity 1 (Wazuh level 3 for su and sudo) gives 17,50; nothing raises it."""
    for severity, expected in ((1, "17.50"), (2, "35.00"), (4, "70.00")):
        events = [ev("P1", "www-data", 0, severity)]
        found = run_analysis(events, [ServiceAccountPrivilege()], SETTINGS)
        correlation = correlate(events, found, SETTINGS.correlation_window_seconds)
        (incident,) = assess(events, correlation).incidents
        assert incident.score == Decimal(expected)


def test_row_order_does_not_change_the_result() -> None:
    events = [
        ev(f"P{k}", ("www-data", "nobody", "jo")[k % 3], k, asset=f"L{k % 2}") for k in range(30)
    ]
    expected = findings(events)
    rng = random.Random(130)
    for _ in range(10):
        rng.shuffle(events)
        assert findings(events) == expected


def test_texts_name_ordinary_causes_and_the_score_limit() -> None:
    plugin = ServiceAccountPrivilege()
    text = plugin.importance + " ".join(plugin.missing_context)
    assert all(w in text for w in ("bakım betiği", "dağıtım aracı", "severity", "düşük kalır"))
