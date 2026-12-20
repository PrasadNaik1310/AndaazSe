// Andaaz Se mobile web client. Plain JS, no build step.
// Demo mode uses mock.js; Live mode calls the FastAPI backend under /api/v1.

const $app = document.getElementById("app");
const LS = window.localStorage;

const state = {
  mode: LS.getItem("az.mode") || "demo", // "demo" | "live"
  apiBase: LS.getItem("az.api") || "http://localhost:8000/api/v1",
  speakerName: LS.getItem("az.speakerName") || "Dadi",
  speakerId: LS.getItem("az.speakerId") || "",
  recordingId: null,
  jobId: null,
  audioBlob: null,
  audioUrl: null,
  transcript: null, // {segments: []}
  cues: [],
  rules: [],
  calibrated: {}, // demo: cue_id -> {quantity, unit, calibration_version_id}
  calibIndex: 0,
  recipe: null,
  cooking: null,
  cookIndex: 0,
  evidenceStep: null,
  showEnglish: false,
  stack: ["home"],
};

/* ---------------- helpers ---------------- */

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtMs = (ms) => {
  const s = Math.floor((ms || 0) / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};
const fmtQty = (q, u) => {
  if (q === null || q === undefined) return null;
  const frac = { 0.25: "¼", 0.5: "½", 0.75: "¾", 0.33: "⅓" };
  const n = Number(q);
  const whole = Math.floor(n);
  const rest = Math.round((n - whole) * 100) / 100;
  let txt = frac[rest] ? (whole ? whole + frac[rest] : frac[rest]) : String(Math.round(n * 100) / 100);
  return u ? `${txt} ${u}` : txt;
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const labelChip = (s) => `<span class="chip ${esc(s)}">${esc(s)}</span>`;
const isDemo = () => state.mode === "demo";

function toast(msg, ms = 2600) {
  const t = document.createElement("div");
  t.className = "toast";
  t.textContent = msg;
  document.querySelector(".phone").appendChild(t);
  setTimeout(() => t.remove(), ms);
}

/* ---------------- API ---------------- */

class ApiError extends Error {
  constructor(status, body) {
    const d = body?.detail;
    super(body?.error?.message || (typeof d === "string" ? d : d?.code || (Array.isArray(d) ? d[0]?.msg : null)) || `HTTP ${status}`);
    this.status = status;
    this.body = body;
    this.code = body?.error?.code || body?.detail?.code;
  }
}

async function api(method, path, body, isForm = false) {
  const opts = { method, headers: {} };
  if (body !== undefined) {
    if (isForm) opts.body = body;
    else {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
  }
  let res;
  try {
    res = await fetch(state.apiBase.replace(/\/$/, "") + path, opts);
  } catch (e) {
    throw new ApiError(0, { error: { message: `Can't reach the backend at ${state.apiBase}` } });
  }
  let data = null;
  try { data = await res.json(); } catch (_) {}
  if (!res.ok) throw new ApiError(res.status, data);
  return { status: res.status, data };
}

/* ---------------- audio playback ----------------
   Plays the cook's own audio between start/end ms when we have it (the contract lets the
   client seek within the full recording). Without audio (demo), reads the Hinglish line aloud. */

const player = new Audio();
let stopTimer = null;
let playingKey = null;

function stopAudio() {
  player.pause();
  clearTimeout(stopTimer);
  if (window.speechSynthesis) speechSynthesis.cancel();
  playingKey = null;
  document.querySelectorAll(".playing").forEach((el) => el.classList.remove("playing"));
}

function speak(text, lang = "hi-IN", onend) {
  if (!window.speechSynthesis) return onend && onend();
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = lang;
  u.rate = 0.92;
  const v = speechSynthesis.getVoices().find((v) => v.lang === lang) || speechSynthesis.getVoices().find((v) => v.lang.startsWith(lang.split("-")[0]));
  if (v) u.voice = v;
  u.onend = onend;
  speechSynthesis.speak(u);
}

function playClip(key, startMs, endMs, text, el) {
  if (playingKey === key) return stopAudio();
  stopAudio();
  playingKey = key;
  if (el) el.classList.add("playing");
  const done = () => { if (playingKey === key) stopAudio(); };
  if (state.audioUrl && !isDemo()) {
    player.src = state.audioUrl;
    player.currentTime = (startMs || 0) / 1000;
    player.play().catch(() => speak(text, "hi-IN", done));
    stopTimer = setTimeout(done, Math.max(800, (endMs || startMs + 4000) - startMs));
  } else {
    speak(text, "hi-IN", done);
  }
}

/* ---------------- navigation ---------------- */

function go(screen, replace = false) {
  stopAudio();
  if (replace) state.stack[state.stack.length - 1] = screen;
  else state.stack.push(screen);
  render();
}
function back() {
  stopAudio();
  if (state.stack.length > 1) state.stack.pop();
  render();
}
function home() {
  stopAudio();
  state.stack = ["home"];
  render();
}

const screens = {};

function render() {
  const name = state.stack[state.stack.length - 1];
  const s = screens[name];
  const out = s.view();
  const dark = s.dark ? " cook" : "";
  $app.className = "phone" + dark;
  $app.innerHTML = `
    <div class="banner ${isDemo() ? "" : "live"}">${isDemo() ? "DEMO DATA" : "LIVE · " + esc(state.apiBase)}</div>
    <div class="topbar">
      ${state.stack.length > 1 ? `<button class="iconbtn" data-act="back" aria-label="Back">←</button>` : ""}
      <h1>${out.title || ""}</h1>
      ${out.right || ""}
    </div>
    <div class="screen">${out.body}</div>
    ${out.footer ? `<div class="footer">${out.footer}</div>` : ""}`;
  $app.querySelector('[data-act="back"]')?.addEventListener("click", back);
  s.mount && s.mount();
}

const on = (sel, ev, fn) => $app.querySelectorAll(sel).forEach((el) => el.addEventListener(ev, fn));

/* ---------------- 1. Home ---------------- */

screens.home = {
  view: () => ({
    title: "",
    right: `<button class="iconbtn" data-act="settings" aria-label="Settings">⚙︎</button>`,
    body: `
      <div class="hero">
        <p class="logo">Andaaz Se</p>
        <div class="tag">Record how your family cooks. We turn their words into a recipe, and keep their way of saying it.</div>
        <div class="quote">“Namak thoda sa, mirchi andaaz se…”<br><small>…and now you'll know exactly how much.</small></div>
      </div>
      <label class="field" for="spk">Whose recipe is this?</label>
      <input id="spk" type="text" value="${esc(state.speakerName)}" placeholder="Dadi, Nani, Mummy…" />
      <div class="stack" style="margin-top:16px">
        <div class="card bigchoice" data-act="record"><div class="ic rec">🎙️</div><div><b>Record while they cook</b><span class="muted small">Just talk, in Hinglish, like always</span></div></div>
        <div class="card bigchoice" data-act="upload"><div class="ic up">📁</div><div><b>Upload a voice note</b><span class="muted small">WhatsApp audio, phone recording…</span></div></div>
      </div>
      <div class="section-title">How it works</div>
      <ol class="howitworks">
        <li>We transcribe the cook's voice, word for word.</li>
        <li>We spot the vague bits: “thoda sa”, “ek mutthi”, “andaaz se”.</li>
        <li>You listen and confirm how much they really mean, once.</li>
        <li>You get a recipe with honest labels, and a step-by-step cooking mode.</li>
      </ol>
      <button class="btn secondary" style="margin-top:16px" data-act="sample">▶ ${isDemo() ? "Try with Dadi's gajar ka halwa" : "Load sample recording (live backend)"}</button>`,
  }),
  mount() {
    on("#spk", "input", (e) => { state.speakerName = e.target.value; LS.setItem("az.speakerName", e.target.value); });
    on('[data-act="record"]', "click", () => go("record"));
    on('[data-act="upload"]', "click", () => go("upload"));
    on('[data-act="settings"]', "click", openSettings);
    on('[data-act="sample"]', "click", () => { state.audioBlob = null; state.audioUrl = null; state.seed = !isDemo(); go("processing"); });
  },
};

function openSettings() {
  const bg = document.createElement("div");
  bg.className = "sheet-bg";
  bg.innerHTML = `
    <div class="sheet">
      <h3>Settings</h3>
      <div class="toggle" style="margin:8px 0 4px">
        <button data-m="demo" class="${isDemo() ? "on" : ""}">Demo data</button>
        <button data-m="live" class="${!isDemo() ? "on" : ""}">Live backend</button>
      </div>
      <p class="muted small">Demo works offline. Live talks to the FastAPI server.</p>
      <label class="field">API base URL</label>
      <input id="s-api" type="url" value="${esc(state.apiBase)}" />
      <label class="field">Speaker ID (optional, reuses an existing speaker)</label>
      <input id="s-spk" type="text" value="${esc(state.speakerId)}" placeholder="uuid" />
      <label class="field">Open an existing recording (skip upload)</label>
      <input id="s-rec" type="text" placeholder="recording uuid" />
      <div class="row" style="margin-top:16px">
        <button class="btn secondary" id="s-cancel">Close</button>
        <button class="btn" id="s-save">Save</button>
      </div>
      <button class="btn ghost" id="s-health" style="margin-top:6px">Test connection</button>
    </div>`;
  document.querySelector(".phone").appendChild(bg);
  let mode = state.mode;
  bg.querySelectorAll("[data-m]").forEach((b) => b.addEventListener("click", () => {
    mode = b.dataset.m;
    bg.querySelectorAll("[data-m]").forEach((x) => x.classList.toggle("on", x === b));
  }));
  bg.querySelector("#s-cancel").addEventListener("click", () => bg.remove());
  bg.querySelector("#s-health").addEventListener("click", async () => {
    const base = bg.querySelector("#s-api").value.replace(/\/api\/v1\/?$/, "");
    try {
      const r = await fetch(base + "/health");
      toast(r.ok ? "Backend is up ✓" : `Backend answered ${r.status}`);
    } catch (_) { toast("Can't reach " + base); }
  });
  bg.querySelector("#s-save").addEventListener("click", () => {
    state.mode = mode;
    state.apiBase = bg.querySelector("#s-api").value.trim();
    state.speakerId = bg.querySelector("#s-spk").value.trim();
    LS.setItem("az.mode", state.mode);
    LS.setItem("az.api", state.apiBase);
    LS.setItem("az.speakerId", state.speakerId);
    const rec = bg.querySelector("#s-rec").value.trim();
    bg.remove();
    if (rec && !isDemo()) {
      state.recordingId = rec;
      state.jobId = null;
      go("transcript");
    } else render();
  });
}

/* ---------------- 2. Audio recording ---------------- */

const rec = { mr: null, chunks: [], startedAt: 0, elapsed: 0, tick: null, analyser: null, raf: null, stream: null, paused: false };

function recElapsed() {
  return rec.elapsed + (rec.mr && rec.mr.state === "recording" ? Date.now() - rec.startedAt : 0);
}

function stopStream() {
  cancelAnimationFrame(rec.raf);
  clearInterval(rec.tick);
  rec.stream && rec.stream.getTracks().forEach((t) => t.stop());
  rec.stream = null;
}

screens.record = {
  view: () => {
    const st = rec.mr ? rec.mr.state : "inactive";
    const has = !!state.audioBlob && st === "inactive";
    return {
      title: "Record " + esc(state.speakerName || "the cook"),
      body: `
        <div class="recorder">
          <div class="eyebrow">${st === "recording" ? "● Recording" : st === "paused" ? "Paused" : has ? "Recorded" : "Ready"}</div>
          <div class="timer" id="timer">${fmtMs(recElapsed())}</div>
          <div class="wave" id="wave">${"<span></span>".repeat(32)}</div>
          ${st === "inactive" ? `<button class="mic" id="mic" aria-label="Start recording">🎙️</button>` : `
            <div class="row" style="width:100%;margin:26px 0 16px">
              <button class="btn secondary" id="pause">${st === "paused" ? "▶ Resume" : "❚❚ Pause"}</button>
              <button class="btn" id="stop" style="background:var(--chilli)">■ Stop</button>
            </div>`}
          ${has ? `<div class="card" style="width:100%"><div class="eyebrow" style="margin-bottom:8px">Preview</div><audio controls src="${state.audioUrl}"></audio></div>` : ""}
          ${!has && st === "inactive" ? `<div class="tip" style="margin-top:8px">💡 Keep the phone near the stove. Ask them to say each ingredient out loud, even “itna sa”. We'll ask about the amounts later.</div>` : ""}
        </div>`,
      footer: has ? `<div class="row"><button class="btn secondary" id="redo">Record again</button><button class="btn" id="use">Use this ›</button></div>` : "",
    };
  },
  mount() {
    on("#mic", "click", startRecording);
    on("#pause", "click", () => {
      if (rec.mr.state === "recording") { rec.mr.pause(); rec.elapsed += Date.now() - rec.startedAt; }
      else { rec.mr.resume(); rec.startedAt = Date.now(); }
      render();
    });
    on("#stop", "click", () => {
      if (rec.mr.state === "recording") rec.elapsed += Date.now() - rec.startedAt;
      rec.mr.stop();
    });
    on("#redo", "click", () => { state.audioBlob = null; state.audioUrl = null; rec.elapsed = 0; rec.mr = null; render(); });
    on("#use", "click", () => go("processing"));
    if (rec.mr && rec.mr.state !== "inactive") {
      clearInterval(rec.tick);
      rec.tick = setInterval(() => { const t = document.getElementById("timer"); if (t) t.textContent = fmtMs(recElapsed()); }, 250);
      drawWave();
    }
  },
};

async function startRecording() {
  if (!navigator.mediaDevices?.getUserMedia) return toast("This browser can't record. Try Chrome, on localhost.");
  try {
    rec.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    return toast("Microphone permission was denied.");
  }
  rec.chunks = [];
  rec.elapsed = 0;
  rec.mr = new MediaRecorder(rec.stream);
  rec.mr.ondataavailable = (e) => e.data.size && rec.chunks.push(e.data);
  rec.mr.onstop = () => {
    state.audioBlob = new File([new Blob(rec.chunks, { type: rec.mr.mimeType || "audio/webm" })],
      `recording.${(rec.mr.mimeType || "audio/webm").includes("mp4") ? "m4a" : "webm"}`, { type: rec.mr.mimeType || "audio/webm" });
    state.audioUrl = URL.createObjectURL(state.audioBlob);
    stopStream();
    render();
  };
  const ctx = new (window.AudioContext || window.webkitAudioContext)();
  rec.analyser = ctx.createAnalyser();
  rec.analyser.fftSize = 64;
  ctx.createMediaStreamSource(rec.stream).connect(rec.analyser);
  rec.mr.start(1000);
  rec.startedAt = Date.now();
  render();
}

function drawWave() {
  const data = new Uint8Array(32);
  const loop = () => {
    const bars = document.querySelectorAll("#wave span");
    if (!bars.length || !rec.analyser) return;
    rec.analyser.getByteFrequencyData(data);
    const live = rec.mr && rec.mr.state === "recording";
    bars.forEach((b, i) => (b.style.height = (live ? 6 + (data[i] / 255) * 54 : 6) + "px"));
    rec.raf = requestAnimationFrame(loop);
  };
  loop();
}

/* ---------------- 3. Audio upload ---------------- */

screens.upload = {
  view: () => ({
    title: "Upload a recording",
    body: `
      <label class="dropzone" style="display:block">
        <input type="file" id="file" accept="audio/*" hidden />
        <div class="big">🎧</div>
        <b>${state.audioBlob ? esc(state.audioBlob.name) : "Choose an audio file"}</b>
        <div class="muted small" style="margin-top:4px">${state.audioBlob ? (state.audioBlob.size / 1024 / 1024).toFixed(2) + " MB · tap to change" : "mp3, m4a, wav, ogg, webm"}</div>
      </label>
      ${state.audioUrl ? `<div class="card" style="margin-top:14px"><div class="eyebrow" style="margin-bottom:8px">Preview</div><audio controls src="${state.audioUrl}"></audio></div>` : ""}
      <label class="field" for="spk2">Who is speaking?</label>
      <input id="spk2" type="text" value="${esc(state.speakerName)}" />
      <p class="muted small">One recording, one cook. Calibrations are saved per cook, so “thoda sa” for ${esc(state.speakerName || "Dadi")} stays ${esc(state.speakerName || "Dadi")}'s.</p>`,
    footer: `<button class="btn" id="go" ${state.audioBlob ? "" : "disabled"}>Upload and transcribe ›</button>`,
  }),
  mount() {
    on("#file", "change", (e) => {
      const f = e.target.files[0];
      if (!f) return;
      state.audioBlob = f;
      state.audioUrl = URL.createObjectURL(f);
      render();
    });
    on("#spk2", "input", (e) => { state.speakerName = e.target.value; LS.setItem("az.speakerName", e.target.value); });
    on("#go", "click", () => go("processing"));
  },
};

/* ---------------- 4. Processing ---------------- */

const STAGES = [
  ["UPLOAD", "Uploading audio", "Sending the recording safely"],
  ["AUDIO_VALIDATION", "Checking audio", "Format and length"],
  ["TRANSCRIPTION", "Transcribing Hinglish", "Every word, as it was said"],
  ["CUE_DETECTION", "Finding vague amounts", "thoda sa, mutthi bhar, andaaz se…"],
];
const proc = { stage: 0, progress: 0, error: null, running: false };

screens.processing = {
  view: () => ({
    title: "Working on it",
    body: `
      <div class="pot">🍲</div>
      <h2 class="center">${proc.error ? "Something went wrong" : proc.stage >= STAGES.length ? "Ready!" : "Listening to " + esc(state.speakerName || "the cook") + "…"}</h2>
      <p class="center muted small">${proc.error ? esc(proc.error) : "This usually takes under a minute."}</p>
      <div class="progress" style="margin:16px 0 8px"><div style="width:${proc.progress}%"></div></div>
      <div class="muted small center">${proc.progress}%</div>
      <ul class="stages" style="margin-top:12px">
        ${STAGES.map(([k, t, d], i) => {
          const cls = proc.error && i === proc.stage ? "failed" : i < proc.stage ? "done" : i === proc.stage ? "active" : "";
          return `<li class="${cls}"><span class="dot">${cls === "done" ? "✓" : cls === "failed" ? "!" : cls === "active" ? "◌" : i + 1}</span><div><b>${t}</b><div class="muted small">${d}</div></div></li>`;
        }).join("")}
      </ul>`,
    footer: proc.error
      ? `<div class="row"><button class="btn secondary" id="retry">Try again</button><button class="btn" id="demo">Use demo data</button></div>`
      : proc.stage >= STAGES.length ? `<button class="btn" id="next">See the transcript ›</button>` : "",
  }),
  mount() {
    on("#next", "click", () => go("transcript", true));
    on("#retry", "click", () => { proc.running = false; runProcessing(); });
    on("#demo", "click", () => { state.mode = "demo"; LS.setItem("az.mode", "demo"); proc.running = false; runProcessing(); });
    if (!proc.running) runProcessing();
  },
};

function setProc(stage, progress, error = null) {
  Object.assign(proc, { stage, progress: Math.round(progress), error });
  if (state.stack[state.stack.length - 1] === "processing") render();
}

async function runProcessing() {
  proc.running = true;
  state.transcript = null; state.cues = []; state.recipe = null; state.cooking = null; state.calibrated = {}; state.calibIndex = 0;
  setProc(0, 0);
  if (isDemo()) {
    state.recordingId = MOCK.RID;
    for (let i = 0; i < STAGES.length; i++) {
      for (let p = 0; p < 4; p++) { setProc(i, (i * 4 + p) * (100 / (STAGES.length * 4))); await sleep(280); }
    }
    setProc(STAGES.length, 100);
    proc.running = false;
    return;
  }
  try {
    if (state.seed) {
      // Sample recording seeded in the database: no S3 / Transcribe needed.
      const { data } = await api("POST", "/demo/seed" + (state.speakerId ? `?speaker_id=${state.speakerId}` : ""));
      state.speakerId = data.speaker_id;
      state.recordingId = data.recording_id;
      LS.setItem("az.speakerId", state.speakerId);
      state.audioBlob = null; state.audioUrl = null;
      for (let i = 0; i < 3; i++) { setProc(i, 10 + i * 25); await sleep(400); }
    } else {
      if (!state.audioBlob) throw new Error("Record or upload audio first, or use demo data.");
      await ensureSpeaker();
      // 1. presigned upload (Prasad's flow): create -> PUT to S3 -> complete
      const type = (state.audioBlob.type || "audio/webm").split(";")[0].toLowerCase();
      const ext = { "audio/webm": "webm", "audio/mp4": "m4a", "audio/x-m4a": "m4a", "audio/mpeg": "mp3", "audio/mp3": "mp3",
        "audio/wav": "wav", "audio/x-wav": "wav", "audio/wave": "wav", "audio/ogg": "ogg", "audio/aac": "aac" }[type] || "webm";
      const filename = `recording.${ext}`;
      const { data: up } = await api("POST", "/recordings", {
        speaker_id: state.speakerId, filename, content_type: type, file_size_bytes: state.audioBlob.size,
      });
      state.recordingId = up.recording_id;
      setProc(0, 10);
      const headers = { ...up.upload_headers };
      delete headers["Content-Length"]; // browsers set this themselves
      let put;
      try {
        put = await fetch(up.upload_url, { method: "PUT", headers, body: state.audioBlob });
      } catch (_) {
        throw new Error("Upload to S3 was blocked. The bucket needs a CORS rule allowing PUT from http://localhost:5173.");
      }
      if (!put.ok) throw new Error(`S3 upload failed (${put.status})`);
      setProc(1, 25);
      await api("POST", `/recordings/${state.recordingId}/complete`);
      // 2. transcription with AWS Transcribe, poll until segments are stored
      setProc(2, 35);
      await api("POST", `/recordings/${state.recordingId}/transcribe`);
      for (let i = 0; ; i++) {
        if (i > 200) throw new Error("Transcription is taking too long");
        const { data: t } = await api("GET", `/recordings/${state.recordingId}/transcription`);
        if (t.status === "COMPLETED") break;
        if (t.status === "FAILED") throw new Error(t.failure_reason || "Transcription failed");
        setProc(2, Math.min(75, 35 + i * 2));
        await sleep(3000);
      }
    }
    // 3. cue detection (idempotent)
    setProc(3, 85);
    await api("POST", `/recordings/${state.recordingId}/cues/detect`);
    state.seed = false;
    setProc(STAGES.length, 100);
  } catch (e) {
    setProc(proc.stage, proc.progress, e.message);
  }
  proc.running = false;
}

async function ensureSpeaker() {
  if (state.speakerId) {
    try { await api("GET", `/speakers/${state.speakerId}`); return; } catch (e) { if (e.status !== 404) throw e; }
  }
  const { data } = await api("POST", "/speakers", { display_name: state.speakerName || "Dadi" });
  state.speakerId = data.speaker_id;
  LS.setItem("az.speakerId", state.speakerId);
}

/* ---------------- data loaders ---------------- */

async function loadTranscript() {
  if (state.transcript) return;
  if (isDemo()) { state.transcript = { segments: MOCK.segments }; return; }
  const { data } = await api("GET", `/recordings/${state.recordingId}/transcript`);
  state.transcript = data;
}

async function loadCues() {
  if (isDemo()) {
    state.cues = MOCK.cues.map((c) => state.calibrated[c.cue_id] ? { ...c, status: "CALIBRATED", calibration_version_id: state.calibrated[c.cue_id].calibration_version_id } : c);
    state.rules = MOCK.rules;
    return;
  }
  // detect is idempotent, so this also covers a pipeline that hasn't run cue detection yet
  const { data } = await api("POST", `/recordings/${state.recordingId}/cues/detect`);
  state.cues = data.cues || [];
  state.cueDetectionMessage = data.message;
  if (state.speakerId) {
    try { state.rules = (await api("GET", `/speakers/${state.speakerId}/calibrations`)).data.rules; } catch (_) { state.rules = []; }
  }
}

function segFor(id) {
  return (state.transcript?.segments || []).find((s) => s.id === id);
}

function highlight(text, segId) {
  let html = esc(text);
  const phrases = state.cues.filter((c) => c.transcript_segment_id === segId).map((c) => c.phrase).sort((a, b) => b.length - a.length);
  for (const p of phrases) {
    const re = new RegExp("(" + esc(p).replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "i");
    html = html.replace(re, '<mark class="cue">$1</mark>');
  }
  return html;
}

function withLoading(screen, loader) {
  screen._loaded = false;
  screen._error = null;
  loader().then(() => { screen._loaded = true; render(); }).catch((e) => { screen._error = e.message; render(); });
}
function loadingBody(screen) {
  if (screen._error) return `<div class="empty">⚠️<br>${esc(screen._error)}<br><br><button class="btn small" id="todemo">Switch to demo data</button></div>`;
  return `<div class="empty"><div class="pot">🍲</div>Loading…</div>`;
}
function mountLoading() {
  on("#todemo", "click", () => { state.mode = "demo"; LS.setItem("az.mode", "demo"); state.recordingId = MOCK.RID; state.transcript = null; home(); go("transcript"); });
}

/* ---------------- 5. Transcript ---------------- */

screens.transcript = {
  view() {
    if (!this._loaded) return { title: "Transcript", body: loadingBody(this) };
    const segs = state.transcript.segments || [];
    return {
      title: "Transcript",
      right: `<div class="toggle"><button data-l="hi" class="${state.showEnglish ? "" : "on"}">Hinglish</button><button data-l="en" class="${state.showEnglish ? "on" : ""}">+ English</button></div>`,
      body: `
        <p class="muted small" style="margin-top:0">${segs.length} segments · ${state.cues.length} vague amounts <mark class="cue">highlighted</mark>. Tap ▶ to hear that moment.</p>
        ${segs.map((s) => `
          <div class="seg" data-seg="${esc(s.id)}">
            <button class="play" data-play="${esc(s.id)}" aria-label="Play">▶</button>
            <div>
              <div class="ts">${fmtMs(s.start_ms)} – ${fmtMs(s.end_ms)}</div>
              <div class="txt">${highlight(s.original_text, s.id)}</div>
              ${state.showEnglish && s.normalized_text ? `<div class="en">${esc(s.normalized_text)}</div>` : ""}
            </div>
          </div>`).join("")}`,
      footer: `<button class="btn" id="next">Review ${state.cues.length} vague amounts ›</button>`,
    };
  },
  mount() {
    if (!this._loaded && !this._error && !this._pending) {
      this._pending = true;
      withLoading(this, async () => { await loadTranscript(); await loadCues(); this._pending = false; });
      return;
    }
    mountLoading();
    on("[data-l]", "click", (e) => { state.showEnglish = e.target.dataset.l === "en"; render(); });
    on("[data-play]", "click", (e) => {
      const s = segFor(e.currentTarget.dataset.play);
      playClip(s.id, s.start_ms, s.end_ms, s.original_text, e.currentTarget.closest(".seg"));
    });
    on("#next", "click", () => go("ambiguity"));
  },
};

/* ---------------- 6. Ambiguity detection ---------------- */

const CATEGORY = {
  SUBJECTIVE_QUANTITY: "Vague amount",
  APPROXIMATE_QUANTITY: "Approximate amount",
  DEICTIC_QUANTITY: "Shown, not said",
  TO_TASTE: "To taste",
  JUDGEMENT: "By feel",
  TIME: "Vague time",
};

screens.ambiguity = {
  view() {
    if (!this._loaded) return { title: "Vague amounts", body: loadingBody(this) };
    const open = state.cues.filter((c) => c.status !== "CALIBRATED").length;
    return {
      title: "Vague amounts",
      body: `
        <h2>${esc(state.speakerName || "The cook")} cooks <i>andaaz se</i>.</h2>
        <p class="muted" style="margin-top:0">These phrases have no fixed amount. We won't guess them. You tell us once, and we remember it for ${esc(state.speakerName || "this cook")}.</p>
        <div class="stats">
          <div class="stat"><b>${state.cues.length}</b><span class="small muted">found</span></div>
          <div class="stat"><b>${state.cues.length - open}</b><span class="small muted">calibrated</span></div>
          <div class="stat"><b>${open}</b><span class="small muted">open</span></div>
        </div>
        <div class="stack" style="margin-top:16px">
        ${state.cues.map((c, i) => {
          const s = segFor(c.transcript_segment_id);
          const prev = priorRule(c);
          return `
          <div class="card cue-card">
            <button class="play" data-play="${esc(c.cue_id)}" aria-label="Play">▶</button>
            <div style="flex:1">
              <div class="row" style="justify-content:space-between"><span class="cue-phrase">“${esc(c.phrase)}”</span>${labelChip(c.status)}</div>
              <div class="small" style="margin:4px 0">${s ? highlight(s.original_text, s.id) : ""}</div>
              <div class="muted small">${esc(CATEGORY[c.category] || c.category)}${c.ingredient ? " · <b>" + esc(c.ingredient) + "</b>" : ""}${c.context ? " · " + esc(c.context) : ""}${s ? " · " + fmtMs(s.start_ms) : ""}</div>
              ${prev && c.status !== "CALIBRATED" ? `<div class="small" style="margin-top:6px;color:var(--leaf)">✓ Known from before: ${esc(fmtQty(prev.quantity, prev.unit))}</div>` : ""}
              ${c.status !== "CALIBRATED" ? `<button class="link" data-cal="${i}" style="margin-top:8px">Calibrate this ›</button>` : ""}
            </div>
          </div>`;
        }).join("")}
        </div>
        ${state.cues.length === 0 ? `<div class="empty">${esc(state.cueDetectionMessage || "No ambiguous instructions detected.")}</div>` : ""}`,
      footer: open
        ? `<div class="row"><button class="btn secondary" id="skip">Skip for now</button><button class="btn" id="cal">Calibrate ${open} ›</button></div>`
        : `<button class="btn" id="skip">Build the recipe ›</button>`,
    };
  },
  mount() {
    if (!this._loaded && !this._error && !this._pending) {
      this._pending = true;
      withLoading(this, async () => { if (!state.transcript) await loadTranscript(); await loadCues(); this._pending = false; });
      return;
    }
    mountLoading();
    on("[data-play]", "click", (e) => {
      const c = state.cues.find((x) => x.cue_id === e.currentTarget.dataset.play);
      const s = segFor(c.transcript_segment_id);
      if (s) playClip(c.cue_id, s.start_ms, s.end_ms, s.original_text, e.currentTarget.closest(".card"));
    });
    on("[data-cal]", "click", (e) => { state.calibIndex = Number(e.currentTarget.dataset.cal); go("calibration"); });
    on("#cal", "click", () => { state.calibIndex = state.cues.findIndex((c) => c.status !== "CALIBRATED"); go("calibration"); });
    on("#skip", "click", () => { screens.recipe._loaded = false; go("recipe"); });
  },
  onShow() { this._loaded = false; this._pending = false; },
};

function priorRule(c) {
  return state.rules.find((r) => r.phrase_key === c.phrase_key && r.ingredient_key === c.ingredient && (r.context_key || null) === (c.context || null))
    || state.rules.find((r) => r.phrase_key === c.phrase_key && r.ingredient_key === c.ingredient);
}

/* ---------------- 7. Calibration ---------------- */

const UNITS = ["pinch", "tsp", "tbsp", "cup", "g", "ml", "piece", "katori"];
const draft = { quantity: "", unit: "tsp", ingredient: "" };

screens.calibration = {
  view() {
    const c = state.cues[state.calibIndex];
    if (!c) return { title: "Calibrate", body: `<div class="empty">All done.</div>` };
    const s = segFor(c.transcript_segment_id);
    const prev = priorRule(c);
    if (draft._for !== c.cue_id) {
      draft._for = c.cue_id;
      draft.ingredient = c.ingredient || "";
      draft.quantity = prev ? String(prev.quantity ?? "") : "";
      draft.unit = prev?.unit || (c.phrase_key === "chutki_bhar" ? "pinch" : c.phrase_key === "mutthi_bhar" ? "g" : "tsp");
    }
    return {
      title: `Calibrate ${state.calibIndex + 1} of ${state.cues.length}`,
      body: `
        <div class="dots">${state.cues.map((x, i) => `<i class="${i === state.calibIndex ? "on" : x.status === "CALIBRATED" ? "done" : ""}"></i>`).join("")}</div>
        <div class="card">
          <div class="eyebrow center">${esc(state.speakerName || "The cook")} said</div>
          <div class="calib-quote">“${s ? highlight(s.original_text, s.id) : esc(c.phrase)}”</div>
          <div class="center"><button class="play lg" id="play" aria-label="Play clip">▶</button><div class="muted small" style="margin-top:6px">${s ? fmtMs(s.start_ms) + " – " + fmtMs(s.end_ms) : ""}</div></div>
        </div>
        ${prev ? `<div class="prev" style="margin-top:12px">✓ <b>Previously calibrated</b>: “${esc(c.phrase)} ${esc(prev.ingredient_key)}” = <b>${esc(fmtQty(prev.quantity, prev.unit))}</b> <span class="muted">(version ${prev.version})</span></div>` : ""}
        <h3 style="margin-top:18px">How much is “${esc(c.phrase)}” of <span style="color:var(--saffron-dark)">${esc(c.ingredient || "this")}</span>?</h3>
        <p class="muted small" style="margin-top:0">Ask ${esc(state.speakerName || "them")} to show you, then measure it.</p>
        ${!c.ingredient ? `<label class="field">Ingredient</label><input id="ing" type="text" value="${esc(draft.ingredient)}" placeholder="e.g. namak" />` : ""}
        <div class="qty-row" style="margin:10px 0 12px">
          <button id="minus">−</button><input id="qty" type="number" inputmode="decimal" min="0" step="0.25" value="${esc(draft.quantity)}" placeholder="0" /><button id="plus">+</button>
        </div>
        <div class="units">${UNITS.map((u) => `<button data-u="${u}" class="${draft.unit === u ? "on" : ""}">${u}</button>`).join("")}</div>`,
      footer: `<div class="row"><button class="btn secondary" id="skip">Skip, keep approximate</button><button class="btn" id="ok">Confirm ✓</button></div>`,
    };
  },
  mount() {
    const c = state.cues[state.calibIndex];
    if (!c) return;
    const s = segFor(c.transcript_segment_id);
    on("#play", "click", (e) => s && playClip(c.cue_id, s.start_ms, s.end_ms, s.original_text, e.currentTarget));
    on("#qty", "input", (e) => (draft.quantity = e.target.value));
    on("#ing", "input", (e) => (draft.ingredient = e.target.value));
    const step = (d) => { const v = Math.max(0, (Number(draft.quantity) || 0) + d); draft.quantity = String(v); document.getElementById("qty").value = v; };
    on("#minus", "click", () => step(draft.unit === "g" || draft.unit === "ml" ? -5 : -0.25));
    on("#plus", "click", () => step(draft.unit === "g" || draft.unit === "ml" ? 5 : 0.25));
    on("[data-u]", "click", (e) => { draft.unit = e.target.dataset.u; render(); });
    on("#skip", "click", nextCue);
    on("#ok", "click", () => submitCalibration(c));
  },
};

function nextCue() {
  const next = state.cues.findIndex((c, i) => i > state.calibIndex && c.status !== "CALIBRATED");
  if (next >= 0) { state.calibIndex = next; render(); }
  else { screens.recipe._loaded = false; go("recipe", true); }
}

async function submitCalibration(c) {
  const quantity = Number(draft.quantity);
  if (!draft.quantity || isNaN(quantity) || quantity <= 0) return toast("Enter how much it was.");
  const ingredient = (draft.ingredient || c.ingredient || "").trim();
  if (!ingredient) return toast("Which ingredient was it?");
  if (isDemo()) {
    const prev = priorRule(c);
    if (prev && (Number(prev.quantity) !== quantity || prev.unit !== draft.unit)) {
      return showConflict(c, { calibration_rule_id: prev.calibration_rule_id, current_version: prev.version,
        existing: { quantity: prev.quantity, unit: prev.unit }, proposed: { quantity, unit: draft.unit } });
    }
    markCalibrated(c, { quantity, unit: draft.unit, calibration_version_id: prev?.calibration_version_id || "ver-" + c.cue_id, version: prev?.version || 1 });
    return;
  }
  try {
    const { data } = await api("POST", `/cues/${c.cue_id}/calibration`, { ingredient, quantity, unit: draft.unit, context_key: c.context || null });
    markCalibrated(c, data);
  } catch (e) {
    if (e.code === "CALIBRATION_CONFLICT") return showConflict(c, e.body.error.details);
    toast(e.message);
  }
}

function markCalibrated(c, v) {
  state.calibrated[c.cue_id] = { quantity: v.quantity, unit: v.unit, calibration_version_id: v.calibration_version_id };
  c.status = "CALIBRATED";
  c.calibration_version_id = v.calibration_version_id;
  toast(`Saved: ${c.phrase} ${c.ingredient || ""} = ${fmtQty(v.quantity, v.unit)} (v${v.version || 1})`);
  nextCue();
}

function showConflict(c, d) {
  const bg = document.createElement("div");
  bg.className = "sheet-bg";
  const who = esc(state.speakerName || "the cook");
  bg.innerHTML = `
    <div class="sheet">
      <div class="eyebrow">Different from last time</div>
      <h3 style="margin-top:6px">Last time, ${who}'s “${esc(c.phrase)} ${esc(c.ingredient || "")}” was ${esc(fmtQty(d.existing.quantity, d.existing.unit))}.</h3>
      <p class="muted">You entered ${esc(fmtQty(d.proposed.quantity, d.proposed.unit))}. Old versions are never deleted, so you can always see the history.</p>
      <div class="stack">
        <button class="btn secondary" id="keep">Keep ${esc(fmtQty(d.existing.quantity, d.existing.unit))} (version ${d.current_version})</button>
        <button class="btn" id="upd">Save ${esc(fmtQty(d.proposed.quantity, d.proposed.unit))} as version ${d.current_version + 1}</button>
      </div>
    </div>`;
  document.querySelector(".phone").appendChild(bg);
  bg.querySelector("#keep").addEventListener("click", () => {
    bg.remove();
    const prev = priorRule(c);
    markCalibrated(c, { quantity: d.existing.quantity, unit: d.existing.unit, calibration_version_id: prev?.calibration_version_id || "kept", version: d.current_version });
  });
  bg.querySelector("#upd").addEventListener("click", async () => {
    bg.remove();
    if (isDemo()) {
      const r = state.rules.find((x) => x.calibration_rule_id === d.calibration_rule_id);
      if (r) Object.assign(r, { quantity: d.proposed.quantity, unit: d.proposed.unit, version: d.current_version + 1, calibration_version_id: r.calibration_rule_id + "-v" + (d.current_version + 1) });
      return markCalibrated(c, { quantity: d.proposed.quantity, unit: d.proposed.unit, calibration_version_id: r?.calibration_version_id, version: d.current_version + 1 });
    }
    try {
      const { data } = await api("POST", `/calibration-rules/${d.calibration_rule_id}/versions`, {
        quantity: d.proposed.quantity, unit: d.proposed.unit, expected_current_version: d.current_version, confirm_update: true,
      });
      // the rule now matches, so this links the cue to the new version
      const { data: linked } = await api("POST", `/cues/${c.cue_id}/calibration`, { ingredient: c.ingredient, quantity: d.proposed.quantity, unit: d.proposed.unit, context_key: c.context || null });
      markCalibrated(c, { ...linked, version: data.version });
    } catch (e) { toast(e.message); }
  });
}

/* ---------------- 8. Recipe ---------------- */

async function loadRecipe() {
  if (isDemo()) {
    await sleep(500);
    const r = MOCK.recipe(state.calibrated);
    state.recipe = r;
    state.cooking = { recipe_id: r.recipe_id, title: r.title, steps: r._cooking };
    return;
  }
  let accepted;
  try {
    accepted = (await api("POST", `/recordings/${state.recordingId}/recipe?regenerate=true`)).data;
  } catch (e) {
    if (e.code !== "INVALID_STATE") throw e;
    accepted = (await api("POST", `/recordings/${state.recordingId}/recipe`)).data;
  }
  for (let i = 0; i < 120; i++) {
    const { data } = await api("GET", `/recipes/${accepted.recipe_id}`);
    if (data.status === "COMPLETED") { state.recipe = data; break; }
    if (data.status === "FAILED") throw new Error("Recipe generation failed");
    await sleep(1000);
  }
  if (!state.recipe) throw new Error("Recipe is taking too long");
  state.cooking = (await api("GET", `/recipes/${state.recipe.recipe_id}/cooking-mode`)).data;
}

screens.recipe = {
  view() {
    if (!this._loaded) return { title: "Recipe", body: this._error ? loadingBody(this) : `<div class="empty"><div class="pot">🍲</div>Putting the recipe together…</div>` };
    const r = state.recipe;
    const counts = {};
    r.ingredients.forEach((i) => (counts[i.calibration_status] = (counts[i.calibration_status] || 0) + 1));
    return {
      title: "Recipe",
      body: `
        <div class="eyebrow">From ${esc(state.speakerName || "the cook")}'s own words</div>
        <h2>${esc(r.title)}</h2>
        <div class="legend">${Object.entries(counts).map(([k, v]) => `<span class="chip ${k}">${v} ${k}</span>`).join("")}</div>
        <div class="section-title">Ingredients</div>
        <div class="card" style="padding:4px 16px">
          ${r.ingredients.map((i) => {
            const q = fmtQty(i.quantity, i.unit);
            const cue = state.cues.find((c) => c.ingredient === i.ingredient);
            return `<div class="ing"><span class="name">${esc(i.ingredient)}</span>
              <span class="qty ${q ? "" : "none"}">${q ? esc(q) : cue ? "“" + esc(cue.phrase) + "”" : "not said"}</span>${labelChip(i.calibration_status)}</div>`;
          }).join("")}
        </div>
        <p class="muted small">${labelChip("CALIBRATED")} confirmed by you · ${labelChip("STATED")} said out loud · ${labelChip("APPROXIMATE")} vague, not measured yet · ${labelChip("UNRESOLVED")} shown with hands, not said. We never make up an amount.</p>
        <div class="section-title">Steps</div>
        ${r.steps.map((s) => `
          <div class="step"><span class="n">${s.step_number}</span>
            <div style="flex:1">
              <div>${esc(s.instruction)}</div>
              ${s.visual_checkpoint ? `<div class="small" style="margin-top:4px">👀 ${esc(s.visual_checkpoint)}</div>` : ""}
              <button class="link" data-ev="${esc(s.step_id)}" style="margin-top:6px">🔊 What ${esc(state.speakerName || "the cook")} said ›</button>
            </div>
          </div>`).join("")}`,
      footer: `<div class="row">${state.cues.some((c) => c.status !== "CALIBRATED") ? `<button class="btn secondary" id="cal">Calibrate</button>` : ""}<button class="btn" id="cook">Start cooking ›</button></div>`,
    };
  },
  mount() {
    if (!this._loaded && !this._error && !this._pending) {
      this._pending = true;
      loadRecipe().then(() => { this._loaded = true; this._pending = false; render(); })
        .catch((e) => { this._error = e.message; this._pending = false; render(); });
      return;
    }
    mountLoading();
    on("[data-ev]", "click", (e) => { state.evidenceStep = e.currentTarget.dataset.ev; go("evidence"); });
    on("#cook", "click", () => { state.cookIndex = 0; go("cooking"); });
    on("#cal", "click", () => { state.calibIndex = Math.max(0, state.cues.findIndex((c) => c.status !== "CALIBRATED")); go("calibration"); });
  },
};

/* ---------------- 9. Cooking mode ---------------- */

let autoRead = false;

screens.cooking = {
  dark: true,
  view() {
    const steps = state.cooking?.steps || [];
    const s = steps[state.cookIndex];
    if (!s) return { title: "Cooking mode", body: `<div class="empty">No steps.</div>` };
    const last = state.cookIndex === steps.length - 1;
    return {
      title: `Step ${s.position} of ${s.total_steps}`,
      right: `<button class="iconbtn" id="read" aria-label="Read aloud">🔊</button>`,
      body: `
        <div class="progress"><div style="width:${((state.cookIndex + 1) / steps.length) * 100}%"></div></div>
        <div class="instr">${esc(s.instruction)}</div>
        ${s.amounts?.length ? `<div style="margin-bottom:14px">${s.amounts.map((a) => `<div class="amt"><b style="text-transform:capitalize">${esc(a.ingredient)}</b><span>${esc(fmtQty(a.quantity, a.unit) || "as needed")} ${labelChip(a.calibration_status)}</span></div>`).join("")}</div>` : ""}
        ${(s.dadi_said || []).map((e, i) => `
          <div class="said" style="margin-bottom:8px"><button class="play lg" data-said="${i}" aria-label="Play">▶</button>
            <div class="q">“${esc(e.original_text)}”<div class="small" style="opacity:.6;font-style:normal;margin-top:4px">${esc(state.speakerName || "Cook")} · ${fmtMs(e.clip_start_ms)}</div></div></div>`).join("")}
        ${s.visual_checkpoint ? `<div class="check"><b>👀 Look for</b>${esc(s.visual_checkpoint)}</div>` : ""}
        <button class="link" id="ev" style="margin-top:14px;color:var(--haldi)">See evidence for this step ›</button>`,
      footer: `<div class="row"><button class="btn secondary" id="prev" ${state.cookIndex === 0 ? "disabled" : ""}>‹ Back</button>
        <button class="btn" id="next">${last ? "Done 🎉" : "Next step ›"}</button></div>`,
    };
  },
  mount() {
    const s = state.cooking?.steps?.[state.cookIndex];
    if (!s) return;
    const readAloud = () => {
      autoRead = true;
      const text = s.instruction + (s.visual_checkpoint ? ". Look for: " + s.visual_checkpoint : "");
      speak(text, "en-IN");
    };
    on("#read", "click", readAloud);
    on("[data-said]", "click", (e) => {
      const ev = s.dadi_said[Number(e.currentTarget.dataset.said)];
      playClip("cook-" + ev.transcript_segment_id, ev.clip_start_ms, ev.clip_end_ms, ev.original_text, e.currentTarget);
    });
    on("#prev", "click", () => { state.cookIndex--; stopAudio(); render(); });
    on("#next", "click", () => {
      stopAudio();
      if (state.cookIndex >= state.cooking.steps.length - 1) { toast("Bon appétit! Khana tayyar hai 🍽️"); return back(); }
      state.cookIndex++; render();
    });
    on("#ev", "click", () => { state.evidenceStep = s.step_id; go("evidence"); });
    if (autoRead) setTimeout(readAloud, 250);
  },
};

/* ---------------- 10. Audio evidence ---------------- */

async function loadEvidence(stepId) {
  const step = state.recipe.steps.find((s) => s.step_id === stepId);
  if (isDemo()) return { step, evidence: step.evidence };
  const { data } = await api("GET", `/recipes/${state.recipe.recipe_id}/steps/${stepId}/evidence`);
  return { step, evidence: data.evidence };
}

screens.evidence = {
  view() {
    if (!this._data || this._for !== state.evidenceStep) return { title: "Evidence", body: loadingBody(this) };
    const { step, evidence } = this._data;
    const cookStep = state.cooking?.steps?.find((s) => s.step_id === step.step_id);
    return {
      title: `Evidence · step ${step.step_number}`,
      body: `
        <p class="muted small" style="margin-top:0">Every step traces back to the cook's own words. Nothing here was made up.</p>
        ${evidence.map((e, i) => {
          const s = segFor(e.transcript_segment_id);
          return `
          <div class="card" style="margin-bottom:12px">
            <div class="row" style="margin-bottom:10px"><button class="play" data-ev="${i}" style="flex:none" aria-label="Play">▶</button>
              <div><b>${fmtMs(e.clip_start_ms)} – ${fmtMs(e.clip_end_ms)}</b><div class="muted small">Original recording</div></div></div>
            <div class="ev">
              <div class="side said"><div class="lbl">${esc(state.speakerName || "Cook")} said</div>“${s ? highlight(e.original_text, s.id) : esc(e.original_text)}”</div>
              <div class="side meant"><div class="lbl">We understood</div>${esc(step.instruction)}${s?.normalized_text ? `<div class="muted small" style="margin-top:6px">${esc(s.normalized_text)}</div>` : ""}</div>
            </div>
          </div>`;
        }).join("")}
        ${cookStep?.amounts?.length ? `<div class="section-title">Amounts in this step</div><div class="card" style="padding:4px 16px">${cookStep.amounts.map((a) => {
          const cue = state.cues.find((c) => c.ingredient === a.ingredient);
          return `<div class="ing"><span class="name">${esc(a.ingredient)}</span><span class="small muted">${cue ? "“" + esc(cue.phrase) + "” → " : ""}</span><span class="qty ${a.quantity == null ? "none" : ""}">${esc(fmtQty(a.quantity, a.unit) || "unknown")}</span>${labelChip(a.calibration_status)}</div>`;
        }).join("")}</div>` : ""}
        ${step.visual_checkpoint ? `<div class="section-title">Visual checkpoint</div><div class="card">👀 ${esc(step.visual_checkpoint)}</div>` : ""}`,
    };
  },
  mount() {
    if (this._for !== state.evidenceStep && !this._pending) {
      this._pending = true;
      this._error = null;
      loadEvidence(state.evidenceStep).then((d) => { this._data = d; this._for = state.evidenceStep; this._pending = false; render(); })
        .catch((e) => { this._error = e.message; this._pending = false; render(); });
      return;
    }
    mountLoading();
    on("[data-ev]", "click", (e) => {
      const ev = this._data.evidence[Number(e.currentTarget.dataset.ev)];
      playClip("ev-" + ev.transcript_segment_id, ev.clip_start_ms, ev.clip_end_ms, ev.original_text, e.currentTarget.closest(".card"));
    });
  },
};

/* ---------------- boot ---------------- */

// Reset per-visit loading state when a screen is pushed again.
const _go = go;
go = function (screen, replace) {
  const s = screens[screen];
  if (["transcript", "ambiguity"].includes(screen)) { s._loaded = false; s._pending = false; s._error = null; }
  if (screen === "recipe") { s._pending = false; s._error = null; }
  _go(screen, replace);
};
if (window.speechSynthesis) speechSynthesis.onvoiceschanged = () => {};
render();
