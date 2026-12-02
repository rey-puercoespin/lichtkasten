# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Externe Browser-Bibliotheken (nicht im Projekt enthalten): Leaflet, Leaflet.markercluster.

Lichtkasten liefert keine fremden Bibliotheken mit. Die Karte braucht Leaflet (und
optional Leaflet.markercluster); diese werden vom Benutzer installiert und hier an
üblichen Orten gesucht. Gefundene Dateien liefert der Server unter /vendor/… aus.
"""

from __future__ import annotations

import os

from .paths import WINDOWS, data_dir

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Bibliothek -> (Kennzeichnende Datei, erlaubte Dateien)
LIBS = {
    "leaflet": ("leaflet.js", {"leaflet.js", "leaflet.css", "images/layers.png", "images/layers-2x.png",
                               "images/marker-icon.png", "images/marker-icon-2x.png", "images/marker-shadow.png"}),
    "markercluster": ("leaflet.markercluster.js", {"leaflet.markercluster.js", "MarkerCluster.css",
                                                   "MarkerCluster.Default.css"}),
}
NPM_NAMES = {"leaflet": "leaflet", "markercluster": "leaflet.markercluster"}


def _node_dirs(base: str) -> list[str]:
    return [os.path.join(base, "node_modules", n, "dist") for n in NPM_NAMES.values()]


def candidate_dirs(extra: list[str] | None = None) -> list[str]:
    home = os.path.expanduser("~")
    dirs = [os.path.expanduser(d) for d in (extra or [])]
    for base in (os.path.join(data_dir(), "vendor"), os.path.join(PROJECT_DIR, "vendor"), PROJECT_DIR, home):
        dirs.append(base)
        dirs += [os.path.join(base, n) for n in ("leaflet", "leaflet.markercluster", "markercluster")]
        dirs += _node_dirs(base)
    # Systempakete (Debian/Ubuntu: libjs-leaflet, libjs-leaflet.markercluster) und globale npm-Installationen
    dirs += ["/usr/share/javascript/leaflet", "/usr/share/javascript/leaflet.markercluster",
             "/usr/share/nodejs/leaflet/dist", "/usr/share/nodejs/leaflet.markercluster/dist"]
    for g in ("/usr/lib", "/usr/local/lib", "/opt/homebrew/lib", os.path.join(os.environ.get("PREFIX", "/nonexistent"), "lib")):
        dirs += [os.path.join(g, "node_modules", n, "dist") for n in NPM_NAMES.values()]
    if WINDOWS and os.environ.get("APPDATA"):
        dirs += _node_dirs(os.path.join(os.environ["APPDATA"], "npm"))
    seen, out = set(), []
    for d in dirs:
        if d not in seen:
            seen.add(d)
            out.append(d)
    return out


class Vendor:
    def __init__(self, extra_dirs: list[str] | None = None):
        self.found: dict[str, str] = {}
        for lib, (marker, _) in LIBS.items():
            for d in candidate_dirs(extra_dirs):
                if os.path.isfile(os.path.join(d, marker)):
                    self.found[lib] = d
                    break

    def status(self) -> dict:
        return {lib: lib in self.found for lib in LIBS}

    def path(self, rel: str) -> str | None:
        """/vendor/<rel> -> Dateipfad (nur bekannte Dateien der gefundenen Bibliotheken)."""
        for lib, (_, files) in LIBS.items():
            if rel in files and lib in self.found:
                p = os.path.join(self.found[lib], *rel.split("/"))
                if os.path.isfile(p):
                    return p
        return None
