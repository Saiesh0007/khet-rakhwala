"""Record the demo video from the running app. Needs Chrome, ffmpeg, playwright and edge-tts.

    python record.py <work folder> <port>

The app, the model and speech recognition are real. The farmer's generated voice is fed to the
browser's recogniser. Waiting time is cut, and the screen says so.
"""
import base64, hashlib, json, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")
WORK, PORT = Path(sys.argv[1]), sys.argv[2]
HERE, U = Path(__file__).parent, f"http://127.0.0.1:{PORT}"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NARRATOR, FARMER, APP = "en-IN-PrabhatNeural", "hi-IN-MadhurNeural", "hi-IN-SwaraNeural"
frames = WORK / "frames"; frames.mkdir(parents=True, exist_ok=True)
for old in frames.glob("*.jpg"): old.unlink()

INIT = r"""
window.said=[]; window.heard=[];
if (window.speechSynthesis) {
  window.SpeechSynthesisUtterance=function(text){this.text=text};
  speechSynthesis.speak=u=>said.push(u.text);
  speechSynthesis.getVoices=()=>[{lang:'hi-IN',name:'Hindi'}];
}
if (window.webkitSpeechRecognition) {
  const start=webkitSpeechRecognition.prototype.start;
  webkitSpeechRecognition.prototype.start=function(){
    const a=new AudioContext(), r=this;
    for (const k of ['start','speechstart','speechend','error','end','result']) r.addEventListener(k,e=>heard.push(((Date.now()/1000-(top.clipStarted||0))).toFixed(1)+' '+k+' '+(e.error||(e.results?Array.from(e.results,x=>x[0].transcript).join('|'):''))));
    a.resume().then(()=>a.decodeAudioData(Uint8Array.from(atob(top.farmerClip),c=>c.charCodeAt(0)).buffer)).then(b=>{
      const o=a.createMediaStreamDestination(), s=a.createBufferSource(); s.buffer=b; s.connect(o);
      r.addEventListener('audiostart',()=>setTimeout(()=>{s.start(); top.clipStarted=Date.now()/1000},300));
      start.call(r,o.stream.getAudioTracks()[0]);
    });
  };
}
"""

RATE = {APP: "-8%"}
def clip(voice, text):
    path = WORK / (hashlib.sha1((voice + RATE.get(voice, "+0%") + text).encode() + b"trimmed").hexdigest()[:12] + ".mp3")
    raw = path.with_suffix(".raw.mp3")
    for _ in range(4):
        if path.exists() and path.stat().st_size > 1000: break
        rate = RATE.get(voice, "+0%")
        subprocess.run([sys.executable, "-m", "edge_tts", "--voice", voice, f"--rate={rate}", "--text", text, "--write-media", str(raw)], capture_output=True)
        # Trim the silence at both ends, so a line is heard exactly when its caption appears.
        cut = "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.04"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-af", f"{cut},areverse,{cut},areverse", str(path)], capture_output=True)
    else: raise RuntimeError("no speech for: " + text)
    return path, clip_length(path)

def clip_length(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]))

N = {
 "problem": "In January 2023, frost damaged the mustard crop across Mahendragarh, in Haryana. A light irrigation that evening can protect a crop, but only if the farmer knows in time.",
 "meet": "Meet Khet Rakhwala. It guards your field at night. There is one big button, in Hindi. The farmer just talks.",
 "red": "Red means frost tonight. One line says what to do. Tonight is actually mild, so this is a replay of real weather from January 2023.",
 "sources": "Every measure links to its source. And this is what Strands Agents did for that question. The model chose the advice tool, and a hook checked its choice.",
 "bell": "Tap once, and the app checks your field every evening. It sends a notification only when there is a risk. Another button shares the warning with neighbours, on WhatsApp.",
 "arch": "It is built on Strands Agents, the open source agent SDK from AWS, with a small model running on this laptop. The model understands the farmer, and chooses the tools. A hook checks each call. And plain, tested Python code decides when frost is likely.",
 "end": "It needs no API keys. Just a warning the farmer can act on, the same evening. This is Khet Rakhwala, the night guard for your field.",
}
F = {"on": "मैं हिसार के पास हूँ, दो एकड़ सरसों है, फूल आ रहे हैं", "yes": "हाँ, सही है", "potato": "आलू के लिए क्या करूँ?"}
for t in N.values(): clip(NARRATOR, t)
for t in F.values(): clip(FARMER, t)

audio, cuts, shots, changes = [], [], [], []
with sync_playwright() as p:
    proc = subprocess.Popen([CHROME, "--remote-debugging-port=9355", "--user-data-dir=" + tempfile.mkdtemp(), "--no-first-run", "--no-default-browser-check", "--autoplay-policy=no-user-gesture-required", "--use-fake-ui-for-media-stream", "--window-size=1940,1160", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding", "about:blank"])
    try:
        for _ in range(60):
            try: urllib.request.urlopen("http://127.0.0.1:9355/json/version", timeout=1); break
            except OSError: time.sleep(0.5)
        ctx = p.chromium.connect_over_cdp("http://127.0.0.1:9355").contexts[0]
        ctx.grant_permissions(["microphone", "notifications"], origin=U)
        ctx.add_init_script(INIT)
        pg = ctx.new_page(); pg.set_viewport_size({"width": 1920, "height": 1080})
        pg.route("**/stage", lambda r: r.fulfill(body=(HERE / "stage.html").read_text(encoding="utf-8"), content_type="text/html"))
        pg.goto(U + "/stage"); app = next(f for f in pg.frames if f != pg.main_frame)
        idle = "document.querySelector('#mic').dataset.state==='idle'"
        app.wait_for_function(idle)
        pg.evaluate("document.fonts.ready")
        app.add_style_tag(content="*{scrollbar-width:none}")
        cdp = ctx.new_cdp_session(pg)
        def frame(e):
            f = frames / f"{len(shots):06d}.jpg"; f.write_bytes(base64.b64decode(e["data"])); shots.append((e["metadata"]["timestamp"], f.name))
            cdp.send("Page.screencastFrameAck", {"sessionId": e["sessionId"]})
        cdp.on("Page.screencastFrame", frame)
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "maxWidth": 1920, "maxHeight": 1080})
        pause = lambda s: pg.wait_for_timeout(int(s * 1000))
        def play(voice, text, wait=True):
            path, d = clip(voice, text); audio.append((time.time(), str(path)))
            if wait: pause(d + 0.25)
            return d
        def caption(who, hi="", en=""):
            changes.append(time.time()); pg.evaluate("([w,h,e])=>{who.textContent=w;hi.textContent=h;en.textContent=e}", [who, hi, en])
        def slide(name):
            changes.append(time.time()); pg.evaluate("n=>document.querySelectorAll('.slide').forEach(s=>s.hidden=s.id!=='s-'+n)", name)
        def narrate(key): play(NARRATOR, N[key])
        def settle():
            """Wait for the app, cut the wait and state its real length."""
            t = time.time(); pg.evaluate("wait.hidden=false;wait.textContent='Local model is working (wait shortened)'")
            pause(1.6); app.wait_for_function(idle, timeout=180000); end = time.time()
            cuts.append((t + 1.5, end)); pg.evaluate("s=>wait.textContent='Wait shortened. Real time on this laptop: '+s+' s'", round(end - t))
        def app_says(en):
            app.wait_for_function("said.length>0", timeout=10000); pause(0.2)
            text = " ".join(app.evaluate("said.splice(0)")); a = time.time(); clip(APP, text); b = time.time()
            if b - a > 0.3: cuts.append((a, b))
            caption("Khet Rakhwala says", text, en); play(APP, text); pg.evaluate("wait.hidden=true"); print("APP:", text)
        def farmer(key, en):
            path, d = clip(FARMER, F[key]); pg.evaluate("d=>{window.farmerClip=d;window.clipStarted=0}", base64.b64encode(path.read_bytes()).decode())
            caption("Farmer says", F[key], en); app.click("#mic")
            pg.wait_for_function("window.clipStarted>0", timeout=15000); audio.append((pg.evaluate("clipStarted"), str(path)))
            pause(d); app.wait_for_function("document.querySelector('#mic').dataset.state!=='listening'", timeout=20000)
            print("HEARD:", *app.evaluate("heard.splice(0)")[-9:], sep="\n   ")

        pause(0.4); narrate("problem")
        slide(None); caption("Khet Rakhwala", "खेत रखवाला", "A frost warning for one field, one crop, spoken in Hindi."); narrate("meet")
        farmer("on", "I am near Hisar, two acres of mustard, it is flowering."); settle()
        assert app.is_visible("#confirm"), app.inner_text("#said")
        app_says("You are near Hisar. The crop is mustard, flowering. Is that right?")
        farmer("yes", "Yes, that is right."); app.wait_for_selector("#alert:not([hidden])"); app.wait_for_function(idle)
        app_says("Careful! Frost is likely tonight. To save the mustard, give a light irrigation now.")
        caption("Tonight", "पाले का खतरा", "Frost risk tonight. Give a light irrigation now. The strip at the top marks this as a replay of real weather."); narrate("red")
        farmer("potato", "What should I do for potato?"); settle()
        app_says("For potato: a light irrigation now. A soluble sulphur spray is also an option, 2 grams per litre of water.")
        caption("Strands Agents", "", "What the agent did for that question:")
        app.click("#open-sources"); pg.evaluate("t=>{trace2.hidden=false;trace2.textContent=t}", app.inner_text("#trace"))
        audio_start = play(NARRATOR, N["sources"], wait=False); pause(audio_start * 0.42)
        app.evaluate("document.querySelector('#sources h3').scrollIntoView({behavior:'smooth',block:'start'})"); pause(audio_start * 0.58 + 0.3)
        app.evaluate("document.querySelector('#sources').close()"); pg.evaluate("trace2.hidden=true")
        app.click("#back")
        caption("Every evening", "रोज़ शाम खबर दें", "A phone notification when frost is likely. One more tap shares it on WhatsApp."); d = play(NARRATOR, N["bell"], wait=False)
        t0 = time.time(); pause(1.2); app.click("#bell"); pause(0.3)
        pause(max(0.2, d + 0.3 - (time.time() - t0))); t = time.time()
        app.wait_for_function(idle, timeout=90000)
        if time.time() - t > 0.5:
            cuts.append((t, time.time())); pg.evaluate("wait.hidden=false;wait.textContent='Wait shortened (first-time notification setup)'")
        assert app.get_attribute("#bell", "aria-pressed") == "true", app.inner_text("#said")
        app_says("All right. If frost is possible on any night, you will be told that evening.")
        slide("arch"); pause(0.3); narrate("arch")
        slide("end"); pause(0.3); narrate("end"); pause(2.5)
        finish = time.time(); cdp.send("Page.stopScreencast"); pause(0.3)
    finally:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)

# Video time is wall-clock time with the waits removed. Every output frame is looked up by
# time, so picture and sound share one clock and no rounding error builds up.
FPS, begin = 30, shots[0][0]
def at(t): return t - begin - sum(min(max(t - a, 0), b - a) for a, b in cuts)
def wall(v):
    t = begin + v
    for a, b in cuts:
        if t >= a: t += b - a
    return t
seconds = at(finish)
out = WORK / "khet-rakhwala-demo.mp4"
cmd = ["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "mjpeg", "-i", "-"]
for _, path in audio: cmd += ["-i", path]
graph = "".join(f"[{i+1}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={int(at(t)*1000)}:all=1[a{i}];" for i, (t, _) in enumerate(audio))
graph += "".join(f"[a{i}]" for i in range(len(audio))) + f"amix=inputs={len(audio)}:normalize=0,volume=1.6,alimiter=limit=0.89:level=0[a]"
cmd += ["-filter_complex", graph, "-map", "0:v", "-map", "[a]", "-vf", "scale=1920:1080:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-t", f"{seconds:.2f}", "-movflags", "+faststart", str(out)]
encoder = subprocess.Popen(cmd, stdin=subprocess.PIPE)
shown, name, data = 0, None, b""
for i in range(int(seconds * FPS)):
    t = wall(i / FPS)
    while shown + 1 < len(shots) and shots[shown + 1][0] <= t: shown += 1
    if shots[shown][1] != name: name = shots[shown][1]; data = (frames / name).read_bytes()
    encoder.stdin.write(data)
encoder.stdin.close()
assert encoder.wait() == 0
clips = [(round(at(t), 2), clip_length(path)) for t, path in audio]
for (a, d), (b, _) in zip(clips, clips[1:]): assert a + d <= b + 0.05, f"voices overlap at {b}"
(WORK / "marks.json").write_text(json.dumps({"audio": clips, "changes": [at(t) for t in changes]}))
print(json.dumps({"video": str(out), "seconds": round(seconds, 1), "cuts": [round(b - a, 1) for a, b in cuts]}))
