# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Vorschaubilder und verkleinerte Ansichten."""

from __future__ import annotations

import os
import subprocess

from PIL import Image, features

from . import media

HAS_WEBP = features.check("webp")

# Varianten: (max. Breite, max. Höhe)
# Die "-s"-Varianten sind für den Datensparmodus (Mobilfunk/VPN).
VARIANTS = {
    "thumb": (1440, 480),       # Galerie (Zeilenhöhe bis ~240 px bei HiDPI)
    "thumb-s": (720, 240),
    "preview": (2560, 2560),    # Vollbildansicht, auch fürs Tablet
    "preview-s": (1600, 1600),
    "pano": (8192, 4096),       # Textur für den Panorama-Viewer
    "pano-s": (4096, 2048),
}
QUALITY = {"thumb": 80, "thumb-s": 60, "preview": 88, "preview-s": 75, "pano": 88, "pano-s": 78}

_TRANSPOSE = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}


def output_format(variant: str) -> tuple[str, str, str]:
    """(Pillow-Format, Dateiendung, MIME-Typ)"""
    if variant.startswith("thumb") and HAS_WEBP:
        return "WEBP", ".webp", "image/webp"
    return "JPEG", ".jpg", "image/jpeg"


def render(src: str, dst: str, variant: str, orientation: int = 1, rot: int = 0) -> None:
    max_w, max_h = VARIANTS[variant]
    fmt, _, _ = output_format(variant)
    with Image.open(src) as im:
        rotated = (orientation in (5, 6, 7, 8)) != (rot in (90, 270))
        bw, bh = (max_h, max_w) if rotated else (max_w, max_h)
        if im.format == "JPEG":
            im.draft("RGB", (bw, bh))  # schnelles Dekodieren in 1/2, 1/4, 1/8
        im = im.convert("RGB") if im.mode not in ("RGB", "L") else im
        if orientation in _TRANSPOSE:
            im = im.transpose(_TRANSPOSE[orientation])
        if rot:
            im = rotate(im, rot)
        im.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
        q = QUALITY.get(variant, 85)
        if fmt == "WEBP":
            im.save(dst, "WEBP", quality=q, method=4)
        else:
            im.save(dst, "JPEG", quality=q, optimize=True, progressive=True)


def rotate(im, rot: int):
    """Im Uhrzeigersinn um 90/180/270 Grad drehen."""
    return im.transpose({90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180,
                         270: Image.Transpose.ROTATE_90}[rot])


def render_video_frame(src: str, dst: str, variant: str, ffmpeg: str,
                       at: float = 0.5) -> None:
    """Einzelbild aus einer Videodatei als Vorschaubild."""
    max_w, max_h = VARIANTS[variant]
    cmd = [ffmpeg, "-v", "error", "-y", "-ss", str(at), "-i", src, "-frames:v", "1",
           "-vf", f"scale='min({max_w},iw)':'min({max_h},ih)':force_original_aspect_ratio=decrease",
           "-f", "image2", "-c:v", "mjpeg", "-q:v", "3", dst]
    r = subprocess.run(cmd, capture_output=True, timeout=60)
    if r.returncode != 0 or not os.path.exists(dst) or not os.path.getsize(dst):
        # Video kürzer als "at" -> erstes Bild nehmen
        cmd[cmd.index("-ss") + 1] = "0"
        subprocess.run(cmd, check=True, capture_output=True, timeout=60)
    if variant.startswith("thumb") and HAS_WEBP:  # einheitlich als WebP ablegen
        with Image.open(dst) as im:
            im.load()
            im.save(dst, "WEBP", quality=80)


def is_video_kind(info: dict) -> bool:
    return info.get("kind") == "video" or info["name"].lower().endswith(tuple(media.VIDEO_EXT))
