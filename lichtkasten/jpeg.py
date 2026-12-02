# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Minimaler JPEG-Segment-Leser.

Liest nur den Dateikopf bis zum Start der Bilddaten (SOS) und liefert:
  * Bildgröße aus dem SOF-Segment (EXIF-Angaben sind bei manchen
    Pixel-Dateien 0 und daher unbrauchbar),
  * den rohen EXIF-Block,
  * das Standard-XMP-Paket,
  * die Extended-XMP-Teile (zusammengesetzt, nur auf Anfrage).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

XMP_SIG = b"http://ns.adobe.com/xap/1.0/\x00"
XMP_EXT_SIG = b"http://ns.adobe.com/xmp/extension/\x00"
EXIF_SIG = b"Exif\x00\x00"

# SOF-Marker (ohne DHT C4, JPG C8, DAC CC)
_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


class NotAJpeg(ValueError):
    pass


@dataclass
class JpegHeader:
    width: int = 0
    height: int = 0
    exif: bytes | None = None          # inkl. "Exif\0\0"
    xmp: bytes | None = None           # Standard-XMP (ohne Signatur)
    ext_xmp_chunks: dict = field(default_factory=dict)  # offset -> bytes
    ext_xmp_total: int = 0

    def extended_xmp(self) -> bytes | None:
        if not self.ext_xmp_chunks:
            return None
        data = b"".join(c for _, c in sorted(self.ext_xmp_chunks.items()))
        return data if len(data) == self.ext_xmp_total else None


def read_header(f, want_extended: bool = False) -> JpegHeader:
    """Liest den JPEG-Kopf aus einem binären Dateiobjekt (Position 0)."""
    if f.read(2) != b"\xff\xd8":
        raise NotAJpeg("not a JPEG (SOI missing)")
    h = JpegHeader()
    while True:
        b = f.read(1)
        if not b:
            break
        if b != b"\xff":
            continue  # tolerant gegenüber Füllbytes / Müll
        marker = f.read(1)
        while marker == b"\xff":
            marker = f.read(1)
        if not marker:
            break
        m = marker[0]
        if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
            continue  # Marker ohne Länge
        if m == 0xD9:  # EOI
            break
        raw_len = f.read(2)
        if len(raw_len) < 2:
            break
        seg_len = struct.unpack(">H", raw_len)[0] - 2
        if seg_len < 0:
            break
        if m == 0xDA:  # SOS -> Bilddaten beginnen, Kopf zu Ende
            break
        if m in _SOF:
            data = f.read(seg_len)
            if len(data) >= 5:
                h.height, h.width = struct.unpack(">HH", data[1:5])
            continue
        if m == 0xE1:
            data = f.read(seg_len)
            if data.startswith(EXIF_SIG) and h.exif is None:
                h.exif = data
            elif data.startswith(XMP_SIG) and h.xmp is None:
                h.xmp = data[len(XMP_SIG):]
            elif data.startswith(XMP_EXT_SIG) and want_extended:
                p = len(XMP_EXT_SIG)
                # 32 Byte GUID, 4 Byte Gesamtlänge, 4 Byte Offset
                total, off = struct.unpack(">II", data[p + 32:p + 40])
                h.ext_xmp_total = total
                h.ext_xmp_chunks[off] = data[p + 40:]
            continue
        f.seek(seg_len, 1)
    return h


def read_header_path(path: str, want_extended: bool = False) -> JpegHeader:
    with open(path, "rb") as f:
        return read_header(f, want_extended)
