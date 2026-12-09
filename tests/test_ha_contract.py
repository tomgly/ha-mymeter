"""Compatibility smoke tests for the real Home Assistant installation."""

import pytest


def test_home_assistant_2026_12_statistics_contract():
    pytest.importorskip("homeassistant")

    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.models import (
        StatisticMeanType,
        StatisticMetaData,
    )
    from homeassistant.components.recorder.statistics import (
        async_add_external_statistics,
        get_last_statistics,
        get_metadata,
        statistics_during_period,
        valid_statistic_id,
    )
    from homeassistant.util.unit_conversion import VolumeConverter

    assert callable(get_instance)
    assert callable(get_metadata)
    assert callable(get_last_statistics)
    assert callable(statistics_during_period)
    assert callable(async_add_external_statistics)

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
