// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
// Zeitleiste: Unterordner als Balken mit Namensschild, Fotos des Ordners als Striche.
// Zoomen: Mausrad / zwei Finger / Knöpfe; Verschieben: Ziehen.
import { state, navigate, openViewerPath, setTimeFilter, timelineItems, folderInMap, timeOf, folderRange } from "./app.js";
import { settings } from "./settings.js";
import { t, tn, loc } from "./i18n.js";

const DAY = 86400e3;
const LANES = 3;
const fmtRange = new Intl.DateTimeFormat(loc(), { day: "numeric", month: "short", year: "numeric" });
const fmtMonth = new Intl.DateTimeFormat(loc(), { month: "short" });
const MONTHS = Array.from({ length: 12 }, (_, m) => fmtMonth.format(new Date(2000, m, 15)).replace(/\.$/, ""));
const fmtDayMonth = new Intl.DateTimeFormat(loc(), { day: "numeric", month: "short" });

const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
};

export const timeline = {
  root: null, t0: 0, t1: 1, folders: [], photos: [],

  init(root) {
    this.root = root;
    this.head = el("div", "tl-head");
    this.title = el("span", "tl-title");
    const btn = (label, title, fn) => { const b = el("button", "tl-btn", label); b.title = title; b.onclick = fn; return b; };
    const chk = el("label", "tl-check");
    chk.title = t("Gallery, map and timeline show only photos/folders within the timeline period and the map area");
    this.filterBox = el("input");
    this.filterBox.type = "checkbox";
    this.filterBox.checked = settings.get("syncFilter");
    this.filterBox.onchange = () => settings.set("syncFilter", this.filterBox.checked);
    chk.append(this.filterBox, t("Filter in sync"));
    document.addEventListener("lk:settings", (e) => {
      if (e.detail.key !== "syncFilter") return;
      this.filterBox.checked = e.detail.value;
      this.updateFilter();
    });
    this.head.append(this.title, el("span", "tl-spacer"), chk,
      btn("‹", t("Move left"), () => this.pan(-0.4)),
      btn("›", t("Move right"), () => this.pan(0.4)),
      btn("−", t("Zoom out"), () => this.zoom(1.6)),
      btn("+", t("Zoom in"), () => this.zoom(1 / 1.6)),
      btn(t("All"), t("Show the whole period"), () => this.fitAll()));
    this.track = el("div", "tl-track");
    this.axis = el("div", "tl-axis");
    this.track.append(this.axis);
    root.append(this.head, this.track);
    this.bindInput();
    new ResizeObserver(() => this.render()).observe(this.track);
    document.addEventListener("lk:folder", () => this.load(true));
    document.addEventListener("lk:overview", () => this.load(false));
    // gekoppelt: geänderter Kartenausschnitt -> nur passende Fotos/Ordner, Grenzen anpassen
    document.addEventListener("lk:filters", (e) => {
      if (e.detail.changed.includes("map")) this.load(true);
      else if (e.detail.changed.includes("guess")) this.load(false);
    });
  },

  // ---------------------------------------------------------------- Daten
  load(newFolder) {
    if (!this.root || this.root.hidden) return;
    const f = state.folder;
    if (!f) return;
    const ov = state.overview && state.overview.path === f.path ? state.overview : null;
    this.folders = (ov?.dirs || []).filter((d) => folderInMap(d)).map((d) => {
      const [a, b] = folderRange(d);
      return { ...d, a, b: Number.isFinite(b) ? b : a };
    }).filter((d) => Number.isFinite(d.a)).sort((x, y) => x.a - y.a);
    this.photos = timelineItems().map((it, i) => ({ t: timeOf(it), i, name: it.name, path: it.path }))
      .filter((p) => Number.isFinite(p.t));
    const waiting = f.dirs.length && !ov && !f.search;
    this.title.textContent = waiting ? t("Timeline") + " – " + t("Analysing folders …")
      : `${t("Timeline")} – ${f.name}` + (settings.get("timeSource") === "mtime" ? " (" + t("by file date") + ")" : "") + (!this.folders.length && !this.photos.length ? " (" + t("no dates") + ")" : "");
    if (newFolder || !this._fitted) this.fitAll();
    else this.render();
  },

  fitAll() {
    const ts = [...this.folders.flatMap((d) => [d.a, d.b]), ...this.photos.map((p) => p.t)];
    if (!ts.length) { this.t0 = Date.now() - 365 * DAY; this.t1 = Date.now(); this._fitted = false; return this.render(); }
    let a = Math.min(...ts), b = Math.max(...ts);
    const span = Math.max(b - a, 6 * 3600e3);
    this.t0 = a - span * 0.06;
    this.t1 = b + span * 0.06;
    this._fitted = true;
    this.render();
  },

  pan(f) {
    const d = (this.t1 - this.t0) * f;
    this.t0 += d; this.t1 += d;
    this.render();
  },

  zoom(f, cx) {
    const w = this.track.clientWidth || 1;
    const x = cx ?? w / 2;
    const tc = this.t0 + (x / w) * (this.t1 - this.t0);
    const span = Math.min(Math.max((this.t1 - this.t0) * f, 10 * 60e3), 200 * 365 * DAY);
    this.t0 = tc - (x / w) * span;
    this.t1 = this.t0 + span;
    this.render();
  },

  // ---------------------------------------------------------------- Zeichnen
  render() {
    if (!this.track || this.root.hidden) return;
    const w = this.track.clientWidth;
    if (!w) return;
    const k = w / (this.t1 - this.t0);
    const X = (t) => (t - this.t0) * k;
    const frag = document.createDocumentFragment();

    // Achse
    this.axis.replaceChildren();
    for (const tk of ticks(this.t0, this.t1, w)) {
      const x = X(tk.t);
      const tick = el("div", "tl-tick" + (tk.major ? " major" : ""));
      tick.style.left = x + "px";
      const lab = el("span", "tl-tick-label", tk.label);
      tick.append(lab);
      this.axis.append(tick);
    }

    // Ordner: Spuren vergeben, damit sich Schilder nicht überdecken
    const laneEnd = new Array(LANES).fill(-Infinity);
    for (const d of this.folders) {
      const x0 = X(d.a), x1 = Math.max(X(d.b), x0 + 6);
      if (x1 < -200 || x0 > w + 200) continue;
      const labelW = Math.min(220, d.name.length * 7 + 22);
      let lane = laneEnd.findIndex((e) => e + 6 < x0);
      const hideLabel = lane === -1;
      if (hideLabel) lane = LANES - 1;
      laneEnd[lane] = Math.max(laneEnd[lane], x1, hideLabel ? -Infinity : x0 + labelW);
      const g = el("button", "tl-folder" + (hideLabel ? " nolabel" : ""));
      g.style.left = x0 + "px";
      g.style.top = (lane * 34) + "px";
      g.style.width = Math.max(x1 - x0, hideLabel ? 6 : labelW) + "px";
      g.title = `${d.name}\n` + tn(d.count, "{n} item", "{n} items") + ` · ${range(d.a, d.b)}`;
      const bar = el("span", "tl-bar");
      bar.style.width = (x1 - x0) + "px";
      const label = el("span", "tl-bubble", d.name);
      // Schild am rechten Rand nach innen rücken, damit es nicht abgeschnitten wird
      const shift = Math.min(0, w - (x0 + labelW) - 2);
      if (shift < 0) { label.style.left = shift + "px"; label.classList.add("shifted"); }
      g.append(label, bar);
      g.onclick = (e) => { if (!this._dragged) navigate(d.path); e.stopPropagation(); };
      frag.append(g);
    }
    // Fotos des aktuellen Ordners
    for (const p of this.photos) {
      const x = X(p.t);
      if (x < -2 || x > w + 2) continue;
      const b = el("button", "tl-photo");
      b.style.left = x + "px";
      b.title = p.name + "\n" + new Date(p.t).toLocaleString(loc());
      b.onclick = (e) => { if (!this._dragged) openViewerPath(p.path); e.stopPropagation(); };
      frag.append(b);
    }
    this.track.querySelectorAll(".tl-folder, .tl-photo").forEach((n) => n.remove());
    this.track.append(frag);
    this.updateFilter();
  },

  updateFilter() {
    if (!settings.get("syncFilter")) return setTimeFilter(null);
    if (this.root.hidden) return;  // Zeitleiste zu: letzten Zeitraum behalten
    if (!this._fitted) return setTimeFilter(null);  // noch keine Daten: Platzhalter-Zeitraum nicht filtern
    setTimeFilter([this.t0, this.t1]);
  },

  // ---------------------------------------------------------------- Bedienung
  bindInput() {
    const tr = this.track;
    const ptrs = new Map();
    tr.addEventListener("wheel", (e) => {
      e.preventDefault();
      const r = tr.getBoundingClientRect();
      if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) {  // Touchpad: waagrecht schieben
        const dt = (e.deltaX / r.width) * (this.t1 - this.t0);
        this.t0 += dt; this.t1 += dt; return this.render();
      }
      this.zoom(Math.pow(1.0015, e.deltaY * (e.deltaMode === 1 ? 30 : 1)), e.clientX - r.left);
    }, { passive: false });
    tr.addEventListener("pointerdown", (e) => {
      ptrs.set(e.pointerId, { x: e.clientX, x0: e.clientX });
      this._dragged = false;
    });
    tr.addEventListener("pointermove", (e) => {
      const p = ptrs.get(e.pointerId);
      if (!p) return;
      const r = tr.getBoundingClientRect();
      if (ptrs.size === 1) {
        const dx = e.clientX - p.x;
        if (Math.abs(e.clientX - p.x0) > 4) {
          if (!this._dragged) tr.setPointerCapture(e.pointerId);
          this._dragged = true;
        }
        if (this._dragged) {
          const dt = (dx / r.width) * (this.t1 - this.t0);
          this.t0 -= dt; this.t1 -= dt;
          this.render();
        }
      } else if (ptrs.size === 2) {
        const [a, b] = [...ptrs.values()];
        const before = Math.abs(a.x - b.x);
        p.x = e.clientX;
        const after = Math.abs(a.x - b.x);
        if (before > 10 && after > 10) this.zoom(before / after, (a.x + b.x) / 2 - r.left);
        this._dragged = true;
      }
      p.x = e.clientX;
    });
    const up = (e) => { ptrs.delete(e.pointerId); setTimeout(() => { if (!ptrs.size) this._dragged = false; }, 0); };
    tr.addEventListener("pointerup", up);
    tr.addEventListener("pointercancel", up);
  },
};

function range(a, b) {
  const s = fmtRange.format(new Date(a)), e = fmtRange.format(new Date(b));
  return s === e ? s : `${s} – ${e}`;
}

// Achsenteilung passend zum Zoom: Jahre, Monate, Tage oder Stunden
function ticks(t0, t1, w) {
  const span = t1 - t0, perPx = span / w;
  const out = [];
  const d = new Date(t0);
  if (perPx > 120 * DAY / 80) {                        // Jahre
    const step = perPx > 365 * DAY / 30 ? 5 : 1;
    let y = Math.floor(d.getFullYear() / step) * step;
    for (let t; (t = new Date(y, 0, 1).getTime()) < t1; y += step) if (t >= t0) out.push({ t, label: String(y), major: true });
  } else if (perPx > 2 * DAY / 70) {                   // Monate
    let y = d.getFullYear(), m = d.getMonth();
    for (let t; (t = new Date(y, m, 1).getTime()) < t1; m++) {
      if (m > 11) { m = 0; y++; t = new Date(y, 0, 1).getTime(); }
      if (t >= t0) out.push({ t, label: m === 0 ? String(y) : MONTHS[m], major: m === 0 });
    }
  } else if (perPx > 3600e3 / 30) {                    // Tage
    const step = perPx > DAY / 40 ? 7 : 1;
    let day = new Date(d.getFullYear(), d.getMonth(), d.getDate());
    for (; day.getTime() < t1; day = new Date(day.getFullYear(), day.getMonth(), day.getDate() + step)) {
      const t = day.getTime();
      if (t >= t0) out.push({ t, label: fmtDayMonth.format(day), major: day.getDate() === 1 });
    }
  } else {                                             // Stunden
    const step = perPx > 3600e3 / 60 ? 3 : 1;
    let h = new Date(d.getFullYear(), d.getMonth(), d.getDate(), d.getHours());
    for (; h.getTime() < t1; h = new Date(h.getTime() + step * 3600e3)) {
      const t = h.getTime();
      if (t >= t0) out.push({ t, label: h.getHours() === 0 ? fmtDayMonth.format(h) : `${h.getHours()}:00`, major: h.getHours() === 0 });
    }
  }
  return out;
}
