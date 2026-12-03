// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
// Panorama-Viewer für equirektangulare, zylindrische und Mercator-Bilder –
// auch Teilsegmente einer Kugel.
// Eigener WebGL2-Shader: jeder Bildschirmpunkt wird in eine Blickrichtung
// umgerechnet und im Kugelausschnitt nachgeschlagen. Außerhalb des
// Ausschnitts bleibt der Hintergrund dunkel; die Kamera wird so begrenzt,
// dass man normalerweise nicht hinausschaut.
import { t } from "./i18n.js";

const VERT = `#version 300 es
in vec2 p; void main() { gl_Position = vec4(p, 0.0, 1.0); }`;

const FRAG = `#version 300 es
precision highp float;
uniform sampler2D tex;
uniform vec2 res;
uniform float yaw, pitch, tanHalf, lod;
uniform vec4 bounds;   // yawMin, yawMax, pitchMin, pitchMax (Radiant)
uniform bool full;
uniform int proj;      // 0 equirektangular, 1 zylindrisch, 2 Mercator
out vec4 color;
const float PI = 3.14159265359;
// senkrechte Bildkoordinate zu einem Höhenwinkel
float vert(float a) {
  if (proj == 1) return tan(a);
  if (proj == 2) return log(tan(PI / 4.0 + a / 2.0));
  return a;
}
void main() {
  vec2 ndc = gl_FragCoord.xy / res * 2.0 - 1.0;
  vec3 d = normalize(vec3(ndc.x * tanHalf * res.x / res.y, ndc.y * tanHalf, -1.0));
  // Neigung (um X), dann Drehung (um Y)
  float cp = cos(pitch), sp = sin(pitch);
  d = vec3(d.x, d.y * cp - d.z * sp, d.y * sp + d.z * cp);
  float cy = cos(yaw), sy = sin(yaw);
  d = vec3(d.x * cy - d.z * sy, d.y, d.x * sy + d.z * cy);
  float lon = atan(d.x, -d.z);
  float lat = asin(clamp(d.y, -1.0, 1.0));
  if (lon < bounds.x) lon += 2.0 * PI;
  float u = (lon - bounds.x) / (bounds.y - bounds.x);
  float top = vert(bounds.w);
  float v = (top - vert(clamp(lat, -1.5707, 1.5707))) / (top - vert(bounds.z));
  if (full) u = fract(u);
  if (u < 0.0 || u > 1.0 || v < 0.0 || v > 1.0) { color = vec4(0.08, 0.08, 0.08, 1.0); return; }
  color = textureLod(tex, vec2(u, v), lod);
}`;

const RAD = Math.PI / 180;

export class PanoViewer {
  constructor(container, info, imageUrl, { onError } = {}) {
    this.info = info;
    this.canvas = document.createElement("canvas");
    this.canvas.className = "pano-canvas";
    container.append(this.canvas);
    const gl = this.canvas.getContext("webgl2", { antialias: false, preserveDrawingBuffer: false });
    if (!gl) { onError?.(t("WebGL2 not available")); this.failed = true; return; }
    this.gl = gl;
    this._setupGL();
    this.b = {
      yawMin: info.yaw_min * RAD, yawMax: info.yaw_max * RAD,
      pitchMin: info.pitch_min * RAD, pitchMax: info.pitch_max * RAD,
    };
    this.full = !!info.full || info.hfov >= 359.5;
    this.yaw = info.init_yaw * RAD;
    this.pitch = info.init_pitch * RAD;
    this.fov = null; // wird nach dem Größen-Abgleich gesetzt
    this.pointers = new Map();
    this._bind();
    this._resize();
    this._load(imageUrl, onError);
  }

  _setupGL() {
    const gl = this.gl;
    const sh = (type, src) => {
      const s = gl.createShader(type);
      gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      return s;
    };
    const prog = gl.createProgram();
    gl.attachShader(prog, sh(gl.VERTEX_SHADER, VERT));
    gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FRAG));
    gl.linkProgram(prog);
    gl.useProgram(prog);
    this.prog = prog;
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, "p");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    this.u = {};
    for (const n of ["tex", "res", "yaw", "pitch", "tanHalf", "lod", "bounds", "full", "proj"])
      this.u[n] = gl.getUniformLocation(prog, n);
  }

  async _load(url, onError) {
    const img = new Image();
    img.decoding = "async";
    img.src = url;
    try { await img.decode(); } catch { onError?.(t("Panorama could not be loaded")); return; }
    if (this.destroyed) return;
    const gl = this.gl;
    const max = gl.getParameter(gl.MAX_TEXTURE_SIZE);
    let src = img, w = img.naturalWidth, h = img.naturalHeight;
    if (w > max || h > max) {  // für schwächere Geräte verkleinern
      const s = Math.min(max / w, max / h);
      const c = document.createElement("canvas");
      c.width = Math.floor(w * s); c.height = Math.floor(h * s);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      src = c; w = c.width; h = c.height;
    }
    this.texW = w;
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, src);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, this.full ? gl.REPEAT : gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    const ext = gl.getExtension("EXT_texture_filter_anisotropic");
    if (ext) gl.texParameterf(gl.TEXTURE_2D, ext.TEXTURE_MAX_ANISOTROPY_EXT, 8);
    this.ready = true;
    this.canvas.classList.add("ready");
    this.render();
  }

  // ---------------------------------------------------------------- Kamera
  get aspect() { return this.canvas.width / Math.max(1, this.canvas.height); }
  hfovOf(fov) { return 2 * Math.atan(Math.tan(fov / 2) * this.aspect); }

  maxFov() {
    const b = this.b;
    let m = 100 * RAD;
    if (!this.full) {
      const yawRange = b.yawMax - b.yawMin;
      // horizontaler Bildwinkel darf den Ausschnitt nicht überschreiten
      if (yawRange < Math.PI * 0.99) m = Math.min(m, 2 * Math.atan(Math.tan(yawRange / 2) / this.aspect));
    }
    m = Math.min(m, (b.pitchMax - b.pitchMin) * 0.98);
    return Math.max(m, 5 * RAD);
  }

  // Blickrichtung eines Bildschirmpunkts (sx, sy in −1…1) -> [lon, lat]
  ray(sx, sy, yaw = this.yaw, pitch = this.pitch, fov = this.fov) {
    const t = Math.tan(fov / 2);
    let x = sx * t * this.aspect, y = sy * t, z = -1;
    const n = Math.hypot(x, y, z); x /= n; y /= n; z /= n;
    const cp = Math.cos(pitch), sp = Math.sin(pitch);
    [y, z] = [y * cp - z * sp, y * sp + z * cp];
    const cy = Math.cos(yaw), sy2 = Math.sin(yaw);
    [x, z] = [x * cy - z * sy2, x * sy2 + z * cy];
    return [Math.atan2(x, -z), Math.asin(Math.max(-1, Math.min(1, y)))];
  }

  // Liegt der ganze Bildschirm (Ränder) innerhalb des Kugelausschnitts?
  inside(yaw, pitch, fov) {
    const b = this.b, eps = 1e-4;
    for (const [sx, sy] of [[-1, -1], [0, -1], [1, -1], [-1, 0], [1, 0], [-1, 1], [0, 1], [1, 1]]) {
      let [lon, lat] = this.ray(sx, sy, yaw, pitch, fov);
      if (lat < b.pitchMin - eps || lat > b.pitchMax + eps) return false;
      if (!this.full) {
        if (lon < b.yawMin - eps) lon += 2 * Math.PI;
        if (lon < b.yawMin - eps || lon > b.yawMax + eps) return false;
      }
    }
    return true;
  }

  // Begrenzung ohne harte Anschläge: Man darf über den Rand in den dunklen
  // Bereich schieben; nur die Bildmitte bleibt innerhalb des Ausschnitts.
  // nur Bildschirm-Mitten der Ränder prüfen (oben, unten, links, rechts)
  insideCenterCross(yaw, pitch, fov) {
    const b = this.b, eps = 1e-3;
    for (const [sx, sy] of [[0, -1], [0, 1], [-1, 0], [1, 0]]) {
      let [lon, lat] = this.ray(sx, sy, yaw, pitch, fov);
      if (lat < b.pitchMin - eps || lat > b.pitchMax + eps) return false;
      if (!this.full) {
        if (lon < b.yawMin - eps) lon += 2 * Math.PI;
        if (lon < b.yawMin - eps || lon > b.yawMax + eps) return false;
      }
    }
    return true;
  }

  clamp() {
    const b = this.b;
    this.fov = Math.min(Math.max(this.fov, 8 * RAD), Math.max(this.maxFov(), 120 * RAD));
    this.pitch = Math.min(Math.max(this.pitch, Math.max(b.pitchMin, -89 * RAD)), Math.min(b.pitchMax, 89 * RAD));
    if (this.full) this.yaw = ((this.yaw + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI;
    else this.yaw = Math.min(Math.max(this.yaw, b.yawMin), b.yawMax);
  }

  // Start-Bildwinkel: so weit heraus, dass der Ausschnitt den Bildschirm gerade füllt
  fitFov() {
    let fov = Math.min(this.maxFov(), 110 * RAD);
    if (this.full && this.b.pitchMax - this.b.pitchMin >= Math.PI * 0.99) return Math.min(fov, 90 * RAD);
    const b = this.b;
    const fitAxis = (v, lo, hi, half) => (lo + half > hi - half ? (lo + hi) / 2 : Math.min(Math.max(v, lo + half), hi - half));
    for (let i = 0; i < 50; i++, fov *= 0.97) {
      // Startblick so verschieben, dass möglichst viel vom Ausschnitt sichtbar ist
      const p = fitAxis(this.pitch, b.pitchMin, b.pitchMax, fov / 2);
      const y = this.full ? this.yaw : fitAxis(this.yaw, b.yawMin, b.yawMax, this.hfovOf(fov) / 2);
      // ganze Höhe zeigen; kleine dunkle Ecken sind erlaubt, große nicht
      if (this.insideCenterCross(y, p, fov) || fov < 30 * RAD) { this.pitch = p; this.yaw = y; return fov; }
    }
    return fov;
  }

  render() {
    if (!this.ready || this.destroyed || this._raf) return;
    this._raf = requestAnimationFrame(() => {
      this._raf = 0;
      const gl = this.gl, u = this.u, b = this.b;
      this.clamp();
      gl.viewport(0, 0, this.canvas.width, this.canvas.height);
      gl.uniform1i(u.tex, 0);
      gl.uniform2f(u.res, this.canvas.width, this.canvas.height);
      gl.uniform1f(u.yaw, this.yaw);
      gl.uniform1f(u.pitch, this.pitch);
      gl.uniform1f(u.tanHalf, Math.tan(this.fov / 2));
      // Mip-Stufe aus Texel pro Bildschirmpixel (vermeidet Nahtlinien)
      const texelsPerRad = this.texW / (b.yawMax - b.yawMin);
      const radPerPx = 2 * Math.tan(this.fov / 2) / this.canvas.height;
      gl.uniform1f(u.lod, Math.max(0, Math.log2(texelsPerRad * radPerPx)));
      gl.uniform4f(u.bounds, b.yawMin, b.yawMax, b.pitchMin, b.pitchMax);
      gl.uniform1i(u.full, this.full ? 1 : 0);
      gl.uniform1i(u.proj, { cylindrical: 1, mercator: 2 }[this.info.projection] || 0);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    });
  }

  _resize() {
    const r = this.canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.canvas.width = Math.max(1, Math.round(r.width * dpr));
    this.canvas.height = Math.max(1, Math.round(r.height * dpr));
    if (this.fov == null) this.fov = this.fitFov();
    this.render();
  }

  // ---------------------------------------------------------------- Bedienung
  _bind() {
    const c = this.canvas;
    this._ro = new ResizeObserver(() => this._resize());
    this._ro.observe(c);
    c.addEventListener("pointerdown", (e) => {
      c.setPointerCapture(e.pointerId);
      this.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      this._stopAuto();
    });
    c.addEventListener("pointermove", (e) => {
      const p = this.pointers.get(e.pointerId);
      if (!p) return;
      if (this.pointers.size === 1) {
        const k = this.fov / c.clientHeight;  // Radiant pro CSS-Pixel
        this.yaw -= (e.clientX - p.x) * k;
        this.pitch += (e.clientY - p.y) * k;
      } else if (this.pointers.size === 2) {
        const [a, b] = [...this.pointers.values()];
        const before = Math.hypot(a.x - b.x, a.y - b.y);
        p.x = e.clientX; p.y = e.clientY;
        const after = Math.hypot(a.x - b.x, a.y - b.y);
        if (before > 0 && after > 0) this.fov *= before / after;
      }
      p.x = e.clientX; p.y = e.clientY;
      this.render();
    });
    const up = (e) => this.pointers.delete(e.pointerId);
    c.addEventListener("pointerup", up);
    c.addEventListener("pointercancel", up);
    c.addEventListener("wheel", (e) => {
      e.preventDefault();
      this.fov *= Math.pow(1.0015, e.deltaY * (e.deltaMode === 1 ? 30 : 1));
      this._stopAuto();
      this.render();
    }, { passive: false });
    c.addEventListener("dblclick", () => {
      const start = this.fitFov();
      this.fov = this.fov > start * 0.7 ? this.fov / 2.5 : start;
      this.render();
    });
  }

  zoom(f) { this.fov *= f; this.render(); }
  rotate(dyaw, dpitch = 0) { this.yaw += dyaw * RAD; this.pitch += dpitch * RAD; this._stopAuto(); this.render(); }
  reset() { this.yaw = this.info.init_yaw * RAD; this.pitch = this.info.init_pitch * RAD; this.fov = this.fitFov(); this.render(); }

  // automatischer Schwenk (bei Segmenten hin und her)
  toggleAuto() {
    if (this._auto) return this._stopAuto();
    let last = performance.now(), dir = 1;
    const step = (t) => {
      if (!this._auto) return;
      const dt = (t - last) / 1000; last = t;
      this.yaw += dir * dt * 8 * RAD;
      if (!this.full) {
        const hh = Math.min(this.hfovOf(this.fov) / 2, (this.b.yawMax - this.b.yawMin) / 2);
        if (this.yaw + hh > this.b.yawMax) { this.yaw = this.b.yawMax - hh; dir = -1; }
        if (this.yaw - hh < this.b.yawMin) { this.yaw = this.b.yawMin + hh; dir = 1; }
      }
      this.clamp();
      this.render();
      this._auto = requestAnimationFrame(step);
    };
    this._auto = requestAnimationFrame(step);
    return true;
  }
  _stopAuto() { if (this._auto) cancelAnimationFrame(this._auto); this._auto = 0; return false; }

  destroy() {
    this.destroyed = true;
    this._stopAuto();
    this._ro?.disconnect();
    this.gl?.getExtension("WEBGL_lose_context")?.loseContext();
    this.canvas.remove();
  }
}
