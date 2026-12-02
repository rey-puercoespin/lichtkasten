# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Erkennung und Beschreibung einer Mediendatei.

Erkannte Arten (``kind``):
  photo   – normales Foto
  motion  – Motion Photo (JPEG + angehängtes MP4)
  pano    – Panorama / Photo Sphere (equirektangular, ggf. nur Segment)
  wide    – sehr breites Bild ohne GPano-Daten (flache Panorama-Ansicht)
  video   – eigenständige Videodatei

Ein Motion Photo kann zugleich ein Panorama sein; dann ist ``kind`` =
"pano" und zusätzlich ``motion`` gesetzt.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone

from PIL import Image

from . import exif as exif_mod
from . import jpeg, xmp as xmp_mod

JPEG_EXT = {".jpg", ".jpeg"}
IMAGE_EXT = JPEG_EXT | {".png", ".webp", ".gif", ".avif"}
VIDEO_EXT = {".mp4", ".m4v", ".webm", ".mov", ".mkv"}
MEDIA_EXT = IMAGE_EXT | VIDEO_EXT

WIDE_RATIO = 2.5  # ab diesem Seitenverhältnis gilt ein Bild ohne GPano als "wide"

_PXL_NAME = re.compile(r"(?:PXL|IMG|VID|MVIMG)_(\d{8})_(\d{6})(\d{0,3})")


def is_media(name: str) -> bool:
    return os.path.splitext(name)[1].lower() in MEDIA_EXT and not name.startswith(".")


def date_from_filename(name: str) -> str | None:
    """Pixel-Dateinamen enthalten die Aufnahmezeit in UTC."""
    m = _PXL_NAME.search(name)
    if not m:
        return None
    try:
        d = datetime.strptime(m[1] + m[2], "%Y%m%d%H%M%S")
    except ValueError:
        return None
    if m[3]:
        d = d.replace(microsecond=int(m[3].ljust(3, "0")) * 1000)
    prefix = name[:3].upper()
    if prefix == "PXL":
        d = d.replace(tzinfo=timezone.utc)
    return d.isoformat()


# --------------------------------------------------------------- Motion Photo

_MP4_BRANDS = (b"isom", b"iso5", b"iso6", b"mp41", b"mp42", b"avc1", b"qt  ")

def _is_mp4_at(f, offset: int) -> bool:
    if offset < 0:
        return False
    f.seek(offset)
    head = f.read(8)
    return len(head) == 8 and head[4:8] == b"ftyp"


def locate_motion(path: str, x: xmp_mod.Xmp, size: int) -> dict | None:
    """Findet das eingebettete Video. Liefert {offset, length, ts_us} oder None."""
    candidates: list[int] = []
    ts = None

    if x.get_bool("GCamera:MotionPhoto"):
        ts = x.get_int("GCamera:MotionPhotoPresentationTimestampUs")
        items = x.container
        # 1) Video ist üblicherweise das letzte Element -> Größe - Länge
        for it in items:
            if it.get("Semantic") == "MotionPhoto":
                try:
                    length = int(it.get("Length", "0"))
                except ValueError:
                    length = 0
                if length > 0:
                    candidates.append(size - length)
        # 2) Allgemein: alle Nicht-Primär-Elemente liegen hintereinander am Ende
        try:
            tail = [(it, int(it.get("Length", "0")), int(it.get("Padding", "0") or 0))
                    for it in items if it.get("Semantic") != "Primary"]
            pos = size - sum(l + p for _, l, p in tail)
            for it, l, p in tail:
                if it.get("Semantic") == "MotionPhoto":
                    candidates.append(pos)
                pos += l + p
        except ValueError:
            pass
    if x.get_bool("GCamera:MicroVideo"):  # älteres Format (MVIMG_)
        off = x.get_int("GCamera:MicroVideoOffset")
        if off:
            candidates.append(size - off)
        ts = ts or x.get_int("GCamera:MicroVideoPresentationTimestampUs")

    if not candidates:
        return None
    with open(path, "rb") as f:
        for c in dict.fromkeys(candidates):
            if _is_mp4_at(f, c):
                return {"offset": c, "length": size - c, "ts_us": ts if ts and ts > 0 else None}
        # 3) Notlösung: im letzten Teil der Datei nach "ftyp" suchen
        scan = min(size, 64 * 1024 * 1024)
        f.seek(size - scan)
        blob = f.read(scan)
        i = blob.find(b"ftyp")
        while i != -1:
            off = size - scan + i - 4
            if off > 0 and blob[i + 4:i + 8] in _MP4_BRANDS:
                return {"offset": off, "length": size - off, "ts_us": ts if ts and ts > 0 else None}
            i = blob.find(b"ftyp", i + 4)
    return None


# ------------------------------------------------------------------ Panorama

def pano_geometry(x: xmp_mod.Xmp, img_w: int, img_h: int) -> dict | None:
    """Berechnet den Kugelausschnitt aus den GPano-Angaben.

    Winkel im Koordinatensystem des Viewers:
      yaw   0° = Mitte der vollen Kugel, positiv nach rechts, −180…180
      pitch 0° = Horizont, positiv nach oben, −90…90
    """
    proj = (x.get("GPano:ProjectionType") or "").lower()
    if proj != "equirectangular":
        return None
    cw = x.get_int("GPano:CroppedAreaImageWidthPixels") or img_w
    ch = x.get_int("GPano:CroppedAreaImageHeightPixels") or img_h
    fw = x.get_int("GPano:FullPanoWidthPixels") or cw
    fh = x.get_int("GPano:FullPanoHeightPixels") or ch
    left = x.get_int("GPano:CroppedAreaLeftPixels", 0) or 0
    top = x.get_int("GPano:CroppedAreaTopPixels", 0) or 0
    if min(cw, ch, fw, fh) <= 0:
        return None

    yaw_min = left / fw * 360 - 180
    yaw_max = (left + cw) / fw * 360 - 180
    pitch_max = 90 - top / fh * 180
    pitch_min = 90 - (top + ch) / fh * 180
    hfov = yaw_max - yaw_min
    vfov = pitch_max - pitch_min

    init_yaw = (yaw_min + yaw_max) / 2
    ivh = x.get_float("GPano:InitialViewHeadingDegrees")
    if ivh is not None:  # in Panorama-Koordinaten (0 = linker Rand der vollen Kugel)
        cand = ((ivh - 180 + 180) % 360) - 180
        if yaw_min <= cand <= yaw_max:
            init_yaw = cand
    init_pitch = x.get_float("GPano:InitialViewPitchDegrees", 0.0) or 0.0
    init_pitch = max(pitch_min, min(pitch_max, init_pitch))

    pose = x.get_float("GPano:PoseHeadingDegrees")
    heading = None  # Kompassrichtung der Ausschnittmitte
    if pose is not None:
        heading = round((pose + (yaw_min + yaw_max) / 2) % 360, 1)

    r = lambda v: round(v, 3)
    return {
        "projection": "equirectangular",
        "full": hfov >= 359.5 and vfov >= 179.5,
        "hfov": r(hfov), "vfov": r(vfov),
        "yaw_min": r(yaw_min), "yaw_max": r(yaw_max),
        "pitch_min": r(pitch_min), "pitch_max": r(pitch_max),
        "init_yaw": r(init_yaw), "init_pitch": r(init_pitch),
        "pose_heading": pose, "pose_pitch": x.get_float("GPano:PosePitchDegrees"),
        "pose_roll": x.get_float("GPano:PoseRollDegrees"),
        "heading": heading,
        "photosphere": x.get_bool("GPano:IsPhotosphere"),
        "crop": [left, top, cw, ch], "full_size": [fw, fh],
    }


# ------------------------------------------------------------------ Analyse

def analyze(path: str) -> dict:
    """Beschreibt eine Datei. Wirft nie; Fehler landen in ``error``."""
    name = os.path.basename(path)
    st = os.stat(path)
    ext = os.path.splitext(name)[1].lower()
    info: dict = {"name": name, "size": st.st_size, "mtime": int(st.st_mtime)}

    if ext in VIDEO_EXT:
        info["kind"] = "video"
        info["taken"] = date_from_filename(name) or _mtime_iso(st.st_mtime)
        return info

    try:
        if ext in JPEG_EXT:
            _analyze_jpeg(path, info)
        else:
            with Image.open(path) as im:
                info["width"], info["height"] = im.size
                ex = exif_mod.parse(im.info.get("exif"))
                _apply_exif(info, ex)
            info["kind"] = "photo"
    except Exception as e:  # beschädigte Datei o. Ä.
        info["kind"] = "photo"
        info["error"] = str(e)

    if not info.get("taken"):
        info["taken"] = date_from_filename(name) or _mtime_iso(st.st_mtime)
        info["taken_source"] = "filename" if date_from_filename(name) else "mtime"

    w, h = info.get("width", 0), info.get("height", 0)
    if info["kind"] == "photo" and h and w / h >= WIDE_RATIO:
        info["kind"] = "wide"
    return info


def _mtime_iso(t: float) -> str:
    return datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds")


def _apply_exif(info: dict, ex: dict) -> None:
    o = ex.get("orientation", 1)
    if o in (5, 6, 7, 8):  # 90°-Drehung -> Anzeige-Breite/Höhe tauschen
        info["width"], info["height"] = info.get("height", 0), info.get("width", 0)
    info["orientation"] = o
    if ex.get("taken"):
        info["taken"] = ex["taken"]
    if ex.get("gps"):
        info["gps"] = ex["gps"]
    cam = {k: ex[k] for k in ("make", "model", "lens", "exposure", "fnumber", "iso",
                              "focal", "focal35") if ex.get(k) is not None}
    if cam:
        info["camera"] = cam


def _analyze_jpeg(path: str, info: dict) -> None:
    hdr = jpeg.read_header_path(path)
    info["width"], info["height"] = hdr.width, hdr.height
    _apply_exif(info, exif_mod.parse(hdr.exif))
    x = xmp_mod.parse(hdr.xmp)

    info["kind"] = "photo"
    if x.get("hdrgm:Version") or any(i.get("Semantic") == "GainMap" for i in x.container):
        info["ultrahdr"] = True

    motion = locate_motion(path, x, info["size"])
    if motion:
        info["kind"] = "motion"
        info["motion"] = motion

    # Panorama: Breite/Höhe des gespeicherten Bildes (vor EXIF-Drehung)
    pano = pano_geometry(x, hdr.width, hdr.height)
    if pano:
        info["kind"] = "pano"
        info["pano"] = pano
        if pano.get("heading") is not None and "gps" in info:
            info["gps"].setdefault("direction", pano["heading"])
