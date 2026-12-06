// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
// Vollbildansicht: Fotos (Zoom/Verschieben), Motion Photos, Videos, Panoramen (3D)
import { imageUrl, videoUrl, api, ICONS, rerender, ensureLeaflet } from "./app.js";
import { PanoViewer } from "./pano.js";
import { ICON } from "./icons.js";
import { store, settings } from "./settings.js";
import { t, tn, num, fixed, loc, compass, tErr } from "./i18n.js";

const el = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k != null) e.append(k.nodeType ? k : document.createTextNode(k));
  return e;
};
const icon = (d) => {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 24 24");
  s.innerHTML = d;
  return s;
};
const I = {
  close: ICON.close, prev: ICON.prev, next: ICON.next, info: ICON.info, download: ICON.download,
  fullscreen: ICON.fullscreen, best: ICON.best, save: ICON.save, up: ICON.up, home: ICON.home,
  rotL: ICON.rotL, rotR: ICON.rotR, plus: ICON.plus, minus: ICON.minus, rotate: ICON.autorotate,
};

const fmtDate = new Intl.DateTimeFormat(loc(), { weekday: "short", day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" });
const MOTION_LABEL = { off: "Off", once: "1×", loop: "Loop" };

// ------------------------------------------------------------------ Zoom & Verschieben
class ZoomPan {
  constructor(stage, img, viewer, aspect) {
    this.stage = stage; this.img = img; this.viewer = viewer; this.aspect = aspect;
    this.s = 1; this.x = 0; this.y = 0;
    this.fit();
    this.ro = new ResizeObserver(() => { this.fit(); this.clampPan(); this.apply(); });
    this.ro.observe(stage);
    this.pointers = new Map();
    this.swipe = null;
    // Alle Ereignisse an der (dauerhaften) Bühne hängen an diesem Signal und
    // werden beim Bildwechsel entfernt – sonst stören sie z. B. den Panorama-Viewer.
    this.abort = new AbortController();
    const sig = this.abort.signal;
    const on = (t, f, o = {}) => stage.addEventListener(t, f, { ...o, signal: sig });
    on("pointerdown", (e) => this.down(e));
    on("pointermove", (e) => this.move(e));
    on("pointerup", (e) => this.up(e));
    on("pointercancel", (e) => this.up(e));
    on("wheel", (e) => { e.preventDefault(); this.zoomAt(e.clientX, e.clientY, Math.pow(1.0018, -e.deltaY * (e.deltaMode === 1 ? 30 : 1))); }, { passive: false });
    on("dblclick", (e) => this.zoomAt(e.clientX, e.clientY, this.s > 1.05 ? 1 / this.s : 2.5 / this.s));
  }
  destroy() {
    this.abort.abort();
    this.ro.disconnect();
  }
  fit() {
    const r = this.stage.getBoundingClientRect();
    let w = r.width, h = w / this.aspect;
    if (h > r.height) { h = r.height; w = h * this.aspect; }
    this.img.style.width = Math.round(w) + "px";
    this.img.style.height = Math.round(h) + "px";
    this.onFit?.();
  }
  apply(animate = false) {
    this.img.style.transition = animate ? "transform .2s ease" : "none";
    this.img.style.transform = `translate(${this.x}px, ${this.y}px) scale(${this.s})`;
    if (this.s > 1.4) this.viewer.wantOriginal();
  }
  clampPan() {
    const r = this.stage.getBoundingClientRect();
    const w = this.img.offsetWidth * this.s, h = this.img.offsetHeight * this.s;
    const mx = Math.max(0, (w - r.width) / 2), my = Math.max(0, (h - r.height) / 2);
    this.x = Math.min(mx, Math.max(-mx, this.x));
    this.y = Math.min(my, Math.max(-my, this.y));
  }
  zoomAt(cx, cy, f) {
    const r = this.stage.getBoundingClientRect();
    const ns = Math.min(12, Math.max(1, this.s * f));
    const k = ns / this.s;
    const px = cx - (r.left + r.width / 2), py = cy - (r.top + r.height / 2);
    this.x = px - (px - this.x) * k;
    this.y = py - (py - this.y) * k;
    this.s = ns;
    if (ns === 1) { this.x = 0; this.y = 0; }
    this.clampPan();
    this.apply(true);
  }
  reset() { this.s = 1; this.x = 0; this.y = 0; this.apply(true); }
  down(e) {
    if (e.target.closest("button, video[controls]")) return;
    this.stage.setPointerCapture(e.pointerId);
    this.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY });
    if (this.pointers.size === 1 && this.s === 1) this.swipe = { x: e.clientX, y: e.clientY, t: performance.now() };
    else this.swipe = null;
  }
  move(e) {
    const p = this.pointers.get(e.pointerId);
    if (!p) return;
    if (this.pointers.size === 2) {
      const [a, b] = [...this.pointers.values()];
      const before = Math.hypot(a.x - b.x, a.y - b.y);
      p.x = e.clientX; p.y = e.clientY;
      const after = Math.hypot(a.x - b.x, a.y - b.y);
      if (before > 0) this.zoomAt((a.x + b.x) / 2, (a.y + b.y) / 2, after / before);
      return;
    }
    const dx = e.clientX - p.x, dy = e.clientY - p.y;
    p.x = e.clientX; p.y = e.clientY;
    if (this.s > 1) {
      this.x += dx; this.y += dy;
      this.clampPan();
      this.apply();
    } else if (this.swipe) {
      // Wischen: Bild folgt dem Finger
      const sx = e.clientX - this.swipe.x, sy = e.clientY - this.swipe.y;
      if (Math.abs(sx) > Math.abs(sy)) this.img.style.transform = `translateX(${sx}px)`;
      else if (sy > 0) this.img.style.transform = `translateY(${sy}px) scale(${1 - Math.min(sy / 1500, 0.2)})`;
      this.img.style.transition = "none";
    }
  }
  up(e) {
    this.pointers.delete(e.pointerId);
    if (this.swipe && this.pointers.size === 0) {
      const sx = e.clientX - this.swipe.x, sy = e.clientY - this.swipe.y;
      const fast = performance.now() - this.swipe.t < 300;
      this.swipe = null;
      const thr = fast ? 30 : 80;
      if (Math.abs(sx) > Math.abs(sy) && Math.abs(sx) > thr) return this.viewer.step(sx < 0 ? 1 : -1);
      if (sy > 120 && Math.abs(sy) > Math.abs(sx)) return this.viewer.close();
      this.apply(true);
    }
  }
}

// ------------------------------------------------------------------ Vollbildansicht
class Viewer {
  constructor() {
    this.root = el("div", { class: "viewer", hidden: true, role: "dialog", "aria-modal": "true", "aria-label": t("Full-screen view") });
    this.stage = el("div", { class: "v-stage" });
    this.title = el("div", { class: "v-title" });
    const btn = (ic, title, fn, cls = "") => el("button", { class: "v-btn " + cls, title, "aria-label": title, onclick: (e) => { e.stopPropagation(); fn(); } }, icon(ic));
    this.btnMotion = el("button", { class: "v-btn v-chip v-motion-btn", title: t("Play motion (Space)"), onclick: () => this.playMotion(true) }, icon(ICONS.motion), el("span", {}, "Motion"));
    this.btnMotionAuto = el("button", { class: "v-btn v-chip v-mode", title: t("Play automatically: off / once / loop"),
      onclick: () => this.cycleMotionMode() }, el("span", {}, ""));
    this.btn3d = el("button", { class: "v-btn v-chip", title: t("3D view / flat (P)"), onclick: () => this.toggle3d() }, icon(ICONS.sphere), el("span", {}, "3D"));
    this.btnAuto = btn(I.rotate, t("Auto-pan (Space)"), () => this.pano?.toggleAuto(), "v-auto");
    this.top = el("div", { class: "v-top" },
      btn(I.close, t("Close (Esc)"), () => this.close()),
      this.title,
      el("div", { class: "v-spacer" }),
      this.btnMotion, this.btnMotionAuto, this.btn3d, this.btnAuto,
      this.btnBest = el("button", { class: "v-btn v-chip", title: t("Pick the best shot from the motion video (B)"),
        onclick: (e) => { e.stopPropagation(); this.toggleBest(); } }, icon(I.best), el("span", {}, t("Best shot"))),
      this.btnRotL = btn(I.rotL, t("Rotate left (Shift+R)"), () => this.rotate(-90)),
      this.btnRotR = btn(I.rotR, t("Rotate right (R)"), () => this.rotate(90)),
      this.btnExport = btn(I.save, t("Export (E)"), () => this.openExport()),
      btn(I.download, t("Download original"), () => this.download()),
      btn(I.fullscreen, t("Full screen (F)"), () => this.fullscreen()),
      btn(I.info, t("Information (I)"), () => this.toggleInfo()));
    this.prevBtn = btn(I.prev, t("Previous (←)"), () => this.step(-1), "v-nav v-prev");
    this.nextBtn = btn(I.next, t("Next (→)"), () => this.step(1), "v-nav v-next");
    this.info = el("aside", { class: "v-info", "aria-label": t("Information") });
    this.status = el("div", { class: "v-status" });
    this.zoomCtl = el("div", { class: "v-zoom" },
      btn(I.plus, t("Zoom in (+)"), () => this.zoomBy(1.4)),
      btn(I.minus, t("Zoom out (−)"), () => this.zoomBy(1 / 1.4)));
    this.best = el("div", { class: "v-best", hidden: true });
    this.dialog = el("div", { class: "v-dialog-wrap", hidden: true });
    this.root.append(this.stage, this.top, this.prevBtn, this.nextBtn, this.zoomCtl, this.best, this.info, this.status, this.dialog);
    api("config").then((c) => { this.cfg = c; this.btnExport.hidden = !c.export; }).catch(() => {});
    document.body.append(this.root);

    this.onKey = this.onKey.bind(this);
    window.addEventListener("popstate", () => { if (this.isOpen) this.close(true); });
    this._bindTap();
  }

  get isOpen() { return !this.root.hidden; }

  open(items, index) {
    this.items = items;
    if (!this.isOpen) {
      this.root.hidden = false;
      document.body.classList.add("viewer-open");
      document.addEventListener("keydown", this.onKey);
      history.pushState({ lkViewer: true }, "");
      this.pushed = true;
      if (store.get("infoOpen", false) && innerWidth > 900) this.root.classList.add("info-open");
      this.setChrome(true);
    }
    this.show(index);
  }

  close(fromHistory = false) {
    if (!this.isOpen) return;
    this.cleanup();
    this.root.hidden = true;
    document.body.classList.remove("viewer-open");
    document.removeEventListener("keydown", this.onKey);
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    if (this.pushed && !fromHistory) history.back();
    this.pushed = false;
    // Kachel des zuletzt gezeigten Bildes in den Blick rücken
    const t = document.querySelector(`.tile[data-index="${this.index}"]`);
    t?.scrollIntoView({ block: "nearest" });
    t?.focus({ preventScroll: true });
  }

  cleanup() {
    this.closeBest();
    this.pano?.destroy(); this.pano = null;
    this.mini?.remove(); this.mini = null;
    this.stage.querySelectorAll("video").forEach((v) => { v.pause(); v.removeAttribute("src"); v.load(); });
    this.stage.replaceChildren();
    this.zp?.destroy();
    this.zp = null;
    this.root.classList.remove("motion-playing");
    this.status.textContent = "";
  }

  step(d) {
    const n = this.index + d;
    if (n >= 0 && n < this.items.length) this.show(n);
    else this.zp?.apply(true);
  }

  show(index) {
    this.cleanup();
    this.index = index;
    const it = this.items[index];
    this.it = it;
    this.hasOriginal = false;
    this.title.textContent = it.name;
    this.prevBtn.hidden = index === 0;
    this.nextBtn.hidden = index === this.items.length - 1;
    const isPano = it.kind === "pano" && it.pano;
    this.btn3d.hidden = !isPano;
    this.btnBest.hidden = !it.motion || it.kind === "pano";
    this.btnRotL.hidden = this.btnRotR.hidden = it.kind === "video" || it.kind === "pano";
    if (this.cfg) this.btnExport.hidden = !this.cfg.export || it.kind === "video";
    this.btnMotion.hidden = this.btnMotionAuto.hidden = !it.motion;
    this.updateMotionMode();
    this.root.dataset.kind = it.kind;

    if (it.kind === "video") this.showVideo(it);
    else if (isPano && store.get("pano3d", true)) this.showPano(it);
    else this.showImage(it);

    this.btnAuto.hidden = !this.pano;
    this.btn3d.classList.toggle("active", !!this.pano);
    this.renderInfo();
    this.preload();
  }

  showImage(it) {
    const frame = el("div", { class: "v-frame" });
    const img = el("img", { class: "v-img", alt: it.name, draggable: "false", src: imageUrl(it, "thumb") });
    frame.append(img);
    const full = new Image();
    full.src = imageUrl(it, "preview");
    full.decode().then(() => { if (this.it === it && !this.hasOriginal) img.src = full.src; }).catch(() => {});
    this.stage.append(frame);
    this.img = img;
    const aspect = it.width && it.height ? it.width / it.height : 1.5;
    this.zp = new ZoomPan(this.stage, frame, this, aspect);
    if (it.motion) {
      const v = el("video", { class: "v-motion", muted: true, playsinline: true, preload: "auto" });
      v.muted = true;
      v.addEventListener("ended", () => this.root.classList.remove("motion-playing"));
      v.addEventListener("playing", () => this.root.classList.add("motion-playing"));
      frame.append(v);
      // Motion-Video mit dem (vom Benutzer gedrehten) Foto mitdrehen
      if (it.rot) this.zp.onFit = () => {
        const fw = frame.offsetWidth, fh = frame.offsetHeight, q = it.rot % 180 === 90;
        Object.assign(v.style, { inset: "auto", left: "50%", top: "50%", width: (q ? fh : fw) + "px", height: (q ? fw : fh) + "px",
          transform: `translate(-50%, -50%) rotate(${it.rot}deg)` });
      };
      this.zp.onFit?.();
      this.motionVideo = v;
      v.loop = settings.get("motionMode") === "loop";
      if (settings.get("motionMode") !== "off") this.playMotion();
    } else {
      this.motionVideo = null;
    }
  }

  playMotion(force = false) {
    const v = this.motionVideo;
    if (!v) return;
    if (!v.src) v.src = videoUrl(this.it, true);
    if (!force && this.root.classList.contains("motion-playing")) return;
    this.zp?.reset();
    v.currentTime = 0;
    this.status.textContent = "";
    v.play().catch(() => { this.status.textContent = t("Motion video could not be played"); });
  }

  cycleMotionMode() {
    const order = ["once", "loop", "off"];
    const next = order[(order.indexOf(settings.get("motionMode")) + 1) % order.length];
    settings.set("motionMode", next);
    this.updateMotionMode();
    if (this.motionVideo) {
      this.motionVideo.loop = next === "loop";
      if (next === "off") { this.motionVideo.pause(); this.root.classList.remove("motion-playing"); }
      else this.playMotion(true);
    }
  }

  updateMotionMode() {
    const m = settings.get("motionMode");
    this.btnMotionAuto.firstChild.textContent = t("Auto: {mode}", { mode: t(MOTION_LABEL[m]) });
    this.btnMotionAuto.classList.toggle("active", m === "loop");
  }

  zoomBy(f) {
    if (this.pano) this.pano.zoom(1 / f);
    else this.zp?.zoomAt(this.stage.getBoundingClientRect().left + this.stage.clientWidth / 2,
      this.stage.getBoundingClientRect().top + this.stage.clientHeight / 2, f);
  }

  showVideo(it) {
    const v = el("video", { class: "v-video", controls: true, autoplay: true, playsinline: true, src: videoUrl(it, false) });
    v.addEventListener("error", () => { this.status.textContent = "Video kann nicht abgespielt werden"; });
    this.stage.append(v);
    this.motionVideo = null;
  }

  showPano(it) {
    this.motionVideo = null;
    this.pano = new PanoViewer(this.stage, it.pano, imageUrl(it, "pano"), {
      onError: (msg) => { this.status.textContent = msg + " – " + t("flat view"); this.pano?.destroy(); this.pano = null; this.showImage(it); },
    });
    if (this.pano?.failed) { this.pano.destroy(); this.pano = null; this.showImage(it); }
  }

  toggle3d() {
    store.set("pano3d", !this.pano);
    this.show(this.index);
  }

  wantOriginal() {
    if (this.hasOriginal || !this.img || this.it.kind === "video" || settings.get("dataSaver")) return;
    this.hasOriginal = true;
    const it = this.it;
    if (!/\.(jpe?g|png|webp|gif|avif)$/i.test(it.name) || (it.orientation && it.orientation !== 1) || it.rot) return;
    const o = new Image();
    o.src = `/api/original?path=${encodeURIComponent(it.path)}&t=${it.mtime}`;
    o.decode().then(() => { if (this.it === it) this.img.src = o.src; }).catch(() => {});
  }

  preload() {
    if (settings.get("dataSaver")) return;  // Datensparmodus: nichts vorab laden
    for (const d of [1, -1, 2]) {
      const it = this.items[this.index + d];
      if (it && it.kind !== "video") new Image().src = imageUrl(it, it.kind === "pano" && store.get("pano3d", true) ? "pano" : "preview");
    }
  }

  // Einmal tippen/klicken auf das Bild blendet die Bedienelemente aus, nochmal
  // tippen/klicken wieder ein. Gilt für Fotos, Motion Photos und Panoramen.
  // Wischen, Ziehen, Zwei-Finger-Zoom und Doppelklick (Zoom) lösen nichts aus.
  _bindTap() {
    let start = null, multi = false;
    const st = this.stage;
    st.addEventListener("pointerdown", (e) => {
      if (e.target.closest("button, video[controls]")) { start = null; return; }
      if (start) multi = true;          // zweiter Finger: kein Tippen
      else { start = { id: e.pointerId, x: e.clientX, y: e.clientY, t: performance.now() }; multi = false; }
      if (this._tapT) { clearTimeout(this._tapT); this._tapT = null; this._dbl = true; }  // Doppelklick
    });
    const end = (e) => {
      if (!start || e.pointerId !== start.id) return;
      const s = start; start = null;
      if (e.type === "pointercancel" || multi) return;
      if (this._dbl) { this._dbl = false; return; }
      if (Math.hypot(e.clientX - s.x, e.clientY - s.y) > 8 || performance.now() - s.t > 500) return;
      // kurz warten, ob ein Doppelklick (Zoom) folgt
      this._tapT = setTimeout(() => { this._tapT = null; this.toggleChrome(); }, 280);
    };
    st.addEventListener("pointerup", end);
    st.addEventListener("pointercancel", end);
  }

  toggleChrome() { this.setChrome(this.root.classList.contains("chrome-hidden")); }

  setChrome(visible) {
    clearTimeout(this._tapT); this._tapT = null; this._dbl = false;
    this.root.classList.toggle("chrome-hidden", !visible);
  }

  toggleInfo() {
    this.root.classList.toggle("info-open");
    store.set("infoOpen", this.root.classList.contains("info-open"));
    setTimeout(() => this.zp?.reset(), 220);
  }

  fullscreen() {
    if (document.fullscreenElement) document.exitFullscreen();
    else this.root.requestFullscreen?.().catch(() => {});
  }

  download() {
    const a = el("a", { href: `/api/original?path=${encodeURIComponent(this.it.path)}&download=1`, download: this.it.name });
    document.body.append(a); a.click(); a.remove();
  }

  // ================================================================ Bestes Foto wählen
  async toggleBest() {
    if (!this.best.hidden) return this.closeBest();
    const it = this.it, v = this.motionVideo;
    if (!it.motion || !v) return;
    this.root.classList.add("best-open");
    this.best.hidden = false;
    this.best.replaceChildren(el("div", { class: "b-head" }, t("Loading frames …")));
    let f;
    try { f = await api("frames", { path: it.path }); }
    catch (e) { this.best.replaceChildren(el("div", { class: "b-head" }, t("Error: {msg}", { msg: e.message }))); return; }
    if (this.it !== it) return;
    this.frames = f;
    // Video anhalten und als Vorschau des gewählten Bildes verwenden
    v.loop = false; v.pause();
    if (!v.src) v.src = videoUrl(it, true);
    this.root.classList.add("motion-playing");
    this.zp?.reset();

    const h = 64, scale = h / f.tile_h, tw = f.tile_w * scale;
    const strip = el("div", { class: "b-strip", style: `height:${h}px;width:${Math.round(tw * f.strip_times.length)}px;background-image:url('${f.strip_url}');background-size:auto ${h}px` });
    const cursor = el("div", { class: "b-cursor", style: `width:${Math.round(tw)}px` });
    strip.append(cursor);
    if (f.still_t != null) {
      const si = nearest(f.strip_times, f.still_t);
      strip.append(el("div", { class: "b-still", title: t("Original still"), style: `left:${Math.round((si + 0.5) * tw)}px` }));
    }
    const scroller = el("div", { class: "b-scroll" }, strip);
    this.bestLabel = el("span", { class: "b-label" });
    const nav = (d) => el("button", { class: "v-btn", title: d < 0 ? t("Previous frame (,)") : t("Next frame (.)"), onclick: () => this.stepFrame(d) }, icon(d < 0 ? I.prev : I.next));
    this.best.replaceChildren(
      el("div", { class: "b-head" },
        el("b", {}, t("Pick best shot")), this.bestLabel, el("span", { class: "v-spacer" }),
        nav(-1), nav(1),
        f.still_t != null ? el("button", { class: "v-btn v-chip", title: t("Go to the original still"), onclick: () => this.selectTime(f.still_t) }, t("Original")) : null,
        this.cfg?.export ? el("button", { class: "v-btn v-chip v-primary", onclick: () => this.openExport("frame") }, icon(I.save), el("span", {}, t("Export"))) : null,
        el("button", { class: "v-btn", title: t("Close"), onclick: () => this.closeBest() }, icon(I.close))),
      scroller);
    this.bestStrip = { strip, cursor, scroller, tw };

    // Antippen / Ziehen über den Filmstreifen
    const pick = (e) => {
      const r = strip.getBoundingClientRect();
      const idx = Math.max(0, Math.min(f.strip_times.length - 1, Math.floor((e.clientX - r.left) / tw)));
      // innerhalb einer Kachel fein auf alle Einzelbilder abbilden
      const frac = ((e.clientX - r.left) / tw) - idx;
      const t0 = f.strip_times[idx], t1 = f.strip_times[idx + 1] ?? f.times.at(-1);
      this.selectTime(f.times[nearest(f.times, t0 + Math.max(0, Math.min(1, frac)) * (t1 - t0))]);
    };
    strip.addEventListener("pointerdown", (e) => { strip.setPointerCapture(e.pointerId); this._scrub = true; pick(e); e.stopPropagation(); });
    strip.addEventListener("pointermove", (e) => { if (this._scrub) pick(e); });
    strip.addEventListener("pointerup", () => { this._scrub = false; });
    strip.addEventListener("pointercancel", () => { this._scrub = false; });
    this.selectTime(f.still_t ?? f.times[0], true);
  }

  selectTime(time, center = false) {
    const f = this.frames, v = this.motionVideo;
    if (!f || !v) return;
    const i = nearest(f.times, time);
    this.bestIndex = i;
    this.bestTime = f.times[i];
    const seek = () => { v.currentTime = Math.min(this.bestTime + 0.001, v.duration || this.bestTime); };
    if (v.readyState >= 1) seek(); else v.addEventListener("loadedmetadata", seek, { once: true });
    const { cursor, scroller, tw } = this.bestStrip;
    const si = nearest(f.strip_times, this.bestTime);
    cursor.style.left = Math.round(si * tw) + "px";
    const x = si * tw;
    if (center || x < scroller.scrollLeft || x + tw > scroller.scrollLeft + scroller.clientWidth)
      scroller.scrollLeft = x - scroller.clientWidth / 2 + tw / 2;
    const isStill = f.still_t != null && Math.abs(f.times[nearest(f.times, f.still_t)] - this.bestTime) < 1e-6;
    this.bestLabel.textContent = t("Frame {a} of {b}", { a: i + 1, b: f.times.length }) + ` · ${fixed(this.bestTime, 2)} s` + (isStill ? " · " + t("Original still") : "");
  }

  stepFrame(d) {
    if (this.frames) this.selectTime(this.frames.times[Math.max(0, Math.min(this.frames.times.length - 1, this.bestIndex + d))]);
  }

  closeBest() {
    if (this.best.hidden) return;
    this.best.hidden = true;
    this.root.classList.remove("best-open");
    this.frames = null;
    this.root.classList.remove("motion-playing");
    if (this.motionVideo) this.motionVideo.loop = settings.get("motionMode") === "loop";
  }

  // ================================================================ Export-Dialog
  openExport(preselect) {
    const it = this.it;
    if (!this.cfg?.export || it.kind === "video") return;
    const stem = it.name.replace(/\.[^.]+$/, "").replace(/\.MP$/i, "");
    const opts = [];
    if (this.frames && this.bestTime != null) {
      const w = this.motionVideo?.videoWidth, h = this.motionVideo?.videoHeight;
      opts.push({ what: "frame", label: t("Selected frame from the motion video"), sub: t("Time {s} s · video resolution", { s: fixed(this.bestTime, 2) }), name: `${stem}_frame_${Math.round(this.bestTime * 1000)}ms.jpg` });
    }
    if (it.motion) {
      opts.push({ what: "still", label: t("Still image as JPEG"), sub: `${it.width} × ${it.height} · ` + t("without the attached video"), name: `${stem}_still.jpg` });
      opts.push({ what: "video", label: t("Motion video as MP4"), sub: t("Original video from the file"), name: `${stem}_motion.mp4` });
    }
    opts.push({ what: "original", label: t("Copy of the original file"), sub: it.name, name: it.name });
    let sel = opts.find((o) => o.what === preselect) || opts[0];

    const nameIn = el("input", { type: "text", class: "d-input", value: sel.name, spellcheck: "false" });
    const radios = opts.map((o) => el("label", { class: "d-opt" },
      el("input", { type: "radio", name: "exp", checked: o === sel, onchange: () => { sel = o; nameIn.value = o.name; } }),
      el("span", {}, o.label, el("small", {}, o.sub))));
    const pathIn = el("input", { type: "text", class: "d-input", spellcheck: "false" });
    const list = el("div", { class: "d-list" });
    const msg = el("div", { class: "d-msg" });
    const browse = async (p) => {
      try {
        const d = await api("dirs", p ? { path: p } : {});
        pathIn.value = d.path;
        list.replaceChildren(
          ...(d.parent ? [el("button", { class: "d-dir up", onclick: () => browse(d.parent) }, icon(I.up), t("parent folder"))] : []),
          ...d.dirs.map((n) => el("button", { class: "d-dir", onclick: () => browse(d.path.replace(/\/$/, "") + "/" + n) }, icon(ICONS.folder), n)));
        if (!d.exists) list.append(el("div", { class: "d-empty" }, t("Folder does not exist yet – it will be created when saving")));
        else if (!d.dirs.length) list.append(el("div", { class: "d-empty" }, t("no subfolders")));
        this._expDefault = d.default;
      } catch (e) { msg.textContent = e.message; }
    };
    const close = () => { this.dialog.hidden = true; this.dialog.replaceChildren(); };
    const save = async () => {
      msg.textContent = t("Saving …"); msg.className = "d-msg";
      try {
        const r = await fetch("/api/export", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ path: it.path, what: sel.what, dir: pathIn.value, name: nameIn.value, t: sel.what === "frame" ? this.bestTime : null }) });
        const d = await r.json();
        if (!r.ok) throw new Error(d.error ? tErr(d.error) : r.statusText);
        store.set("exportDir", pathIn.value);
        close();
        this.toast(t("Saved: {path}", { path: d.saved }));
      } catch (e) { msg.textContent = t("Error: {msg}", { msg: e.message }); msg.className = "d-msg err"; }
    };
    const box = el("div", { class: "v-dialog", role: "dialog", "aria-modal": "true", "aria-label": t("Export"),
      onkeydown: (e) => { e.stopPropagation(); if (e.key === "Escape") close(); if (e.key === "Enter" && e.target.tagName === "INPUT" && e.target.type === "text") { if (e.target === pathIn) browse(pathIn.value); else save(); } } },
      el("h2", {}, t("Export")),
      el("div", { class: "d-opts" }, radios),
      el("label", { class: "d-label" }, t("Target folder (on the server)")),
      el("div", { class: "d-row" }, pathIn,
        el("button", { class: "d-btn icon", title: t("Open folder"), onclick: () => browse(pathIn.value) }, icon(I.next)),
        el("button", { class: "d-btn icon", title: t("Suggested export folder"), onclick: () => browse(this._expDefault) }, icon(I.home))),
      list,
      el("label", { class: "d-label" }, t("File name")), nameIn,
      el("p", { class: "d-note" }, t("The original file stays unchanged. Missing folders are created; existing files are not overwritten.")),
      msg,
      el("div", { class: "d-actions" },
        el("button", { class: "d-btn", onclick: close }, t("Cancel")),
        el("button", { class: "d-btn primary", onclick: save }, t("Save"))));
    this.dialog.replaceChildren(box);
    this.dialog.hidden = false;
    this.dialog.onclick = (e) => { if (e.target === this.dialog) close(); };
    browse(store.get("exportDir", null)).then(() => nameIn.focus());
  }

  // Drehen: nur gespeichert in Lichtkasten, die Originaldatei bleibt unverändert
  async rotate(delta) {
    const it = this.it;
    if (!it || it.kind === "video" || it.kind === "pano") return;
    const deg = (((it.rot || 0) + delta) % 360 + 360) % 360;
    try {
      const r = await fetch("/api/rotate", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: it.path, deg }) });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error ? tErr(d.error) : r.statusText);
      it.width = d.width; it.height = d.height;
      if (d.rot) it.rot = d.rot; else delete it.rot;
    } catch (e) { return this.toast(t("Rotating failed: {msg}", { msg: e.message })); }
    if (this.it === it) this.show(this.index);
    rerender();
  }

  toast(text) {
    this.status.textContent = text;
    clearTimeout(this._toastT);
    this._toastT = setTimeout(() => { if (this.status.textContent === text) this.status.textContent = ""; }, 6000);
  }

  onKey(e) {
    if (!this.dialog.hidden) return;
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    const k = e.key;
    if (!this.best.hidden && (k === "," || k === "." || k === "ArrowLeft" || k === "ArrowRight")) {
      e.preventDefault();
      return this.stepFrame(k === "," || k === "ArrowLeft" ? -1 : 1);
    }
    if (!this.best.hidden && k === "Escape") { e.preventDefault(); return this.closeBest(); }
    const map = {
      b: () => this.toggleBest(), B: () => this.toggleBest(),
      r: () => this.rotate(90), R: () => this.rotate(-90),
      e: () => this.openExport(this.frames ? "frame" : undefined), E: () => this.openExport(this.frames ? "frame" : undefined),
      Escape: () => this.close(),
      ArrowLeft: () => this.step(-1),
      ArrowRight: () => this.step(1),
      Home: () => this.show(0),
      End: () => this.show(this.items.length - 1),
      i: () => this.toggleInfo(), I: () => this.toggleInfo(),
      f: () => this.fullscreen(), F: () => this.fullscreen(),
      p: () => this.it.pano && this.toggle3d(), P: () => this.it.pano && this.toggle3d(),
      "+": () => this.zoomBy(1.25),
      "-": () => this.zoomBy(0.8),
      "0": () => this.pano ? this.pano.reset() : this.zp?.reset(),
      " ": () => {
        if (this.pano) this.pano.toggleAuto();
        else if (this.motionVideo) this.playMotion(true);
        else { const v = this.stage.querySelector("video"); if (v) v.paused ? v.play() : v.pause(); }
      },
    };
    if (this.pano && (k === "ArrowUp" || k === "ArrowDown")) {
      e.preventDefault();
      return this.pano.rotate(0, k === "ArrowUp" ? 5 : -5);
    }
    if (map[k]) { e.preventDefault(); map[k](); }
  }

  // ---------------------------------------------------------------- Info-Bereich
  renderInfo() {
    const it = this.it;
    const rows = [];
    const row = (label, ...val) => rows.push(el("div", { class: "i-row" }, el("div", { class: "i-label" }, label), el("div", { class: "i-val" }, ...val)));
    if (it.taken) {
      const d = new Date(it.taken);
      const tz = /([+-]\d\d:\d\d|Z)$/.exec(it.taken);
      const src = { mtime: " (" + t("no metadata – file date") + ")", filename: " (" + t("from the file name") + ")" }[it.taken_source];
      row(t("Taken"), fmtDate.format(isNaN(d) ? new Date() : localDate(it.taken)),
        src ? el("small", {}, src) : null,
        tz && !it.taken_source ? el("small", {}, ` UTC${tz[1] === "Z" ? "" : tz[1].replace(":00", "")}`) : null);
    }
    if (it.mtime) {
      // Dateidatum (Änderungszeit der Datei) – oft durch Kopieren verfälscht
      const md = new Date(it.mtime * 1000);
      const diffDays = it.taken && it.taken_source !== "mtime" ? Math.abs(md - new Date(it.taken)) / 864e5 : 0;
      row(t("File date"), fmtDate.format(md),
        diffDays >= 1 ? el("small", { class: "i-warn" }, " · " + tn(diffDays < 2 ? 1 : Math.round(diffDays), "differs from capture time by {n} day", "differs from capture time by {n} days")) : null);
    }
    const kinds = { photo: t("Photo"), motion: t("Motion Photo"), pano: it.pano?.photosphere ? "Photo Sphere" : t("Panorama"), wide: t("Wide image"), video: t("Video") };
    row(t("Type"), kinds[it.kind] || it.kind, it.ultrahdr ? " · Ultra HDR" : "", it.motion && it.kind === "pano" ? " · Motion" : "",
      it.pano?.estimated ? " · " + t("geometry estimated") : it.pano?.source === "hugin" ? " · Hugin" : "");
    if (it.series) {
      // Pixel-Serienaufnahme (.MC.): alle Fotos derselben Serie in der aktuellen Liste
      const members = this.items.map((x, i) => [x, i]).filter(([x]) => x.series?.id === it.series.id);
      row(t("Series"), t("Series shot (MC)"), el("small", {}, " · " + tn(members.length, "{n} photo here", "{n} photos here")),
        members.length > 1 ? el("div", { class: "i-series" }, ...members.map(([x, i], k) =>
          el("button", { class: "i-chip" + (x === it ? " active" : ""), title: x.name,
            onclick: () => this.show(i) }, String(k + 1)))) : null);
    }
    row(t("File"), el("span", { class: "i-break" }, it.name));
    const dir = it.path.includes("/") ? it.path.slice(0, it.path.lastIndexOf("/")) : "";
    if (dir) row(t("Folder"), el("span", { class: "i-break" }, dir));
    const mb = fixed(it.size / 1048576, 1) + " MB";
    if (it.width) row(t("Size"), `${it.width} × ${it.height}`, el("small", {}, ` · ${fixed(it.width * it.height / 1e6, 1)} MP · ${mb}`));
    else row(t("Size"), mb);
    const c = it.camera;
    if (c) {
      if (c.model) row(t("Camera"), [c.make && !c.model.startsWith(c.make) ? c.make + " " : "", c.model].join(""));
      if (c.lens) row(t("Lens"), c.lens);
      const exp = [];
      if (c.fnumber) exp.push("ƒ/" + num(c.fnumber));
      if (c.exposure) exp.push(c.exposure >= 1 ? `${c.exposure} s` : `1/${Math.round(1 / c.exposure)} s`);
      if (c.focal) exp.push(num(c.focal) + " mm" + (c.focal35 ? " (" + t("{n} mm full-frame equiv.", { n: Math.round(c.focal35) }) + ")" : ""));
      if (c.iso) exp.push("ISO " + c.iso);
      if (exp.length) row(t("Exposure"), exp.join(" · "));
    }
    if (it.pano) {
      const p = it.pano;
      row(t("Panorama"), `${Math.round(p.hfov)}° × ${Math.round(p.vfov)}°`,
        el("small", {}, " (" + t("{a}° to {b}° pitch", { a: Math.round(p.pitch_max), b: Math.round(p.pitch_min) }) + ")"));
      if (p.heading != null) row(t("Direction"), `${Math.round(p.heading)}° ${compass(p.heading)}`);
    }
    if (it.motion) {
      const mv = el("span", {}, "…");
      row(t("Motion video"), mv);
      api("videoinfo", { path: it.path, motion: 1 }).then((v) => {
        mv.textContent = [v.duration && `${fixed(v.duration, 1)} s`,
          v.width && `${v.width}×${v.height}`, v.codec && v.codec.toUpperCase(), v.fps && `${Math.round(v.fps)} fps`].filter(Boolean).join(" · ");
      }).catch(() => { mv.textContent = "–"; });
    }
    if (it.gps) {
      const g = it.gps;
      const ll = `${g.lat.toFixed(5)}, ${g.lon.toFixed(5)}`;
      row(t("Location"), ll, g.alt != null ? el("small", {}, ` · ${Math.round(g.alt)} m`) : null);
      if (g.direction != null && !it.pano) row(t("Direction"), `${Math.round(g.direction)}° ${compass(g.direction)}`);
    }
    this.mini?.remove(); this.mini = null;
    const extra = [];
    if (it.gps) {
      const box = el("div", { class: "i-map" });
      extra.push(box);
      ensureLeaflet().then((ok) => ok ? import("./map.js") : null).then(async (m) => {
        if (!m) { box.remove(); return; }
        if (this.it !== it) return;
        this.mini = await m.miniMap(box, it);
      });
    }
    this.info.replaceChildren(el("h2", {}, t("Information")), ...rows, ...extra);
  }
}

function nearest(arr, t) {
  let best = 0, d = Infinity;
  for (let i = 0; i < arr.length; i++) { const x = Math.abs(arr[i] - t); if (x < d) { d = x; best = i; } }
  return best;
}

// Aufnahmezeit so anzeigen, wie sie am Aufnahmeort war (ohne Umrechnung)
function localDate(iso) {
  const m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)/.exec(iso);
  return m ? new Date(+m[1], m[2] - 1, +m[3], +m[4], +m[5], +m[6]) : new Date(iso);
}

window.lkViewer = new Viewer();
