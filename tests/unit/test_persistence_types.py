"""UtcText reading (K-50): fromisoformat behind an exact shape check (4. oturum, B2)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.dialects import sqlite

from prooftrail.domain import format_utc
from prooftrail.persistence.types import UtcText, parse_utc_text

STRPTIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"  # the earlier implementation


@pytest.mark.parametrize(
    "text",
    [
        "2026-01-01T00:00:00.000000Z",
        "2026-12-31T23:59:59.999999Z",
        "2024-02-29T12:30:45.123456Z",  # leap day
        "0001-01-01T00:00:00.000000Z",
        "9999-12-31T23:59:59.999999Z",
    ],
)
def test_valid_k50_text_reads_as_before(text: str) -> None:
    value = parse_utc_text(text)
    assert value == datetime.strptime(text, STRPTIME_FORMAT).replace(tzinfo=UTC)
    assert value.tzinfo is UTC
    assert format_utc(value) == text


def test_same_result_as_strptime_over_many_values() -> None:
    start = datetime(2025, 12, 31, 23, 0, tzinfo=UTC)
    for k in range(0, 3 * 86_400, 997):
        text = format_utc(start + timedelta(seconds=k, microseconds=k * 37 % 1_000_000))
        old = datetime.strptime(text, STRPTIME_FORMAT).replace(tzinfo=UTC)
        new = parse_utc_text(text)
        assert new == old and new.tzinfo is UTC and format_utc(new) == text


@pytest.mark.parametrize(
    "text",
    [
        "2026-01-01 00:00:00.000000Z",  # space for T: fromisoformat alone accepts it
        "2026-01-01t00:00:00.000000Z",  # lowercase t
        "2026-01-01T00:00:00.000000z",  # lowercase z
        "2026-01-01T00:00:00.000000",  # no Z
        "2026-01-01T00:00:00.000000+00:00",  # offset instead of Z
        "2026-01-01T00:00:00Z",  # no fraction
        "2026-01-01T00:00:00.00000Z",  # 5 fraction digits
        "2026-01-01T00:00:00.0000000Z",  # 7 fraction digits
        "2026-01-01T00:00:00,000000Z",  # comma for the dot
        "2026/01/01T00:00:00.000000Z",  # other date separator
        "2026-01-01T00-00-00.000000Z",  # other time separator
        "20260101T000000.000000Z",  # basic ISO format
        "2026-1-01T00:00:00.0000000Z",  # unpadded month, same length
        "2026-01-01T0:00:00.0000000Z",  # unpadded hour, same length
        "+026-01-01T00:00:00.000000Z",  # sign in the year
        "2026-01-01T00:00:0٣.000000Z",  # non-ASCII digit (Arabic-Indic three)
        " 2026-01-01T00:00:00.00000Z",  # leading space, same length
        "2026-01-01T00:00:00.000000Z\n",  # trailing newline
        "2026-13-01T00:00:00.000000Z",  # month 13: right shape, rejected by range
        "2026-02-30T00:00:00.000000Z",  # 30 February
        "2026-01-01T24:00:00.000000Z",  # hour 24: fromisoformat alone gives the next midnight
        "2026-01-01T00:60:00.000000Z",  # minute 60
        "",
    ],
)
def test_malformed_text_is_rejected(text: str) -> None:
    with pytest.raises(ValueError):
        parse_utc_text(text)


def test_column_type_reads_none_and_text() -> None:
    column = UtcText()
    dialect = sqlite.dialect()
    assert column.process_result_value(None, dialect) is None
    read = column.process_result_value("2026-01-01T10:00:00.000000Z", dialect)
    assert read == datetime(2026, 1, 1, 10, tzinfo=UTC)
    with pytest.raises(ValueError):
        column.process_result_value("2026-01-01 10:00:00.000000Z", dialect)
