from datetime import date, datetime

import pytest

from paala.risk import CROPS, STAGES, VULNERABILITY, assess_night, outlook
from paala.weather import replay_forecast

NOW = datetime(2026, 12, 19, 17, 0)


def night(temp, wind=4, cloud=0, humidity=85, dew=0):
    times = [f"2026-12-19T{h:02d}:00" for h in range(18, 24)] + [f"2026-12-20T{h:02d}:00" for h in range(0, 9)]
    n = len(times)
    return {
        "time": times,
        "temperature_2m": [temp] * n,
        "dew_point_2m": [dew] * n,
        "relative_humidity_2m": [humidity] * n,
        "wind_speed_10m": [wind] * n,
        "cloud_cover": [cloud] * n,
    }


def level(hourly, crop="mustard", stage="flowering"):
    return assess_night(hourly, date(2026, 12, 19), crop, stage)["level"]


@pytest.mark.parametrize("temp,expected", [(1, "high"), (4, "high"), (5, "high"), (6, "low"), (7, "low"), (8, "none"), (12, "none")])
def test_clear_calm_night_follows_the_published_4_to_5_degree_trigger(temp, expected):
    assert level(night(temp)) == expected


def test_cloud_wind_and_fog_reduce_risk():
    assert level(night(5)) == "high"
    assert level(night(5, cloud=100)) == "none"
    assert level(night(5, wind=25)) == "none"
    assert level(night(5, humidity=99)) == "low"


def test_freezing_air_is_high_risk_whatever_the_sky():
    assert level(night(-1, cloud=100, wind=30)) == "high"


def test_crop_and_stage_change_the_result():
    assert level(night(5), "mustard", "flowering") == "high"
    assert level(night(5), "mustard", "vegetative") == "low"
    assert level(night(5), "wheat", "vegetative") == "none"


def test_every_crop_has_every_stage():
    for crop in CROPS:
        assert set(VULNERABILITY[crop]) == set(STAGES)


def test_incomplete_night_is_never_called_safe():
    hourly = night(12)
    hourly["temperature_2m"][11] = None
    with pytest.raises(ValueError):
        level(hourly)


def test_real_january_2023_frost_is_caught():
    nights = outlook(replay_forecast(NOW), "mustard", "flowering", NOW)
    assert [n["date"] for n in nights] == ["2026-12-19", "2026-12-20", "2026-12-21"]
    assert [n["level"] for n in nights] == ["high", "high", "none"]


def test_before_dawn_tonight_is_the_night_already_under_way():
    early = datetime(2026, 12, 20, 3, 0)
    assert outlook(replay_forecast(early), "mustard", "flowering", early)[0]["date"] == "2026-12-19"
