# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""GPX-Tracks lesen und für die Karte aufbereiten.

Liefert vereinfachte Linien (weniger Punkte, gerundete Koordinaten) plus
Kennzahlen: Strecke, Auf-/Abstieg, Start/Ende, Dauer.
"""

from __future__ import annotations

import math
import os
import xml.etree.ElementTree as ET

MAX_FILE = 50 * 1024 * 1024       # größere GPX-Dateien werden ignoriert
MAX_POINTS = 4000                  # Punkte pro Track nach Vereinfachung
EPS_M = 3.0                        # Toleranz der Vereinfachung in Metern


class GpxError(ValueError):
    pass


def is_gpx(name: str) -> bool:
    return name.lower().endswith(".gpx") and not name.startswith(".")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _haversine(a, b) -> float:
    r = 6371008.8
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(h)))


def _simplify(pts: list, eps_m: float) -> list:
    """Douglas-Peucker (iterativ) in lokaler Meter-Projektion."""
    if len(pts) < 3:
        return pts
    lat0 = math.radians(pts[0][0])
    kx, ky = 111320 * math.cos(lat0), 110540
    xy = [(p[1] * kx, p[0] * ky) for p in pts]
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        (x1, y1), (x2, y2) = xy[i], xy[j]
        dx, dy = x2 - x1, y2 - y1
        n = math.hypot(dx, dy) or 1e-9
        best, idx = 0.0, -1
        for k in range(i + 1, j):
            d = abs(dy * (xy[k][0] - x1) - dx * (xy[k][1] - y1)) / n
            if d > best:
                best, idx = d, k
        if best > eps_m and idx > 0:
            keep[idx] = True
            stack.append((i, idx))
            stack.append((idx, j))
    return [p for p, k in zip(pts, keep) if k]


def parse(path: str) -> dict:
    if os.path.getsize(path) > MAX_FILE:
        raise GpxError("GPX file too large")
    name = None
    segments: list[list] = []
    try:
        for _, elem in ET.iterparse(path, events=("end",)):
            tag = _local(elem.tag)
            if tag == "name" and name is None and elem.text:
                name = elem.text.strip()
            elif tag in ("trkseg", "rte"):
                seg = []
                for pt in elem:
                    if _local(pt.tag) not in ("trkpt", "rtept"):
                        continue
                    try:
                        lat, lon = float(pt.get("lat")), float(pt.get("lon"))
                    except (TypeError, ValueError):
                        continue
                    ele = time = None
                    for c in pt:
                        t = _local(c.tag)
                        if t == "ele" and c.text:
                            try:
                                ele = float(c.text)
                            except ValueError:
                                pass
                        elif t == "time" and c.text:
                            time = c.text.strip()
                    seg.append((lat, lon, ele, time))
                if len(seg) >= 2:
                    segments.append(seg)
                elem.clear()
    except ET.ParseError as e:
        raise GpxError(f"GPX file is broken: {e}") from e
    if not segments:
        raise GpxError("no track points found")

    dist = up = down = 0.0
    times = []
    for seg in segments:
        prev_ele = None
        for a, b in zip(seg, seg[1:]):
            dist += _haversine(a, b)
        # Höhenmeter mit kleiner Glättung (Rauschen der GPS-Höhe unterdrücken)
        for p in seg:
            if p[2] is None:
                continue
            if prev_ele is None:
                prev_ele = p[2]
            elif abs(p[2] - prev_ele) >= 3:
                if p[2] > prev_ele:
                    up += p[2] - prev_ele
                else:
                    down += prev_ele - p[2]
                prev_ele = p[2]
        times += [p[3] for p in seg if p[3]]

    total = sum(len(s) for s in segments)
    eps = EPS_M
    lines = []
    for seg in segments:
        simple = _simplify(seg, eps)
        lines.append(simple)
    while sum(len(s) for s in lines) > MAX_POINTS and eps < 200:
        eps *= 2
        lines = [_simplify(seg, eps) for seg in segments]
    all_pts = [p for s in segments for p in s]
    return {
        "name": name or os.path.splitext(os.path.basename(path))[0],
        "lines": [[[round(p[0], 6), round(p[1], 6)] for p in s] for s in lines],
        "distance_m": round(dist),
        "ascent_m": round(up),
        "descent_m": round(down),
        "start": min(times) if times else None,
        "end": max(times) if times else None,
        "points": total,
        "bounds": [[min(p[0] for p in all_pts), min(p[1] for p in all_pts)],
                   [max(p[0] for p in all_pts), max(p[1] for p in all_pts)]],
    }
