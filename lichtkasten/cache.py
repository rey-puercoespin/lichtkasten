# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Zwischenspeicher (Vorschaubilder, umkodierte Videos, Kartenkacheln).

Standard: ~/.cache/lichtkasten (bzw. $XDG_CACHE_HOME/lichtkasten), aufgeteilt in
"media" (Bilder/Videos) und "tiles" (Karten) mit getrennten Größenlimits.

Kein Index, keine Datenbank: Dateiname = Hash aus Pfad, Größe, Änderungszeit
und Variante. Der Ordner darf jederzeit gelöscht werden.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
import threading
import time

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def default_dir() -> str:
    from .paths import cache_dir
    return cache_dir()


class Cache:
    def __init__(self, base: str, max_bytes: int = 2 * 1024 ** 3):
        self.base = base
        self.max_bytes = max_bytes
        os.makedirs(base, mode=0o700, exist_ok=True)
        try:
            os.chmod(base, 0o700)
        except OSError:
            pass
        self._writes = 0

    def key(self, *parts) -> str:
        h = hashlib.sha1("\x1f".join(str(p) for p in parts).encode()).hexdigest()
        return h

    def path(self, sub: str, key: str, ext: str) -> str:
        d = os.path.join(self.base, sub, key[:2])
        os.makedirs(d, mode=0o700, exist_ok=True)
        return os.path.join(d, key + ext)

    @staticmethod
    def lock(key: str) -> threading.Lock:
        with _locks_guard:
            lk = _locks.get(key)
            if lk is None:
                lk = _locks[key] = threading.Lock()
            return lk

    def get_or_create(self, sub: str, key: str, ext: str, producer) -> str:
        """Liefert den Pfad der Cache-Datei; erzeugt sie bei Bedarf.

        ``producer(tmp_path)`` schreibt das Ergebnis nach ``tmp_path``.
        """
        target = self.path(sub, key, ext)
        if os.path.exists(target):
            try:
                os.utime(target)  # für die Aufräum-Reihenfolge (LRU)
            except OSError:
                pass
            return target
        with self.lock(sub + key):
            if os.path.exists(target):
                return target
            tmp = f"{target}.{threading.get_ident()}.tmp"
            try:
                producer(tmp)
                os.replace(tmp, target)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        self._writes += 1
        if self._writes % 50 == 0:
            threading.Thread(target=self.prune, daemon=True).start()
        return target

    def usage(self) -> int:
        total = 0
        for dirpath, _, names in os.walk(self.base):
            for n in names:
                try:
                    total += os.path.getsize(os.path.join(dirpath, n))
                except OSError:
                    pass
        return total

    def prune(self) -> None:
        """Löscht die ältesten Dateien, wenn das Limit überschritten ist."""
        files = []
        total = 0
        for dirpath, _, names in os.walk(self.base):
            for n in names:
                p = os.path.join(dirpath, n)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                if n.endswith(".tmp") and time.time() - st.st_mtime > 3600:
                    os.unlink(p)
                    continue
                files.append((st.st_mtime, st.st_size, p))
                total += st.st_size
        if total <= self.max_bytes:
            return
        files.sort()
        for _, size, p in files:
            try:
                os.unlink(p)
            except OSError:
                pass
            total -= size
            if total <= self.max_bytes * 0.8:
                break
