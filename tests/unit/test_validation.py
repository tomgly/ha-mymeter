"""Tests for MyMeter consumption validation."""

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from mymeter_api import ConsumptionRecord

from custom_components.mymeter.validation import (
    validate_record,
    validate_timestamp,
    validate_value,
)

H0 = datetime(2026, 11, 1, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "value",
    [
        Decimal("0"),
        Decimal("1"),
        Decimal("0.001"),
        Decimal("123456.789"),
    ],
)
def test_valid_consumption(value):
    assert validate_value(value) == value


@pytest.mark.parametrize(
    "value",
    [
        Decimal("-1"),
        Decimal("-0.001"),
        Decimal("NaN"),
        Decimal("sNaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
        Decimal("1e1000"),
    ],
)
def test_invalid_consumption(value):
    with pytest.raises(ValueError):
        validate_value(value)


def test_utc_timestamp():
    assert validate_timestamp(H0) == H0


def test_timezone_normalization():
    local = datetime(
        2026,
        11,
        1,
        9,
        tzinfo=timezone(timedelta(hours=9)),
    )

    result = validate_timestamp(local)

    assert result == H0
    assert result.tzinfo is UTC


def test_naive_timestamp():
    with pytest.raises(ValueError, match="timezone"):
        validate_timestamp(H0.replace(tzinfo=None))


@pytest.mark.parametrize(
    "offset",
    [
        timedelta(minutes=1),
        timedelta(seconds=1),
        timedelta(microseconds=1),
    ],
)
def test_non_hour_aligned_timestamp(offset):
    with pytest.raises(ValueError, match="exact hour"):
        validate_timestamp(H0 + offset)


def test_daylight_saving_fall_back():
    chicago = ZoneInfo("America/Chicago")

    first = datetime(2026, 11, 1, 1, tzinfo=chicago, fold=0)

    second = datetime(2026, 11, 1, 1, tzinfo=chicago, fold=1)

    first_utc = validate_timestamp(first)
    second_utc = validate_timestamp(second)

    assert first_utc == datetime(2026, 11, 1, 6, tzinfo=UTC)
    assert second_utc == datetime(2026, 11, 1, 7, tzinfo=UTC)
    assert second_utc - first_utc == timedelta(hours=1)


def test_daylight_saving_spring_forward():
    chicago = ZoneInfo("America/Chicago")

    before = datetime(2026, 3, 8, 1, tzinfo=chicago)
    after = datetime(2026, 3, 8, 3, tzinfo=chicago)

    assert validate_timestamp(after) - validate_timestamp(before) == timedelta(hours=1)


@pytest.mark.parametrize("value", [None, Decimal(0), Decimal(5)])
def test_validate_record(value):
    record = ConsumptionRecord(
        timestamp=H0,
        value=value,
        unit="gal",
        meter_id="test-meter",
    )

    assert validate_record(record) == H0


def test_invalid_record():
    record = ConsumptionRecord(
        timestamp=H0,
        value=Decimal("-1"),
        unit="gal",
        meter_id="test-meter",
    )

    with pytest.raises(ValueError, match="Negative"):
        validate_record(record)
