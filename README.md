# MyMeter for Home Assistant

[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.12%2B-18BCF2?style=flat-square&logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)
[![Python](https://img.shields.io/badge/python-3.14-blue?style=flat-square)](https://www.python.org/)
[![CI](https://img.shields.io/github/actions/workflow/status/tomgly/ha-mymeter/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/tomgly/ha-mymeter/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-MIT-green?style=flat-square)](LICENSE)

A custom Home Assistant integration for monitoring utility consumption from MyMeter-powered utility portals.

Powered by [MyMeter API](https://github.com/tomgly/mymeter-api), an asynchronous Python client I developed for retrieving utility consumption data.

> **Development Status**
>
> This integration is currently under active development and is not yet ready for public release.

## Features

- RememberMe cookie authentication.
- Automatic meter and usage type discovery.
- Utility consumption sensors.
- Historical consumption data import.
- Home Assistant Energy Dashboard integration.

## Roadmap

- [x] MyMeter API integration
- [x] Configuration flow
- [x] Utility consumption sensors
- [x] Historical statistics implementation
- [ ] Energy Dashboard validation
- [ ] Configuration options and reauthentication
- [ ] Diagnostics
- [ ] Automated testing and validation
- [ ] HACS support
- [ ] Installation and configuration documentation
- [ ] Initial public release

## License

Licensed under the MIT License. See [LICENSE](LICENSE) for details.

## Disclaimer

This is an independent, unofficial project and is not affiliated with, endorsed by, or supported by MyMeter, its developers, participating utility providers, or Home Assistant.
