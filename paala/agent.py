"""The Strands agent: what the model decides, and what it is not allowed to decide.

The model reads the farmer's sentence and chooses tools and arguments. The tools do the work:
place lookup, forecast, risk and advice. A hook checks every argument against words the farmer
actually said. The spoken reply is built from tool results, so the model cannot invent a
temperature, a risk level or a treatment.
"""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Literal

import httpx
from strands import Agent, tool
from strands.hooks import BeforeToolCallEvent
from strands.models.ollama import OllamaModel

from . import hindi, profiles, risk, weather

log = logging.getLogger("paala")

MODEL_ID = os.environ.get("PAALA_MODEL", "gemma4:e2b")
OLLAMA_HOST = os.environ.get("OLLAMA_HOST_URL", "http://127.0.0.1:11434")
MODEL_TIMEOUT = float(os.environ.get("PAALA_MODEL_TIMEOUT", "60"))
KNOWLEDGE = json.loads((Path(__file__).parent / "data" / "frost_knowledge.json").read_text(encoding="utf-8"))

Crop = Literal["mustard", "potato", "chickpea", "pea", "wheat", "tomato", "vegetables"]
Stage = Literal["seedling", "vegetative", "flowering", "podding", "mature"]
Topic = Literal["main", "irrigate", "cover", "sulphur", "no_digging", "smoke"]

NIGHT_NAMES = ("आज रात", "कल रात", "परसों रात")

ONBOARD_PROMPT = """You set up a frost alert for an Indian farmer who speaks Hindi.
Call geocode_place with the village or town, spelled in English letters.
Call save_profile with the crop and growth stage.
Call both tools together. Leave out anything the farmer did not say. Never guess.
sarson = mustard, aloo = potato, chana = chickpea, matar = pea, gehu = wheat.
phool = flowering, phali or dana = podding, chhote paudhe = seedling, pakna = mature."""

QUESTION_PROMPT = """You answer an Indian farmer's questions about frost. Always use a tool.
What should I do, or how do I protect a crop: crop_advice.
Will there be frost, how will the night be: assess_frost_risk.
How cold, how much wind or cloud: get_forecast.
Nights: aaj = 0, kal = 1, parson = 2.
If the question is not about frost, weather or protecting crops, reply only: OFF_TOPIC"""


def crop_hindi(crop: str) -> str:
    return KNOWLEDGE["crops"][crop]["hindi"]


def stage_hindi(crop: str, stage: str) -> str:
    return KNOWLEDGE["crops"][crop].get("stages", {}).get(stage, KNOWLEDGE["stages"][stage])


def describe(profile: dict) -> dict:
    """What the screen needs, in Hindi words. Push keys stay on the server."""
    return {
        **{k: v for k, v in profile.items() if k not in ("push", "last_round")},
        "crop_hindi": crop_hindi(profile["crop"]),
        "stage_hindi": stage_hindi(profile["crop"], profile["stage"]),
    }


def measure_with_sources(key: str) -> dict:
    measure = KNOWLEDGE["measures"][key]
    return {**measure, "key": key, "sources": [KNOWLEDGE["sources"][s] for s in measure["sources"]]}


class Turn:
    """One farmer turn: the agent, its tools and what those tools returned."""

    def __init__(self, farmer_id: str, text: str = "", demo: bool = False, prompt: str = "", tools: tuple = ()):
        self.farmer_id = farmer_id
        self.text = text
        self.demo = demo
        self.profile = profiles.load(farmer_id) or {}
        self.found: dict = {}
        self.trace: list[str] = []
        self._hourly: dict | None = None
        self.on_tool_call = self._check_arguments  # eval/tool_choice.py swaps this to record raw choices
        available = {t.tool_name: t for t in self._tools()}
        self.agent = Agent(
            model=OllamaModel(
                OLLAMA_HOST,
                model_id=MODEL_ID,
                temperature=0,
                max_tokens=120,
                keep_alive="30m",
                options={"num_ctx": 4096},
                additional_args={"think": False},
                ollama_client_args={"timeout": MODEL_TIMEOUT},
            ),
            tools=[available[name] for name in tools] if tools else list(available.values()),
            system_prompt=prompt,
            callback_handler=None,
            hooks=[self._before_tool],
        )

    # ---- hook -------------------------------------------------------------------------------

    def _before_tool(self, event: BeforeToolCallEvent) -> None:
        self.on_tool_call(event)

    def _check_arguments(self, event: BeforeToolCallEvent) -> None:
        """Words the farmer said outrank the model's reading of them."""
        arguments = event.tool_use["input"]
        if not isinstance(arguments, dict) or not self.text:
            return
        name = event.tool_use["name"]
        spoken = {
            "night": hindi.night_in(self.text),
            "crop": hindi.crop_in(self.text),
            "stage": hindi.stage_in(self.text),
            "topic": hindi.topic_in(self.text) or "main",  # no measure named: give the main advice
            "place": hindi.town_in(self.text),
        }
        takes = {
            "geocode_place": ("place",),
            "save_profile": ("crop", "stage"),
            "get_forecast": ("night",),
            "assess_frost_risk": ("night", "crop"),
            "crop_advice": ("crop", "topic"),
        }.get(name, ())
        # "main" or an invented crop would fail the tool; without one the farmer's own crop is used.
        if name != "save_profile" and arguments.get("crop") not in (None, *risk.CROPS) and spoken["crop"] is None:
            self.trace.append(f"check: dropped unknown crop {arguments.pop('crop')}")
        for key in takes:
            if spoken[key] is not None and arguments.get(key) != spoken[key]:
                if key in arguments:
                    unnamed = key == "topic" and hindi.topic_in(self.text) is None
                    reason = "no measure was named" if unnamed else "said by the farmer"
                    self.trace.append(f"check: {key} {arguments[key]} -> {spoken[key]} ({reason})")
                arguments[key] = spoken[key]
            # A crop or stage nobody mentioned is a guess, so drop it and ask instead.
            elif name == "save_profile" and spoken[key] is None and arguments.get(key):
                self.trace.append(f"check: dropped guessed {key} {arguments[key]}")
                arguments.pop(key)

    # ---- tools ------------------------------------------------------------------------------

    def _tools(self) -> list:
        turn = self

        @tool
        def geocode_place(place: str) -> dict:
            """Find the farmer's village or town in India.

            Args:
                place: Village or town name in English letters, for example Hisar.
            """
            result = weather.geocode(place)
            # The model's spelling may be off. Try the farmer's own words before giving up.
            phrase = hindi.place_phrase(turn.text)
            if result is None and phrase:
                result = weather.geocode(phrase) or (None if phrase.isascii() else weather.geocode(hindi.romanise(phrase)))
            turn.log("geocode_place", place, f"{result['name']}, {result['state']}" if result else "not found")
            if result is None:
                turn.found["place_failed"] = True
                return {"error": "place not found"}
            if result["name"].isascii():
                spoken = "" if not phrase or phrase.isascii() else phrase
                result = {**result, "name": hindi.town_hindi(result["name"]) or spoken or result["name"]}
            turn.found["place"] = result
            return result

        @tool
        def save_profile(crop: Crop | None = None, stage: Stage | None = None) -> dict:
            """Save the crop and its growth stage.

            Args:
                crop: The crop the farmer grows.
                stage: The growth stage of the crop.
            """
            if crop:
                turn.found["crop"] = crop
            if stage:
                turn.found["stage"] = stage
            turn.log("save_profile", f"{crop}, {stage}", "saved")
            return {"crop": crop, "stage": stage}

        @tool
        def get_forecast(night: Literal[0, 1, 2] = 0) -> dict:
            """Coldest hour of a night at the farmer's field: temperature, wind, cloud, humidity.

            Args:
                night: 0 is tonight, 1 is tomorrow night, 2 is the night after.
            """
            result = {**turn.assess(night), "night": night}
            turn.found.setdefault("forecast", []).append(result)
            turn.log("get_forecast", f"night {night}", f"{result['min_air_c']} C at {result['coldest_hour']}, wind {result['wind_kmh']} km/h, cloud {result['cloud_pct']}%")
            return {k: result[k] for k in ("min_air_c", "coldest_hour", "wind_kmh", "cloud_pct", "humidity_pct")}

        @tool
        def assess_frost_risk(night: Literal[0, 1, 2] = 0, crop: Crop | None = None) -> dict:
            """Frost risk (none, low or high) for a night at the farmer's field.

            Args:
                night: 0 is tonight, 1 is tomorrow night, 2 is the night after.
                crop: Only if the farmer asks about a crop other than their own.
            """
            result = {**turn.assess(night, crop), "night": night, "crop": crop or turn.profile["crop"]}
            turn.found.setdefault("risk", []).append(result)
            turn.log("assess_frost_risk", f"night {night}, {result['crop']}", f"{result['level']} (crop level about {result['min_crop_c']} C)")
            return {"level": result["level"], "min_air_c": result["min_air_c"]}

        @tool
        def crop_advice(crop: Crop | None = None, topic: Topic = "main") -> dict:
            """Published ways to protect a crop from frost.

            Args:
                crop: The crop asked about.
                topic: A measure the farmer asks about by name, otherwise main.
            """
            crop = crop or turn.profile["crop"]
            keys = KNOWLEDGE["crops"][crop]["measures"] if topic == "main" else [topic]
            turn.found["advice"] = {"crop": crop, "topic": topic, "measures": [measure_with_sources(k) for k in keys]}
            turn.log("crop_advice", f"{crop}, {topic}", ", ".join(keys))
            return {"measures": [KNOWLEDGE["measures"][k]["english"] for k in keys]}

        return [geocode_place, save_profile, get_forecast, assess_frost_risk, crop_advice]

    def log(self, name: str, arguments: str, result: str) -> None:
        self.trace.append(f"{name}({arguments}): {result}")

    def assess(self, night: int, crop: str | None = None) -> dict:
        if self._hourly is None:
            self._hourly = (
                weather.replay_forecast()
                if self.demo
                else weather.forecast(self.profile["latitude"], self.profile["longitude"])
            )
        # Another crop's stage is unknown, so assume its most vulnerable one.
        stage = self.profile["stage"] if crop in (None, self.profile["crop"]) else "flowering"
        return risk.outlook(self._hourly, crop or self.profile["crop"], stage, weather.now_ist())[night]

    # ---- running ----------------------------------------------------------------------------

    def call(self, name: str, **arguments) -> None:
        """Call one tool through the agent without asking the model. Tool errors are raised."""
        result = getattr(self.agent.tool, name)(**arguments)
        if result["status"] == "error":
            raise weather.WeatherError(str(result["content"]))

    def think(self) -> bool:
        """Let the model pick tools, and stop once they have run. False if the model is unavailable."""
        def stop_after_tools(event: BeforeToolCallEvent) -> None:
            event.agent.cancel(after_current_tools=True)

        self.agent.add_hook(stop_after_tools)
        started = time.monotonic()
        try:
            self.agent(self.text)
        except Exception as exc:  # stopped, missing or confused model: the farmer still gets an answer
            log.warning("model unavailable: %s: %s", type(exc).__name__, exc)
            self.trace.append("model unavailable, used spoken keywords instead")
            return False
        self.trace.insert(0, f"{MODEL_ID} chose the tools in {time.monotonic() - started:.0f} s")
        return True


# ---- what the server calls --------------------------------------------------------------------

NEED = {
    "place": "अपने गाँव या शहर का नाम बताइए।",
    "crop": "कौन सी फसल है?",
    "stage": "फसल की हालत कैसी है? फूल आ रहे हैं, या फली बन रही है?",
}


def finish_draft(farmer_id: str, found: dict, earlier: dict) -> dict:
    """Merge this turn into the unfinished profile and say what is still missing."""
    draft = {k: earlier[k] for k in ("place", "state", "latitude", "longitude", "crop", "stage") if k in earlier}
    if place := found.get("place"):
        draft.update(place=place["name"], state=place["state"], latitude=place["latitude"], longitude=place["longitude"])
    draft.update({k: found[k] for k in ("crop", "stage") if k in found})
    missing = [k for k in NEED if k not in draft]
    profiles.save(farmer_id, {**draft, "confirmed": False})
    if missing:
        speech = NEED[missing[0]]
        if missing[0] == "place" and found.get("place_failed"):
            speech = "यह जगह नहीं मिली। पास के बड़े शहर का नाम बताइए।"
        return {"complete": False, "speech": speech}
    full = describe(draft)
    speech = f"आप {full['place']} के पास हैं। फसल {full['crop_hindi']} है, {full['stage_hindi']}। क्या यह सही है?"
    return {"complete": True, "profile": full, "speech": speech}


def onboard(farmer_id: str, text: str) -> dict:
    turn = Turn(farmer_id, text, False, *TURNS["onboard"])
    # A confirmed profile being redone starts clean; an unfinished one is continued.
    earlier = {} if turn.profile.get("confirmed") else turn.profile
    turn.think()
    # The model sometimes calls only one of the two tools. Make the other call from spoken words.
    place = hindi.town_in(text) or hindi.place_phrase(text)
    if "place" not in turn.found and not turn.found.get("place_failed") and place:
        turn.call("geocode_place", place=place)
    crop, stage = hindi.crop_in(text), hindi.stage_in(text)
    if (crop and "crop" not in turn.found) or (stage and "stage" not in turn.found):
        turn.call("save_profile", crop=crop, stage=stage)
    # Answering "which village?" with one bare word.
    if "place" not in turn.found and "place" not in earlier and not (crop or stage) and len(text.split()) <= 2:
        turn.call("geocode_place", place=text if text.isascii() else hindi.romanise(text))
    return {**finish_draft(farmer_id, turn.found, earlier), "trace": turn.trace}


def onboard_by_tap(farmer_id: str, place: str, crop: str, stage: str) -> dict:
    turn = Turn(farmer_id, f"{place} के पास")
    turn.call("geocode_place", place=hindi.town_in(place) or place)
    if "place" not in turn.found:
        raise LookupError("यह जगह नहीं मिली। पास के बड़े शहर का नाम लिखिए।")
    return {**finish_draft(farmer_id, {**turn.found, "crop": crop, "stage": stage}, {}), "trace": turn.trace}


def tonight(farmer_id: str, demo: bool) -> dict:
    """The nightly check. The steps are fixed, so they run through the agent's tools without the model."""
    turn = Turn(farmer_id, demo=demo)
    turn.call("get_forecast", night=0)
    for night in range(3):
        turn.call("assess_frost_risk", night=night)
    turn.call("crop_advice")
    nights = turn.found["risk"]
    measures = turn.found["advice"]["measures"]
    level = nights[0]["level"]
    irrigate = f"{irrigation_time()} हल्की सिंचाई कर दीजिए।"
    action = {
        "high": irrigate,
        "low": f"मिट्टी सूखी है तो {irrigate}",
        "none": "आज कुछ करने की ज़रूरत नहीं।",
    }[level]
    crop = crop_hindi(turn.profile["crop"])
    speech = {
        "high": f"सावधान! आज रात पाला पड़ सकता है। {crop} को बचाने के लिए {action}",
        "low": f"आज रात पाले का थोड़ा खतरा है। {action}",
        "none": f"आज रात पाले का खतरा नहीं दिख रहा। {action}",
    }[level]
    if level == "none":
        for later in nights[1:]:
            if later["level"] != "none":
                speech += f" लेकिन {NIGHT_NAMES[later['night']]} पाले का खतरा है।"
                break
    return {
        "profile": describe(turn.profile),
        "nights": nights,
        "action": action,
        "action_short": {
            "high": f"{irrigation_time()} हल्की सिंचाई करें",
            "low": "मिट्टी सूखी हो तो सिंचाई करें",
            "none": "आज कुछ नहीं करना है",
        }[level],
        "speech": speech,
        "measures": measures,
        "trace": turn.trace,
    }


def irrigation_time() -> str:
    """Once the evening has passed, the advice is to irrigate now."""
    hour = weather.now_ist().hour
    return "अभी" if hour >= 19 or hour < 8 else "शाम को"


def degrees(value: float) -> str:
    number = round(value)
    return f"शून्य से {-number} डिग्री नीचे" if number < 0 else f"{number} डिग्री"


def answer(farmer_id: str, text: str, demo: bool) -> dict:
    """A follow-up question. The model picks the tool; the reply is spoken from the tool result."""
    turn = Turn(farmer_id, text, demo, *TURNS["question"])
    turn.think()
    asks_how = hindi.topic_in(text) or hindi.re.search(r"क्या कर|कैसे बचा|उपाय|kya kar|kaise bacha|upa+y", text, hindi.re.IGNORECASE)
    if asks_how and "advice" not in turn.found:
        turn.call("crop_advice", crop=hindi.crop_in(text), topic=hindi.topic_in(text) or "main")
    elif not turn.found and (hindi.night_in(text) is not None or hindi.re.search(r"पाला|पाले|ठंड|मौसम|pa+la|thand|mausam", text, hindi.re.IGNORECASE)):
        turn.call("assess_frost_risk", night=hindi.night_in(text) or 0, crop=hindi.crop_in(text))
    # A temperature alone does not tell a farmer whether to act, so always add the frost risk.
    if "forecast" in turn.found and "risk" not in turn.found:
        turn.call("assess_frost_risk", night=turn.found["forecast"][0]["night"], crop=hindi.crop_in(text))

    parts: list[str] = []
    measures: list[dict] = []
    if not asks_how or hindi.night_in(text) is not None:
        for night in turn.found.get("risk", [])[:1]:
            when = NIGHT_NAMES[night["night"]]
            parts.append({
                "high": f"{when} पाला पड़ सकता है।",
                "low": f"{when} पाले का थोड़ा खतरा है।",
                "none": f"{when} पाले का खतरा नहीं दिख रहा।",
            }[night["level"]] + f" तापमान {degrees(night['min_air_c'])} तक जा सकता है।")
    if advice := turn.found.get("advice"):
        measures = advice["measures"]
        if advice["topic"] == "main":
            parts.append(f"{crop_hindi(advice['crop'])} के लिए: " + " ".join(m["hindi"].replace("शाम को", irrigation_time()) for m in measures[:2]))
        else:
            parts.append(measures[0]["hindi"])
    if not parts:
        parts.append("यहाँ सिर्फ़ पाले की जानकारी मिलती है। बाकी सवाल के लिए किसान कॉल सेंटर को फ़ोन कीजिए: 1800 180 1551।")
    if not measures:
        measures = [measure_with_sources(k) for k in KNOWLEDGE["crops"][turn.profile["crop"]]["measures"]]
    return {"speech": " ".join(parts), "measures": measures, "trace": turn.trace}


TURNS = {
    "onboard": (ONBOARD_PROMPT, ("geocode_place", "save_profile")),
    "question": (QUESTION_PROMPT, ("get_forecast", "assess_frost_risk", "crop_advice")),
}


def prime(kind: str) -> None:
    """Have Ollama read one prompt and its tools ahead of time. It keeps the last prompt cached,
    so the farmer's next sentence is answered without reading the instructions again."""
    turn = Turn("", "नमस्ते", False, *TURNS[kind])
    turn.agent.model.update_config(max_tokens=1)
    try:
        turn.agent(turn.text)
    except Exception as exc:  # only a speed-up: a cut-off reply or a stopped Ollama must not matter
        log.debug("prime %s: %s", kind, exc)


def warm_up() -> None:
    """Load the model and its first prompt, so the first farmer does not wait for them."""
    try:
        tags = httpx.get(f"{OLLAMA_HOST}/api/tags", timeout=5).json()["models"]
    except (httpx.HTTPError, KeyError, ValueError):
        log.warning("Ollama is not running: using spoken keywords only. Start it with: ollama serve")
        return
    if MODEL_ID not in {m["name"] for m in tags}:
        log.warning("Model %s is missing. Run: ollama pull %s", MODEL_ID, MODEL_ID)
        return
    started = time.monotonic()
    # Loading from disk can outlast the normal reply timeout, so load first, then read the prompt.
    httpx.post(f"{OLLAMA_HOST}/api/generate", json={"model": MODEL_ID, "keep_alive": "30m", "options": {"num_ctx": 4096}}, timeout=300)
    prime("onboard")
    log.info("Model %s ready in %.0f s", MODEL_ID, time.monotonic() - started)
