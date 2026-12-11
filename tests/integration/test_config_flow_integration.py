"""Integration tests for MyMeter configuration flows and reloads."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import (
    get_metadata,
    statistics_during_period,
)
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_USER,
    ConfigEntryState,
)
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from mymeter_api import (
    AuthenticationError,
    ConsumptionRecord,
    Interval,
    Meter,
    MyMeterError,
    UsageType,
    UtilityService,
)

from custom_components import mymeter
from custom_components.mymeter import config_flow, coordinator
from custom_components.mymeter.const import (
    CONF_HISTORY_DAYS,
    CONF_INTERVAL_ID,
    CONF_METER_ID,
    CONF_REMEMBER_ME,
    CONF_SCAN_INTERVAL,
    CONF_TIMEZONE,
    CONF_USAGE_TYPE_ID,
    DOMAIN,
)
from custom_components.mymeter.statistics import (
    async_wait_for_recorder,
    get_statistic_id,
)

METER = Meter(
    id="meter-1",
    name="Water meter",
    service=UtilityService(id="water", name="Water"),
)

HOURLY = Interval(id="hourly-1", name="Hourly")
DAILY = Interval(id="daily-1", name="Daily")

USAGE = UsageType(
    id="usage-1",
    name="Consumption",
    unit="gal",
)

USER_INPUT = {
    "url": "https://example.com/",
    CONF_REMEMBER_ME: "original-cookie",
    CONF_TIMEZONE: "America/Chicago",
}

ENTRY_DATA = {
    "url": "https://example.com",
    CONF_REMEMBER_ME: "original-cookie",
    CONF_TIMEZONE: "America/Chicago",
    CONF_METER_ID: METER.id,
    CONF_INTERVAL_ID: HOURLY.id,
    CONF_USAGE_TYPE_ID: USAGE.id,
}

UNIQUE_ID = "https://example.com:meter-1:usage-1"


@pytest.fixture
def custom_integrations_enabled():
    """Enable loading the MyMeter custom integration."""
    return True


@pytest.fixture
def api(monkeypatch):
    """Mock only the external MyMeter API client."""
    now = datetime.now(UTC).replace(
        minute=0,
        second=0,
        microsecond=0,
    )

    start = now - timedelta(hours=3)

    records = [
        ConsumptionRecord(
            timestamp=start + timedelta(hours=hour),
            value=Decimal(str(value)),
            unit="gal",
            meter_id=METER.id,
        )
        for hour, value in enumerate((10, 20, 5))
    ]

    state = {
        "records": records,
        "rejected_credentials": set(),
        "connection_failure": False,
        "clients": [],
    }

    def create_client(**kwargs):
        credentials = kwargs["remember_me"]

        instance = MagicMock()

        async def authenticate():
            if credentials in state["rejected_credentials"]:
                raise AuthenticationError("Invalid credentials")

            if state["connection_failure"]:
                raise MyMeterError("Connection failed")

        async def get_consumption(**kwargs):
            await authenticate()
            return list(state["records"])

        instance.authenticate = AsyncMock(side_effect=authenticate)

        instance.get_meters = AsyncMock(return_value=[METER])

        instance.get_intervals = AsyncMock(return_value=[DAILY, HOURLY])

        instance.get_usage_types = AsyncMock(return_value=[USAGE])

        instance.get_consumption = AsyncMock(side_effect=get_consumption)

        instance.close = AsyncMock()

        instance.__aenter__ = AsyncMock(return_value=instance)

        async def exit_client(*args):
            await instance.close()

        instance.__aexit__ = AsyncMock(side_effect=exit_client)

        state["clients"].append(instance)

        return instance

    factory = MagicMock(side_effect=create_client)

    monkeypatch.setattr(
        config_flow,
        "MyMeterClient",
        factory,
    )

    monkeypatch.setattr(
        coordinator,
        "MyMeterClient",
        factory,
    )

    return state


async def configure_meter(hass):
    """Complete the user configuration flow."""
    manager = hass.config_entries.flow

    result = await manager.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await manager.async_configure(
        result["flow_id"],
        USER_INPUT.copy(),
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "meter"

    result = await manager.async_configure(
        result["flow_id"],
        {CONF_METER_ID: METER.id},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "usage"

    result = await manager.async_configure(
        result["flow_id"],
        {CONF_USAGE_TYPE_ID: USAGE.id},
    )

    await hass.async_block_till_done()

    return result


async def create_entry(hass):
    """Create and load a real MyMeter configuration entry."""
    result = await configure_meter(hass)

    assert result["type"] is FlowResultType.CREATE_ENTRY

    entries = hass.config_entries.async_entries(DOMAIN)

    assert len(entries) == 1

    entry = entries[0]

    assert entry.state is ConfigEntryState.LOADED
    assert entry.data == ENTRY_DATA
    assert entry.unique_id == UNIQUE_ID

    task = entry.runtime_data.statistics_task

    if task is not None:
        await task

    await hass.async_block_till_done()

    return entry


async def read_statistics(hass, entry, start):
    """Read committed statistics from the real Recorder."""
    recorder = get_instance(hass)

    await async_wait_for_recorder(recorder)

    statistic_id = get_statistic_id(entry.entry_id)

    result = await recorder.async_add_executor_job(
        statistics_during_period,
        hass,
        start,
        start + timedelta(days=1),
        {statistic_id},
        "hour",
        None,
        {"state", "sum"},
    )

    return [
        (
            row["start"],
            row["state"],
            row["sum"],
        )
        for row in result.get(statistic_id, [])
    ]


def registry_identifiers(hass, entry):
    """Return the persistent entity and device registry identifiers."""
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)

    entities = er.async_entries_for_config_entry(
        entity_registry,
        entry.entry_id,
    )

    devices = dr.async_entries_for_config_entry(
        device_registry,
        entry.entry_id,
    )

    assert entities
    assert devices

    entity_ids = {
        (
            entity.entity_id,
            entity.unique_id,
            entity.device_id,
        )
        for entity in entities
    }

    device_ids = {
        (
            device.id,
            frozenset(device.identifiers),
        )
        for device in devices
    }

    return entity_ids, device_ids


async def test_create_config_entry(
    recorder_mock,
    hass,
    api,
):
    """Create and load an entry through the actual flow manager."""
    entry = await create_entry(hass)

    assert entry.title == "MyMeter Water meter"
    assert entry.domain == DOMAIN
    assert entry.unique_id == UNIQUE_ID
    assert entry.data == ENTRY_DATA

    instance = entry.runtime_data

    assert instance.meter == METER
    assert instance.interval == HOURLY
    assert instance.usage_type == USAGE

    assert instance.last_update_success
    assert not instance.closed

    assert instance.data == api["records"]

    registry_identifiers(hass, entry)

    rows = await read_statistics(
        hass,
        entry,
        api["records"][0].timestamp,
    )

    assert [row[1] for row in rows] == [10, 20, 5]
    assert [row[2] for row in rows] == [10, 30, 35]


async def test_duplicate_config_entry_is_rejected(
    recorder_mock,
    hass,
    api,
):
    """Reject duplicate meter and usage registrations."""
    entry = await create_entry(hass)

    original_id = entry.entry_id
    original_coordinator = entry.runtime_data
    original_data = dict(entry.data)

    result = await configure_meter(hass)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"

    entries = hass.config_entries.async_entries(DOMAIN)

    assert len(entries) == 1
    assert entries[0].entry_id == original_id
    assert entries[0].unique_id == UNIQUE_ID
    assert entries[0].data == original_data
    assert entries[0].runtime_data is original_coordinator

    assert not original_coordinator.closed

    rows = await read_statistics(
        hass,
        entry,
        api["records"][0].timestamp,
    )

    assert [row[2] for row in rows] == [10, 30, 35]


async def test_authentication_failure_starts_reauth(
    recorder_mock,
    hass,
    api,
):
    """Recover an expired credential through Home Assistant reauth."""
    entry = await create_entry(hass)

    entry_id = entry.entry_id
    unique_id = entry.unique_id
    original_data = dict(entry.data)
    original_options = dict(entry.options)

    old_coordinator = entry.runtime_data
    old_client = old_coordinator.client

    identifiers_before = registry_identifiers(hass, entry)

    start = api["records"][0].timestamp

    statistics_before = await read_statistics(
        hass,
        entry,
        start,
    )

    api["rejected_credentials"].add("original-cookie")

    await old_coordinator.async_refresh()
    await hass.async_block_till_done()

    assert not old_coordinator.last_update_success

    flows = [
        flow
        for flow in hass.config_entries.flow.async_progress()
        if flow["context"]["source"] == SOURCE_REAUTH
    ]

    assert len(flows) == 1

    flow = flows[0]

    assert flow["step_id"] == "reauth_confirm"
    assert flow["context"]["entry_id"] == entry_id

    api["rejected_credentials"].add("invalid-cookie")

    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"],
        {CONF_REMEMBER_ME: "invalid-cookie"},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert result["errors"] == {"base": "invalid_auth"}

    assert entry.data == original_data

    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"],
        {CONF_REMEMBER_ME: "replacement-cookie"},
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"

    await hass.async_block_till_done()

    updated_entry = hass.config_entries.async_get_entry(entry_id)

    assert updated_entry is not None
    assert updated_entry.state is ConfigEntryState.LOADED
    assert updated_entry.entry_id == entry_id
    assert updated_entry.unique_id == unique_id

    assert updated_entry.data == {
        **original_data,
        CONF_REMEMBER_ME: "replacement-cookie",
    }

    assert updated_entry.options == original_options

    new_coordinator = updated_entry.runtime_data

    assert new_coordinator is not old_coordinator
    assert new_coordinator.client is not old_client
    assert new_coordinator.last_update_success

    assert old_coordinator.closed

    old_client.close.assert_awaited_once()

    assert registry_identifiers(hass, updated_entry) == identifiers_before

    task = new_coordinator.statistics_task

    if task is not None:
        await task

    assert (
        await read_statistics(
            hass,
            updated_entry,
            start,
        )
        == statistics_before
    )


async def test_reload_cancels_pending_statistics_import(
    recorder_mock, hass, api, monkeypatch
):
    """Reload while an import is pending and reconcile against the same history."""
    entry = await create_entry(hass)
    old_coordinator = entry.runtime_data
    start = api["records"][0].timestamp
    before = await read_statistics(hass, entry, start)
    identifiers = registry_identifiers(hass, entry)
    importing = asyncio.Event()
    original_import = mymeter.async_import_statistics

    async def delay_old_import(hass, entry):
        if entry.runtime_data is old_coordinator:
            importing.set()
            await asyncio.Event().wait()
        await original_import(hass, entry)

    monkeypatch.setattr(mymeter, "async_import_statistics", delay_old_import)
    old_coordinator.async_update_listeners()
    old_task = old_coordinator.statistics_task
    assert old_task is not None

    async with asyncio.timeout(5):
        await importing.wait()
        assert await hass.config_entries.async_reload(entry.entry_id)
        assert old_task.cancelled()
        assert old_coordinator.closed
        assert entry.runtime_data is not old_coordinator
        if (task := entry.runtime_data.statistics_task) is not None:
            await task

    assert registry_identifiers(hass, entry) == identifiers
    assert before
    assert await read_statistics(hass, entry, start) == before


async def test_options_reload_preserves_existing_statistics(
    recorder_mock,
    hass,
    api,
):
    """Reload using changed options without resetting identifiers or sums."""
    entry = await create_entry(hass)

    original_entry_id = entry.entry_id
    original_unique_id = entry.unique_id
    original_data = dict(entry.data)

    original_statistic_id = get_statistic_id(original_entry_id)

    original_coordinator = entry.runtime_data
    original_client = original_coordinator.client

    original_identifiers = registry_identifiers(
        hass,
        entry,
    )

    start = api["records"][0].timestamp

    statistics_before = await read_statistics(
        hass,
        entry,
        start,
    )

    assert [row[2] for row in statistics_before] == [
        10,
        30,
        35,
    ]

    recorder = get_instance(hass)

    metadata_before = await recorder.async_add_executor_job(
        get_metadata,
        hass,
    )

    # Simulate the API returning only the latest new reading after reload.
    api["records"] = [
        ConsumptionRecord(
            timestamp=start + timedelta(hours=3),
            value=Decimal("7"),
            unit="gal",
            meter_id=METER.id,
        )
    ]

    manager = hass.config_entries.options

    result = await manager.async_init(entry.entry_id)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    result = await manager.async_configure(
        result["flow_id"],
        {
            CONF_SCAN_INTERVAL: 1800,
            CONF_HISTORY_DAYS: 90,
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY

    await hass.async_block_till_done()

    updated_entry = hass.config_entries.async_get_entry(original_entry_id)

    assert updated_entry is not None
    assert updated_entry.state is ConfigEntryState.LOADED

    assert updated_entry.entry_id == original_entry_id
    assert updated_entry.unique_id == original_unique_id
    assert updated_entry.data == original_data

    assert updated_entry.options == {
        CONF_SCAN_INTERVAL: 1800,
        CONF_HISTORY_DAYS: 90,
    }

    new_coordinator = updated_entry.runtime_data

    assert new_coordinator is not original_coordinator
    assert new_coordinator.client is not original_client

    assert original_coordinator.closed

    original_client.close.assert_awaited_once()

    assert new_coordinator.history_days == 90

    assert new_coordinator.update_interval == timedelta(minutes=30)

    assert new_coordinator.last_update_success

    assert registry_identifiers(hass, updated_entry) == original_identifiers

    assert get_statistic_id(updated_entry.entry_id) == original_statistic_id

    task = new_coordinator.statistics_task

    if task is not None:
        await task

    statistics_after = await read_statistics(
        hass,
        updated_entry,
        start,
    )

    assert statistics_after == [
        *statistics_before,
        (
            (start + timedelta(hours=3)).timestamp(),
            7.0,
            42.0,
        ),
    ]

    metadata_after = await recorder.async_add_executor_job(
        get_metadata,
        hass,
    )

    assert (
        metadata_after[original_statistic_id] == metadata_before[original_statistic_id]
    )


async def test_api_failure_and_recovery(
    recorder_mock,
    hass,
    api,
):
    """Preserve recorded data during a temporary API outage."""
    entry = await create_entry(hass)

    instance = entry.runtime_data
    start = api["records"][0].timestamp

    original_data = list(instance.data)

    original_statistics = await read_statistics(
        hass,
        entry,
        start,
    )

    api["connection_failure"] = True

    await instance.async_refresh()
    await hass.async_block_till_done()

    assert not instance.last_update_success
    assert instance.data == original_data

    assert (
        await read_statistics(
            hass,
            entry,
            start,
        )
        == original_statistics
    )

    api["connection_failure"] = False

    api["records"].append(
        ConsumptionRecord(
            timestamp=start + timedelta(hours=3),
            value=Decimal("7"),
            unit="gal",
            meter_id=METER.id,
        )
    )

    await instance.async_refresh()
    await hass.async_block_till_done()

    assert instance.last_update_success
    assert instance.data == api["records"]

    task = instance.statistics_task

    if task is not None:
        await task

    assert await read_statistics(
        hass,
        entry,
        start,
    ) == [
        *original_statistics,
        (
            (start + timedelta(hours=3)).timestamp(),
            7.0,
            42.0,
        ),
    ]


async def test_actual_unload_and_reload(
    recorder_mock,
    hass,
    api,
):
    """Unload and reload an entry through Home Assistant."""
    entry = await create_entry(hass)

    entry_id = entry.entry_id
    unique_id = entry.unique_id

    old_coordinator = entry.runtime_data
    old_client = old_coordinator.client

    identifiers_before = registry_identifiers(
        hass,
        entry,
    )

    start = api["records"][0].timestamp

    statistics_before = await read_statistics(
        hass,
        entry,
        start,
    )

    assert await hass.config_entries.async_unload(entry_id)

    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.NOT_LOADED

    assert old_coordinator.closed
    assert old_coordinator.statistics_task is None

    old_client.close.assert_awaited_once()

    assert await hass.config_entries.async_setup(entry_id)

    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED

    assert entry.entry_id == entry_id
    assert entry.unique_id == unique_id

    assert entry.runtime_data is not old_coordinator

    assert entry.runtime_data.client is not old_client

    assert registry_identifiers(hass, entry) == identifiers_before

    task = entry.runtime_data.statistics_task

    if task is not None:
        await task

    assert (
        await read_statistics(
            hass,
            entry,
            start,
        )
        == statistics_before
    )
