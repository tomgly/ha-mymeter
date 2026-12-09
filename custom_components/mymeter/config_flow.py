"""Config flow for MyMeter."""

from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import probatio
from homeassistant import config_entries
from homeassistant.const import CONF_URL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from mymeter_api import (
    AuthenticationError,
    Interval,
    Meter,
    MyMeterClient,
    MyMeterError,
    UsageType,
)

from .const import (
    CONF_HISTORY_DAYS,
    CONF_INTERVAL_ID,
    CONF_METER_ID,
    CONF_REMEMBER_ME,
    CONF_SCAN_INTERVAL,
    CONF_TIMEZONE,
    CONF_USAGE_TYPE_ID,
    DEFAULT_HISTORY_DAYS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_HISTORY_DAYS,
    MAX_SCAN_INTERVAL,
    MIN_HISTORY_DAYS,
    MIN_SCAN_INTERVAL,
)


class MyMeterConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a MyMeter config flow."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._data: dict[str, Any] = {}
        self._meters: list[Meter] = []
        self._usage_types: list[UsageType] = []
        self._meter: Meter | None = None
        self._interval: Interval | None = None

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Return the options flow."""
        return MyMeterOptionsFlow()

    def _create_client(
        self,
        data: dict[str, Any],
    ) -> MyMeterClient:
        """Create an isolated MyMeter client."""
        return MyMeterClient(
            base_url=data[CONF_URL],
            remember_me=data[CONF_REMEMBER_ME],
            timezone=data[CONF_TIMEZONE],
            session=async_get_clientsession(self.hass),
        )

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Handle initial configuration."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                ZoneInfo(user_input[CONF_TIMEZONE])

                self._data = {
                    **user_input,
                    CONF_URL: user_input[CONF_URL].strip().rstrip("/"),
                    CONF_REMEMBER_ME: user_input[CONF_REMEMBER_ME].strip(),
                }

                async with self._create_client(self._data) as client:
                    await client.authenticate()
                    self._meters = await client.get_meters()

                if not self._meters:
                    errors["base"] = "no_meters"
                else:
                    return await self.async_step_meter()

            except ZoneInfoNotFoundError:
                errors[CONF_TIMEZONE] = "invalid_timezone"
            except AuthenticationError:
                errors["base"] = "invalid_auth"
            except ValueError:
                errors["base"] = "invalid_input"
            except MyMeterError:
                errors["base"] = "cannot_connect"

        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_URL): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.URL)
                    ),
                    probatio.Required(CONF_REMEMBER_ME): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    ),
                    probatio.Required(
                        CONF_TIMEZONE,
                        default=self.hass.config.time_zone,
                    ): TextSelector(),
                }
            ),
            errors=errors,
        )

    async def async_step_meter(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Select a utility meter."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._meter = next(
                (
                    meter
                    for meter in self._meters
                    if meter.id == user_input[CONF_METER_ID]
                ),
                None,
            )

            if self._meter is None:
                errors["base"] = "invalid_meter"
            else:
                try:
                    async with self._create_client(self._data) as client:
                        intervals = await client.get_intervals(self._meter)

                        self._interval = next(
                            (
                                interval
                                for interval in intervals
                                if interval.name.casefold() == "hourly"
                            ),
                            None,
                        )

                        if self._interval is None:
                            errors["base"] = "no_hourly_interval"
                        else:
                            self._usage_types = await client.get_usage_types(
                                self._meter
                            )

                            if not self._usage_types:
                                errors["base"] = "no_usage_types"
                            else:
                                return await self.async_step_usage()

                except AuthenticationError:
                    return self.async_abort(reason="invalid_auth")
                except MyMeterError:
                    errors["base"] = "cannot_connect"

        return self.async_show_form(
            step_id="meter",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_METER_ID): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(
                                    value=meter.id,
                                    label=meter.name,
                                )
                                for meter in self._meters
                            ]
                        )
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_usage(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Select the usage type."""
        errors: dict[str, str] = {}

        if self._meter is None or self._interval is None:
            return self.async_abort(reason="invalid_meter")

        if user_input is not None:
            usage = next(
                (
                    item
                    for item in self._usage_types
                    if item.id == user_input[CONF_USAGE_TYPE_ID]
                ),
                None,
            )

            if usage is None:
                errors["base"] = "invalid_usage_type"
            else:
                unique_id = f"{self._data[CONF_URL]}:{self._meter.id}:{usage.id}"

                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()

                return self.async_create_entry(
                    title=f"MyMeter {self._meter.name}",
                    data={
                        **self._data,
                        CONF_METER_ID: self._meter.id,
                        CONF_INTERVAL_ID: self._interval.id,
                        CONF_USAGE_TYPE_ID: usage.id,
                    },
                )

        return self.async_show_form(
            step_id="usage",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_USAGE_TYPE_ID): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(
                                    value=usage.id,
                                    label=usage.name,
                                )
                                for usage in self._usage_types
                            ]
                        )
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self,
        entry_data: dict[str, Any],
    ) -> config_entries.ConfigFlowResult:
        """Start reauthentication."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Validate replacement credentials."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()

        if user_input is not None:
            remember_me = user_input[CONF_REMEMBER_ME].strip()

            data = {
                **entry.data,
                CONF_REMEMBER_ME: remember_me,
            }

            try:
                async with self._create_client(data) as client:
                    await client.authenticate()
                    meters = await client.get_meters()

                    meter = next(
                        (
                            item
                            for item in meters
                            if item.id == entry.data[CONF_METER_ID]
                        ),
                        None,
                    )

                    if meter is None:
                        return self.async_abort(reason="wrong_account")

                    intervals = await client.get_intervals(meter)
                    usage_types = await client.get_usage_types(meter)

                    if not any(
                        item.id == entry.data[CONF_INTERVAL_ID] for item in intervals
                    ):
                        return self.async_abort(reason="wrong_account")

                    if not any(
                        item.id == entry.data[CONF_USAGE_TYPE_ID]
                        for item in usage_types
                    ):
                        return self.async_abort(reason="wrong_account")

                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_REMEMBER_ME: remember_me,
                    },
                )

            except AuthenticationError:
                errors["base"] = "invalid_auth"
            except ValueError:
                errors["base"] = "invalid_input"
            except MyMeterError:
                errors["base"] = "cannot_connect"

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_REMEMBER_ME): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            errors=errors,
        )


class MyMeterOptionsFlow(config_entries.OptionsFlowWithReload):
    """Manage MyMeter options."""

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Configure update interval and history."""
        if user_input is not None:
            return self.async_create_entry(
                title="",
                data={
                    CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                    CONF_HISTORY_DAYS: int(user_input[CONF_HISTORY_DAYS]),
                },
            )

        return self.async_show_form(
            step_id="init",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_SCAN_INTERVAL,
                        default=self.config_entry.options.get(
                            CONF_SCAN_INTERVAL,
                            int(DEFAULT_SCAN_INTERVAL.total_seconds()),
                        ),
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL,
                            max=MAX_SCAN_INTERVAL,
                            step=300,
                            mode=NumberSelectorMode.BOX,
                            unit_of_measurement="s",
                        )
                    ),
                    probatio.Required(
                        CONF_HISTORY_DAYS,
                        default=self.config_entry.options.get(
                            CONF_HISTORY_DAYS,
                            DEFAULT_HISTORY_DAYS,
                        ),
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_HISTORY_DAYS,
                            max=MAX_HISTORY_DAYS,
                            step=1,
                            mode=NumberSelectorMode.BOX,
                            unit_of_measurement="days",
                        )
                    ),
                }
            ),
        )
