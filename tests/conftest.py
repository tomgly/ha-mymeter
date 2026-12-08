"""Minimal Home Assistant interface stubs for isolated unit tests.

These are NOT a substitute for Home Assistant integration tests.
"""

import importlib.util
import sys
import types
from enum import IntEnum
from pathlib import Path

import pytest


@pytest.fixture
def statistics_module(monkeypatch):
    """Load the real local statistics.py with lightweight interface stubs."""
    names = [
        "homeassistant",
        "homeassistant.components",
        "homeassistant.components.recorder",
        "homeassistant.components.recorder.models",
        "homeassistant.components.recorder.statistics",
        "homeassistant.core",
        "homeassistant.util",
        "homeassistant.util.unit_conversion",
        "custom_components",
        "custom_components.mymeter",
        "custom_components.mymeter.const",
    ]
    modules = {name: types.ModuleType(name) for name in names}
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)

    models = modules["homeassistant.components.recorder.models"]

    class StatisticMeanType(IntEnum):
        NONE = 0

    models.StatisticMeanType = StatisticMeanType
    models.StatisticData = dict
    models.StatisticMetaData = dict
    modules["homeassistant.core"].HomeAssistant = object

    class VolumeConverter:
        UNIT_CLASS = "volume"
        VALID_UNITS = frozenset({"gal", "L", "m³"})

    modules["homeassistant.util.unit_conversion"].VolumeConverter = VolumeConverter
    modules["custom_components.mymeter.const"].DOMAIN = "mymeter"

    def import_statistics(hass, metadata, records):
        assert metadata["source"] == metadata["statistic_id"].split(":")[0]
        assert metadata["statistic_id"].startswith("mymeter:")
        assert metadata["statistic_id"].lower() == metadata["statistic_id"]
        assert metadata["mean_type"] == StatisticMeanType.NONE
        assert "unit_class" in metadata
        hass.imported.append((metadata, records))

    modules[
        "homeassistant.components.recorder.statistics"
    ].async_add_external_statistics = import_statistics
    modules["homeassistant.components.recorder.statistics"].get_last_statistics = (
        lambda *args: {}
    )

    class Recorder:
        async def async_add_executor_job(self, fn, *args):
            return fn(*args)

    modules["homeassistant.components.recorder"].get_instance = lambda hass: Recorder()

    path = (
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "mymeter"
        / "statistics.py"
    )
    spec = importlib.util.spec_from_file_location(
        "custom_components.mymeter.statistics", path
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
