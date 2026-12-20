"""Agent behaviour without a model or network: tools, the argument check, and fallbacks."""
import pytest

from paala import agent, hindi, profiles, weather

ID = "0" * 24
HISAR = {"name": "हिसार", "state": "हरियाणा", "latitude": 29.15, "longitude": 75.72}


@pytest.fixture(autouse=True)
def offline(tmp_path, monkeypatch):
    monkeypatch.setattr(profiles, "PATH", tmp_path / "profiles.json")
    monkeypatch.setattr(weather, "geocode", lambda p: HISAR if p == "Hisar" else None)
    monkeypatch.setattr(agent, "OLLAMA_HOST", "http://127.0.0.1:9")  # nothing listens here


@pytest.fixture
def farmer():
    profiles.save(ID, {"place": "हिसार", "state": "हरियाणा", "latitude": 29.15, "longitude": 75.72,
                       "crop": "mustard", "stage": "flowering", "confirmed": True})


@pytest.mark.parametrize("text", [
    "Main Hisar ke paas hoon, 2 acre sarson hai, phool aa rahe hain",
    "मैं हिसार के पास हूँ, दो एकड़ सरसों है, फूल आ रहे हैं",
])
def test_onboarding_still_works_without_the_model(text):
    result = agent.onboard(ID, text)
    assert result["complete"]
    assert (result["profile"]["crop"], result["profile"]["stage"]) == ("mustard", "flowering")
    assert "हिसार" in result["speech"] and "सरसों" in result["speech"]
    assert profiles.load(ID)["confirmed"] is False


def test_missing_details_are_asked_for_one_at_a_time():
    assert agent.onboard(ID, "मैं हिसार के पास हूँ")["speech"] == agent.NEED["crop"]
    assert agent.onboard(ID, "सरसों")["speech"] == agent.NEED["stage"]
    assert agent.onboard(ID, "फूल आ रहे हैं")["complete"]


def event(turn, name, **arguments):
    from types import SimpleNamespace
    e = SimpleNamespace(tool_use={"name": name, "input": arguments})
    turn._check_arguments(e)
    return e.tool_use["input"]


def test_spoken_words_correct_the_model(farmer):
    assert event(agent.Turn(ID, "कल रात कैसा रहेगा?"), "assess_frost_risk", night=0)["night"] == 1
    assert event(agent.Turn(ID, "Aloo ke liye kya karun?"), "crop_advice", crop="mustard")["crop"] == "potato"


def test_general_question_gets_the_main_advice(farmer):
    assert event(agent.Turn(ID, "आलू के लिए क्या करूँ?"), "crop_advice", crop="potato", topic="cover")["topic"] == "main"


def test_an_unknown_crop_falls_back_to_the_farmers_own(farmer):
    assert "crop" not in event(agent.Turn(ID, "धुआँ करने से फायदा होगा?"), "crop_advice", crop="main", topic="smoke")


def test_guessed_profile_values_are_dropped():
    assert event(agent.Turn(ID, "मैं हिसार से हूँ"), "save_profile", crop="wheat", stage="mature") == {}


def test_frost_night_alert(farmer):
    result = agent.tonight(ID, demo=True)
    assert result["nights"][0]["level"] == "high"
    assert "पाला पड़ सकता है" in result["speech"] and "सिंचाई" in result["speech"]
    assert all(m["sources"] for m in result["measures"])


@pytest.mark.parametrize("text,expected", [
    ("Aloo ke liye kya karun?", "आलू"),
    ("कल रात कैसा रहेगा?", "कल रात पाला पड़ सकता है"),
    ("परसों पाला पड़ेगा क्या", "परसों रात पाले का खतरा नहीं"),
    ("धुआँ करूँ क्या?", "सिंचाई पर ही भरोसा"),
    ("ट्रैक्टर का लोन कैसे मिलेगा", "1800 180 1551"),
])
def test_follow_up_questions(farmer, text, expected):
    assert expected in agent.answer(ID, text, demo=True)["speech"]


def test_every_measure_is_cited():
    for measure in agent.KNOWLEDGE["measures"].values():
        assert measure["sources"] and all(s in agent.KNOWLEDGE["sources"] for s in measure["sources"])


def test_village_names_outside_the_table():
    assert hindi.romanise("भिवानी") == "bhiwani"
    assert hindi.place_phrase("मैं लोहारू के पास हूँ") == "लोहारू"


def test_a_temperature_lookup_still_tells_the_farmer_the_frost_risk(farmer, monkeypatch):
    # qwen2.5:3b often picks get_forecast for "will there be frost?"
    monkeypatch.setattr(agent.Turn, "think", lambda turn: turn.call("get_forecast", night=1))
    speech = agent.answer(ID, "कल रात पाला पड़ेगा क्या?", demo=True)["speech"]
    assert "कल रात पाला पड़ सकता है" in speech and "3 डिग्री" in speech


def test_spellings_that_speech_recognition_really_produces(farmer):
    # Chrome wrote this for the recorded sentence "... सरसों है, फूल आ रहे हैं".
    heard = "मैं हिसार के पास हूं 2 एकड़ सरसों है फुल आ रहे हैं"
    assert (hindi.town_in(heard), hindi.crop_in(heard), hindi.stage_in(heard)) == ("Hisar", "mustard", "flowering")
    assert hindi.town_in("मैं भीवानी के पास हूं") == "Bhiwani"
    assert hindi.crop_in("गेहुं बोया है") == "wheat"


@pytest.mark.parametrize("hour,word", [(15, "शाम को"), (21, "अभी"), (3, "अभी")])
def test_irrigation_time_follows_the_clock(farmer, monkeypatch, hour, word):
    from datetime import datetime
    monkeypatch.setattr(weather, "now_ist", lambda: datetime(2026, 12, 20, hour))
    assert word in agent.tonight(ID, demo=True)["action"]
    assert word in agent.answer(ID, "आलू के लिए क्या करूँ?", demo=True)["speech"]


def test_a_model_that_is_not_downloaded_does_not_break_the_reply(farmer, monkeypatch):
    from ollama import ResponseError

    def missing(*_args, **_kwargs):
        raise ResponseError("model not found", 404)
    monkeypatch.setattr(agent.Agent, "__call__", missing)
    assert "आलू" in agent.answer(ID, "आलू के लिए क्या करूँ?", demo=True)["speech"]
