# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Ortsnamen -> Koordinaten über Nominatim (OpenStreetMap).

Es wird ausschließlich der Suchbegriff gesendet. Ergebnisse werden dauerhaft
in ~/.cache/lichtkasten/index/orte.json gespeichert; dieselbe Suche wird also
nur einmal online nachgeschlagen. Nominatim erlaubt höchstens 1 Anfrage pro
Sekunde – das wird eingehalten.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import __url__, __version__
from .photoindex import haversine_km, norm

log = logging.getLogger("lichtkasten")
URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = f"Lichtkasten/{__version__} (+{__url__})"
_COORD = re.compile(r"^\s*(-?\d{1,2}(?:\.\d+)?)\s*[,; ]\s*(-?\d{1,3}(?:\.\d+)?)\s*$")


class GeocodeError(Exception):
    pass


def radius_from_bbox(lat: float, bbox) -> float:
    """Sinnvoller Suchradius (km) aus der Ausdehnung des Orts: ¾ der halben Diagonale, 1–50 km."""
    try:
        s, n, w, e = map(float, bbox)
    except (TypeError, ValueError):
        return 5.0
    half_diag = haversine_km(s, w, n, e) / 2
    return round(min(50.0, max(1.0, half_diag * 0.75)), 1)


class Geocoder:
    def __init__(self, cache_dir: str, enabled: bool = True):
        self.enabled = enabled
        self.file = os.path.join(cache_dir, "index", "orte.json")
        self._lock = threading.Lock()
        self._last = 0.0
        self._fail_until = 0.0   # nach einem Fehler kurz nicht erneut versuchen
        try:
            with open(self.file, encoding="utf-8") as f:
                self.cache = json.load(f)
        except (OSError, ValueError):
            self.cache = {}

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.file), mode=0o700, exist_ok=True)
            tmp = self.file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.cache, f, ensure_ascii=False)
            os.replace(tmp, self.file)
        except OSError:
            pass

    def lookup(self, q: str, lang: str = "en") -> list[dict]:
        """Liefert bis zu 5 Orte: {name, lat, lon, radius_km, type}."""
        m = _COORD.match(q)
        if m:
            lat, lon = float(m[1]), float(m[2])
            if abs(lat) <= 90 and abs(lon) <= 180:
                return [{"name": f"{lat:.5f}, {lon:.5f}", "lat": lat, "lon": lon, "radius_km": 1.0, "type": "coordinates"}]
        lang = lang if lang in ("en", "de", "es") else "en"
        key = norm(q).strip()
        if not key or not self.enabled:
            return []
        key = f"{lang}:{key}"   # place names come in the interface language
        if key in self.cache:
            return self.cache[key]
        if time.time() < self._fail_until:
            raise GeocodeError("place search unreachable")
        params = urllib.parse.urlencode({"q": q, "format": "jsonv2", "limit": 5, "accept-language": lang})
        req = urllib.request.Request(f"{URL}?{params}", headers={"User-Agent": USER_AGENT})
        with self._lock:  # höchstens 1 Anfrage pro Sekunde
            wait = 1.05 - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            try:
                with urllib.request.urlopen(req, timeout=15) as r:
                    data = json.loads(r.read(1024 * 1024))
            except (urllib.error.URLError, OSError, ValueError) as e:
                self._fail_until = time.time() + 120
                log.warning("Place search (Nominatim) failed: %s", e)
                raise GeocodeError("place search unreachable") from e
        places = []
        for d in data:
            try:
                lat, lon = float(d["lat"]), float(d["lon"])
            except (KeyError, ValueError):
                continue
            places.append({"name": d.get("display_name", q), "lat": lat, "lon": lon,
                           "radius_km": radius_from_bbox(lat, d.get("boundingbox")),
                           "type": d.get("addresstype") or d.get("type") or ""})
        self.cache[key] = places
        self._save()
        return places
