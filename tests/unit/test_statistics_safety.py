"""Tests for statistics data integrity and failure handling."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from custom_components.mymeter import statistics

H0 = datetime(2026, 1, 1, tzinfo=UTC)
STATISTIC_ID = "mymeter:water_test_entry"


@pytest.fixture
def existing_statistics(monkeypatch):
    """Provide controlled existing Recorder statistics."""
    metadata = MagicMock(
        return_value={
            STATISTIC_ID: (
                1,
                {
                    "unit_of_measurement": "gal",
                    "has_sum": True,
                },
            )
        }
    )

    row = {
        "start": H0.timestamp(),
        "state": 10.0,
        "sum": 100.0,
    }

    latest = MagicMock(return_value={STATISTIC_ID: [row]})
    period = MagicMock(return_value={STATISTIC_ID: [row]})

    monkeypatch.setattr(statistics, "get_metadata", metadata)
    monkeypatch.setattr(statistics, "get_last_statistics", latest)
    monkeypatch.setattr(
        statistics,
        "statistics_during_period",
        period,
    )

    return metadata, latest, period


def test_existing_metadata_requires_matching_unit(
    existing_statistics,
):
    _, latest, period = existing_statistics

    with pytest.raises(ValueError, match="different unit"):
        statistics.read_existing_statistics(
            MagicMock(),
            STATISTIC_ID,
            H0,
            "L",
        )

    latest.assert_not_called()
    period.assert_not_called()


def test_existing_metadata_requires_sum(existing_statistics):
    metadata, latest, _ = existing_statistics

    metadata.return_value[STATISTIC_ID][1]["has_sum"] = False

    with pytest.raises(ValueError, match="cumulative"):
        statistics.read_existing_statistics(
            MagicMock(),
            STATISTIC_ID,
            H0,
            "gal",
        )

    latest.assert_not_called()


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (None, "incomplete"),
        (float("nan"), "invalid"),
        (float("inf"), "invalid"),
    ],
)
def test_invalid_latest_sum_is_rejected(
    existing_statistics,
    value,
    message,
):
    _, latest, _ = existing_statistics

    latest.return_value[STATISTIC_ID][0]["sum"] = value

    with pytest.raises(ValueError, match=message):
        statistics.read_existing_statistics(
            MagicMock(),
            STATISTIC_ID,
            H0 + timedelta(hours=1),
            "gal",
        )


@pytest.mark.parametrize(
    ("state", "total", "message"),
    [
        (None, 100.0, "incomplete"),
        (10.0, None, "incomplete"),
        (10.0, float("nan"), "invalid"),
        (10.0, float("inf"), "invalid"),
    ],
)
def test_incomplete_historical_data_is_rejected(
    existing_statistics,
    state,
    total,
    message,
):
    _, _, period = existing_statistics

    period.return_value = {
        STATISTIC_ID: [
            {
                "start": H0.timestamp(),
                "state": state,
                "sum": total,
            }
        ]
    }

    with pytest.raises(ValueError, match=message):
        statistics.read_existing_statistics(
            MagicMock(),
            STATISTIC_ID,
            H0,
            "gal",
        )


def test_missing_history_is_not_treated_as_empty_database(
    existing_statistics,
):
    _, _, period = existing_statistics

    period.return_value = {}

    with pytest.raises(ValueError, match="completely"):
        statistics.read_existing_statistics(
            MagicMock(),
            STATISTIC_ID,
            H0,
            "gal",
        )


def test_existing_cumulative_offset_is_preserved(
    existing_statistics,
):
    values, sums, baseline = statistics.read_existing_statistics(
        MagicMock(),
        STATISTIC_ID,
        H0,
        "gal",
    )

    assert values == {H0: Decimal("10.0")}
    assert sums == {H0: Decimal("100.0")}
    assert baseline == Decimal("90.0")


def test_existing_sum_used_when_new_data_starts_later(
    existing_statistics,
):
    _, _, period = existing_statistics

    values, sums, baseline = statistics.read_existing_statistics(
        MagicMock(),
        STATISTIC_ID,
        H0 + timedelta(hours=1),
        "gal",
    )

    assert values == {}
    assert sums == {}
    assert baseline == Decimal("100.0")

    period.assert_not_called()


@pytest.mark.parametrize(
    ("unit", "expected"),
    [
        ("gal", "volume"),
        ("kWh", "energy"),
        ("unknown", None),
    ],
)
def test_statistics_unit_class(unit, expected):
    assert statistics.get_unit_class(unit) == expected


def test_cumulative_overflow_is_rejected():
    with pytest.raises(ValueError, match="cumulative"):
        statistics.reconcile_statistics(
            {H0: Decimal("1e308")},
            {},
            {},
            Decimal("1e308"),
        )


async def test_missing_meter_does_not_access_recorder(monkeypatch):
    recorder = MagicMock()

    monkeypatch.setattr(statistics, "get_instance", recorder)

    entry = SimpleNamespace(
        entry_id="test-entry",
        runtime_data=SimpleNamespace(
            meter=None,
            data=[],
        ),
    )

    await statistics.async_import_statistics(
        MagicMock(),
        entry,
    )

    recorder.assert_not_called()
