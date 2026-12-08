"""Import MyMeter hourly usage as Home Assistant external statistics."""

import re
from collections.abc import Iterable
from datetime import UTC, datetime
from decimal import Decimal

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    get_last_statistics,
)
from homeassistant.core import HomeAssistant
from homeassistant.util.unit_conversion import VolumeConverter

from .const import DOMAIN


def get_statistic_id(entry_id: str) -> str:
    """Return a valid stable external statistic ID for one entry."""
    safe_id = re.sub(r"_+", "_", re.sub(r"[^a-z0-9_]", "_", entry_id.lower())).strip(
        "_"
    )
    if not safe_id:
        raise ValueError("Entry ID cannot be empty")
    return f"{DOMAIN}:water_{safe_id}"


def build_statistics(
    records: Iterable,
    *,
    after: datetime | None = None,
    starting_sum: Decimal = Decimal(0),
) -> list[StatisticData]:
    """Build hourly data, preserving an existing cumulative sum."""
    hourly = {}
    for record in records:
        if record.value is None:
            continue
        stamp = record.timestamp
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError("MyMeter record timestamp must be timezone aware")
        stamp = stamp.astimezone(UTC)
        if stamp.minute or stamp.second or stamp.microsecond:
            raise ValueError("MyMeter hourly timestamp must start at an exact hour")
        if after is not None and stamp <= after:
            continue
        hourly[stamp] = Decimal(record.value)

    total = starting_sum
    result: list[StatisticData] = []
    for stamp in sorted(hourly):
        value = hourly[stamp]
        if value < 0:
            raise ValueError("Negative consumption requires separate handling")
        total += value
        result.append(StatisticData(start=stamp, state=float(value), sum=float(total)))
    return result


def _get_last(hass: HomeAssistant, statistic_id: str):
    """Read persisted Recorder statistics from its executor."""
    return get_last_statistics(hass, 1, statistic_id, True, set())


async def async_import_statistics(hass: HomeAssistant, coordinator) -> None:
    """Only append newer hourly usage; preserve sum across HA restarts."""
    records = coordinator.data or []
    if not records:
        return

    valid = [record for record in records if record.value is not None]
    if not valid:
        return
    units = {record.unit for record in valid}
    if len(units) != 1:
        raise ValueError("Inconsistent usage units for one MyMeter meter")

    statistic_id = get_statistic_id(coordinator.entry.entry_id)
    last = await get_instance(hass).async_add_executor_job(
        _get_last, hass, statistic_id
    )
    prior = last.get(statistic_id, []) if last else []
    last_hour = datetime.fromtimestamp(prior[0]["start"], tz=UTC) if prior else None
    last_sum = Decimal(str(prior[0]["sum"])) if prior else Decimal(0)

    statistics = build_statistics(valid, after=last_hour, starting_sum=last_sum)
    if not statistics:
        return

    unit = valid[0].unit
    metadata = StatisticMetaData(
        mean_type=StatisticMeanType.NONE,
        has_sum=True,
        name=f"MyMeter {coordinator.meter.name} consumption",
        source=DOMAIN,
        statistic_id=statistic_id,
        unit_class=VolumeConverter.UNIT_CLASS
        if unit in VolumeConverter.VALID_UNITS
        else None,
        unit_of_measurement=unit,
    )
    async_add_external_statistics(hass, metadata, statistics)
