"""Compatibility smoke tests that require the *real* Home Assistant installation.

Unlike tests/test_statistics.py, this file imports actual HA 2026.12 APIs.
"""

import pytest


def test_home_assistant_2026_12_statistics_contract():
    pytest.importorskip("homeassistant")
    from homeassistant.components.recorder.models import (
        StatisticMeanType,
        StatisticMetaData,
    )
    from homeassistant.components.recorder.statistics import valid_statistic_id
    from homeassistant.util.unit_conversion import VolumeConverter

    assert valid_statistic_id("mymeter:water_01kabc_def")
    assert not valid_statistic_id("mymeter:water_ABC-DEF")
    metadata: StatisticMetaData = {
        "mean_type": StatisticMeanType.NONE,
        "has_sum": True,
        "name": "MyMeter water",
        "source": "mymeter",
        "statistic_id": "mymeter:water_01kabc_def",
        "unit_class": VolumeConverter.UNIT_CLASS,
        "unit_of_measurement": "gal",
    }
    assert metadata["mean_type"] == StatisticMeanType.NONE
    assert "gal" in VolumeConverter.VALID_UNITS
