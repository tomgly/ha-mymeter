# Technical Specification

## Overview

MyMeter for Home Assistant is a custom integration that retrieves
utility consumption data from MyMeter-powered utility portals.

The integration uses the
[MyMeter API](https://github.com/tomgly/mymeter-api)
Python library for authentication, resource discovery, and
consumption retrieval.

Its primary responsibilities are:

- Configuration and authentication.
- Periodic consumption retrieval.
- Consumption sensor management.
- Historical statistics reconciliation.
- Home Assistant Energy Dashboard integration.
- Diagnostics and error handling.

## Integration Metadata

| Property | Value |
| --- | --- |
| Domain | `mymeter` |
| Integration type | Hub |
| IoT class | Cloud polling |
| Configuration | Config flow |
| Platform | Sensor |
| Home Assistant dependency | Recorder |
| Minimum Home Assistant version | 2026.12.0 |
| Python development version | 3.14 |
| Python package | `mymeter-utility` |
| License | MIT |

The integration version and Python package requirement are defined
in `custom_components/mymeter/manifest.json`.

## Architecture

```text
MyMeter Utility Portal
          |
          v
    MyMeter API
          |
          v
 MyMeter Coordinator
          |
          +-------------------------+
          |                         |
          v                         v
       Sensors              Statistics Import
          |                         |
          v                         v
 Home Assistant UI              Recorder
                                    |
                                    v
                             Energy Dashboard
```

The integration delegates provider-specific communication to
MyMeter API.

Home Assistant-specific configuration, entity management, data
coordination, and statistics processing are implemented within
the integration.

## Module Responsibilities

| Module | Responsibility |
| --- | --- |
| `__init__.py` | Configuration entry lifecycle and statistics scheduling. |
| `config_flow.py` | Configuration, options, and reauthentication flows. |
| `const.py` | Configuration keys, defaults, and limits. |
| `coordinator.py` | Resource discovery, polling, and record reconciliation. |
| `sensor.py` | Consumption and diagnostic sensors. |
| `statistics.py` | External long-term statistics import and reconciliation. |
| `validation.py` | Timestamp and consumption value validation. |
| `diagnostics.py` | Privacy-conscious integration diagnostics. |
| `manifest.json` | Integration metadata and runtime requirements. |
| `strings.json` | Configuration and entity strings. |
| `translations/` | Integration translations. |
| `brand/` | Integration branding assets. |

## Configuration Entry Model

Each configuration entry represents one provider, meter, and
usage type combination.

### Entry Data

| Key | Description |
| --- | --- |
| `url` | Provider base URL. |
| `remember_me` | Authentication cookie. |
| `timezone` | Provider IANA timezone. |
| `meter_id` | Selected meter identifier. |
| `interval_id` | Selected hourly interval identifier. |
| `usage_type_id` | Selected usage type identifier. |

### Entry Options

| Key | Default | Minimum | Maximum |
| --- | ---: | ---: | ---: |
| `scan_interval` | 3600 | 900 | 86400 |
| `history_days` | 30 | 1 | 365 |

The update interval is expressed in seconds and the history
period in days.

### Unique Identifier

Configuration entry uniqueness is determined by:

```text
<provider URL>:<meter ID>:<usage type ID>
```

Duplicate configuration entries are prevented.

### Configuration Flow

The configuration flow performs the following operations:

1. Validate the provider timezone.
2. Normalize the provider URL and authentication cookie.
3. Authenticate through MyMeter API.
4. Discover available meters.
5. Select a meter.
6. Discover available intervals.
7. Require an interval named `Hourly`, using case-insensitive
   matching.
8. Discover available usage types.
9. Select a usage type.
10. Verify entry uniqueness and create the configuration entry.

### Reauthentication

Reauthentication replaces the authentication cookie while retaining
the existing configuration entry.

The replacement credentials must provide access to:

- The configured meter.
- The configured interval.
- The configured usage type.

Successful reauthentication reloads the configuration entry.

## Authentication and Networking

Authentication and provider communication are handled by
`MyMeterClient` from MyMeter API.

The integration:

- Uses `MM_RememberMe` cookie authentication.
- Requires an HTTPS provider URL.
- Uses Home Assistant's shared asynchronous HTTP session.
- Does not request the utility account password.
- Uses asynchronous network operations.

Authentication errors are mapped to Home Assistant
configuration-entry authentication failures.

Other provider communication errors are mapped to update failures.

## Data Coordinator

Each configuration entry owns an independent
`MyMeterCoordinator`.

The coordinator extends Home Assistant's
`DataUpdateCoordinator` and is responsible for:

- Authentication and resource discovery.
- Periodic consumption retrieval.
- Validation of incoming records.
- In-memory record retention.
- Reconciliation of delayed and corrected readings.
- Tracking successful data updates.

### Update Interval

The default update interval is one hour.

Supported values range from 900 to 86400 seconds,
with a configuration step of 300 seconds.

### History and Retention

The minimum update lookback is 30 days.

The effective retention period is calculated as:

```python
retention_days = max(history_days, 30)
```

| Requested History | Effective Retention |
| ---: | ---: |
| 1 day | 30 days |
| 15 days | 30 days |
| 30 days | 30 days |
| 90 days | 90 days |
| 365 days | 365 days |

The configured history period therefore does not reduce the
retention window below 30 days.

### Retrieval Window

Retrieval windows are calculated using the provider's local date.

For the initial retrieval, the start date is the current provider
date minus the effective retention period.

When existing coordinator data is available, subsequent retrievals
use a 30-day lookback.

The requested end date is the following provider-local date.

This allows the integration to retrieve recent readings and
reconcile delayed or corrected data.

Previously imported Recorder statistics are independent of the
coordinator's in-memory retention period.

## Consumption Record Validation

Consumption records are validated before processing.

### Timestamp Validation

Timestamps must:

- Include timezone information.
- Be convertible to UTC.
- Align to an exact UTC hour.

UTC normalization provides a consistent key for record
reconciliation and statistics import.

### Consumption Value Validation

Consumption values must be:

- Finite.
- Non-negative.
- Representable within the supported numeric range.

Missing values are not interpreted as zero consumption.

Invalid values are excluded from valid consumption processing.

## Sensors

The integration exposes three sensors for each configuration entry.

| Sensor | Purpose | Category |
| --- | --- | --- |
| Monthly consumption | Current calendar-month consumption. | Consumption |
| Last reading | Latest valid reading timestamp. | Diagnostic |
| Last update | Latest successful update timestamp. | Diagnostic |

### Monthly Consumption

Monthly consumption is calculated from valid readings belonging
to the current calendar month in the provider's timezone.

The calculation excludes future readings and missing values.

The current monthly total is calculated from retained consumption
records rather than from Home Assistant Recorder statistics.

Readings with inconsistent measurement units cannot be combined
into a valid monthly total.

### Last Reading

The Last reading sensor represents the timestamp of the latest
valid consumption reading.

It reflects the freshness of the available consumption data.

### Last Update

The Last update sensor represents the timestamp of the latest
successful coordinator data update.

It reflects the freshness of data retrieval independently of
provider reading availability.

## Long-Term Statistics

Consumption data is imported into Home Assistant Recorder as
external hourly statistics.

Statistics are maintained independently of the Monthly consumption
sensor.

### Statistic Identifier

The external statistic identifier uses the following format:

```text
mymeter:water_<normalized entry ID>
```

The configuration entry identifier is normalized to lowercase
alphanumeric characters and underscores.

The existing `water_` prefix is retained as part of the statistics
identifier format, independently of the selected usage type.

Changing this identifier could disconnect existing historical
statistics from their configured Energy Dashboard sources.

### Statistics Metadata

| Property | Value |
| --- | --- |
| Source | `mymeter` |
| Name | `MyMeter <meter name> consumption` |
| Mean type | None |
| Has sum | True |
| Unit | Consumption record unit |
| Unit class | Volume or energy when recognized by Home Assistant |

### Statistics Values

Each hourly statistic contains:

- `start`: UTC timestamp of the hourly reading.
- `state`: Consumption during the corresponding hour.
- `sum`: Cumulative consumption.

For example:

| Hour | State | Sum |
| --- | ---: | ---: |
| 08:00 | 10 | 10 |
| 09:00 | 15 | 25 |
| 10:00 | 5 | 30 |

The cumulative sum supports Home Assistant's consumption
statistics processing.

### Reconciliation

MyMeter reconciles incoming consumption records with existing
Recorder statistics.

The reconciliation process:

1. Validates and normalizes incoming records.
2. Determines the measurement unit.
3. Reads existing statistics and their cumulative baseline.
4. Identifies new or changed hourly readings.
5. Merges incoming and existing values.
6. Recalculates affected cumulative values.
7. Imports the updated statistics into Recorder.

Unchanged readings do not require another statistics import.

For example, if the 09:00 reading is corrected from 15 to 20:

| Hour | Previous State | Corrected State | Corrected Sum |
| --- | ---: | ---: | ---: |
| 08:00 | 10 | 10 | 10 |
| 09:00 | 15 | 20 | 30 |
| 10:00 | 5 | 5 | 35 |

This preserves cumulative consistency when providers publish
late or corrected readings.

### Statistics Consistency

Statistics import validates:

- Hourly timestamp alignment.
- Consumption values.
- Measurement unit consistency.
- Existing statistics metadata.
- Existing cumulative values and baselines.

Incompatible measurement units or invalid existing cumulative
statistics cause the import to fail rather than silently
combine incompatible data.

### Concurrency

Statistics imports are scheduled after successful coordinator
updates.

A per-entry asynchronous lock prevents overlapping statistics
imports for the same configuration entry.

Pending updates are processed by the active statistics task.

Recorder synchronization tasks ensure that queued statistics
operations are completed before subsequent reconciliation.

Statistics import failures are logged separately from
coordinator retrieval failures.

## Configuration Entry Lifecycle

### Setup

During setup, the integration:

1. Creates the coordinator.
2. Performs the first coordinator refresh.
3. Stores the coordinator in the entry's runtime data.
4. Sets up the sensor platform.
5. Registers the statistics update listener.
6. Schedules the initial statistics import as a config entry background task.

Statistics processing waits for the Recorder queue without delaying Home
Assistant startup.

### Unload

During unload, the integration unloads its sensor platform
and closes the coordinator.

Active statistics processing is cancelled before the coordinator closes its
client. Recorder writes already queued can finish, and the next import waits
for them before reading existing statistics.

### Options Reload

Saving integration options reloads the configuration entry.

The coordinator is recreated using the updated polling interval
and history settings.

## Error Handling

| Condition | Handling |
| --- | --- |
| Authentication failure | Home Assistant reauthentication. |
| Provider communication failure | Coordinator update failure. |
| Configured meter unavailable | Setup or update failure. |
| Configured interval unavailable | Setup or update failure. |
| Configured usage type unavailable | Setup or update failure. |
| Invalid consumption record | Exclusion from valid processing. |
| Inconsistent statistics units | Statistics import failure. |
| Recorder processing failure | Logged statistics import failure. |

Consumption retrieval and statistics import are separate operations.

A successful coordinator update does not guarantee that the
statistics import was successful.

## Diagnostics and Privacy

Diagnostics are generated from an explicit set of fields.

The diagnostic payload includes:

- Non-credential configuration options.
- Coordinator update status.
- Resource availability.
- Statistics processing status.
- Record counts and measurement units.
- First and last record timestamps.

The integration diagnostic payload does not include:

- Authentication cookies.
- Utility account credentials.
- Provider URLs.
- Account or meter identifiers.
- Raw consumption values.

Authentication cookies remain sensitive configuration data and
must not be exposed in public logs or issue reports.

## Distribution

MyMeter is distributed as a Home Assistant custom integration.

The release package is named:

```text
mymeter.zip
```

The archive contains the runtime files from:

```text
custom_components/mymeter/
```

Integration files are stored directly at the archive root.

Development tools, tests, repository documentation, and original
SVG artwork are excluded from the release archive.

GitHub Actions validates version consistency, executes automated
checks, builds the release package, and publishes the GitHub
Release when a matching version tag is pushed.

## Testing and Quality Assurance

The project uses:

| Tool | Purpose |
| --- | --- |
| Ruff | Linting and formatting. |
| Mypy | Static type checking. |
| pytest | Unit and integration tests. |
| pytest-cov | Test coverage reporting. |
| Hassfest | Home Assistant integration validation. |
| HACS Validation | Custom integration distribution validation. |
| CodeQL | Static security analysis. |
| Dependabot | Dependency update management. |

For development instructions, see
[CONTRIBUTING.md](../CONTRIBUTING.md).

## Current Scope

The current integration focuses on:

- Hourly consumption retrieval.
- Current calendar-month consumption.
- Data freshness monitoring.
- Historical consumption statistics.
- Delayed and corrected reading reconciliation.

The current release does not implement:

- Real-time meter telemetry.
- Non-hourly consumption processing.
- Consumption estimation for missing readings.
- Utility billing or rate calculations.
- Automatic utility cost retrieval.
- Utility account or meter management.

## Related Documentation

- [User Guide](USER_GUIDE.md)
- [Troubleshooting](TROUBLESHOOTING.md)
- [Changelog](../CHANGELOG.md)
- [Contributing](../CONTRIBUTING.md)
- [Security Policy](../SECURITY.md)
- [MyMeter API](https://github.com/tomgly/mymeter-api)
