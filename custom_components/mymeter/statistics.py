"""Long-term statistics support for MyMeter."""

import asyncio
import logging
import math
import re
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

from homeassistant.components.recorder import Recorder, get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    get_last_statistics,
    get_metadata,
    statistics_during_period,
)
from homeassistant.components.recorder.tasks import SynchronizeTask
from homeassistant.core import HomeAssistant
from homeassistant.util.unit_conversion import (
    EnergyConverter,
    VolumeConverter,
)
from mymeter_api import ConsumptionRecord

from .const import DOMAIN
from .validation import validate_timestamp, validate_value

if TYPE_CHECKING:
    from . import MyMeterConfigEntry

_LOGGER = logging.getLogger(__name__)

HOUR = timedelta(hours=1)


async def async_wait_for_recorder(recorder: Recorder) -> None:
    """Wait for previously queued recorder tasks to complete.

    Explicitly enqueue a synchronization task because the recorder queue
    can be empty while a statistics import is still being processed.
    """
    future: asyncio.Future[None] = asyncio.get_running_loop().create_future()

    recorder.queue_task(SynchronizeTask(future))

    await future


def get_statistic_id(entry_id: str) -> str:
    """Return the existing external statistic identifier."""
    normalized = re.sub(r"[^a-z0-9_]+", "_", entry_id.lower())
    return f"{DOMAIN}:water_{normalized}"


def normalize_records(
    records: Iterable[ConsumptionRecord],
    *,
    strict: bool = True,
) -> dict[datetime, Decimal]:
    """Normalize valid hourly consumption records."""
    normalized: dict[datetime, Decimal] = {}
    invalid_count = 0

    for record in records:
        try:
            timestamp = validate_timestamp(record.timestamp)

            if record.value is None:
                continue

            value = validate_value(record.value)

        except ValueError:
            if strict:
                raise

            invalid_count += 1
            continue

        normalized[timestamp] = value

    if invalid_count:
        _LOGGER.warning(
            "Skipped %d invalid statistics records",
            invalid_count,
        )

    return normalized


def build_statistics(
    records: Iterable[ConsumptionRecord],
    after: datetime | None = None,
    starting_sum: Decimal = Decimal(0),
) -> list[StatisticData]:
    """Build cumulative hourly statistics."""
    normalized = normalize_records(records)

    result: list[StatisticData] = []
    total = starting_sum

    for timestamp, value in sorted(normalized.items()):
        if after is not None and timestamp <= after:
            continue

        total += value

        if not math.isfinite(float(total)):
            raise ValueError("Invalid cumulative consumption value")

        result.append(
            StatisticData(
                start=timestamp,
                state=float(value),
                sum=float(total),
            )
        )

    return result


def reconcile_statistics(
    incoming: dict[datetime, Decimal],
    existing_values: dict[datetime, Decimal],
    existing_sums: dict[datetime, Decimal],
    starting_sum: Decimal,
) -> list[StatisticData]:
    """Apply reading corrections while preserving existing cumulative offsets."""
    if not incoming:
        return []

    changed = [
        timestamp
        for timestamp, value in incoming.items()
        if timestamp not in existing_values
        or float(existing_values[timestamp]) != float(value)
    ]

    if not changed:
        return []

    first_changed = min(changed)

    merged = {
        **existing_values,
        **incoming,
    }

    total = starting_sum
    correction = Decimal(0)
    result: list[StatisticData] = []

    for timestamp, value in sorted(merged.items()):
        if timestamp in existing_values:
            old_value = existing_values[timestamp]

            if float(old_value) != float(value):
                correction += value - old_value

            total = existing_sums[timestamp] + correction

        else:
            correction += value
            total += value

        if timestamp < first_changed:
            continue

        if not total.is_finite() or not math.isfinite(float(total)):
            raise ValueError("Invalid cumulative consumption value")

        result.append(
            StatisticData(
                start=timestamp,
                state=float(value),
                sum=float(total),
            )
        )

    return result


def get_unit_class(unit: str) -> str | None:
    """Return the appropriate statistics unit class."""
    if unit in VolumeConverter.VALID_UNITS:
        return VolumeConverter.UNIT_CLASS

    if unit in EnergyConverter.VALID_UNITS:
        return EnergyConverter.UNIT_CLASS

    return None


def read_existing_statistics(
    hass: HomeAssistant,
    statistic_id: str,
    start: datetime,
    unit: str,
) -> tuple[
    dict[datetime, Decimal],
    dict[datetime, Decimal],
    Decimal,
]:
    """Read existing statistics and their cumulative baseline."""
    metadata = get_metadata(
        hass,
        statistic_ids={statistic_id},
    )

    if statistic_id in metadata:
        _, stored_metadata = metadata[statistic_id]

        if stored_metadata["unit_of_measurement"] != unit:
            raise ValueError("Existing statistics use a different unit")

        if not stored_metadata["has_sum"]:
            raise ValueError("Existing statistics do not support cumulative values")

    latest = get_last_statistics(
        hass,
        1,
        statistic_id,
        True,
        {"state", "sum"},
    )

    latest_rows = latest.get(statistic_id, [])

    if not latest_rows:
        return {}, {}, Decimal(0)

    latest_row = latest_rows[0]

    latest_timestamp = datetime.fromtimestamp(
        latest_row["start"],
        tz=UTC,
    )

    latest_sum = latest_row.get("sum")

    if latest_sum is None:
        raise ValueError("Existing cumulative statistics are incomplete")

    if latest_timestamp < start:
        baseline = Decimal(str(latest_sum))

        if not baseline.is_finite():
            raise ValueError("Existing cumulative statistics are invalid")

        return {}, {}, baseline

    existing = statistics_during_period(
        hass,
        start,
        latest_timestamp + HOUR,
        {statistic_id},
        "hour",
        None,
        {"state", "sum"},
    )

    existing_values: dict[datetime, Decimal] = {}
    existing_sums: dict[datetime, Decimal] = {}

    for row in existing.get(statistic_id, []):
        timestamp = datetime.fromtimestamp(row["start"], tz=UTC)

        state = row.get("state")
        total = row.get("sum")

        if state is None or total is None:
            raise ValueError("Existing statistics are incomplete")

        value = validate_value(Decimal(str(state)))
        cumulative = Decimal(str(total))

        if not cumulative.is_finite():
            raise ValueError("Existing cumulative statistics are invalid")

        existing_values[timestamp] = value
        existing_sums[timestamp] = cumulative

    if not existing_values or latest_timestamp not in existing_values:
        raise ValueError("Unable to retrieve existing statistics completely")

    first_existing = min(existing_values)

    baseline = existing_sums[first_existing] - existing_values[first_existing]

    if not baseline.is_finite():
        raise ValueError("Existing statistics baseline is invalid")

    return existing_values, existing_sums, baseline


async def async_import_statistics(
    hass: HomeAssistant,
    entry: MyMeterConfigEntry,
) -> None:
    """Reconcile MyMeter consumption with Recorder."""
    coordinator = entry.runtime_data

    if coordinator.meter is None:
        return

    records: list[ConsumptionRecord] = []
    invalid_count = 0

    for record in coordinator.data or []:
        if record.value is None:
            continue

        try:
            validate_timestamp(record.timestamp)
            validate_value(record.value)
        except ValueError:
            invalid_count += 1
            continue

        records.append(record)

    if invalid_count:
        _LOGGER.warning(
            "Excluded %d invalid consumption records from statistics",
            invalid_count,
        )

    if not records:
        return

    units = {record.unit for record in records}

    if len(units) != 1:
        raise ValueError("MyMeter statistics contain inconsistent units")

    unit = next(iter(units))
    statistic_id = get_statistic_id(entry.entry_id)

    incoming = normalize_records(records, strict=False)

    if not incoming:
        return

    recorder = get_instance(hass)

    # Recorder setup can finish before it starts draining the queue. The barrier
    # also flushes any writes submitted by a previous config entry load.
    await async_wait_for_recorder(recorder)

    (
        existing_values,
        existing_sums,
        starting_sum,
    ) = await recorder.async_add_executor_job(
        read_existing_statistics,
        hass,
        statistic_id,
        min(incoming),
        unit,
    )

    statistics = reconcile_statistics(
        incoming,
        existing_values,
        existing_sums,
        starting_sum,
    )

    if not statistics:
        return

    metadata = StatisticMetaData(
        mean_type=StatisticMeanType.NONE,
        has_sum=True,
        name=f"MyMeter {coordinator.meter.name} consumption",
        source=DOMAIN,
        statistic_id=statistic_id,
        unit_class=get_unit_class(unit),
        unit_of_measurement=unit,
    )

    async_add_external_statistics(
        hass,
        metadata,
        statistics,
    )

    await async_wait_for_recorder(recorder)

    _LOGGER.debug(
        "Processed %d reconciled MyMeter statistics",
        len(statistics),
    )
