"""Regression tests for historical statistics reconciliation."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from custom_components.mymeter.statistics import reconcile_statistics

H0 = datetime(2026, 11, 1, 0, tzinfo=UTC)


def readings(values):
    """Convert hourly values into timestamped Decimal values."""
    return {
        H0 + timedelta(hours=hour): Decimal(str(value))
        for hour, value in values.items()
    }


def assert_statistics(result, expected):
    """Assert timestamps, states and cumulative sums."""
    assert [
        (
            item["start"],
            item["state"],
            item["sum"],
        )
        for item in result
    ] == [
        (
            H0 + timedelta(hours=hour),
            float(value),
            float(total),
        )
        for hour, value, total in expected
    ]


def test_initial_import():
    result = reconcile_statistics(
        readings({0: 10, 1: 20, 2: 5}),
        {},
        {},
        Decimal(0),
    )

    assert_statistics(
        result,
        [(0, 10, 10), (1, 20, 30), (2, 5, 35)],
    )


def test_identical_data_does_not_write():
    values = readings({0: 10, 1: 20})

    assert (
        reconcile_statistics(
            values,
            values,
            readings({0: 10, 1: 30}),
            Decimal(0),
        )
        == []
    )


def test_append_new_reading():
    result = reconcile_statistics(
        readings({0: 10, 1: 20, 2: 5}),
        readings({0: 10, 1: 20}),
        readings({0: 110, 1: 130}),
        Decimal(100),
    )

    assert_statistics(result, [(2, 5, 135)])


def test_append_after_existing_history():
    result = reconcile_statistics(
        readings({3: 7, 4: 8}),
        {},
        {},
        Decimal(200),
    )

    assert_statistics(
        result,
        [(3, 7, 207), (4, 8, 215)],
    )


def test_delayed_reading():
    result = reconcile_statistics(
        readings({1: 15}),
        readings({0: 10, 2: 20}),
        readings({0: 100, 2: 120}),
        Decimal(90),
    )

    assert_statistics(
        result,
        [(1, 15, 115), (2, 20, 135)],
    )


@pytest.mark.parametrize(
    ("corrected", "expected"),
    [
        (15, [(0, 15, 105), (1, 20, 125)]),
        (5, [(0, 5, 95), (1, 20, 115)]),
        (0, [(0, 0, 90), (1, 20, 110)]),
    ],
)
def test_historical_correction(corrected, expected):
    result = reconcile_statistics(
        readings({0: corrected}),
        readings({0: 10, 1: 20}),
        readings({0: 100, 1: 120}),
        Decimal(90),
    )

    assert_statistics(result, expected)


def test_multiple_corrections():
    result = reconcile_statistics(
        readings({0: 15, 2: 5}),
        readings({0: 10, 1: 20, 2: 10, 3: 10}),
        readings({0: 10, 1: 30, 2: 40, 3: 50}),
        Decimal(0),
    )

    assert_statistics(
        result,
        [
            (0, 15, 15),
            (1, 20, 35),
            (2, 5, 40),
            (3, 10, 50),
        ],
    )


def test_existing_manual_offset_is_preserved():
    result = reconcile_statistics(
        readings({1: 15}),
        readings({0: 10, 2: 20, 3: 5}),
        readings({0: 100, 2: 120, 3: 150}),
        Decimal(90),
    )

    assert_statistics(
        result,
        [(1, 15, 115), (2, 20, 135), (3, 5, 165)],
    )


def test_missing_incoming_data_does_not_delete_history():
    result = reconcile_statistics(
        readings({0: 15}),
        readings({0: 10, 1: 20, 2: 30}),
        readings({0: 10, 1: 30, 2: 60}),
        Decimal(0),
    )

    assert_statistics(
        result,
        [(0, 15, 15), (1, 20, 35), (2, 30, 65)],
    )


def test_zero_consumption_is_not_missing():
    result = reconcile_statistics(
        readings({1: 0}),
        readings({0: 10, 2: 20}),
        readings({0: 10, 2: 30}),
        Decimal(0),
    )

    assert_statistics(
        result,
        [(1, 0, 10), (2, 20, 30)],
    )


def test_empty_incoming_data():
    assert (
        reconcile_statistics(
            {},
            readings({0: 10}),
            readings({0: 100}),
            Decimal(90),
        )
        == []
    )


def test_repeated_correction_is_idempotent():
    incoming = readings({0: 15, 1: 7})

    values = readings({0: 10, 2: 20})
    sums = readings({0: 100, 2: 120})

    result = reconcile_statistics(
        incoming,
        values,
        sums,
        Decimal(90),
    )

    assert_statistics(
        result,
        [(0, 15, 105), (1, 7, 112), (2, 20, 132)],
    )

    for item in result:
        values[item["start"]] = Decimal(str(item["state"]))
        sums[item["start"]] = Decimal(str(item["sum"]))

    assert (
        reconcile_statistics(
            incoming,
            values,
            sums,
            Decimal(90),
        )
        == []
    )


def test_fractional_consumption():
    result = reconcile_statistics(
        readings({0: "0.1", 1: "0.2", 2: "0.3"}),
        {},
        {},
        Decimal(0),
    )

    assert_statistics(
        result,
        [(0, 0.1, 0.1), (1, 0.2, 0.3), (2, 0.3, 0.6)],
    )
