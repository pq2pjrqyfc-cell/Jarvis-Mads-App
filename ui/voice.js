// Stemme i browseren (fase 1). Bruger Web Speech API til tale-til-tekst og tekst-til-tale,
// så Jarvis kan tale nu uden ekstra installation. Bemærk: Chromes talegenkendelse sender lyd
// til Googles server. Lokal wake word (openWakeWord) og lokal STT (faster-whisper) er næste fase,
// jf. docs/DEVELOPMENT_PLAN.md. Mikrofonen er kun aktiv, når brugeren har slået det til.
export class Voice {
  constructor({ onLevel, onMouth, onState, onText, tts }) {
    Object.assign(this, { onLevel, onMouth, onState, onText, tts });
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    this.supported = !!SR; this.SR = SR; this.wake = false; this.busy = false; this.followUntil = 0;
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
  pushToTalk() {
    if (!this.supported) return alert("Denne browser understøtter ikke talegenkendelse. Brug Chrome eller Edge.");
    this._meter(); const r = this._rec(false); this.busy = true; this.onState("listening");
    r.onresult = (e) => this.onText(e.results[0][0].transcript);
    r.onend = () => { this.busy = false; this.onState("idle"); };
    r.start();
  }
  setWake(on) {
    this.wake = on; if (!on) { this.wr?.stop(); return; }
    if (!this.supported) return alert("Wake word kræver Chrome eller Edge i denne version.");
    this._meter(); this._listenWake();
  }
  _listenWake() {
    if (!this.wake) return;
    const r = this._rec(true); this.wr = r;
    r.onresult = (e) => {
      const t = e.results[e.results.length - 1][0].transcript.trim();
      const m = t.match(/^(.*?\b)?(jarvis|javis|jarvi)\b[,.\s]*(.*)$/i);
      const following = Date.now() < this.followUntil; // samtalen fortsætter uden wake word (Q5)
      if (m || following) {
        const cmd = m ? m[3] : t;
        if (cmd) this.onText(cmd); else { this.onState("listening"); this.speak("Jeg lytter, hr."); }
        this.followUntil = Date.now() + 20000;
      }
    };
    r.onend = () => setTimeout(() => this._listenWake(), 300);
    try { r.start(); } catch {}
  }
  // Foretræk lokal Piper-stemme (via kernen). Mundbevægelse styres af lydens faktiske styrke.
  async speak(text) {
    if (this.tts) {
      try {
        const buf = await this.tts(text);
        if (buf) return this._play(buf);
      } catch { /* fald tilbage til browserens stemme */ }
    }
    this._speakBrowser(text);
  }
  async _play(buf) {
    this.ac = this.ac || new AudioContext();
    if (this.ac.state === "suspended") await this.ac.resume();
    this.src?.stop();
    const audio = await this.ac.decodeAudioData(buf);
    const src = this.ac.createBufferSource(), an = this.ac.createAnalyser();
    an.fftSize = 512; src.buffer = audio; src.connect(an); an.connect(this.ac.destination); this.src = src;
    const data = new Uint8Array(an.fftSize), freq = new Uint8Array(an.frequencyBinCount);
    const hz = this.ac.sampleRate / an.fftSize, band = (lo, hi) => {
      let s = 0, n = 0; for (let i = Math.floor(lo / hz); i <= Math.min(freq.length - 1, hi / hz); i++) { s += freq[i]; n++; }
      return n ? s / n / 255 : 0; };
    this.busy = true; this.onState("speaking");
    let playing = true;
    const loop = () => {
      if (!playing) return;
      an.getByteTimeDomainData(data); an.getByteFrequencyData(freq); let s = 0;
      for (const v of data) s += ((v - 128) / 128) ** 2;
      const rms = Math.sqrt(s / data.length);
      // åbning fra lydstyrken; form fra klangen: meget diskant = bred mund (i/e/s), meget bas = rund (o/u)
      const low = band(150, 900), high = band(2200, 6500);
      const open = Math.max(0, Math.min(1, (rms - 0.015) * 6.5));
      const shape = Math.max(-1, Math.min(1, ((high + 0.02) / (low + 0.02) - 0.45) * 2.2));
      this.onMouth(open, shape); requestAnimationFrame(loop);
    };
    src.onended = () => { playing = false; this.busy = false; this.onMouth(0, 0); this.onState("idle"); this.followUntil = Date.now() + 20000; };
    src.start(); loop();
  }
  _speakBrowser(text) {
    if (!("speechSynthesis" in window)) return;
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text.replace(/[*_#`]/g, ""));
    const voices = speechSynthesis.getVoices();
    u.voice = voices.find((v) => /da/i.test(v.lang) && /male|mand|jeppe|christel/i.test(v.name)) || voices.find((v) => /da/i.test(v.lang)) || null;
    u.lang = "da-DK"; u.rate = 1.02; u.pitch = 0.85;
    u.onstart = () => { this.busy = true; this.onState("speaking"); };
    u.onboundary = () => this.onMouth(0.5 + Math.random() * 0.5);
    u.onend = () => { this.busy = false; this.onMouth(0); this.onState("idle"); this.followUntil = Date.now() + 20000; };
    speechSynthesis.speak(u);
  }
}
