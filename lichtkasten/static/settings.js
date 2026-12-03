// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
// Einstellungen pro Gerät/Browser (localStorage)
const DEFAULTS = {
  lang: "en",               // en | de | es
  dataSaver: false,        // Datensparmodus (Mobilfunk/VPN)
  folderCols: "auto",      // auto | 1 | 2 | 3 | 4
  motionMode: "once",      // off | once | loop
  tilesDirect: false,      // Kartenkacheln direkt vom Kartenserver laden
  theme: "system",         // system | light | dark
  guessPlaces: true,       // Ort aus Ordnernamen schätzen, wenn kein GPS
  folderView: "folders",   // folders | all (alle Fotos der Unterordner)
  timeSource: "taken",     // taken = Aufnahmezeit (Metadaten), mtime = Dateidatum
  syncFilter: false,
  panoGuess: "hint",       // off | hint (erkennbare Panoramen) | all (alle breiten Bilder): geschätzte 3D-Ansicht       // Galerie, Karte und Zeitleiste synchron nach Kartenausschnitt und Zeitraum filtern
};

export const store = {
  get(k, d) { try { const v = localStorage.getItem("lk." + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem("lk." + k, JSON.stringify(v)); } catch { /* egal */ } },
};

export const settings = {
  get(k) { return store.get("set." + k, DEFAULTS[k]); },
  set(k, v) {
    store.set("set." + k, v);
    document.dispatchEvent(new CustomEvent("lk:settings", { detail: { key: k, value: v } }));
  },
};

// Variante je nach Datensparmodus
export const variant = (v) => (settings.get("dataSaver") ? v + "-s" : v);
