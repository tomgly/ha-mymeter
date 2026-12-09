"""Integration tests using the real Home Assistant Recorder."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import (
    get_metadata,
    statistics_during_period,
)
from mymeter_api import ConsumptionRecord

from custom_components.mymeter.statistics import (
    async_import_statistics,
    get_statistic_id,
)

H0 = datetime(2026, 1, 1, 0, tzinfo=UTC)
ENTRY_ID = "01KABC-DEF"
STATISTIC_ID = get_statistic_id(ENTRY_ID)


def make_entry(values, unit="gal"):
    """Create the statistics import input."""
    records = [
        ConsumptionRecord(
            timestamp=H0 + timedelta(hours=hour),
            value=Decimal(str(value)) if value is not None else None,
            unit=unit,
            meter_id="test-meter",
        )
        for hour, value in values.items()
    ]

    return SimpleNamespace(
        entry_id=ENTRY_ID,
        runtime_data=SimpleNamespace(
            data=records,
            meter=SimpleNamespace(name="Test water meter"),
        ),
    )


async def read_rows(hass):
    """Read persisted hourly statistics."""
    recorder = get_instance(hass)

    await recorder.async_block_till_done()

    result = await recorder.async_add_executor_job(
        statistics_during_period,
        hass,
        H0,
        H0 + timedelta(days=1),
        {STATISTIC_ID},
        "hour",
        None,
        {"state", "sum"},
    )

    return result.get(STATISTIC_ID, [])


async def assert_rows(hass, expected):
    """Assert the actual persisted database values."""
    rows = await read_rows(hass)

    assert [
        (
            row["start"],
            row["state"],
            row["sum"],
        )
        for row in rows
    ] == [
        (
            (H0 + timedelta(hours=hour)).timestamp(),
            float(value),
            float(total),
        )
        for hour, value, total in expected
    ]


async def test_initial_import_and_metadata(recorder_mock, hass):
    await async_import_statistics(
        hass,
        make_entry({0: 10, 1: 20, 2: 0}),
    )

    await assert_rows(
        hass,
        [(0, 10, 10), (1, 20, 30), (2, 0, 30)],
    )

    metadata = await recorder_mock.async_add_executor_job(
        get_metadata,
        hass,
    )

    assert STATISTIC_ID in metadata

    _, stored = metadata[STATISTIC_ID]

    assert stored["source"] == "mymeter"
    assert stored["has_sum"] is True
    assert stored["unit_of_measurement"] == "gal"
    assert stored["unit_class"] == "volume"


async def test_repeated_import_is_idempotent(recorder_mock, hass):
    for _ in range(3):
        await async_import_statistics(
            hass,
            make_entry({0: 10, 1: 20}),
        )

    await assert_rows(
        hass,
        [(0, 10, 10), (1, 20, 30)],
    )


async def test_late_data_and_corrections(recorder_mock, hass):
    await async_import_statistics(
        hass,
        make_entry({0: 10, 2: 20, 3: 5}),
    )

    await assert_rows(
        hass,
        [(0, 10, 10), (2, 20, 30), (3, 5, 35)],
    )

    await async_import_statistics(
        hass,
        make_entry({0: 12, 1: 15, 2: 18}),
    )

    expected = [
        (0, 12, 12),
        (1, 15, 27),
        (2, 18, 45),
        (3, 5, 50),
    ]

    await assert_rows(hass, expected)

    await async_import_statistics(
        hass,
        make_entry({0: 12, 1: 15, 2: 18}),
    )

    await assert_rows(hass, expected)


async def test_new_coordinator_preserves_sum(recorder_mock, hass):
    first_entry = make_entry({0: 10, 1: 20})

    await async_import_statistics(hass, first_entry)

    second_entry = make_entry({2: 5, 3: 7})

    assert first_entry.runtime_data is not second_entry.runtime_data

    await async_import_statistics(hass, second_entry)

    await assert_rows(
        hass,
        [
            (0, 10, 10),
            (1, 20, 30),
            (2, 5, 35),
            (3, 7, 42),
        ],
    )


async def test_existing_unit_is_protected(recorder_mock, hass):
    await async_import_statistics(
        hass,
        make_entry({0: 10, 1: 20}),
    )

    with pytest.raises(ValueError, match="different unit"):
        await async_import_statistics(
            hass,
            make_entry({1: 30, 2: 40}, unit="L"),
        )

    await assert_rows(
        hass,
        [(0, 10, 10), (1, 20, 30)],
    )


async def test_invalid_readings_do_not_corrupt_database(
    recorder_mock,
    hass,
):
    await async_import_statistics(
        hass,
        make_entry({0: 10, 1: 20}),
    )

    await async_import_statistics(
        hass,
        make_entry(
            {
                0: -100,
                1: None,
                2: "NaN",
                3: "Infinity",
                4: 5,
            }
        ),
    )

    await assert_rows(
        hass,
        [(0, 10, 10), (1, 20, 30), (4, 5, 35)],
    )


async def test_empty_data_preserves_database(recorder_mock, hass):
    await async_import_statistics(
        hass,
        make_entry({0: 10}),
    )

    await async_import_statistics(
        hass,
        make_entry({}),
    )

    await async_import_statistics(
        hass,
        make_entry({0: None}),
    )

    await assert_rows(hass, [(0, 10, 10)])
