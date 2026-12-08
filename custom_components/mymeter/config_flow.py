"""Config flow for the MyMeter integration."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_URL
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from mymeter_api import MyMeterClient, MyMeterError

from .const import (
    CONF_INTERVAL_ID,
    CONF_METER_ID,
    CONF_REMEMBER_ME,
    CONF_TIMEZONE,
    CONF_USAGE_TYPE_ID,
    DOMAIN,
)


class MyMeterConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for MyMeter."""

    VERSION = 1

    def __init__(self):
        """Initialize the config flow."""
        self._connection_data = {}
        self._meters = {}

    async def async_step_user(self, user_input=None):
        """Handle connection settings."""
        errors = {}

        if user_input is not None:
            try:
                ZoneInfo(user_input[CONF_TIMEZONE])
            except ZoneInfoNotFoundError, ValueError:
                errors[CONF_TIMEZONE] = "invalid_timezone"

            if not errors:
                try:
                    async with MyMeterClient(
                        base_url=user_input[CONF_URL],
                        remember_me=user_input[CONF_REMEMBER_ME],
                        timezone=user_input[CONF_TIMEZONE],
                        session=async_get_clientsession(self.hass),
                    ) as client:
                        await client.authenticate()
                        meters = await client.get_meters()

                    if not meters:
                        errors["base"] = "no_meters"
                    else:
                        self._connection_data = user_input
                        self._meters = {str(meter.id): meter for meter in meters}
                        return await self.async_step_meter()

                except MyMeterError:
                    errors["base"] = "cannot_connect"

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(  # type: ignore[arg-type]
                {
                    vol.Required(CONF_URL): selector.TextSelector(),
                    vol.Required(CONF_REMEMBER_ME): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD
                        )
                    ),
                    vol.Required(
                        CONF_TIMEZONE,
                        default=self.hass.config.time_zone,
                    ): selector.TextSelector(),
                }
            ),
            errors=errors,
        )

    async def async_step_meter(self, user_input=None):
        """Handle meter selection."""
        errors = {}

        if user_input is not None:
            meter_id = user_input[CONF_METER_ID]
            meter = self._meters[meter_id]

            try:
                async with MyMeterClient(
                    base_url=self._connection_data[CONF_URL],
                    remember_me=self._connection_data[CONF_REMEMBER_ME],
                    timezone=self._connection_data[CONF_TIMEZONE],
                    session=async_get_clientsession(self.hass),
                ) as client:
                    await client.authenticate()
                    intervals = await client.get_intervals(meter)
                    usage_types = await client.get_usage_types(meter)

                hourly = next(
                    (
                        interval
                        for interval in intervals
                        if interval.name.strip().casefold() == "hourly"
                    ),
                    None,
                )

                if hourly is None:
                    errors["base"] = "no_hourly_interval"
                elif not usage_types:
                    errors["base"] = "no_usage_types"
                else:
                    self._meter = meter
                    self._interval = hourly
                    self._usage_types = {str(usage.id): usage for usage in usage_types}
                    return await self.async_step_usage()

            except MyMeterError:
                errors["base"] = "cannot_connect"

        return self.async_show_form(
            step_id="meter",
            data_schema=vol.Schema(  # type: ignore[arg-type]
                {
                    vol.Required(CONF_METER_ID): vol.In(
                        {
                            meter_id: meter.name
                            for meter_id, meter in self._meters.items()
                        }
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_usage(self, user_input=None):
        """Handle usage type selection."""
        if user_input is not None:
            usage = self._usage_types[user_input[CONF_USAGE_TYPE_ID]]

            unique_id = (
                f"{self._connection_data[CONF_URL].rstrip('/')}:"
                f"{self._meter.id}:{usage.id}"
            )

            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()

            return self.async_create_entry(
                title=f"MyMeter - {self._meter.name}",
                data={
                    **self._connection_data,
                    CONF_METER_ID: str(self._meter.id),
                    CONF_INTERVAL_ID: str(self._interval.id),
                    CONF_USAGE_TYPE_ID: str(usage.id),
                },
            )

        return self.async_show_form(
            step_id="usage",
            data_schema=vol.Schema(  # type: ignore[arg-type]
                {
                    vol.Required(CONF_USAGE_TYPE_ID): vol.In(
                        {
                            usage_id: usage.name
                            for usage_id, usage in self._usage_types.items()
                        }
                    )
                }
            ),
        )
