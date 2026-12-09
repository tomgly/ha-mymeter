"""Tests for MyMeter integration lifecycle and task management."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components import mymeter


@pytest.fixture
def lifecycle(monkeypatch):
    """Create an isolated integration lifecycle environment."""
    coordinator = MagicMock()

    coordinator.async_config_entry_first_refresh = AsyncMock()
    coordinator.async_close = AsyncMock()
    coordinator.statistics_lock = asyncio.Lock()
    coordinator.statistics_task = None
    coordinator.closed = False
    coordinator.last_update_success = True

    coordinator.async_add_listener.return_value = MagicMock()

    entry = SimpleNamespace(
        entry_id="test-entry",
        async_on_unload=MagicMock(),
    )

    hass = SimpleNamespace(
        config_entries=SimpleNamespace(
            async_forward_entry_setups=AsyncMock(),
            async_unload_platforms=AsyncMock(return_value=True),
        ),
        async_create_task=MagicMock(
            side_effect=lambda coroutine, name: asyncio.create_task(
                coroutine,
                name=name,
            )
        ),
    )

    factory = MagicMock(return_value=coordinator)
    importer = AsyncMock()

    monkeypatch.setattr(mymeter, "MyMeterCoordinator", factory)
    monkeypatch.setattr(mymeter, "async_import_statistics", importer)

    return hass, entry, coordinator, factory, importer


async def test_setup_entry(lifecycle):
    hass, entry, coordinator, factory, importer = lifecycle

    assert await mymeter.async_setup_entry(hass, entry)

    task = coordinator.statistics_task
    assert task is not None

    await task

    factory.assert_called_once_with(hass, entry)
    coordinator.async_config_entry_first_refresh.assert_awaited_once()

    assert entry.runtime_data is coordinator

    hass.config_entries.async_forward_entry_setups.assert_awaited_once_with(
        entry,
        mymeter.PLATFORMS,
    )

    coordinator.async_add_listener.assert_called_once()

    entry.async_on_unload.assert_called_once_with(
        coordinator.async_add_listener.return_value
    )

    importer.assert_awaited_once_with(hass, entry)

    assert coordinator.statistics_task is None


async def test_first_refresh_failure_releases_resources(lifecycle):
    hass, entry, coordinator, _, importer = lifecycle

    coordinator.async_config_entry_first_refresh.side_effect = RuntimeError(
        "Initial update failed"
    )

    with pytest.raises(RuntimeError, match="Initial update failed"):
        await mymeter.async_setup_entry(hass, entry)

    coordinator.async_close.assert_awaited_once()

    hass.config_entries.async_forward_entry_setups.assert_not_awaited()
    importer.assert_not_awaited()

    assert coordinator.statistics_task is None


async def test_platform_setup_failure_releases_resources(lifecycle):
    hass, entry, coordinator, _, importer = lifecycle

    hass.config_entries.async_forward_entry_setups.side_effect = RuntimeError(
        "Platform setup failed"
    )

    with pytest.raises(RuntimeError, match="Platform setup failed"):
        await mymeter.async_setup_entry(hass, entry)

    coordinator.async_close.assert_awaited_once()
    coordinator.async_add_listener.assert_not_called()
    importer.assert_not_awaited()


async def test_setup_cancellation_releases_resources(lifecycle):
    hass, entry, coordinator, _, importer = lifecycle

    coordinator.async_config_entry_first_refresh.side_effect = asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        await mymeter.async_setup_entry(hass, entry)

    coordinator.async_close.assert_awaited_once()
    importer.assert_not_awaited()


async def test_unload_entry(lifecycle):
    hass, entry, coordinator, _, _ = lifecycle

    entry.runtime_data = coordinator

    assert await mymeter.async_unload_entry(hass, entry)

    hass.config_entries.async_unload_platforms.assert_awaited_once_with(
        entry,
        mymeter.PLATFORMS,
    )

    coordinator.async_close.assert_awaited_once()


async def test_unload_failure_preserves_resources(lifecycle):
    hass, entry, coordinator, _, _ = lifecycle

    entry.runtime_data = coordinator

    hass.config_entries.async_unload_platforms.return_value = False

    assert not await mymeter.async_unload_entry(hass, entry)

    coordinator.async_close.assert_not_awaited()


async def test_statistics_task_coalesces_updates(lifecycle):
    hass, entry, coordinator, _, importer = lifecycle

    started = asyncio.Event()
    release = asyncio.Event()

    async def run_import(*args):
        started.set()
        await release.wait()

    importer.side_effect = run_import

    assert await mymeter.async_setup_entry(hass, entry)

    task = coordinator.statistics_task

    assert task is not None

    try:
        await started.wait()

        listener = coordinator.async_add_listener.call_args.args[0]

        listener()
        listener()
        listener()

        assert coordinator.statistics_task is task
        assert importer.await_count == 1
        assert hass.async_create_task.call_count == 1

    finally:
        release.set()
        await task

    assert importer.await_count == 2
    assert coordinator.statistics_task is None


async def test_statistics_failure_and_recovery(lifecycle):
    hass, entry, coordinator, _, importer = lifecycle

    importer.side_effect = [
        RuntimeError("Statistics import failed"),
        None,
    ]

    assert await mymeter.async_setup_entry(hass, entry)

    first_task = coordinator.statistics_task

    assert first_task is not None

    await first_task

    assert coordinator.statistics_task is None

    listener = coordinator.async_add_listener.call_args.args[0]
    listener()

    second_task = coordinator.statistics_task

    assert second_task is not None
    assert second_task is not first_task

    await second_task

    assert importer.await_count == 2
    assert coordinator.statistics_task is None


@pytest.mark.parametrize(
    ("closed", "last_update_success"),
    [
        (True, True),
        (False, False),
    ],
)
async def test_statistics_not_scheduled_when_unavailable(
    lifecycle,
    closed,
    last_update_success,
):
    hass, entry, coordinator, _, importer = lifecycle

    coordinator.closed = closed
    coordinator.last_update_success = last_update_success

    assert await mymeter.async_setup_entry(hass, entry)

    assert coordinator.statistics_task is None

    hass.async_create_task.assert_not_called()
    importer.assert_not_awaited()


async def test_statistics_task_cancellation(lifecycle):
    hass, entry, coordinator, _, importer = lifecycle

    started = asyncio.Event()

    async def run_import(*args):
        started.set()
        await asyncio.Event().wait()

    importer.side_effect = run_import

    assert await mymeter.async_setup_entry(hass, entry)

    task = coordinator.statistics_task

    assert task is not None

    await started.wait()

    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    assert coordinator.statistics_task is None


async def test_multiple_entries_are_independent(lifecycle):
    hass, first_entry, first, factory, importer = lifecycle

    second = MagicMock()

    second.async_config_entry_first_refresh = AsyncMock()
    second.async_close = AsyncMock()
    second.statistics_lock = asyncio.Lock()
    second.statistics_task = None
    second.closed = False
    second.last_update_success = True
    second.async_add_listener.return_value = MagicMock()

    second_entry = SimpleNamespace(
        entry_id="second-entry",
        async_on_unload=MagicMock(),
    )

    factory.side_effect = [first, second]

    assert await mymeter.async_setup_entry(hass, first_entry)
    assert await mymeter.async_setup_entry(hass, second_entry)

    first_task = first.statistics_task
    second_task = second.statistics_task

    assert first_task is not second_task

    await asyncio.gather(first_task, second_task)

    assert first_entry.runtime_data is first
    assert second_entry.runtime_data is second

    importer.assert_any_await(hass, first_entry)
    importer.assert_any_await(hass, second_entry)

    assert await mymeter.async_unload_entry(hass, first_entry)

    first.async_close.assert_awaited_once()
    second.async_close.assert_not_awaited()


async def test_unload_and_setup_creates_new_coordinator(lifecycle):
    hass, entry, first, factory, importer = lifecycle

    assert await mymeter.async_setup_entry(hass, entry)
    await first.statistics_task

    assert await mymeter.async_unload_entry(hass, entry)

    second = MagicMock()

    second.async_config_entry_first_refresh = AsyncMock()
    second.async_close = AsyncMock()
    second.statistics_lock = asyncio.Lock()
    second.statistics_task = None
    second.closed = False
    second.last_update_success = True
    second.async_add_listener.return_value = MagicMock()

    factory.return_value = second

    assert await mymeter.async_setup_entry(hass, entry)
    await second.statistics_task

    assert entry.runtime_data is second
    assert entry.entry_id == "test-entry"

    first.async_close.assert_awaited_once()
    second.async_config_entry_first_refresh.assert_awaited_once()

    assert importer.await_count == 2
