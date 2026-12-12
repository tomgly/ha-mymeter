# Changelog

All notable changes to this project will be documented in this file.

The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.1] - 2026-12-12

### Fixed

- Run statistics imports in the background so Home Assistant can finish
  starting while Recorder initializes its processing queue.
- Cancel pending statistics imports when MyMeter is reloaded or unloaded,
  or when Home Assistant shuts down.
- Preserve the original UTC timestamps across daylight saving transitions
  when the provider offers Green Button XML.
- Update `mymeter-utility` to `0.1.2` to prevent an HTML parser warning when
  checking Green Button XML downloads for an expired session.

## [0.1.0] - 2026-12-09

### Added

- Initial Home Assistant integration powered by MyMeter API.
- RememberMe cookie authentication without requiring account passwords.
- Automatic discovery of utility meters and usage types.
- UI-based configuration flow.
- Support for multiple meters and usage types.
- Configurable update interval and history period.
- Monthly consumption sensor.
- Last reading and last update diagnostic sensors.
- Historical hourly consumption data retrieval.
- External long-term statistics for the Home Assistant Energy Dashboard.
- Reconciliation of delayed and corrected consumption readings.
- Reauthentication flow for replacing invalid or expired credentials.
- Integration diagnostics.
- Automated unit and integration tests.

### Compatibility

- Home Assistant 2026.12.0 or later.
- MyMeter API version 0.1.0.
- Verified live compatibility with the City of Lawrence water utility portal.
- Hourly consumption data is required.
- Other utility providers and utility types remain unverified through
  live testing.

[Unreleased]: https://github.com/tomgly/ha-mymeter/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/tomgly/ha-mymeter/releases/tag/v0.1.1
[0.1.0]: https://github.com/tomgly/ha-mymeter/releases/tag/v0.1.0
