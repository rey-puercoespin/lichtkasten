# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Videos: Codec prüfen, Motion-Video herauslösen, bei Bedarf umkodieren.

Pixel-Motion-Photos enthalten oft HEVC/H.265, das Firefox unter Linux nicht
zuverlässig abspielt. Solche Videos werden einmalig nach H.264 umkodiert und
im Cache abgelegt. H.264-Videos werden unverändert ausgeliefert.
"""

from __future__ import annotations

import json
import shutil
import subprocess

BROWSER_SAFE = {"h264", "vp8", "vp9", "av1"}


class Tools:
    def __init__(self, transcode: str = "auto"):
        self.ffmpeg = shutil.which("ffmpeg")
        self.ffprobe = shutil.which("ffprobe")
        self.transcode = transcode  # auto | always | never
        self.encoder = self._pick_encoder()

    def _pick_encoder(self) -> str | None:
        """Bevorzugt libx264 (Gentoo: USE=x264), sonst libopenh264."""
        if not self.ffmpeg:
            return None
        try:
            out = subprocess.run([self.ffmpeg, "-hide_banner", "-encoders"],
                                 capture_output=True, text=True, timeout=20).stdout
        except (OSError, subprocess.SubprocessError):
            return None
        for enc in ("libx264", "libopenh264"):
            if f" {enc} " in out:
                return enc
        return None

    @property
    def available(self) -> bool:
        return bool(self.ffmpeg and self.ffprobe)


def probe(tools: Tools, path: str) -> dict:
    """Liefert {codec, width, height, duration, fps, frames} des ersten Videostroms."""
    if not tools.ffprobe:
        return {}
    r = subprocess.run(
        [tools.ffprobe, "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=codec_name,width,height,nb_frames,avg_frame_rate,duration"
         ":stream_side_data=rotation:format=duration",
         "-of", "json", path],
        capture_output=True, timeout=30)
    if r.returncode != 0:
        return {}
    try:
        data = json.loads(r.stdout)
    except ValueError:
        return {}
    st = (data.get("streams") or [{}])[0]
    out = {"codec": st.get("codec_name"), "width": st.get("width"), "height": st.get("height")}
    dur = st.get("duration") or (data.get("format") or {}).get("duration")
    try:
        out["duration"] = round(float(dur), 3)
    except (TypeError, ValueError):
        pass
    try:
        n, d = (st.get("avg_frame_rate") or "0/1").split("/")
        if float(d):
            out["fps"] = round(float(n) / float(d), 2)
    except ValueError:
        pass
    if str(st.get("nb_frames", "")).isdigit():
        out["frames"] = int(st["nb_frames"])
    for sd in st.get("side_data_list") or []:
        if "rotation" in sd:
            out["rotation"] = sd["rotation"]
    return {k: v for k, v in out.items() if v is not None}


def needs_transcode(tools: Tools, codec: str | None) -> bool:
    if not tools.encoder or tools.transcode == "never":
        return False
    if tools.transcode == "always":
        return True
    return codec not in BROWSER_SAFE


def extract(src: str, offset: int, length: int, dst: str) -> None:
    """Kopiert den eingebetteten MP4-Teil eines Motion Photos in eine Datei."""
    with open(src, "rb") as fi, open(dst, "wb") as fo:
        fi.seek(offset)
        remaining = length
        while remaining > 0:
            chunk = fi.read(min(1 << 20, remaining))
            if not chunk:
                break
            fo.write(chunk)
            remaining -= len(chunk)


def transcode_h264(tools: Tools, src: str, dst: str, small: bool = False) -> None:
    """Umkodieren nach H.264/AAC, browserfreundlich (faststart, yuv420p).

    small=True: Datensparmodus – höchstens 720 px hoch, stärkere Kompression.
    """
    if small:
        quality = (["-preset", "veryfast", "-crf", "30", "-maxrate", "1500k", "-bufsize", "3000k"]
                   if tools.encoder == "libx264" else ["-b:v", "1200k"])
        scale = ["-vf", "scale=-2:'min(720,ih)'"]
    else:
        quality = (["-preset", "veryfast", "-crf", "23"] if tools.encoder == "libx264"
                   else ["-b:v", "6M"])
        scale = []
    cmd = [tools.ffmpeg, "-v", "error", "-y", "-i", src,
           "-map", "0:v:0", "-map", "0:a?",
           "-c:v", tools.encoder, *quality, *scale,
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k" if small else "128k",
           "-movflags", "+faststart", "-f", "mp4", dst]
    subprocess.run(cmd, check=True, capture_output=True, timeout=600)
