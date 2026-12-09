"""Tests for MyMeter diagnostics."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

from mymeter_api import ConsumptionRecord

from custom_components.mymeter.diagnostics import (
    async_get_config_entry_diagnostics,
)


async def test_credentials_are_not_exposed():
    """Diagnostics must never expose authentication credentials."""
    secret = "private-test-cookie-123456"

    coordinator = SimpleNamespace(
        timezone="America/Chicago",
        history_days=30,
        retention_days=30,
        update_interval=None,
        last_update_success=True,
        last_exception=None,
        statistics_task=None,
        closed=False,
        meter=None,
        interval=None,
        usage_type=None,
        data=[],
    )

    entry = SimpleNamespace(
        entry_id="test-entry",
        data={
            "url": "https://private.example.com",
            "remember_me": secret,
            "timezone": "America/Chicago",
            "meter_id": "private-meter-id",
            "interval_id": "hourly",
            "usage_type_id": "consumption",
        },
        options={},
        runtime_data=coordinator,
    )

    result = await async_get_config_entry_diagnostics(None, entry)

    serialized = json.dumps(result, default=str)

    assert secret not in serialized
    assert "private.example.com" not in serialized
    assert "private-meter-id" not in serialized


async def test_consumption_values_are_not_exposed():
    """Diagnostics must not expose individual consumption values."""
    coordinator = SimpleNamespace(
        timezone="America/Chicago",
        history_days=30,
        retention_days=30,
        update_interval=None,
        last_update_success=True,
        last_exception=None,
        statistics_task=None,
        closed=False,
        meter=None,
        interval=None,
        usage_type=None,
        data=[
            ConsumptionRecord(
                timestamp=datetime(2026, 11, 1, 12, tzinfo=UTC),
                value=Decimal("987654.321"),
                unit="gal",
                meter_id="private-meter-id",
            ),
        ],
    )

    entry = SimpleNamespace(
        entry_id="test-entry",
        data={"timezone": "America/Chicago"},
        options={},
        runtime_data=coordinator,
    )

    result = await async_get_config_entry_diagnostics(None, entry)

    serialized = json.dumps(result, default=str)

    assert "987654.321" not in serialized
    assert "private-meter-id" not in serialized
