"""Data update coordinator for the MyMeter integration."""

import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)
from mymeter_api import ConsumptionRecord, Interval, Meter, MyMeterClient, UsageType
from mymeter_api.exceptions import AuthenticationError, MyMeterError

from .const import (
    CONF_HISTORY_DAYS,
    CONF_INTERVAL_ID,
    CONF_METER_ID,
    CONF_REMEMBER_ME,
    CONF_SCAN_INTERVAL,
    CONF_TIMEZONE,
    CONF_USAGE_TYPE_ID,
    DEFAULT_HISTORY_DAYS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


class MyMeterDataUpdateCoordinator(DataUpdateCoordinator[list[ConsumptionRecord]]):
    """Manage data retrieval from MyMeter."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(
                seconds=entry.options.get(
                    CONF_SCAN_INTERVAL,
                    DEFAULT_SCAN_INTERVAL.total_seconds(),
                )
            ),
        )

        self.entry = entry
        self.timezone = ZoneInfo(entry.data[CONF_TIMEZONE])

        self.client = MyMeterClient(
            base_url=entry.data[CONF_URL],
            remember_me=entry.data[CONF_REMEMBER_ME],
            timezone=entry.data[CONF_TIMEZONE],
        )

        self.meter: Meter | None = None
        self.interval: Interval | None = None
        self.usage_type: UsageType | None = None

    async def _async_setup(self) -> None:
        """Discover configured meter and usage settings."""
        try:
            await self.client.authenticate()

            meters = await self.client.get_meters()

            self.meter = next(
                (
                    meter
                    for meter in meters
                    if str(meter.id) == self.entry.data[CONF_METER_ID]
                ),
                None,
            )

            if self.meter is None:
                raise UpdateFailed("Configured meter not found")

            intervals = await self.client.get_intervals(self.meter)

            self.interval = next(
                (
                    interval
                    for interval in intervals
                    if str(interval.id) == self.entry.data[CONF_INTERVAL_ID]
                ),
                None,
            )

            if self.interval is None:
                raise UpdateFailed("Configured interval not found")

            usage_types = await self.client.get_usage_types(self.meter)

            self.usage_type = next(
                (
                    usage
                    for usage in usage_types
                    if str(usage.id) == self.entry.data[CONF_USAGE_TYPE_ID]
                ),
                None,
            )

            if self.usage_type is None:
                raise UpdateFailed("Configured usage type not found")

        except AuthenticationError:
            raise ConfigEntryAuthFailed("MyMeter authentication failed") from None

        except MyMeterError:
            raise UpdateFailed("Failed to discover MyMeter configuration") from None

    async def _async_update_data(self) -> list[ConsumptionRecord]:
        """Retrieve consumption records."""
        meter = self.meter
        interval = self.interval
        usage_type = self.usage_type

        if meter is None or interval is None or usage_type is None:
            raise UpdateFailed("MyMeter configuration has not been initialized")

        today = datetime.now(self.timezone).date()

        history_days = self.entry.options.get(
            CONF_HISTORY_DAYS,
            DEFAULT_HISTORY_DAYS,
        )

        if self.data is None:
            start = today - timedelta(days=history_days)
        else:
            start = today - timedelta(days=2)

        try:
            records = await self.client.get_consumption(
                meter=meter,
                interval=interval,
                start=start,
                end=today + timedelta(days=1),
                usage_type=usage_type,
            )

            merged = {record.timestamp: record for record in self.data or []}

            merged.update({record.timestamp: record for record in records})

            return sorted(
                merged.values(),
                key=lambda record: record.timestamp,
            )

        except AuthenticationError:
            raise ConfigEntryAuthFailed("MyMeter authentication failed") from None

        except MyMeterError:
            raise UpdateFailed("Failed to retrieve MyMeter consumption data") from None

    async def async_close(self) -> None:
        """Close the MyMeter client."""
        await self.client.close()
