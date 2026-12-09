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
    """Load the real local statistics implementation with HA stubs."""
    names = [
        "homeassistant",
        "homeassistant.components",
        "homeassistant.components.recorder",
        "homeassistant.components.recorder.models",
        "homeassistant.components.recorder.statistics",
        "homeassistant.components.recorder.tasks",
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

    class EnergyConverter:
        UNIT_CLASS = "energy"
        VALID_UNITS = frozenset({"Wh", "kWh", "MWh"})

    converters = modules["homeassistant.util.unit_conversion"]
    converters.VolumeConverter = VolumeConverter
    converters.EnergyConverter = EnergyConverter

    modules["custom_components.mymeter.const"].DOMAIN = "mymeter"

    def import_statistics(hass, metadata, records):
        assert metadata["source"] == metadata["statistic_id"].split(":")[0]
        assert metadata["statistic_id"].startswith("mymeter:")
        assert metadata["statistic_id"].lower() == metadata["statistic_id"]
        assert metadata["mean_type"] == StatisticMeanType.NONE
        assert "unit_class" in metadata

        hass.imported.append((metadata, list(records)))

    statistics = modules["homeassistant.components.recorder.statistics"]

    statistics.async_add_external_statistics = import_statistics

    def get_metadata(hass, *, statistic_ids=None):
        return {}

    def get_last_statistics(
        hass,
        number_of_stats,
        statistic_id,
        convert_units,
        types,
    ):
        return {}

    def statistics_during_period(
        hass,
        start_time,
        end_time,
        statistic_ids,
        period,
        units,
        types,
    ):
        return {}

    statistics.get_metadata = get_metadata
    statistics.get_last_statistics = get_last_statistics
    statistics.statistics_during_period = statistics_during_period

    class SynchronizeTask:
        def __init__(self, future):
            self.future = future

    modules["homeassistant.components.recorder.tasks"].SynchronizeTask = SynchronizeTask

    class Recorder:
        async def async_add_executor_job(self, fn, *args):
            return fn(*args)

        async def async_block_till_done(self):
            return None

        def queue_task(self, task):
            assert isinstance(task, SynchronizeTask)
            task.future.set_result(None)

    recorder = Recorder()

    recorder_module = modules["homeassistant.components.recorder"]
    recorder_module.Recorder = Recorder
    recorder_module.get_instance = lambda hass: recorder

    directory = Path(__file__).resolve().parents[2] / "custom_components" / "mymeter"

    def load_module(name):
        qualified_name = f"custom_components.mymeter.{name}"

        spec = importlib.util.spec_from_file_location(
            qualified_name,
            directory / f"{name}.py",
        )

        assert spec is not None
        assert spec.loader is not None

        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, qualified_name, module)
        spec.loader.exec_module(module)

        return module

    load_module("validation")

    return load_module("statistics")
