"""Tests for MyMeter sensor entities."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from mymeter_api import ConsumptionRecord

from custom_components.mymeter.sensor import (
    MyMeterConsumptionSensor,
    MyMeterDailyConsumptionSensor,
    MyMeterLastReadingSensor,
)

NOW = datetime(2026, 11, 1, 18, tzinfo=UTC)
TIMEZONE = ZoneInfo("America/Chicago")


class FrozenDatetime(datetime):
    """Provide deterministic current time."""

    @classmethod
    def now(cls, tz=None):
        if tz is None:
            return NOW.replace(tzinfo=None)

        return NOW.astimezone(tz)


def record(timestamp, value, unit="gal"):
    return ConsumptionRecord(
        timestamp=timestamp,
        value=Decimal(str(value)) if value is not None else None,
        unit=unit,
        meter_id="meter-1",
    )


@pytest.fixture
def coordinator(monkeypatch):
    monkeypatch.setattr(
        "custom_components.mymeter.sensor.datetime",
        FrozenDatetime,
    )

    return SimpleNamespace(
        entry=SimpleNamespace(entry_id="test-entry"),
        meter=SimpleNamespace(
            name="Water meter",
            service=SimpleNamespace(name="Water"),
        ),
        usage_type=SimpleNamespace(unit="gal"),
        timezone=TIMEZONE,
        data=[],
        last_update_success=True,
    )


def test_hourly_consumption(coordinator):
    coordinator.data = [
        record(NOW - timedelta(hours=2), 5),
        record(NOW - timedelta(hours=1), 10),
        record(NOW, None),
    ]

    sensor = MyMeterConsumptionSensor(coordinator)

    assert sensor.native_value == 10
    assert sensor.native_unit_of_measurement == "gal"


def test_zero_is_valid_consumption(coordinator):
    coordinator.data = [
        record(NOW - timedelta(hours=1), 10),
        record(NOW, 0),
    ]

    sensor = MyMeterConsumptionSensor(coordinator)

    assert sensor.native_value == 0


def test_daily_consumption(coordinator):
    coordinator.data = [
        record(NOW - timedelta(days=1), 100),
        record(NOW - timedelta(hours=2), 5),
        record(NOW - timedelta(hours=1), 10),
        record(NOW, None),
    ]

    sensor = MyMeterDailyConsumptionSensor(coordinator)

    assert sensor.native_value == 15


def test_daily_consumption_respects_local_midnight(coordinator):
    coordinator.data = [
        record(datetime(2026, 11, 1, 4, tzinfo=UTC), 100),
        record(datetime(2026, 11, 1, 5, tzinfo=UTC), 5),
        record(datetime(2026, 11, 1, 6, tzinfo=UTC), 10),
    ]

    sensor = MyMeterDailyConsumptionSensor(coordinator)

    assert sensor.native_value == 15


def test_daylight_saving_repeated_hour(coordinator):
    first = datetime(2026, 11, 1, 1, tzinfo=TIMEZONE, fold=0)
    second = datetime(2026, 11, 1, 1, tzinfo=TIMEZONE, fold=1)

    coordinator.data = [
        record(first.astimezone(UTC), 10),
        record(second.astimezone(UTC), 20),
    ]

    sensor = MyMeterDailyConsumptionSensor(coordinator)

    assert sensor.native_value == 30


def test_last_reading(coordinator):
    timestamp = NOW - timedelta(hours=1)

    coordinator.data = [
        record(timestamp, 10),
        record(NOW, None),
    ]

    sensor = MyMeterLastReadingSensor(coordinator)

    assert sensor.native_value == timestamp
    assert sensor.native_unit_of_measurement is None


@pytest.mark.parametrize(
    "sensor_class",
    [
        MyMeterConsumptionSensor,
        MyMeterDailyConsumptionSensor,
        MyMeterLastReadingSensor,
    ],
)
def test_empty_data(coordinator, sensor_class):
    sensor = sensor_class(coordinator)

    assert sensor.native_value is None


@pytest.mark.parametrize(
    "sensor_class",
    [
        MyMeterConsumptionSensor,
        MyMeterDailyConsumptionSensor,
        MyMeterLastReadingSensor,
    ],
)
def test_missing_data(coordinator, sensor_class):
    coordinator.data = [record(NOW, None)]

    sensor = sensor_class(coordinator)

    assert sensor.native_value is None


def test_unit_fallback(coordinator):
    sensor = MyMeterConsumptionSensor(coordinator)

    assert sensor.native_unit_of_measurement == "gal"

    coordinator.usage_type = None

    assert sensor.native_unit_of_measurement is None


def test_availability(coordinator):
    sensor = MyMeterConsumptionSensor(coordinator)

    assert sensor.available

    coordinator.last_update_success = False

    assert not sensor.available

    coordinator.last_update_success = True

    assert sensor.available


@pytest.mark.parametrize(
    ("sensor_class", "key"),
    [
        (MyMeterConsumptionSensor, "hourly_consumption"),
        (MyMeterDailyConsumptionSensor, "daily_consumption"),
        (MyMeterLastReadingSensor, "last_reading"),
    ],
)
def test_entity_identity(coordinator, sensor_class, key):
    sensor = sensor_class(coordinator)

    assert sensor.unique_id == f"test-entry_{key}"

    assert sensor.device_info["identifiers"] == {
        ("mymeter", "test-entry"),
    }

    assert sensor.device_info["manufacturer"] == "MyMeter"
    assert sensor.device_info["name"] == "Water meter"
    assert sensor.device_info["model"] == "Water"


def test_sensor_requires_meter(coordinator):
    coordinator.meter = None

    with pytest.raises(ValueError, match="Meter"):
        MyMeterConsumptionSensor(coordinator)
