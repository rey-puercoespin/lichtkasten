# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Dauerhafte Benutzerdaten (nicht im Cache, damit sie beim Leeren erhalten bleiben).

Ort: ~/.local/share/lichtkasten/ (bzw. $XDG_DATA_HOME/lichtkasten; Windows: %LOCALAPPDATA%\\Lichtkasten\\Daten).
Aktuell: Drehungen von Fotos. Die Originaldateien werden nie verändert –
die Drehung wird nur hier gespeichert und beim Anzeigen/Exportieren angewendet.
"""

from __future__ import annotations

import json
import logging
import os
import threading

log = logging.getLogger("lichtkasten")


def default_dir() -> str:
    from .paths import data_dir
    return data_dir()


class Rotations:
    def __init__(self, data_dir: str, root: str):
        self.file = os.path.join(data_dir, "drehungen.json")
        self.root = root
        self._lock = threading.Lock()
        self._data: dict[str, int] = {}
        try:
            with open(self.file, encoding="utf-8") as f:
                raw = json.load(f)
            self._data = {k: int(v) % 360 for k, v in raw.get(root, {}).items()}
            self._all = raw
        except (OSError, ValueError):
            self._all = {}

    def get(self, rel: str) -> int:
        return self._data.get(rel, 0)

    def set(self, rel: str, deg: int) -> int:
        deg = int(round(deg / 90)) * 90 % 360
        with self._lock:
            if deg:
                self._data[rel] = deg
            else:
                self._data.pop(rel, None)
            self._all[self.root] = self._data
            try:
                os.makedirs(os.path.dirname(self.file), mode=0o700, exist_ok=True)
                tmp = self.file + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self._all, f, ensure_ascii=False, indent=1)
                os.replace(tmp, self.file)
            except OSError as e:
                log.warning("Rotation could not be saved: %s", e)
                raise
        return deg
