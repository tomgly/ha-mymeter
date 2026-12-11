"""Tests for coordinator initialization and resource management."""

import asyncio
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from custom_components.mymeter import coordinator as coordinator_module
from custom_components.mymeter.const import (
    DEFAULT_HISTORY_DAYS,
    DEFAULT_SCAN_INTERVAL,
    UPDATE_LOOKBACK_DAYS,
)
from custom_components.mymeter.coordinator import MyMeterCoordinator


@pytest.fixture
def coordinator_factory(monkeypatch):
    """Initialize the actual coordinator with isolated HA dependencies."""
    base_init = MagicMock()
    client_factory = MagicMock()
    session = object()

    monkeypatch.setattr(
        DataUpdateCoordinator,
        "__init__",
        base_init,
    )

    monkeypatch.setattr(
        coordinator_module,
        "MyMeterClient",
        client_factory,
    )

    monkeypatch.setattr(
        coordinator_module,
        "async_get_clientsession",
        lambda hass: session,
    )

    def create(options=None):
        hass = MagicMock()

        entry = SimpleNamespace(
            entry_id="test-entry",
            data={
                "url": "https://example.com",
                "remember_me": "test-cookie",
                "timezone": "America/Chicago",
                "meter_id": "meter-1",
                "interval_id": "hourly",
                "usage_type_id": "consumption",
            },
            options=options or {},
        )

        client = MagicMock()
        client.close = AsyncMock()

        client_factory.return_value = client

        instance = MyMeterCoordinator(hass, entry)

        return instance, hass, entry, client

    return create, base_init, client_factory, session


def test_default_initialization(coordinator_factory):
    create, base_init, client_factory, session = coordinator_factory

    instance, _, entry, client = create()

    assert instance.entry is entry
    assert instance.client is client

    assert instance.history_days == DEFAULT_HISTORY_DAYS
    assert instance.retention_days == UPDATE_LOOKBACK_DAYS
    assert instance.timezone.key == "America/Chicago"

    assert instance.meter is None
    assert instance.interval is None
    assert instance.usage_type is None

    assert instance.statistics_task is None
    assert not instance.closed
    assert not instance.statistics_lock.locked()

    assert base_init.call_args.kwargs["config_entry"] is entry

    assert base_init.call_args.kwargs["update_interval"] == DEFAULT_SCAN_INTERVAL

    client_factory.assert_called_once_with(
        base_url="https://example.com",
        remember_me="test-cookie",
        timezone="America/Chicago",
        session=session,
    )


@pytest.mark.parametrize(
    ("history_days", "retention_days"),
    [
        (1, 30),
        (7, 30),
        (30, 30),
        (90, 90),
        (365, 365),
    ],
)
def test_configured_history_and_scan_interval(
    coordinator_factory,
    history_days,
    retention_days,
):
    create, base_init, _, _ = coordinator_factory

    instance, _, _, _ = create(
        {
            "history_days": history_days,
            "scan_interval": 1800,
        }
    )

    assert instance.history_days == history_days
    assert instance.retention_days == retention_days

    assert base_init.call_args.kwargs["update_interval"] == timedelta(minutes=30)


def test_coordinators_have_independent_resources(coordinator_factory):
    create, _, _, _ = coordinator_factory

    first, _, _, _ = create()
    second, _, _, _ = create()

    assert first is not second
    assert first.client is not second.client
    assert first.statistics_lock is not second.statistics_lock


async def test_close_cancels_statistics_task_before_closing_client(coordinator_factory):
    create, _, _, _ = coordinator_factory

    instance, _, _, client = create()

    started = asyncio.Event()
    release = asyncio.Event()
    cancelled = asyncio.Event()

    async def statistics():
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()
            await release.wait()

    task = instance.statistics_task = asyncio.create_task(statistics())

    await started.wait()

    close_task = asyncio.create_task(instance.async_close())

    try:
        await asyncio.wait_for(cancelled.wait(), timeout=5)

        assert instance.closed
        assert not close_task.done()

        client.close.assert_not_awaited()

    finally:
        release.set()
        await close_task

    assert instance.statistics_task is None
    assert task.cancelled()

    client.close.assert_awaited_once()


async def test_close_handles_cancelled_statistics_task(
    coordinator_factory,
):
    create, _, _, _ = coordinator_factory

    instance, _, _, client = create()

    started = asyncio.Event()

    async def statistics():
        started.set()
        await asyncio.Event().wait()

    task = asyncio.create_task(statistics())

    instance.statistics_task = task

    await started.wait()

    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    await instance.async_close()

    assert instance.closed
    assert instance.statistics_task is None

    client.close.assert_awaited_once()


async def test_close_handles_statistics_failure(coordinator_factory):
    create, _, _, _ = coordinator_factory

    instance, _, _, client = create()

    async def statistics():
        raise RuntimeError("Statistics failed")

    instance.statistics_task = asyncio.create_task(statistics())
    await asyncio.wait((instance.statistics_task,))

    await instance.async_close()

    assert instance.closed
    assert instance.statistics_task is None

    client.close.assert_awaited_once()
