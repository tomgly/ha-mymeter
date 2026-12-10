# User Guide

This guide explains how to install, configure, and use MyMeter
for Home Assistant.

## Requirements

Before getting started, make sure you have:

- Home Assistant 2026.12.0 or later.
- An active account with a MyMeter-powered utility provider.
- Access to hourly consumption data.
- Your provider's `MM_RememberMe` authentication cookie.
- Your provider's IANA timezone.

## Installation

### Marketplace

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=tomgly&repository=ha-mymeter&category=integration)

1. Open the repository using the button above.
2. Download MyMeter.
3. Restart Home Assistant.

Alternatively, add the following repository manually through
the Marketplace custom repositories menu as an integration:

https://github.com/tomgly/ha-mymeter

### Manual Installation

1. Download `mymeter.zip` from the
   [latest release](https://github.com/tomgly/ha-mymeter/releases/latest).
2. Create the `custom_components/mymeter` directory inside your
   Home Assistant configuration directory, if it does not already exist.
3. Extract the ZIP archive into that directory.
4. Restart Home Assistant.

The resulting directory structure should look like this:

```text
config/
└── custom_components/
    └── mymeter/
        ├── __init__.py
        ├── manifest.json
        ├── config_flow.py
        ├── sensor.py
        ├── brand/
        ├── translations/
        └── ...
```

Make sure the integration files are directly inside the
`custom_components/mymeter` directory.

## Authentication

MyMeter uses the `MM_RememberMe` cookie from your utility provider's
MyMeter portal.

Your account password is not required by the integration.

### Obtain the Authentication Cookie

Using a desktop web browser:

1. Open your utility provider's MyMeter portal.
2. Sign in to your account.
3. Enable the Remember Me option when signing in, if available.
4. Open the browser's developer tools.
5. Open the cookie storage for the MyMeter portal.
6. Locate the cookie named `MM_RememberMe`.
7. Copy its value.

Common browser locations:

| Browser | Developer Tools Location |
| --- | --- |
| Chrome | Application > Storage > Cookies |
| Edge | Application > Storage > Cookies |
| Firefox | Storage > Cookies |

Copy only the cookie value, not the cookie name or the entire
Cookie request header.

> **Important:** Treat your authentication cookie like a password.
> Never share it in GitHub issues, screenshots, logs, or public messages.

## Configuration

### Add the Integration

1. Open Home Assistant.
2. Go to **Settings > Devices & services**.
3. Select **Add integration**.
4. Search for **MyMeter**.
5. Enter the required connection information.

| Field | Description |
| --- | --- |
| Provider URL | Base HTTPS URL of your utility provider's MyMeter portal. |
| MM_RememberMe cookie | Authentication cookie obtained from the portal. |
| Provider timezone | IANA timezone used by the utility provider. |

Example configuration:

| Field | Example |
| --- | --- |
| Provider URL | `https://mymeter.example.com` |
| MM_RememberMe cookie | Your authentication cookie |
| Provider timezone | `America/Chicago` |

Use the actual URL and timezone of your utility provider.

### Provider Timezone

The provider timezone determines how consumption readings are
associated with calendar dates and months.

Common IANA timezones include:

| Timezone | Region |
| --- | --- |
| `America/New_York` | Eastern United States |
| `America/Chicago` | Central United States |
| `America/Denver` | Mountain United States |
| `America/Los_Angeles` | Pacific United States |
| `America/Phoenix` | Arizona |

Use the provider's timezone rather than a fixed UTC offset.

### Select a Meter

After authentication, MyMeter automatically discovers the meters
available to your account.

Select the meter you want to monitor.

The selected meter must provide hourly consumption data.

### Select a Usage Type

Select the available usage type you want to monitor.

The available options depend on your utility provider and meter.

### Multiple Meters and Usage Types

Each configuration entry represents one combination of:

- Utility provider
- Meter
- Usage type

To monitor additional meters or usage types, repeat the integration
configuration process.

The same combination cannot be configured more than once.

## Sensors

MyMeter provides three sensors for each configured entry.

### Monthly Consumption

Displays the total available consumption recorded during the current
calendar month.

The calculation uses the provider's timezone.

- The monthly total starts over when the calendar month changes.
- Delayed and corrected readings are included when retrieved.
- Missing readings are not estimated.
- Consumption units may be converted by Home Assistant.

### Last Reading

Displays the timestamp of the latest valid consumption reading.

Use this sensor to determine how recently your utility provider
reported consumption data.

### Last Update

Displays the timestamp of the latest successful data update.

A recent update does not necessarily mean that new consumption
readings are available.

For example, the integration may successfully contact the provider
even when the provider has not published new readings.

## Energy Dashboard

MyMeter imports hourly consumption readings directly into
Home Assistant's long-term statistics.

These statistics are separate from the monthly consumption sensor.

### Configuration

1. Open the Energy Dashboard configuration.
2. Select the appropriate utility category.
3. Add a consumption source.
4. Select the imported MyMeter consumption statistics.
5. Save the configuration.

The imported statistics are named using the following format:

```text
MyMeter <meter name> consumption
```

The available Energy Dashboard categories depend on the consumption
unit and Home Assistant's supported statistics.

> **Important:** Select the imported MyMeter statistics, not the
> Monthly consumption sensor, as the Energy Dashboard data source.

Historical readings are imported automatically after setup.
Statistics may take some time to appear in Home Assistant.

## Integration Options

To change the integration options:

1. Go to **Settings > Devices & services**.
2. Locate MyMeter.
3. Open the configuration options for the desired entry.

### Update Interval

Controls how often MyMeter requests consumption data.

| Setting | Value |
| --- | --- |
| Default | 3600 seconds (1 hour) |
| Minimum | 900 seconds (15 minutes) |
| Maximum | 86400 seconds (24 hours) |

A shorter update interval does not guarantee more recent consumption
data because reading availability depends on the utility provider.

The default interval is recommended for normal use.

### Requested History Period

Controls the requested historical data period.

| Setting | Value |
| --- | --- |
| Default | 30 days |
| Minimum | 1 day |
| Maximum | 365 days |

MyMeter retrieves and retains at least 30 days of consumption data
to reconcile delayed or corrected readings.

Increasing the history period allows additional historical data
to be requested, subject to provider availability.

Reducing the history period does not delete previously imported
Home Assistant long-term statistics.

## Reauthentication

If your authentication cookie becomes invalid or expires,
Home Assistant will request reauthentication.

1. Obtain a new `MM_RememberMe` cookie from your provider.
2. Open the reauthentication request in Home Assistant.
3. Enter the new cookie value.
4. Complete the authentication process.

The replacement cookie must provide access to the existing meter
and usage type.

Reauthentication preserves the existing configuration entry and
associated statistics identifier.

## Updating

When a new version becomes available, update MyMeter using the
same installation method used originally.

For manual installations, download the new `mymeter.zip` archive,
replace the integration files, and restart Home Assistant.

Review the [Changelog](../CHANGELOG.md) before updating.

## Getting Help

If you encounter a problem, see the
[Troubleshooting Guide](TROUBLESHOOTING.md).

For technical implementation details, see the
[Technical Specification](SPEC.md).

For bug reports and feature requests, visit
[GitHub Issues](https://github.com/tomgly/ha-mymeter/issues).
