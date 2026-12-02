# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Foto-Index für die Suche: Ort, Datum und Ortsnamen aller Fotos.

Beim Start (und danach bei Bedarf) werden im Hintergrund alle Ordner
durchlaufen. Von jedem Foto wird nur der Dateikopf gelesen (EXIF-GPS, Datum,
XMP-Ortsfelder wie photoshop:City). Ergebnis je Ordner wird in
~/.cache/lichtkasten/index/fotos.json gespeichert und nur neu gelesen, wenn
sich die Änderungszeit des Ordners ändert. In die Fotoordner wird nie
geschrieben.
"""

from __future__ import annotations

import json
import logging
import math
import os
import threading
import time
import unicodedata

from . import exif as exif_mod
from . import jpeg, media, xmp as xmp_mod

log = logging.getLogger("lichtkasten")
VERSION = 1
PLACE_KEYS = ("photoshop:City", "photoshop:State", "photoshop:Country",
              "Iptc4xmpCore:Location", "Iptc4xmpCore:Sublocation", "dc:title", "dc:description")

# zusätzliche XMP-Namensräume für Ortsfelder
xmp_mod.NS.setdefault("http://ns.adobe.com/photoshop/1.0/", "photoshop")
xmp_mod.NS.setdefault("http://iptc.org/std/Iptc4xmpCore/1.0/xmlns/", "Iptc4xmpCore")
xmp_mod.NS.setdefault("http://purl.org/dc/elements/1.1/", "dc")


def norm(text: str) -> str:
    """Kleinbuchstaben ohne Akzente: „Málaga“ findet „malaga“, „Straße“ findet „strasse“."""
    t = unicodedata.normalize("NFKD", text.casefold().replace("ß", "ss"))
    return "".join(c for c in t if not unicodedata.combining(c))


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(h)))


def read_photo(path: str) -> list:
    """[lat, lon, taken, ortstext] – nur aus dem Dateikopf."""
    lat = lon = taken = None
    place = ""
    if os.path.splitext(path)[1].lower() in media.JPEG_EXT:
        try:
            with open(path, "rb") as f:
                hdr = jpeg.read_header(f)
            ex = exif_mod.parse(hdr.exif)
            taken = ex.get("taken")
            if ex.get("gps"):
                lat, lon = ex["gps"]["lat"], ex["gps"]["lon"]
            if hdr.xmp and (b"photoshop" in hdr.xmp or b"Iptc4xmpCore" in hdr.xmp or b"dc:" in hdr.xmp):
                x = xmp_mod.parse(hdr.xmp)
                place = " ".join(v for k in PLACE_KEYS if (v := x.get(k)))
        except (OSError, jpeg.NotAJpeg, ValueError):
            pass
    if not taken:
        taken = media.date_from_filename(os.path.basename(path))
    return [lat, lon, taken, place[:300]]


class PhotoIndex:
    def __init__(self, library, cache_dir: str):
        self.lib = library
        self.file = os.path.join(cache_dir, "index", "fotos.json")
        self.dirs: dict[str, dict] = {}     # rel. Ordner -> {"mt": ..., "f": {name: [lat, lon, taken, place]}}
        self._lock = threading.Lock()
        self._scan_lock = threading.Lock()
        self.state = {"running": False, "dirs_done": 0, "photos": 0, "finished": None}
        self._load()

    # ------------------------------------------------------------ Speicher
    def _load(self):
        try:
            with open(self.file, encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("version") == VERSION and raw.get("root") == self.lib.root:
                self.dirs = raw.get("dirs", {})
        except (OSError, ValueError):
            pass

    def _save(self):
        with self._lock:
            data = {"version": VERSION, "root": self.lib.root, "dirs": self.dirs}
            try:
                os.makedirs(os.path.dirname(self.file), mode=0o700, exist_ok=True)
                tmp = self.file + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(data, f, separators=(",", ":"), ensure_ascii=False)
                os.replace(tmp, self.file)
            except OSError as e:
                log.warning("Photo index could not be saved: %s", e)

    # ------------------------------------------------------------ Aufbau
    def start_background(self):
        threading.Thread(target=self.update, name="foto-index", daemon=True).start()

    def update(self):
        """Alle Ordner durchgehen; nur geänderte werden neu gelesen."""
        if not self._scan_lock.acquire(blocking=False):
            return  # läuft schon
        try:
            self.state.update(running=True, dirs_done=0)
            t0 = time.time()
            seen = set()
            changed = 0
            last_save = time.time()
            for dirpath, dirnames, filenames in os.walk(self.lib.root):
                dirnames[:] = sorted(d for d in dirnames if self.lib._visible(d))
                rel = self.lib.rel(dirpath)
                seen.add(rel)
                try:
                    mt = os.stat(dirpath).st_mtime_ns
                except OSError:
                    continue
                with self._lock:
                    rec = self.dirs.get(rel)
                if not rec or rec.get("mt") != mt:
                    files = {}
                    for n in sorted(filenames):
                        if self.lib._visible(n) and media.is_media(n):
                            files[n] = read_photo(os.path.join(dirpath, n))
                    with self._lock:
                        self.dirs[rel] = {"mt": mt, "f": files}
                    changed += 1
                self.state["dirs_done"] += 1
                if changed and time.time() - last_save > 30:  # Zwischenstand sichern
                    self._save()
                    last_save = time.time()
            with self._lock:
                for rel in [r for r in self.dirs if r not in seen]:
                    del self.dirs[rel]   # gelöschte Ordner entfernen
                self.state["photos"] = sum(len(r["f"]) for r in self.dirs.values())
            if changed:
                self._save()
                log.info("Photo index: %d folders updated, %d photos, %.1f s",
                         changed, self.state["photos"], time.time() - t0)
            self.state["finished"] = time.time()
        finally:
            self.state["running"] = False
            self._scan_lock.release()

    # ------------------------------------------------------------ Abfragen
    def _entries(self):
        with self._lock:
            snapshot = list(self.dirs.items())
        for rel, rec in snapshot:
            for name, v in rec["f"].items():
                yield rel, name, v

    def near(self, lat: float, lon: float, radius_km: float, limit: int) -> list[tuple]:
        out = []
        # schneller Vorfilter über ein Rechteck, dann genaue Entfernung
        dlat = radius_km / 111.0
        dlon = radius_km / max(1e-6, 111.0 * math.cos(math.radians(lat)))
        for rel, name, v in self._entries():
            if v[0] is None or abs(v[0] - lat) > dlat or abs(v[1] - lon) > dlon:
                continue
            d = haversine_km(lat, lon, v[0], v[1])
            if d <= radius_km:
                out.append((rel, name, d))
        out.sort(key=lambda t: t[2])
        return out[:limit]

    def text(self, q: str, limit: int) -> tuple[list, list]:
        """Treffer in Dateinamen/Ortsfeldern und in Ordnernamen."""
        words = [w for w in norm(q).split() if w]
        files, folders = [], []
        if not words:
            return files, folders
        with self._lock:
            rels = list(self.dirs.keys())
        for rel in rels:
            if rel and all(w in norm(rel) for w in words):
                folders.append(rel)
        for rel, name, v in self._entries():
            hay = norm(name + " " + (v[3] or ""))
            if all(w in hay for w in words):
                files.append((rel, name, "place" if v[3] and not all(w in norm(name) for w in words) else "name"))
                if len(files) >= limit:
                    break
        folders.sort(key=lambda r: (r.count("/"), r.lower()))
        return files, folders
