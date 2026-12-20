"""The evening notification round, without sending anything."""
from datetime import datetime

import pytest

from paala import agent, profiles, push, weather

ID = "1" * 24
EVENING = datetime(2026, 12, 20, 16, 5)


@pytest.fixture
def sent(tmp_path, monkeypatch):
    monkeypatch.setattr(profiles, "PATH", tmp_path / "profiles.json")
    monkeypatch.setattr(weather, "now_ist", lambda: EVENING)
    monkeypatch.setattr(weather, "forecast", lambda *_: weather.replay_forecast(EVENING))
    profiles.save(ID, {"place": "हिसार", "state": "हरियाणा", "latitude": 29.15, "longitude": 75.72,
                       "crop": "mustard", "stage": "flowering", "confirmed": True})
    profiles.update(ID, push={"endpoint": "https://fcm.googleapis.com/x", "keys": {}})
    out = []
    monkeypatch.setattr(push, "send", lambda *a: out.append(a) or True)
    return out


def test_frost_is_announced_once_in_the_evening(sent):
    assert push.evening_round(EVENING.replace(hour=11)) == 0
    assert push.evening_round(EVENING) == 1
    assert push.evening_round(EVENING.replace(hour=17)) == 0
    assert sent[0][2] == "आज रात पाले का खतरा" and "सिंचाई" in sent[0][3]


def test_no_notification_on_a_safe_night(sent, monkeypatch):
    safe = weather.replay_forecast(EVENING)
    safe["temperature_2m"] = [15] * len(safe["time"])
    monkeypatch.setattr(weather, "forecast", lambda *_: safe)
    assert push.evening_round(EVENING) == 0 and not sent


def test_failed_delivery_is_retried(sent, monkeypatch):
    monkeypatch.setattr(push, "send", lambda *_: False)
    push.evening_round(EVENING)
    assert "last_round" not in profiles.load(ID)


def test_alert_setting_survives_a_crop_change_and_stays_private(sent):
    profiles.save(ID, {**agent.describe(profiles.load(ID)), "crop": "potato"})
    assert profiles.load(ID)["push"]
    assert "push" not in agent.describe(profiles.load(ID))


def test_demo_notification_is_labelled(sent):
    assert push.alert_text(ID, demo=True)[1].startswith("डेमो")


@pytest.mark.parametrize("url,ok", [
    ("https://fcm.googleapis.com/fcm/send/x", True), ("https://wns2-pn1p.notify.windows.com/w/?token=x", True),
    ("http://fcm.googleapis.com/x", False), ("https://127.0.0.1/x", False), ("https://evil-fcm.googleapis.com.example.com/", False),
])
def test_only_real_push_services_are_contacted(url, ok):
    assert push.allowed(url) is ok
