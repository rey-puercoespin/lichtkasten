# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Standardorte je Betriebssystem.

Linux/macOS/Android (Termux): XDG-Verzeichnisse (~/.cache, ~/.config, ~/.local/share).
Windows: %LOCALAPPDATA%\\Lichtkasten\\{Cache,Konfiguration,Daten}.
"""

from __future__ import annotations

import os

WINDOWS = os.name == "nt"


def _win_base() -> str:
    return os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")


def _xdg(var: str, fallback: str) -> str:
    base = os.environ.get(var)
    if not base or not os.path.isabs(base):
        base = os.path.join(os.path.expanduser("~"), fallback)
    return base


def cache_dir() -> str:
    if WINDOWS:
        return os.path.join(_win_base(), "Lichtkasten", "Cache")
    return os.path.join(_xdg("XDG_CACHE_HOME", ".cache"), "lichtkasten")


def config_dir() -> str:
    if WINDOWS:
        return os.path.join(_win_base(), "Lichtkasten", "Konfiguration")
    return os.path.join(_xdg("XDG_CONFIG_HOME", ".config"), "lichtkasten")


def data_dir() -> str:
    if WINDOWS:
        return os.path.join(_win_base(), "Lichtkasten", "Daten")
    return os.path.join(_xdg("XDG_DATA_HOME", os.path.join(".local", "share")), "lichtkasten")


def default_photos() -> str:
    """~/Pictures (English), ~/Bilder (German), ~/Imágenes (Spanish) … – whichever exists."""
    for name in ("Pictures", "Bilder", "Imágenes", "Imagenes", "Fotos", "Photos"):
        p = os.path.join(os.path.expanduser("~"), name)
        if os.path.isdir(p):
            return p
    return os.path.join(os.path.expanduser("~"), "Pictures")
