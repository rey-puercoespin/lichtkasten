# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Zugriff auf den Fotoordner: Pfade prüfen, Ordner lesen, Dateien ableiten.

Es wird nur gelesen. Ergebnisse der Analyse werden ausschließlich im
Arbeitsspeicher gehalten (Schlüssel: Pfad + Größe + Änderungszeit).
"""

from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor

from . import gpx, imaging, media, video
from .cache import Cache


class PathError(ValueError):
    pass


class Library:
    def __init__(self, root: str, cache: Cache, tools: video.Tools,
                 show_hidden: bool = False):
        self.root = os.path.realpath(root)
        if not os.path.isdir(self.root):
            raise PathError(f"folder not found: {root}")
        self.cache = cache
        self.tools = tools
        self.show_hidden = show_hidden
        self._info: dict[tuple, dict] = {}
        self._probe: dict[tuple, dict] = {}
        self._gpx: dict[tuple, dict] = {}
        self.rotations = None   # wird vom Server gesetzt (userdata.Rotations)
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=min(8, (os.cpu_count() or 2)))

    # ------------------------------------------------------------ Pfade
    def resolve(self, rel: str | None) -> str:
        """Relativer Pfad (mit "/") -> absoluter Pfad innerhalb des Stammordners."""
        rel = (rel or "").strip("/")
        if "\x00" in rel:
            raise PathError("invalid path")
        p = os.path.realpath(os.path.join(self.root, *rel.split("/")) if rel else self.root)
        if p != self.root and not p.startswith(self.root + os.sep):
            raise PathError("path outside the photo folder")
        return p

    def rel(self, abspath: str) -> str:
        r = os.path.relpath(abspath, self.root)
        return "" if r == "." else r.replace(os.sep, "/")

    def _visible(self, name: str) -> bool:
        return self.show_hidden or not name.startswith(".")

    # ------------------------------------------------------------ Ordnerbaum
    def subdirs(self, abspath: str) -> list[dict]:
        out = []
        try:
            entries = list(os.scandir(abspath))
        except OSError:
            return out
        for e in entries:
            if not self._visible(e.name):
                continue
            try:
                if not e.is_dir():
                    continue
            except OSError:
                continue
            has_children, count = False, 0
            try:
                for c in os.scandir(e.path):
                    if not self._visible(c.name):
                        continue
                    if c.is_dir():
                        has_children = True
                    elif media.is_media(c.name):
                        count += 1
            except OSError:
                pass
            out.append({"name": e.name, "path": self.rel(e.path),
                        "has_children": has_children, "count": count})
        out.sort(key=lambda d: d["name"].lower())
        return out

    def tree(self, rel: str) -> dict:
        p = self.resolve(rel)
        if not os.path.isdir(p):
            raise PathError("not a folder")
        return {"path": self.rel(p), "dirs": self.subdirs(p)}

    # ------------------------------------------------------------ Ordnerinhalt
    def info(self, abspath: str) -> dict:
        st = os.stat(abspath)
        key = (abspath, st.st_size, st.st_mtime_ns)
        with self._lock:
            hit = self._info.get(key)
        if hit is not None:
            return hit
        info = media.analyze(abspath)
        with self._lock:
            self._info[key] = info
        return info

    def present(self, info: dict, rel: str) -> dict:
        """Kopie der Analyse für die Ausgabe: Pfad, Ordner, Drehung (Breite/Höhe getauscht)."""
        i = dict(info)
        i["path"] = rel
        i["folder"] = rel.rsplit("/", 1)[0] if "/" in rel else ""
        rot = self.rotations.get(rel) if self.rotations else 0
        if rot and i.get("kind") not in ("video", "pano"):
            i["rot"] = rot
            if rot in (90, 270):
                i["width"], i["height"] = i.get("height"), i.get("width")
        return i

    MAX_RECURSIVE = 3000

    def _media_in(self, d: str) -> list[str]:
        out = []
        try:
            for e in os.scandir(d):
                if self._visible(e.name) and media.is_media(e.name):
                    try:
                        if e.is_file():
                            out.append(e.path)
                    except OSError:
                        pass
        except OSError:
            pass
        return out

    def folder(self, rel: str, recursive: bool = False) -> dict:
        p = self.resolve(rel)
        if not os.path.isdir(p):
            raise PathError("not a folder")
        truncated = False
        subdirs = self.subdirs(p)
        recursive = recursive and bool(subdirs)   # ohne Unterordner: normale Ansicht
        if not recursive:
            try:
                os.scandir(p).close()
            except OSError as ex:
                raise PathError(str(ex))
            files = self._media_in(p)
        else:
            # alle Unterordner (bis 6 Ebenen), höchstens MAX_RECURSIVE Dateien
            files = []
            base = p.rstrip(os.sep).count(os.sep)
            for dirpath, dirnames, _ in os.walk(p):
                dirnames[:] = sorted((d for d in dirnames if self._visible(d)), key=str.lower)
                if dirpath.count(os.sep) - base >= 6:
                    dirnames[:] = []
                files += self._media_in(dirpath)
                if len(files) > self.MAX_RECURSIVE:
                    files, truncated = files[:self.MAX_RECURSIVE], True
                    break
        infos = list(self._pool.map(self._safe_info, files))
        items = [self.present(i, self.rel(f)) for f, i in zip(files, infos) if i]
        items.sort(key=lambda i: (i.get("taken") or "", i["name"]))

        crumbs = [{"name": os.path.basename(self.root) or "/", "path": ""}]
        acc = []
        for part in self.rel(p).split("/") if self.rel(p) else []:
            acc.append(part)
            crumbs.append({"name": part, "path": "/".join(acc)})
        return {"path": self.rel(p), "name": crumbs[-1]["name"], "breadcrumbs": crumbs,
                "dirs": subdirs, "items": items, "tracks": self.tracks_for(p),
                "recursive": recursive, "truncated": truncated}

    # ------------------------------------------------------------ GPX-Tracks
    MAX_GPX = 200
    GPX_DEPTH = 4

    def tracks_for(self, abspath: str) -> list[dict]:
        """GPX-Dateien des "Reiseordners" (Ordner direkt unter dem Stammordner).

        Gilt für den Reiseordner selbst und alle seine Unterordner. Im Stammordner
        wird nicht gesucht, damit dort nicht alle Reisen geladen werden.
        """
        rel = self.rel(abspath)
        if not rel:
            return []
        trip = os.path.join(self.root, rel.split("/")[0])
        found = []
        base_depth = trip.rstrip(os.sep).count(os.sep)
        for dirpath, dirnames, filenames in os.walk(trip):
            dirnames[:] = sorted(d for d in dirnames if self._visible(d))
            if dirpath.count(os.sep) - base_depth >= self.GPX_DEPTH:
                dirnames[:] = []
            for n in sorted(filenames):
                if gpx.is_gpx(n) and self._visible(n):
                    found.append({"path": self.rel(os.path.join(dirpath, n)), "name": n})
                    if len(found) >= self.MAX_GPX:
                        return found
        return found

    def track(self, rel: str) -> dict:
        p = self.resolve(rel)
        if not os.path.isfile(p) or not gpx.is_gpx(os.path.basename(p)):
            raise PathError("not a GPX file")
        st = os.stat(p)
        key = (p, st.st_size, st.st_mtime_ns)
        with self._lock:
            hit = self._gpx.get(key)
        if hit is None:
            try:
                hit = gpx.parse(p)
            except gpx.GpxError as e:
                raise PathError(f"{os.path.basename(p)}: {e}") from e
            with self._lock:
                self._gpx[key] = hit
        return hit

    def _safe_info(self, path: str) -> dict | None:
        try:
            return dict(self.info(path))
        except OSError:
            return None

    # ------------------------------------------------------------ abgeleitete Dateien
    def media_file(self, rel: str) -> tuple[str, dict]:
        p = self.resolve(rel)
        if not os.path.isfile(p) or not media.is_media(os.path.basename(p)):
            raise PathError("not a media file")
        return p, self.info(p)

    def rendition(self, rel: str, variant: str) -> tuple[str, str]:
        """Vorschaubild / verkleinerte Ansicht. Liefert (Pfad, MIME-Typ)."""
        if variant not in imaging.VARIANTS:
            raise PathError("unknown variant")
        p, info = self.media_file(rel)
        fmt, ext, mime = imaging.output_format(variant)
        rot = self.rotations.get(rel.strip("/")) if self.rotations and info["kind"] not in ("video", "pano") else 0
        key = self.cache.key(p, info["size"], info["mtime"], variant, "v1", rot)
        if info["kind"] == "video":
            if not self.tools.ffmpeg:
                raise PathError("ffmpeg missing – no video preview possible")
            out = self.cache.get_or_create(
                "img", key, ext,
                lambda tmp: self._video_frame(p, tmp, variant))
        else:
            # kleine Originale nicht unnötig neu kodieren
            mw, mh = imaging.VARIANTS[variant]
            if not rot and not variant.startswith("thumb") and info.get("width", 1e9) <= mw and info.get("height", 1e9) <= mh \
                    and info.get("orientation", 1) == 1 and p.lower().endswith((".jpg", ".jpeg")):
                return p, "image/jpeg"
            out = self.cache.get_or_create(
                "img", key, ext,
                lambda tmp: imaging.render(p, tmp, variant, info.get("orientation", 1), rot))
        return out, mime

    def _video_frame(self, src: str, tmp: str, variant: str) -> None:
        jpg = tmp + ".jpg"
        try:
            imaging.render_video_frame(src, jpg, variant, self.tools.ffmpeg)
            fmt, _, _ = imaging.output_format(variant)
            if fmt == "JPEG":
                os.replace(jpg, tmp)
            else:
                from PIL import Image
                with Image.open(jpg) as im:
                    im.load()
                    im.save(tmp, fmt, quality=80)
        finally:
            if os.path.exists(jpg):
                os.unlink(jpg)

    def motion_raw(self, rel: str) -> tuple[str, dict, dict]:
        """Eingebettetes Video als eigene Cache-Datei (für ffprobe/ffmpeg)."""
        p, info = self.media_file(rel)
        m = info.get("motion")
        if not m:
            raise PathError("not a Motion Photo")
        key = self.cache.key(p, info["size"], info["mtime"], "motion-raw")
        raw = self.cache.get_or_create(
            "video", key, ".mp4", lambda tmp: video.extract(p, m["offset"], m["length"], tmp))
        return raw, info, m

    def video_info(self, path: str) -> dict:
        st = os.stat(path)
        key = (path, st.st_size, st.st_mtime_ns)
        with self._lock:
            hit = self._probe.get(key)
        if hit is None:
            hit = video.probe(self.tools, path)
            with self._lock:
                self._probe[key] = hit
        return hit

    def playable(self, rel: str, motion: bool, small: bool = False) -> tuple[str, int, int, str]:
        """Liefert (Datei, Offset, Länge, MIME) eines im Browser abspielbaren Videos.

        Ist das Video bereits H.264 o. Ä., wird direkt aus der Originaldatei
        gelesen (Bereich), sonst aus der umkodierten Cache-Datei.
        """
        if motion:
            raw, info, m = self.motion_raw(rel)
            src, offset, length = raw, 0, os.path.getsize(raw)
            orig = (self.resolve(rel), m["offset"], m["length"])
            ident = (orig[0], info["size"], info["mtime"])
        else:
            p, info = self.media_file(rel)
            if info["kind"] != "video":
                raise PathError("not a video")
            src, offset, length = p, 0, info["size"]
            orig = (p, 0, info["size"])
            ident = (p, info["size"], info["mtime"])

        meta = self.video_info(src)
        if (small and self.tools.encoder) or video.needs_transcode(self.tools, meta.get("codec")):
            key = self.cache.key(*ident, "h264-small" if small else "h264", "v2")
            out = self.cache.get_or_create(
                "video", key, ".mp4",
                lambda tmp: video.transcode_h264(self.tools, src, tmp, small=small))
            return out, 0, os.path.getsize(out), "video/mp4"
        mime = _video_mime(orig[0]) if not motion else "video/mp4"
        return orig[0], orig[1], orig[2], mime


def _video_mime(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    return {".webm": "video/webm", ".mkv": "video/x-matroska",
            ".mov": "video/quicktime"}.get(ext, "video/mp4")
