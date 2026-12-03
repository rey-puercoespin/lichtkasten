# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Konfiguration: Voreinstellungen < Konfigurationsdatei < Kommandozeile.

Datei: ~/.config/lichtkasten/config.toml (bzw. $XDG_CONFIG_HOME/lichtkasten/config.toml)
"""

from __future__ import annotations

import os
try:
    import tomllib                    # Python ≥ 3.11
except ModuleNotFoundError:           # Python 3.10: pip install tomli
    try:
        import tomli as tomllib
    except ModuleNotFoundError:
        tomllib = None

from .cache import default_dir
from .paths import config_dir, default_photos
from .userdata import default_dir as default_data_dir

DEFAULTS = {
    "root": default_photos(),
    "port": 8080,
    "bind": "127.0.0.1",
    "cache_dir": default_dir(),
    "data_dir": default_data_dir(),  # dauerhafte Daten (z. B. Drehungen)
    "cache_max_mb": 2048,        # Vorschaubilder und umkodierte Videos
    "tile_cache_max_mb": 2048,   # Kartenkacheln
    "tile_max_age_days": 60,     # danach werden Kacheln neu geladen
    "transcode": "auto",
    "show_hidden": False,
    "export_dir": os.path.join(default_photos(), "Lichtkasten-Export"),  # Vorschlag im Export-Dialog
    "allow_export": True,                          # false = Server schreibt nie
    "geocoding": True,   # Ortssuche über Nominatim (sendet nur den Suchbegriff)
    "vendor_dirs": [],   # zusätzliche Ordner mit Leaflet / Leaflet.markercluster
}

TEMPLATE = """# Lichtkasten – configuration
# Command-line options take precedence over this file.

# Photo folder (root)
root = {root!r}

# Network – who may connect. One entry or a list, e.g. ["192.168.2.0/24", "10.8.0.7"]
#   "127.0.0.1"        this computer only
#   "0.0.0.0"          every device in the LAN (all network interfaces)
#   "192.168.2.5"      an address of THIS computer: only that network interface (e.g. LAN or VPN)
#   "192.168.2.0/24"   a network: only devices from it (plus this computer)
#   "192.168.2.17"     another device: only this one (plus this computer)
bind = {bind!r}
port = {port}

# Cache (may be deleted at any time)
cache_dir = {cache_dir!r}
# Persistent data (e.g. rotated photos) – do not delete
data_dir = {data_dir!r}

cache_max_mb = {cache_max_mb}          # previews + transcoded videos
tile_cache_max_mb = {tile_cache_max_mb}     # map tiles
tile_max_age_days = {tile_max_age_days}      # reload tiles after this many days

# Transcode videos to H.264: "auto" (only when needed), "always", "never"
transcode = {transcode!r}

show_hidden = {show_hidden_toml}

# Export ("Pick best shot" etc.): suggested target folder; any other folder can
# be chosen in the dialog. allow_export = false disables export completely.
export_dir = {export_dir!r}
allow_export = {allow_export_toml}

# Search for place names (e.g. "Hamburg") via OpenStreetMap Nominatim.
# Only the search term is sent; results are cached.
geocoding = {geocoding_toml}

# Folders containing Leaflet (leaflet.js, leaflet.css, images/) and Leaflet.markercluster
# (leaflet.markercluster.js, MarkerCluster.css) if they are not found in the usual
# places (see README, section "Map (Leaflet)"). Example: ["~/js/leaflet/dist"]
vendor_dirs = []
"""


def default_path() -> str:
    return os.path.join(config_dir(), "config.toml")


def load(path: str | None) -> tuple[dict, str | None]:
    """Liefert (Werte, gelesene Datei oder None)."""
    cfg = dict(DEFAULTS)
    p = path or default_path()
    if os.path.isfile(p):
        if tomllib is None:
            raise ValueError(f"{p} cannot be read: Python 3.11 or the package 'tomli' is required")
        with open(p, "rb") as f:
            data = tomllib.load(f)
        unknown = set(data) - set(DEFAULTS)
        if unknown:
            raise ValueError(f"unknown entries in {p}: {', '.join(sorted(unknown))}")
        cfg.update(data)
        return cfg, p
    if path:
        raise FileNotFoundError(f"configuration file not found: {path}")
    return cfg, None


def write_template(path: str, values: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    v = dict(values)
    v["show_hidden_toml"] = "true" if v.get("show_hidden") else "false"
    v["allow_export_toml"] = "true" if v.get("allow_export") else "false"
    v["geocoding_toml"] = "true" if v.get("geocoding") else "false"
    with open(path, "w", encoding="utf-8") as f:
        f.write(TEMPLATE.format(**v).replace("'", '"'))
