# Submission text

**Project name:** Khet Rakhwala (खेत रखवाला)

**Tagline:** The night guard for your field. Frost warnings for small farmers, spoken in Hindi.

## Write-up

**The problem.** Every December and January, frost damages mustard, potato, chickpea and vegetables across North India. A light irrigation that evening can help, but only if the farmer knows in time. The bulletins we read cover a district or a whole state and are long documents. A farmer needs an answer for one field, tonight.

**What I built.** The farmer taps one button and says, in Hindi, where the field is and what is growing. Khet Rakhwala reads that back, checks the overnight forecast for that spot, and speaks a short warning with one action. The screen shows one colour, one icon and three nights. The farmer can ask follow-up questions by voice, turn on an evening notification, and send the warning to neighbours on WhatsApp. Every measure links to its source, such as the India Meteorological Department.

**Where AWS fits.** The agent is built on Strands Agents, the open-source agent SDK from AWS, and runs locally with a Gemma model in Ollama. It has five tools: place lookup, forecast, frost risk, crop advice and saving the profile. The model reads the farmer's sentence and chooses tools and arguments. A Strands `BeforeToolCall` hook checks each call against the words the farmer said and corrects it. The nightly check calls the same tools through the agent directly, so the warning works even when the model does not.

**What I learned.** When a small model was allowed to rephrase the advice, it turned "when frost is likely" into "when the crop starts falling". So the model now understands the farmer but never writes the warning. The frost rule is plain Python with tests.

**Limits.** This is a prototype. No farmer or agronomist has tested it yet, and the frost rule has been compared with one real cold spell, in Hisar in January 2023. The demo replays that weather, because this week is mild.

**AI tools used.** Claude Code helped write the code, documents and demo video. Narration and the farmer and app voices in the video are computer-generated. Speech recognition and the agent's replies in the video are real, and waiting time is cut.

**Built with:** Strands Agents, Ollama (gemma4:e2b), FastAPI, Open-Meteo, Web Speech API, Web Push.

## YouTube

**Title:** Khet Rakhwala: frost warnings for farmers, spoken in Hindi (Strands Agents)

**Description:** Khet Rakhwala tells a farmer in Hindi if frost is likely tonight and what to do. Built for WeMakeDevs x AWS Winter Hacks with Strands Agents, the open-source agent SDK from AWS. The frost scenes replay real weather from Hisar, January 2023. Narration, farmer and app voices are computer-generated.

Set the video to **Unlisted** or **Public**, then open the link in a private window to check that it plays.

## Before you press submit

- [ ] GitHub repository is public and opens in a private window
- [ ] YouTube link plays in a private window and is under 3:00
- [ ] AI tools are listed in the write-up (the rules require it)
- [ ] You are checked in to Winter Hacks and registered for the tour
- [ ] Student verification is started on AWS Builder Center (it can be finished after you submit)
