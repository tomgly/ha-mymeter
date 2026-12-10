<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/dark_logo.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/logo.svg">
  <img alt="MyMeter" src="assets/logo.svg" width="300">
</picture>

# MyMeter for Home Assistant

[![Release](https://img.shields.io/github/v/release/tomgly/ha-mymeter?style=flat-square)](https://github.com/tomgly/ha-mymeter/releases)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.12%2B-18BCF2?style=flat-square&logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)
[![CI](https://img.shields.io/github/actions/workflow/status/tomgly/ha-mymeter/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/tomgly/ha-mymeter/actions/workflows/ci.yml)
[![Validate](https://img.shields.io/github/actions/workflow/status/tomgly/ha-mymeter/validate.yml?branch=main&style=flat-square&label=Validate)](https://github.com/tomgly/ha-mymeter/actions/workflows/validate.yml)
[![License](https://img.shields.io/github/license/tomgly/mymeter-api?style=flat-square)](LICENSE)

A custom Home Assistant integration for monitoring utility consumption
from MyMeter-powered utility portals.

Powered by [MyMeter API](https://github.com/tomgly/mymeter-api),
an asynchronous Python client for retrieving utility consumption data.

## Features

- RememberMe cookie authentication without requiring an account password.
- Automatic discovery of utility meters and usage types.
- Support for multiple meters and usage types.
- Current calendar month consumption monitoring.
- Historical hourly consumption data import.
- Native Home Assistant Energy Dashboard integration.
- Reconciliation of delayed and corrected readings.
- Configurable update interval and history period.
- Reauthentication and diagnostic information.

## Requirements

- Home Assistant 2026.12.0 or later.
- A MyMeter-powered utility account.
- The provider's `MM_RememberMe` cookie.
- The provider's IANA timezone.
- Hourly consumption data availability.

## Installation

### Marketplace

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=tomgly&repository=ha-mymeter&category=integration)

Use the button above to open the MyMeter repository in your
Home Assistant instance.

Alternatively, add this repository to the Marketplace manually:

1. Open the Marketplace in Home Assistant.
2. Open the custom repositories menu.
3. Add `https://github.com/tomgly/ha-mymeter` as an integration.
4. Download MyMeter.
5. Restart Home Assistant.

### Manual Installation

1. Download `mymeter.zip` from the
   [latest release](https://github.com/tomgly/ha-mymeter/releases/latest).
2. Extract the archive into `custom_components/mymeter`
   inside your Home Assistant configuration directory.
3. Restart Home Assistant.

## Configuration

### Obtain the Authentication Cookie

1. Open your utility provider's MyMeter portal in a web browser.
2. Sign in with **Remember Me** enabled, if available.
3. Open Developer Tools (`F12`).
4. Navigate to the cookie storage:
   - Chrome / Edge: **Application > Cookies**
   - Firefox: **Storage > Cookies**
5. Select your utility provider's portal.
6. Locate the `MM_RememberMe` cookie and copy its value.

> [!WARNING]
> Treat your authentication cookie like a password.

### Add the Integration

1. Open **Settings > Devices & services** in Home Assistant.
2. Select **Add integration** and search for **MyMeter**.
3. Enter the following information:

   | Field | Description |
   | --- | --- |
   | Provider URL | Base HTTPS URL of your MyMeter portal. |
   | MM_RememberMe cookie | Cookie value obtained above. |
   | Provider timezone | IANA timezone, such as `America/Chicago`. |

4. Select the meter and usage type.

Repeat the configuration process to monitor additional meters or
usage types.

The update interval and history period can be adjusted through
the integration options.

For detailed instructions, see the
[User Guide](docs/USER_GUIDE.md).

## Sensors

MyMeter provides a minimal set of sensors for monitoring consumption
and data freshness.

### Consumption

| Sensor | Description |
| --- | --- |
| Monthly consumption | Total recorded consumption during the current calendar month, based on the provider's timezone. |

Monthly consumption includes available readings from the beginning
of the current calendar month. Missing readings are not estimated
or interpolated.

The sensor automatically starts a new monthly total when the
calendar month changes.

### Diagnostic

| Sensor | Description |
| --- | --- |
| Last reading | Timestamp of the latest valid consumption reading. |
| Last update | Timestamp of the latest successful data update. |

Diagnostic sensors use Home Assistant's native timestamp display.

Consumption units may be converted automatically according to
Home Assistant's unit settings.

## Energy Dashboard

MyMeter imports historical hourly consumption data directly into
Home Assistant's long-term statistics.

These statistics are maintained independently of the monthly
consumption sensor, allowing historical consumption to be viewed
through the Energy Dashboard.

To configure the Energy Dashboard:

1. Open the Energy Dashboard configuration in Home Assistant.
2. Select the appropriate utility category.
3. Select the imported MyMeter statistics as the consumption source.

Use the imported statistics rather than the monthly consumption
sensor as the Energy Dashboard data source.

MyMeter data may not be available in real time. The availability
of new readings depends on the utility provider.

## Documentation

- [User Guide](docs/USER_GUIDE.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Technical Specification](docs/SPEC.md)
- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)
- [Security Policy](SECURITY.md)

## MyMeter API

This integration uses the
[MyMeter API](https://github.com/tomgly/mymeter-api) Python library.

MyMeter API provides asynchronous access to MyMeter-powered
utility portals and can also be used independently of
Home Assistant.

The library is available on
[PyPI](https://pypi.org/project/mymeter-utility/).

## Issues and Contributions

Bug reports, feature requests, and contributions are welcome.

Please use [GitHub Issues](https://github.com/tomgly/ha-mymeter/issues)
and follow the [contribution guidelines](CONTRIBUTING.md).

Never include authentication cookies, account identifiers, or private
utility consumption data in public reports.

For security-related issues, please refer to the
[Security Policy](SECURITY.md).

## License

Licensed under the MIT License. See [LICENSE](LICENSE) for details.

## Disclaimer

This is an independent, unofficial project and is not affiliated with,
endorsed by, or supported by MyMeter, its developers, participating
utility providers, or Home Assistant.
