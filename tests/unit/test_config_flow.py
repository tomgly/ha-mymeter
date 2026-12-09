"""Tests for MyMeter configuration and reauthentication flows."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from mymeter_api import (
    AuthenticationError,
    Interval,
    Meter,
    MyMeterError,
    UsageType,
    UtilityService,
)
from probatio.error import MultipleInvalid

from custom_components.mymeter.config_flow import (
    MyMeterConfigFlow,
    MyMeterOptionsFlow,
)
from custom_components.mymeter.const import (
    CONF_HISTORY_DAYS,
    CONF_INTERVAL_ID,
    CONF_METER_ID,
    CONF_REMEMBER_ME,
    CONF_SCAN_INTERVAL,
    CONF_TIMEZONE,
    CONF_USAGE_TYPE_ID,
    DEFAULT_HISTORY_DAYS,
    DEFAULT_SCAN_INTERVAL,
    MAX_HISTORY_DAYS,
    MAX_SCAN_INTERVAL,
    MIN_HISTORY_DAYS,
    MIN_SCAN_INTERVAL,
)

METER = Meter(
    id="meter-1",
    name="Water meter",
    service=UtilityService(id="water", name="Water"),
)

HOURLY = Interval(id="hourly-1", name="Hourly")
DAILY = Interval(id="daily-1", name="Daily")

USAGE = UsageType(
    id="usage-1",
    name="Consumption",
    unit="gal",
)

USER_INPUT = {
    "url": " https://example.com/ ",
    CONF_REMEMBER_ME: " test-cookie ",
    CONF_TIMEZONE: "America/Chicago",
}

ENTRY_DATA = {
    "url": "https://example.com",
    CONF_REMEMBER_ME: "test-cookie",
    CONF_TIMEZONE: "America/Chicago",
    CONF_METER_ID: METER.id,
    CONF_INTERVAL_ID: HOURLY.id,
    CONF_USAGE_TYPE_ID: USAGE.id,
}

UNIQUE_ID = "https://example.com:meter-1:usage-1"


@pytest.fixture
def client():
    """Create an isolated asynchronous API client."""
    instance = MagicMock()

    instance.authenticate = AsyncMock()
    instance.get_meters = AsyncMock(return_value=[METER])
    instance.get_intervals = AsyncMock(return_value=[DAILY, HOURLY])
    instance.get_usage_types = AsyncMock(return_value=[USAGE])

    instance.__aenter__ = AsyncMock(return_value=instance)
    instance.__aexit__ = AsyncMock(return_value=False)

    return instance


@pytest.fixture
def flow(monkeypatch, client):
    """Create the actual flow with isolated HA flow management."""
    instance = MyMeterConfigFlow()

    instance.hass = SimpleNamespace(
        config=SimpleNamespace(time_zone="America/Chicago"),
    )
    instance.context = {}

    monkeypatch.setattr(
        instance,
        "_create_client",
        MagicMock(return_value=client),
    )

    monkeypatch.setattr(
        instance,
        "async_show_form",
        lambda **kwargs: {"type": "form", **kwargs},
    )

    monkeypatch.setattr(
        instance,
        "async_create_entry",
        lambda **kwargs: {"type": "create_entry", **kwargs},
    )

    monkeypatch.setattr(
        instance,
        "async_abort",
        lambda **kwargs: {"type": "abort", **kwargs},
    )

    monkeypatch.setattr(
        instance,
        "async_set_unique_id",
        AsyncMock(),
    )

    monkeypatch.setattr(
        instance,
        "_abort_if_unique_id_configured",
        MagicMock(),
    )

    return instance


async def test_initial_form(flow):
    result = await flow.async_step_user()

    assert result["type"] == "form"
    assert result["step_id"] == "user"
    assert result["errors"] == {}


async def test_successful_configuration(flow, client):
    result = await flow.async_step_user(USER_INPUT)

    assert result["step_id"] == "meter"

    flow._create_client.assert_called_once_with(
        {
            "url": "https://example.com",
            CONF_REMEMBER_ME: "test-cookie",
            CONF_TIMEZONE: "America/Chicago",
        }
    )

    client.authenticate.assert_awaited_once()
    client.get_meters.assert_awaited_once()

    result = await flow.async_step_meter({CONF_METER_ID: METER.id})

    assert result["step_id"] == "usage"

    client.get_intervals.assert_awaited_once_with(METER)
    client.get_usage_types.assert_awaited_once_with(METER)

    result = await flow.async_step_usage({CONF_USAGE_TYPE_ID: USAGE.id})

    assert result["type"] == "create_entry"
    assert result["title"] == "MyMeter Water meter"
    assert result["data"] == ENTRY_DATA

    flow.async_set_unique_id.assert_awaited_once_with(UNIQUE_ID)
    flow._abort_if_unique_id_configured.assert_called_once()

    assert client.__aenter__.await_count == 2
    assert client.__aexit__.await_count == 2


async def test_invalid_timezone(flow):
    result = await flow.async_step_user(
        {
            **USER_INPUT,
            CONF_TIMEZONE: "Invalid/Timezone",
        }
    )

    assert result["errors"] == {
        CONF_TIMEZONE: "invalid_timezone",
    }

    flow._create_client.assert_not_called()


@pytest.mark.parametrize(
    ("exception", "expected"),
    [
        (AuthenticationError("Invalid credentials"), "invalid_auth"),
        (MyMeterError("Connection failed"), "cannot_connect"),
        (ValueError("Invalid input"), "invalid_input"),
    ],
)
async def test_user_step_errors(flow, client, exception, expected):
    client.authenticate.side_effect = exception

    result = await flow.async_step_user(USER_INPUT)

    assert result["step_id"] == "user"
    assert result["errors"] == {"base": expected}

    client.__aexit__.assert_awaited_once()


async def test_no_meters(flow, client):
    client.get_meters.return_value = []

    result = await flow.async_step_user(USER_INPUT)

    assert result["errors"] == {"base": "no_meters"}


async def test_invalid_meter_selection(flow, client):
    await flow.async_step_user(USER_INPUT)

    result = await flow.async_step_meter({CONF_METER_ID: "unknown"})

    assert result["errors"] == {"base": "invalid_meter"}

    client.get_intervals.assert_not_awaited()


async def test_no_hourly_interval(flow, client):
    await flow.async_step_user(USER_INPUT)

    client.get_intervals.return_value = [DAILY]

    result = await flow.async_step_meter({CONF_METER_ID: METER.id})

    assert result["errors"] == {
        "base": "no_hourly_interval",
    }

    client.get_usage_types.assert_not_awaited()


async def test_no_usage_types(flow, client):
    await flow.async_step_user(USER_INPUT)

    client.get_usage_types.return_value = []

    result = await flow.async_step_meter({CONF_METER_ID: METER.id})

    assert result["errors"] == {"base": "no_usage_types"}


async def test_meter_step_authentication_failure(flow, client):
    await flow.async_step_user(USER_INPUT)

    client.get_intervals.side_effect = AuthenticationError("Authentication failed")

    result = await flow.async_step_meter({CONF_METER_ID: METER.id})

    assert result["type"] == "abort"
    assert result["reason"] == "invalid_auth"


async def test_meter_step_connection_failure_and_recovery(flow, client):
    await flow.async_step_user(USER_INPUT)

    client.get_intervals.side_effect = MyMeterError("Connection failed")

    result = await flow.async_step_meter({CONF_METER_ID: METER.id})

    assert result["errors"] == {"base": "cannot_connect"}

    client.get_intervals.side_effect = None

    result = await flow.async_step_meter({CONF_METER_ID: METER.id})

    assert result["step_id"] == "usage"


async def test_usage_without_meter_aborts(flow):
    result = await flow.async_step_usage()

    assert result["type"] == "abort"
    assert result["reason"] == "invalid_meter"


async def test_invalid_usage_selection(flow):
    await flow.async_step_user(USER_INPUT)
    await flow.async_step_meter({CONF_METER_ID: METER.id})

    result = await flow.async_step_usage({CONF_USAGE_TYPE_ID: "unknown"})

    assert result["errors"] == {
        "base": "invalid_usage_type",
    }

    flow.async_set_unique_id.assert_not_awaited()


@pytest.fixture
def reauth_entry(monkeypatch, flow):
    """Provide an existing configuration entry."""
    entry = SimpleNamespace(
        data=ENTRY_DATA.copy(),
        unique_id=UNIQUE_ID,
        entry_id="existing-entry",
        options={CONF_HISTORY_DAYS: 90},
    )

    monkeypatch.setattr(
        flow,
        "_get_reauth_entry",
        MagicMock(return_value=entry),
    )

    monkeypatch.setattr(
        flow,
        "async_update_reload_and_abort",
        MagicMock(
            return_value={
                "type": "abort",
                "reason": "reauth_successful",
            }
        ),
    )

    return entry


async def test_reauthentication_initial_form(flow, reauth_entry):
    result = await flow.async_step_reauth(reauth_entry.data)

    assert result["type"] == "form"
    assert result["step_id"] == "reauth_confirm"
    assert result["errors"] == {}


async def test_reauthentication_success(flow, client, reauth_entry):
    original_data = reauth_entry.data.copy()

    result = await flow.async_step_reauth_confirm(
        {CONF_REMEMBER_ME: " replacement-cookie "}
    )

    assert result["reason"] == "reauth_successful"

    flow._create_client.assert_called_once_with(
        {
            **original_data,
            CONF_REMEMBER_ME: "replacement-cookie",
        }
    )

    client.authenticate.assert_awaited_once()
    client.get_intervals.assert_awaited_once_with(METER)
    client.get_usage_types.assert_awaited_once_with(METER)

    flow.async_update_reload_and_abort.assert_called_once_with(
        reauth_entry,
        data_updates={
            CONF_REMEMBER_ME: "replacement-cookie",
        },
    )

    assert reauth_entry.unique_id == UNIQUE_ID
    assert reauth_entry.data == original_data

    flow.async_set_unique_id.assert_not_awaited()


@pytest.mark.parametrize(
    "method",
    [
        "get_meters",
        "get_intervals",
        "get_usage_types",
    ],
)
async def test_reauthentication_rejects_wrong_account(
    flow,
    client,
    reauth_entry,
    method,
):
    getattr(client, method).return_value = []

    result = await flow.async_step_reauth_confirm(
        {CONF_REMEMBER_ME: "wrong-account-cookie"}
    )

    assert result["type"] == "abort"
    assert result["reason"] == "wrong_account"

    flow.async_update_reload_and_abort.assert_not_called()

    assert reauth_entry.data == ENTRY_DATA


@pytest.mark.parametrize(
    ("exception", "expected"),
    [
        (AuthenticationError("Invalid credentials"), "invalid_auth"),
        (MyMeterError("Connection failed"), "cannot_connect"),
        (ValueError("Invalid input"), "invalid_input"),
    ],
)
async def test_reauthentication_failure(
    flow,
    client,
    reauth_entry,
    exception,
    expected,
):
    client.authenticate.side_effect = exception

    result = await flow.async_step_reauth_confirm(
        {CONF_REMEMBER_ME: "replacement-cookie"}
    )

    assert result["step_id"] == "reauth_confirm"
    assert result["errors"] == {"base": expected}

    flow.async_update_reload_and_abort.assert_not_called()

    assert reauth_entry.data == ENTRY_DATA


def test_options_flow_factory():
    assert isinstance(
        MyMeterConfigFlow.async_get_options_flow(MagicMock()),
        MyMeterOptionsFlow,
    )


@pytest.fixture
def options_flow(monkeypatch):
    """Create an isolated options flow."""
    instance = MyMeterOptionsFlow()

    entry = SimpleNamespace(options={})

    monkeypatch.setattr(
        MyMeterOptionsFlow,
        "config_entry",
        property(lambda self: entry),
    )

    monkeypatch.setattr(
        instance,
        "async_show_form",
        lambda **kwargs: {"type": "form", **kwargs},
    )

    monkeypatch.setattr(
        instance,
        "async_create_entry",
        lambda **kwargs: {"type": "create_entry", **kwargs},
    )

    return instance, entry


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        (
            {},
            {
                CONF_SCAN_INTERVAL: int(DEFAULT_SCAN_INTERVAL.total_seconds()),
                CONF_HISTORY_DAYS: DEFAULT_HISTORY_DAYS,
            },
        ),
        (
            {
                CONF_SCAN_INTERVAL: 1800,
                CONF_HISTORY_DAYS: 90,
            },
            {
                CONF_SCAN_INTERVAL: 1800,
                CONF_HISTORY_DAYS: 90,
            },
        ),
    ],
)
async def test_options_defaults(options_flow, options, expected):
    flow, entry = options_flow
    entry.options = options

    result = await flow.async_step_init()

    assert result["step_id"] == "init"
    assert result["data_schema"]({}) == expected


@pytest.mark.parametrize(
    ("interval", "days"),
    [
        (1800, 90),
        (MIN_SCAN_INTERVAL, MIN_HISTORY_DAYS),
        (MAX_SCAN_INTERVAL, MAX_HISTORY_DAYS),
    ],
)
async def test_options_update(options_flow, interval, days):
    flow, _ = options_flow

    form = await flow.async_step_init()

    validated = form["data_schema"](
        {
            CONF_SCAN_INTERVAL: interval,
            CONF_HISTORY_DAYS: days,
        }
    )

    result = await flow.async_step_init(validated)

    assert result["type"] == "create_entry"
    assert result["data"] == {
        CONF_SCAN_INTERVAL: interval,
        CONF_HISTORY_DAYS: days,
    }


@pytest.mark.parametrize(
    ("interval", "days"),
    [
        (MIN_SCAN_INTERVAL - 1, 30),
        (MAX_SCAN_INTERVAL + 1, 30),
        (3600, MIN_HISTORY_DAYS - 1),
        (3600, MAX_HISTORY_DAYS + 1),
    ],
)
async def test_options_out_of_bounds(options_flow, interval, days):
    flow, _ = options_flow

    result = await flow.async_step_init()

    with pytest.raises(MultipleInvalid):
        result["data_schema"](
            {
                CONF_SCAN_INTERVAL: interval,
                CONF_HISTORY_DAYS: days,
            }
        )
