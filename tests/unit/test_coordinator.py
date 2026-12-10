"""Tests for the MyMeter data update coordinator."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import UpdateFailed
from mymeter_api import (
    AuthenticationError,
    ConsumptionRecord,
    Interval,
    Meter,
    MyMeterError,
    UsageType,
    UtilityService,
)

from custom_components.mymeter.coordinator import MyMeterCoordinator

NOW = datetime(2026, 11, 15, 18, tzinfo=UTC)
TIMEZONE = ZoneInfo("America/Chicago")

METER = Meter(
    id="meter-1",
    name="Water meter",
    service=UtilityService(id="water", name="Water"),
)

INTERVAL = Interval(id="hourly", name="Hourly")

USAGE = UsageType(
    id="consumption",
    name="Consumption",
    unit="gal",
)


class FrozenDatetime(datetime):
    """Provide deterministic current time."""

    @classmethod
    def now(cls, tz=None):
        if tz is None:
            return NOW.replace(tzinfo=None)

        return NOW.astimezone(tz)


def reading(hours, value, unit="gal"):
    """Create an hourly consumption record."""
    return ConsumptionRecord(
        timestamp=NOW + timedelta(hours=hours),
        value=Decimal(str(value)) if value is not None else None,
        unit=unit,
        meter_id=METER.id,
    )


@pytest.fixture
def coordinator(monkeypatch):
    """Create a coordinator without external network access."""
    client = MagicMock()
    client.authenticate = AsyncMock()
    client.get_meters = AsyncMock(return_value=[METER])
    client.get_intervals = AsyncMock(return_value=[INTERVAL])
    client.get_usage_types = AsyncMock(return_value=[USAGE])
    client.get_consumption = AsyncMock(return_value=[])
    client.close = AsyncMock()

    monkeypatch.setattr(
        "custom_components.mymeter.coordinator.datetime",
        FrozenDatetime,
    )

    instance = object.__new__(MyMeterCoordinator)

    instance.entry = SimpleNamespace(
        entry_id="test-entry",
        data={
            "url": "https://example.com",
            "remember_me": "test-cookie",
            "timezone": "America/Chicago",
            "meter_id": METER.id,
            "interval_id": INTERVAL.id,
            "usage_type_id": USAGE.id,
        },
        options={},
    )

    instance.timezone = TIMEZONE
    instance.history_days = 30
    instance.retention_days = 30
    instance.client = client
    instance.meter = None
    instance.interval = None
    instance.usage_type = None
    instance.last_update = None
    instance.data = None
    instance.statistics_task = None
    instance.closed = False

    return instance


async def test_setup_discovers_resources(coordinator):
    await coordinator._async_setup()

    assert coordinator.meter == METER
    assert coordinator.interval == INTERVAL
    assert coordinator.usage_type == USAGE

    coordinator.client.authenticate.assert_awaited_once()
    coordinator.client.get_meters.assert_awaited_once()
    coordinator.client.get_intervals.assert_awaited_once_with(METER)
    coordinator.client.get_usage_types.assert_awaited_once_with(METER)


@pytest.mark.parametrize(
    ("method", "message"),
    [
        ("get_meters", "meter"),
        ("get_intervals", "interval"),
        ("get_usage_types", "usage type"),
    ],
)
async def test_missing_resource(coordinator, method, message):
    getattr(coordinator.client, method).return_value = []

    with pytest.raises(UpdateFailed, match=message):
        await coordinator._async_setup()


async def test_setup_authentication_failure(coordinator):
    coordinator.client.authenticate.side_effect = AuthenticationError(
        "Authentication failed"
    )

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_setup()


async def test_setup_connection_failure(coordinator):
    coordinator.client.get_meters.side_effect = MyMeterError("Connection failed")

    with pytest.raises(UpdateFailed):
        await coordinator._async_setup()


@pytest.mark.parametrize("days", [30, 60, 90, 365])
async def test_initial_history_period(coordinator, days):
    coordinator.history_days = days
    coordinator.retention_days = days

    await coordinator._async_setup()
    await coordinator._async_update_data()

    today = NOW.astimezone(TIMEZONE).date()

    coordinator.client.get_consumption.assert_awaited_once_with(
        meter=METER,
        interval=INTERVAL,
        usage_type=USAGE,
        start=today - timedelta(days=days),
        end=today + timedelta(days=1),
    )


async def test_update_uses_thirty_day_lookback(coordinator):
    coordinator.history_days = 90
    coordinator.retention_days = 90
    coordinator.data = [reading(-1, 5)]

    await coordinator._async_setup()
    await coordinator._async_update_data()

    arguments = coordinator.client.get_consumption.call_args.kwargs

    assert arguments["start"] == (NOW.astimezone(TIMEZONE).date() - timedelta(days=30))


async def test_records_are_sorted_and_deduplicated(coordinator):
    await coordinator._async_setup()

    coordinator.client.get_consumption.return_value = [
        reading(-1, 3),
        reading(-3, 1),
        reading(-2, 2),
        reading(-1, 4),
    ]

    result = await coordinator._async_update_data()

    assert result == [
        reading(-3, 1),
        reading(-2, 2),
        reading(-1, 4),
    ]


async def test_missing_value_does_not_replace_valid_value(coordinator):
    await coordinator._async_setup()

    coordinator.data = [reading(-1, 10)]

    coordinator.client.get_consumption.return_value = [
        reading(-1, None),
        reading(0, 5),
    ]

    result = await coordinator._async_update_data()

    assert result == [
        reading(-1, 10),
        reading(0, 5),
    ]


async def test_corrected_value_replaces_existing_value(coordinator):
    await coordinator._async_setup()

    coordinator.data = [reading(-1, 10)]

    coordinator.client.get_consumption.return_value = [
        reading(-1, 7),
    ]

    assert await coordinator._async_update_data() == [
        reading(-1, 7),
    ]


async def test_old_records_are_removed(coordinator):
    await coordinator._async_setup()

    coordinator.data = [
        reading(-24 * 31, 100),
        reading(-24 * 29, 10),
    ]

    coordinator.client.get_consumption.return_value = [
        reading(-24 * 32, 200),
        reading(0, 5),
    ]

    assert await coordinator._async_update_data() == [
        reading(-24 * 29, 10),
        reading(0, 5),
    ]


async def test_invalid_records_are_discarded(coordinator):
    await coordinator._async_setup()

    coordinator.data = [reading(-1, 10)]

    coordinator.client.get_consumption.return_value = [
        reading(-1, -100),
        reading(-2, "NaN"),
        reading(-3, "Infinity"),
        reading(-4, "1e1000"),
        reading(0, 5),
    ]

    assert await coordinator._async_update_data() == [
        reading(-1, 10),
        reading(0, 5),
    ]


async def test_incompatible_unit_does_not_overwrite(coordinator):
    await coordinator._async_setup()

    coordinator.data = [reading(-1, 10)]

    coordinator.client.get_consumption.return_value = [
        reading(-1, 100, unit="L"),
    ]

    assert await coordinator._async_update_data() == [
        reading(-1, 10),
    ]


async def test_connection_failure_and_recovery(coordinator):
    await coordinator._async_setup()

    coordinator.data = [reading(-1, 10)]

    coordinator.client.get_consumption.side_effect = MyMeterError("Connection failed")

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert coordinator.data == [reading(-1, 10)]

    coordinator.client.get_consumption.side_effect = None
    coordinator.client.get_consumption.return_value = [
        reading(0, 5),
    ]

    assert await coordinator._async_update_data() == [
        reading(-1, 10),
        reading(0, 5),
    ]


async def test_update_authentication_failure(coordinator):
    await coordinator._async_setup()

    coordinator.client.get_consumption.side_effect = AuthenticationError(
        "Authentication failed"
    )

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_update_before_setup(coordinator):
    with pytest.raises(UpdateFailed, match="not initialized"):
        await coordinator._async_update_data()


async def test_close_releases_client(coordinator):
    await coordinator.async_close()

    assert coordinator.closed
    assert coordinator.statistics_task is None

    coordinator.client.close.assert_awaited_once()


async def test_close_is_idempotent(coordinator):
    await coordinator.async_close()
    await coordinator.async_close()

    coordinator.client.close.assert_awaited_once()


async def test_closed_coordinator_cannot_update(coordinator):
    await coordinator.async_close()

    with pytest.raises(UpdateFailed, match="closed"):
        await coordinator._async_update_data()


async def test_last_update_on_success(coordinator):
    await coordinator._async_setup()

    assert coordinator.last_update is None

    coordinator.client.get_consumption.return_value = [
        reading(-1, 10),
    ]

    await coordinator._async_update_data()

    assert coordinator.last_update == NOW


async def test_last_update_on_empty_response(coordinator):
    await coordinator._async_setup()

    coordinator.client.get_consumption.return_value = []

    result = await coordinator._async_update_data()

    assert result == []
    assert coordinator.last_update == NOW


async def test_last_update_preserved_on_failure(
    coordinator,
    monkeypatch,
):
    await coordinator._async_setup()

    await coordinator._async_update_data()

    first_update = coordinator.last_update
    later = NOW + timedelta(hours=1)

    monkeypatch.setattr(
        f"{__name__}.NOW",
        later,
    )

    coordinator.client.get_consumption.side_effect = MyMeterError("Connection failed")

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert coordinator.last_update == first_update

    coordinator.client.get_consumption.side_effect = None

    await coordinator._async_update_data()

    assert coordinator.last_update == later


async def test_last_update_preserved_on_authentication_failure(
    coordinator,
):
    await coordinator._async_setup()
    await coordinator._async_update_data()

    first_update = coordinator.last_update

    coordinator.client.get_consumption.side_effect = AuthenticationError(
        "Authentication failed"
    )

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()

    assert coordinator.last_update == first_update


async def test_month_start_retained_on_day_31(
    coordinator,
    monkeypatch,
):
    monkeypatch.setattr(
        f"{__name__}.NOW",
        datetime(2026, 12, 31, 18, tzinfo=UTC),
    )

    await coordinator._async_setup()

    first_reading = ConsumptionRecord(
        timestamp=datetime(2026, 12, 1, 6, tzinfo=UTC),
        value=Decimal("10"),
        unit="gal",
        meter_id=METER.id,
    )

    coordinator.client.get_consumption.return_value = [
        first_reading,
    ]

    result = await coordinator._async_update_data()

    assert result == [first_reading]

    assert (
        coordinator.client.get_consumption.call_args.kwargs["start"]
        == datetime(2026, 12, 1).date()
    )
