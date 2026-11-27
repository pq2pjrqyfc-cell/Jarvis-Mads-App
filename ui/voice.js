// Stemme i browseren (fase 1). Bruger Web Speech API til tale-til-tekst og tekst-til-tale,
// så Jarvis kan tale nu uden ekstra installation. Bemærk: Chromes talegenkendelse sender lyd
// til Googles server. Lokal wake word (openWakeWord) og lokal STT (faster-whisper) er næste fase,
// jf. docs/DEVELOPMENT_PLAN.md. Mikrofonen er kun aktiv, når brugeren har slået det til.
export class Voice {
  constructor({ onLevel, onMouth, onViseme, onWord, onState, onText, tts, stt }) {
    Object.assign(this, { onLevel, onMouth, onViseme, onWord, onState, onText, tts, stt });
    this.local = false;  // sand når PC'ens Whisper er klar (så sendes ingen lyd til Google)
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    this.supported = !!SR; this.SR = SR; this.wake = false; this.busy = false; this.followUntil = 0;
    this.talking = false; this.quietUntil = 0; this.lastSaid = "";
  }
  // ---------- Jarvis må ikke høre sig selv ----------
  // Mikrofonen er "døv", fra Jarvis begynder at svare, til lidt efter han er færdig
  // (rumklang + højttalerens forsinkelse, især Bluetooth). Browserens ekkodæmpning fanger ikke
  // altid lyd afspillet via Web Audio, så vi kan ikke stole på den alene.
  _deaf() { return this.talking || Date.now() < this.quietUntil; }
  _startTalk(text) {
    this.talking = true; this.lastSaid = String(text || "");
    try { this.wr?.abort(); } catch {}   // browser-genkendelse: smid alt, der er hørt indtil nu
  }
  _endTalk() {
    const lat = this.ac ? ((this.ac.outputLatency || 0) + (this.ac.baseLatency || 0)) * 1000 : 0;
    this.talking = false; this.quietUntil = Date.now() + 700 + lat; this.followUntil = Date.now() + 20000;
  }
  // sikkerhedsnet: er teksten næsten de samme ord, som Jarvis lige har sagt, er det ekko
  _isEcho(t) {
    const words = (s) => s.toLowerCase().replace(/[^\p{L}\p{N}\s]/gu, " ").split(/\s+/).filter(Boolean);
    const said = new Set(words(this.lastSaid)), heard = words(t);
    if (heard.length < 3 || !said.size || Date.now() > this.quietUntil + 8000) return false;
    return heard.filter((w) => said.has(w)).length / heard.length >= 0.6;
  }
  _rec(continuous) {
    const r = new this.SR(); r.lang = "da-DK"; r.continuous = continuous; r.interimResults = false; return r;
  }
  async _meter() {
    if (this.analyser) return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const ac = new AudioContext(), src = ac.createMediaStreamSource(stream);
      this.analyser = ac.createAnalyser(); this.analyser.fftSize = 512; src.connect(this.analyser);
      const buf = new Uint8Array(this.analyser.fftSize);
      const loop = () => { this.analyser.getByteTimeDomainData(buf); let s = 0;
        for (const v of buf) s += ((v - 128) / 128) ** 2; this.onLevel(Math.min(1, Math.sqrt(s / buf.length) * 4)); requestAnimationFrame(loop); };
      loop();
    } catch { /* ingen mikrofon-adgang */ }
  }
  // ---------- lokal tale (Whisper på PC'en): optag, stop ved stilhed, send til Jarvis ----------
  async _stream() {
    if (this.stream) return this.stream;
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    const ac = this.micAc = new AudioContext(), src = ac.createMediaStreamSource(this.stream);
    this.analyser = ac.createAnalyser(); this.analyser.fftSize = 1024; src.connect(this.analyser);
    return this.stream;
  }
  _level() {
    const buf = new Uint8Array(this.analyser.fftSize); this.analyser.getByteTimeDomainData(buf); let s = 0;
    for (const v of buf) s += ((v - 128) / 128) ** 2; return Math.sqrt(s / buf.length);
  }
  // optag ét udsagn: starter når der tales (eller med det samme), stopper efter 0,8 sek. stilhed / 10 sek.
  async _utterance({ waitForSpeech }) {
    const stream = await this._stream();
    const mime = ["audio/webm;codecs=opus", "audio/mp4", "audio/webm"].find((m) => window.MediaRecorder?.isTypeSupported?.(m)) || "";
    let noise = 0.01; for (let i = 0; i < 5; i++) { noise = Math.max(noise * 0.8, this._level()); await new Promise((r) => setTimeout(r, 20)); }
    const th = Math.max(0.02, noise * 2.5);
    if (waitForSpeech) {
      while (this.wake && !this.busy && !this._deaf() && this._level() < th) { this.onLevel(this._level() * 4); await new Promise((r) => setTimeout(r, 50)); }
      if (!this.wake || this.busy || this._deaf()) return null;
    }
    const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined), parts = [];
    rec.ondataavailable = (e) => e.data.size && parts.push(e.data);
    const done = new Promise((r) => (rec.onstop = r));
    rec.start(200);
    const t0 = Date.now(); let last = Date.now(), spoke = !waitForSpeech ? false : true, echo = false;
    while (Date.now() - t0 < 10000) {
      if (waitForSpeech && this._deaf()) { echo = true; break; }   // Jarvis begyndte at tale: kassér optagelsen
      const l = this._level(); this.onLevel(Math.min(1, l * 4));
      if (l > th) { last = Date.now(); spoke = true; }
      if (spoke && Date.now() - last > 800) break;
      if (!spoke && Date.now() - t0 > 4000) break;
      await new Promise((r) => setTimeout(r, 50));
    }
    rec.stop(); await done; this.onLevel(0);
    if (!spoke || echo) return null;
    return new Blob(parts, { type: rec.mimeType || "audio/webm" });
  }
  async _localPTT() {
    this.busy = true; this.onState("listening");
    try {
      const blob = await this._utterance({ waitForSpeech: false });
      if (blob) { this.onState("thinking"); const r = await this.stt(blob); if (r?.text) this.onText(r.text, r.ticket); }
    } catch (e) { console.warn("lokal tale fejlede", e); }
    this.busy = false; this.onState("idle");
  }
  async _localWake() {
    while (this.wake) {
      if (this.busy || this._deaf()) { await new Promise((r) => setTimeout(r, 150)); continue; }
      let blob = null;
      try { blob = await this._utterance({ waitForSpeech: true }); } catch { await new Promise((r) => setTimeout(r, 1000)); }
      if (!blob || !this.wake) continue;
      const r = await this.stt(blob).catch(() => null), t = (r?.text || "").trim();
      if (!t || this._isEcho(t)) continue;
      const m = t.match(/^(.*?\b)?(jarvis|javis|jarvi|djarvis)\b[,.!\s]*(.*)$/i);
      // samtalen fortsætter uden wake word (Q5) – men kun hvis stemme-ID ikke siger "ikke Mads"
      const following = Date.now() < this.followUntil && r?.owner !== false;
      if (m || following) {
        const cmd = m ? m[3] : t;
        if (cmd) this.onText(cmd, r.ticket); else { this.onState("listening"); this.speak("Ja, hr.?"); }
        this.followUntil = Date.now() + 20000;
      }
    }
  }
  pushToTalk() {
    if (this.local) return this._localPTT();
    if (!this.supported) return alert("Denne browser understøtter ikke talegenkendelse. Brug Chrome eller Edge.");
    this._meter(); const r = this._rec(false); this.busy = true; this.onState("listening");
    r.onresult = (e) => this.onText(e.results[0][0].transcript);
    r.onend = () => { this.busy = false; this.onState("idle"); };
    r.start();
  }
  setWake(on) {
    this.wake = on; if (!on) { this.wr?.stop(); return; }
    if (this.local) { this._localWake(); return; }
    if (!this.supported) return alert("Wake word kræver Chrome eller Edge i denne version.");
    this._meter(); this._listenWake();
  }
  _listenWake() {
    if (!this.wake) return;
    if (this._deaf()) { clearTimeout(this.wakeRetry); this.wakeRetry = setTimeout(() => this._listenWake(), 250); return; }
    const r = this._rec(true); this.wr = r;
    r.onresult = (e) => {
      const t = e.results[e.results.length - 1][0].transcript.trim();
      if (this._deaf() || this._isEcho(t)) return;
      const m = t.match(/^(.*?\b)?(jarvis|javis|jarvi)\b[,.\s]*(.*)$/i);
      const following = Date.now() < this.followUntil; // samtalen fortsætter uden wake word (Q5)
      if (m || following) {
        const cmd = m ? m[3] : t;
        if (cmd) this.onText(cmd); else { this.onState("listening"); this.speak("Jeg lytter, hr."); }
        this.followUntil = Date.now() + 20000;
      }
    };
    r.onend = () => { if (this.wr === r) { clearTimeout(this.wakeRetry); this.wakeRetry = setTimeout(() => this._listenWake(), 300); } };
    try { r.start(); } catch {}
  }
  // Foretræk lokal Piper-stemme (via kernen). Mundbevægelse styres af lydens faktiske styrke.
  // Tal i bidder: første sætning (eller sætningsled) hentes og afspilles med det samme, mens resten
  // laves i baggrunden. Så starter oplæsningen efter ca. ét sekund i stedet for når HELE svaret er lavet.
  async speak(text) {
    const id = (this.speakId = (this.speakId || 0) + 1);
    this._startTalk(text);   // døv fra nu af – også mens stemmen hentes
    try { speechSynthesis?.cancel(); } catch {}
    try { const s = this.src; this.src = null; s?.stop(); } catch {}
    const parts = speechChunks(text);
    let played = 0;
    if (this.tts && parts.length) {
      try {
        // Flydende oplæsning (v0.9): hold altid 2 bidder i kø hos stemmeserveren, og mål hvor hurtigt den
        // laver lyd. Er den langsommere end oplæsningen, venter vi lidt ekstra i starten (i stedet for at
        // stoppe midt i teksten), så resten altid er klar i tide.
        const t0 = performance.now(), q = [];
        const want = (i) => { while (q.length <= Math.min(i + 2, parts.length - 1)) q.push(this.tts(parts[q.length]).catch(() => null)); };
        want(0);
          for (let i = 0; i < parts.length; i++) {
          want(i);
          const buf = await q[i];
          if (id !== this.speakId) return;            // et nyt svar har taget over
          if (!buf) break;
          if (i === 0 && parts.length > 1) {
            const dur = wavSeconds(buf), synth = (performance.now() - t0) / 1000;
            if (dur > 0.1) {
              // Bid k er klar efter sum(syntese af bid 0..k) og skal spilles efter sum(lyd af bid 0..k-1).
              // Start så sent, at det gælder for ALLE bidder (+ lidt margin), i stedet for at stoppe undervejs.
              const rtf = (synth / dur) * 1.05, spc = dur / parts[0].length;
              let cumLen = parts[0].length, worst = 0;
              for (let k = 1; k < parts.length; k++) {
                const readyAt = rtf * spc * (cumLen + parts[k].length);   // fra start af syntesen
                const playAt = synth + spc * cumLen;                       // hvis vi starter nu
                worst = Math.max(worst, readyAt - playAt);
                cumLen += parts[k].length;
              }
              const lead = worst > 0 ? worst + 0.25 : 0;
              this.lastRtf = rtf;
              if (lead > 0) await new Promise((r) => setTimeout(r, Math.min(lead, 4) * 1000));
              if (id !== this.speakId) return;
            }
          }
          await this._play(buf);
          if (id !== this.speakId) return;
          played++;
        }
      } catch { /* fald tilbage til browserens stemme for resten */ }
      if (id !== this.speakId) return;
      if (played === parts.length) return this._finish();
    }
    if (!this._speakBrowser(parts.slice(played).join(" ") || text)) this._finish();
  }
  _finish() { this.busy = false; this.onViseme?.({}); this.onMouth(0, 0); this.onState("idle"); this._endTalk(); }
  async _play(buf) {
    this.ac = this.ac || new AudioContext();
    if (this.ac.state === "suspended") await this.ac.resume();
    try { this.src?.stop(); } catch {} this.src = null;   // det gamle klips onended må ikke "vække" mikrofonen
    const audio = await this.ac.decodeAudioData(buf);
    // 1) Analysér HELE lydklippet på forhånd -> tidslinje af mundstillinger (visemer) hver 10. ms.
    //    Princippet fra wLipSync/HeadAudio: formanter (F1 = kæbeåbning, F2 = bred/rund) og
    //    energi i diskanten (s-lyde). Da vi kender lyden på forhånd, kan munden starte lidt FØR lyden,
    //    som en rigtig mund gør (ca. 60 ms).
    const tl = visemeTimeline(audio);
    // 2) "Jarvis"-klang: lidt dybere, rolig, varm bund, klar diskant og en svag rumklang.
    const fx = this.jarvisFx !== false;
    const src = this.ac.createBufferSource(); src.buffer = audio;
    if (fx) src.playbackRate.value = 0.97;
    const out = fx ? jarvisChain(this.ac) : { input: this.ac.destination };
    const an = this.ac.createAnalyser(); an.fftSize = 512;
    src.connect(an); an.connect(out.input); this.src = src;
    const data = new Uint8Array(an.fftSize);
    this.busy = true; this.onState("speaking");
    // Synk: lyden starter præcist om 50 ms (t0), og vi trækker højttalerens forsinkelse fra
    // (outputLatency/baseLatency er 20-200 ms på Windows og Bluetooth). Ellers løber munden foran lyden.
    let playing = true; const t0 = this.ac.currentTime + 0.05, rate = src.playbackRate.value, lead = this.lipLead ?? 0.05;
    const lat = () => (this.ac.outputLatency || 0) + (this.ac.baseLatency || 0);
    const loop = () => {
      if (!playing) return;
      const heard = this.ac.currentTime - t0 - lat();
      if (heard < -lead) { requestAnimationFrame(loop); return; }
      const i = Math.floor((heard * rate + lead) * 100);
      const v = tl[Math.min(tl.length - 1, Math.max(0, i))];
      an.getByteTimeDomainData(data); let s2 = 0; for (const x of data) s2 += ((x - 128) / 128) ** 2;
      this.onLevel?.(0);
      if (v) { this.onViseme ? this.onViseme(v) : this.onMouth(v.open, v.wide - v.round); }
      requestAnimationFrame(loop);
    };
    return new Promise((resolve) => {
      // slut på denne bid: speak() afgør, om der kommer mere (munden lukkes kort mellem sætningerne)
      src.onended = () => { playing = false; if (this.src === src) this.onViseme?.({}); resolve(); };
      src.start(t0); loop();
    });
  }
  _speakBrowser(text) {
    if (!("speechSynthesis" in window)) return false;
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text.replace(/[*_#`]/g, "")); this.utt = u;
    const voices = speechSynthesis.getVoices();
    u.voice = voices.find((v) => /da/i.test(v.lang) && /male|mand|jeppe|christel/i.test(v.name)) || voices.find((v) => /da/i.test(v.lang)) || null;
    u.lang = "da-DK"; u.rate = 1.02; u.pitch = 0.85;
    // ingen rå lyd at analysere her -> munden følger bogstaverne i det ord, der siges lige nu
    let gotBoundary = false, timer = null;
    const say = (w) => (this.onWord ? this.onWord(w, u.rate) : this.onMouth(0.6));
    u.onboundary = (e) => { gotBoundary = true; clearTimeout(timer); say(text.slice(e.charIndex).split(/\s/)[0]); };
    u.onstart = () => {
      this.busy = true; this.onState("speaking");
      // iPhone/Safari sender ofte ingen ord-signaler: så går vi ordene igennem med en anslået taletakt
      const words = text.replace(/[*_#`]/g, "").split(/\s+/).filter(Boolean); let k = 0;
      const step = () => { if (gotBoundary || k >= words.length || !this.busy) return;
        const w = words[k++]; say(w); timer = setTimeout(step, (w.length * 70 + 90) / u.rate); };
      timer = setTimeout(step, 250);
    };
    u.onend = u.onerror = () => {
      clearTimeout(timer);
      if (this.utt !== u) return;     // afbrudt af et nyt svar
      this._finish();
    };
    speechSynthesis.speak(u);
    return true;
  }
}

// ---------- opdeling i talebidder ----------
// Første bid er kort (hurtig start), de næste samles til ca. 220 tegn (færre pauser og kald).
// varighed af en WAV-fil ud fra headeren (sekunder)
export function wavSeconds(buf) {
  try {
    const v = new DataView(buf), byteRate = v.getUint32(28, true);
    return byteRate > 0 ? (buf.byteLength - 44) / byteRate : 0;
  } catch { return 0; }
}

export function speechChunks(text) {
  const clean = String(text || "").replace(/```[\s\S]*?```/g, " ").replace(/[*_#`>]/g, "").replace(/\s+/g, " ").trim();
  if (!clean) return [];
  const sents = clean.split(/(?<=[.!?:;])\s+(?=[A-ZÆØÅ0-9"„(])(?<!\b(?:kl|ca|nr|fx|dvs|bl\.a|tlf)\.\s+)/).filter(Boolean);
  let first = sents.shift();
  if (first.length > 90) {                     // lang første sætning: del ved første komma efter 25 tegn
    const k = first.indexOf(",", 25);
    if (k > 0 && k < first.length - 10) { sents.unshift(first.slice(k + 1).trim()); first = first.slice(0, k + 1); }
  }
  // lange sætninger deles ved komma, så bidderne bliver små og ensartede (pauser falder ved komma/punktum)
  const fine = [];
  for (const s of sents) {
    if (s.length <= 110) { fine.push(s); continue; }
    let rest = s;
    while (rest.length > 110) {
      const k = rest.lastIndexOf(",", 100), cut = k > 35 ? k + 1 : -1;
      if (cut < 0) break;
      fine.push(rest.slice(0, cut).trim()); rest = rest.slice(cut).trim();
    }
    if (rest) fine.push(rest);
  }
  const out = [first]; let cur = "";
  for (const s of fine) {
    // ens, korte bidder (ca. én sætning): så er næste bid altid klar, før den forrige er læst op,
    // når stemmen er lige så hurtig som oplæsningen. Voksende bidder gav pauser midt i teksten (v0.9).
    const lim = Math.max(70, Math.min(130, out[out.length - 1].length * 1.6));
    if (cur && cur.length + s.length > lim) { out.push(cur); cur = s; } else cur = cur ? cur + " " + s : s;
  }
  if (cur) out.push(cur);
  return out;
}

// ---------- lydanalyse til visemer ----------
function fft(re, im) {                        // radix-2, in-place
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) { let bit = n >> 1; for (; j & bit; bit >>= 1) j ^= bit; j ^= bit;
    if (i < j) { [re[i], re[j]] = [re[j], re[i]]; [im[i], im[j]] = [im[j], im[i]]; } }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = -2 * Math.PI / len, wr = Math.cos(ang), wi = Math.sin(ang);
    for (let i = 0; i < n; i += len) { let cr = 1, ci = 0;
      for (let k = 0; k < len / 2; k++) {
        const a = i + k, b = a + len / 2, tr = re[b] * cr - im[b] * ci, ti = re[b] * ci + im[b] * cr;
        re[b] = re[a] - tr; im[b] = im[a] - ti; re[a] += tr; im[a] += ti;
        const nr = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = nr; } } }
}
export function visemeTimeline(audio) {
  const x = audio.getChannelData(0), sr = audio.sampleRate, hop = Math.round(sr / 100), N = 1024;
  const win = new Float32Array(N).map((_, i) => 0.5 - 0.5 * Math.cos(2 * Math.PI * i / (N - 1)));
  const hz = sr / N, frames = [];
  let peak = 1e-6;
  for (let p = 0; p + N < x.length + N; p += hop) {
    const re = new Float32Array(N), im = new Float32Array(N); let e = 0;
    for (let i = 0; i < N; i++) { const v = x[p + i - N / 2] || 0; re[i] = v * win[i]; e += v * v; }
    fft(re, im);
    const mag = (lo, hi) => { let s = 0, w = 0, c = 0;
      for (let k = Math.floor(lo / hz); k <= Math.min(N / 2 - 1, hi / hz); k++) { const m = Math.hypot(re[k], im[k]); s += m; w += m * k * hz; c++; }
      return { e: s / Math.max(1, c), f: s ? w / s : 0 }; };
    const b1 = mag(200, 1000), b2 = mag(900, 2800), b3 = mag(4000, Math.min(9000, sr / 2 - 1)), lo = mag(80, 400);
    const rms = Math.sqrt(e / N); peak = Math.max(peak, rms);
    frames.push({ rms, f1: b1.f, f2: b2.f, e1: b1.e, e2: b2.e, hi: b3.e, lo: lo.e });
  }
  // lokal top (±120 ms) -> stavelseskurve, så munden lukker mere mellem stavelserne (tydeligere synk)
  const locMax = frames.map((_, i) => { let m = 1e-6; for (let j = Math.max(0, i - 12); j < Math.min(frames.length, i + 13); j++) m = Math.max(m, frames[j].rms); return m; });
  const out = frames.map((fr, i) => {
    const lvl = Math.min(1, fr.rms / (peak * 0.6));
    const syl = Math.pow(Math.min(1, fr.rms / locMax[i]), 0.8);
    const tot = fr.e1 + fr.e2 + fr.hi + 1e-9;
    const voiced = lvl > 0.08;
    const sib = fr.hi / tot;                                       // s, f, t: meget diskant
    const v = { open: 0, wide: 0, round: 0, closed: 0, fv: 0, teeth: 0 };
    if (!voiced) {
      // kort stilhed midt i tale = lukkede læber (m/b/p) eller tunge-lukke; lang stilhed = hvile
      const prev = frames.slice(Math.max(0, i - 12), i).some((f) => f.rms / peak > 0.15);
      const next = frames.slice(i + 1, i + 13).some((f) => f.rms / peak > 0.15);
      if (prev && next) v.closed = 0.9;
      return v;
    }
    if (sib > 0.3) { v.teeth = 1; v.open = 0.12 + 0.1 * lvl; v.wide = 0.5; if (fr.lo / tot < 0.15) v.fv = 0.4; return v; }
    if (fr.lo > 2.2 * (fr.e1 + 1e-9) && fr.e2 < fr.lo * 0.06 && fr.hi < fr.lo * 0.05) { v.closed = 0.7; v.open = 0.05; return v; } // m/n (næselyd)
    // vokaler: F1 (kæbe) styrer åbning, F2 bred (i/e) eller rund (o/u)
    const f1n = Math.max(0, Math.min(1, (fr.f1 - 300) / 450));
    const f2n = Math.max(0, Math.min(1, (fr.f2 - 1100) / 900));
    v.open = Math.min(1, (0.25 + 0.75 * f1n) * (0.35 + 0.75 * lvl) * (0.35 + 0.65 * syl));
    v.wide = Math.max(0, f2n - 0.35) * 1.4;
    v.round = Math.max(0, 0.45 - f2n) * 2 * (1 - 0.5 * f1n);
    v.teeth = 0.3 * f2n;
    return v;
  });
  // let udglatning (3 frames) så munden ikke flimrer
  return out.map((v, i) => { const a = out[i - 1] || v, c = out[i + 1] || v, r = {};
    for (const k in v) r[k] = 0.25 * a[k] + 0.5 * v[k] + 0.25 * c[k]; return r; });
}
// "Jarvis"-klang: varm bund, klar top, let kompression og en kort, svag rumklang
function jarvisChain(ac) {
  if (ac.__jarvis) return ac.__jarvis;
  const low = ac.createBiquadFilter(); low.type = "lowshelf"; low.frequency.value = 180; low.gain.value = 3;
  const mud = ac.createBiquadFilter(); mud.type = "peaking"; mud.frequency.value = 420; mud.Q.value = 1; mud.gain.value = -2.5;
  const pres = ac.createBiquadFilter(); pres.type = "peaking"; pres.frequency.value = 3200; pres.Q.value = 0.9; pres.gain.value = 2.5;
  const air = ac.createBiquadFilter(); air.type = "highshelf"; air.frequency.value = 8000; air.gain.value = 2;
  const comp = ac.createDynamicsCompressor(); comp.threshold.value = -20; comp.ratio.value = 3; comp.attack.value = 0.005; comp.release.value = 0.15;
  const verb = ac.createConvolver(), len = Math.floor(ac.sampleRate * 0.45), ir = ac.createBuffer(2, len, ac.sampleRate);
  for (let ch = 0; ch < 2; ch++) { const d = ir.getChannelData(ch); for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, 3.2); }
  verb.buffer = ir;
  const wet = ac.createGain(); wet.gain.value = 0.11; const dry = ac.createGain(); dry.gain.value = 1;
  low.connect(mud); mud.connect(pres); pres.connect(air); air.connect(comp);
  comp.connect(dry); comp.connect(verb); verb.connect(wet); dry.connect(ac.destination); wet.connect(ac.destination);
  return (ac.__jarvis = { input: low });
}
