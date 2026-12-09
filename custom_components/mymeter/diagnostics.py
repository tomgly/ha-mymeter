"""Diagnostics support for MyMeter."""

from typing import Any

from homeassistant.core import HomeAssistant

from . import MyMeterConfigEntry
from .const import (
    CONF_HISTORY_DAYS,
    CONF_SCAN_INTERVAL,
    CONF_TIMEZONE,
    DEFAULT_HISTORY_DAYS,
    DEFAULT_SCAN_INTERVAL,
)


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: MyMeterConfigEntry,
) -> dict[str, Any]:
    """Return privacy-safe MyMeter diagnostics."""
    coordinator = entry.runtime_data
    records = coordinator.data or []

    valid_count = sum(record.value is not None for record in records)

    return {
        "configuration": {
            "timezone": entry.data.get(CONF_TIMEZONE),
            "history_days": entry.options.get(
                CONF_HISTORY_DAYS,
                DEFAULT_HISTORY_DAYS,
            ),
            "scan_interval_seconds": entry.options.get(
                CONF_SCAN_INTERVAL,
                DEFAULT_SCAN_INTERVAL.total_seconds(),
            ),
        },
        "coordinator": {
            "last_update_success": (coordinator.last_update_success),
            "meter_available": coordinator.meter is not None,
            "interval_available": (coordinator.interval is not None),
            "usage_type_available": (coordinator.usage_type is not None),
            "closed": coordinator.closed,
        },
        "statistics": {
            "import_running": (
                coordinator.statistics_task is not None
                and not coordinator.statistics_task.done()
            ),
        },
        "records": {
            "total": len(records),
            "valid": valid_count,
            "missing": len(records) - valid_count,
            "units": sorted({record.unit for record in records}),
            "first_timestamp": (
                min(record.timestamp for record in records).isoformat()
                if records
                else None
            ),
            "last_timestamp": (
                max(record.timestamp for record in records).isoformat()
                if records
                else None
            ),
        },
    }
