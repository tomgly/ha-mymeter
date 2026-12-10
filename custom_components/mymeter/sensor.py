"""Sensor platform for the MyMeter integration."""

import math
from datetime import UTC, datetime
from decimal import Decimal

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util.unit_conversion import (
    EnergyConverter,
    VolumeConverter,
)
from mymeter_api import ConsumptionRecord

from . import MyMeterConfigEntry
from .const import DOMAIN
from .coordinator import MyMeterCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MyMeterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MyMeter sensors."""
    coordinator = entry.runtime_data

    registry = er.async_get(hass)

    for key in ("hourly_consumption", "daily_consumption"):
        entity_id = registry.async_get_entity_id(
            "sensor",
            DOMAIN,
            f"{entry.entry_id}_{key}",
        )

        if entity_id is not None:
            registry.async_remove(entity_id)

    async_add_entities(
        [
            MyMeterMonthlyConsumptionSensor(coordinator),
            MyMeterLastReadingSensor(coordinator),
            MyMeterLastUpdateSensor(coordinator),
        ]
    )


class MyMeterSensor(
    CoordinatorEntity[MyMeterCoordinator],
    SensorEntity,
):
    """Base class for MyMeter sensors."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: MyMeterCoordinator,
        key: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)

        meter = coordinator.meter

        if meter is None:
            raise ValueError("Meter has not been initialized")

        self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}"
        self._attr_translation_key = key

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name=meter.name,
            manufacturer="MyMeter",
            model=meter.service.name,
        )

    @property
    def latest_record(self) -> ConsumptionRecord | None:
        """Return the latest valid consumption record."""
        return next(
            (
                record
                for record in reversed(self.coordinator.data or [])
                if record.value is not None
            ),
            None,
        )


class MyMeterMonthlyConsumptionSensor(MyMeterSensor):
    """Current calendar month's consumption."""

    _attr_state_class = SensorStateClass.TOTAL

    def __init__(
        self,
        coordinator: MyMeterCoordinator,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(
            coordinator,
            "monthly_consumption",
        )

        unit = self.native_unit_of_measurement
        meter = coordinator.meter

        if unit in EnergyConverter.VALID_UNITS:
            self._attr_device_class = SensorDeviceClass.ENERGY

        elif unit in VolumeConverter.VALID_UNITS and meter is not None:
            service = meter.service.name.casefold()

            gas_units = {"L", "m³", "ft³", "CCF", "MCF"}
            water_units = gas_units | {"gal"}

            if "water" in service and unit in water_units:
                self._attr_device_class = SensorDeviceClass.WATER

            elif "gas" in service and unit in gas_units:
                self._attr_device_class = SensorDeviceClass.GAS

            else:
                self._attr_device_class = SensorDeviceClass.VOLUME

    @property
    def monthly_records(self) -> list[ConsumptionRecord]:
        """Return valid records from the current provider-local month."""
        timezone = self.coordinator.timezone
        now = datetime.now(timezone)
        month_start = now.date().replace(day=1)
        now_utc = now.astimezone(UTC)

        return [
            record
            for record in self.coordinator.data or []
            if record.value is not None
            and record.timestamp.astimezone(timezone).date() >= month_start
            and record.timestamp.astimezone(UTC) <= now_utc
        ]

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the current month's consumption unit."""
        records = self.monthly_records

        if records:
            return records[-1].unit

        usage_type = self.coordinator.usage_type

        if usage_type is not None:
            return usage_type.unit

        record = self.latest_record
        return record.unit if record is not None else None

    @property
    def native_value(self) -> float | None:
        """Return the sum of available consumption for this month."""
        records = self.monthly_records

        if not records:
            return None

        units = {record.unit for record in records}

        if len(units) != 1:
            return None

        total = sum(
            (record.value for record in records if record.value is not None),
            Decimal(0),
        )

        value = float(total)

        return value if math.isfinite(value) else None

    @property
    def last_reset(self) -> datetime:
        """Return the beginning of the current provider-local month."""
        now = datetime.now(self.coordinator.timezone)

        return now.replace(
            day=1,
            hour=0,
            minute=0,
            second=0,
            microsecond=0,
        ).astimezone(UTC)


class MyMeterLastReadingSensor(MyMeterSensor):
    """Timestamp of the latest valid reading."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: MyMeterCoordinator,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(
            coordinator,
            "last_reading",
        )

    @property
    def native_value(self) -> datetime | None:
        """Return the latest reading timestamp."""
        record = self.latest_record

        return record.timestamp.astimezone(UTC) if record is not None else None


class MyMeterLastUpdateSensor(MyMeterSensor):
    """Timestamp of the latest successful data update."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: MyMeterCoordinator,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(
            coordinator,
            "last_update",
        )

    @property
    def native_value(self) -> datetime | None:
        """Return the latest successful update timestamp."""
        return self.coordinator.last_update
