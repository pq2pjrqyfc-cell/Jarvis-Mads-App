import { ParticleAvatar } from "./avatar.js";
import { Voice } from "./voice.js";

const params = new URLSearchParams(location.search);
let token = params.get("token") || "";
try { if (token) localStorage.setItem("jarvis_token", token); else token = localStorage.getItem("jarvis_token") || ""; } catch {}
if (params.get("token")) history.replaceState(null, "", "/");

const $ = (id) => document.getElementById(id);
const avatar = new ParticleAvatar($("avatar"));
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
  onLevel: (v) => avatar.setMic(v), onMouth: (v) => avatar.setMouth(v),
  onState: (s) => showState(s === "idle" ? serverState : s),
  onText: (t) => send(t),
  tts: async (text) => {
    if (piper === false) return null;
    const r = await fetch("/api/tts", { method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` }, body: JSON.stringify({ text }) });
    if (r.status === 404) { piper = false; return null; }
    return r.ok ? r.arrayBuffer() : null;
  },
});
let piper = null;
$("mic").onclick = () => voice.pushToTalk();
$("wake").onchange = (e) => voice.setWake(e.target.checked);

async function send(text) {
  if (!text.trim()) return;
  addMsg("user", text);
  try {
    const r = await api("/api/chat", { method: "POST", body: JSON.stringify({ text, device: deviceName() }) });
    addMsg("jarvis", r.text, r.model + (r.tools_used?.length ? " · " + r.tools_used.join(", ") : ""));
    if (r.approval) askApproval(r.approval);
    if ($("speak").checked) voice.speak(r.text);
  } catch (e) { if (e.message !== "401") addMsg("jarvis", "Forbindelsen til kernen fejlede: " + e.message); }
}
$("chat").onsubmit = (e) => { e.preventDefault(); const v = $("msg").value; $("msg").value = ""; send(v); };

function deviceName() { return /Mobi|Android|iPhone|iPad/.test(navigator.userAgent) ? "mobile" : "desktop"; }

// ---- godkendelser ----
function askApproval(p) {
  $("approval").hidden = false;
  $("approval-text").textContent = `Jarvis vil udføre "${p.tool}" (${p.risk}). ${p.reason}\n${JSON.stringify(p.args)}`;
  $("approval-pin").hidden = !p.require_pin; $("approval-pin").value = "";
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
  if (b.dataset.tab === "memory") loadMemory(); if (b.dataset.tab === "system") loadSystem();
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
  loadHue();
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
    if (m.kind === "notification") toast(m.text, m.level); };
  ws.onclose = () => setTimeout(connect, 2000);
}
connect();
addMsg("jarvis", "Hvordan kan jeg hjælpe dig i dag, hr.?");
