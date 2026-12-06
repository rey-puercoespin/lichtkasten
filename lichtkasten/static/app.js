// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
// Lichtkasten – Oberfläche: Ordnerbaum + Galerie
import { justify } from "./layout.js";
import { store, settings, variant } from "./settings.js";
import { initResizers } from "./resize.js";
import { ICON, fillIcons } from "./icons.js";
import { t, tn, num, loc, applyI18n, lang, tErr } from "./i18n.js";

const $ = (s) => document.querySelector(s);
const MOBILE = matchMedia("(max-width: 800px)");

const state = {
  folder: null,            // Antwort von /api/folder
  allItems: [],            // sortierte Medien (ungefiltert; Karte, Zeitleiste)
  items: [],               // angezeigte Medien (ggf. nach Karte/Zeitraum gefiltert)
  filter: { map: null, time: null },
  guessPending: { items: false, overview: false },   // Ortsschätzung läuft noch
  rowHeight: store.get("rowHeight", MOBILE.matches ? 130 : 220),
  sort: ["taken-asc", "taken-desc", "name-asc", "name-desc", "mtime-asc", "mtime-desc"]
    .includes(store.get("sort")) ? store.get("sort") : "taken-asc",
  expanded: new Set(store.get("expanded", [])),
};

// ------------------------------------------------------------------ Hilfen
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
export async function api(endpoint, params = {}) {
  const url = "/api/" + endpoint + "?" + new URLSearchParams(params);
  const r = await fetch(url);
  const data = await r.text().then((s) => JSON.parse(s, adoptPanoGuess)).catch(() => null);
  if (!data) throw new Error(t("Invalid response from server"));
  if (!r.ok) throw new Error(data.error ? tErr(data.error) : r.statusText);
  return data;
}
// Breite Bilder ohne Panorama-Angaben: geschätzte Geometrie nach Einstellung verwenden
function adoptPanoGuess(k, v) {
  if (v && typeof v === "object" && v.pano_guess && !v.pano && !v.rot) {
    const mode = settings.get("panoGuess");
    if (mode === "all" || (mode === "hint" && v.pano_guess.hint)) { v.kind = "pano"; v.pano = v.pano_guess; }
  }
  return v;
}
// Bild-/Video-Adressen; im Datensparmodus automatisch die kleinen Varianten
export const imageUrl = (it, v = "thumb") =>
  `/api/image?${new URLSearchParams({ path: it.path, v: variant(v), t: it.mtime, ...(it.rot ? { r: it.rot } : {}) })}`;
export const videoUrl = (it, motion) =>
  `/api/video?${new URLSearchParams({ path: it.path, t: it.mtime, ...(motion ? { motion: 1 } : {}),
    ...(settings.get("dataSaver") ? { q: "s" } : {}) })}`;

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
const svg = (d) => {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 24 24");
  s.innerHTML = d;
  return s;
};
export const ICONS = ICON;   // eigene Symbole (icons.js)

// ------------------------------------------------------------------ Navigation
const pathFromHash = () =>
  decodeURIComponent(location.hash.replace(/^#\/?/, "").split("?")[0]).replace(/\/+$/, "");
const hashFor = (p) => "#/" + p.split("/").map(encodeURIComponent).join("/");

// "#suche/<Begriff>?r=<Radius km>&o=<Ort-Nr.>" = Suche, sonst Ordnerpfad
function route() {
  const h = location.hash;
  if (h.startsWith("#suche/")) {
    const [q, qs] = h.slice(7).split("?");
    const p = new URLSearchParams(qs || "");
    return runSearch(decodeURIComponent(q), p.get("r"), p.get("o"));
  }
  return openFolder(pathFromHash());
}
window.addEventListener("hashchange", route);
export const searchHash = (q, r, o) =>
  "#suche/" + encodeURIComponent(q) + (r || o ? "?" + new URLSearchParams({ ...(r ? { r } : {}), ...(o ? { o } : {}) }) : "");

// ------------------------------------------------------------------ Ordnerbaum
const tree = {
  async init() {
    const root = await api("tree", { path: "" });
    const cfg = await api("config");
    const ul = el("ul", { role: "group" });
    const rootLi = this.node({ name: cfg.root_name, path: "", has_children: root.dirs.length > 0 }, true);
    ul.append(rootLi);
    $("#tree").replaceChildren(ul);
    this.fill(rootLi, root.dirs);
  },
  node(d, isRoot = false) {
    const li = el("li", { role: "treeitem", "data-path": d.path });
    const twisty = el("span", { class: "twisty" + (d.has_children ? "" : " leaf"),
      onclick: (e) => { e.stopPropagation(); this.toggle(li); } }, svg(ICONS.chevron));
    const row = el("div", { class: "node", tabindex: 0, title: d.path || d.name,
      onclick: () => { location.hash = hashFor(d.path); if (MOBILE.matches) sidebar.close(); },
      onkeydown: (e) => {
        if (e.key === "Enter") row.click();
        if (e.key === "ArrowRight" && !li.classList.contains("loaded-open")) this.toggle(li, true);
        if (e.key === "ArrowLeft") this.toggle(li, false);
      } },
      twisty, el("span", { class: "label" }, isRoot ? d.name : d.name),
      d.count ? el("span", { class: "count" }, String(d.count)) : null);
    li.append(row);
    li._data = d;
    return li;
  },
  fill(li, dirs) {
    li.querySelector(":scope > ul")?.remove();
    const ul = el("ul", { role: "group" }, dirs.map((d) => this.node(d)));
    li.append(ul);
    li.firstChild.classList.add("open");
    li.classList.add("loaded-open");
    // früher aufgeklappte Ordner wiederherstellen
    for (const c of ul.children) if (state.expanded.has(c.dataset.path)) this.toggle(c, true);
  },
  async toggle(li, force) {
    const open = li.classList.contains("loaded-open");
    const want = force ?? !open;
    if (!li._data.has_children && li._data.path !== "") return;
    if (want === open) return;
    if (want) {
      const r = await api("tree", { path: li.dataset.path });
      this.fill(li, r.dirs);
      state.expanded.add(li.dataset.path);
    } else {
      li.querySelector(":scope > ul")?.remove();
      li.firstChild.classList.remove("open");
      li.classList.remove("loaded-open");
      state.expanded.delete(li.dataset.path);
    }
    store.set("expanded", [...state.expanded]);
  },
  async reveal(path) {
    // alle übergeordneten Ordner aufklappen und aktuellen markieren
    const parts = path ? path.split("/") : [];
    let li = $("#tree li[data-path='']");
    for (let i = 0; i < parts.length && li; i++) {
      await this.toggle(li, true);
      const p = parts.slice(0, i + 1).join("/");
      li = [...li.querySelectorAll(":scope > ul > li")].find((c) => c.dataset.path === p);
    }
    document.querySelectorAll("#tree .node.active").forEach((n) => n.classList.remove("active"));
    if (li) {
      li.firstChild.classList.add("active");
      li.firstChild.scrollIntoView({ block: "nearest" });
    }
  },
};

const sidebar = {
  toggle() {
    if (MOBILE.matches) document.body.classList.toggle("sidebar-open");
    else {
      document.body.classList.toggle("sidebar-hidden");
      store.set("sidebarHidden", document.body.classList.contains("sidebar-hidden"));
      requestAnimationFrame(() => setTimeout(renderGallery, 220));
    }
  },
  close() { document.body.classList.remove("sidebar-open"); },
};

// ------------------------------------------------------------------ Ordner öffnen
let loadToken = 0;
async function openFolder(path) {
  const token = ++loadToken;
  let data;
  try {
    data = await api("folder", { path, r: settings.get("folderView") === "all" ? 1 : 0, g: settings.get("guessPlaces") ? 1 : 0 });
  } catch (e) {
    if (token !== loadToken) return;
    $("#gallery").replaceChildren();
    $("#subfolders").replaceChildren();
    $("#folder-head").replaceChildren(el("h1", {}, t("Folder not found")));
    showEmpty(e.message);
    return;
  }
  if (token !== loadToken) return;
  state.folder = data;
  state.filter = { map: null, time: null };
  state.guessPending = { items: !!data.guess_pending, overview: false };
  $("#search").value = "";
  sortItems();
  renderCrumbs(data);
  renderHead(data);
  renderSubfolders(data);
  renderGallery();
  window.scrollTo(0, 0);
  document.title = (data.path ? data.name + " – " : "") + "Lichtkasten";
  tree.reveal(data.path);
  // Übersicht der Unterordner (Ort/Zeitraum) für Karte und Zeitleiste – im Hintergrund
  state.overview = null;
  if (data.dirs.length) loadOverview(data.path, token, true, 0);
  document.dispatchEvent(new CustomEvent("lk:folder", { detail: data }));
  if (data.guess_pending) refreshGuesses(data.path, token, 0);
}

// Übersicht laden; solange Ortsschätzungen ausstehen, einige Male nachladen
function loadOverview(path, token, refit, attempt) {
  api("overview", { path, g: settings.get("guessPlaces") ? 1 : 0 }).then((ov) => {
    if (token !== loadToken) return;
    state.overview = ov;
    if (state.filter.map || state.filter.time) { renderSubfolders(state.folder); renderFilterBar(); }
    if (!refit && (state.filter.map || state.filter.time)) applyFilters("guess");
    document.dispatchEvent(new CustomEvent("lk:overview", { detail: { ov, refit } }));
    state.guessPending.overview = !!ov.guess_pending;
    renderFilterBar();
    // Ortsschätzung läuft im Hintergrund (1 Anfrage/s): bis zu 5 Minuten nachladen
    if (ov.guess_pending && attempt < 60) setTimeout(() => loadOverview(path, token, false, attempt + 1), 5000);
  }).catch(() => {});
}

// Ortsschätzungen der Fotos nachladen (Nominatim arbeitet im Hintergrund)
function refreshGuesses(path, token, attempt) {
  if (attempt >= 60) return;
  setTimeout(async () => {
    if (token !== loadToken) return;
    let d;
    try { d = await api("folder", { path, r: state.folder?.recursive ? 1 : 0, g: 1 }); } catch { return; }
    if (token !== loadToken) return;
    const byPath = new Map(d.items.map((i) => [i.path, i]));
    let changed = false;
    for (const it of state.allItems) {
      const g = byPath.get(it.path)?.gps_guess;
      if (g && !it.gps_guess) { it.gps_guess = g; changed = true; }
    }
    state.guessPending.items = !!d.guess_pending;
    if (changed) {
      document.dispatchEvent(new CustomEvent("lk:guesses"));
      applyFilters("guess");   // neue Orte -> Galerie/Zeitleiste neu filtern (ohne neu einzupassen)
    } else renderFilterBar();
    if (d.guess_pending) refreshGuesses(path, token, attempt + 1);
  }, 5000);
}

const collator = new Intl.Collator("de", { numeric: true, sensitivity: "base" });
function sortItems() {
  const items = [...(state.folder?.items || [])];
  const [key, dir] = state.sort.split("-");
  const sign = dir === "desc" ? -1 : 1;
  const byName = (a, b) => collator.compare(a.name, b.name);
  const cmp = {
    taken: (a, b) => (timeOf(a) || 0) - (timeOf(b) || 0) || byName(a, b),
    mtime: (a, b) => a.mtime - b.mtime || byName(a, b),
    name: byName,
  }[key];
  items.sort((a, b) => sign * cmp(a, b));
  state.allItems = items;
  state.items = filtered(items);
  $("#sort").value = state.sort;
  renderFilterBar();
}

// ------------------------------------------------------------------ Filter (Karte / Zeitleiste)
export const position = (it) => it.gps || (settings.get("guessPlaces") ? it.gps_guess : null) || null;
const inMap = (p, m) => p && p.lat >= m.s && p.lat <= m.n && p.lon >= m.w && p.lon <= m.e;
const inTime = (t, r) => Number.isFinite(t) && t >= r[0] && t <= r[1];
// Zeitbasis (Einstellung "timeSource"): Aufnahmezeit aus den Metadaten oder Dateidatum
export const timeOf = (it) => settings.get("timeSource") === "mtime" ? it.mtime * 1000 : Date.parse(it.taken);
export function folderRange(d) {
  if (settings.get("timeSource") === "mtime") return [d.mstart, d.mend ?? d.mstart];
  return [Date.parse(d.start), Date.parse(d.end || d.start)];
}
function filtered(items) {
  const { map, time } = state.filter;
  if (!map && !time) return items;
  return items.filter((it) => (!map || inMap(position(it), map)) && (!time || inTime(timeOf(it), time)));
}
// Gekoppelte Ansichten: Karte zeigt nur den Zeitraum der Zeitleiste, Zeitleiste nur den
// Kartenausschnitt (Einstellung "syncFilter")
const linked = () => settings.get("syncFilter");
export function mapItems() {
  const t = state.filter.time;
  return linked() && t ? state.allItems.filter((it) => inTime(timeOf(it), t)) : state.allItems;
}
export function timelineItems() {
  const m = state.filter.map;
  return linked() && m ? state.allItems.filter((it) => inMap(position(it), m)) : state.allItems;
}
// Ordner (Übersicht) für Karte bzw. Zeitleiste
export function folderInTime(d) {
  const t = state.filter.time;
  if (!linked() || !t) return true;
  const [a, b] = folderRange(d);
  return Number.isFinite(a) && a <= t[1] && b >= t[0];
}
export function folderInMap(d) {
  const m = state.filter.map;
  if (!linked() || !m) return true;
  const g = d.lat != null ? d : (settings.get("guessPlaces") ? d.guess : null);
  return !!g && inMap(g, m);   // Ort unbekannt = nicht auf der Karte = ausblenden (wie bei Fotos)
}
let filterTimer = 0;
const changedFilters = new Set();
function applyFilters(changed) {
  if (changed) changedFilters.add(changed);
  clearTimeout(filterTimer);
  filterTimer = setTimeout(() => {
    const before = state.items.length;
    state.items = filtered(state.allItems);
    renderFilterBar();
    if (state.folder) renderSubfolders(state.folder);
    if (before !== state.items.length || state.items.length) renderGallery();
    const ch = [...changedFilters];
    changedFilters.clear();
    document.dispatchEvent(new CustomEvent("lk:filters", { detail: { changed: ch } }));
  }, 150);
}
const sameBox = (a, b) => (!a && !b) || (a && b && a.s === b.s && a.n === b.n && a.w === b.w && a.e === b.e);
const sameRange = (a, b) => (!a && !b) || (a && b && a[0] === b[0] && a[1] === b[1]);
export function setMapFilter(b) { if (sameBox(state.filter.map, b)) return; state.filter.map = b; applyFilters("map"); }
export function setTimeFilter(r) { if (sameRange(state.filter.time, r)) return; state.filter.time = r; applyFilters("time"); }
function renderFilterBar() {
  const bar = $("#filterbar");
  const { map, time } = state.filter;
  if (!map && !time) { bar.hidden = true; return; }
  const pending = settings.get("guessPlaces") && (state.guessPending.items || state.guessPending.overview);
  const what = map && time ? t("map area and timeline period") : map ? t("map area") : t("timeline period");
  bar.hidden = false;
  const nd = state.folder && !state.folder.recursive ? state.folder.dirs.length : 0;
  const dirs = nd ? " " + t("and {a} of {b} folders", { a: visibleDirs(state.folder).length, b: nd }) : "";
  bar.replaceChildren(
    el("span", {}, (state.allItems.length ? t("{a} of {b} items", { a: state.items.length, b: state.allItems.length }) + dirs
      : t("{a} of {b} folders", { a: visibleDirs(state.folder).length, b: nd })) + " · " + t("filtered by {what}", { what })
      + (pending ? " · " + t("places from folder names are still being determined …") : "")),
    el("button", { class: "fb-off", onclick: () => {
      settings.set("syncFilter", false);
    } }, t("Clear filter")));
}

function renderCrumbs(data) {
  const nav = $("#crumbs");
  nav.replaceChildren();
  data.breadcrumbs.forEach((c, i) => {
    if (i) nav.append(el("span", { class: "sep" }, "›"));
    nav.append(el("a", { href: hashFor(c.path) }, c.name));
  });
}

const fmtDay = new Intl.DateTimeFormat(loc(), { weekday: "short", day: "numeric", month: "long", year: "numeric" });
const fmtShort = new Intl.DateTimeFormat(loc(), { day: "numeric", month: "short", year: "numeric" });
const pad2 = (n) => String(n).padStart(2, "0");
const dayOf = (it) => {
  if (settings.get("timeSource") === "mtime") {
    const d = new Date(it.mtime * 1000);
    return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
  }
  return (it.taken || "").slice(0, 10);
};
const dateOfDay = (d) => { const [y, m, dd] = d.split("-").map(Number); return new Date(y, m - 1, dd); };

function renderHead(data) {
  const n = data.items.length;
  const days = data.items.map(dayOf).filter(Boolean).sort();
  const counts = {};
  for (const it of data.items) counts[it.kind] = (counts[it.kind] || 0) + 1;
  const parts = [];
  if (n || !data.dirs.length) parts.push(tn(n, "{n} item", "{n} items"));
  if (data.dirs.length) parts.push(tn(data.dirs.length, "{n} folder", "{n} folders"));
  if (days.length) {
    const a = fmtShort.format(dateOfDay(days[0])), b = fmtShort.format(dateOfDay(days.at(-1)));
    parts.push(a === b ? a : `${a} – ${b}`);
  }
  const extra = [["motion", "{n} motion", "{n} motion"], ["pano", "{n} panorama", "{n} panoramas"], ["video", "{n} video", "{n} videos"]]
    .filter(([k]) => counts[k]).map(([k, one, other]) => tn(counts[k], one, other));
  if (extra.length) parts.push(extra.join(", "));
  const nt = (data.tracks || []).length;
  if (nt) parts.push(tn(nt, "{n} GPX track", "{n} GPX tracks"));
  if (data.truncated) parts.push(t("only the first 3000 shown"));
  const head = [el("h1", {}, data.name), el("p", { class: "meta" }, parts.join(" · "))];
  if (data.dirs.length) {
    const mode = settings.get("folderView");
    const seg = (val, label) => el("button", { class: "seg" + (mode === val ? " on" : ""), "aria-pressed": String(mode === val),
      onclick: () => { if (settings.get("folderView") !== val) { settings.set("folderView", val); openFolder(data.path); } } }, label);
    head.push(el("div", { class: "segmented", role: "group", "aria-label": t("View") },
      seg("folders", t("Folders")), seg("all", t("All photos (by subfolder)"))));
  }
  $("#folder-head").replaceChildren(...head);
}

// Unterordner, die zum Kartenausschnitt/Zeitraum passen (Ort/Zeit aus der Übersicht;
// Ordner ohne bekannte Angaben bleiben sichtbar)
function visibleDirs(data) {
  const { map, time } = state.filter;
  if (!map && !time) return data.dirs;
  const ov = state.overview && state.overview.path === data.path ? state.overview : null;
  if (!ov) return data.dirs;
  const info = new Map(ov.dirs.map((d) => [d.path, d]));
  return data.dirs.filter((d) => {
    const o = info.get(d.path);
    if (!o) return true;
    if (map && !folderInMap(o)) return false;
    if (time && Number.isFinite(folderRange(o)[0]) && !folderInTime(o)) return false;
    return true;
  });
}

function renderSubfolders(data) {
  if (data.recursive) return $("#subfolders").replaceChildren();
  $("#subfolders").replaceChildren(...visibleDirs(data).map((d) =>
    el("a", { class: "folder-card", href: hashFor(d.path) }, svg(ICONS.folder),
      el("div", { style: "min-width:0" }, el("div", { class: "name" }, d.name),
        el("div", { class: "n" }, d.sub ?? (d.count ? tn(d.count, "{n} item", "{n} items") : t("Folder")))))));
}

function showEmpty(text) {
  const p = $("#empty");
  p.textContent = text || "";
  p.hidden = !text;
}

// ------------------------------------------------------------------ Galerie
function groups() {
  if (state.folder?.recursive) {
    // nach Unterordner gruppieren; Reihenfolge der Gruppen nach erstem Element
    const map = new Map();
    for (const it of state.items) {
      if (!map.has(it.folder)) map.set(it.folder, []);
      map.get(it.folder).push(it);
    }
    const base = state.folder.path ? state.folder.path + "/" : "";
    return [...map].map(([folder, items]) => ({
      title: folder === state.folder.path ? t("In this folder") : folder.slice(base.length) || folder,
      link: folder === state.folder.path ? null : folder, items,
    }));
  }
  // Tagesüberschriften nur bei Sortierung nach Aufnahmedatum
  if (!state.sort.startsWith("taken")) return [{ title: null, items: state.items }];
  const out = [];
  for (const it of state.items) {
    const d = dayOf(it);
    if (!out.length || out.at(-1).day !== d) out.push({ day: d, title: d ? fmtDay.format(dateOfDay(d)) : t("No date"), items: [] });
    out.at(-1).items.push(it);
  }
  return out;
}

let lastWidth = 0;
function renderGallery() {
  const gal = $("#gallery");
  const width = Math.floor(gal.clientWidth);
  lastWidth = width;
  if (!state.folder) return;
  if (!state.items.length) {
    gal.replaceChildren();
    showEmpty(state.allItems.length ? t("No photos in the selected map area or period.")
      : state.folder.dirs.length ? "" : t("This folder contains no photos."));
    return;
  }
  showEmpty("");
  const gap = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--gap")) || 4;
  const frag = document.createDocumentFragment();
  for (const g of groups()) {
    const sec = el("section", { class: "day" + (g.link !== undefined ? " group" : "") });
    if (g.title) {
      if (g.link) {
        const days = g.items.map(dayOf).filter(Boolean).sort();
        const range = days.length ? (days[0] === days.at(-1) ? fmtShort.format(dateOfDay(days[0]))
          : `${fmtShort.format(dateOfDay(days[0]))} – ${fmtShort.format(dateOfDay(days.at(-1)))}`) : "";
        sec.append(el("h2", {}, el("a", { href: hashFor(g.link), class: "group-link" }, svg(ICONS.folder), g.title),
          el("small", {}, ` ${g.items.length} · ${range}`)));
      } else sec.append(el("h2", {}, g.title));
    }
    const rows = justify(g.items.map(aspect), width, state.rowHeight, gap);
    let i = 0;
    for (const r of rows) {
      const row = el("div", { class: "row", style: `height:${r.height}px` });
      for (const w of r.widths) row.append(tile(g.items[i++], w, r.height));
      sec.append(row);
    }
    frag.append(sec);
  }
  gal.replaceChildren(frag);
}

function aspect(it) {
  const a = it.width && it.height ? it.width / it.height : 1.5;
  return Math.min(Math.max(a, 0.5), 4);  // sehr breite Panoramen begrenzen
}

function tile(it, w, h) {
  const idx = state.items.indexOf(it);
  const img = el("img", { alt: it.name, loading: "lazy", decoding: "async", draggable: "false",
    src: imageUrl(it), onload: (e) => e.target.classList.add("loaded") });
  const b = el("button", { class: "tile", style: `width:${w}px;height:${h}px`, title: it.name,
    "data-index": idx, "data-path": it.path, onclick: () => openViewer(idx),
    onmouseenter: () => document.dispatchEvent(new CustomEvent("lk:hover", { detail: it.path })),
    onmouseleave: () => document.dispatchEvent(new CustomEvent("lk:hover", { detail: null })) }, img);
  const badge = badgeFor(it);
  if (badge) b.append(badge);
  if (it.kind === "motion" || it.motion) {
    b.addEventListener("mouseenter", () => hoverPlay(b, it));
    b.addEventListener("mouseleave", () => hoverStop(b));
  }
  return b;
}

function badgeFor(it) {
  if (it.kind === "pano") {
    const full = it.pano?.full, est = it.pano?.estimated ? "≈" : "";
    const title = full ? t("360° panorama") : t("Panorama {deg}°", { deg: Math.round(it.pano.hfov) });
    return el("span", { class: "badge", title: est ? title + " (" + t("estimated") + ")" : title },
      svg(full ? ICONS.sphere : ICONS.pano), est + (full ? "360°" : `${Math.round(it.pano.hfov)}°`));
  }
  if (it.kind === "wide") return el("span", { class: "badge", title: t("Wide image") }, svg(ICONS.pano));
  if (it.kind === "motion") return el("span", { class: "badge", title: t("Motion Photo") }, svg(ICONS.motion));
  if (it.kind === "video") return el("span", { class: "badge", title: t("Video") }, svg(ICONS.play));
  if (it.series) return el("span", { class: "badge", title: t("Series shot (MC)") }, svg(ICONS.series));
  return null;
}

// Motion Photo beim Überfahren mit der Maus abspielen
function hoverPlay(tileEl, it) {
  if (matchMedia("(hover: none)").matches || settings.get("dataSaver")) return;
  tileEl._hoverTimer = setTimeout(() => {
    const v = el("video", { muted: true, playsinline: true, loop: true, preload: "auto" });
    v.muted = true;
    v.src = videoUrl(it, true);
    v.style.opacity = "0";
    v.addEventListener("playing", () => { v.style.opacity = "1"; }, { once: true });
    tileEl.append(v);
    v.play().catch(() => v.remove());
  }, 250);
}
function hoverStop(tileEl) {
  clearTimeout(tileEl._hoverTimer);
  tileEl.querySelectorAll("video").forEach((v) => { v.pause(); v.removeAttribute("src"); v.load(); v.remove(); });
}

// Vollbildansicht folgt in Phase 3 – vorerst große Vorschau im neuen Tab
function openViewer(index) {
  const it = state.items[index];
  if (window.lkViewer) return window.lkViewer.open(state.items, index);
  window.open(it.kind === "video" ? videoUrl(it) : imageUrl(it, "preview"), "_blank");
}

// ------------------------------------------------------------------ Bedienung
function setRowHeight(h) {
  state.rowHeight = Math.max(100, Math.min(420, Math.round(h)));
  $("#zoom").value = state.rowHeight;
  store.set("rowHeight", state.rowHeight);
  renderGallery();
}

function init() {
  if (store.get("sidebarHidden", false) && !MOBILE.matches) document.body.classList.add("sidebar-hidden");
  $("#zoom").value = state.rowHeight;
  $("#zoom").addEventListener("input", (e) => setRowHeight(+e.target.value));
  $("#btn-menu").addEventListener("click", () => sidebar.toggle());
  $("#scrim").addEventListener("click", () => sidebar.close());
  $("#sort").addEventListener("change", (e) => {
    state.sort = e.target.value;
    store.set("sort", state.sort);
    sortItems();
    renderGallery();
  });
  // Strg + Mausrad = Bildgröße
  window.addEventListener("wheel", (e) => {
    if (!e.ctrlKey || e.target.closest(".sidebar")) return;
    e.preventDefault();
    setRowHeight(state.rowHeight * (e.deltaY < 0 ? 1.1 : 1 / 1.1));
  }, { passive: false });
  window.addEventListener("keydown", (e) => {
    if (e.target.matches("input, textarea") || e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.key === "m" || e.key === "M") sidebar.toggle();
    if (e.key === "+") setRowHeight(state.rowHeight * 1.15);
    if (e.key === "-") setRowHeight(state.rowHeight / 1.15);
    if (e.key === "Backspace" && state.folder?.path) {
      const p = state.folder.path.split("/").slice(0, -1).join("/");
      location.hash = hashFor(p);
    }
  });
  initSettings();
  $("#btn-map").addEventListener("click", () => toggleMap());
  $("#btn-timeline").addEventListener("click", () => toggleTimeline());
  window.addEventListener("keydown", (e) => {
    if ((e.key === "z" || e.key === "Z") && !e.target.matches("input, textarea, select") && !document.body.classList.contains("viewer-open")) toggleTimeline();
  });
  if (store.get("timelineOpen", false)) toggleTimeline(true);
  window.addEventListener("keydown", (e) => {
    if ((e.key === "k" || e.key === "K") && !e.target.matches("input, textarea, select") && !document.body.classList.contains("viewer-open")) toggleMap();
  });
  if (store.get("mapOpen", false)) toggleMap(true);
  new ResizeObserver(() => {
    if (Math.abs($("#gallery").clientWidth - lastWidth) > 1) renderGallery();
  }).observe($("#gallery"));

  fillIcons();
  applyI18n();
  initSearch();
  // Größen von Seitenleiste, Karte und Zeitleiste per Ziehen
  let raf = 0;
  initResizers({
    sidebar: $("#sidebar"), mapview: $("#mapview"), timeline: $("#timeline"),
    onResize: (done) => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        mapMod?.folderMap.map?.invalidateSize();
        if (done) renderGallery();
      });
    },
  });
  tree.init().then(route);
}

// ------------------------------------------------------------------ Einstellungen
function initSettings() {
  const btn = $("#btn-settings"), menu = $("#settings");
  const close = () => { menu.hidden = true; btn.setAttribute("aria-expanded", "false"); };
  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    menu.hidden = !menu.hidden;
    btn.setAttribute("aria-expanded", String(!menu.hidden));
  });
  document.addEventListener("click", (e) => { if (!e.target.closest(".menu-wrap")) close(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
  for (const key of ["lang", "dataSaver", "folderCols", "motionMode", "panoGuess", "tilesDirect", "theme", "guessPlaces", "syncFilter", "timeSource"]) {
    const input = $("#set-" + key);
    const val = settings.get(key);
    if (input.type === "checkbox") input.checked = !!val; else input.value = String(val);
    input.addEventListener("change", () => settings.set(key, input.type === "checkbox" ? input.checked : input.value));
  }
  applyFolderCols();
  document.addEventListener("lk:settings", (e) => {
    if (e.detail.key === "folderCols") applyFolderCols();
    if (e.detail.key === "dataSaver") renderGallery();
    if (["tilesDirect", "lang", "panoGuess"].includes(e.detail.key)) location.reload();
    if (e.detail.key === "theme") applyTheme();
    if (e.detail.key === "guessPlaces" || e.detail.key === "timeSource") route();
    if (e.detail.key === "syncFilter") document.dispatchEvent(new CustomEvent("lk:filters", { detail: { changed: ["map", "time"] } }));
  });
}
function applyTheme() {
  const t = settings.get("theme");
  if (t === "light" || t === "dark") document.documentElement.dataset.theme = t;
  else delete document.documentElement.dataset.theme;
}
function applyFolderCols() {
  const c = settings.get("folderCols");
  const el = $("#subfolders");
  el.style.gridTemplateColumns = c === "auto" ? "" : `repeat(${c}, minmax(0, 1fr))`;
}

// ------------------------------------------------------------------ Karte
// Leaflet ist eine externe Abhängigkeit (nicht im Projekt enthalten). Der Server liefert
// sie unter /vendor/… aus, wenn sie installiert ist (siehe README, Abschnitt „Karte“).
let leafletP = null;
export function ensureLeaflet() {
  leafletP ??= (async () => {
    const cfg = await api("config");
    if (!cfg.vendor?.leaflet) return false;
    const css = (href) => document.head.append(Object.assign(document.createElement("link"), { rel: "stylesheet", href }));
    const js = (src) => new Promise((ok, fail) => document.head.append(Object.assign(document.createElement("script"), { src, onload: ok, onerror: fail })));
    css("/vendor/leaflet.css");
    await js("/vendor/leaflet.js");
    if (cfg.vendor.markercluster) {
      css("/vendor/MarkerCluster.css");
      try { await js("/vendor/leaflet.markercluster.js"); } catch { /* ohne Gruppierung */ }
    }
    return true;
  })().catch(() => false);
  return leafletP;
}

let mapMod = null;
async function toggleMap(force) {
  const open = force ?? $("#mapview").hidden;
  $("#mapview").hidden = !open;
  document.body.classList.toggle("map-open", open);
  $("#btn-map").setAttribute("aria-pressed", String(open));
  store.set("mapOpen", open);
  if (open && !(await ensureLeaflet())) {
    $("#mapview").replaceChildren(el("div", { class: "map-missing" },
      el("h2", {}, t("Map not available")),
      el("p", {}, t("The map needs the Leaflet library, which is not part of Lichtkasten and must be installed separately – e.g. on Debian/Ubuntu with “sudo apt install libjs-leaflet libjs-leaflet.markercluster” or via npm.")),
      el("p", {}, t("Details are in the README, section “Map (Leaflet)”. Restart Lichtkasten afterwards."))));
    return;
  }
  if (open) {
    mapMod ??= await import("./map.js");
    await mapMod.folderMap.show($("#mapview"), state);
    mapMod.folderMap.updateFilter();
  }
  setTimeout(renderGallery, 50);
}
document.addEventListener("lk:folder", () => {
  if (!$("#mapview").hidden && mapMod) mapMod.folderMap.show($("#mapview"), state);
});
// ------------------------------------------------------------------ Suche
function initSearch() {
  const form = $("#search-form"), input = $("#search");
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const q = input.value.trim();
    if (q) { location.hash = searchHash(q); input.blur(); document.body.classList.remove("search-open"); }
  });
  $("#btn-search").addEventListener("click", () => {
    if (input.value.trim() && (!MOBILE.matches || document.body.classList.contains("search-open"))) return form.requestSubmit();
    document.body.classList.toggle("search-open");
    if (document.body.classList.contains("search-open")) input.focus();
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { input.value = ""; input.blur(); document.body.classList.remove("search-open"); }
  });
  window.addEventListener("keydown", (e) => {
    if (e.key === "/" && !e.target.matches("input, textarea, select") && !document.body.classList.contains("viewer-open")) {
      e.preventDefault();
      document.body.classList.add("search-open");
      input.focus();
    }
  });
}

async function runSearch(q, radius, placeIdx) {
  const token = ++loadToken;
  $("#search").value = q;
  $("#folder-head").replaceChildren(el("h1", {}, t("Search: “{q}”", { q })), el("p", { class: "meta" }, t("Searching …")));
  $("#subfolders").replaceChildren();
  $("#gallery").replaceChildren();
  showEmpty("");
  let res;
  try {
    res = await api("search", { q, lang: lang(), ...(radius ? { radius } : {}), ...(placeIdx ? { place: placeIdx } : {}) });
  } catch (e) {
    if (token === loadToken) showEmpty(t("Search failed: {msg}", { msg: e.message }));
    return;
  }
  if (token !== loadToken) return;
  const root = state.folder?.breadcrumbs?.[0] || { name: t("Photos"), path: "" };
  const data = {
    path: null, name: t("Search: “{q}”", { q }), breadcrumbs: [root], items: res.items, tracks: [], search: res,
    dirs: res.folders.map((f) => ({ ...f, sub: f.path.includes("/") ? f.path.slice(0, f.path.lastIndexOf("/")) : t("Folder") })),
  };
  state.folder = data;
  state.overview = null;
  state.filter = { map: null, time: null };
  sortItems();
  const nav = $("#crumbs");
  nav.replaceChildren(el("a", { href: hashFor("") }, root.name), el("span", { class: "sep" }, "›"),
    el("a", { href: location.hash }, t("Search: “{q}”", { q })));
  renderSearchHead(res, q, radius, placeIdx);
  renderSubfolders(data);
  renderGallery();
  if (!res.items.length) showEmpty(res.folders.length ? "" : t("Nothing found."));
  window.scrollTo(0, 0);
  document.title = t("Search: “{q}”", { q }) + " – Lichtkasten";
  document.querySelectorAll("#tree .node.active").forEach((n) => n.classList.remove("active"));
  document.dispatchEvent(new CustomEvent("lk:folder", { detail: data }));
}

function renderSearchHead(res, q, radius, placeIdx) {
  const near = res.items.filter((i) => i.match?.reason === "radius").length;
  const named = res.items.length - near;
  const parts = [tn(res.total, "{n} result", "{n} results") + (res.limited ? " " + t("(first {n} shown)", { n: res.items.length }) : "")];
  if (res.place) parts.push(t("{n} within {km} km", { n: near, km: num(res.place.radius_km) }));
  if (named) parts.push(t("{n} by file/place names", { n: named }));
  if (res.folders.length) parts.push(tn(res.folders.length, "{n} folder", "{n} folders"));
  const rows = [el("h1", {}, t("Search: “{q}”", { q })), el("p", { class: "meta" }, parts.join(" · "))];
  if (res.places.length) {
    const sel = el("select", { "aria-label": t("Place"), onchange: (e) => { location.hash = searchHash(q, radius, e.target.value); } },
      res.places.map((p, i) => el("option", { value: i, selected: String(i) === String(placeIdx || 0) }, p.name)));
    const r = el("select", { "aria-label": t("Radius"), onchange: (e) => { location.hash = searchHash(q, e.target.value, placeIdx); } },
      el("option", { value: "" }, t("automatic ({km} km)", { km: num(res.places[placeIdx || 0]?.radius_km ?? 0) })),
      [0.5, 1, 2, 5, 10, 20, 50, 100].map((km) => el("option", { value: km, selected: String(km) === String(radius) }, `${num(km)} km`)));
    rows.push(el("div", { class: "search-opts" },
      el("label", {}, el("span", {}, t("Place")), sel), el("label", {}, el("span", {}, t("Radius")), r)));
  }
  const notes = [];
  if (res.note) notes.push(cap(tErr(res.note)) + " – " + t("only file and folder names were searched."));
  if (res.index.running) notes.push(t("The photo index is still being built ({n} folders read) – results may be incomplete.", { n: res.index.dirs_done }));
  if (notes.length) rows.push(el("p", { class: "search-note" }, notes.join(" ")));
  $("#folder-head").replaceChildren(...rows);
}

// ------------------------------------------------------------------ Zeitleiste
let tlMod = null;
async function toggleTimeline(force) {
  const box = $("#timeline");
  const open = force ?? box.hidden;
  box.hidden = !open;
  document.body.classList.toggle("timeline-open", open);
  $("#btn-timeline").setAttribute("aria-pressed", String(open));
  store.set("timelineOpen", open);
  if (open) {
    if (!tlMod) {
      tlMod = await import("./timeline.js");
      tlMod.timeline.init(box);
    }
    tlMod.timeline.load(true);
  }
  if (mapMod?.folderMap.map) setTimeout(() => mapMod.folderMap.map.invalidateSize(), 50);
}

export function openViewerAt(index) { openViewer(index); }
// Foto über den Pfad öffnen (z. B. aus Karte/Zeitleiste – auch wenn gerade herausgefiltert)
export function openViewerPath(path) {
  let i = state.items.findIndex((x) => x.path === path);
  if (i >= 0) return openViewer(i);
  i = state.allItems.findIndex((x) => x.path === path);
  if (i >= 0 && window.lkViewer) window.lkViewer.open(state.allItems, i);
}
export function rerender() { renderGallery(); }
export function navigate(path) { location.hash = hashFor(path); }

export { state };
init();
