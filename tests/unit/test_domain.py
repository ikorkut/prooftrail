"""Domain types (REQUIREMENTS §3, K-34, K-50)."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from prooftrail.domain import Counters, Event, RiskLevel, format_utc


def make(**overrides: object) -> Event:
    fields: dict[str, object] = {
        "event_id": "E1",
        "timestamp": datetime(2026, 1, 1, 10, tzinfo=UTC),
        "source": "auth",
        "asset_id": "LAB-01",
        "event_type": "login_failed",
        "severity": 2,
        "actor": "u1",
    }
    fields.update(overrides)
    return Event(**fields)  # type: ignore[arg-type]


def test_format_utc_always_six_fraction_digits() -> None:
    assert format_utc(datetime(2026, 1, 1, 10, tzinfo=UTC)) == "2026-01-01T10:00:00.000000Z"
    assert format_utc(datetime(1, 1, 1, tzinfo=UTC)) == "0001-01-01T00:00:00.000000Z"


def test_format_utc_rejects_non_utc() -> None:
    with pytest.raises(ValueError):
        format_utc(datetime(2026, 1, 1, 10, tzinfo=timezone(timedelta(hours=3))))


@pytest.mark.parametrize(
    "overrides",
    [
        {"timestamp": datetime(2026, 1, 1, 10)},
        {"timestamp": datetime(2026, 1, 1, 10, tzinfo=timezone(timedelta(hours=3)))},
        {"severity": 5},
        {"severity": -1},
    ],
)
def test_event_rejects_invalid_values(overrides: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        make(**overrides)


def test_event_canonical_fields() -> None:
    assert make().canonical_fields()["timestamp"] == "2026-01-01T10:00:00.000000Z"


def test_counters_total() -> None:
    assert Counters(1, 2, 3, 4, 5).total == 15


def test_risk_level_values() -> None:
    assert [level.value for level in RiskLevel] == ["low", "medium", "high"]
