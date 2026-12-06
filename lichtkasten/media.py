# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Erkennung und Beschreibung einer Mediendatei.

Erkannte Arten (``kind``):
  photo   – normales Foto
  motion  – Motion Photo (JPEG + angehängtes MP4)
  pano    – Panorama / Photo Sphere mit bekannter Geometrie (GPano-XMP oder
            Hugin-Angaben; equirektangular, zylindrisch oder Mercator)
  wide    – sehr breites Bild ohne solche Angaben (flache Ansicht)

Breite Bilder ohne Geometrie bekommen zusätzlich ``pano_guess``: eine
geschätzte Geometrie (zylindrisch). Ob sie in 3D gezeigt wird, entscheidet die
Oberfläche (Einstellung). ``pano_guess.hint`` = es gibt Hinweise, dass es ein
Panorama ist (Dateiname PANO_…, Samsung-Panorama-Kennung).

Neuere Pixel-Handys (ab Pixel 8) schreiben bei Panoramen kein GPano mehr,
sondern nur ``GCamera:SpecialTypeID = …SpecialType-PANORAMA`` im Extended XMP.
Solche Panoramen gelten als ``pano`` mit einer an echten Aufnahmen
vermessenen Geometrie (``estimated``). Serienaufnahmen (Dateiname ``.MC.``)
tragen in ``GCamera:GFileMetadata`` (Protobuf) eine gemeinsame Serien-ID
und das Aufnahmefenster; sie erscheinen als ``series``.
  video   – eigenständige Videodatei

Ein Motion Photo kann zugleich ein Panorama sein; dann ist ``kind`` =
"pano" und zusätzlich ``motion`` gesetzt.
"""

from __future__ import annotations

import base64
import math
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
HINT_RATIO = 1.8  # mit Panorama-Hinweis (Dateiname, Hersteller) reicht ein kleineres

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


# Hugin schreibt in den EXIF-Kommentar z. B. "Projection: Cylindrical (1)\nFOV: 155 x 37"
HUGIN_PROJ = {1: "cylindrical", 2: "equirectangular", 5: "mercator"}
_HUGIN_PROJ_RE = re.compile(r"Projection:\s*[^\n(]*\((\d+)\)")
_HUGIN_FOV_RE = re.compile(r"FOV:\s*([\d.]+)\s*x\s*([\d.]+)")
_PANO_NAME = re.compile(r"(^|[_\-. ])(pano|panorama|panoramic)([_\-. \d]|$)", re.I)


def _vert(projection: str, angle: float) -> float:
    """Senkrechte Bildkoordinate (in Radiant-Einheiten der Breite) zu einem Höhenwinkel."""
    if projection == "cylindrical":
        return math.tan(angle)
    if projection == "mercator":
        return math.log(math.tan(math.pi / 4 + angle / 2))
    return angle


def _angle(projection: str, y: float) -> float:
    if projection == "cylindrical":
        return math.atan(y)
    if projection == "mercator":
        return 2 * math.atan(math.exp(y)) - math.pi / 2
    return y


def strip_geometry(projection: str, hfov: float, img_w: int, img_h: int, **extra) -> dict | None:
    """Geometrie eines Panoramastreifens mit Horizont in der Bildmitte.

    hfov in Grad; die Höhe ergibt sich aus der Projektion und dem Seitenverhältnis.
    """
    if not img_w or not img_h or hfov <= 0:
        return None
    hfov = min(hfov, 360.0)
    if hfov >= 350:  # fast rundum: als geschlossenen Ring zeigen
        hfov = 360.0
    half = img_h / 2 * math.radians(hfov) / img_w
    top = min(89.9, math.degrees(_angle(projection, half)))
    r = lambda v: round(v, 3)
    g = {
        "projection": projection,
        "full": hfov >= 360 and top >= 89.5,
        "hfov": r(hfov), "vfov": r(2 * top),
        "yaw_min": r(-hfov / 2), "yaw_max": r(hfov / 2),
        "pitch_min": r(-top), "pitch_max": r(top),
        "init_yaw": 0.0, "init_pitch": 0.0,
        "pose_heading": None, "pose_pitch": None, "pose_roll": None,
        "heading": None, "photosphere": False,
        "crop": [0, 0, img_w, img_h], "full_size": [img_w, img_h],
    }
    g.update(extra)
    return g


def hugin_geometry(comment: str | None, img_w: int, img_h: int) -> dict | None:
    """Geometrie aus dem Kommentar, den Hugin in das Panorama schreibt.

    Hugin nennt den Bildwinkel vor dem Zuschneiden. Wurde nur in einer Richtung
    zugeschnitten, passt das Seitenverhältnis nicht mehr dazu – dann gilt die
    knappere Richtung.
    """
    if not comment:
        return None
    # manche Hugin-Versionen schreiben Zeilenumbrüche als "&\#xa;" bzw. "&#xa;"
    comment = re.sub(r"&\\?#x[aA];", "\n", comment)
    mp, mf = _HUGIN_PROJ_RE.search(comment), _HUGIN_FOV_RE.search(comment)
    if not mp or not mf:
        return None
    proj = HUGIN_PROJ.get(int(mp[1]))
    hfov, vfov = float(mf[1]), float(mf[2])
    if not proj or not (0 < hfov <= 360 and 0 < vfov <= 180) or not img_h:
        return None
    # horizontaler Bildwinkel, der bei der vollen Höhe zum Seitenverhältnis passt
    span = 2 * _vert(proj, math.radians(min(vfov, 179) / 2))
    hfov = min(hfov, math.degrees(span * img_w / img_h))
    return strip_geometry(proj, hfov, img_w, img_h, source="hugin")


def _samsung_panorama(path: str, size: int) -> bool:
    """Samsung-Kameras hängen einen „SEFT“-Block an; Panoramen enthalten dort
    einen Eintrag „Panorama_Shot_Info“ (ohne Winkelangaben)."""
    try:
        with open(path, "rb") as f:
            n = min(size, 256 * 1024)
            f.seek(size - n)
            tail = f.read(n)
    except OSError:
        return False
    return b"Panorama_Shot_Info" in tail


_CAMERA_MAKERS = re.compile(r"(canon|nikon|fujifilm|olympus|om digital|panasonic|pentax|ricoh|leica"
                            r"|sigma|hasselblad|minolta|konica|kodak|casio|gopro|dji|sony)")


def _is_camera(make: str | None, model: str | None) -> bool:
    """Bekannter Kamerahersteller? Ohne Angabe gilt: Handy (heute der Normalfall)."""
    m = (make or "").strip().lower()
    if not _CAMERA_MAKERS.match(m):
        return False
    # Sony baut auch Handys (Xperia)
    return not (m.startswith("sony") and re.match(r"(XQ-|SO-|SOG|SOV|[A-Z]\d{4}$)", model or ""))


def guess_geometry(img_w: int, img_h: int, focal35: float | None, phone: bool, **extra) -> dict | None:
    """Schätzung für Panoramen ohne Geometrie-Angaben.

    Gemessen an Pixel-Panoramen (Abgleich mit einem normalen Foto derselben
    Szene): Die Bildhöhe umfasst etwa 95 % des Bildwinkels einer
    Einzelaufnahme, und der Winkel wächst gleichmäßig mit der Bildbreite.
    Handy-Panoramen werden hochkant aufgenommen (lange Seite, 36 mm im
    Kleinbildäquivalent), Kamera-Panoramen meist quer (kurze Seite, 24 mm).
    """
    side = 36 if phone else 24
    f35 = focal35 if focal35 and 8 <= focal35 <= 400 else (24 if phone else 35)
    vfov = math.degrees(2 * math.atan(side / 2 / f35)) * 0.95
    hfov = vfov * img_w / img_h
    return strip_geometry("equirectangular", hfov, img_w, img_h, estimated=True, **extra)


# ------------------------------------------------------------------ Pixel (ab Pixel 8)

def special_types(ext_xmp: bytes | None) -> set[str]:
    """``GCamera:SpecialTypeID``-Werte, z. B. {"PANORAMA"} (stehen im Extended XMP)."""
    if not ext_xmp or b"SpecialType" not in ext_xmp:
        return set()
    return {m.decode() for m in re.findall(rb"SpecialType-([A-Z0-9_]+)", ext_xmp)}


def _pb_fields(b: bytes):
    """Minimaler Protobuf-Leser: liefert (Feldnummer, Wert) – Wert ist int oder bytes."""
    i, n = 0, len(b)

    def varint():
        nonlocal i
        r = shift = 0
        while True:
            if i >= n:
                raise ValueError("protobuf: truncated")
            c = b[i]; i += 1
            r |= (c & 0x7F) << shift; shift += 7
            if c < 0x80:
                return r
    while i < n:
        key = varint()
        f, t = key >> 3, key & 7
        if t == 0:
            yield f, varint()
        elif t == 2:
            ln = varint()
            if i + ln > n:
                raise ValueError("protobuf: truncated")
            yield f, b[i:i + ln]; i += ln
        elif t == 5:
            i += 4
        elif t == 1:
            i += 8
        else:
            raise ValueError("protobuf: unknown wire type")


def _pb_get(b: bytes, *path):
    """Wert entlang eines Feldpfads, z. B. (5, 4, 4)."""
    for k, f in enumerate(path):
        for num, val in _pb_fields(b):
            if num == f:
                b = val
                break
        else:
            return None
        if k < len(path) - 1 and not isinstance(b, bytes):
            return None
    return b


def series_info(gfile_metadata: str | None) -> dict | None:
    """Serien-ID und Aufnahmefenster aus ``GCamera:GFileMetadata`` (Pixel, Dateien ``.MC.``)."""
    if not gfile_metadata:
        return None
    try:
        raw = base64.b64decode(gfile_metadata, validate=False)
        gid = _pb_get(raw, 4)
        if not isinstance(gid, bytes) or not 8 <= len(gid) <= 32:
            return None
        out = {"id": gid.hex()}
        for key, fld in (("start", 4), ("end", 5)):
            ts = _pb_get(raw, 5, 4, fld, 1)
            if isinstance(ts, int) and 1e9 < ts < 1e10:
                out[key] = datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")
        return out
    except (ValueError, TypeError):
        return None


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
    hdr = jpeg.read_header_path(path, want_extended=True)
    info["width"], info["height"] = hdr.width, hdr.height
    ex = exif_mod.parse(hdr.exif)
    _apply_exif(info, ex)
    x = xmp_mod.parse(hdr.xmp)
    special = special_types(hdr.extended_xmp())

    info["kind"] = "photo"
    if x.get("hdrgm:Version") or any(i.get("Semantic") == "GainMap" for i in x.container):
        info["ultrahdr"] = True

    motion = locate_motion(path, x, info["size"])
    if motion:
        info["kind"] = "motion"
        info["motion"] = motion

    # Panorama: Breite/Höhe des gespeicherten Bildes (vor EXIF-Drehung)
    pano = pano_geometry(x, hdr.width, hdr.height)
    if not pano and ex.get("orientation", 1) < 5:
        pano = hugin_geometry(ex.get("comment"), hdr.width, hdr.height)
    if not pano and "PANORAMA" in special and ex.get("orientation", 1) < 5 \
            and hdr.width > hdr.height and info["kind"] == "photo":
        # Pixel ab 8: ausdrücklich als Panorama gekennzeichnet, aber ohne Winkel
        pano = guess_geometry(hdr.width, hdr.height, ex.get("focal35"), True, source="pixel")
    if not pano and ex.get("orientation", 1) < 5 and info["kind"] == "photo" \
            and hdr.width >= HINT_RATIO * hdr.height:
        # keine Geometrie: Schätzung anbieten (die Oberfläche entscheidet)
        samsung = (ex.get("make") or "").lower().startswith("samsung") \
            and _samsung_panorama(path, info["size"])
        named = bool(_PANO_NAME.search(os.path.splitext(info["name"])[0]))
        gpano = bool(x.get("GPano:UsePanoramaViewer") or x.get("GPano:ProjectionType"))
        hugin = (ex.get("software") or "").lower().startswith("hugin")
        hint = samsung or named or gpano or hugin
        if hint or hdr.width >= WIDE_RATIO * hdr.height:
            phone = samsung or named or not _is_camera(ex.get("make"), ex.get("model"))
            info["pano_guess"] = guess_geometry(hdr.width, hdr.height, ex.get("focal35"), phone,
                                                hint=hint, source="samsung" if samsung else "name" if named else "wide")
    if ".MC." in info["name"].upper() or special & {"MAGIC_CAPTURE"}:
        series = series_info(x.get("GCamera:GFileMetadata"))
        if series:
            info["series"] = series
    if pano:
        info["kind"] = "pano"
        info["pano"] = pano
        if pano.get("heading") is not None and "gps" in info:
            info["gps"].setdefault("direction", pano["heading"])
