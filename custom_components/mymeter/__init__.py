"""The MyMeter integration."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import MyMeterDataUpdateCoordinator
from .statistics import async_import_statistics

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up MyMeter from a config entry."""
    coordinator = MyMeterDataUpdateCoordinator(hass, entry)
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        await coordinator.async_close()
        raise

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await async_import_statistics(hass, coordinator)

    def _schedule_import() -> None:
        """Schedule incremental Recorder update after each API refresh."""
        hass.async_create_task(async_import_statistics(hass, coordinator))

    entry.async_on_unload(coordinator.async_add_listener(_schedule_import))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the integration and close the API connection."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_close()
    return unload_ok
