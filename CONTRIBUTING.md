# Contributing

Thank you for your interest in contributing to MyMeter for Home Assistant!

Contributions of all kinds are welcome, including bug reports,
feature requests, documentation improvements, and support for
additional utility providers.

## Development Setup

Python 3.14 is required for development.

Linux is recommended for running the complete Home Assistant
integration test suite.

### Clone the Repository

Fork the repository and clone your fork.

### Create a Virtual Environment

```sh
python -m venv .venv
```

### Activate the Virtual Environment

Windows (PowerShell):

```powershell
.\.venv\Scripts\Activate.ps1
```

Linux and macOS:

```sh
source .venv/bin/activate
```

### Install Dependencies

```sh
python -m pip install --upgrade pip
python -m pip install --group dev
```

The development dependencies are defined in `pyproject.toml`.

## Local Development

The integration is located in `custom_components/mymeter`.

To test changes in a Home Assistant development instance, copy this
directory into the instance's `custom_components` directory and
restart Home Assistant.

Use a separate development instance where possible.

## Code Quality

Run the following checks before submitting a pull request:

```sh
python -m ruff check .
python -m ruff format --check .
python -m mypy
python -m pytest -v --cov --cov-report=term-missing
```

These checks match the continuous integration workflow.

To apply automatic formatting:

```sh
python -m ruff format .
```

## Testing

The test suite is divided into unit and integration tests.

Run unit tests:

```sh
python -m pytest tests/unit
```

Run integration tests in the supported Linux environment:

```sh
python -m pytest tests/integration
```

Automated tests must not require live utility account credentials.

Use synthetic or anonymized fixtures when adding regression tests.

## Utility Provider Compatibility

When reporting compatibility with a MyMeter utility provider,
please include:

- Utility provider name
- MyMeter portal URL
- Utility and usage types
- Hourly data availability
- Home Assistant version
- Integration version
- Observed behavior
- Relevant sanitized error messages

Do not include authentication cookies, account numbers,
meter identifiers, personal information, or private consumption data.

## Reporting Issues

Use GitHub Issues to report bugs or request features.

Check existing issues before opening a new report.

For bugs, include reproducible steps, expected behavior,
actual behavior, and relevant environment information.

## Pull Requests

- Keep changes focused and reasonably small.
- Include tests for new functionality and bug fixes.
- Preserve existing configuration and statistics compatibility.
- Update documentation when necessary.
- Add notable changes to [CHANGELOG.md](CHANGELOG.md).
- Ensure all automated checks pass.

## MyMeter API

Changes to the underlying MyMeter protocol implementation should
normally be made in the
[MyMeter API](https://github.com/tomgly/mymeter-api) repository.

Home Assistant-specific behavior belongs in this repository.

## Security

Please follow the guidelines in [SECURITY.md](SECURITY.md)
when reporting security vulnerabilities.

## License

By contributing, you agree that your contributions will be licensed
under the project's [MIT License](LICENSE).
