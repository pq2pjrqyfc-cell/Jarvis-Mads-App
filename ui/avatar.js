// Holografisk partikel-avatar bygget direkte fra referencebilledet (Q9).
// Punkterne samples fra ui/assets/avatar_reference.png, så identiteten er brugerens eget ansigt.
// v0.5: hver prik svæver for sig selv (egen bane, fase og dybde), og munden er bygget af
// overlæbe, underlæbe, mundvige og kæbe, der bevæger sig hver for sig efter talens lyd.
// Tilstande: standby, listening, thinking, speaking, working, approval, error.
const TAU = Math.PI * 2;

export class ParticleAvatar {
  constructor(canvas, src = "/ui/assets/avatar_reference.png") {
    this.c = canvas; this.ctx = canvas.getContext("2d");
    this.points = []; this.dust = []; this.state = "standby";
    this.open = 0; this.openTarget = 0; this.shape = 0; this.shapeTarget = 0; this.lastAudio = 0;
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
    const N = 256, off = document.createElement("canvas"); off.width = off.height = N;
    const g = off.getContext("2d"); g.drawImage(img, 0, 0, N, N);
    const d = g.getImageData(0, 0, N, N).data, b = (x, y) => d[(y * N + x) * 4 + 2];
    for (let y = 2; y < N - 2; y++) for (let x = 2; x < N - 2; x++) {
      const v = b(x, y); if (v < 110) continue;
      let max = true;
      for (let dy = -2; dy <= 2 && max; dy++) for (let dx = -2; dx <= 2; dx++)
        if ((dx || dy) && b(x + dx, y + dy) > v) { max = false; break; }
      if (!max) continue;
      const nx = x / N - 0.5, ny = y / N - 0.5;
      const z = Math.sqrt(Math.max(0, 1 - (nx / 0.32) ** 2 - (ny / 0.45) ** 2)) * 0.25; // ellipsoide-dybde
      // ---- mundens anatomi (målt på referencebilledet: smilelinje ~0.172, mundvige ved ±0.12) ----
      const lineY = 0.172 - 2.0 * nx * nx, rel = ny - lineY;
      const zone = Math.exp(-((nx / 0.14) ** 2));
      const upper = rel < 0.006 ? zone * Math.exp(-(((rel + 0.02) / 0.022) ** 2)) : 0;
      const lower = rel > -0.006 ? zone * Math.exp(-(((rel - 0.022) / 0.026) ** 2)) : 0;
      const corner = Math.exp(-(((Math.abs(nx) - 0.115) / 0.03) ** 2)) * Math.exp(-((rel / 0.03) ** 2));
      const jaw = rel > 0.01 ? Math.min(1, (rel - 0.01) / 0.17) * Math.exp(-((nx / 0.27) ** 2)) : 0;
      const gap = zone * Math.exp(-((rel / 0.009) ** 2));      // prikker lige mellem læberne
      const lip = Math.max(upper, lower, corner);
      const edge = Math.min(1, Math.hypot(nx / 0.32, ny / 0.45));  // 0 = midt i ansigtet, 1 = kanten
      this.points.push({
        x: nx, y: ny, z, v: v / 255, upper, lower, corner, jaw, gap,
        // egen svævebane: amplitude større ude ved kanten og mindre på læberne, så ansigtet bevares
        amp: (0.003 + 0.0065 * edge ** 2) * (1 - 0.75 * lip),
        f1: 0.35 + Math.random() * 0.9, f2: 0.3 + Math.random() * 0.8, f3: 0.25 + Math.random() * 0.7,
        s1: Math.random() * TAU, s2: Math.random() * TAU, s3: Math.random() * TAU,
        tw: 0.8 + Math.random() * 2.4, seed: Math.random() * TAU,
      });
    }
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
    const real = performance.now() - this.lastAudio < 300;
    if (this.state === "speaking" && !real) {
      const syl = Math.abs(Math.sin(t * 8.7)) * (0.55 + 0.45 * Math.sin(t * 2.1 + 1)) * (Math.sin(t * 0.9) > -0.85 ? 1 : 0.1);
      this.openTarget = 0.12 + 0.7 * syl; this.shapeTarget = Math.sin(t * 3.3) * 0.8;
    } else if (this.state !== "speaking" && !real) { this.openTarget *= 0.8; this.shapeTarget *= 0.9; }
    const k = this.openTarget > this.open ? 28 : 14;                // hurtig åbning, blødere lukning
    this.open += (this.openTarget - this.open) * Math.min(1, dt * k);
    this.shape += (this.shapeTarget - this.shape) * Math.min(1, dt * 12);

    ctx.globalCompositeOperation = "source-over"; ctx.fillStyle = "rgba(2,6,12,0.38)"; ctx.fillRect(0, 0, w, h);
    const S = Math.min(w * 0.8, h * 0.86), cx = w / 2, cy = h * 0.5;
    const [r, g, b] = this.col.map(Math.round);
    this._hud(cx, cy, S, r, g, b, t);

    const yaw = Math.sin(t * 0.35) * 0.18 + (this.state === "thinking" ? Math.sin(t * 1.3) * 0.08 : 0);
    const pitch = Math.sin(t * 0.27) * 0.06 - this.open * 0.015, breath = 1 + Math.sin(t * 1.2) * 0.008;
    const cyw = Math.cos(yaw), syw = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    const scanY = ((t * 0.35) % 1.2) - 0.6, o = this.open, round = Math.max(0, -this.shape), wide = Math.max(0, this.shape);
    const energy = this.state === "thinking" || this.state === "working" ? 1.8 : this.state === "listening" ? 1.3 : 1;
    const tint = this._tint(r, g, b);
    ctx.globalCompositeOperation = "lighter";
    for (const p of this.points) {
      // 1) hver prik svæver i sin egen lille 3D-bane
      const A = p.amp * energy;
      let x = p.x + Math.sin(t * p.f1 + p.s1) * A;
      let y = p.y + Math.sin(t * p.f2 + p.s2) * A * 0.8;
      let z = p.z + Math.sin(t * p.f3 + p.s3) * A * 2.5;
      // 2) munden: læber, mundvige og kæbe hver for sig
      if (o > 0.001 || this.shape) {
        const sx = Math.sign(p.x) || 1;
        y += o * (0.06 * p.lower + 0.042 * p.jaw - 0.016 * p.upper);
        y += Math.sin(t * 31 + p.seed * 7) * 0.004 * o * (p.upper + p.lower);     // levende læber
        x -= sx * (0.028 * round * (p.corner + 0.45 * (p.upper + p.lower))) * (0.4 + o);
        x += sx * 0.018 * wide * p.corner * (0.5 + o);
        y -= 0.008 * wide * p.corner;
        z += 0.03 * round * (p.upper + p.lower) * (0.4 + o);
      }
      if (this.state === "error") x += (Math.random() - 0.5) * 0.006;
      const x1 = x * cyw + z * syw, z1 = -x * syw + z * cyw;
      const y1 = y * cp - z1 * sp, z2 = y * sp + z1 * cp;
      const persp = 1 / (1 - z2 * 0.6), px = cx + x1 * S * breath * persp, py = cy + y1 * S * breath * persp;
      let a = p.v * (0.5 + 0.5 * Math.sin(t * p.tw + p.seed * 3) ** 2);
      if (this.state === "working" && Math.abs(p.y - scanY) < 0.03) a = 1.4;
      if (this.state === "listening") a *= 0.8 + this.mic * 1.5;
      a *= 1 - 0.75 * o * p.gap;                                                  // mundåbningen bliver mørk
      a *= 1 + 0.5 * o * (p.upper + p.lower);                                     // læberne lyser når han taler
      const sz = (2.0 + p.v * 3.4) * persp * (S / 600);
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
