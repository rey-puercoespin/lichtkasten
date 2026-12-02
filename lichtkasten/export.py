# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Export: bestes Einzelbild aus einem Motion Photo, Standbild, Video, Originalkopie.

Die Originaldatei wird nie verändert. Geschrieben wird nur in den Zielordner,
den der Benutzer ausdrücklich angibt; vorhandene Dateien werden nie
überschrieben (Name wird um _1, _2 … ergänzt).
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess

from PIL import Image

from . import jpeg, video

MAX_FRAMES_IN_STRIP = 120
STRIP_HEIGHT = 96


class ExportError(ValueError):
    pass


# ------------------------------------------------------------------ Einzelbilder

def frame_times(tools: video.Tools, mp4: str) -> list[float]:
    """Zeitstempel (Sekunden) aller Einzelbilder des ersten Videostroms."""
    r = subprocess.run(
        [tools.ffprobe, "-v", "error", "-select_streams", "v:0",
         "-show_entries", "frame=best_effort_timestamp_time", "-of", "csv=p=0", mp4],
        capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise ExportError("frames could not be read")
    times = []
    for line in r.stdout.split():
        try:
            times.append(round(float(line.strip(",")), 6))
        except ValueError:
            pass
    return sorted(set(times))


def build_strip(tools: video.Tools, mp4: str, n_frames: int, step: int, dst: str) -> None:
    """Filmstreifen: alle (bzw. jedes step-te) Einzelbild nebeneinander in einem JPEG."""
    count = (n_frames + step - 1) // step
    vf = f"select='not(mod(n\\,{step}))',scale=-2:{STRIP_HEIGHT},tile={count}x1"
    subprocess.run([tools.ffmpeg, "-v", "error", "-y", "-i", mp4, "-vf", vf,
                    "-fps_mode", "passthrough", "-frames:v", "1", "-q:v", "4", "-f", "image2", dst],
                   check=True, capture_output=True, timeout=120)


def frames_info(library, rel: str) -> dict:
    """Liefert Zeitstempel der Einzelbilder und den Filmstreifen (beides zwischengespeichert)."""
    tools = library.tools
    if not tools.available:
        raise ExportError("ffmpeg/ffprobe missing")
    raw, info, m = library.motion_raw(rel)
    cache = library.cache
    key = cache.key(raw, info["size"], info["mtime"], "frames", "v1")

    def make_json(tmp):
        times = frame_times(tools, raw)
        if not times:
            raise ExportError("video contains no frames")
        step = max(1, -(-len(times) // MAX_FRAMES_IN_STRIP))
        with open(tmp, "w") as f:
            json.dump({"times": times, "step": step}, f)

    meta_path = cache.get_or_create("frames", key, ".json", make_json)
    with open(meta_path) as f:
        meta = json.load(f)
    strip = cache.get_or_create("frames", key, ".jpg",
                                lambda tmp: build_strip(tools, raw, len(meta["times"]), meta["step"], tmp))
    with Image.open(strip) as im:
        sw, sh = im.size
    shown = meta["times"][::meta["step"]]
    still = (m.get("ts_us") or 0) / 1e6
    return {
        "times": meta["times"], "strip_times": shown, "tile_w": sw / max(1, len(shown)), "tile_h": sh,
        "still_t": still if m.get("ts_us") else None, "strip_key": key,
    }


def strip_path(library, key: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{40}", key):
        raise ExportError("invalid")
    p = library.cache.path("frames", key, ".jpg")
    if not os.path.isfile(p):
        raise ExportError("film strip not found")
    return p


# ------------------------------------------------------------------ Hilfen

def _exif_for_export(src_path: str) -> bytes | None:
    """EXIF des Originals übernehmen (Datum, GPS, Kamera), Ausrichtung auf normal."""
    with open(src_path, "rb") as f:
        try:
            hdr = jpeg.read_header(f)
        except jpeg.NotAJpeg:
            return None
    if not hdr.exif:
        return None
    ex = Image.Exif()
    try:
        ex.load(hdr.exif)
        ex[0x0112] = 1  # Orientation
        # Vorschaubild im EXIF (IFD1) entfernen – passt nicht zum neuen Bild
        return ex.tobytes()
    except Exception:
        return None


def _unique(path: str) -> str:
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{stem}_{i}{ext}"):
        i += 1
    return f"{stem}_{i}{ext}"


def _safe_name(name: str, ext: str) -> str:
    name = os.path.basename(name.strip()).replace("\x00", "")
    name = re.sub(r'[\\/:*?"<>|]', "_", name)
    if not name or name in (".", ".."):
        raise ExportError("invalid file name")
    if not name.lower().endswith(ext):
        name += ext
    return name


def target_dir(path: str) -> str:
    d = os.path.abspath(os.path.expanduser(path or ""))
    if not path:
        raise ExportError("no target folder given")
    try:
        os.makedirs(d, exist_ok=True)
    except OSError as e:
        raise ExportError(f"folder cannot be created: {e.strerror}") from e
    if not os.access(d, os.W_OK):
        raise ExportError("no write permission in the target folder")
    return d


# ------------------------------------------------------------------ Export

def export(library, rel: str, what: str, dest_dir: str, name: str, t: float | None = None,
           quality: int = 95) -> str:
    """Schreibt die gewünschte Datei und liefert ihren Pfad."""
    src, info = library.media_file(rel)
    d = target_dir(dest_dir)

    if what == "original":
        out = _unique(os.path.join(d, _safe_name(name, os.path.splitext(src)[1].lower())))
        shutil.copy2(src, out)
        return out

    if what == "video":
        raw, _, _ = library.motion_raw(rel)
        out = _unique(os.path.join(d, _safe_name(name, ".mp4")))
        shutil.copyfile(raw, out)
        shutil.copystat(src, out)
        return out

    if what == "still":
        # Hauptbild neu speichern (ohne angehängtes Video / Gain Map)
        with Image.open(src) as im:
            im.load()
            img = im.convert("RGB")
        exif = _exif_for_export(src)
        orient = info.get("orientation", 1)
        if orient != 1:
            from .imaging import _TRANSPOSE
            img = img.transpose(_TRANSPOSE[orient])
        img = _user_rotation(library, rel, img)
        return _save_jpeg(img, d, name, exif, quality, src)

    if what == "frame":
        if t is None or t < 0:
            raise ExportError("no time selected")
        raw, _, _ = library.motion_raw(rel)
        tools = library.tools
        if not tools.ffmpeg:
            raise ExportError("ffmpeg missing")
        # genaue Suche: -ss nach -i (dekodiert bis zum Zeitpunkt)
        r = subprocess.run([tools.ffmpeg, "-v", "error", "-i", raw, "-ss", f"{t:.6f}",
                            "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "pipe:1"],
                           capture_output=True, timeout=120)
        if r.returncode != 0 or not r.stdout:
            raise ExportError("frame could not be created")
        img = Image.open(io.BytesIO(r.stdout)).convert("RGB")
        img = _user_rotation(library, rel, img)
        return _save_jpeg(img, d, name, _exif_for_export(src), quality, src)

    raise ExportError("unknown export type")


def _user_rotation(library, rel, img):
    rot = library.rotations.get(rel.strip("/")) if library.rotations else 0
    if rot:
        from .imaging import rotate
        img = rotate(img, rot)
    return img


def _save_jpeg(img, d, name, exif, quality, src) -> str:
    out = _unique(os.path.join(d, _safe_name(name, ".jpg")))
    tmp = out + ".part"
    try:
        kw = {"quality": quality, "optimize": True}
        if exif:
            kw["exif"] = exif
        img.save(tmp, "JPEG", **kw)
        os.replace(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    st = os.stat(src)
    os.utime(out, (st.st_atime, st.st_mtime))  # Dateidatum wie das Original
    return out


def list_dirs(path: str | None, show_hidden: bool = False) -> dict:
    """Ordnerauswahl für den Export (Dateisystem des Servers)."""
    p = os.path.abspath(os.path.expanduser(path or "~"))
    exists = os.path.isdir(p)
    dirs = []
    try:
        for e in (os.scandir(p) if exists else ()):
            if (show_hidden or not e.name.startswith(".")) and e.is_dir():
                dirs.append(e.name)
    except OSError:
        pass
    dirs.sort(key=str.lower)
    parent = os.path.dirname(p)
    return {"path": p, "parent": parent if parent != p else None, "dirs": dirs, "exists": exists,
            "writable": exists and os.access(p, os.W_OK), "home": os.path.expanduser("~")}
