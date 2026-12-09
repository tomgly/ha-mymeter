"""Regression tests for MyMeter statistics."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

H0 = datetime(2026, 12, 6, 5, tzinfo=UTC)


def record(hour, value, unit="gal"):
    return SimpleNamespace(
        timestamp=H0 + timedelta(hours=hour),
        value=Decimal(str(value)) if value is not None else None,
        unit=unit,
        meter_id="test-meter",
    )


def config_entry(records, entry_id="01KABC-DEF"):
    entry = SimpleNamespace(entry_id=entry_id)

    entry.runtime_data = SimpleNamespace(
        data=records,
        entry=entry,
        meter=SimpleNamespace(name="Meter #93989355 (WR1)"),
    )

    return entry


def test_valid_statistic_id(statistics_module):
    assert (
        statistics_module.get_statistic_id("01KABC-DEF") == "mymeter:water_01kabc_def"
    )


def test_daily_hourly_and_missing_values(statistics_module):
    stats = statistics_module.build_statistics(
        [
            record(2, Decimal(4)),
            record(0, Decimal(1)),
            record(1, None),
            record(3, Decimal(0)),
        ]
    )

    assert [x["state"] for x in stats] == [1, 4, 0]
    assert [x["sum"] for x in stats] == [1, 5, 5]

    assert [x["start"] for x in stats] == [
        H0,
        H0 + timedelta(hours=2),
        H0 + timedelta(hours=3),
    ]


def test_dedup_and_resume(statistics_module):
    stats = statistics_module.build_statistics(
        [
            record(0, 9),
            record(1, 1),
            record(1, 2),
            record(2, 3),
        ],
        after=H0,
        starting_sum=Decimal(20),
    )

    assert [x["sum"] for x in stats] == [22, 25]


def test_negative_refused(statistics_module):
    with pytest.raises(ValueError, match="Negative"):
        statistics_module.build_statistics([record(0, -1)])


def test_naive_datetime_refused(statistics_module):
    with pytest.raises(ValueError, match="timezone"):
        statistics_module.build_statistics(
            [
                SimpleNamespace(
                    timestamp=H0.replace(tzinfo=None),
                    value=Decimal(1),
                    unit="gal",
                )
            ]
        )


def test_non_hour_timestamp_refused(statistics_module):
    with pytest.raises(ValueError, match="exact hour"):
        statistics_module.build_statistics(
            [
                SimpleNamespace(
                    timestamp=H0 + timedelta(minutes=1),
                    value=Decimal(1),
                    unit="gal",
                )
            ]
        )


@pytest.mark.asyncio
async def test_import_metadata_and_stats(statistics_module):
    hass = SimpleNamespace(imported=[])

    await statistics_module.async_import_statistics(
        hass,
        config_entry(
            [
                record(0, Decimal(5)),
                record(1, Decimal(0)),
            ]
        ),
    )

    assert len(hass.imported) == 1

    meta, data = hass.imported[0]

    assert meta["statistic_id"] == "mymeter:water_01kabc_def"
    assert meta["unit_class"] == "volume"
    assert meta["unit_of_measurement"] == "gal"
    assert data[0]["state"] == 5
    assert data[0]["sum"] == 5


@pytest.mark.asyncio
async def test_empty_import_does_not_write(statistics_module):
    hass = SimpleNamespace(imported=[])

    await statistics_module.async_import_statistics(
        hass,
        config_entry([record(0, None)]),
    )

    assert not hass.imported


@pytest.mark.asyncio
async def test_conflicting_units_rejected(statistics_module):
    hass = SimpleNamespace(imported=[])

    with pytest.raises(ValueError, match="units"):
        await statistics_module.async_import_statistics(
            hass,
            config_entry(
                [
                    record(0, 1),
                    record(1, 2, "L"),
                ]
            ),
        )

    assert not hass.imported


@pytest.mark.asyncio
async def test_existing_recorder_sum_is_preserved(
    statistics_module,
    monkeypatch,
):
    """A restart must never reset the cumulative sum to zero."""
    statistic_id = statistics_module.get_statistic_id("01KABC-DEF")

    existing = {
        statistic_id: [
            {
                "start": H0.timestamp(),
                "end": (H0 + timedelta(hours=1)).timestamp(),
                "state": 3.0,
                "sum": 200.0,
            }
        ]
    }

    monkeypatch.setattr(
        statistics_module,
        "get_last_statistics",
        lambda *args: existing,
    )

    monkeypatch.setattr(
        statistics_module,
        "statistics_during_period",
        lambda *args: existing,
    )

    hass = SimpleNamespace(imported=[])

    await statistics_module.async_import_statistics(
        hass,
        config_entry(
            [
                record(0, Decimal(3)),
                record(1, Decimal(7)),
            ]
        ),
    )

    assert len(hass.imported) == 1

    _, data = hass.imported[0]

    assert len(data) == 1
    assert data[0]["state"] == 7
    assert data[0]["sum"] == 207


def test_statistic_id_handles_multiple_invalid_chars(statistics_module):
    assert statistics_module.get_statistic_id("ABC--DEF") == "mymeter:water_abc_def"
