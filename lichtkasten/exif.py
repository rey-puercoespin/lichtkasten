# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""EXIF-Auswertung mit Pillow (nur die Felder, die der Betrachter braucht)."""

from __future__ import annotations

import math
import re
from datetime import datetime, timedelta, timezone

from PIL import Image

IFD_EXIF = 0x8769
IFD_GPS = 0x8825

T_MAKE, T_MODEL, T_ORIENT, T_DATETIME = 0x010F, 0x0110, 0x0112, 0x0132
T_EXPOSURE, T_FNUMBER, T_ISO = 0x829A, 0x829D, 0x8827
T_DTO, T_OFFSET_DTO, T_SUBSEC_DTO = 0x9003, 0x9011, 0x9291
T_FOCAL, T_FOCAL35, T_LENS = 0x920A, 0xA405, 0xA434
T_DESCRIPTION, T_SOFTWARE, T_USERCOMMENT = 0x010E, 0x0131, 0x9286


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return f if math.isfinite(f) else None


def _dms(v, ref) -> float | None:
    try:
        d, m, s = (float(x) for x in v)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    val = d + m / 60 + s / 3600
    if not math.isfinite(val) or abs(val) > 180:
        return None
    if isinstance(ref, bytes):
        ref = ref.decode(errors="ignore")
    if ref and ref.strip().upper() in ("S", "W"):
        val = -val
    return val


def _str(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, bytes):
        v = v.decode(errors="ignore")
    v = str(v).strip("\x00 ").strip()
    return v or None


def _comment(v) -> str | None:
    """EXIF-UserComment: 8 Byte Zeichensatz-Kennung, dann Text (ASCII oder UTF-16)."""
    if v is None:
        return None
    if isinstance(v, str):
        return _str(v)
    code, body = bytes(v[:8]), bytes(v[8:])
    if code.startswith(b"UNICODE"):
        le, be = body.decode("utf-16-le", "ignore"), body.decode("utf-16-be", "ignore")
        text = le if sum(c.isascii() for c in le) >= sum(c.isascii() for c in be) else be
    elif code.startswith((b"ASCII", b"\x00\x00\x00\x00")) or not code.strip(b"\x00"):
        text = body.decode("utf-8", "ignore")
    else:  # ohne Kennung geschrieben
        text = bytes(v).decode("utf-8", "ignore")
    return _str(text)


def parse_datetime(dt: str | None, subsec: str | None = None,
                   offset: str | None = None) -> str | None:
    """EXIF-Datum -> ISO-8601 (mit Zeitzone, falls bekannt)."""
    if not dt:
        return None
    try:
        d = datetime.strptime(dt.strip()[:19], "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None
    if subsec and subsec.strip().isdigit():
        d = d.replace(microsecond=int(subsec.strip()[:6].ljust(6, "0")))
    if offset:
        m = re.fullmatch(r"([+-])(\d\d):(\d\d)", offset.strip())
        if m:
            delta = timedelta(hours=int(m[2]), minutes=int(m[3]))
            d = d.replace(tzinfo=timezone(delta if m[1] == "+" else -delta))
    return d.isoformat()


def parse(raw: bytes | None) -> dict:
    """Rohen EXIF-Block auswerten. Liefert ein schlankes dict."""
    out: dict = {"orientation": 1}
    if not raw:
        return out
    ex = Image.Exif()
    try:
        ex.load(raw)
    except Exception:
        return out
    try:
        sub = ex.get_ifd(IFD_EXIF)
    except Exception:
        sub = {}
    try:
        gps = ex.get_ifd(IFD_GPS)
    except Exception:
        gps = {}

    o = ex.get(T_ORIENT)
    out["orientation"] = o if isinstance(o, int) and 1 <= o <= 8 else 1
    out["make"] = _str(ex.get(T_MAKE))
    out["model"] = _str(ex.get(T_MODEL))
    out["lens"] = _str(sub.get(T_LENS))
    out["taken"] = parse_datetime(
        _str(sub.get(T_DTO)) or _str(ex.get(T_DATETIME)),
        _str(sub.get(T_SUBSEC_DTO)),
        _str(sub.get(T_OFFSET_DTO)),
    )
    out["exposure"] = _num(sub.get(T_EXPOSURE))
    out["fnumber"] = _num(sub.get(T_FNUMBER))
    iso = sub.get(T_ISO)
    out["iso"] = int(iso[0] if isinstance(iso, tuple) else iso) if iso else None
    out["focal"] = _num(sub.get(T_FOCAL))
    out["focal35"] = _num(sub.get(T_FOCAL35))
    out["software"] = _str(ex.get(T_SOFTWARE))
    # Freitext; Hugin schreibt hier Projektion und Bildwinkel hinein
    out["comment"] = "\n".join(filter(None, (_comment(sub.get(T_USERCOMMENT)), _str(ex.get(T_DESCRIPTION))))) or None

    if gps:
        lat = _dms(gps.get(2), gps.get(1))
        lon = _dms(gps.get(4), gps.get(3))
        if lat is not None and lon is not None and abs(lat) <= 90 \
                and not (lat == 0 and lon == 0):
            g = {"lat": round(lat, 7), "lon": round(lon, 7)}
            # Aus einem Video gewonnene Standbilder (Android "MediaMetadataRetriever",
            # z. B. Pixel-Serienaufnahmen .MC.): Höhe, Richtung und Zeit sind Platzhalter
            method = _comment(gps.get(27)) or ""
            placeholder = "MediaMetadataRetriever" in method or str(gps.get(29) or "").startswith("1970")
            alt = None if placeholder else _num(gps.get(6))
            if alt is not None:
                if gps.get(5) in (1, b"\x01"):
                    alt = -alt
                g["alt"] = round(alt, 1)
            direction = None if placeholder else _num(gps.get(17))
            if direction is not None:
                g["direction"] = round(direction % 360, 1)
            out["gps"] = g
    return {k: v for k, v in out.items() if v is not None}
