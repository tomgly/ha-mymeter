"""Sensor platform for the MyMeter integration."""

from datetime import datetime
from decimal import Decimal

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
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

    async_add_entities(
        [
            MyMeterConsumptionSensor(coordinator),
            MyMeterDailyConsumptionSensor(coordinator),
            MyMeterLastReadingSensor(coordinator),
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

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the consumption unit."""
        record = self.latest_record

        if record is not None:
            return record.unit

        usage_type = self.coordinator.usage_type

        if usage_type is not None:
            return usage_type.unit

        return None


class MyMeterConsumptionSensor(MyMeterSensor):
    """Latest hourly consumption."""

    _attr_name = "Hourly consumption"
    _attr_icon = "mdi:water"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        coordinator: MyMeterCoordinator,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(
            coordinator,
            "hourly_consumption",
        )

    @property
    def native_value(self) -> float | None:
        """Return the latest hourly consumption."""
        record = self.latest_record

        if record is None or record.value is None:
            return None

        return float(record.value)


class MyMeterDailyConsumptionSensor(MyMeterSensor):
    """Today's consumption."""

    _attr_name = "Daily consumption"
    _attr_icon = "mdi:water"
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(
        self,
        coordinator: MyMeterCoordinator,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(
            coordinator,
            "daily_consumption",
        )

    @property
    def native_value(self) -> float | None:
        """Return today's consumption."""
        timezone = self.coordinator.timezone
        today = datetime.now(timezone).date()

        values = [
            record.value
            for record in self.coordinator.data or []
            if record.value is not None
            and record.timestamp.astimezone(timezone).date() == today
        ]

        if not values:
            return None

        return float(sum(values, Decimal(0)))


class MyMeterLastReadingSensor(MyMeterSensor):
    """Timestamp of the latest reading."""

    _attr_name = "Last reading"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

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
        return record.timestamp if record else None

    @property
    def native_unit_of_measurement(self) -> None:
        """Timestamp sensors do not have a unit."""
        return None
