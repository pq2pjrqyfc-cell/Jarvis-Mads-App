// Holografisk partikel-avatar bygget direkte fra referencebilledet (Q9).
// Punkterne samples fra ui/assets/avatar_reference.png, så identiteten er brugerens eget ansigt.
// Tilstande: standby, listening, thinking, speaking, working, approval, error.
export class ParticleAvatar {
  constructor(canvas, src = "/ui/assets/avatar_reference.png") {
    this.c = canvas; this.ctx = canvas.getContext("2d");
    this.points = []; this.state = "standby"; this.mouth = 0; this.mouthTarget = 0;
    this.mic = 0; this.t = 0; this.colors = {
      standby: [0, 200, 255], listening: [60, 230, 255], thinking: [120, 170, 255],
      speaking: [0, 220, 255], working: [0, 255, 200], approval: [255, 180, 40], error: [255, 60, 70] };
    this.col = [...this.colors.standby];
    this.sprite = this._sprite();
    const img = new Image(); img.src = src; img.onload = () => this._sample(img);
    addEventListener("resize", () => this._resize()); this._resize();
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
    this.c.width = r.width * d; this.c.height = r.height * d; this.ctx.setTransform(d, 0, 0, d, 0, 0);
    this.w = r.width; this.h = r.height;
  }
  _sample(img) {
    const N = 256, off = document.createElement("canvas"); off.width = off.height = N;
    const g = off.getContext("2d"); g.drawImage(img, 0, 0, N, N);
    const d = g.getImageData(0, 0, N, N).data, b = (x, y) => d[(y * N + x) * 4 + 2];
    // lokale maksima = de lysende prikker i referencen
    for (let y = 2; y < N - 2; y++) for (let x = 2; x < N - 2; x++) {
      const v = b(x, y); if (v < 110) continue;
      let max = true;
      for (let dy = -2; dy <= 2 && max; dy++) for (let dx = -2; dx <= 2; dx++)
        if ((dx || dy) && b(x + dx, y + dy) > v) { max = false; break; }
      if (!max) continue;
      const nx = x / N - 0.5, ny = y / N - 0.5;
      const z = Math.sqrt(Math.max(0, 1 - (nx / 0.32) ** 2 - (ny / 0.45) ** 2)) * 0.25; // ellipsoide-dybde
      const mouth = Math.exp(-(((nx) / 0.12) ** 2 + ((ny - 0.18) / 0.05) ** 2));       // omkring munden
      const jaw = ny > 0.17 ? Math.min(1, (ny - 0.17) / 0.2) * Math.exp(-((nx / 0.25) ** 2)) : 0;
      this.points.push({ x: nx, y: ny, z, v: v / 255, mouth, jaw, seed: Math.random() * 6.28 });
    }
  }
  setState(s) { if (this.colors[s]) this.state = s; }
  setMouth(a) { this.mouthTarget = Math.max(0, Math.min(1, a)); }
  setMic(a) { this.mic = a; }
  _frame(ts) {
    const dt = Math.min(0.05, (ts - (this.last || ts)) / 1000); this.last = ts; this.t += dt;
    const { ctx, w, h, t } = this, tgt = this.colors[this.state];
    for (let i = 0; i < 3; i++) this.col[i] += (tgt[i] - this.col[i]) * Math.min(1, dt * 4);
    if (this.state === "speaking" && this.mouthTarget === 0 && !this.realAudio) this.setMouth(0.3 + 0.3 * Math.sin(t * 17) * Math.sin(t * 5.3));
    this.mouth += (this.mouthTarget - this.mouth) * Math.min(1, dt * 18);
    if (this.state !== "speaking") this.mouthTarget *= 0.85;
    ctx.globalCompositeOperation = "source-over"; ctx.fillStyle = "rgba(2,6,12,0.35)"; ctx.fillRect(0, 0, w, h);
    const S = Math.min(w, h) * 0.78, cx = w / 2, cy = h * 0.46;
    const yaw = Math.sin(t * 0.35) * 0.18 + (this.state === "thinking" ? Math.sin(t * 1.3) * 0.08 : 0);
    const pitch = Math.sin(t * 0.27) * 0.06, breath = 1 + Math.sin(t * 1.2) * 0.008;
    const [r, g, b] = this.col.map(Math.round);
    ctx.globalCompositeOperation = "lighter";
    const scanY = ((t * 0.35) % 1.2) - 0.6;
    for (const p of this.points) {
      let x = p.x, y = p.y + p.jaw * this.mouth * 0.035 + p.mouth * this.mouth * 0.02, z = p.z;
      if (this.state === "thinking") { x += Math.sin(t * 3 + p.seed) * 0.002; y += Math.cos(t * 3 + p.seed) * 0.002; }
      if (this.state === "error") x += (Math.random() - 0.5) * 0.006;
      const x1 = x * Math.cos(yaw) + z * Math.sin(yaw), z1 = -x * Math.sin(yaw) + z * Math.cos(yaw);
      const y1 = y * Math.cos(pitch) - z1 * Math.sin(pitch), z2 = y * Math.sin(pitch) + z1 * Math.cos(pitch);
      const persp = 1 / (1 - z2 * 0.6), px = cx + x1 * S * breath * persp, py = cy + y1 * S * breath * persp;
      let a = p.v * (0.55 + 0.45 * Math.sin(t * 2 + p.seed * 3) ** 2);
      if (this.state === "working" && Math.abs(y - scanY) < 0.03) a = 1.4;
      if (this.state === "listening") a *= 0.8 + this.mic * 1.5;
      const sz = (2.2 + p.v * 3.5) * persp * (S / 600);
      ctx.globalAlpha = Math.min(1, a);
      ctx.drawImage(this._tint(r, g, b), px - sz, py - sz, sz * 2, sz * 2);
    }
    if (this.state === "listening" || this.state === "approval") {
      ctx.globalAlpha = 0.5; ctx.strokeStyle = `rgb(${r},${g},${b})`; ctx.lineWidth = 1.5;
      for (let k = 0; k < 3; k++) {
        const rr = S * (0.42 + ((t * 0.25 + k / 3) % 1) * 0.2 + this.mic * 0.05);
        ctx.globalAlpha = 0.35 * (1 - ((t * 0.25 + k / 3) % 1)); ctx.beginPath(); ctx.arc(cx, cy, rr, 0, 6.283); ctx.stroke();
      }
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
