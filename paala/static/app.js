"use strict";
const $ = (id) => document.getElementById(id);
const LEVELS = {
  high: { headline: "पाले का खतरा", short: "पाला" },
  low: { headline: "थोड़ा खतरा", short: "थोड़ा खतरा" },
  none: { headline: "पाला नहीं", short: "ठीक" },
};
const CROPS = { mustard: "सरसों", potato: "आलू", chickpea: "चना", pea: "मटर", wheat: "गेहूँ", tomato: "टमाटर", vegetables: "सब्ज़ी" };
const STAGES = { seedling: "छोटे पौधे", vegetative: "बढ़ रही है", flowering: "फूल आ रहे हैं", podding: "फली या फल बन रहे हैं", mature: "पकने वाली है" };
const SCREENS = ["welcome", "form", "confirm", "alert"];

const params = new URLSearchParams(location.search);
let screen = "welcome";
let alertData = null;
let lastSpeech = "";
let busy = false;

function farmerId() {
  let id = localStorage.getItem("paala-id");
  if (!id) {
    const bytes = crypto.getRandomValues(new Uint8Array(12));
    id = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    localStorage.setItem("paala-id", id);
  }
  return id;
}
const id = farmerId();

if (params.has("demo")) localStorage.setItem("paala-demo", params.get("demo") === "0" ? "" : "1");
const demo = () => localStorage.getItem("paala-demo") === "1";

async function api(path, body) {
  const response = await fetch("/api/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id, demo: demo(), ...body }),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "कुछ गड़बड़ हुई। फिर से कोशिश कीजिए।");
  return data;
}

function show(name) {
  screen = name;
  document.body.dataset.screen = name;
  for (const s of SCREENS) $(s).hidden = s !== name;
  $("typed").hidden = $("mic").hidden = name === "form";
  if (name !== "alert") document.body.dataset.level = "idle";
  $("replay").hidden = !(name === "alert" && demo());
  scrollTo(0, 0);
}

function say(text, problem = false) {
  $("said").textContent = text;
  $("said").classList.toggle("problem", problem);
  $("said").hidden = !text;
}

/* speech out */
function hindiVoice() {
  return speechSynthesis.getVoices().find((v) => v.lang.replace("_", "-").toLowerCase().startsWith("hi"));
}
function voicesReady() {
  // Online voices arrive a moment after the page loads.
  if (hindiVoice()) return Promise.resolve();
  return new Promise((resolve) => {
    const done = () => {
      clearTimeout(timer);
      speechSynthesis.removeEventListener("voiceschanged", check);
      resolve();
    };
    const check = () => { if (hindiVoice()) done(); };
    const timer = setTimeout(done, 2500);
    speechSynthesis.addEventListener("voiceschanged", check);
  });
}
async function speak(text) {
  lastSpeech = text;
  if (!("speechSynthesis" in window)) return void ($("no-voice").hidden = false);
  speechSynthesis.cancel();
  await voicesReady();
  if (lastSpeech !== text || recognition) return; // something newer happened while waiting
  const voice = hindiVoice();
  // An English voice reading Hindi is worse than silence. An empty list (some phones) may still work.
  const unusable = !voice && speechSynthesis.getVoices().length > 0;
  $("no-voice").hidden = !unusable;
  if (unusable) return;
  // One utterance per sentence: Chrome cuts off long ones.
  for (const part of text.match(/[^।!?]+[।!?]*/g) || []) {
    const u = new SpeechSynthesisUtterance(part.trim());
    u.lang = "hi-IN";
    u.rate = 0.9;
    if (voice) u.voice = voice;
    speechSynthesis.speak(u);
  }
}
if ("speechSynthesis" in window) speechSynthesis.getVoices();

/* speech in */
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;

function micState(state) {
  const labels = { idle: "बोलिए", listening: "सुन रहा हूँ", busy: "रुकिए, देख रहा हूँ" };
  $("mic").dataset.state = state;
  $("mic").disabled = state === "busy";
  $("mic-label").textContent = labels[state];
}

function listen() {
  if (recognition) return recognition.stop();
  if (!Recognition) {
    say("इस ब्राउज़र में आवाज़ नहीं चलती। नीचे लिखिए।", true);
    return $("text").focus();
  }
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  let heard = "";
  let failed = "";
  recognition = new Recognition();
  recognition.lang = "hi-IN";
  recognition.interimResults = true;
  recognition.onresult = (event) => {
    heard = Array.from(event.results, (r) => r[0].transcript).join(" ");
    say(heard);
  };
  recognition.onerror = (event) => { failed = event.error; };
  recognition.onend = () => {
    recognition = null;
    micState("idle");
    if (heard.trim()) return handle(heard);
    if (failed === "not-allowed" || failed === "service-not-allowed") say("माइक की अनुमति दीजिए, या नीचे लिखिए।", true);
    else if (failed === "network") say("आवाज़ के लिए इंटरनेट चाहिए। नीचे लिखिए।", true);
    else if (failed !== "aborted") say("कुछ सुनाई नहीं दिया। बटन दबाकर फिर बोलिए।", true);
  };
  say("");
  micState("listening");
  recognition.start();
}

/* flow */
async function run(task) {
  if (busy) return;
  busy = true;
  micState("busy");
  try {
    await task();
  } catch (error) {
    const text = error instanceof TypeError ? "सर्वर से बात नहीं हो पाई। फिर से कोशिश कीजिए।" : error.message;
    say(text, true);
    speak(text);
  } finally {
    busy = false;
    micState("idle");
  }
}

function handle(text) {
  text = text.trim();
  if (!text) return;
  say(text);
  if (screen === "confirm") {
    if (/नहीं|नही|गलत|ग़लत|\bnahi|\bgalat|\bno\b/i.test(text)) return openForm();
    if (/हाँ|हां|सही|ठीक|\bhaa?n?\b|\bsahi|\btheek|\byes/i.test(text)) return confirmProfile();
  }
  if (screen === "alert") return run(() => ask(text));
  return run(() => onboard(text));
}

async function onboard(text) {
  const data = await api("onboard", { text });
  if (data.complete) showConfirm(data.profile);
  say(data.speech);
  speak(data.speech);
}

let draft = null;
function showConfirm(profile) {
  draft = profile;
  $("summary").replaceChildren(...[["जगह", `${profile.place}, ${profile.state}`], ["फसल", profile.crop_hindi], ["हालत", profile.stage_hindi]].map(([k, v]) => {
    const row = document.createElement("div");
    const dt = document.createElement("dt");
    const dd = document.createElement("dd");
    dt.textContent = k;
    dd.textContent = v;
    row.append(dt, dd);
    return row;
  }));
  show("confirm");
}

function confirmProfile() {
  return run(async () => {
    await api("confirm", {});
    await loadAlert();
  });
}

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", "#i-" + name);
  svg.append(use);
  return svg;
}

async function loadAlert() {
  const data = await api("alert", {});
  alertData = data;
  draft = data.profile;
  show("alert");
  const tonight = data.nights[0];
  document.body.dataset.level = tonight.level;
  $("mark").setAttribute("href", "#i-" + tonight.level);
  $("headline").textContent = LEVELS[tonight.level].headline;
  $("change").textContent = `${data.profile.place} · ${data.profile.crop_hindi} · बदलें`;
  $("action").hidden = !data.action;
  $("action").querySelector("span").textContent = data.action;
  $("nights").replaceChildren(...data.nights.map((n, i) => {
    const li = document.createElement("li");
    li.dataset.level = n.level;
    const day = document.createElement("strong");
    day.textContent = ["आज रात", "कल रात", "परसों रात"][i];
    const word = document.createElement("span");
    word.textContent = `${LEVELS[n.level].short} ${Math.round(n.min_air_c)}°`;
    li.append(day, icon(n.level), word);
    return li;
  }));
  showSources(data);
  say("");
  speak(data.speech);
}

async function ask(text) {
  const data = await api("ask", { text });
  showSources(data);
  say(data.speech);
  speak(data.speech);
}

function showSources(data) {
  $("source-list").replaceChildren(...data.measures.map((m) => {
    const article = document.createElement("article");
    const strong = document.createElement("strong");
    strong.textContent = m.label;
    const p = document.createElement("p");
    p.textContent = m.hindi;
    article.append(strong, p);
    for (const s of m.sources) {
      const a = document.createElement("a");
      a.href = s.url;
      a.target = "_blank";
      a.rel = "noopener";
      a.lang = "en";
      a.textContent = `${s.publisher}: ${s.title}`;
      article.append(a);
    }
    return article;
  }));
  $("trace").replaceChildren(...data.trace.map((step) => {
    const li = document.createElement("li");
    li.textContent = step;
    return li;
  }));
}

/* tap form */
function choices(box, name, options) {
  box.replaceChildren(...Object.entries(options).map(([value, text]) => {
    const label = document.createElement("label");
    const input = document.createElement("input");
    Object.assign(input, { type: "radio", name, value, required: true });
    const span = document.createElement("span");
    span.textContent = text;
    label.append(input, span);
    return label;
  }));
}
choices($("crops"), "crop", CROPS);
choices($("stages"), "stage", STAGES);

function openForm() {
  if (draft) {
    $("place").value = draft.place;
    for (const name of ["crop", "stage"]) {
      const input = document.querySelector(`input[name=${name}][value=${draft[name]}]`);
      if (input) input.checked = true;
    }
  }
  say("");
  show("form");
}

$("open-form").onclick = openForm;
$("no").onclick = openForm;
$("change").onclick = openForm;
$("yes").onclick = confirmProfile;
$("hear").onclick = () => speak(lastSpeech || alertData.speech);
$("mic").onclick = listen;
$("typed").onsubmit = (event) => {
  event.preventDefault();
  const text = $("text").value;
  if (busy || !text.trim()) return;
  $("text").value = "";
  handle(text);
};
$("form").onsubmit = (event) => {
  event.preventDefault();
  const f = new FormData($("form"));
  run(async () => {
    const data = await api("profile", { place: f.get("place"), crop: f.get("crop"), stage: f.get("stage") });
    showConfirm(data.profile);
    say("");
    speak(data.speech);
  });
};
$("open-sources").onclick = () => {
  $("demo").checked = demo();
  $("sources").showModal();
};
$("close-sources").onclick = () => $("sources").close();
$("demo").onchange = () => {
  localStorage.setItem("paala-demo", $("demo").checked ? "1" : "");
  $("sources").close();
  run(loadAlert);
};

/* start */
show("welcome");
run(async () => {
  const data = await api("start", {});
  if (data.confirmed) await loadAlert();
});
