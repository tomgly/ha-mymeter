"""MyMeter integration."""

import asyncio
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback

from .coordinator import MyMeterCoordinator
from .statistics import async_import_statistics

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR]

type MyMeterConfigEntry = ConfigEntry[MyMeterCoordinator]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MyMeterConfigEntry,
) -> bool:
    """Set up MyMeter from a config entry."""
    coordinator = MyMeterCoordinator(hass, entry)

    try:
        await coordinator.async_config_entry_first_refresh()

        entry.runtime_data = coordinator

        await hass.config_entries.async_forward_entry_setups(
            entry,
            PLATFORMS,
        )

    except BaseException:
        await coordinator.async_close()
        raise

    statistics_pending = False

    async def import_statistics() -> None:
        """Process pending statistics updates."""
        nonlocal statistics_pending

        try:
            async with coordinator.statistics_lock:
                while statistics_pending and not coordinator.closed:
                    statistics_pending = False

                    try:
                        await async_import_statistics(hass, entry)

                    except asyncio.CancelledError:
                        raise

                    except Exception:
                        _LOGGER.exception("Unable to import MyMeter statistics")

        finally:
            coordinator.statistics_task = None

    @callback
    def schedule_statistics_import() -> None:
        """Schedule statistics processing."""
        nonlocal statistics_pending

        if (
            coordinator.closed
            or hass.is_stopping
            or not coordinator.last_update_success
        ):
            return

        statistics_pending = True

        if (
            coordinator.statistics_task is not None
            and not coordinator.statistics_task.done()
        ):
            return

        # Recorder starts processing its queue only after Home Assistant starts.
        coordinator.statistics_task = entry.async_create_background_task(
            hass,
            import_statistics(),
            "MyMeter statistics import",
            eager_start=False,
        )

    entry.async_on_unload(coordinator.async_add_listener(schedule_statistics_import))

    schedule_statistics_import()

    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: MyMeterConfigEntry,
) -> bool:
    """Unload a MyMeter config entry."""
    if not await hass.config_entries.async_unload_platforms(
        entry,
        PLATFORMS,
    ):
        return False

    await entry.runtime_data.async_close()

    return True
