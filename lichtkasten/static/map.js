// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
// Karten: Ordnerkarte (alle Fotos mit GPS) und Mini-Karte im Info-Bereich.
// Grundkarte OpenTopoMap, Overlay Wanderwege (Waymarked Trails), Kacheln über den
// Lichtkasten-Server (zwischengespeichert).
/* global L */
import { imageUrl, openViewerPath, api, navigate, position, setMapFilter, mapItems, folderInTime, state as appState } from "./app.js";
import { store, settings } from "./settings.js";
import { t, tn, num, loc } from "./i18n.js";

let cfg = null;
const config = async () => (cfg ??= await (await fetch("/api/config")).json());

// Kartenebenen aus der Server-Liste. Kacheln normalerweise über den Server
// (Cache), auf Wunsch direkt vom Kartenserver (Einstellung "tilesDirect").
function makeLayers(c) {
  const direct = settings.get("tilesDirect");
  const base = {}, overlays = {}, byKey = {};
  for (const [key, l] of Object.entries(c.map_layers)) {
    const url = direct ? l.direct : `/tiles/${key}/{z}/{x}/{y}.png`;
    const layer = L.tileLayer(url, {
      maxNativeZoom: l.max_zoom, maxZoom: 19, attribution: l.attribution,
      subdomains: l.subdomains || "abc", crossOrigin: false,
      ...(l.overlay ? { opacity: 0.85, zIndex: 5 } : {}),
    });
    layer.lkKey = key;
    byKey[key] = layer;
    (l.overlay ? overlays : base)[t(l.name)] = layer;
  }
  const defKey = Object.keys(c.map_layers).find((k) => c.map_layers[k].default) || "osm";
  let baseKey = store.get("mapBaseKey", defKey);
  if (!byKey[baseKey] || c.map_layers[baseKey].overlay) baseKey = defKey;
  return { base, overlays, byKey, baseKey };
}

// gewählte Ebenen auf eine Karte legen und Änderungen merken (gilt für alle Karten)
function applyLayers(map, layers, extraOverlays = {}) {
  layers.byKey[layers.baseKey].addTo(map);
  const on = store.get("mapOverlays", ["hiking"]);
  const overlayLayers = new Set(Object.values(layers.overlays));
  for (const k of on) if (overlayLayers.has(layers.byKey[k])) layers.byKey[k].addTo(map);
  const ctl = L.control.layers(layers.base, { ...layers.overlays, ...extraOverlays }, { position: "topright", collapsed: true }).addTo(map);
  // Touch-Geräte: Antippen des Symbols öffnet/schließt die Auswahl zuverlässig
  const box = ctl.getContainer();
  const toggle = box.querySelector(".leaflet-control-layers-toggle");
  const flip = (e) => {
    e.preventDefault(); e.stopPropagation();
    if (box.classList.contains("leaflet-control-layers-expanded")) ctl.collapse(); else ctl.expand();
  };
  toggle.addEventListener("click", flip);
  toggle.addEventListener("touchend", flip, { passive: false });
  L.DomEvent.disableClickPropagation(box);
  L.DomEvent.disableScrollPropagation(box);
  map.on("click", () => ctl.collapse());
  map.on("baselayerchange", (e) => store.set("mapBaseKey", e.layer.lkKey));
  map.on("overlayadd overlayremove", (e) => {
    if (!e.layer.lkKey) return;
    const cur = new Set(store.get("mapOverlays", ["hiking"]));
    if (e.type === "overlayadd") cur.add(e.layer.lkKey); else cur.delete(e.layer.lkKey);
    store.set("mapOverlays", [...cur]);
  });
}

const hasGps = (it) => it.gps && Number.isFinite(it.gps.lat) && Number.isFinite(it.gps.lon);
const heading = (it) => it.pano?.heading ?? it.gps?.direction ?? null;

// Blickfächer: Kreissegment um "deg" mit Öffnungswinkel "fov", Radius in Metern
function cone(lat, lon, deg, fov, radius) {
  const pts = [[lat, lon]];
  const steps = Math.max(6, Math.round(fov / 6));
  const mLat = 111320, mLon = 111320 * Math.cos(lat * Math.PI / 180);
  for (let i = 0; i <= steps; i++) {
    const a = (deg - fov / 2 + (fov * i) / steps) * Math.PI / 180;
    pts.push([lat + (radius * Math.cos(a)) / mLat, lon + (radius * Math.sin(a)) / mLon]);
  }
  return pts;
}

function photoIcon(it, size = 48) {
  const guessed = !hasGps(it);
  return L.divIcon({
    className: "",
    html: `<div class="photo-marker${guessed ? " guessed" : ""}" style="position:relative;width:${size}px;height:${size}px;background-image:url('${imageUrl(it).replace(/'/g, "%27")}')">${guessed ? '<span class="guess-badge">?</span>' : ""}</div>`,
    iconSize: [size, size], iconAnchor: [size / 2, size / 2],
  });
}

// ------------------------------------------------------------------ Ordnerkarte
export const folderMap = {
  map: null, markers: new Map(), state: null,

  async init(container) {
    const c = await config();
    const map = L.map(container, { zoomControl: true, worldCopyJump: true, attributionControl: false });
    L.control.attribution({ prefix: false }).addTo(map);
    this.layers = makeLayers(c);
    // Leaflet.markercluster ist optional: ohne es eine einfache Ebene ohne Gruppierung
    const clusterGroup = L.markerClusterGroup ? (o) => L.markerClusterGroup(o)
      : () => Object.assign(L.featureGroup(), { getVisibleParent: (mk) => mk });
    this.cluster = clusterGroup({
      showCoverageOnHover: false, maxClusterRadius: 50, spiderfyOnMaxZoom: true,
      iconCreateFunction: (cl) => {
        const first = cl.getAllChildMarkers()[0];
        return L.divIcon({
          className: "",
          html: `<div class="photo-cluster" style="background-image:url('${imageUrl(first.options.item).replace(/'/g, "%27")}')"><span>${cl.getChildCount()}</span></div>`,
          iconSize: [56, 56], iconAnchor: [28, 28],
        });
      },
    }).addTo(map);
    this.cones = L.layerGroup().addTo(map);
    this.route = L.layerGroup();
    if (store.get("mapRoute", false)) this.route.addTo(map);
    this.folders = L.featureGroup();
    if (store.get("mapFolders", true)) this.folders.addTo(map);
    this.tracks = L.featureGroup();
    if (store.get("mapTracks", true)) this.tracks.addTo(map);
    this.searchLayer = L.featureGroup().addTo(map);
    // Schalter-Ebene: Fotos/Ordner ohne GPS am aus dem Ordnernamen geschätzten Ort zeigen
    this.guessLayer = L.layerGroup();
    if (settings.get("guessPlaces")) this.guessLayer.addTo(map);
    map.on("overlayadd overlayremove", (e) => {
      if (e.layer !== this.guessLayer) return;
      const on = e.type === "overlayadd";
      if (settings.get("guessPlaces") !== on) settings.set("guessPlaces", on);
    });
    document.addEventListener("lk:settings", (e) => {
      if (e.detail.key !== "guessPlaces") return;
      if (e.detail.value && !map.hasLayer(this.guessLayer)) this.guessLayer.addTo(map);
      if (!e.detail.value && map.hasLayer(this.guessLayer)) map.removeLayer(this.guessLayer);
    });
    applyLayers(map, this.layers, { [t("Guessed places (no GPS, from folder name)")]: this.guessLayer,
      [t("Subfolders")]: this.folders, [t("GPX tracks")]: this.tracks, [t("Route (capture order)")]: this.route, [t("Viewing directions")]: this.cones });
    L.control.scale({ imperial: false }).addTo(map);
    map.on("overlayadd overlayremove", (e) => {
      if (e.layer === this.route) store.set("mapRoute", e.type === "overlayadd");
      if (e.layer === this.tracks) store.set("mapTracks", e.type === "overlayadd");
      if (e.layer === this.folders) store.set("mapFolders", e.type === "overlayadd");
    });
    map.on("zoomend", () => this.updateCones());
    this.note = L.DomUtil.create("div", "map-note", container);
    this.map = map;

    // Galerie <-> Karte: Hervorheben beim Überfahren
    document.addEventListener("lk:hover", (e) => this.highlight(e.detail));
    document.addEventListener("lk:overview", (e) => { if (this.state) this.drawFolders(e.detail?.refit !== false); });
    document.addEventListener("lk:guesses", () => { if (this.state) this.render(false); });
    // gekoppelt: geänderter Zeitraum -> Karte zeigt nur passende Fotos/Ordner (ohne neu einzupassen)
    document.addEventListener("lk:filters", (e) => {
      if (this.state && e.detail.changed.includes("time")) this.render(false);
    });

    // Schalter: Galerie auf den Kartenausschnitt beschränken
    const Filter = L.Control.extend({
      onAdd: () => {
        const lab = L.DomUtil.create("label", "map-filter");
        lab.title = t("Gallery, map and timeline show only photos/folders within the map area and the timeline period");
        lab.innerHTML = '<input type="checkbox"> ';
        lab.append(t("Filter in sync"));
        this.filterBox = lab.querySelector("input");
        this.filterBox.checked = settings.get("syncFilter");
        this.filterBox.addEventListener("change", () => settings.set("syncFilter", this.filterBox.checked));
        L.DomEvent.disableClickPropagation(lab);
        return lab;
      },
    });
    new Filter({ position: "bottomleft" }).addTo(map);
    map.on("moveend", () => this.updateFilter());
    document.addEventListener("lk:settings", (e) => {
      if (e.detail.key !== "syncFilter") return;
      if (this.filterBox) this.filterBox.checked = e.detail.value;
      this.updateFilter();
    });
  },

  updateFilter() {
    if (!settings.get("syncFilter")) return setMapFilter(null);
    // Karte geschlossen (z. B. am Handy, um die Galerie zu sehen): letzten Ausschnitt behalten
    if (!this.map || document.getElementById("mapview").hidden) return;
    const b = this.map.getBounds();
    setMapFilter({ s: b.getSouth(), n: b.getNorth(), w: b.getWest(), e: b.getEast() });
  },

  async show(container, state) {
    this.state = state;
    this._initP ??= this.init(container);  // nur einmal anlegen, auch bei gleichzeitigen Aufrufen
    await this._initP;
    this.map.invalidateSize();
    this.render();
  },

  render(refit = true) {
    const items = mapItems();
    this.cluster.clearLayers();
    this.cones.clearLayers();
    this.route.clearLayers();
    this.markers.clear();
    const geo = items.filter((it) => position(it));
    for (const it of geo) {
      const p = position(it);
      const title = hasGps(it) ? it.name : `${it.name} – ` + t("location guessed from folder name “{name}”", { name: p.from });
      const m = L.marker([p.lat, p.lon], { icon: photoIcon(it), item: it, title, riseOnHover: true });
      m.on("click", () => openViewerPath(it.path));
      m.on("mouseover", () => document.querySelector(`.tile[data-path="${CSS.escape(it.path)}"]`)?.classList.add("hl"));
      m.on("mouseout", () => document.querySelectorAll(".tile.hl").forEach((t) => t.classList.remove("hl")));
      this.markers.set(it.path, m);
      this.cluster.addLayer(m);
    }
    // Route in Aufnahmereihenfolge
    const byTime = geo.filter(hasGps).sort((a, b) => (Date.parse(a.taken) || 0) - (Date.parse(b.taken) || 0));
    if (byTime.length > 1)
      L.polyline(byTime.map((it) => [it.gps.lat, it.gps.lon]), { color: "#d93025", weight: 3, opacity: 0.8, dashArray: "6 6" }).addTo(this.route);
    this.updateCones();

    const missing = items.length - geo.length;
    const guessed = geo.filter((it) => !hasGps(it)).length;
    const nTracks = (this.state.folder?.tracks || []).length;
    this.note.textContent = !items.length ? "" : !geo.length ? (nTracks ? "" : t("No photos with location in this folder"))
      : [missing && t("{a} of {b} without location", { a: missing, b: items.length }), guessed && tn(guessed, "{n} place guessed (?)", "{n} places guessed (?)")].filter(Boolean).join(" · ");
    this._geo = geo;
    this._trackBounds = null;
    // Suche: Umkreis einzeichnen
    this.searchLayer.clearLayers();
    const place = this.state.folder?.search?.place;
    let circleBounds = null;
    if (place) {
      const c = L.circle([place.lat, place.lon], { radius: place.radius_km * 1000, color: "#1a73e8", weight: 2, fillOpacity: 0.06, interactive: false })
        .addTo(this.searchLayer);
      L.circleMarker([place.lat, place.lon], { radius: 5, color: "#fff", weight: 2, fillColor: "#1a73e8", fillOpacity: 1 })
        .bindTooltip(place.name).addTo(this.searchLayer);
      circleBounds = c.getBounds();
    }
    // Einpassen über alle Fotos mit Ort (nicht nur die zeitlich passenden)
    if (refit) this.fit(this.state.allItems.filter((it) => position(it)), circleBounds);
    // Ordner ebenfalls einpassen (wichtig im Hauptordner, der oft nur Unterordner enthält)
    this.drawFolders(refit);
    if (refit) this.loadTracks(geo);
  },

  // ---------------------------------------------------------------- Unterordner
  drawFolders(refit) {
    this.folders.clearLayers();
    const ov = this.state.overview;
    const folder = this.state.folder;
    if (folder?.search) return;
    if (!ov || !folder || ov.path !== folder.path) {
      if (folder?.dirs.length && !this.state.allItems.some(position)) this.note.textContent = t("Analysing folders …");
      return;
    }
    let bounds = null, placed = 0;
    for (const d of ov.dirs) {
      const g = d.lat == null ? (settings.get("guessPlaces") ? d.guess : null) : null;
      if (d.lat == null && !g) continue;
      const lat = d.lat ?? g.lat, lon = d.lon ?? g.lon;
      // Einpassen immer über ALLE Ordner – sonst sperrt sich Karte <-> Zeitleiste gegenseitig ein
      const b = d.bounds ? L.latLngBounds(d.bounds) : L.latLngBounds([[lat, lon], [lat, lon]]);
      bounds = bounds ? bounds.extend(b) : b;
      if (!folderInTime(d)) continue;   // gezeichnet werden nur passende
      placed++;
      const thumb = d.thumb ? `/api/image?${new URLSearchParams({ path: d.thumb, v: "thumb" })}` : "";
      const icon = L.divIcon({
        className: "",
        html: `<div class="folder-marker"><div class="fm-img${g ? " guessed" : ""}" style="background-image:url('${thumb.replace(/'/g, "%27")}')">${g ? '<span class="guess-badge">?</span>' : ""}</div>` +
              `<div class="fm-label">${esc(d.name)}</div></div>`,
        iconSize: [64, 64], iconAnchor: [32, 32],
      });
      const m = L.marker([lat, lon], { icon, riseOnHover: true, zIndexOffset: 1000,
        title: `${d.name} – ` + tn(d.count, "{n} item", "{n} items") + (g ? " – " + t("location guessed from folder name “{name}”", { name: g.name }) : "") });
      m.on("click", () => navigate(d.path));
      m.addTo(this.folders);
    }
    const items = mapItems();
    if (!items.length) {
      const missing = ov.dirs.length - placed;
      this.note.textContent = !placed ? t("No locations in the subfolders")
        : missing ? t("{a} of {b} folders without location", { a: missing, b: ov.dirs.length }) : "";
    }
    if (refit && bounds && this.map.hasLayer(this.folders)) {
      let b = bounds;
      const all = this.state.allItems.filter((it) => position(it));
      if (all.length) b = b.extend(L.latLngBounds(all.map((it) => [position(it).lat, position(it).lon])));
      this.map.fitBounds(b, { padding: [50, 50], maxZoom: 15 });
    }
  },

  fit(geo, trackBounds) {
    let b = geo.length ? L.latLngBounds(geo.map((it) => [position(it).lat, position(it).lon])) : null;
    if (trackBounds) b = b ? b.extend(trackBounds) : trackBounds;
    if (b) this.map.fitBounds(b, { padding: [40, 40], maxZoom: 16 });
    else if (!this._viewSet) this.map.setView([47.5, 11], 5);
    this._viewSet = true;
  },

  // ---------------------------------------------------------------- GPX-Tracks
  async loadTracks(geo) {
    const token = (this._trackToken = (this._trackToken || 0) + 1);
    this.tracks.clearLayers();
    const list = this.state.folder?.tracks || [];
    if (!list.length) return;
    const results = await fetchTracks(list);
    if (token !== this._trackToken) return;
    const failed = results.filter((r) => r.error).length;
    const photoTimes = this.state.allItems.map((it) => Date.parse(it.taken)).filter(Number.isFinite);
    const bounds = drawTracks(this.tracks, results, photoTimes);
    if (on(this.map, this.tracks) && bounds) this.fit(geo, bounds);
    if (failed) this.note.textContent = tn(failed, "{n} GPX file not readable", "{n} GPX files not readable");
  },

  updateCones() {
    if (!this.map || !this.state) return;
    this.cones.clearLayers();
    const z = this.map.getZoom();
    if (!Number.isFinite(z) || z < 13) return;
    const radius = 40 * Math.pow(2, 17 - z);  // auf dem Bildschirm etwa gleich groß
    for (const it of mapItems().filter(hasGps)) {
      const h = heading(it);
      if (h == null) continue;
      const fov = it.pano?.hfov ?? 60;
      L.polygon(cone(it.gps.lat, it.gps.lon, h, Math.min(fov, 359), radius),
        { color: "#1a73e8", weight: 1, fillOpacity: 0.18, interactive: false }).addTo(this.cones);
    }
  },

  highlight(path) {
    document.querySelectorAll(".photo-marker.hl").forEach((e) => e.classList.remove("hl"));
    if (!path || !this.markers.size) return;
    const m = this.markers.get(path);
    const vis = m && this.cluster.getVisibleParent(m);
    if (vis === m) m.getElement()?.querySelector(".photo-marker")?.classList.add("hl");
  },
};

function on(map, layer) { return map.hasLayer(layer); }
function esc(x) { return String(x).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

// ------------------------------------------------------------------ GPX gemeinsam
const trackCache = new Map();  // Pfad -> Promise (einmal laden, in beiden Karten nutzen)
function fetchTracks(list) {
  return Promise.all(list.map((t) => {
    const key = t.path;
    if (!trackCache.has(key))
      trackCache.set(key, api("gpx", { path: t.path }).then((d) => ({ ...d, file: t }))
        .catch((e) => { trackCache.delete(key); return { error: e.message, file: t }; }));
    return trackCache.get(key);
  }));
}

// Zeichnet Tracks; passende (Zeit ±1 h zu "times") farbig, andere grau gestrichelt.
// Liefert die Grenzen der hervorgehobenen Tracks.
function drawTracks(group, results, times) {
  group.clearLayers();
  const ok = results.filter((r) => !r.error);
  const hour = 3600e3;
  const matches = (r) => r.start && times.some((t) => t >= Date.parse(r.start) - hour && t <= Date.parse(r.end) + hour);
  const active = ok.filter(matches);
  const strong = new Set(active.length ? active : ok);
  const colors = ["#e8710a", "#1a73e8", "#9334e6", "#188038", "#d01884", "#b06000", "#12b5cb"];
  let ci = 0, bounds = null;
  for (const r of [...ok].sort((a, b) => strong.has(a) - strong.has(b))) {
    const hl = strong.has(r);
    const style = hl ? { color: colors[ci++ % colors.length], weight: 4, opacity: 0.9 }
      : { color: "#5f6368", weight: 3, opacity: 0.55, dashArray: "4 6" };
    const line = L.polyline(r.lines, { ...style, interactive: true });
    line.bindPopup(trackPopup(r), { maxWidth: 280 });
    line.on("mouseover", () => line.setStyle({ weight: style.weight + 3 }));
    line.on("mouseout", () => line.setStyle({ weight: style.weight }));
    line.addTo(group);
    if (hl) {
      const lb = L.latLngBounds(r.bounds);
      bounds = bounds ? bounds.extend(lb) : lb;
    }
  }
  return bounds;
}

const fmtDay = new Intl.DateTimeFormat(loc(), { weekday: "short", day: "numeric", month: "short", year: "numeric" });
function trackPopup(r) {
  const esc = (x) => String(x).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const km = num(r.distance_m / 1000);
  const rows = [`<b>${esc(r.name)}</b>`];
  if (r.start) {
    const s = new Date(r.start), e = new Date(r.end);
    const mins = Math.round((e - s) / 60000);
    rows.push(fmtDay.format(s) + (mins > 0 ? ` · ${Math.floor(mins / 60)}:${String(mins % 60).padStart(2, "0")} h` : ""));
  }
  rows.push(`${km} km · ↑ ${r.ascent_m} m · ↓ ${r.descent_m} m`);
  rows.push(`<small style="color:#5f6368">${esc(r.file.path)}</small>`);
  return rows.join("<br>");
}

// ------------------------------------------------------------------ Mini-Karte (Info-Bereich)
export async function miniMap(container, it) {
  const c = await config();
  const layers = makeLayers(c);
  const map = L.map(container, { zoomControl: true, attributionControl: false, scrollWheelZoom: "center" })
    .setView([it.gps.lat, it.gps.lon], 15);
  L.control.attribution({ prefix: false }).addTo(map);
  const list = appState.folder?.tracks || [];
  const tracks = L.featureGroup();
  applyLayers(map, layers, list.length ? { [t("GPX tracks")]: tracks } : {});
  if (list.length) {
    if (store.get("mapTracks", true)) tracks.addTo(map);
    map.on("overlayadd overlayremove", (e) => {
      if (e.layer === tracks) store.set("mapTracks", e.type === "overlayadd");
    });
    fetchTracks(list).then((results) => {
      if (!map._loaded) return;
      const t = Date.parse(it.taken);
      drawTracks(tracks, results, Number.isFinite(t) ? [t] : []);
      tracks.bringToBack();
    });
  }
  const h = heading(it);
  if (h != null)
    L.polygon(cone(it.gps.lat, it.gps.lon, h, Math.min(it.pano?.hfov ?? 60, 359), 120),
      { color: "#1a73e8", weight: 1, fillOpacity: 0.2, interactive: false }).addTo(map);
  L.circleMarker([it.gps.lat, it.gps.lon], { radius: 7, color: "#fff", weight: 2, fillColor: "#1a73e8", fillOpacity: 1 }).addTo(map);
  setTimeout(() => { map.invalidateSize(); map.setView([it.gps.lat, it.gps.lon], map.getZoom(), { animate: false }); }, 250);
  return map;
}
