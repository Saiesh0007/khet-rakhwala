# Khet Rakhwala (खेत रखवाला)

[![Khet Rakhwala: frost warnings farmers can hear. Click to watch the demo video.](docs/images/banner.png)](https://youtu.be/9CXygy4I_Ck)

**[Watch the demo (2 min 35 s)](https://youtu.be/9CXygy4I_Ck)** · [Run it](#run-it-windows-powershell) · [How it works](#how-it-works) · [Frost rule](#frost-risk) · [Sources](#sources) · [Limits](#limits)

**The night guard for your field.** A *rakhwala* is the person who stays up to guard a crop.

A farmer says where the field is and what is growing. Khet Rakhwala says, in Hindi, whether frost is likely tonight and what to do before dark.

Built for WeMakeDevs x AWS Winter Hacks. The agent uses [Strands Agents](https://strandsagents.com), the open-source agent framework from AWS. Everything runs on one laptop with no account, API key or bill.

## The problem

Frost (*paala*) hits North India in December and January, when mustard, potato, chickpea and vegetables are flowering or filling. In January 2023 it damaged mustard across [Mahendragarh, Haryana](https://www.tribuneindia.com/news/haryana/frost-damages-90-mustard-in-mahendragarh-471990) and [potato and vegetable crops across five states](https://www.downtoearth.org.in/climate-change/frost-causes-heavy-damage-to-potato-vegetable-crops-in-north-india-87256).

A light irrigation that evening helps, but only if the farmer knows in time. The bulletins we read cover a district or a whole state and are long documents. Khet Rakhwala answers for one field, one crop and one growth stage, aloud.

## What it looks like

| Tonight's warning | A follow-up question | Where the answer came from |
|:---:|:---:|:---:|
| <img src="docs/images/alert.png" width="260" alt="Red sign saying frost risk tonight, with one action, a light irrigation now, and the next three nights"> | <img src="docs/images/question.png" width="260" alt="Hindi answer about potato: a light irrigation now, with a sulphur spray as an option"> | <img src="docs/images/agent.png" width="260" alt="List of measures with links to their sources, and the steps the Strands agent took"> |
| "Frost risk. Give a light irrigation now." | "What should I do for potato?" | Cited sources, and each step the Strands agent took |

These screens are from demo mode, which replays real weather from Hisar in January 2023. The yellow strip always marks a replay.

## What it does

1. **Onboarding by voice.** "मैं हिसार के पास हूँ, दो एकड़ सरसों है, फूल आ रहे हैं". The app reads back the place, crop and stage, and saves them after a yes. There is a tap form and a text box too.
2. **Tonight's check.** One coloured sign (green, amber or red) with an icon, one action, and the same warning spoken.
3. **Three nights** at a glance.
4. **Follow-up questions** by voice: "आलू के लिए क्या करूँ?", "कल रात कैसा रहेगा?"
5. **Evening notification.** One tap, and the app checks that field every evening from 4 pm. It notifies only when there is a frost risk.
6. **WhatsApp.** One tap passes the warning to neighbours. A warning from the demo replay is marked as a demo.
7. **Sources.** Every measure links to the advisory it came from, next to a list of what the agent did.

## Run it (Windows, PowerShell)

You need [Python 3.10 or newer](https://www.python.org/downloads/), [Ollama](https://ollama.com/download) and Microsoft Edge, which has free Hindi voices built in. Chrome also works if it has a Hindi voice on your device.

```powershell
git clone https://github.com/Saiesh0007/khet-rakhwala
cd khet-rakhwala
powershell -ExecutionPolicy Bypass -File .\start.ps1 -Demo
```

The first run installs the packages and downloads the model. Wait for `Model ... ready`, then open the printed link in Edge.

- `-Demo` replays a real frost. Leave it out for tonight's live forecast. You can also switch inside the app, at the bottom of "यह सलाह कहाँ से आई?".
- Voice uses the browser's speech service, so it needs internet and microphone permission.
- To try it on an Android phone over USB, with debugging on: run `adb reverse tcp:8000 tcp:8000` and open `http://localhost:8000` on the phone. Browsers only allow the microphone on `localhost` or HTTPS.

<details><summary>The same steps by hand</summary>

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull gemma4:e2b
.\.venv\Scripts\python.exe -m paala.server
```
Then open http://localhost:8000 (or http://localhost:8000/?demo=1).
</details>

Checks:

```powershell
.\.venv\Scripts\python.exe -m pytest                    # no model needed
.\.venv\Scripts\python.exe check_places.py Hisar Sikar  # live forecast for real places
.\.venv\Scripts\python.exe -m eval.tool_choice          # scores the model on farmer sentences
```

## How it works

```mermaid
flowchart TB
    F["Farmer: voice, tap or text"] <--> B["Browser: Web Speech API, hi-IN"]
    B <--> S["FastAPI server"]
    S <--> A
    subgraph A["Strands Agents (open source, from AWS)"]
        M["Agent loop: the model picks tools"] --> H["BeforeToolCall hook: checks arguments against the farmer's words"]
        H --> T["Tools"]
    end
    M <--> O["Ollama: local model"]
    T --> G["geocode_place"] --> OM["Open-Meteo, no key"]
    T --> W["get_forecast"] --> OM
    T --> R["assess_frost_risk: plain Python"]
    T --> C["crop_advice: cited JSON"]
    T --> P["save_profile: local JSON"]
    S --> E["Evening check, 4 to 8 pm"] --> T
    E --> N["Web Push notification"]
```

**The model decides what the farmer wants. It does not decide what is true.** It reads the sentence and picks tools and arguments. Two things follow from using a small local model:

- **A Strands hook checks each tool call.** If the farmer said "कल रात" (tomorrow night) and the model chose tonight, the hook corrects it and the trace shows the correction. A crop or stage that nobody mentioned is dropped, and the app asks for it.
- **Replies are built from tool results**, using Hindi sentences written in advance. We tried letting the model rephrase the advice. A 3B model turned "when frost is likely" into "when the crop starts falling". That is not acceptable for a warning, so the model never writes what the farmer hears.

The nightly check has fixed steps, so it calls the same tools through the agent without asking the model. The warning still appears if the model is slow or Ollama is off.

### Model choice

Scored on 12 farmer sentences in Devanagari and Roman Hindi with [eval/tool_choice.py](eval/tool_choice.py), on a 2-core i7-6600U with 16 GB RAM and no usable GPU. A case counts only if every tool and argument is right.

| Model | Right on its own | Right after the hook | Median reply |
|---|---|---|---|
| **gemma4:e2b** (default) | 8 of 12 | 10 of 12 | 9 s |
| qwen2.5:3b | 3 of 12 | 9 of 12 | 9 s |

We stopped testing qwen3.5:4b after seven sentences. It got six right in an earlier version of the test, but took 33 to 65 s for each.

In both cases gemma4:e2b still gets wrong, it looks up the temperature when asked "how will tomorrow night be?". The app adds the frost risk whenever that happens. The set is small and we wrote it ourselves, and some hook rules were added after seeing these results, so treat the scores as a guide.

To use less memory, set `$env:PAALA_MODEL = 'qwen2.5:3b'` before starting.

## Frost risk

The rule is plain Python in [paala/risk.py](paala/risk.py), with tests.

Frost needs a clear sky and calm air. The ground and the crop then lose heat faster than the air, and end up colder than the forecast temperature, which is for 2 m height.

| Part of the rule | Basis |
|---|---|
| Frost is likely below 4-5 °C with a clear sky and no wind | Published: Rajasthan Agriculture Department |
| Cloud, wind and fog reduce the risk | Published: FAO |
| On a clear, calm night the crop is up to 4 °C colder than the air at 2 m | Our inference: ice forms at 0 °C, and the published trigger is about 4 °C |
| How quickly wind, cloud and fog shrink that gap | Our choice. Wind limits were set using the January 2023 nights |
| Flowering and filling crops, and potato, are warned earlier | Direction reported in the press, amounts are our choice |

**Check against a real event.** With archived weather for Hisar, the rule gives high risk for flowering mustard on the nights of 16 and 17 January 2023, when frost damage was reported in the region. The wind limits were set on these same nights, so this shows the rule is consistent with that event. It is not an independent test.

The forecast wind on those nights was still 7-10 km/h at 10 m height. A stricter idea of "calm" would have missed them.

## Sources

| Used for | Source |
|---|---|
| Evening irrigation, not disturbing the soil | [India Meteorological Department, dos and don'ts for ground frost](https://mausam.imd.gov.in/mumbai/mcdata/eng_cwave.pdf) |
| Evening irrigation, covering young plants | [IMD press release, 17 December 2026](https://mausam.imd.gov.in/Forecast/marquee_data/Press%20Release%2017-12-2026_1797500006.pdf) |
| Soluble sulphur 0.2%, covering, irrigation | [Rajasthan Agriculture Department, Ajmer, via ETV Bharat](https://www.etvbharat.com/hi/state/rajasthan-agriculture-department-issues-advisory-to-protect-crops-from-cold-wave-and-frost-rjs26112706680) |
| The 4-5 °C, clear and calm trigger | [Rajasthan Agriculture Department, Bharatpur, via Khas Khabar](https://www.khaskhabar.com/local/rajasthan/bharatpur-news/news-risk-of-frost-and-cold-wave-agriculture-department-suggests-measures-to-protect-crops-news-hindi-1-783836-KKN.html) |
| Midnight smoke | [Madhya Pradesh Agriculture Department, Dewas, via Krishak Jagat](https://www.krishakjagat.org/news/crop-protection-measures-from-frost-and-cold-wave-2/) |
| How radiation frost forms; smoke does not help | [FAO, Frost Protection: fundamentals, practice and economics](https://www.fao.org/4/y7223e/y7223e00.htm) |
| Mustard at risk while flowering | [The Tribune, January 2023](https://www.tribuneindia.com/news/haryana/dry-cold-frost-pose-threat-to-mustard-in-hisar-region-470181) |
| Forecast, place lookup and the archived frost | [Open-Meteo](https://open-meteo.com/) (CC BY 4.0) |

Three choices we made where the guidance is risky or disagrees:

- **Smoke.** State departments recommend it. FAO says it "does not help and it does pollute the environment, and should be avoided". The app leads with irrigation, and if asked about smoke it says that the sources disagree.
- **Sulphuric acid.** IMD lists a 0.1% spray. We left it out, because a misheard acid dose could injure someone.
- **Urea.** Dewas lists a 2% spray, while IMD advises against feeding crops in cold weather. We left it out.

## Limits

- This is a prototype. No farmer or agronomist has tested it yet.
- The forecast describes an area, not a single field. Low-lying fields get colder than it says.
- The risk limits have been compared with one cold spell at one place. They need checking against local frost records.
- Evening notifications need this server to be running and the phone to reach it. Real use needs hosting on a public HTTPS address.
- We have seen a notification arrive in Edge on Windows. In a new Chrome profile it had not arrived after 45 seconds. Phones are untested.
- It knows seven crop groups, and Hindi only.
- Voice depends on the browser and internet. The Hindi voice differs between devices.
- Some villages are missing from the place lookup. The app then asks for a nearby town.
- Profiles are kept unencrypted in `profiles.json` on this computer.
- We did not include LocalStack. Its current image needs an account token, and this project uses no accounts.

## Files

```
paala/agent.py     Strands agent, tools, argument check, spoken replies
paala/risk.py      frost rule
paala/weather.py   Open-Meteo and the January 2023 replay
paala/hindi.py     keyword check and place-name spelling
paala/push.py      evening notifications
paala/server.py    web server
paala/data/        cited advice, town names, saved frost weather
paala/static/      the app screen
eval/              model scoring
docs/              images, pitch, submission text, demo video script and recorder
```

## AI tools used

Claude Code helped write the code, documents and demo video. The narration, farmer and app voices in the video are computer-generated. Speech recognition and the agent replies are real.

The bundled Mukta font is by Ek Type, under the SIL Open Font License.
