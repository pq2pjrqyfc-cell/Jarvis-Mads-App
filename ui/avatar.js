// Holografisk partikel-avatar bygget direkte fra referencebilledet (Q9).
// Punkterne samples fra ui/assets/avatar_reference.png, så identiteten er brugerens eget ansigt.
// v0.6: prikkerne aflæses i fuld opløsning (alle prikker i billedet) og suppleres med ekstra prikker
// mellem dem efter billedets lysstyrke, så ansigtet bliver mere detaljeret og ligner billedet.
// Svævet er holdt lille, så identiteten bevares. Munden styres af visemer (mundstillinger) fra talen:
// åbning (kæbe), bred (i/e), rund (o/u), lukket (m/b/p), f/v (underlæbe mod tænder) og s (tænder).
// Tilstande: standby, listening, thinking, speaking, working, approval, error.
const TAU = Math.PI * 2;

export class ParticleAvatar {
  constructor(canvas, src = "/ui/assets/avatar_reference.png") {
    this.c = canvas; this.ctx = canvas.getContext("2d");
    this.points = []; this.dust = []; this.state = "standby";
    this.open = 0; this.openTarget = 0; this.shape = 0; this.shapeTarget = 0; this.lastAudio = 0;
    this.vis = { open: 0, wide: 0, round: 0, closed: 0, fv: 0, teeth: 0 }; this.visT = { ...this.vis };
    this.synth = null;   // tekstbaseret visem-tidslinje (når browserens stemme bruges)
    this.mic = 0; this.t = 0; this.colors = {
      standby: [0, 200, 255], listening: [60, 230, 255], thinking: [120, 170, 255],
      speaking: [0, 220, 255], working: [0, 255, 200], approval: [255, 180, 40], error: [255, 60, 70] };
    this.col = [...this.colors.standby];
    this.sprite = this._sprite();
    const img = new Image(); img.src = src; img.onload = () => this._sample(img);
    addEventListener("resize", () => this._resize()); this._resize();
    for (let i = 0; i < 70; i++) this.dust.push(this._newDust(true));
    requestAnimationFrame((ts) => this._frame(ts));
  }
  _sprite() {
    const s = document.createElement("canvas"); s.width = s.height = 32; const g = s.getContext("2d");
    const r = g.createRadialGradient(16, 16, 0, 16, 16, 16);
    r.addColorStop(0, "rgba(255,255,255,1)"); r.addColorStop(0.25, "rgba(255,255,255,0.8)");
    r.addColorStop(1, "rgba(255,255,255,0)"); g.fillStyle = r; g.fillRect(0, 0, 32, 32); return s;
  }
  _resize() {
    const d = devicePixelRatio || 1, r = this.c.getBoundingClientRect();
    this.c.width = Math.max(1, r.width * d); this.c.height = Math.max(1, r.height * d); this.ctx.setTransform(d, 0, 0, d, 0, 0);
    this.w = r.width; this.h = r.height;
  }
  _sample(img) {
    const N = 512, off = document.createElement("canvas"); off.width = off.height = N;
    const g = off.getContext("2d"); g.drawImage(img, 0, 0, N, N);
    const d = g.getImageData(0, 0, N, N).data, B = new Float32Array(N * N);
    for (let i = 0; i < N * N; i++) B[i] = Math.max(d[i * 4 + 1] * 0.6, d[i * 4 + 2]);
    // sløret kopi = hvor lyst området er (bruges til de ekstra prikker)
    const blur = new Float32Array(N * N), R = 4;
    for (let y = R; y < N - R; y++) for (let x = R; x < N - R; x++) {
      let s2 = 0; for (let dy = -R; dy <= R; dy += 2) for (let dx = -R; dx <= R; dx += 2) s2 += B[(y + dy) * N + x + dx];
      blur[y * N + x] = s2 / 25;
    }
    const taken = new Uint8Array(N * N), mobile = Math.min(innerWidth, innerHeight) < 600;
    const add = (x, y, v, fill) => {
      const nx = x / N - 0.5, ny = y / N - 0.5;
      this.points.push(this._point(nx, ny, v, fill));
      for (let dy = -3; dy <= 3; dy++) for (let dx = -3; dx <= 3; dx++) {
        const X = Math.round(x) + dx, Y = Math.round(y) + dy; if (X >= 0 && Y >= 0 && X < N && Y < N) taken[Y * N + X] = 1; }
    };
    // 1) alle de rigtige prikker i billedet (lokale maksima)
    for (let y = 2; y < N - 2; y++) for (let x = 2; x < N - 2; x++) {
      const v = B[y * N + x]; if (v < 90) continue;
      let max = true;
      for (let dy = -2; dy <= 2 && max; dy++) for (let dx = -2; dx <= 2; dx++)
        if ((dx || dy) && B[(y + dy) * N + x + dx] > v) { max = false; break; }
      if (max) add(x, y, v / 255, false);
    }
    // 2) ekstra, mindre prikker imellem (sekskantet gitter), styrke efter billedets lysstyrke
    const step = mobile ? 4.6 : 3.6;
    for (let row = 0, y = 4; y < N - 4; y += step * 0.866, row++) for (let x = 4 + (row % 2) * step / 2; x < N - 4; x += step) {
      const X = Math.round(x), Y = Math.round(y), v = blur[Y * N + X];
      if (v < 38 || taken[Y * N + X]) continue;
      add(x + (Math.random() - 0.5), y + (Math.random() - 0.5), Math.min(1, v / 200) * 0.75, true);
    }
    // 3) inderlæber: usynlige i hvile, tegner mundåbningen når han taler (ingen tænder, Mads' ønske)
    for (let i = 0; i <= 26; i++) {
      const nx = -0.105 + 0.21 * i / 26;
      for (const kind of ["innerU", "innerL"]) {
        const p = this._point(nx, 0.172 - 2.0 * nx * nx, kind === "teeth" ? 0.55 : 0.9, false);
        p.kind = kind; p.amp = 0; this.points.push(p);
      }
    }
  }
  _point(nx, ny, v, fill) {
    const z = Math.sqrt(Math.max(0, 1 - (nx / 0.32) ** 2 - (ny / 0.45) ** 2)) * 0.25; // ellipsoide-dybde
    // ---- mundens anatomi (målt på referencebilledet: smilelinje ~0.172, mundvige ved ±0.12) ----
    const lineY = 0.172 - 2.0 * nx * nx, rel = ny - lineY;
    const zone = Math.exp(-((nx / 0.13) ** 2)), prof = Math.sqrt(Math.max(0, 1 - (nx / 0.125) ** 2));
    const upper = rel < 0.006 ? zone * Math.exp(-(((rel + 0.018) / 0.02) ** 2)) : 0;
    const lower = rel > -0.006 ? zone * Math.exp(-(((rel - 0.02) / 0.024) ** 2)) : 0;
    const corner = Math.exp(-(((Math.abs(nx) - 0.115) / 0.03) ** 2)) * Math.exp(-((rel / 0.03) ** 2));
    // hele hagen følger kæben (fuld vægt kort under underlæben), så man tydeligt ser, at han taler
    const jaw = rel > 0.01 ? Math.min(1, (rel - 0.01) / 0.06) * Math.exp(-((nx / 0.27) ** 2)) : 0;
    // huden mellem næse og overlæbe følger overlæben blødt (aftager op mod næsetippen)
    const philtrum = rel < -0.006 && rel > -0.1 ? Math.exp(-((nx / 0.09) ** 2)) * (1 - (-rel - 0.006) / 0.094) : 0;
    const cheek = Math.exp(-(((Math.abs(nx) - 0.16) / 0.05) ** 2)) * Math.exp(-(((rel + 0.04) / 0.06) ** 2));
    const gap = zone * Math.exp(-((rel / 0.009) ** 2));
    const lip = Math.max(upper, lower, corner);
    const edge = Math.min(1, Math.hypot(nx / 0.32, ny / 0.45));
    return {
      x: nx, y: ny, z, v, fill, upper, lower, corner, jaw, gap, cheek, prof, philtrum, kind: null,
      // lille, individuel svævebane: mindst på læber/øjne, lidt mere ude ved kanten, så billedet bevares
      amp: (0.0012 + 0.0035 * edge ** 3) * (1 - 0.85 * lip) * (fill ? 1.4 : 1),
      f1: 0.35 + Math.random() * 0.9, f2: 0.3 + Math.random() * 0.8, f3: 0.25 + Math.random() * 0.7,
      s1: Math.random() * TAU, s2: Math.random() * TAU, s3: Math.random() * TAU,
      tw: 0.8 + Math.random() * 2.4, seed: Math.random() * TAU,
    };
  }
  _newDust(anywhere = false) {
    const a = Math.random() * TAU, r = 0.28 + Math.random() * 0.35;
    return { x: Math.cos(a) * r, y: anywhere ? (Math.random() - 0.5) * 1.1 : 0.55, z: (Math.random() - 0.5) * 0.4,
      vy: -(0.008 + Math.random() * 0.025), vx: (Math.random() - 0.5) * 0.01, life: Math.random(), size: 0.5 + Math.random() };
  }
  setState(s) { if (this.colors[s]) this.state = s; }
  // open: 0..1 (hvor åben munden er), shape: -1 (rund "o/u") .. +1 (bred "i/e/s")
  setMouth(open, shape) {
    this.openTarget = Math.max(0, Math.min(1, open || 0));
    if (shape !== undefined) { this.shapeTarget = Math.max(-1, Math.min(1, shape)); this.lastAudio = performance.now(); }
  }
  setMic(a) { this.mic = a; }
  // visem fra lydanalysen: {open, wide, round, closed, fv, teeth} hver 0..1
  setViseme(v) {
    for (const k in this.visT) this.visT[k] = Math.max(0, Math.min(1, v[k] || 0));
    this.openTarget = this.visT.open; this.shapeTarget = this.visT.wide - this.visT.round;
    this.lastAudio = performance.now();
  }
  // browserens stemme: tidslinje af visemer ud fra teksten (startes ved hvert ord)
  speakText(word, rate = 1) { this.synth = { seq: textVisemes(word), t0: performance.now(), ms: 78 / rate }; }

  _hud(cx, cy, S, r, g, b, t) {
    const ctx = this.ctx, col = (a) => `rgba(${r},${g},${b},${a})`;
    ctx.globalCompositeOperation = "lighter"; ctx.lineCap = "round";
    const busy = this.state === "thinking" || this.state === "working";
    const speed = busy ? 2.2 : 1;
    // ydre tynd ring med tick-marks
    const R0 = S * 0.62;
    ctx.strokeStyle = col(0.18); ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(cx, cy, R0, 0, TAU); ctx.stroke();
    for (let i = 0; i < 120; i++) {
      const a = i / 120 * TAU + t * 0.03 * speed, long = i % 10 === 0;
      const r1 = R0 + (long ? 9 : 4), r2 = R0 + 1;
      ctx.strokeStyle = col(long ? 0.45 : 0.16); ctx.beginPath();
      ctx.moveTo(cx + Math.cos(a) * r2, cy + Math.sin(a) * r2); ctx.lineTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1); ctx.stroke();
    }
    // segmenterede buer der roterer i hver sin retning
    const arcs = [[0.68, 3, 0.25 * speed, 0.55, 2.2], [0.73, 5, -0.18 * speed, 0.3, 1.2], [0.57, 2, 0.4 * speed, 0.35, 3]];
    for (const [rr, n, sp, alpha, lw] of arcs) {
      ctx.strokeStyle = col(alpha); ctx.lineWidth = lw;
      for (let k = 0; k < n; k++) {
        const a0 = t * sp + k * TAU / n, len = TAU / n * 0.55;
        ctx.beginPath(); ctx.arc(cx, cy, S * rr, a0, a0 + len); ctx.stroke();
      }
    }
    // indre lydring: reagerer på mikrofon og tale
    const lvl = Math.max(this.mic * 1.5, this.open);
    ctx.strokeStyle = col(0.12 + 0.5 * lvl); ctx.lineWidth = 1.5;
    ctx.beginPath();
    for (let i = 0; i <= 180; i++) {
      const a = i / 180 * TAU, wob = 1 + lvl * 0.05 * Math.sin(a * 9 + t * 8) * Math.sin(a * 4 - t * 5);
      const x = cx + Math.cos(a) * S * 0.53 * wob, y = cy + Math.sin(a) * S * 0.53 * wob;
      i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    }
    ctx.stroke();
    // lyttende / godkendelse: udgående pulser
    if (this.state === "listening" || this.state === "approval") {
      for (let k = 0; k < 3; k++) {
        const ph = (t * 0.35 + k / 3) % 1;
        ctx.strokeStyle = col(0.35 * (1 - ph)); ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.arc(cx, cy, S * (0.5 + ph * 0.3), 0, TAU); ctx.stroke();
      }
    }
  }

  _frame(ts) {
    const dt = Math.min(0.05, (ts - (this.last || ts)) / 1000); this.last = ts; this.t += dt;
    const { ctx, w, h, t } = this, tgt = this.colors[this.state];
    for (let i = 0; i < 3; i++) this.col[i] += (tgt[i] - this.col[i]) * Math.min(1, dt * 4);
    // syntetisk tale, hvis der ikke kommer rigtig lyd (fx browserens stemme)
    const now = performance.now(), real = now - this.lastAudio < 250;
    if (!real && this.synth) {                       // tekstbaseret mund (browserens stemme)
      const i = Math.floor((now - this.synth.t0) / this.synth.ms), v = this.synth.seq[i];
      if (v) Object.assign(this.visT, v); else { this.synth = null; }
    }
    if (!real && !this.synth) for (const k2 in this.visT) this.visT[k2] *= 0.75;
    // koartikulation: hurtig ind i en stilling, blødere ud; lukning (m/b/p) går ekstra hurtigt
    for (const k2 in this.vis) {
      const up = this.visT[k2] > this.vis[k2], rate = k2 === "closed" ? 60 : up ? 45 : 28;  // hurtigere -> munden følger lyden tættere
      this.vis[k2] += (this.visT[k2] - this.vis[k2]) * Math.min(1, dt * rate);
    }
    const V = this.vis;
    this.open = V.open * (1 - 0.9 * V.closed) * (1 - 0.6 * V.fv);
    this.shape = V.wide - V.round;

    ctx.globalCompositeOperation = "source-over"; ctx.fillStyle = "rgba(2,6,12,0.38)"; ctx.fillRect(0, 0, w, h);
    const S = Math.min(w * 0.8, h * 0.86), cx = w / 2, cy = h * 0.5;
    const [r, g, b] = this.col.map(Math.round);
    this._hud(cx, cy, S, r, g, b, t);

    const yaw = Math.sin(t * 0.35) * 0.18 + (this.state === "thinking" ? Math.sin(t * 1.3) * 0.08 : 0);
    const pitch = Math.sin(t * 0.27) * 0.06 - this.open * 0.015, breath = 1 + Math.sin(t * 1.2) * 0.008;
    const cyw = Math.cos(yaw), syw = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    const scanY = ((t * 0.35) % 1.2) - 0.6, o = this.open, round = V.round, wide = V.wide;
    const mw = 1 + 0.22 * wide - 0.35 * round;                          // mundens bredde
    const press = V.closed, fv = V.fv;
    const energy = this.state === "thinking" || this.state === "working" ? 1.8 : this.state === "listening" ? 1.3 : 1;
    const tint = this._tint(r, g, b);
    ctx.globalCompositeOperation = "lighter";
    for (const p of (this.hideFace ? [] : this.points)) {   // 3D-hovedet tegner ansigtet selv, når det er valgt
      // 1) hver prik svæver i sin egen lille 3D-bane
      const A = p.amp * energy;
      let x = p.x + Math.sin(t * p.f1 + p.s1) * A;
      let y = p.y + Math.sin(t * p.f2 + p.s2) * A * 0.8;
      let z = p.z + Math.sin(t * p.f3 + p.s3) * A * 2.5;
      // 2) munden: kæbe, læber, mundvige og kinder hver for sig
      if (p.kind) {                                    // inderlæber og tænder
        const pr = Math.sqrt(Math.max(0, 1 - (p.x / (0.105 * mw)) ** 2));
        x = p.x * mw * (1 - 0.15 * round);
        if (p.kind === "innerU") y = p.y - o * 0.02 * pr - 0.004 * round * pr;
        else y = p.y + o * (0.085 + 0.012 * round) * pr * (1 - 0.7 * fv);
        z = p.z + 0.02 * round;
      } else if (o > 0.001 || wide > 0.01 || round > 0.01 || press > 0.01 || fv > 0.01) {
        const sx = Math.sign(p.x) || 1, pr = 0.35 + 0.65 * p.prof;
        y += o * (0.085 * p.lower * pr + 0.09 * p.jaw - 0.02 * p.upper * pr - 0.009 * p.philtrum);
        y += Math.sin(t * 29 + p.seed * 7) * 0.0025 * o * (p.upper + p.lower);   // levende læber
        y += press * (0.006 * p.upper - 0.005 * p.lower);                        // læberne presses sammen
        y -= fv * 0.012 * p.lower;                                               // underlæbe op mod tænderne
        z += press * 0.012 * (p.upper + p.lower) + 0.035 * round * (p.upper + p.lower + p.corner);
        x -= sx * 0.03 * round * (p.corner + 0.5 * (p.upper + p.lower) * Math.abs(p.x) / 0.12);
        x += sx * 0.02 * wide * (p.corner + 0.4 * p.cheek);
        y -= 0.01 * wide * (p.corner + 0.5 * p.cheek);
        x -= sx * 0.006 * round * p.cheek;
      }
      if (this.state === "error") x += (Math.random() - 0.5) * 0.006;
      const x1 = x * cyw + z * syw, z1 = -x * syw + z * cyw;
      const y1 = y * cp - z1 * sp, z2 = y * sp + z1 * cp;
      const persp = 1 / (1 - z2 * 0.6), px = cx + x1 * S * breath * persp, py = cy + y1 * S * breath * persp;
      let a = p.v * (0.5 + 0.5 * Math.sin(t * p.tw + p.seed * 3) ** 2);
      if (this.state === "working" && Math.abs(p.y - scanY) < 0.03) a = 1.4;
      if (this.state === "listening") a *= 0.8 + this.mic * 1.5;
      // mundhulen: prikker der ligger mellem inderlæberne bliver næsten usynlige
      let cav = 0;
      if (!p.kind && o > 0.03) {
        const rx = p.x / (0.105 * mw);
        if (Math.abs(rx) < 1) {
          const pr2 = Math.sqrt(1 - rx * rx), base = 0.172 - 2.0 * p.x * p.x;
          const top = base - o * 0.02 * pr2 + 0.004, bot = base + o * 0.085 * pr2 - 0.006;
          if (y > top && y < bot) cav = 1;
        }
      }
      if (p.kind) a = p.kind === "teeth" ? 0.5 * Math.min(1, o * 2.2) * (0.4 + 0.6 * (V.teeth + wide)) : Math.min(1, o * 4) * 0.95;
      else {
        a *= 1 - 0.85 * Math.min(1, o * 1.4) * p.gap;                             // mundåbningen bliver mørk
        if (cav) a *= 0.08;
        if (p.fill) a *= 0.7;
        a *= 1 + 0.45 * o * (p.upper + p.lower);                                  // læberne lyser når han taler
      }
      const sz = (p.fill ? 1.0 + p.v * 1.6 : 1.4 + p.v * 2.8) * persp * (S / 600);
      ctx.globalAlpha = Math.min(1, a);
      ctx.drawImage(tint, px - sz, py - sz, sz * 2, sz * 2);
    }
    // 3) svævende støv omkring hovedet
    for (const d of this.dust) {
      d.y += d.vy * dt * energy; d.x += d.vx * dt; d.life += dt * 0.12;
      if (d.y < -0.6 || d.life > 1) Object.assign(d, this._newDust());
      const fade = Math.sin(Math.min(1, d.life) * Math.PI);
      const px = cx + (d.x * cyw + d.z * syw) * S, py = cy + d.y * S, sz = d.size * 1.6 * (S / 600);
      ctx.globalAlpha = 0.35 * fade; ctx.drawImage(tint, px - sz, py - sz, sz * 2, sz * 2);
    }
    ctx.globalAlpha = 1; requestAnimationFrame((ts2) => this._frame(ts2));
  }
  _tint(r, g, b) {
    const key = `${r},${g},${b}`; if (this._tk === key) return this._tc;
    const c = document.createElement("canvas"); c.width = c.height = 32; const g2 = c.getContext("2d");
    g2.drawImage(this.sprite, 0, 0); g2.globalCompositeOperation = "source-in";
    g2.fillStyle = `rgb(${r},${g},${b})`; g2.fillRect(0, 0, 32, 32);
    g2.globalCompositeOperation = "lighter"; g2.globalAlpha = 0.5; g2.drawImage(this.sprite, 8, 8, 16, 16);
    this._tk = key; this._tc = c; return c;
  }
}

// Dansk tekst -> visemer (bruges kun når der ikke er rigtig lyd at analysere)
const VIS = {
  a: { open: 0.85, wide: 0.25 }, æ: { open: 0.7, wide: 0.5 }, e: { open: 0.45, wide: 0.7 }, i: { open: 0.25, wide: 0.9 },
  y: { open: 0.25, round: 0.7 }, o: { open: 0.55, round: 0.85 }, u: { open: 0.25, round: 1 }, å: { open: 0.6, round: 0.8 },
  ø: { open: 0.4, round: 0.7 }, m: { closed: 1 }, b: { closed: 1 }, p: { closed: 1 }, f: { fv: 1, open: 0.1 },
  v: { fv: 1, open: 0.1 }, w: { round: 0.8, open: 0.2 }, s: { teeth: 1, open: 0.12, wide: 0.5 }, z: { teeth: 1, open: 0.12, wide: 0.5 },
  c: { teeth: 1, open: 0.12, wide: 0.4 }, j: { open: 0.2, wide: 0.6 }, l: { open: 0.3, teeth: 0.5 }, t: { open: 0.2, teeth: 0.7 },
  d: { open: 0.25, teeth: 0.6 }, n: { open: 0.2, teeth: 0.5 }, r: { open: 0.3 }, g: { open: 0.35 }, k: { open: 0.3 },
  h: { open: 0.4 }, " ": { open: 0.05 },
};
export function textVisemes(text) {
  const out = [];
  for (const ch of (text || "").toLowerCase()) { const v = VIS[ch]; if (v) out.push({ open: 0, wide: 0, round: 0, closed: 0, fv: 0, teeth: 0, ...v }); }
  out.push({ open: 0, wide: 0, round: 0, closed: 0, fv: 0, teeth: 0 });
  return out;
}
