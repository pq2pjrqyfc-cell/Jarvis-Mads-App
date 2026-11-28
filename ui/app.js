import { ParticleAvatar } from "./avatar.js";
import { Voice } from "./voice.js";

const params = new URLSearchParams(location.search);
let token = params.get("token") || "";
try { if (token) localStorage.setItem("jarvis_token", token); else token = localStorage.getItem("jarvis_token") || ""; } catch {}
if (params.get("token")) history.replaceState(null, "", "/");
if (!token) {  // fx første gang fra iPhone-hjemmeskærmen, som har sin egen lagring
  const link = prompt("Indsæt dit Jarvis-link (det med ?token=) eller selve token:") || "";
  token = (link.match(/token=([^&\s]+)/) || [null, link.trim()])[1];
  try { localStorage.setItem("jarvis_token", token); } catch {}
}

const $ = (id) => document.getElementById(id);
const avatar = new ParticleAvatar($("avatar")); window.jarvisAvatar = avatar;
// Ansigt: prikker (standard) eller 3D-hovedet fra Meshy. Valget gemmes på denne enhed. Prik-ansigtet slettes aldrig,
// og mangler 3D-filen eller fejler den, går vi automatisk tilbage til prikkerne.
let head3d = null;
async function setFace(mode) {
  try { localStorage.setItem("jarvis_face", mode); } catch {}
  if ($("facemode")) $("facemode").value = mode;
  if (mode !== "3d") { head3d?.show(false); return; }
  try {
    if (!head3d) { const { Head3D } = await import("./avatar3d.js"); head3d = await new Head3D(document.querySelector(".stage"), avatar).load(); }
    head3d.show(true);
  } catch (e) {
    console.warn("3D-hoved kunne ikke indlæses", e); head3d?.show(false); avatar.hideFace = false;
    try { localStorage.setItem("jarvis_face", "dots"); } catch {}
    if ($("facemode")) $("facemode").value = "dots";
  }
}
let faceMode = "dots"; try { faceMode = localStorage.getItem("jarvis_face") || "dots"; } catch {}
if (faceMode === "3d") setFace("3d");
const LABELS = { standby: "Standby", listening: "Lytter", thinking: "Tænker", speaking: "Taler",
  working: "Arbejder", approval: "Kræver godkendelse", error: "Opmærksomhed" };
let serverState = "standby";
function showState(s) { avatar.setState(s); $("state").textContent = LABELS[s] || s; }

async function api(path, opts = {}) {
  const r = await fetch(path, { ...opts, headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}`, ...(opts.headers || {}) } });
  if (r.status === 401) { addMsg("jarvis", "Jeg mangler adgangsnøglen. Åbn linket, som Jarvis skrev ved opstart."); throw new Error("401"); }
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.status);
  return r.json();
}

function addMsg(who, text, meta = "") {
  const d = document.createElement("div"); d.className = `msg ${who}`; d.textContent = text;
  if (meta) { const m = document.createElement("span"); m.className = "meta"; m.textContent = meta; d.append(m); }
  $("log").append(d); $("log").scrollTop = 1e9;
}

// ---- tale ----
const voice = new Voice({
  onLevel: (v) => avatar.setMic(v), onMouth: (v, shape) => avatar.setMouth(v, shape),
  onViseme: (v) => avatar.setViseme(v), onWord: (w, rate) => avatar.speakText(w, rate),
  onState: (s) => showState(s === "idle" ? serverState : s),
  onText: (t, ticket) => send(t, null, ticket),
  stt: async (blob) => {
    const r = await fetch("/api/stt", { method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": blob.type || "application/octet-stream" }, body: blob });
    return r.ok ? r.json() : null;
  },
  tts: async (text) => {
    if (piper === false) return null;
    const r = await fetch("/api/tts", { method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` }, body: JSON.stringify({ text }) });
    if (r.status === 404) { piper = false; return null; }
    return r.ok ? r.arrayBuffer() : null;
  },
});
let piper = null;
$("mic").onclick = () => voice.pushToTalk();
// brug PC'ens egen talegenkendelse (Whisper), når den er klar
async function checkLocalVoice() {
  try {
    const s = await api("/api/voice/status"), srv = s.server || {};
    voice.local = String(srv.stt || "").startsWith("klar");
    $("voiceinfo") && ($("voiceinfo").textContent = srv.ok
      ? `Stemmeserver (${srv.device}): tale ${srv.tts}, genkendelse ${srv.stt}, stemme-ID ${srv.voiceid}.`
      : "Stemmeserveren kører ikke. Jarvis bruger Piper og browserens talegenkendelse.");
  } catch { voice.local = false; }
}
checkLocalVoice(); setInterval(checkLocalVoice, 30000);
async function loadGcal() {
  try {
    const g = await api("/api/google");
    $("gcalinfo").textContent = g.connected ? "Forbundet. Jarvis kan oprette og flytte aftaler (med din godkendelse)."
      : g.configured ? "Klar til at forbinde (gøres fra PC'en)." : "Mangler GOOGLE_CLIENT_ID og GOOGLE_CLIENT_SECRET i secrets.env (se guiden).";
    $("gcalbtn").textContent = g.connected ? "Afbryd Google Kalender" : "Forbind Google Kalender";
    $("gcalbtn").onclick = async () => {
      try {
        if (g.connected) { await api("/api/google/forget", { method: "POST" }); return loadGcal(); }
        const r = await api("/api/google/connect", { method: "POST" }); window.open(r.url, "_blank");
        setTimeout(loadGcal, 20000);
      } catch (e) { toast("Fejl: " + e.message, "warning"); }
    };
  } catch {}
}
loadGcal();
// ---- v0.9: stemme-indlæring med 8 forskellige sætninger, kvalitetstjek og egen tærskel ----
const VOICE_SENTENCES = [
  "Jarvis, det er mig. Tænd lyset i stuen og sæt det på halv styrke.",
  "Hvad står der i min kalender i morgen, og hvornår skal jeg hjemmefra?",
  "Skriv en påmindelse om at ringe til tandlægen på torsdag klokken ni.",
  "Syv sorte svaner svømmer stille over søen ved solnedgang.",
  "Hvor meget koster en kop kaffe i København i forhold til Aarhus?",
  "Sluk alt lyset, lås op for hoveddøren og spil noget rolig musik.",
  "Fortæl mig kort, hvad der er sket i verden i dag, og hvordan vejret bliver.",
  "Fortæl selv frit om din dag i et par sætninger. Bare tal naturligt.",
];
async function recordUtterance(onLevel, maxMs = 12000) {
  const stream = await voice._stream(); try { await voice.micAc?.resume(); } catch {}
  const an = voice.analyser;
  const rec = new MediaRecorder(stream), parts = [];
  rec.ondataavailable = (e) => e.data.size && parts.push(e.data);
  const done = new Promise((r) => (rec.onstop = r));
  const buf = new Uint8Array(an.fftSize);
  const lvl = () => { an.getByteTimeDomainData(buf); let s = 0; for (const v of buf) s += ((v - 128) / 128) ** 2; return Math.sqrt(s / buf.length); };
  let noise = 0.01; for (let i = 0; i < 6; i++) { noise = Math.max(noise * 0.8, lvl()); await new Promise((r) => setTimeout(r, 25)); }
  const th = Math.max(0.02, noise * 2.5);
  rec.start(200);
  const t0 = Date.now(); let last = Date.now(), spoke = 0;
  while (Date.now() - t0 < maxMs) {
    const l = lvl(); onLevel(Math.min(1, l * 5));
    if (l > th) { if (!spoke) spoke = Date.now(); last = Date.now(); }
    if (spoke && Date.now() - spoke > 2500 && Date.now() - last > 1200) break;   // stop efter 1,2 sek. stilhed
    if (!spoke && Date.now() - t0 > 6000) break;
    await new Promise((r) => setTimeout(r, 50));
  }
  rec.stop(); await done; onLevel(0);
  return new Blob(parts, { type: rec.mimeType });
}
async function voicePost(path, blob, pin) {
  const r = await fetch(path, { method: "POST", headers: { Authorization: `Bearer ${token}`, ...(pin ? { "X-Pin": pin } : {}) }, body: blob });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail || j.error || r.status);
  return j;
}
$("enroll").onclick = async () => {
  const pin = prompt("Din PIN (for at gemme din stemme)") || "";
  const W = $("vwiz"), dots = $("vdots"); W.hidden = false;
  dots.replaceChildren(...VOICE_SENTENCES.map(() => document.createElement("i")));
  let i = 0, good = 0, busy = false, closed = false;
  const show = () => {
    $("vstep").textContent = `Lær min stemme · ${i + 1} af ${VOICE_SENTENCES.length}`;
    $("vinfo").textContent = "Læs sætningen højt med din normale stemme, som når du taler til Jarvis. Optagelsen stopper selv, når du holder pause.";
    $("vsentence").textContent = VOICE_SENTENCES[i];
    [...dots.children].forEach((d, k) => d.classList.toggle("cur", k === i));
    $("vrec").textContent = "Start optagelse"; $("vrec").disabled = false;
  };
  const finish = async () => {
    $("vsentence").textContent = ""; $("vrec").disabled = true;
    if (good < 3) { $("vstatus").textContent = `Kun ${good} gode optagelser. Prøv igen et roligt sted.`; return; }
    try {
      const f = await api("/api/voiceid/finish", { method: "POST", headers: { "X-Pin": pin } });
      $("vstep").textContent = "Færdig";
      $("vstatus").textContent = `Din stemme er lært: ${f.samples} optagelser` + (f.removed ? ` (${f.removed} afvist, de lignede ikke de andre)` : "") +
        `. Ensartethed ${Math.round(f.consistency * 100)} %. Tærskel sat til ${Math.round(f.threshold * 100)} %. Tryk "Test om den kender mig".`;
    } catch (e) { $("vstatus").textContent = "Fejl: " + e.message; }
  };
  $("vclose").onclick = () => { closed = true; W.hidden = true; };
  $("vskip").onclick = () => { if (busy) return; dots.children[i].classList.add("bad"); i++; i < VOICE_SENTENCES.length ? show() : finish(); };
  $("vrec").onclick = async () => {
    if (busy) return; busy = true; $("vrec").disabled = true; $("vrec").textContent = "Optager… tal nu";
    $("vstatus").textContent = "";
    try {
      const blob = await recordUtterance((v) => ($("vlevel").style.width = Math.round(v * 100) + "%"));
      if (closed) return;
      $("vstatus").textContent = "Tjekker optagelsen…";
      const j = await voicePost("/api/voiceid/enroll" + (good === 0 ? "?reset=1" : ""), blob, pin);
      good++; dots.children[i].classList.add("ok");
      $("vstatus").textContent = `God optagelse (${j.quality?.speech_sec ?? "?"} sek. tale).`;
      i++; busy = false;
      if (i < VOICE_SENTENCES.length) show(); else finish();
    } catch (e) {
      busy = false; $("vrec").disabled = false; $("vrec").textContent = "Prøv igen";
      $("vstatus").textContent = "Ikke god nok: " + e.message;
    }
  };
  show(); $("vstatus").textContent = "";
};
$("vtest").onclick = async () => {
  toast("Sig en vilkårlig sætning nu…");
  try {
    const blob = await recordUtterance(() => {});
    const j = await voicePost("/api/voiceid/test", blob);
    if (j.score == null) return toast("Ingen stemme lært endnu, eller for lidt tale.", "warning");
    toast(`${j.owner ? "Det er dig" : "Den genkendte dig ikke"} (lighed ${Math.round(j.score * 100)} %, tærskel ${Math.round(j.threshold * 100)} %).`, j.owner ? "" : "warning");
  } catch (e) { toast("Fejl: " + e.message, "warning"); }
};
$("vidstrict").onchange = async (e) => {
  const pin = e.target.checked ? null : prompt("Din PIN for at slå stemme-tjek fra");
  try { await api("/api/settings", { method: "POST", body: JSON.stringify({ voice_id_strict: e.target.checked, pin }) }); }
  catch (err) { e.target.checked = !e.target.checked; toast("Fejl: " + err.message, "warning"); }
};
api("/api/settings").then((s) => { $("vidstrict").checked = !!s.voice_id_strict; if ($("sdauto")) $("sdauto").checked = s.selfdev_auto !== false; }).catch(() => {});
$("sdauto")?.addEventListener("change", async (e) => {
  const pin = e.target.checked ? prompt("Din PIN for at lade Jarvis ændre sig selv uden at spørge") : null;
  try { await api("/api/settings", { method: "POST", body: JSON.stringify({ selfdev_auto: e.target.checked, pin }) });
    toast(e.target.checked ? "Jarvis må nu selv lægge ændringer ind." : "Jarvis spørger dig igen før hver ændring."); }
  catch (err) { e.target.checked = !e.target.checked; toast("Fejl: " + err.message, "warning"); }
});
$("wake").onchange = (e) => voice.setWake(e.target.checked);

// v0.9: Jarvis kan give forslag som knapper: <valg>a | b | c</valg>
function splitChoices(t) {
  const m = String(t || "").match(/<valg>([\s\S]*?)<\/valg>/i);
  if (!m) return { text: t, choices: [] };
  return { text: t.replace(m[0], "").trim(), choices: m[1].split("|").map((x) => x.trim()).filter(Boolean).slice(0, 5) };
}
function addChoices(choices) {
  const d = document.createElement("div"); d.className = "choices";
  for (const c of choices) {
    const b = document.createElement("button"); b.className = "chip"; b.textContent = c;
    b.onclick = () => { d.remove(); send(c); };
    d.appendChild(b);
  }
  $("log").append(d); $("log").scrollTop = 1e9;
}
async function send(text, images, voice_ticket) {
  if (!text.trim() && !images) return;
  addMsg("user", (images ? "📷 " : "") + (text || "Hvad ser du på billedet?"));
  try {
    const r = await api("/api/chat", { method: "POST", body: JSON.stringify({ text, device: deviceName(), images, voice_ticket }) });
    const { text: shown, choices } = splitChoices(r.text);
    addMsg("jarvis", shown, r.model + (r.tools_used?.length ? " · " + r.tools_used.join(", ") : ""));
    if (choices.length) addChoices(choices);
    if (r.approval) askApproval(r.approval);
    if ($("speak").checked) voice.speak(shown);
  } catch (e) { if (e.message !== "401") addMsg("jarvis", "Forbindelsen til kernen fejlede: " + e.message); }
}
// ---- billeder: kamera/foto (iPhone åbner selv kamera eller fotoalbum) ----
$("cam").onclick = () => $("camfile").click();
$("camfile").onchange = async () => {
  const f = $("camfile").files[0]; $("camfile").value = ""; if (!f) return;
  try {
    const bmp = await createImageBitmap(f), k = Math.min(1, 1280 / Math.max(bmp.width, bmp.height));
    const c = document.createElement("canvas"); c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
    c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
    const data = c.toDataURL("image/jpeg", 0.85).split(",")[1];
    const q = $("msg").value; $("msg").value = "";
    send(q, [{ mime: "image/jpeg", data }]);
  } catch (e) { toast("Kunne ikke læse billedet: " + e.message, "warning"); }
};
$("chat").onsubmit = (e) => { e.preventDefault(); const v = $("msg").value; $("msg").value = ""; send(v); };

function deviceName() { return /Mobi|Android|iPhone|iPad/.test(navigator.userAgent) ? "mobile" : "desktop"; }

// ---- godkendelser ----
function askApproval(p) {
  $("approval").hidden = false;
  $("approval-text").textContent = `Jarvis vil udføre "${p.tool}" (${p.risk}). ${p.reason}\n${JSON.stringify(p.args)}`;
  $("approval-pin").hidden = !p.require_pin; $("approval-pin").value = "";
  $("approval-diff").hidden = true;
  if (p.tool === "code_apply" && p.args && p.args.id) {
    api(`/api/selfdev/${encodeURIComponent(p.args.id)}/diff`).then((d) => {
      $("approval-diff").textContent = d.diff || "(ingen ændringer)"; $("approval-diff").hidden = false;
    }).catch(() => {});
  }
  const done = async (ok) => {
    $("approval").hidden = true;
    const r = await api("/api/approve", { method: "POST", body: JSON.stringify({ id: p.id, approve: ok, pin: $("approval-pin").value || null }) });
    addMsg("jarvis", r.text);
  };
  $("approve-yes").onclick = () => done(true); $("approve-no").onclick = () => done(false);
}

// ---- faner ----
document.querySelectorAll(".tab").forEach((b) => b.onclick = () => {
  document.querySelectorAll(".tab, .tabpane").forEach((x) => x.classList.remove("active"));
  b.classList.add("active"); $("tab-" + b.dataset.tab).classList.add("active");
  if (b.dataset.tab === "memory") { loadMemory(); loadMemFiles(); } if (b.dataset.tab === "system") loadSystem(); if (b.dataset.tab === "tasks") loadTasks();
});

async function loadMemory(q = "") {
  const items = await api("/api/memory" + (q ? "?q=" + encodeURIComponent(q) : ""));
  const ul = $("memlist"); ul.innerHTML = "";
  if (!items.length) ul.innerHTML = "<li><small>Intet endnu. Sig fx: husk at jeg foretrækker kort svar.</small></li>";
  for (const e of items) {
    const li = document.createElement("li");
    li.innerHTML = `<span></span><button class="ghost" title="Glem">✕</button>`;
    li.firstChild.textContent = e.text; const s = document.createElement("small"); s.textContent = " " + e.section; li.firstChild.append(s);
    li.lastChild.onclick = async () => { await api("/api/memory/" + e.id, { method: "DELETE" }); loadMemory(q); };
    ul.append(li);
  }
}
$("memsearch").onsubmit = (e) => { e.preventDefault(); loadMemory($("memq").value); };
// ---- filer i hukommelsen (fx "om mig.md") ----
async function loadMemFiles() {
  const ul = $("memfiles"); if (!ul) return;
  const files = await api("/api/memory/files").catch(() => []);
  ul.innerHTML = files.length ? "" : "<li><small>Ingen filer endnu.</small></li>";
  for (const f of files) {
    const li = document.createElement("li");
    li.innerHTML = `<span></span><label class="small"><input type="checkbox"> altid med</label><button class="ghost" title="Fjern">✕</button>`;
    li.querySelector("span").textContent = `${f.original || f.name} · ${Math.round(f.chars / 100) / 10} k tegn`;
    const cb = li.querySelector("input"); cb.checked = f.always;
    cb.onchange = () => api(`/api/memory/files/${encodeURIComponent(f.name)}/always?on=${cb.checked}`, { method: "POST" });
    li.querySelector("button").onclick = async () => {
      if (!confirm(`Fjern ${f.original || f.name} fra hukommelsen? (den gemmes i papirkurven)`)) return;
      await api("/api/memory/files/" + encodeURIComponent(f.name), { method: "DELETE" }); loadMemFiles();
    };
    ul.append(li);
  }
}
$("memfilebtn").onclick = () => $("memfile").click();
$("memfile").onchange = async (e) => {
  for (const file of e.target.files) {
    try {
      const isText = /\.(md|markdown|txt)$/i.test(file.name);
      const body = { name: file.name, always: true };
      if (isText) body.text = await file.text();
      else body.data_b64 = await new Promise((res, rej) => { const r = new FileReader();
        r.onload = () => res(String(r.result).split(",")[1]); r.onerror = rej; r.readAsDataURL(file); });
      await api("/api/memory/files", { method: "POST", body: JSON.stringify(body) });
      toast(`Jarvis har lært ${file.name}`);
    } catch (err) { alert(`Kunne ikke tilføje ${file.name}: ${err.message}`); }
  }
  e.target.value = ""; loadMemFiles();
};

async function loadSystem() {
  const s = await api("/api/status"), a = await api("/api/audit?n=30"), b = s.budget;
  $("sys").innerHTML = "";
  const rows = [["Tilstand", LABELS[s.state]], ["Modeller", s.models.join(", ")],
    ["Forbrug i dag", `$${b.today.toFixed(4)} / $${b.limits.daily}`], ["Forbrug måned", `$${b.month.toFixed(4)} / $${b.limits.monthly}`],
    ["Værktøjer", s.tools.join(", ")], ["Stående tilladelser", s.standing_grants.join(", ") || "ingen"],
    ["PIN", s.pin_set ? "sat" : "ikke sat"], ["Nødstop", s.kill_switch ? "AKTIV" : "fra"], ["Audit-kæde", s.audit_ok ? "intakt" : "BRUDT"]];
  for (const [k, v] of rows) { const dt = document.createElement("dt"), dd = document.createElement("dd"); dt.textContent = k; dd.textContent = v; dd.style.margin = 0; $("sys").append(dt, dd); }
  $("kill").textContent = s.kill_switch ? "Genaktivér Jarvis" : "Nødstop";
  $("kill").onclick = async () => {
    const pin = s.kill_switch && s.pin_set ? prompt("PIN for at genaktivere") : null;
    await api("/api/security/kill", { method: "POST", body: JSON.stringify({ enabled: !s.kill_switch, pin }) }); loadSystem();
  };
  const pend = $("pending"); pend.innerHTML = "";
  if (!s.pending.length) pend.innerHTML = "<li><small>Ingen</small></li>";
  for (const p of s.pending) {
    const li = document.createElement("li"), span = document.createElement("span");
    span.textContent = `${p.tool}: ${JSON.stringify(p.args)}`;
    const b = document.createElement("button"); b.textContent = "Se";
    b.onclick = () => askApproval(p); li.append(span, b); pend.append(li);
  }
  try {
    const br = await api("/api/bridge/settings"), ob = await api("/api/bridge/outbox");
    $("bridge").textContent = `Udbakke: ${ob.count} besked(er) venter på at blive sendt fra iPhonen. ` +
      `Auto-svar til: ${br.auto_reply.join(", ") || "ingen"}. Stående tilladelse til at sende: ${br.send_message_granted ? "ja" : "nej"}.`;
  } catch {}
  loadHue(); loadSettings(); loadSelfdev();
  const bm = Object.entries(b.by_model || {}).filter(([, v]) => v > 0).map(([k, v]) => `${k} $${v.toFixed(4)}`).join(", ");
  if (bm) { const dt = document.createElement("dt"), dd = document.createElement("dd"); dt.textContent = "Forbrug pr. model"; dd.textContent = bm; dd.style.margin = 0; $("sys").append(dt, dd); }
  $("audit").innerHTML = "";
  for (const e of a.entries.reverse()) { const li = document.createElement("li"); li.textContent = `${new Date(e.ts * 1000).toLocaleTimeString("da-DK")} ${e.event} ${JSON.stringify(e.data)}`; $("audit").append(li); }
}
$("check").onclick = async () => {
  const ul = $("checkres"); ul.innerHTML = "<li><small>Tester…</small></li>";
  const res = await api("/api/check"); ul.innerHTML = "";
  for (const r of res) { const li = document.createElement("li"); li.textContent = `${r.ok ? "✓" : "✕"} ${r.model}: ${r.detail}`; li.className = r.ok ? "ok" : "bad"; ul.append(li); }
  if (!res.length) ul.innerHTML = "<li><small>Ingen modeller konfigureret.</small></li>";
};
$("autoreply").onclick = async () => {
  const cur = (await api("/api/bridge/settings")).auto_reply.join(", ");
  const list = prompt("Kontakter Jarvis må svare automatisk (adskil med komma). Tom = slå auto-svar fra.", cur);
  if (list === null) return;
  const pin = prompt("Din PIN"); if (!pin) return;
  const names = list.split(",").map((x) => x.trim()).filter(Boolean);
  try {
    await api("/api/bridge/settings", { method: "POST", body: JSON.stringify({ auto_reply: names, pin }) });
    await api("/api/security/grant", { method: "POST", body: JSON.stringify({ category: "send_message", enabled: names.length > 0, pin }) });
    toast(names.length ? "Auto-svar slået til for: " + names.join(", ") : "Auto-svar slået fra."); loadSystem();
  } catch (e) { toast("Fejl: " + e.message, "warning"); }
};
// ---- opgaver, påmindelser, notifikationer (Q10-Q12) ----
const STATUS = { queued: "i kø", running: "arbejder…", done: "færdig", failed: "ikke færdig", interrupted: "afbrudt",
  waiting_approval: "venter på dig", cancelled: "stoppet" };
function li(text, cls = "", buttons = []) {
  const l = document.createElement("li"), sp = document.createElement("span"); sp.textContent = text; if (cls) sp.className = cls;
  const bx = document.createElement("span"); bx.className = "btns";
  for (const [label, fn] of buttons) { const b = document.createElement("button"); b.textContent = label; b.onclick = fn; bx.append(b); }
  l.append(sp, bx); return l;
}
function ago(ts) {
  const s = Math.max(0, Date.now() / 1000 - ts);
  return s < 60 ? "lige nu" : s < 3600 ? `for ${Math.round(s / 60)} min. siden` : s < 86400 ? `for ${Math.round(s / 3600)} t. siden`
    : new Date(ts * 1000).toLocaleDateString("da-DK", { day: "numeric", month: "short" });
}
const ACTIVE = ["running", "queued", "waiting_approval"];
async function taskAction(id, action, ok) {
  try { await api(`/api/tasks/${id}/${action}`, { method: "POST" }); if (ok) toast(ok); }
  catch (err) { toast("Fejl: " + err.message, "warning"); }
  loadTasks();
}
function renderTasks(tasks) {
  const tl = $("tasklist"); tl.innerHTML = "";
  $("taskclear").hidden = !tasks.some(t => ["done", "cancelled"].includes(t.status));
  if (!tasks.length) { tl.innerHTML = "<li><small>Ingen opgaver endnu. Skriv en opgave ovenfor, eller bed Jarvis om noget stort i chatten.</small></li>"; return; }
  for (const t of tasks.slice(0, 20)) {
    const l = document.createElement("li"); l.className = "task st-" + t.status;
    const main = document.createElement("div"); main.className = "tmain";
    const goal = document.createElement("div"); goal.className = "tgoal"; goal.textContent = t.goal.split("\n")[0].slice(0, 160);
    const meta = document.createElement("div"); meta.className = "tmeta";
    const chip = document.createElement("span"); chip.className = "tstatus"; chip.textContent = STATUS[t.status] || t.status;
    if (t.status === "running") chip.classList.add("pulse");
    const fails = t.steps.filter(s => s.ok === false).length;
    meta.append(chip, ` ${t.steps.length} trin${fails ? ` (${fails} fejlede)` : ""} · ${ago(t.updated || t.created)}${t.model ? " · " + t.model : ""}`);
    main.append(goal, meta);
    if (t.status === "waiting_approval") {
      const w = document.createElement("div"); w.className = "tnote"; w.textContent = "Venter på din godkendelse i chatten (" + (t.steps.at(-1)?.tool || "") + ").";
      main.append(w);
    }
    if (t.result && ["failed", "interrupted", "cancelled"].includes(t.status)) {
      const w = document.createElement("div"); w.className = "tnote"; w.textContent = t.result.slice(0, 220); main.append(w);
    }
    if (t.steps.length) {
      const d = document.createElement("details"); const s = document.createElement("summary"); s.textContent = "Vis trin";
      const ol = document.createElement("ol");
      for (const st of t.steps) { const i = document.createElement("li"); i.textContent = `${st.ok === false ? "✗" : st.ok === null ? "…" : "✓"} ${st.tool}`; ol.append(i); }
      d.append(s, ol); main.append(d);
    }
    const bx = document.createElement("span"); bx.className = "btns";
    const btn = (label, fn) => { const b = document.createElement("button"); b.textContent = label; b.onclick = fn; bx.append(b); };
    if (t.result && t.status === "done") btn("Resultat", () => { addMsg("jarvis", `Opgave: ${t.goal}\n\n${t.result}`); document.querySelector("[data-tab=chat]").click(); });
    if (["interrupted", "failed"].includes(t.status)) btn("Genoptag", () => taskAction(t.id, "resume", "Opgaven fortsætter fra sidste trin."));
    if (ACTIVE.includes(t.status)) btn("Stop", () => taskAction(t.id, "cancel"));
    if (!ACTIVE.includes(t.status)) btn("Kør igen", () => taskAction(t.id, "retry", "Opgaven er startet forfra."));
    if (!["running", "queued"].includes(t.status)) btn("Slet", () => taskAction(t.id, "delete"));
    l.append(main, bx); tl.append(l);
  }
  clearTimeout(window._taskPoll);  // opdatér af sig selv, mens noget kører og fanen er åben
  if (tasks.some(t => ACTIVE.includes(t.status)) && $("tab-tasks").classList.contains("active"))
    window._taskPoll = setTimeout(loadTasks, 3000);
}
async function loadTasks() {
  try {
    const [tasks, rems, notes] = await Promise.all([api("/api/tasks"), api("/api/reminders"), api("/api/notifications")]);
    renderTasks(tasks);
    const rl = $("remlist"); rl.innerHTML = "";
    if (!rems.length) rl.innerHTML = "<li><small>Ingen påmindelser</small></li>";
    for (const r of rems) rl.append(li(`${r.at} · ${r.text}`, "", [["Slet", async () => { await api(`/api/reminders/${r.id}`, { method: "DELETE" }); loadTasks(); }]]));
    const nl = $("notelist"); nl.innerHTML = "";
    for (const n of notes.items.slice(0, 20)) nl.append(li(`${new Date(n.ts * 1000).toLocaleString("da-DK", { dateStyle: "short", timeStyle: "short" })} · ${n.text}`));
    if (!notes.items.length) nl.innerHTML = "<li><small>Ingen notifikationer</small></li>";
    if (notes.unread) await api("/api/notifications/read", { method: "POST" });
    unreadCount = 0; $("unread").hidden = true;
  } catch (e) { console.warn(e); }
}
$("taskclear").onclick = async () => {
  try { const r = await api("/api/tasks/clear", { method: "POST" }); toast(`Ryddede ${r.removed} færdige opgaver.`); } catch (err) { toast("Fejl: " + err.message, "warning"); }
  loadTasks();
};
$("taskform").onsubmit = async (e) => {
  e.preventDefault(); const g = $("taskgoal").value.trim();
  if (g.length < 6) { toast("Beskriv opgaven lidt mere, fx: find de 3 bedste robotstøvsugere under 3000 kr.", "warning"); return; }
  const sb = e.target.querySelector("button"); sb.disabled = true;
  try { await api("/api/tasks", { method: "POST", body: JSON.stringify({ goal: g }) }); $("taskgoal").value = ""; toast("Opgaven kører i baggrunden. Du får besked, når den er færdig."); loadTasks(); }
  catch (err) { toast("Fejl: " + err.message, "warning"); }
  finally { sb.disabled = false; }
};
$("remform").onsubmit = async (e) => {
  e.preventDefault();
  try { const r = await api("/api/reminders", { method: "POST", body: JSON.stringify({ when: $("remwhen").value, text: $("remtext").value }) });
    $("remwhen").value = ""; $("remtext").value = ""; toast(`Påmindelse sat til ${r.at}.`); loadTasks(); }
  catch (err) { toast("Fejl: " + err.message, "warning"); }
};
let unreadCount = 0;
function onNotification(m) {
  toast(m.text, m.level);
  if ($("tab-tasks").classList.contains("active")) loadTasks();
  else { unreadCount++; $("unread").textContent = unreadCount; $("unread").hidden = false; }
  try {
    if (document.hidden && "Notification" in window && Notification.permission === "granted" && m.priority !== "detail")
      new Notification("Jarvis", { body: m.text.slice(0, 200) });
  } catch {}
  if (m.priority === "important" && $("speak").checked && voice.speak) voice.speak(m.text.slice(0, 300));
}
$("notifyperm").onclick = async () => {
  if (!("Notification" in window)) return toast("Denne browser understøtter ikke notifikationer.", "warning");
  if (!window.isSecureContext) return toast("Skrivebordsnotifikationer virker kun på PC'en selv (adressen 127.0.0.1).", "warning");
  const p = await Notification.requestPermission();
  if (p !== "granted") return toast("Notifikationer blev ikke tilladt.");
  // push: virker også når appen er lukket (iPhone: læg Jarvis på hjemmeskærmen først)
  try {
    const reg = await navigator.serviceWorker.register("/sw.js", { scope: "/" });
    const { key } = await api("/api/push/key");
    const raw = Uint8Array.from(atob(key.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - key.length % 4) % 4)), (c) => c.charCodeAt(0));
    const sub = (await reg.pushManager.getSubscription()) || await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: raw });
    await api("/api/push/subscribe", { method: "POST", body: JSON.stringify({ subscription: sub.toJSON(), device: deviceName() }) });
    await api("/api/push/test", { method: "POST" });
    toast("Notifikationer slået til på denne enhed, også når appen er lukket. Du får en test nu.");
  } catch (e) { toast("Notifikationer slået til (kun mens appen er åben). Push: " + e.message, "warning"); }
};
if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});

// ---- indstillinger, integrationer, backup (Q10, Q17, Q18) ----
async function loadSettings() {
  try {
    const [st, integ, bk] = await Promise.all([api("/api/settings"), api("/api/integrations"), api("/api/backups")]);
    $("level").value = st.status_level; $("brieftime").value = st.briefing_time || ""; $("briefon").checked = !!st.briefing;
    const ul = $("integ"); ul.innerHTML = "";
    for (const i of integ) ul.append(li(`${i.enabled ? "✓" : "✕"} ${i.name} (${i.tools.join(", ")})`, i.enabled ? "" : "st-failed", [[i.enabled ? "Slå fra" : "Slå til", async () => {
      const pin = i.enabled ? null : prompt("PIN for at slå integrationen til igen (tom hvis ingen PIN)");
      try { await api("/api/security/integration", { method: "POST", body: JSON.stringify({ name: i.name, enabled: !i.enabled, pin }) }); loadSettings(); }
      catch (e) { toast("Fejl: " + e.message, "warning"); }
    }]]));
    $("backupinfo").textContent = bk.length ? `Seneste backup: ${bk[0].name} (${bk.length} gemt, de 14 nyeste beholdes)` : "Ingen backup endnu.";
  } catch (e) { console.warn(e); }
}
async function saveSettings(patch) {
  try { await api("/api/settings", { method: "POST", body: JSON.stringify(patch) }); toast("Gemt."); } catch (e) { toast("Fejl: " + e.message, "warning"); }
}
$("level").onchange = () => saveSettings({ status_level: $("level").value });
$("brieftime").onchange = () => saveSettings({ briefing_time: $("brieftime").value });
$("briefon").onchange = () => saveSettings({ briefing: $("briefon").checked });
$("backup").onclick = async () => { const r = await api("/api/backups", { method: "POST" }); toast("Backup gemt: " + r.name); loadSettings(); };

// ---- Philips Hue ----
let huePaired = false;
async function loadHue() {
  try {
    const h = await api("/api/hue"); huePaired = h.paired;
    $("huepair").textContent = h.paired ? "Afbryd Hue" : "Forbind Hue";
    if (!h.paired) { $("hue").textContent = "Ikke forbundet. Klik 'Forbind Hue' for at styre dine lamper med Jarvis."; return; }
    if (h.error) { $("hue").textContent = `Forbundet til broen på ${h.ip}, men den svarer ikke lige nu: ${h.error}`; return; }
    const o = h.overview;
    $("hue").textContent = `Forbundet (${h.ip}). Rum: ${o.rooms.map((r) => r.name + (r.on ? " (tændt)" : "")).join(", ") || "ingen"}. ` +
      `${o.lights.length} lamper, ${o.scenes.length} scener. Sig fx "tænd lyset i stuen" eller "dæmp stuen til 30 %".`;
  } catch { $("hue").textContent = ""; }
}
$("huepair").onclick = async () => {
  if (huePaired) {
    if (!confirm("Afbryde forbindelsen til Hue? Du kan altid forbinde igen.")) return;
    await api("/api/hue/forget", { method: "POST" }); toast("Hue er afbrudt."); return loadHue();
  }
  const btn = $("huepair"); btn.disabled = true;
  try {
    $("hue").textContent = "Leder efter din Hue Bridge…";
    const { bridges } = await api("/api/hue/discover", { method: "POST" });
    let ip = bridges[0] || null;
    if (!ip) {
      ip = prompt("Jeg kunne ikke finde broen automatisk. Skriv broens IP-adresse (står i Hue-appen under Indstillinger → Mine Hue Bridges → i).");
      if (!ip) { $("hue").textContent = "Ingen bro fundet."; return; }
    }
    $("hue").textContent = `Fandt broen (${ip}). Tryk nu på den runde knap oven på broen. Jeg venter op til 40 sekunder…`;
    toast("Tryk på den runde knap på din Hue Bridge nu.");
    for (let i = 0; i < 20; i++) {
      const r = await api("/api/hue/pair", { method: "POST", body: JSON.stringify({ ip }) });
      if (r.ok) { toast("Hue er forbundet! Prøv: \"tænd lyset i stuen\"."); return loadHue(); }
      if (r.reason !== "button") { $("hue").textContent = r.message; return; }
      await new Promise((res) => setTimeout(res, 2000));
    }
    $("hue").textContent = "Knappen blev ikke trykket i tide. Klik 'Forbind Hue' og prøv igen.";
  } catch (e) { $("hue").textContent = "Fejl: " + e.message; }
  finally { btn.disabled = false; }
};
function toast(text, level = "info") {
  const t = $("toast"); t.textContent = text; t.className = "toast " + level; t.hidden = false;
  clearTimeout(toast.h); toast.h = setTimeout(() => (t.hidden = true), 8000);
}
$("setpin").onclick = async () => {
  const old = prompt("Nuværende PIN (tom hvis ingen)") || null, n = prompt("Ny PIN (mindst 4 cifre)");
  if (!n) return;
  try { await api("/api/security/pin", { method: "POST", body: JSON.stringify({ new_pin: n, old_pin: old }) }); alert("PIN gemt."); loadSystem(); }
  catch (e) { alert("Fejl: " + e.message); }
};

// ---- live tilstand fra kernen ----
function connect() {
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws?token=${encodeURIComponent(token)}`);
  ws.onmessage = (ev) => { const m = JSON.parse(ev.data); if (m.kind === "state") { serverState = m.state; if (!voice.busy) showState(m.state); }
    if (m.kind === "notification") onNotification(m); };
  ws.onclose = () => setTimeout(connect, 2000);
}
connect();
// v0.9: velkomsten bliver sagt højt (én gang pr. opstart, ikke ved hver automatisk opdatering)
const GREETING = "Hvordan kan jeg hjælpe dig i dag, hr.?";
addMsg("jarvis", GREETING);
(async function greet() {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  let first = true;
  try { first = !sessionStorage.getItem("jarvis_greeted"); sessionStorage.setItem("jarvis_greeted", "1"); } catch {}
  if (!first) return;
  await sleep(2000);
  for (let i = 0; i < 25; i++) {   // vent op til 25 sek. på PC'ens egen stemme (den indlæses ved opstart)
    try { const s = await api("/api/voice/status"); if (!s.server?.ok || String(s.server.tts || "").startsWith("klar")) break; } catch { break; }
    await sleep(1000);
  }
  voice.ac = voice.ac || new AudioContext();
  try { await Promise.race([voice.ac.resume(), sleep(400)]); } catch {}
  if (voice.ac.state === "running") return voice.speak(GREETING);
  // browseren tillader først lyd efter et klik/tastetryk
  const go = () => { ["pointerdown", "keydown", "touchstart"].forEach((e) => removeEventListener(e, go, true)); voice.speak(GREETING); };
  ["pointerdown", "keydown", "touchstart"].forEach((e) => addEventListener(e, go, true));
  toast("Klik et sted i vinduet, så siger Jarvis hej. Browseren kræver et klik, før den må afspille lyd.");
})();

// ---- HUD: ur og status ----
function tickClock() {
  const d = new Date();
  $("clock").textContent = d.toLocaleTimeString("da-DK", { hour: "2-digit", minute: "2-digit" });
  $("date").textContent = d.toLocaleDateString("da-DK", { weekday: "long", day: "numeric", month: "long" });
}
tickClock(); setInterval(tickClock, 10000);
async function hudInfo() {
  try {
    const s = await api("/api/status");
    // ny version på PC'en? så genindlæs (også på iPhone), men ikke midt i en samtale
    $("hudinfo").textContent = `Modeller: ${s.models.length} · Værktøjer: ${s.tools.length} · Forbrug i dag $${s.budget.today.toFixed(2)}`;
  } catch {}
}
hudInfo(); setInterval(hudInfo, 30000);
// Ny version på PC'en? Tjek hvert 10. sekund og hver gang appen kommer frem igen (iPhone holder den gamle side i
// hukommelsen). Genindlæs straks, medmindre man er midt i at skrive.
const UIV = document.querySelector('meta[name="jarvis-ui-version"]')?.content || "";
async function checkVersion() {
  try {
    const v = (await (await fetch("/api/version", { cache: "no-store" })).json()).ui_version;
    if (UIV && v && v !== UIV) {
      if (document.activeElement?.value) { window.__pendingReload = true; return; }
      location.reload();
    }
  } catch {}
}
setInterval(checkVersion, 10000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) { checkVersion(); hudInfo(); } });
addEventListener("pageshow", (e) => { if (e.persisted) checkVersion(); });
addEventListener("focus", checkVersion);
document.addEventListener("focusout", () => { if (window.__pendingReload && !document.activeElement?.value) location.reload(); });

// ---- selvudvikling ----
const SD_STATUS = { proposed: "venter på dig", tests_failed: "tests fejlede", applied: "anvendt", rolled_back: "rullet tilbage", outdated: "forældet", discarded: "kasseret" };
// v0.9: ændringen vises i et stort, læsbart vindue med farver (grøn = tilføjet, rød = fjernet)
function showDiff(it, diff) {
  $("difftitle").textContent = it.summary || "Ændring";
  $("diffinfo").textContent = `${(it.files || []).join(", ")} · grøn = tilføjet, rød = fjernet`;
  const body = $("diffbody"); body.replaceChildren();
  if (!diff.trim()) { body.textContent = "(ingen ændringer)"; }
  for (const line of diff.split("\n")) {
    const d = document.createElement("div");
    d.className = line.startsWith("+++") || line.startsWith("---") ? "dfile" : line.startsWith("@@") ? "dhunk"
      : line.startsWith("+") ? "dadd" : line.startsWith("-") ? "ddel" : "dctx";
    d.textContent = line || " "; body.appendChild(d);
  }
  $("diffview").hidden = false;
}
$("diffclose")?.addEventListener("click", () => ($("diffview").hidden = true));
$("diffview")?.addEventListener("click", (e) => { if (e.target.id === "diffview") $("diffview").hidden = true; });
async function loadSelfdev() {
  try {
    const items = await api("/api/selfdev");
    const ul = $("selfdev"); ul.innerHTML = "";
    if (!items.length) { ul.innerHTML = "<li>Ingen forslag endnu. Bed Jarvis om at forbedre sin egen kode.</li>"; return; }
    for (const it of items) {
      const li = document.createElement("li");
      const txt = document.createElement("span");
      txt.textContent = `${it.summary} `;
      const st = document.createElement("small"); st.textContent = `(${SD_STATUS[it.status] || it.status}${it.auto ? ", lagt ind af Jarvis selv" : ""}) ${it.files.join(", ")}`;
      if (it.sensitive?.length) { const w = document.createElement("b"); w.className = "warn"; w.textContent = " ⚠ ændrer følsomme filer – læs grundigt"; st.appendChild(w); }
      txt.appendChild(st);
      const btns = document.createElement("span"); btns.className = "btns";
      const mk = (label, fn) => { const b = document.createElement("button"); b.textContent = label; b.onclick = fn; btns.appendChild(b); };
      mk("Vis", async () => {
        const d = await api(`/api/selfdev/${it.id}/diff`);
        showDiff(it, d.diff || "");
      });
      const act = async (action, ask) => {
        const pin = prompt(ask); if (!pin) return;
        try {
          toast(action === "apply" ? "Kører tests i sandkassen…" : "Ruller tilbage…");
          const r = await api(`/api/selfdev/${it.id}/${action}`, { method: "POST", body: JSON.stringify({ pin }) });
          toast(r.message || (r.ok ? "Færdig." : "Fejlede."), r.ok ? "" : "warning");
        } catch (e) { toast("Fejl: " + e.message, "warning"); }
        loadSelfdev();
      };
      if (it.status === "proposed" || it.status === "tests_failed") mk("Godkend", () => act("apply", "Din PIN for at teste og anvende ændringen"));
      if (["proposed", "tests_failed", "outdated"].includes(it.status)) mk("Kassér", async () => {
        try { await api(`/api/selfdev/${it.id}/discard`, { method: "POST" }); toast("Forslaget er kasseret."); } catch (e) { toast("Fejl: " + e.message, "warning"); }
        loadSelfdev();
      });
      if (it.status === "applied") mk("Rul tilbage", () => act("rollback", "Din PIN for at rulle ændringen tilbage"));
      li.append(txt, btns); ul.appendChild(li);
    }
  } catch {}
}

function renderSelftest(s) {
  const st = $("selftest-status"), tb = $("selftest-table"); if (!st) return;
  const n = s.rows?.length || 0, ok = (s.rows || []).filter(r => r.result === "bestået").length;
  st.textContent = s.status === "running" ? `Kører… ${n} af 8 færdige` : s.status === "done" ? `Færdig: ${ok} af ${n} bestået · brugt $${(s.spent || 0).toFixed(3)}` : "";
  $("selftest").disabled = s.status === "running";
  tb.hidden = !n; const body = tb.querySelector("tbody"); body.innerHTML = "";
  for (const r of s.rows || []) {
    const tr = document.createElement("tr");
    for (const v of [r.test, r.result, r.model || "", r.sek ?? "", r.note || ""]) { const td = document.createElement("td"); td.textContent = v; tr.append(td); }
    tr.className = r.result === "bestået" ? "st-done" : "st-failed"; tr.title = r.svar || ""; body.append(tr);
  }
  clearTimeout(window._stPoll);
  if (s.status === "running") window._stPoll = setTimeout(async () => { try { renderSelftest(await api("/api/selftest")); } catch {} loadSelfdev(); }, 4000);
}
$("selftest")?.addEventListener("click", async () => {
  try { renderSelftest(await api("/api/selftest", { method: "POST" })); toast("Selvtesten kører. Det tager et par minutter."); }
  catch (e) { toast("Fejl: " + e.message, "warning"); }
});
(async () => { try { renderSelftest(await api("/api/selftest")); } catch {} })();

$("facemode")?.addEventListener("change", (e) => setFace(e.target.value));
if ($("facemode")) $("facemode").value = faceMode;

// ---- v0.8: statusbarer (grafikkort, CPU, RAM, disk, indlæste modeller) ----
function statBar(label, pct, val, warnAt = 75, hotAt = 90) {
  const d = document.createElement("div");
  const p = pct == null ? 0 : Math.max(0, Math.min(100, pct));
  d.className = "bar" + (p >= hotAt ? " hot" : p >= warnAt ? " warn" : "");
  const l = document.createElement("span"); l.textContent = label;
  const t = document.createElement("span"); t.className = "track";
  const f = document.createElement("span"); f.className = "fill"; f.style.width = p + "%"; t.append(f);
  const v = document.createElement("span"); v.className = "val"; v.textContent = val;
  d.append(l, t, v); return d;
}
function statGroup(name, bars) {
  const g = document.createElement("div"); g.className = "grp";
  const n = document.createElement("div"); n.className = "gname"; n.textContent = name; g.append(n, ...bars); return g;
}
const gpuHist = {};
function renderStats(el, s, compact) {
  const out = [];
  for (const g of s.gpus || []) {
    const memPct = g.mem_total ? 100 * g.mem_used / g.mem_total : null;
    // GPU-belastning vises som glidende gennemsnit (~15 sek.): korte spidser, mens Jarvis svarer, er normale
    const key = "g" + g.index; if (g.util != null && (el.id === "hudstats" || !matchMedia("(min-width: 901px)").matches)) { const h = (gpuHist[key] = gpuHist[key] || []); h.push(g.util); if (h.length > 5) h.shift(); }
    const avg = gpuHist[key]?.length ? gpuHist[key].reduce((x, y) => x + y, 0) / gpuHist[key].length : g.util;
    const bars = [statBar("GPU", avg, g.util == null ? "–" : `${Math.round(avg)} %`, 85, 97),
      statBar("VRAM", memPct, g.mem_total ? `${(g.mem_used / 1024).toFixed(1)}/${(g.mem_total / 1024).toFixed(0)} GB` : "–", 80, 94),
      statBar("Temp", g.temp == null ? null : g.temp, g.temp == null ? "–" : `${Math.round(g.temp)} °C`, 75, 85)];
    if (!compact && g.power != null) bars.push(statBar("Strøm", Math.min(100, g.power / 2), `${Math.round(g.power)} W`, 80, 95));
    if (!compact && g.fan != null) bars.push(statBar("Blæser", g.fan, `${Math.round(g.fan)} %`, 85, 97));
    out.push(statGroup(g.name || `GPU ${g.index}`, bars));
  }
  const sys = [];
  if (s.cpu != null) sys.push(statBar("CPU", s.cpu, `${Math.round(s.cpu)} %`));
  if (s.ram) sys.push(statBar("RAM", 100 * s.ram.used_gb / s.ram.total_gb, `${s.ram.used_gb}/${Math.round(s.ram.total_gb)} GB`, 80, 92));
  if (s.disk && !compact) sys.push(statBar("Disk", 100 * s.disk.used_gb / s.disk.total_gb, `${s.disk.used_gb}/${s.disk.total_gb} GB`, 85, 95));
  if (sys.length) out.push(statGroup("System", sys));
  if (!(s.gpus || []).length && !compact) {
    const n = document.createElement("div"); n.className = "models"; n.textContent = "Intet NVIDIA-grafikkort fundet (nvidia-smi svarer ikke)."; out.push(n);
  }
  const m = document.createElement("div"); m.className = "models";
  m.textContent = (s.models || []).length ? "Indlæst: " + s.models.map((x) => `${x.name} (${x.vram_gb} GB)`).join(", ") : "Ingen lokal model indlæst lige nu";
  out.push(m);
  el.replaceChildren(...out);
}
let statsTimer = null;
async function pollStats() {
  const hud = $("hudstats"), tab = $("sysstats");
  const wide = window.matchMedia("(min-width: 901px)").matches;
  const sysOpen = tab && document.getElementById("tab-system")?.classList.contains("active");
  if (document.hidden || (!wide && !sysOpen)) return;
  try {
    const s = await api("/api/system/stats");
    if (hud && wide) { renderStats(hud, s, true); hud.hidden = false; }
    if (tab && sysOpen) renderStats(tab, s, false);
  } catch { /* stille: status er kun pynt */ }
}
pollStats(); statsTimer = setInterval(pollStats, 3000);
document.querySelectorAll(".tab").forEach((b) => b.addEventListener("click", () => setTimeout(pollStats, 50)));
