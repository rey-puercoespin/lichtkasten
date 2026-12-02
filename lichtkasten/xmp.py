# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""XMP-Auswertung für die Google-/Pixel-Namensräume.

Präfixe in XMP sind frei wählbar (z. B. ``Camera:`` und ``GCamera:``
verweisen beide auf denselben Namensraum). Deshalb wird ausschließlich
über die Namensraum-URI aufgelöst und auf feste Kurznamen abgebildet.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

NS = {
    "http://ns.google.com/photos/1.0/camera/": "GCamera",
    "http://ns.google.com/photos/1.0/panorama/": "GPano",
    "http://ns.google.com/photos/1.0/container/": "Container",
    "http://ns.google.com/photos/1.0/container/item/": "Item",
    "http://ns.google.com/photos/1.0/image/": "GImage",
    "http://ns.adobe.com/hdr-gain-map/1.0/": "hdrgm",
    "http://ns.adobe.com/xmp/note/": "xmpNote",
}
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
_CONTAINER_ITEM = "{http://ns.google.com/photos/1.0/container/}Item"
_ITEM_NS = "http://ns.google.com/photos/1.0/container/item/"

# Sehr große Base64-Attribute (GImage:Data, HdrPlusMakernote) vor dem
# Parsen entfernen – sie werden nicht gebraucht und kosten nur Zeit.
_BIG_ATTR = re.compile(rb'\s[\w.-]+:(?:Data|HdrPlusMakernote)="[^"]{256,}"')


def _short(tag: str) -> str | None:
    if tag.startswith("{"):
        uri, local = tag[1:].split("}", 1)
        prefix = NS.get(uri)
        return f"{prefix}:{local}" if prefix else None
    return None


class Xmp:
    """Flache Sicht auf ein XMP-Paket."""

    def __init__(self, props: dict[str, str], container: list[dict[str, str]]):
        self.props = props
        self.container = container  # Einträge aus Container:Directory

    def get(self, key: str, default=None):
        return self.props.get(key, default)

    def get_float(self, key: str, default: float | None = None) -> float | None:
        v = self.props.get(key)
        try:
            return float(v) if v is not None else default
        except ValueError:
            return default

    def get_int(self, key: str, default: int | None = None) -> int | None:
        f = self.get_float(key)
        return int(f) if f is not None else default

    def get_bool(self, key: str) -> bool:
        v = self.props.get(key)
        return v is not None and v.strip().lower() in ("1", "true")

    def merged(self, other: "Xmp | None") -> "Xmp":
        if other is None:
            return self
        props = dict(other.props)
        props.update(self.props)
        return Xmp(props, self.container or other.container)


EMPTY = Xmp({}, [])


def parse(raw: bytes | None) -> Xmp:
    if not raw:
        return EMPTY
    raw = _BIG_ATTR.sub(b"", raw)
    # Manche Schreiber hängen Füllzeichen / NUL an
    end = raw.rfind(b"</x:xmpmeta>")
    if end != -1:
        raw = raw[: end + len(b"</x:xmpmeta>")]
    start = raw.find(b"<x:xmpmeta")
    if start > 0:
        raw = raw[start:]
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return EMPTY

    props: dict[str, str] = {}
    container: list[dict[str, str]] = []

    for desc in root.iter(f"{{{RDF}}}Description"):
        for k, v in desc.attrib.items():
            s = _short(k)
            if s:
                props.setdefault(s, v)
        for child in desc:
            s = _short(child.tag)
            if not s:
                continue
            text = (child.text or "").strip()
            if text and len(child) == 0:
                props.setdefault(s, text)
            elif len(child):
                # Listen (rdf:Bag/Seq) mit einfachen Werten -> durch ";" getrennt
                vals = [
                    (li.text or "").strip()
                    for li in child.iter(f"{{{RDF}}}li")
                    if (li.text or "").strip() and len(li) == 0
                ]
                if vals:
                    props.setdefault(s, ";".join(vals))

    for item in root.iter(_CONTAINER_ITEM):
        entry: dict[str, str] = {}
        for k, v in item.attrib.items():
            if k.startswith("{" + _ITEM_NS):
                entry[k.split("}", 1)[1]] = v
        for child in item:  # Variante: Item-Werte als Kindelemente
            if child.tag.startswith("{" + _ITEM_NS) and child.text:
                entry[child.tag.split("}", 1)[1]] = child.text.strip()
        container.append(entry)

    return Xmp(props, container)
