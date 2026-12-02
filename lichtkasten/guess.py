# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Ort aus Ordnernamen schätzen (für Fotos ohne GPS).

Beispiel: "~/Bilder/2024 Norwegen/Tag 3 Bergen" -> zuerst "Bergen", sonst "Norwegen".
Jahreszahlen, Datumsangaben und Füllwörter ("Tag", "Urlaub", "Wanderung" …)
werden vorher entfernt. Nachgeschlagen wird über den Geocoder (Nominatim,
zwischengespeichert). Nicht zwischengespeicherte Namen werden im Hintergrund
nachgeschlagen (höchstens 1 Anfrage/s); bis dahin gilt die Schätzung als
"ausstehend".
"""

from __future__ import annotations

import queue
import re
import threading

from .geocode import GeocodeError
from .photoindex import norm

STOPWORDS = set("""
tag tage day days teil part woche week wochenende weekend urlaub ferien reise reisen trip travel
fotos foto bilder bild photos photo pictures pics bilder images img dcim camera kamera handy pixel
wanderung wanderungen wandern hike hiking tour touren ausflug ausfluege ausflüge rundweg rundgang
und and mit with in im am an auf nach von vom bei beim zum zur zu der die das den dem des the a of to
ein eine einer erster zweiter dritter neu alt sonstiges diverses misc export lichtkasten gpx
januar februar maerz märz april mai juni juli august september oktober november dezember
jan feb mar apr jun jul aug sep sept okt oct nov dez dec
dia dias día días parte semana fin vacaciones viaje viajes excursion excursión excursiones ruta senderismo
imagenes imágenes y con en un una primero segundo varios otros
enero febrero marzo abril mayo junio julio agosto septiembre setiembre octubre noviembre diciembre
ene abr ago dic
""".split())

_DATE = re.compile(r"\b\d{4}[-_.]\d{1,2}(?:[-_.]\d{1,2})?\b|\b\d{1,2}\.\d{1,2}\.(?:\d{2,4})?|\b\d{8}\b")


def clean_name(name: str) -> str | None:
    """Ordnername -> Suchbegriff für die Ortssuche (oder None)."""
    t = _DATE.sub(" ", name)
    t = re.sub(r"[_\-–—+()\[\]{},;:#]+", " ", t)
    words = [w for w in t.split() if not re.fullmatch(r"\d+[a-zA-Z]?", w)
             and norm(w).strip(".") not in STOPWORDS and len(w.strip(".")) > 1]
    q = " ".join(words).strip()
    return q if len(q) >= 3 else None


class Guesser:
    def __init__(self, geocoder):
        self.geo = geocoder
        self._q: queue.Queue = queue.Queue()
        self._queued: set[str] = set()
        self._lock = threading.Lock()
        if geocoder.enabled:
            threading.Thread(target=self._worker, name="ortsschaetzung", daemon=True).start()

    def _worker(self):
        while True:
            q = self._q.get()
            try:
                self.geo.lookup(q)
            except GeocodeError:
                pass
            finally:
                with self._lock:
                    self._queued.discard(q)

    def _cached(self, q: str):
        key = norm(q).strip()
        if key in self.geo.cache:
            return self.geo.cache[key] or []
        return None

    def guess(self, rel_folder: str) -> tuple[dict | None, bool]:
        """(Schätzung, ausstehend). Tiefster Ordnername mit Ergebnis gewinnt."""
        if not self.geo.enabled or not rel_folder:
            return None, False
        pending = False
        for comp in reversed(rel_folder.split("/")):
            q = clean_name(comp)
            if not q:
                continue
            # ganzer Name, danach einzelne Wörter (längste zuerst): "Freunde Lissabon" -> "Lissabon"
            words = sorted({w for w in q.split() if len(w) >= 3}, key=len, reverse=True)
            for cand in [q] + (words if len(words) > 1 else []):
                res = self._cached(cand)
                if res is None:
                    pending = True
                    with self._lock:
                        if cand not in self._queued:
                            self._queued.add(cand)
                            self._q.put(cand)
                    break  # erst das Ergebnis für den ganzen Namen abwarten
                if res:
                    r = res[0]
                    return {"lat": r["lat"], "lon": r["lon"], "name": r["name"], "from": comp,
                            "radius_km": r.get("radius_km")}, pending
        return None, pending
