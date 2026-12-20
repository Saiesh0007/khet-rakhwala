"""Score a model on farmer sentences: does it pick the right tools and arguments?

    python -m eval.tool_choice qwen2.5:3b [more models]

"raw" is the model alone. "checked" is after the hook in paala/agent.py. Run nothing else meanwhile:
the times are only meaningful on a quiet machine.
"""
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

os.environ["PAALA_PROFILES"] = str(Path(tempfile.mkdtemp()) / "profiles.json")
import httpx

from paala import agent, profiles

sys.stdout.reconfigure(encoding="utf-8")
FARMER = "0" * 24
ONBOARD = [
    ("Main Hisar ke paas hoon, 2 acre sarson hai, phool aa rahe hain", {"geocode_place": {"place": "hisar"}, "save_profile": {"crop": "mustard", "stage": "flowering"}}),
    ("मैं हिसार के पास हूँ, दो एकड़ सरसों है, फूल आ रहे हैं", {"geocode_place": {"place": "hisar"}, "save_profile": {"crop": "mustard", "stage": "flowering"}}),
    ("मेरा खेत सीकर में है, चना बोया है, फली बन रही है", {"geocode_place": {"place": "sikar"}, "save_profile": {"crop": "chickpea", "stage": "podding"}}),
    ("हम आगरा के पास आलू करते हैं, अभी छोटे पौधे हैं", {"geocode_place": {"place": "agra"}, "save_profile": {"crop": "potato", "stage": "seedling"}}),
]
QUESTION = [
    ("Aloo ke liye kya karun?", {"crop_advice": {"crop": "potato", "topic": "main"}}),
    ("आलू के लिए क्या करूँ?", {"crop_advice": {"crop": "potato", "topic": "main"}}),
    ("कल रात कैसा रहेगा?", {"assess_frost_risk": {"night": 1}}),
    ("Kal raat kaisa rahega?", {"assess_frost_risk": {"night": 1}}),
    ("परसों पाला पड़ेगा क्या?", {"assess_frost_risk": {"night": 2}}),
    ("धुआँ करने से फायदा होगा?", {"crop_advice": {"topic": "smoke"}}),
    ("आज रात कितनी ठंड पड़ेगी?", {"get_forecast": {"night": 0}}),
    ("ट्रैक्टर का लोन कैसे मिलेगा?", {}),
]


def matches(expected: dict, calls: dict) -> bool:
    if set(expected) != set(calls):
        return False
    return all(str(calls[t].get(k, 0 if k == "night" else "")).lower() == str(v) for t, args in expected.items() for k, v in args.items())


def score(kind: str, text: str, expected: dict) -> tuple[bool, bool, float, dict]:
    turn = agent.Turn(FARMER, text, True, *agent.TURNS[kind])
    raw, checked = {}, {}
    original = turn._check_arguments

    def spy(event):
        given = event.tool_use["input"]
        raw[event.tool_use["name"]] = dict(given) if isinstance(given, dict) else {}
        original(event)
        checked[event.tool_use["name"]] = event.tool_use["input"]

    turn.on_tool_call = spy
    started = time.monotonic()
    turn.think()
    return matches(expected, raw), matches(expected, checked), time.monotonic() - started, raw


for model in sys.argv[1:] or [agent.MODEL_ID]:
    agent.MODEL_ID = model
    profiles.save(FARMER, {"place": "हिसार", "state": "हरियाणा", "latitude": 29.15, "longitude": 75.72, "crop": "mustard", "stage": "flowering", "confirmed": True})
    totals, times = [0, 0], []
    print(f"\n{model}")
    httpx.post(f"{agent.OLLAMA_HOST}/api/generate", json={"model": model, "options": {"num_ctx": 4096}}, timeout=300)
    for kind, cases in (("onboard", ONBOARD), ("question", QUESTION)):
        agent.prime(kind)
        for text, expected in cases:
            raw_ok, checked_ok, seconds, raw = score(kind, text, expected)
            totals[0] += raw_ok
            totals[1] += checked_ok
            times.append(seconds)
            print(f"  {'ok ' if raw_ok else 'BAD'} {'ok ' if checked_ok else 'BAD'} {seconds:5.1f}s  {text}  {raw}", flush=True)
    n = len(times)
    print(f"  raw {totals[0]}/{n}, checked {totals[1]}/{n}, median {statistics.median(times):.1f}s, slowest {max(times):.1f}s")
    httpx.post(f"{agent.OLLAMA_HOST}/api/generate", json={"model": model, "keep_alive": 0}, timeout=60)
