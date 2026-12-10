# Security Policy

## Supported Versions

Security fixes are provided for the latest stable release.

Users are encouraged to keep their installations up to date.

## Reporting a Vulnerability

Please report security vulnerabilities privately through
[GitHub Private Vulnerability Reporting](https://github.com/tomgly/ha-mymeter/security/advisories/new).

Do not disclose security vulnerabilities in public issues before
they have been reviewed.

## Sensitive Information

The following information must never be included in public issues,
pull requests, logs, screenshots, diagnostics, or test fixtures:

- Account credentials
- Authentication cookies
- Session identifiers
- CSRF tokens
- Account and meter identifiers
- Personal information
- Private utility consumption data

Use anonymized or synthetic data when reporting issues.

Review diagnostic files and logs before sharing them publicly.

## Authentication

Authentication cookies must be treated as sensitive credentials.

The integration uses the `MM_RememberMe` cookie to access utility
data belonging to the authenticated user.

The cookie is stored in the Home Assistant configuration entry.
Protect access to your Home Assistant instance, configuration files,
and backups.

If an authentication cookie is exposed, invalidate the affected
credential where possible and reauthenticate the integration using
a replacement cookie.

## MyMeter API

Security vulnerabilities specific to the underlying API library
should be reported to the
[MyMeter API project](https://github.com/tomgly/mymeter-api/security/advisories/new).
