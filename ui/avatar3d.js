// 3D-hoved (Meshy-model af ejeren) som alternativ til prik-ansigtet. Prik-avatarens HUD, støv, farver og
// mundstillinger (visemer) genbruges: dette lag tegner kun selve hovedet og bevæger kæbe og læber.
// Modellen har ingen knogler, så munden bevæges i vertex-shaderen: alt under læbelinjen drejes om kæbeleddet.
import * as THREE from "./vendor/three/three.module.min.js";
import { GLTFLoader } from "./vendor/three/loaders/GLTFLoader.js";

export const HEAD_URL = "/ui/assets/avatar3d/head_web.glb";
// mål i modellens koordinater (hovedet vender mod +Z, ca. 1,9 høj, centreret i 0)
const RIG = { mouthY: -0.252, mouthZ: 0.5, hingeY: 0.06, hingeZ: -0.02, chinY: -0.62, halfW: 0.2 };

export class Head3D {
  constructor(stage, dots) {
    this.dots = dots; this.ready = false;
    const c = this.canvas = document.createElement("canvas");
    c.id = "avatar3d"; c.setAttribute("aria-label", "Jarvis 3D-hoved"); stage.insertBefore(c, dots.c.nextSibling);
    this.r = new THREE.WebGLRenderer({ canvas: c, alpha: true, antialias: true });
    this.r.setPixelRatio(Math.min(2, devicePixelRatio || 1)); this.r.outputColorSpace = THREE.SRGBColorSpace;
    this.scene = new THREE.Scene();
    this.cam = new THREE.PerspectiveCamera(26, 1, 0.1, 50); this.cam.position.set(0, 0.02, 6.6);
    this.scene.add(new THREE.HemisphereLight(0xdfefff, 0x1a2430, 1.6));
    const key = new THREE.DirectionalLight(0xffffff, 2.2); key.position.set(1.2, 1.5, 3); this.scene.add(key);
    this.rim = new THREE.DirectionalLight(0x22d3ff, 2.2); this.rim.position.set(-2, 1.2, -4); this.scene.add(this.rim);
    this.rim2 = new THREE.DirectionalLight(0x22d3ff, 1.6); this.rim2.position.set(2.4, 0.3, -4); this.scene.add(this.rim2);
    this.u = { uJaw: { value: 0 }, uWide: { value: 0 }, uRound: { value: 0 }, uPress: { value: 0 } };
    this.group = new THREE.Group(); this.scene.add(this.group);
    addEventListener("resize", () => this._resize()); this._resize();
    this.t = 0; this.on = true;
  }
  async load(url = HEAD_URL) {
    const g = await new GLTFLoader().loadAsync(url);
    g.scene.traverse((o) => { if (o.isMesh) this._rig(o.material); });
    this.group.add(g.scene); this.ready = true;
    requestAnimationFrame((ts) => this._frame(ts));
    return this;
  }
  _rig(mat) {
    const u = this.u;
    mat.onBeforeCompile = (sh) => {
      Object.assign(sh.uniforms, u);
      const head = `uniform float uJaw, uWide, uRound, uPress; varying float vGap;
        const vec4 RIG1 = vec4(${RIG.mouthY}, ${RIG.mouthZ}, ${RIG.hingeY}, ${RIG.hingeZ});
        const vec2 RIG2 = vec2(${RIG.chinY}, ${RIG.halfW});\n`;
      sh.vertexShader = head + sh.vertexShader.replace("#include <begin_vertex>", `#include <begin_vertex>
        {
          float oy = transformed.y;
          float mY = RIG1.x, front = smoothstep(-0.05, 0.3, transformed.z);
          float side = 1.0 - smoothstep(RIG2.y * 0.8, RIG2.y * 1.9, abs(transformed.x));
          float below = smoothstep(mY + 0.012, mY - 0.03, transformed.y);           // under læbelinjen = kæbe
          float neck = 1.0 - smoothstep(RIG2.x - 0.02, RIG2.x - 0.22, transformed.y); // halsen følger ikke med
          float w = below * front * side * neck;
          float ang = uJaw * 0.24 * w;                                                 // kæben (og hagen) drejer om leddet
          vec2 p = transformed.yz - RIG1.zw;
          transformed.yz = RIG1.zw + vec2(p.x * cos(ang) - p.y * sin(ang), p.x * sin(ang) + p.y * cos(ang));
          transformed.y -= 0.025 * uJaw * w;                                          // hagen falder lidt ned
          // læber: bred (i/e) eller rund (o/u) omkring mundvigene
          float near = (1.0 - smoothstep(0.03, 0.17, length(vec2(transformed.x, (oy - mY) * 1.5)))) * front;
          transformed.x *= 1.0 + near * (0.10 * uWide - 0.16 * uRound);
          transformed.z += near * 0.03 * uRound;
          // overlæben og huden op mod næsetippen løftes med, så hele munden lever (ikke kun kæben)
          float nx = 1.0 - smoothstep(0.06, 0.2, abs(transformed.x));
          float upper = step(mY, oy) * (1.0 - smoothstep(0.0, 0.085, oy - mY)) * nx * front;
          transformed.y += upper * (0.022 * uJaw * (1.0 - 0.7 * uPress) + 0.006 * uRound);
          transformed.z += upper * 0.012 * uRound;
          // tænderne i modellens tekstur (lige under læbelinjen) bliver altid dækket: læbefarve når munden
          // er lukket, mørk mundhule når den er åben. Så ses der aldrig tænder.
          vGap = smoothstep(mY - 0.056, mY - 0.044, oy) * (1.0 - smoothstep(mY - 0.006, mY - 0.001, oy)) * near;
        }`);
      sh.fragmentShader = "uniform float uJaw; varying float vGap;\n" + sh.fragmentShader.replace("#include <dithering_fragment>",
        `#include <dithering_fragment>
        float g = clamp(vGap * 1.3, 0.0, 1.0), o = smoothstep(0.02, 0.25, uJaw);
        gl_FragColor.rgb = mix(gl_FragColor.rgb, mix(vec3(0.36, 0.19, 0.17), vec3(0.035, 0.008, 0.012), o), g); // læbe / mundhule`);
    };
    mat.needsUpdate = true;
  }
  show(on) { this.on = on; this.canvas.hidden = !on; this.dots.hideFace = on; }
  _resize() {
    const b = this.dots.c.getBoundingClientRect(), w = Math.max(1, b.width), h = Math.max(1, b.height);
    this.r.setSize(w, h, false); this.cam.aspect = w / h;
    // hovedet skal fylde lige så meget som prik-ansigtet (ca. 80 % af den korte side)
    this.cam.zoom = Math.min(1, (w / h) * 1.15); this.cam.updateProjectionMatrix();
  }
  _frame(ts) {
    const dt = Math.min(0.05, (ts - (this.last || ts)) / 1000); this.last = ts; this.t += dt;
    if (this.on) {
      const d = this.dots, V = d.vis || {}, t = this.t;
      this.u.uJaw.value = d.open || 0; this.u.uWide.value = V.wide || 0;
      this.u.uRound.value = V.round || 0; this.u.uPress.value = V.closed || 0;
      const [r, g, b] = (d.col || [0, 200, 255]).map((x) => x / 255);
      this.rim.color.setRGB(r, g, b); this.rim2.color.setRGB(r, g, b);
      const busy = d.state === "thinking" || d.state === "working";
      this.group.rotation.y = Math.sin(t * 0.35) * 0.22 + (busy ? Math.sin(t * 1.3) * 0.08 : 0);
      this.group.rotation.x = Math.sin(t * 0.27) * 0.05 - (d.open || 0) * 0.02 + (d.state === "listening" ? -0.04 : 0);
      this.group.position.y = Math.sin(t * 1.2) * 0.008;
      this.r.render(this.scene, this.cam);
    }
    requestAnimationFrame((ts2) => this._frame(ts2));
  }
}
