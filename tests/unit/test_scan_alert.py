"""ScanAlert (K-129, §6.11)."""

import random
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from prooftrail.analysis import run_analysis
from prooftrail.config import load_config
from prooftrail.correlation import correlate
from prooftrail.domain import Event, SignalType
from prooftrail.plugins.scan_alert import ScanAlert
from prooftrail.risk import assess
from tests.support import ROOT

SETTINGS = load_config(ROOT / "config.toml").analysis
T0 = datetime(2026, 1, 1, 10, tzinfo=UTC)


def ev(
    eid: str, second: float, severity: int = 2, asset: str = "LAB-01", actor: str = "a1"
) -> Event:
    return Event(
        eid, T0 + timedelta(seconds=second), "network", asset, "scan_detected", severity, actor
    )


def findings(events: list[Event]) -> list[tuple[str, str, tuple[str, ...], str]]:
    found = run_analysis(events, [ScanAlert()], SETTINGS)
    assert all(f.signal.type is SignalType.NONE and not f.windows for f in found)
    return [(f.actor, f.asset_id, f.contributing_event_ids, f.description) for f in found]


def test_one_alert_is_enough() -> None:
    assert findings([ev("S1", 0)]) == [("a1", "LAB-01", ("S1",), "1 tarama uyarısı.")]


def test_one_finding_per_actor_and_asset_whatever_the_time() -> None:
    events = [
        ev("S1", 0),
        ev("S2", 86_400 * 3),
        ev("S3", 5, asset="LAB-02"),
        ev("S4", 5, actor="a2"),
    ]
    assert findings(events) == [
        ("a1", "LAB-01", ("S1", "S2"), "2 tarama uyarısı."),
        ("a1", "LAB-02", ("S3",), "1 tarama uyarısı."),
        ("a2", "LAB-01", ("S4",), "1 tarama uyarısı."),
    ]


def test_only_scan_detected_counts() -> None:
    for other in ("Scan_Detected", "scan", "suricata:2024364", "wazuh:5706", "wazuh:31151"):
        assert findings([replace(ev("S1", 0), event_type=other)]) == []


def test_large_count_is_written_with_a_dot() -> None:
    events = [ev(f"S{k:05d}", k) for k in range(1200)]
    ((_, _, ids, text),) = findings(events)
    assert len(ids) == 1200 and text == "1.200 tarama uyarısı."


def test_score_comes_only_from_the_highest_severity() -> None:
    for severity, expected in ((1, "17.50"), (2, "35.00"), (3, "52.50")):
        events = [ev("S1", 0, severity), *(ev(f"L{k}", k + 1, 1) for k in range(50))]
        found = run_analysis(events, [ScanAlert()], SETTINGS)
        correlation = correlate(events, found, SETTINGS.correlation_window_seconds)
        (incident,) = assess(events, correlation).incidents
        assert incident.score == Decimal(expected)


def test_row_order_does_not_change_the_result() -> None:
    events = [ev(f"S{k}", k % 7, asset=f"LAB-0{k % 3}") for k in range(30)]
    expected = findings(events)
    rng = random.Random(129)
    for _ in range(10):
        rng.shuffle(events)
        assert findings(events) == expected


def test_texts_name_ordinary_causes_and_the_internet_limit() -> None:
    plugin = ScanAlert()
    text = plugin.importance + " ".join(plugin.missing_context)
    assert all(w in text for w in ("Yetkili", "envanter", "İnternete açık", "gürültülü"))
