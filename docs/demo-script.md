# Demo video script (target 2:40, limit 3:00)

A finished recording made by `docs/video/record.py` already follows this plan. Use this script only to record your own version.

## Before recording

1. Plug in the laptop and close other programs. The model needs the CPU.
2. Run `powershell -ExecutionPolicy Bypass -File .\start.ps1 -Demo` and wait for `Model ... ready`.
3. Open the printed link in **Microsoft Edge** (it has built-in Hindi voices; Chrome usually works too). Press F12, then Ctrl+Shift+M, and choose a 360 x 740 phone size.
4. Allow the microphone. Say one test sentence and check that a Hindi voice answers.
5. Clear the test farmer: in the F12 Console run `localStorage.removeItem('paala-id')` and reload.
6. In OBS, capture the Edge window plus **Desktop Audio** (the app's voice) and your **Mic**. Record 10 seconds and play it back.
7. Do one full practice run. The model's first reply in each phase is the slowest.

Where the app is thinking, cut the wait in the edit and put "wait shortened" on screen. Do not hide it.

## Shots

| Time | On screen | Say or do |
|---|---|---|
| 0:00-0:14 | News headline: The Tribune, "Frost damages 90% mustard in Mahendragarh" (January 2023), with the link visible | "In January 2023, frost hit the mustard fields of Mahendragarh in Haryana. A light irrigation the evening before can protect a crop. But the farmer has to know that evening." |
| 0:14-0:22 | App welcome screen | "This is Khet Rakhwala. One button, in Hindi. The farmer just talks." |
| 0:22-0:48 | Tap **बोलिए** | Speak: **"मैं हिसार के पास हूँ, दो एकड़ सरसों है, फूल आ रहे हैं"**. The app reads back place, crop and stage. |
| 0:48-0:55 | Confirm screen | Tap **बोलिए** and say **"हाँ, सही है"**. |
| 0:55-1:18 | Red alert screen | Stay silent and let the app speak the warning. Then: "Tonight, frost risk. Light irrigation this evening. Two red nights, then safe." |
| 1:18-1:26 | Point at the yellow strip | "Tonight is mild in Hisar, so this is a replay of real weather data from January 2023, the same cold spell as the headline." |
| 1:26-1:46 | Tap **बोलिए** | Ask: **"आलू के लिए क्या करूँ?"** Let the answer play. |
| 1:46-2:00 | Tap **यह सलाह कहाँ से आई?**, scroll to the tool list | "Every measure links to its source: the India Meteorological Department or a state agriculture department. And here is what the agent did." |
| 2:00-2:25 | Architecture diagram from the README | "It runs on Strands Agents, the open-source agent framework from AWS, with a local model in Ollama. The model understands the farmer and picks the tools. Plain Python decides the risk. A Strands hook checks every choice against the farmer's own words, so the model cannot invent a temperature or a treatment." |
| 2:25-2:40 | Back to the red alert | "No keys, no cloud bill, and a warning a farmer can hear and act on before dark. Khet Rakhwala." |

## If something goes wrong

- **The mic hears nothing:** type the same sentence in the box under the button. It takes the same path.
- **No Hindi voice:** switch to Edge. Its Hindi voices need internet, so check the connection and reload.
- **Slow reply:** wait and cut. Do not press the button twice.

## Check before you publish

- The headline shot shows the publisher and the date.
- The yellow demo strip is visible in every replay shot.
- The length is under 3:00.
