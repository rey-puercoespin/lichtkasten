// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
// Größen von Seitenleiste, Karte und Zeitleiste durch Ziehen einstellen (Maus und Touch).
// Die Größen werden als CSS-Variablen auf <html> gesetzt und pro Gerät gespeichert
// (getrennt für Handy- und PC-Ansicht). Doppelklick/-tippen auf einen Griff = Standardgröße.
import { t } from "./i18n.js";
import { store } from "./settings.js";

const MOBILE = matchMedia("(max-width: 800px)");
const root = document.documentElement;
const keyFor = (name) => `size.${MOBILE.matches ? "m" : "d"}.${name}`;

const PANELS = {
  sidebar: { min: 180, max: () => Math.min(600, innerWidth * 0.9) },
  map: { min: 160, max: () => MOBILE.matches ? innerHeight - 140 : innerWidth - 320 },
  timeline: { min: 120, max: () => innerHeight * 0.7 },
};
// CSS-Variable je Bereich (Karte: am Handy die Höhe, am PC die Breite)
const cssVar = (name) => ({ sidebar: "--sidebar-w", timeline: "--tl-h",
  map: MOBILE.matches ? "--map-h" : "--map-w" })[name];

function apply(name) {
  const p = PANELS[name];
  if (name === "map") { root.style.removeProperty("--map-h"); root.style.removeProperty("--map-w"); }
  const v = store.get(keyFor(name), null);
  if (v) root.style.setProperty(cssVar(name), Math.round(Math.min(Math.max(v, p.min), p.max())) + "px");
  else root.style.removeProperty(cssVar(name));
}

function applyAll() {
  for (const n of Object.keys(PANELS)) apply(n);
}

// Griff an ein Element hängen. edge: "left" | "right" | "top" | "bottom"
function attach(panelEl, name, edge, onResize) {
  const h = document.createElement("div");
  h.className = `resizer resizer-${edge}`;
  h.title = t("Drag to resize – double-click: default size");
  h.setAttribute("role", "separator");
  h.setAttribute("aria-orientation", edge === "left" || edge === "right" ? "vertical" : "horizontal");
  h.append(document.createElement("span"));
  panelEl.append(h);

  let start = null;
  h.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    e.stopPropagation();
    h.setPointerCapture(e.pointerId);
    const r = panelEl.getBoundingClientRect();
    const size = edge === "left" || edge === "right" ? r.width : r.height;
    start = { x: e.clientX, y: e.clientY, size };
    document.body.classList.add("resizing");
  });
  h.addEventListener("pointermove", (e) => {
    if (!start) return;
    const p = PANELS[name];
    const d = { left: start.x - e.clientX, right: e.clientX - start.x,
                top: start.y - e.clientY, bottom: e.clientY - start.y }[edge];
    const v = Math.round(Math.min(Math.max(start.size + d, p.min), p.max()));
    root.style.setProperty(cssVar(name), v + "px");
    store.set(keyFor(name), v);
    onResize?.();
  });
  const end = () => {
    if (!start) return;
    start = null;
    document.body.classList.remove("resizing");
    onResize?.(true);
  };
  h.addEventListener("pointerup", end);
  h.addEventListener("pointercancel", end);
  h.addEventListener("dblclick", () => {
    store.set(keyFor(name), null);
    apply(name);
    onResize?.(true);
  });
}

export function initResizers({ sidebar, mapview, timeline, onResize }) {
  applyAll();
  attach(sidebar, "sidebar", "right", onResize);
  // Karte: am PC linker Rand (Breite), am Handy unterer Rand (Höhe)
  attach(mapview, "map", "left", onResize);
  attach(mapview, "map", "bottom", onResize);
  attach(timeline, "timeline", "top", onResize);
  MOBILE.addEventListener("change", () => { applyAll(); onResize?.(true); });
}
