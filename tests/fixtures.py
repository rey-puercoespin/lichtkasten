# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Synthetische Testdateien (keine echten Fotos): Motion Photo, Panorama, Fotos mit GPS."""

import io
import os
import shutil
import struct
import subprocess
import tempfile
from fractions import Fraction

from PIL import Image

XMP_SIG = b"http://ns.adobe.com/xap/1.0/\x00"
RDF = 'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"'


def _with_xmp(jpeg_bytes: bytes, xmp: str) -> bytes:
    """XMP-Segment (APP1) direkt nach dem SOI-Marker einfügen."""
    payload = XMP_SIG + xmp.encode()
    seg = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    return jpeg_bytes[:2] + seg + jpeg_bytes[2:]


def _jpeg(size=(640, 360), color=(90, 140, 200), exif=None) -> bytes:
    buf = io.BytesIO()
    im = Image.new("RGB", size, color)
    im.save(buf, "JPEG", quality=85, **({"exif": exif} if exif is not None else {}))
    return buf.getvalue()


def exif_data(taken="2024:06:01 12:00:00", offset="+02:00", gps=None, model="Testkamera",
              make="Testhersteller", sub=None):
    ex = Image.Exif()
    ex[0x010F] = make
    ex[0x0110] = model
    ex[0x8769] = {0x9003: taken, 0x9011: offset, **(sub or {})}
    if gps:
        g = {}
        for k, v, pos, neg in ((2, gps[0], "N", "S"), (4, gps[1], "E", "W")):
            a = abs(v); deg = int(a); mins = (a - deg) * 60
            g[k] = (Fraction(deg), Fraction(int(mins)), Fraction(round((mins - int(mins)) * 6000), 100))
            g[k - 1] = pos if v >= 0 else neg
        ex[0x8825] = g   # so schreiben auch ältere Pillow-Versionen das GPS-IFD
    return ex


def make_mp4(frames=20) -> tuple[bytes, bool]:
    """Kurzes Testvideo (mit ffmpeg) – sonst nur ein minimaler MP4-Kopf. (Daten, echt?)"""
    ff = shutil.which("ffmpeg")
    if ff:
        tmp = tempfile.mkdtemp()
        try:
            out = os.path.join(tmp, "v.mp4")
            for codec in ("libx265", "libx264", "mpeg4"):
                r = subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i",
                                    f"testsrc=duration={frames / 20}:size=320x180:rate=20",
                                    "-c:v", codec, "-pix_fmt", "yuv420p", out], capture_output=True)
                if r.returncode == 0:
                    with open(out, "rb") as fh:
                        return fh.read(), True
        finally:
            shutil.rmtree(tmp)
    return b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2" + b"\x00" * 64, False


def make_motion_photo(path, ts_us=500000, gps=None):
    """JPEG + Gain Map + angehängtes MP4, beschrieben wie bei Pixel-Smartphones."""
    mp4, real = make_mp4()
    gainmap = _jpeg((80, 45), (128, 128, 128))
    xmp = (f'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF {RDF}>'
           '<rdf:Description rdf:about="" xmlns:GCamera="http://ns.google.com/photos/1.0/camera/" '
           'xmlns:Container="http://ns.google.com/photos/1.0/container/" '
           'xmlns:Item="http://ns.google.com/photos/1.0/container/item/" '
           'xmlns:hdrgm="http://ns.adobe.com/hdr-gain-map/1.0/" hdrgm:Version="1.0" '
           f'GCamera:MotionPhoto="1" GCamera:MotionPhotoVersion="1" GCamera:MotionPhotoPresentationTimestampUs="{ts_us}">'
           '<Container:Directory><rdf:Seq>'
           '<rdf:li rdf:parseType="Resource"><Container:Item Item:Semantic="Primary" Item:Mime="image/jpeg"/></rdf:li>'
           f'<rdf:li rdf:parseType="Resource"><Container:Item Item:Semantic="GainMap" Item:Mime="image/jpeg" Item:Length="{len(gainmap)}"/></rdf:li>'
           f'<rdf:li rdf:parseType="Resource"><Container:Item Item:Mime="video/mp4" Item:Semantic="MotionPhoto" Item:Length="{len(mp4)}" Item:Padding="0"/></rdf:li>'
           '</rdf:Seq></Container:Directory></rdf:Description></rdf:RDF></x:xmpmeta>')
    primary = _with_xmp(_jpeg(exif=exif_data(gps=gps)), xmp)
    with open(path, "wb") as f:
        f.write(primary + gainmap + mp4)
    return {"offset": len(primary) + len(gainmap), "length": len(mp4), "real_video": real}


def make_pano(path, full=(8000, 4000), crop=(3000, 1500, 2000, 1000), pose_heading=10.0):
    """Panorama als Ausschnitt einer Kugel (GPano). Standard: 90° × 45°, Horizont mittig."""
    left, top, w, h = crop
    xmp = (f'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF {RDF}>'
           '<rdf:Description rdf:about="" xmlns:GPano="http://ns.google.com/photos/1.0/panorama/" '
           'GPano:ProjectionType="equirectangular" '
           f'GPano:FullPanoWidthPixels="{full[0]}" GPano:FullPanoHeightPixels="{full[1]}" '
           f'GPano:CroppedAreaLeftPixels="{left}" GPano:CroppedAreaTopPixels="{top}" '
           f'GPano:CroppedAreaImageWidthPixels="{w}" GPano:CroppedAreaImageHeightPixels="{h}" '
           f'GPano:PoseHeadingDegrees="{pose_heading}"/></rdf:RDF></x:xmpmeta>')
    with open(path, "wb") as f:
        f.write(_with_xmp(_jpeg((800, 400), (60, 160, 90), exif=exif_data()), xmp))


def make_photo(path, gps=None, taken="2024:06:01 12:00:00", size=(400, 300)):
    with open(path, "wb") as f:
        f.write(_jpeg(size, exif=exif_data(taken=taken, gps=gps)))


def make_wide(path, size=(3000, 840), make="Testhersteller", model="Testkamera",
              focal35=None, comment=None, trailer=b""):
    """Breites Bild ohne GPano – wahlweise mit Hugin-Kommentar oder Samsung-Anhang."""
    sub = {}
    if focal35:
        sub[0xA405] = focal35
    if comment:
        sub[0x9286] = b"ASCII\x00\x00\x00" + comment.encode()
    with open(path, "wb") as f:
        f.write(_jpeg(size, exif=exif_data(make=make, model=model, sub=sub)) + trailer)


XMP_EXT_SIG = b"http://ns.adobe.com/xmp/extension/\x00"
GCAM = 'xmlns:GCamera="http://ns.google.com/photos/1.0/camera/"'


def _with_ext_xmp(jpeg_bytes: bytes, ext: str, guid: bytes = b"0" * 32) -> bytes:
    """Extended-XMP-Segment (ein Teil) nach dem SOI-Marker einfügen."""
    data = ext.encode()
    payload = XMP_EXT_SIG + guid + struct.pack(">II", len(data), 0) + data
    seg = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    return jpeg_bytes[:2] + seg + jpeg_bytes[2:]


def _pb_varint(v: int) -> bytes:
    out = b""
    while True:
        b = v & 0x7F; v >>= 7
        out += bytes([b | (0x80 if v else 0)])
        if not v:
            return out


def _pb(field: int, value) -> bytes:
    if isinstance(value, int):
        return _pb_varint(field << 3) + _pb_varint(value)
    return _pb_varint(field << 3 | 2) + _pb_varint(len(value)) + value


def make_pixel_pano(path, size=(4200, 1400), focal35=23):
    """Panorama wie von neueren Pixel-Handys: kein GPano, nur SpecialTypeID im Extended XMP."""
    std = (f'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF {RDF}><rdf:Description rdf:about="" {GCAM} '
           'xmlns:xmpNote="http://ns.adobe.com/xmp/note/" xmpNote:HasExtendedXMP="0" '
           'GCamera:GFileMetadata="SgQIABAB"/></rdf:RDF></x:xmpmeta>')
    ext = (f'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF {RDF}><rdf:Description rdf:about="" {GCAM}>'
           '<GCamera:SpecialTypeID><rdf:Bag><rdf:li>com.google.android.apps.camera.gallery.specialtype.'
           'SpecialType-PANORAMA</rdf:li></rdf:Bag></GCamera:SpecialTypeID></rdf:Description></rdf:RDF></x:xmpmeta>')
    jpg = _jpeg(size, exif=exif_data(make="Google", model="Pixel", sub={0xA405: focal35}))
    with open(path, "wb") as f:
        f.write(_with_ext_xmp(_with_xmp(jpg, std), ext))


def make_series_shot(path, group: bytes, start=1577880000, end=1577880004):
    """Serienaufnahme (.MC.): Serien-ID und Aufnahmefenster in GCamera:GFileMetadata (Protobuf)."""
    import base64
    window = _pb(2, 3) + _pb(4, _pb(1, start) + _pb(2, 5)) + _pb(5, _pb(1, end))
    meta = _pb(4, group) + _pb(5, _pb(4, window)) + _pb(9, _pb(1, 0) + _pb(2, 1))
    std = (f'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF {RDF}><rdf:Description rdf:about="" {GCAM} '
           f'GCamera:GFileMetadata="{base64.b64encode(meta).decode()}"/></rdf:RDF></x:xmpmeta>')
    with open(path, "wb") as f:
        f.write(_with_xmp(_jpeg((800, 600), exif=exif_data(make="Google", model="Pixel")), std))
