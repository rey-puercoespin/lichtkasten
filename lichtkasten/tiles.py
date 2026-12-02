# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Kartenkacheln: Weiterleitung mit Zwischenspeicher.

Der Browser holt Kacheln vom Lichtkasten-Server; dieser lädt sie einmal vom
Kachelserver und legt sie im Cache ab. Das schont die (ehrenamtlich
betriebenen) Kachelserver, beschleunigt wiederholtes Anschauen und spart
bei Zugriff über Mobilfunk/VPN keine, aber auch keine zusätzlichen Daten.
"""

from __future__ import annotations

import http.client
import logging
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict

from . import __url__, __version__

OSM_ATTR = '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
LAYERS = {
    # ---- Grundkarten
    "osm": {
        "name": "OpenStreetMap Standard (Mapnik)",
        "url": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        "subdomains": "", "max_zoom": 19, "attribution": OSM_ATTR,
    },
    "osmde": {
        "name": "OpenStreetMap Germany",
        "url": "https://tile.openstreetmap.de/{z}/{x}/{y}.png",
        "subdomains": "", "max_zoom": 18, "attribution": OSM_ATTR,
    },
    "topo": {
        "name": "OpenTopoMap (topographic)",
        "url": "https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
        "subdomains": "abc", "max_zoom": 17,
        "attribution": 'Map: © <a href="https://opentopomap.org">OpenTopoMap</a> '
                       '(<a href="https://creativecommons.org/licenses/by-sa/3.0/">CC-BY-SA</a>), ' + OSM_ATTR,
    },
    "cyclosm": {
        "name": "CyclOSM (cycling/outdoor)",
        "url": "https://{s}.tile-cyclosm.openstreetmap.fr/cyclosm/{z}/{x}/{y}.png",
        "subdomains": "abc", "max_zoom": 19,
        "attribution": 'Style: <a href="https://www.cyclosm.org">CyclOSM</a>, server: OSM France, ' + OSM_ATTR,
    },
    "hot": {
        "name": "OpenStreetMap Humanitarian (HOT)",
        "url": "https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
        "subdomains": "abc", "max_zoom": 19,
        "attribution": 'Style: Humanitarian OSM Team, server: OSM France, ' + OSM_ATTR,
    },
    "satellite": {
        "name": "Satellite (Esri World Imagery)",
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        "subdomains": "", "max_zoom": 19,
        "attribution": 'Imagery: © Esri, Maxar, Earthstar Geographics et al.',
    },
    # ---- Overlays
    "hiking": {
        "name": "Hiking trails (Waymarked Trails)",
        "url": "https://tile.waymarkedtrails.org/hiking/{z}/{x}/{y}.png",
        "subdomains": "", "max_zoom": 18, "overlay": True,
        "attribution": 'Hiking: © <a href="https://hiking.waymarkedtrails.org">waymarkedtrails.org</a> '
                       '(<a href="https://creativecommons.org/licenses/by-sa/3.0/">CC-BY-SA</a>)',
    },
    "cycling": {
        "name": "Cycling routes (Waymarked Trails)",
        "url": "https://tile.waymarkedtrails.org/cycling/{z}/{x}/{y}.png",
        "subdomains": "", "max_zoom": 18, "overlay": True,
        "attribution": 'Cycling: © <a href="https://cycling.waymarkedtrails.org">waymarkedtrails.org</a> '
                       '(<a href="https://creativecommons.org/licenses/by-sa/3.0/">CC-BY-SA</a>)',
    },
}
DEFAULT_BASE = "osm"

MAX_AGE = 30 * 24 * 3600          # Kacheln nach 30 Tagen neu laden (Standard)
PER_HOST = 4                       # gleichzeitige Verbindungen je Kachelserver
USER_AGENT = f"Lichtkasten/{__version__} (+{__url__})"
log = logging.getLogger("lichtkasten")


class TileError(Exception):
    pass


class _ConnPool:
    """Wiederverwendbare HTTPS-Verbindungen je Kachelserver (Keep-Alive).

    Ohne Wiederverwendung kostet jede Kachel einen neuen TLS-Verbindungsaufbau –
    das macht die Karte spürbar langsam.
    """

    def __init__(self):
        self._idle: dict[str, list] = defaultdict(list)
        self._sem: dict[str, threading.BoundedSemaphore] = {}
        self._lock = threading.Lock()

    def _sem_for(self, host):
        with self._lock:
            if host not in self._sem:
                self._sem[host] = threading.BoundedSemaphore(PER_HOST)
            return self._sem[host]

    def get(self, url: str, headers: dict, timeout: float = 20) -> tuple[int, bytes]:
        u = urllib.parse.urlsplit(url)
        host = u.netloc
        path = u.path + ("?" + u.query if u.query else "")
        cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
        with self._sem_for(host):
            for attempt in (1, 2):
                with self._lock:
                    conn = self._idle[host].pop() if self._idle[host] else None
                fresh = conn is None
                if fresh:
                    conn = cls(host, timeout=timeout)
                try:
                    conn.request("GET", path, headers=headers)
                    r = conn.getresponse()
                    data = r.read(4 * 1024 * 1024)
                    if not r.will_close:
                        with self._lock:
                            self._idle[host].append(conn)
                    else:
                        conn.close()
                    return r.status, data
                except (http.client.HTTPException, OSError):
                    conn.close()
                    if fresh or attempt == 2:  # alte Verbindung evtl. vom Server geschlossen -> neu
                        raise
        raise OSError("no connection")


def _proxy_configured() -> bool:
    return any(os.environ.get(k) for k in ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY"))


class TileProxy:
    def __init__(self, cache, upstream_override: str | None = None, max_age_days: float = 30):
        self.cache = cache
        self.override = upstream_override   # nur für Tests: z. B. http://127.0.0.1:9/{layer}/{z}/{x}/{y}.png
        self.max_age = max_age_days * 24 * 3600
        self.pool = _ConnPool()
        self.use_urllib = _proxy_configured()  # mit Proxy: urllib (beachtet Proxy-Variablen)
        self._warned: dict = {}

    def public_layers(self) -> dict:
        return {k: {"name": v["name"], "max_zoom": v["max_zoom"], "attribution": v["attribution"],
                    "overlay": v.get("overlay", False), "default": k == DEFAULT_BASE,
                    "direct": v["url"], "subdomains": v["subdomains"]}
                for k, v in LAYERS.items()}

    def upstream_url(self, layer: str, z: int, x: int, y: int) -> str:
        if self.override:
            return self.override.format(layer=layer, z=z, x=x, y=y)
        cfg = LAYERS[layer]
        s = cfg["subdomains"][(x + y) % len(cfg["subdomains"])] if cfg["subdomains"] else ""
        return cfg["url"].format(s=s, z=z, x=x, y=y)

    def _warn(self, layer: str, msg: str) -> None:
        """Fehler je Ebene höchstens einmal pro Minute melden."""
        now = time.time()
        if now - self._warned.get(layer, 0) > 60:
            self._warned[layer] = now
            log.warning("Map tile (%s) failed: %s", LAYERS[layer]["name"], msg)

    def get(self, layer: str, z: int, x: int, y: int) -> str:
        cfg = LAYERS.get(layer)
        if not cfg:
            raise KeyError(layer)
        if not (0 <= z <= cfg["max_zoom"]) or not (0 <= x < 2 ** z) or not (0 <= y < 2 ** z):
            raise TileError("invalid tile")
        key = self.cache.key("tile", layer, z, x, y)
        path = self.cache.path("tiles", key, ".img")
        try:
            age = time.time() - os.path.getmtime(path)
        except OSError:
            age = None
        if age is not None and age < self.max_age:
            return path
        if age is not None:
            # abgelaufen: neu laden, bei Fehler die alte Kachel weiter verwenden
            try:
                tmp = path + ".new"
                self._fetch(layer, z, x, y, tmp)
                os.replace(tmp, path)
            except TileError:
                os.utime(path)  # nicht bei jedem Aufruf erneut versuchen
            return path
        return self.cache.get_or_create("tiles", key, ".img",
                                        lambda tmp: self._fetch(layer, z, x, y, tmp))

    def _fetch(self, layer, z, x, y, dst):
        url = self.upstream_url(layer, z, x, y)
        headers = {"User-Agent": USER_AGENT, "Accept": "image/png,image/jpeg,image/*"}
        try:
            if self.use_urllib:
                req = urllib.request.Request(url, headers=headers)
                try:
                    with urllib.request.urlopen(req, timeout=20) as r:
                        status, data = r.status, r.read(4 * 1024 * 1024)
                except urllib.error.HTTPError as e:
                    status, data = e.code, b""
            else:
                status, data = self.pool.get(url, headers)
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
            self._warn(layer, f"{url}: {e}")
            raise TileError(f"tile server unreachable: {e}") from e
        if status != 200:
            self._warn(layer, f"HTTP {status} from {url}")
            raise TileError(f"tile server answered HTTP {status}")
        if not data.startswith(b"\x89PNG") and not data.startswith(b"\xff\xd8"):
            self._warn(layer, f"no image data from {url}")
            raise TileError("invalid response from tile server")
        with open(dst, "wb") as f:
            f.write(data)
