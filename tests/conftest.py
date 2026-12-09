"""Shared test configuration."""

import sys
from pathlib import Path

import pytest


def pytest_ignore_collect(
    collection_path: Path,
    config: pytest.Config,
) -> bool | None:
    """Collect Home Assistant integration tests only on Linux."""
    if sys.platform == "linux":
        return None

    integration_directory = Path(__file__).parent / "integration"

    if collection_path.is_relative_to(integration_directory):
        return True

    return None
