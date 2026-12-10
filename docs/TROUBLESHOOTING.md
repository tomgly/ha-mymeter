# Troubleshooting

This guide covers common issues when configuring and using
MyMeter for Home Assistant.

## Quick Reference

| Problem | Possible Cause |
| --- | --- |
| MyMeter does not appear | Installation or restart is incomplete. |
| Authentication fails | Invalid or expired authentication cookie. |
| No meters are available | The account has no accessible meters. |
| Hourly data is unavailable | The selected meter does not support hourly readings. |
| Consumption data is delayed | The provider has not published new readings. |
| Monthly consumption is unavailable | No valid readings or inconsistent measurement units. |
| Energy Dashboard data is missing | Statistics import is incomplete or the source is incorrect. |
| Reauthentication fails | The replacement cookie does not provide access to the existing meter. |

## Installation Issues

### MyMeter Does Not Appear

If MyMeter does not appear when adding an integration:

1. Verify that your Home Assistant version meets the minimum
   requirements.
2. Confirm that the integration was installed successfully.
3. Restart Home Assistant.
4. Search for MyMeter again.
5. Check the Home Assistant logs for integration loading errors.

For manual installations, confirm that the following file exists:

```text
custom_components/mymeter/manifest.json
```

An additional nested `mymeter` directory may prevent Home Assistant
from discovering the integration.

### Integration Fails to Load

Check the Home Assistant logs for:

- Missing Python dependencies.
- Unsupported Home Assistant versions.
- Incomplete integration files.
- Configuration entry setup failures.

Use an official release package rather than a partial copy of
the repository.

## Authentication Issues

### Invalid or Expired Cookie

If Home Assistant reports an authentication error:

1. Open your utility provider's MyMeter portal.
2. Confirm that you can sign in successfully.
3. Obtain a new `MM_RememberMe` cookie.
4. Copy only the cookie value.
5. Retry configuration or reauthentication.

Do not include the cookie name, surrounding quotation marks,
or unrelated cookies.

### Authentication Works in the Browser but Not in Home Assistant

Verify that:

- The provider URL belongs to the same portal as the cookie.
- The provider URL uses HTTPS.
- The correct `MM_RememberMe` cookie was copied.
- The cookie has not expired or been revoked.
- The Home Assistant host can reach the provider's portal.

### Reauthentication Requests Continue

Repeated authentication failures may indicate that the provider
has invalidated the cookie or changed its authentication behavior.

Obtain a new cookie and try again.

If the problem continues, submit a bug report with sanitized logs.

### Wrong Account

During reauthentication, the replacement credentials must provide
access to the configured meter, interval, and usage type.

A cookie from a different account may not be accepted even if
authentication itself succeeds.

## Connection Issues

### Cannot Connect to MyMeter

Check the following:

- The provider URL is correct.
- The provider's portal is currently available.
- Home Assistant has working internet connectivity.
- DNS resolution and HTTPS connections are working.

Temporary provider or network failures may resolve during a
subsequent update.

## Meter and Usage Type Issues

### No Meters Found

Confirm that your utility account contains at least one
accessible meter in the provider's MyMeter portal.

### No Hourly Interval

MyMeter requires hourly consumption data.

If the selected meter only provides daily, monthly, or billing
period data, it cannot currently be configured.

Check whether another meter associated with your account provides
hourly readings.

### No Usage Types Found

The selected meter must expose at least one available usage type.

Verify that consumption information is available in the provider's
portal.

### Already Configured

The same provider, meter, and usage type combination cannot be
configured more than once.

Use the existing configuration entry or select a different
meter or usage type.

## Consumption Data Issues

### Data Is Not Updating

Check the Last reading and Last update sensors.

| Last Update | Last Reading | Interpretation |
| --- | --- | --- |
| Recent | Recent | Data retrieval and reading availability are up to date. |
| Recent | Older | The provider may not have published new readings. |
| Older | Older | Data retrieval may be delayed or failing. |
| Unavailable | Unavailable | Check integration availability and logs. |

MyMeter cannot retrieve readings that the utility provider has
not published.

Reducing the update interval does not resolve provider-side
reading delays.

### Monthly Consumption Is Unavailable

Possible causes include:

- No valid readings for the current calendar month.
- Inconsistent measurement units.
- An unsuccessful coordinator update.

Check the provider portal, diagnostic sensors, and integration logs.

### Monthly Consumption Does Not Match the Provider Portal

Verify that:

- The provider timezone is correct.
- Both totals cover the same calendar period.
- Both totals use the same measurement unit.
- The provider has published all relevant hourly readings.
- The same meter and usage type are being compared.

The integration does not estimate missing consumption readings.

Billing-period totals may differ from calendar-month totals.

### Historical Data Is Missing

The requested history period determines the initial historical
retrieval window, subject to a minimum of 30 days.

If older data is required:

1. Open the integration options.
2. Increase the requested history period.
3. Save the options.
4. Allow the integration to retrieve and import historical data.

The provider may limit how much historical data is available.

### Readings Change After Import

Utility providers may publish delayed readings or correct
previously reported consumption values.

MyMeter reconciles available readings during subsequent updates.

Changes to previously displayed consumption totals may therefore
be expected.

## Energy Dashboard Issues

### MyMeter Is Not Listed as a Consumption Source

1. Confirm that the integration is working.
2. Check whether valid hourly readings are available.
3. Allow the initial statistics import to complete.
4. Verify that the measurement unit is supported by the selected
   Energy Dashboard category.
5. Check Home Assistant logs for statistics import errors.

### Energy Dashboard Shows Incorrect Consumption

Make sure the selected source is the imported MyMeter consumption
statistics.

Do not use the Monthly consumption sensor as the Energy Dashboard
consumption source.

Also verify the provider timezone, measurement unit, and selected
meter or usage type.

### Statistics Import Errors

Statistics import may fail when:

- Incoming readings contain inconsistent measurement units.
- Existing statistics use a different measurement unit.
- Existing cumulative statistics are incomplete or invalid.
- Home Assistant Recorder encounters an error.

Review the integration logs before modifying or deleting existing
statistics.

## Diagnostics

MyMeter supports Home Assistant integration diagnostics.

To download diagnostics:

1. Open **Settings > Devices & services**.
2. Locate the relevant MyMeter configuration entry.
3. Open the entry's menu.
4. Select the diagnostics download option.

Diagnostics include:

- Configured timezone.
- Requested history period.
- Update interval.
- Coordinator status.
- Statistics import status.
- Record counts.
- Measurement units.
- Available timestamp range.

Authentication cookies, account identifiers, meter identifiers,
and raw consumption values are not included in the MyMeter
diagnostic payload.

Always review downloaded diagnostics before sharing them publicly.

## Debug Logging

To enable debug logging for the integration, use Home Assistant's
integration debug logging controls.

Alternatively, the following configuration can be added to
`configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.mymeter: debug
```

Restart Home Assistant after changing the YAML configuration.

Disable debug logging after collecting the necessary information.

## Reporting Issues

If the problem persists, open an issue using the
[Bug Report template](https://github.com/tomgly/ha-mymeter/issues/new?template=bug_report.yml).

Include:

- MyMeter integration version.
- Home Assistant version.
- Installation type.
- A description of the problem.
- Steps to reproduce the issue.
- Relevant sanitized logs.
- Diagnostics, when available.

Never include authentication cookies, account credentials,
account identifiers, meter identifiers, or private consumption
data in public reports.

For security vulnerabilities, follow the
[Security Policy](../SECURITY.md).
