"""Tests for MyMeter sensor entities."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from mymeter_api import ConsumptionRecord

from custom_components.mymeter.sensor import (
    MyMeterLastReadingSensor,
    MyMeterLastUpdateSensor,
    MyMeterMonthlyConsumptionSensor,
)

NOW = datetime(2026, 11, 15, 18, tzinfo=UTC)
TIMEZONE = ZoneInfo("America/Chicago")


class FrozenDatetime(datetime):
    """Provide deterministic current time."""

    @classmethod
    def now(cls, tz=None):
        if tz is None:
            return NOW.replace(tzinfo=None)

        return NOW.astimezone(tz)


def record(timestamp, value, unit="gal", meter_id="meter-1"):
    """Create a consumption record."""
    return ConsumptionRecord(
        timestamp=timestamp,
        value=Decimal(str(value)) if value is not None else None,
        unit=unit,
        meter_id=meter_id,
    )


@pytest.fixture
def coordinator(monkeypatch):
    """Create a sensor coordinator."""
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
        last_update=None,
        last_update_success=True,
    )


def test_monthly_consumption(coordinator):
    coordinator.data = [
        record(datetime(2026, 10, 31, 12, tzinfo=UTC), 100),
        record(datetime(2026, 11, 1, 12, tzinfo=UTC), 5),
        record(datetime(2026, 11, 2, 12, tzinfo=UTC), 10),
        record(NOW - timedelta(hours=1), 20),
        record(NOW, None),
    ]

    sensor = MyMeterMonthlyConsumptionSensor(coordinator)

    assert sensor.native_value == 35
    assert sensor.native_unit_of_measurement == "gal"
    assert sensor.device_class == SensorDeviceClass.WATER
    assert sensor.state_class == SensorStateClass.TOTAL


def test_monthly_consumption_respects_local_midnight(coordinator):
    coordinator.data = [
        record(datetime(2026, 11, 1, 4, tzinfo=UTC), 100),
        record(datetime(2026, 11, 1, 5, tzinfo=UTC), 5),
        record(datetime(2026, 11, 1, 6, tzinfo=UTC), 10),
    ]

    sensor = MyMeterMonthlyConsumptionSensor(coordinator)

    assert sensor.native_value == 15
    assert sensor.last_reset == datetime(2026, 11, 1, 5, tzinfo=UTC)


def test_month_rollover(coordinator, monkeypatch):
    coordinator.data = [
        record(datetime(2026, 11, 1, 5, tzinfo=UTC), 10),
        record(datetime(2026, 12, 1, 5, tzinfo=UTC), 20),
        record(datetime(2026, 12, 1, 6, tzinfo=UTC), None),
    ]

    monkeypatch.setattr(
        f"{__name__}.NOW",
        datetime(2026, 12, 1, 5, tzinfo=UTC),
    )

    sensor = MyMeterMonthlyConsumptionSensor(coordinator)

    assert sensor.native_value == 30

    monkeypatch.setattr(
        f"{__name__}.NOW",
        datetime(2026, 12, 1, 6, tzinfo=UTC),
    )

    assert sensor.native_value is None

    coordinator.data[-1] = record(
        datetime(2026, 12, 1, 6, tzinfo=UTC),
        7,
    )

    assert sensor.native_value == 7
    assert sensor.last_reset == datetime(2026, 12, 1, 6, tzinfo=UTC)


def test_31_day_month(coordinator, monkeypatch):
    monkeypatch.setattr(
        f"{__name__}.NOW",
        datetime(2026, 12, 31, 23, tzinfo=UTC),
    )

    coordinator.data = [
        record(datetime(2026, 12, 1, 6, tzinfo=UTC), 10),
        record(datetime(2026, 12, 15, 12, tzinfo=UTC), 20),
        record(datetime(2026, 12, 31, 22, tzinfo=UTC), 30),
    ]

    sensor = MyMeterMonthlyConsumptionSensor(coordinator)

    assert sensor.native_value == 60


def test_daylight_saving_repeated_hour(coordinator):
    first = datetime(2026, 11, 1, 1, tzinfo=TIMEZONE, fold=0)
    second = datetime(2026, 11, 1, 1, tzinfo=TIMEZONE, fold=1)

    coordinator.data = [
        record(first.astimezone(UTC), 10),
        record(second.astimezone(UTC), 20),
    ]

    sensor = MyMeterMonthlyConsumptionSensor(coordinator)

    assert sensor.native_value == 30


def test_zero_is_valid_consumption(coordinator):
    coordinator.data = [
        record(NOW - timedelta(hours=1), 0),
        record(NOW, None),
    ]

    sensor = MyMeterMonthlyConsumptionSensor(coordinator)

    assert sensor.native_value == 0


def test_missing_current_month_data(coordinator):
    coordinator.data = [
        record(datetime(2026, 10, 31, 12, tzinfo=UTC), 10),
        record(NOW, None),
    ]

    sensor = MyMeterMonthlyConsumptionSensor(coordinator)

    assert sensor.native_value is None


def test_future_records_are_excluded(coordinator):
    coordinator.data = [
        record(NOW, 10),
        record(NOW + timedelta(hours=1), 100),
    ]

    sensor = MyMeterMonthlyConsumptionSensor(coordinator)

    assert sensor.native_value == 10


def test_corrected_consumption(coordinator):
    coordinator.data = [
        record(NOW - timedelta(hours=1), 10),
        record(NOW, 20),
    ]

    sensor = MyMeterMonthlyConsumptionSensor(coordinator)

    assert sensor.native_value == 30

    coordinator.data[-1] = record(NOW, 5)

    assert sensor.native_value == 15


@pytest.mark.parametrize(
    ("service", "unit", "device_class"),
    [
        ("Water", "gal", SensorDeviceClass.WATER),
        ("Water", "L", SensorDeviceClass.WATER),
        ("Electricity", "kWh", SensorDeviceClass.ENERGY),
        ("Natural Gas", "ft³", SensorDeviceClass.GAS),
        ("Other", "L", SensorDeviceClass.VOLUME),
        ("Other", "custom", None),
    ],
)
def test_device_class(coordinator, service, unit, device_class):
    coordinator.meter.service.name = service
    coordinator.usage_type.unit = unit
    coordinator.data = [record(NOW, 10, unit)]

    sensor = MyMeterMonthlyConsumptionSensor(coordinator)

    assert sensor.device_class == device_class
    assert sensor.native_unit_of_measurement == unit
    assert sensor.native_value == 10


def test_inconsistent_units(coordinator):
    coordinator.data = [
        record(NOW - timedelta(hours=1), 10, "gal"),
        record(NOW, 20, "L"),
    ]

    sensor = MyMeterMonthlyConsumptionSensor(coordinator)

    assert sensor.native_value is None


def test_last_reading(coordinator):
    timestamp = NOW - timedelta(hours=1)

    coordinator.data = [
        record(timestamp, 10),
        record(NOW, None),
    ]

    sensor = MyMeterLastReadingSensor(coordinator)

    assert sensor.native_value == timestamp
    assert sensor.native_unit_of_measurement is None
    assert sensor.device_class == SensorDeviceClass.TIMESTAMP
    assert sensor.entity_category == EntityCategory.DIAGNOSTIC
    assert sensor.state_class is None

    coordinator.data[-1] = record(NOW, 0)

    assert sensor.native_value == NOW


def test_last_update(coordinator):
    sensor = MyMeterLastUpdateSensor(coordinator)

    assert sensor.native_value is None

    coordinator.last_update = NOW

    assert sensor.native_value == NOW
    assert sensor.native_unit_of_measurement is None
    assert sensor.device_class == SensorDeviceClass.TIMESTAMP
    assert sensor.entity_category == EntityCategory.DIAGNOSTIC
    assert sensor.state_class is None

    coordinator.last_update = NOW + timedelta(hours=1)

    assert sensor.native_value == NOW + timedelta(hours=1)


def test_last_update_is_independent_of_readings(coordinator):
    coordinator.data = []
    coordinator.last_update = NOW

    reading = MyMeterLastReadingSensor(coordinator)
    update = MyMeterLastUpdateSensor(coordinator)
    monthly = MyMeterMonthlyConsumptionSensor(coordinator)

    assert reading.native_value is None
    assert update.native_value == NOW
    assert monthly.native_value is None


@pytest.mark.parametrize(
    "sensor_class",
    [
        MyMeterMonthlyConsumptionSensor,
        MyMeterLastReadingSensor,
        MyMeterLastUpdateSensor,
    ],
)
def test_empty_data(coordinator, sensor_class):
    sensor = sensor_class(coordinator)

    assert sensor.native_value is None


def test_unit_fallback(coordinator):
    sensor = MyMeterMonthlyConsumptionSensor(coordinator)

    assert sensor.native_unit_of_measurement == "gal"

    coordinator.usage_type = None

    assert sensor.native_unit_of_measurement is None


@pytest.mark.parametrize(
    "sensor_class",
    [
        MyMeterMonthlyConsumptionSensor,
        MyMeterLastReadingSensor,
        MyMeterLastUpdateSensor,
    ],
)
def test_availability(coordinator, sensor_class):
    sensor = sensor_class(coordinator)

    assert sensor.available

    coordinator.last_update_success = False

    assert not sensor.available

    coordinator.last_update_success = True

    assert sensor.available


@pytest.mark.parametrize(
    ("sensor_class", "key"),
    [
        (MyMeterMonthlyConsumptionSensor, "monthly_consumption"),
        (MyMeterLastReadingSensor, "last_reading"),
        (MyMeterLastUpdateSensor, "last_update"),
    ],
)
def test_entity_identity(coordinator, sensor_class, key):
    sensor = sensor_class(coordinator)

    assert sensor.unique_id == f"test-entry_{key}"
    assert sensor.translation_key == key
    assert sensor.has_entity_name

    assert sensor.device_info["identifiers"] == {
        ("mymeter", "test-entry"),
    }

    assert sensor.device_info["manufacturer"] == "MyMeter"
    assert sensor.device_info["name"] == "Water meter"
    assert sensor.device_info["model"] == "Water"


def test_monthly_sensor_is_not_diagnostic(coordinator):
    sensor = MyMeterMonthlyConsumptionSensor(coordinator)

    assert sensor.entity_category is None


def test_multiple_meters(coordinator):
    coordinator.data = [record(NOW, 10)]

    other = SimpleNamespace(
        **vars(coordinator),
    )
    other.entry = SimpleNamespace(entry_id="other-entry")
    other.data = [
        record(NOW, 50, meter_id="meter-2"),
    ]

    first = MyMeterMonthlyConsumptionSensor(coordinator)
    second = MyMeterMonthlyConsumptionSensor(other)

    assert first.native_value == 10
    assert second.native_value == 50
    assert first.unique_id != second.unique_id
    assert first.device_info != second.device_info


def test_sensor_requires_meter(coordinator):
    coordinator.meter = None

    with pytest.raises(ValueError, match="Meter"):
        MyMeterMonthlyConsumptionSensor(coordinator)
