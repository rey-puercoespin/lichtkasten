# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Ordner-Index: Ort und Zeitraum von Ordnern aus Stichproben.

Für die Übersichtskarte und die Zeitleiste braucht man zu jedem Unterordner
ungefähr *wo* und *wann*. Statt alle Fotos zu lesen, werden je Ordner nur
wenige Stichproben ausgewertet (nur der Dateikopf: EXIF-Datum und GPS). Der
Zeitraum wird zusätzlich aus den Dateinamen ermittelt (Pixel-Namen enthalten
das Datum) – das kostet keinen Dateizugriff.

Die Ergebnisse je Ordner werden in einer kleinen JSON-Datei im Cache-Ordner
gespeichert und nur neu berechnet, wenn sich der Ordner ändert (Änderungszeit
des Ordners). Es wird nichts in die Fotoordner geschrieben.
"""

from __future__ import annotations

import json
import logging
import os
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import exif as exif_mod
from . import jpeg, media

log = logging.getLogger("lichtkasten")

SAMPLES = 6          # Stichproben je Ordner
MAX_DEPTH = 6        # so tief werden Unterordner zusammengefasst
MAX_DIRS = 5000      # Sicherheitsgrenze je Abfrage
VERSION = 2


def _sample_indices(n: int, k: int) -> list[int]:
    if n <= k:
        return list(range(n))
    return sorted({round(i * (n - 1) / (k - 1)) for i in range(k)})


def _read_sample(path: str) -> dict:
    """Nur Datum und GPS aus dem Dateikopf (schnell)."""
    out = {}
    if os.path.splitext(path)[1].lower() in media.JPEG_EXT:
        try:
            with open(path, "rb") as f:
                hdr = jpeg.read_header(f)
            ex = exif_mod.parse(hdr.exif)
            if ex.get("taken"):
                out["taken"] = ex["taken"]
            if ex.get("gps"):
                out["gps"] = [ex["gps"]["lat"], ex["gps"]["lon"]]
        except (OSError, jpeg.NotAJpeg, ValueError):
            pass
    if "taken" not in out:
        d = media.date_from_filename(os.path.basename(path))
        if d:
            out["taken"] = d
    return out


class DirIndex:
    def __init__(self, library, cache_dir: str):
        self.lib = library
        self.file = os.path.join(cache_dir, "index", "ordner.json")
        self._data: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._dirty = False
        self._save_timer = None
        self._pool = ThreadPoolExecutor(max_workers=min(8, (os.cpu_count() or 2)))
        self._load()

    # ------------------------------------------------------------ Speicher
    def _load(self):
        try:
            with open(self.file, encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("version") == VERSION and raw.get("root") == self.lib.root:
                self._data = raw.get("dirs", {})
        except (OSError, ValueError):
            pass

    def _schedule_save(self):
        with self._lock:
            self._dirty = True
            if self._save_timer:
                return
            self._save_timer = threading.Timer(3.0, self._save)
            self._save_timer.daemon = True
            self._save_timer.start()

    def _save(self):
        with self._lock:
            self._save_timer = None
            if not self._dirty:
                return
            data = {"version": VERSION, "root": self.lib.root, "dirs": dict(self._data)}
            self._dirty = False
        try:
            os.makedirs(os.path.dirname(self.file), mode=0o700, exist_ok=True)
            tmp = self.file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, separators=(",", ":"))
            os.replace(tmp, self.file)
        except OSError as e:
            log.warning("Folder index could not be saved: %s", e)

    # ------------------------------------------------------------ eigener Inhalt eines Ordners
    def own(self, abspath: str) -> dict:
        """Kennzahlen der Dateien direkt in einem Ordner (zwischengespeichert)."""
        try:
            mt = os.stat(abspath).st_mtime_ns
        except OSError:
            return {"n": 0}
        rel = self.lib.rel(abspath)
        with self._lock:
            hit = self._data.get(rel)
        if hit and hit.get("mt") == mt:
            return hit
        names, mtimes = [], []
        try:
            for e in os.scandir(abspath):
                if self.lib._visible(e.name) and media.is_media(e.name):
                    try:
                        if e.is_file():
                            names.append(e.name)
                            mtimes.append(e.stat().st_mtime)   # Dateidatum (ohne die Datei zu lesen)
                    except OSError:
                        pass
        except OSError:
            pass
        names.sort()
        rec = {"mt": mt, "n": len(names)}
        if mtimes:
            rec["m0"], rec["m1"] = int(min(mtimes) * 1000), int(max(mtimes) * 1000)
        dates = [d for d in (media.date_from_filename(n) for n in names) if d]
        pts, thumb, thumb_gps = [], None, None
        for i in _sample_indices(len(names), SAMPLES):
            s = _read_sample(os.path.join(abspath, names[i]))
            if s.get("taken"):
                dates.append(s["taken"])
            if s.get("gps"):
                pts.append(s["gps"])
                thumb_gps = thumb_gps or names[i]
            if thumb is None and not names[i].lower().endswith(tuple(media.VIDEO_EXT)):
                thumb = names[i]
        if dates:
            ts = sorted(dates, key=_sortkey)
            rec["d0"], rec["d1"] = ts[0], ts[-1]
        if pts:
            rec["pts"] = pts
        if thumb_gps or thumb:
            rec["thumb"] = (rel + "/" if rel else "") + (thumb_gps or thumb)
        with self._lock:
            self._data[rel] = rec
        self._schedule_save()
        return rec

    # ------------------------------------------------------------ Zusammenfassung eines Unterbaums
    def _walk(self, top: str) -> list[str]:
        out = []
        stack = [(top, 0)]
        while stack and len(out) < MAX_DIRS:
            d, depth = stack.pop()
            out.append(d)
            if depth >= MAX_DEPTH:
                continue
            try:
                for e in os.scandir(d):
                    if self.lib._visible(e.name) and e.is_dir(follow_symlinks=False):
                        stack.append((e.path, depth + 1))
            except OSError:
                pass
        return out

    def summary(self, abspath: str) -> dict:
        dirs = self._walk(abspath)
        owns = list(self._pool.map(self.own, dirs))
        n = sum(o.get("n", 0) for o in owns)
        d0 = [o["d0"] for o in owns if o.get("d0")]
        d1 = [o["d1"] for o in owns if o.get("d1")]
        pts = [p for o in owns for p in o.get("pts", [])]
        out = {"name": os.path.basename(abspath), "path": self.lib.rel(abspath), "count": n,
               "subdirs": len(dirs) - 1}
        if d0:
            out["start"] = min(d0, key=_sortkey)
            out["end"] = max(d1, key=_sortkey)
        m0 = [o["m0"] for o in owns if o.get("m0")]
        if m0:   # Zeitraum nach Dateidatum (Millisekunden)
            out["mstart"], out["mend"] = min(m0), max(o["m1"] for o in owns if o.get("m1"))
        if pts:
            # Median ist robust gegen einzelne Ausreißer (z. B. Foto am Flughafen)
            out["lat"] = round(statistics.median(p[0] for p in pts), 6)
            out["lon"] = round(statistics.median(p[1] for p in pts), 6)
            out["bounds"] = [[min(p[0] for p in pts), min(p[1] for p in pts)],
                             [max(p[0] for p in pts), max(p[1] for p in pts)]]
        # Vorschaubild: zuerst eines mit GPS, sonst irgendeines
        thumb = next((o["thumb"] for o in owns if o.get("thumb") and o.get("pts")), None) \
            or next((o["thumb"] for o in owns if o.get("thumb")), None)
        if thumb:
            out["thumb"] = thumb
        return out

    def overview(self, rel: str) -> dict:
        """Zusammenfassungen aller direkten Unterordner von rel."""
        t0 = time.time()
        p = self.lib.resolve(rel)
        subs = [d["path"] for d in self.lib.subdirs(p)]
        result = [self.summary(self.lib.resolve(s)) for s in subs]
        dt = time.time() - t0
        if dt > 2:
            log.info("Folder overview for '%s' built in %.1f s (cached)", rel or "/", dt)
        return {"path": self.lib.rel(p), "dirs": result}


def _sortkey(iso: str) -> str:
    # ISO-Zeitpunkte mit/ohne Zeitzone grob vergleichbar machen (Sekundengenauigkeit reicht)
    return iso[:19]
