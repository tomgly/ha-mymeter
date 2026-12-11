"""Data update coordinator for MyMeter."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, override
from zoneinfo import ZoneInfo

from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)
from mymeter_api import (
    AuthenticationError,
    ConsumptionRecord,
    Interval,
    Meter,
    MyMeterClient,
    MyMeterError,
    UsageType,
)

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
    UPDATE_LOOKBACK_DAYS,
)
from .validation import validate_record

if TYPE_CHECKING:
    from . import MyMeterConfigEntry

_LOGGER = logging.getLogger(__name__)


class MyMeterCoordinator(DataUpdateCoordinator[list[ConsumptionRecord]]):
    """Coordinate MyMeter consumption updates."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: MyMeterConfigEntry,
    ) -> None:
        """Initialize the coordinator."""
        scan_interval = int(
            entry.options.get(
                CONF_SCAN_INTERVAL,
                DEFAULT_SCAN_INTERVAL.total_seconds(),
            )
        )

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=scan_interval),
        )

        self.entry = entry
        self.timezone = ZoneInfo(entry.data[CONF_TIMEZONE])

        self.history_days = int(
            entry.options.get(
                CONF_HISTORY_DAYS,
                DEFAULT_HISTORY_DAYS,
            )
        )

        self.retention_days = max(
            self.history_days,
            UPDATE_LOOKBACK_DAYS,
        )

        self.client = MyMeterClient(
            base_url=entry.data[CONF_URL],
            remember_me=entry.data[CONF_REMEMBER_ME],
            timezone=entry.data[CONF_TIMEZONE],
            session=async_get_clientsession(hass),
        )

        self.meter: Meter | None = None
        self.interval: Interval | None = None
        self.usage_type: UsageType | None = None
        self.last_update: datetime | None = None

        self.statistics_lock = asyncio.Lock()
        self.statistics_task: asyncio.Task[None] | None = None
        self.closed = False

    @override
    async def _async_setup(self) -> None:
        """Discover configured MyMeter resources."""
        try:
            await self.client.authenticate()

            meters = await self.client.get_meters()

            self.meter = next(
                (
                    meter
                    for meter in meters
                    if str(meter.id) == str(self.entry.data[CONF_METER_ID])
                ),
                None,
            )

            if self.meter is None:
                raise UpdateFailed("Configured meter is unavailable")

            intervals = await self.client.get_intervals(self.meter)

            self.interval = next(
                (
                    interval
                    for interval in intervals
                    if str(interval.id) == str(self.entry.data[CONF_INTERVAL_ID])
                ),
                None,
            )

            if self.interval is None:
                raise UpdateFailed("Configured interval is unavailable")

            usage_types = await self.client.get_usage_types(self.meter)

            self.usage_type = next(
                (
                    usage
                    for usage in usage_types
                    if str(usage.id) == str(self.entry.data[CONF_USAGE_TYPE_ID])
                ),
                None,
            )

            if self.usage_type is None:
                raise UpdateFailed("Configured usage type is unavailable")

        except AuthenticationError:
            raise ConfigEntryAuthFailed("MyMeter authentication failed") from None

        except MyMeterError:
            raise UpdateFailed("Unable to discover MyMeter resources") from None

    @override
    async def _async_update_data(self) -> list[ConsumptionRecord]:
        """Retrieve and reconcile consumption records."""
        if self.closed:
            raise UpdateFailed("MyMeter coordinator is closed")

        if self.meter is None or self.interval is None or self.usage_type is None:
            raise UpdateFailed("MyMeter resources are not initialized")

        today = datetime.now(self.timezone).date()
        cutoff = today - timedelta(days=self.retention_days)

        if self.data:
            start = today - timedelta(days=UPDATE_LOOKBACK_DAYS)
        else:
            start = cutoff

        end = today + timedelta(days=1)

        try:
            records = await self.client.get_consumption(
                meter=self.meter,
                interval=self.interval,
                start=start,
                end=end,
                usage_type=self.usage_type,
            )

        except AuthenticationError:
            raise ConfigEntryAuthFailed("MyMeter authentication failed") from None

        except MyMeterError:
            raise UpdateFailed("Unable to retrieve MyMeter consumption") from None

        merged: dict[datetime, ConsumptionRecord] = {}
        invalid_count = 0

        for record in self.data or []:
            try:
                timestamp = validate_record(record)
            except ValueError:
                invalid_count += 1
                continue

            if timestamp.astimezone(self.timezone).date() >= cutoff:
                merged[timestamp] = record

        for record in records:
            try:
                timestamp = validate_record(record)
            except ValueError:
                invalid_count += 1
                continue

            if timestamp.astimezone(self.timezone).date() < cutoff:
                continue

            previous = merged.get(timestamp)

            if previous is not None and previous.value is not None:
                if record.value is None:
                    continue

                if previous.unit != record.unit:
                    invalid_count += 1
                    continue

            merged[timestamp] = record

        if invalid_count:
            _LOGGER.warning(
                "Discarded %d invalid or incompatible consumption records",
                invalid_count,
            )

        result = [merged[timestamp] for timestamp in sorted(merged)]

        self.last_update = datetime.now(UTC)

        _LOGGER.debug(
            "MyMeter update completed: %d received, %d retained",
            len(records),
            len(result),
        )

        return result

    async def async_close(self) -> None:
        """Release integration resources."""
        if self.closed:
            return

        self.closed = True
        task = self.statistics_task

        try:
            if task is not None:
                task.cancel()
                await asyncio.wait((task,))
                if not task.cancelled():
                    task.result()

        except Exception:
            _LOGGER.exception("MyMeter statistics task failed during unload")

        finally:
            self.statistics_task = None
            await self.client.close()
