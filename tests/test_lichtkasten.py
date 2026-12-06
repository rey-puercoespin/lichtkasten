# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Tests für Erkennung, Server und Hilfsfunktionen. Start: python -m unittest -v

Alle Testdateien werden synthetisch erzeugt (tests/fixtures.py) – es werden keine
echten Fotos benötigt.
"""

import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from tests import fixtures
from lichtkasten import exif as exif_mod, media, netaccess, xmp
from lichtkasten.cache import Cache
from lichtkasten.library import Library, PathError
from lichtkasten.server import make_server
from lichtkasten.video import Tools

def _sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _write(path, text):
    with open(path, "w") as f:
        f.write(text)


HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


class TestErkennung(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.motion = os.path.join(cls.tmp, "PXL_20240601_100000000.MP.jpg")
        cls.motion_info = fixtures.make_motion_photo(cls.motion)
        cls.pano = os.path.join(cls.tmp, "pano.jpg")
        fixtures.make_pano(cls.pano)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_motion_photo_mit_gainmap(self):
        i = media.analyze(self.motion)
        self.assertEqual(i["kind"], "motion")
        self.assertTrue(i["ultrahdr"])
        self.assertEqual(i["motion"]["offset"], self.motion_info["offset"])
        self.assertEqual(i["motion"]["length"], self.motion_info["length"])
        self.assertEqual(i["motion"]["ts_us"], 500000)
        with open(self.motion, "rb") as f:
            f.seek(i["motion"]["offset"] + 4)
            self.assertEqual(f.read(4), b"ftyp")

    def test_panorama_segment(self):
        i = media.analyze(self.pano)
        self.assertEqual(i["kind"], "pano")
        p = i["pano"]
        self.assertAlmostEqual(p["hfov"], 90.0, places=3)
        self.assertAlmostEqual(p["vfov"], 45.0, places=3)
        self.assertAlmostEqual(p["pitch_max"], 22.5, places=3)
        self.assertAlmostEqual(p["pitch_min"], -22.5, places=3)
        self.assertAlmostEqual(p["heading"], 10.0, places=3)
        self.assertFalse(p["full"])

    def test_gps_und_datum(self):
        path = os.path.join(self.tmp, "gps.jpg")
        fixtures.make_photo(path, gps=(53.5503, 9.9925))
        i = media.analyze(path)
        self.assertAlmostEqual(i["gps"]["lat"], 53.5503, places=3)
        self.assertAlmostEqual(i["gps"]["lon"], 9.9925, places=3)
        self.assertEqual(i["taken"], "2024-06-01T12:00:00+02:00")

    def test_geschwaerztes_gps_liefert_kein_nan(self):
        # Beim Teilen setzen manche Apps die GPS-Werte auf 0/0 -> darf kein NaN liefern
        from PIL import Image, TiffImagePlugin
        path = os.path.join(self.tmp, "nan.jpg")
        ex = fixtures.exif_data()
        z = TiffImagePlugin.IFDRational(0, 0)
        ex[0x8825] = {1: "N", 2: (z, z, z), 3: "E", 4: (z, z, z)}
        try:
            Image.new("RGB", (40, 30)).save(path, exif=ex)
        except Exception:
            self.skipTest("Pillow kann 0/0 nicht schreiben")
        self.assertNotIn("gps", media.analyze(path))

    def test_xmp_praefix_egal(self):
        raw = (b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF '
               b'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
               b'<rdf:Description xmlns:Camera="http://ns.google.com/photos/1.0/camera/" '
               b'Camera:MotionPhoto="1"/></rdf:RDF></x:xmpmeta>')
        self.assertTrue(xmp.parse(raw).get_bool("GCamera:MotionPhoto"))

    def test_dateiname_datum(self):
        self.assertEqual(media.date_from_filename("PXL_20240601_100000123.MP.jpg"),
                         "2024-06-01T10:00:00.123000+00:00")

    def test_kaputte_datei(self):
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            f.write(b"\xff\xd8\xff\xe1\x00")
        try:
            self.assertEqual(media.analyze(f.name)["kind"], "photo")
        finally:
            os.unlink(f.name)


class TestPanoramaOhneGPano(unittest.TestCase):
    """Samsung-Panoramen, Hugin-Ausgaben und geschätzte Geometrie."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def analyze(self, name, **kw):
        p = os.path.join(self.tmp, name)
        fixtures.make_wide(p, **kw)
        return media.analyze(p)

    def test_hugin_zylindrisch(self):
        i = self.analyze("IMG_0001 - IMG_0006.jpg", size=(4000, 700),
                         comment="Projection: Cylindrical (1)\nFOV: 180 x 60\nEv: 12.5")
        self.assertEqual(i["kind"], "pano")
        self.assertEqual(i["pano"]["projection"], "cylindrical")
        self.assertEqual(i["pano"]["source"], "hugin")
        self.assertAlmostEqual(i["pano"]["hfov"], 180, delta=0.1)
        # zylindrisch: Höhe = Breite / Bildwinkel · 2·tan(halbe Höhe)
        half = 700 / 2 * math.radians(180) / 4000
        self.assertAlmostEqual(i["pano"]["pitch_max"], math.degrees(math.atan(half)), delta=0.01)

    def test_hugin_maskierte_zeilenumbrueche(self):
        i = self.analyze("a.jpg", size=(3000, 1000),
                         comment="&\\#xa;Projection: Cylindrical (1)&\\#xa;FOV: 150 x 61&\\#xa;Ev: 13.68")
        self.assertEqual((i["kind"], i["pano"]["hfov"]), ("pano", 150.0))

    def test_hugin_zugeschnitten(self):
        # FOV vor dem Zuschneiden (360 x 60) passt nicht zum Seitenverhältnis 3:1 -> kleiner
        i = self.analyze("rund.jpg", size=(3000, 1000), comment="Projection: Equirectangular (2)\nFOV: 360 x 60")
        self.assertLess(i["pano"]["hfov"], 200)

    def test_samsung_panorama(self):
        trailer = b"\x00" * 64 + b"Panorama_Shot_Info" + b"\x00" * 16 + b"SEFH\x00\x00\x00\x00SEFT"
        i = self.analyze("PANO_20200101_120000.jpg", make="SAMSUNG", model="SM-X000", focal35=31,
                         trailer=trailer)
        self.assertEqual(i["kind"], "wide")
        g = i["pano_guess"]
        self.assertTrue(g["hint"] and g["estimated"])
        self.assertEqual(g["source"], "samsung")
        self.assertTrue(150 < g["hfov"] < 300, g["hfov"])

    def test_handy_ohne_brennweite(self):
        # manche Samsung-Handys schreiben nur Hersteller, Modell und Datum
        i = self.analyze("PANO_20200101_120001.jpg", size=(2520, 704), make="samsung", model="SM-X000")
        g = i["pano_guess"]
        self.assertTrue(g["hint"])
        self.assertTrue(200 < g["hfov"] < 260, g["hfov"])

    def test_ohne_hersteller(self):
        # Metadaten beim Teilen verloren: wie ein Handy schätzen, nicht wie eine Kamera
        p = os.path.join(self.tmp, "4456.jpg")
        with open(p, "wb") as f:
            f.write(fixtures._jpeg((2576, 859)))
        g = media.analyze(p)["pano_guess"]
        self.assertFalse(g["hint"])
        self.assertTrue(180 < g["hfov"] < 230, g["hfov"])
        self.assertTrue(media._is_camera("Canon", "Canon PowerShot SX260 HS"))
        self.assertFalse(media._is_camera("Sony", "XQ-DQ54"))
        self.assertFalse(media._is_camera("Google", "Pixel 11"))

    def test_nur_breit(self):
        i = self.analyze("strand.jpg", size=(3000, 900))
        self.assertFalse(i["pano_guess"]["hint"])
        i = self.analyze("normal.jpg", size=(1600, 1000))
        self.assertNotIn("pano_guess", i)
        # mit Panorama-Namen reicht ein geringeres Seitenverhältnis
        i = self.analyze("Panorama Hafen.jpg", size=(2000, 1000))
        self.assertTrue(i["pano_guess"]["hint"])

    def test_pixel_panorama_ohne_gpano(self):
        p = os.path.join(self.tmp, "PXL_20200101_120000000.PANO.jpg")
        fixtures.make_pixel_pano(p, size=(4200, 1400), focal35=23)
        i = media.analyze(p)
        self.assertEqual(i["kind"], "pano")
        self.assertEqual(i["pano"]["source"], "pixel")
        self.assertTrue(i["pano"]["estimated"])
        # vermessen an echten Aufnahmen: 3:1 bei 23 mm ≈ 220°
        self.assertAlmostEqual(i["pano"]["hfov"], 217, delta=5)
        # auch ohne PANO im Namen (Kennung im Extended XMP)
        q = os.path.join(self.tmp, "umbenannt.jpg")
        fixtures.make_pixel_pano(q, size=(2800, 1400))
        self.assertEqual(media.analyze(q)["kind"], "pano")

    def test_serienaufnahme(self):
        g1, g2 = bytes(range(16)), bytes(range(16, 32))
        for n, g in (("a.MC.jpg", g1), ("b.MC.jpg", g1), ("c.MC.jpg", g2)):
            fixtures.make_series_shot(os.path.join(self.tmp, n), g)
        info = {n: media.analyze(os.path.join(self.tmp, n)) for n in ("a.MC.jpg", "b.MC.jpg", "c.MC.jpg")}
        self.assertEqual(info["a.MC.jpg"]["series"]["id"], g1.hex())
        self.assertEqual(info["a.MC.jpg"]["series"]["id"], info["b.MC.jpg"]["series"]["id"])
        self.assertNotEqual(info["a.MC.jpg"]["series"]["id"], info["c.MC.jpg"]["series"]["id"])
        self.assertEqual(info["a.MC.jpg"]["series"]["start"], "2020-01-01T12:00:00+00:00")
        self.assertEqual(info["a.MC.jpg"]["kind"], "photo")
        # GPS aus einem Video übernommen: nur die Koordinaten sind echt
        from PIL import Image as _I
        from fractions import Fraction as F
        ex = _I.Exif()
        ex[0x8825] = {1: "N", 2: (F(53), F(33), F(0)), 3: "E", 4: (F(9), F(59), F(24)), 5: b"\x01",
                      6: F(0), 17: F(0), 27: b"ASCII\x00\x00\x00MediaMetadataRetriever", 29: "1970:01:01"}
        g = exif_mod.parse(ex.tobytes())["gps"]
        self.assertNotIn("alt", g)
        self.assertNotIn("direction", g)
        self.assertAlmostEqual(g["lat"], 53.55, places=3)
        # kaputte Metadaten: kein Absturz
        self.assertIsNone(media.series_info("!!!"))
        self.assertIsNone(media.series_info("SgQIABAB"))

    def test_rundum(self):
        i = self.analyze("PANO_rund.jpg", size=(8000, 1000), focal35=26)
        self.assertEqual(i["pano_guess"]["hfov"], 360)


class TestGpx(unittest.TestCase):
    def test_reiseordner_tracks(self):
        tmp = tempfile.mkdtemp()
        try:
            trip = os.path.join(tmp, "Reise")
            os.makedirs(os.path.join(trip, "gpx"))
            os.makedirs(os.path.join(trip, "Tag 1"))
            pts = "".join(f'<trkpt lat="{47 + i * 0.001}" lon="{11 + i * 0.001}"><ele>{500 + i * 10}</ele>'
                          f'<time>2024-07-01T10:{i:02d}:00Z</time></trkpt>' for i in range(30))
            gpxdata = f'<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><name>Test</name><trkseg>{pts}</trkseg></trk></gpx>'
            for p in (os.path.join(trip, "gpx", "a.gpx"), os.path.join(trip, "route.gpx")):
                _write(p, gpxdata)
            _write(os.path.join(tmp, "hauptordner.gpx"), gpxdata)
            lib = Library(tmp, Cache(os.path.join(tmp, ".cache")), Tools())
            self.assertEqual(lib.folder("")["tracks"], [])  # Stammordner: keine Suche
            tracks = [t["path"] for t in lib.folder("Reise/Tag 1")["tracks"]]
            self.assertEqual(sorted(tracks), ["Reise/gpx/a.gpx", "Reise/route.gpx"])
            t = lib.track("Reise/route.gpx")
            self.assertEqual(t["name"], "Test")
            self.assertGreater(t["distance_m"], 3500)
            self.assertEqual(t["ascent_m"], 290)
            with self.assertRaises(PathError):
                lib.track("../etc/passwd")
        finally:
            shutil.rmtree(tmp)


class TestOrdnerIndex(unittest.TestCase):
    def test_uebersicht_aus_stichproben(self):
        from lichtkasten.dirindex import DirIndex
        tmp = tempfile.mkdtemp()
        try:
            day = os.path.join(tmp, "Reise", "Tag 1")
            os.makedirs(day)
            for i in range(10):  # Pixel-Namen liefern das Datum ohne Dateizugriff
                _write(os.path.join(day, f"PXL_202407{10 + i:02d}_120000000.mp4"), "")
            fixtures.make_photo(os.path.join(tmp, "Reise", "x.jpg"), gps=(47.0, 11.0), taken="2024:07:12 10:00:00")
            lib = Library(tmp, Cache(os.path.join(tmp, ".c", "media")), Tools())
            idx = DirIndex(lib, os.path.join(tmp, ".c"))
            d = idx.overview("")["dirs"][0]
            self.assertEqual((d["name"], d["count"]), ("Reise", 11))
            self.assertTrue(d["start"].startswith("2024-07-10"))
            self.assertTrue(d["end"][:10] >= "2024-07-19")
            self.assertAlmostEqual(d["lat"], 47.0, places=3)
            self.assertIn("mstart", d)
            self.assertEqual(idx.overview("Reise")["dirs"][0]["count"], 10)
        finally:
            shutil.rmtree(tmp)


class TestSuche(unittest.TestCase):
    def test_umkreis_name_und_koordinaten(self):
        from lichtkasten.geocode import Geocoder
        from lichtkasten.photoindex import PhotoIndex, norm
        tmp = tempfile.mkdtemp()
        try:
            d = os.path.join(tmp, "Ausflug Hamburg")
            os.makedirs(d)
            fixtures.make_photo(os.path.join(d, "rathaus.jpg"), gps=(53.5503, 9.9925))
            fixtures.make_photo(os.path.join(d, "hafen.jpg"), gps=(53.5413, 9.9841))     # ca. 1,2 km entfernt
            fixtures.make_photo(os.path.join(d, "kueste.jpg"), gps=(54.3233, 10.1228))   # weit weg
            lib = Library(tmp, Cache(os.path.join(tmp, ".c", "media")), Tools())
            idx = PhotoIndex(lib, os.path.join(tmp, ".c"))
            idx.update()
            self.assertEqual([n for _, n, _ in idx.near(53.5503, 9.9925, 0.5, 100)], ["rathaus.jpg"])
            self.assertEqual(sorted(n for _, n, _ in idx.near(53.5503, 9.9925, 5, 100)), ["hafen.jpg", "rathaus.jpg"])
            files, folders = idx.text("hamburg", 100)
            self.assertEqual(folders, ["Ausflug Hamburg"])
            self.assertEqual([n for _, n, _ in idx.text("HAFEN", 100)[0]], ["hafen.jpg"])
            self.assertEqual(norm("Málaga Straße"), "malaga strasse")
            geo = Geocoder(os.path.join(tmp, ".c"), enabled=False)   # ohne Netz
            self.assertEqual(geo.lookup("Hamburg"), [])
            self.assertAlmostEqual(geo.lookup("53.55, 9.99")[0]["lat"], 53.55)
            idx2 = PhotoIndex(lib, os.path.join(tmp, ".c"))   # gespeicherter Index
            self.assertEqual(len(idx2.near(53.5503, 9.9925, 5, 100)), 2)
        finally:
            shutil.rmtree(tmp)


class TestOrtsschaetzungUndDrehen(unittest.TestCase):
    def test_ortsschaetzung_aus_ordnernamen(self):
        from lichtkasten.guess import Guesser, clean_name
        self.assertEqual(clean_name("2024 Norwegen"), "Norwegen")
        self.assertEqual(clean_name("Tag 3 Bergen"), "Bergen")
        self.assertEqual(clean_name("2023-08 Alpen"), "Alpen")
        self.assertIsNone(clean_name("IMG_2024"))

        class Geo:  # Ersatz für Nominatim
            enabled = True
            cache = {"bergen": [{"lat": 60.39, "lon": 5.32, "name": "Bergen"}],
                     "norwegen": [{"lat": 61.0, "lon": 8.5, "name": "Norwegen"}]}
            def lookup(self, q, lang="en"):
                return []
        g = Guesser(Geo())
        self.assertEqual(g.guess("2024 Norwegen/Tag 3 Bergen")[0]["name"], "Bergen")
        self.assertEqual(g.guess("2024 Norwegen/Tag 9 xyzabc")[0]["name"], "Norwegen")
        self.assertIsNone(g.guess("")[0])

    def test_drehen_und_alle_fotos(self):
        from PIL import Image
        from lichtkasten.userdata import Rotations
        tmp = tempfile.mkdtemp()
        try:
            for sub in ("A", "B"):
                os.makedirs(os.path.join(tmp, "Reise", sub))
                Image.new("RGB", (400, 300)).save(os.path.join(tmp, "Reise", sub, f"{sub}.jpg"))
            lib = Library(tmp, Cache(os.path.join(tmp, ".c")), Tools())
            lib.rotations = Rotations(os.path.join(tmp, ".daten"), lib.root)
            self.assertEqual(lib.folder("Reise")["items"], [])
            alle = lib.folder("Reise", recursive=True)
            self.assertTrue(alle["recursive"])
            self.assertEqual(sorted(i["folder"] for i in alle["items"]), ["Reise/A", "Reise/B"])
            self.assertFalse(lib.folder("Reise/A", recursive=True)["recursive"])  # keine Unterordner
            lib.rotations.set("Reise/A/A.jpg", 90)
            it = lib.folder("Reise/A")["items"][0]
            self.assertEqual((it["width"], it["height"], it["rot"]), (300, 400, 90))
            out, _ = lib.rendition("Reise/A/A.jpg", "preview")
            with Image.open(out) as im:
                self.assertEqual(im.size, (300, 400))          # gedrehte Vorschau
            with Image.open(os.path.join(tmp, "Reise", "A", "A.jpg")) as im:
                self.assertEqual(im.size, (400, 300))          # Original unverändert
            self.assertEqual(Rotations(os.path.join(tmp, ".daten"), lib.root).get("Reise/A/A.jpg"), 90)
        finally:
            shutil.rmtree(tmp)


class TestZugriff(unittest.TestCase):
    """bind: Schnittstelle, Netze und einzelne Geräte."""
    LOCAL = {"127.0.0.1", "192.168.2.5", "10.8.0.1"}

    def parse(self, v):
        return netaccess.parse(v, is_local=lambda a: str(a) in self.LOCAL or a.is_loopback)

    def test_voreinstellung_und_schnittstelle(self):
        a = self.parse("127.0.0.1")
        self.assertEqual((a.host, a.allow), ("127.0.0.1", None))
        a = self.parse("0.0.0.0")
        self.assertTrue(a.wildcard)
        self.assertTrue(a.permits("192.168.7.9"))
        a = self.parse("10.8.0.1")   # nur die VPN-Schnittstelle
        self.assertEqual((a.host, a.allow), ("10.8.0.1", None))

    def test_netz_und_einzelne_geraete(self):
        a = self.parse("192.168.2.0/24")
        self.assertEqual(a.host, "0.0.0.0")
        self.assertTrue(a.permits("192.168.2.44"))
        self.assertTrue(a.permits("127.0.0.1"))          # dieser Computer immer
        self.assertFalse(a.permits("192.168.3.44"))
        self.assertFalse(a.permits("10.8.0.7"))
        a = self.parse("192.168.2.17, 10.8.0.0/24")
        self.assertTrue(a.permits("192.168.2.17"))
        self.assertFalse(a.permits("192.168.2.18"))
        self.assertTrue(a.permits("::ffff:10.8.0.9"))    # IPv4 über IPv6-Socket
        a = self.parse(["127.0.0.1", "192.168.2.0/24"])  # Liste aus der config.toml
        self.assertEqual(a.host, "0.0.0.0")
        self.assertTrue(a.permits("192.168.2.3"))
        a = self.parse("10.8.0.1,10.8.0.7")               # VPN-Schnittstelle + ein Gerät
        self.assertEqual(a.host, "10.8.0.1")
        self.assertFalse(a.permits("10.8.0.8"))

    def test_mehrere_schnittstellen(self):
        a = self.parse("192.168.2.5 10.8.0.1")
        self.assertTrue(a.wildcard)
        self.assertTrue(a.permits("192.168.2.9", "192.168.2.5"))
        self.assertFalse(a.permits("172.16.0.9", "172.16.0.1"))

    def test_fehler_statt_absturz(self):
        for bad in ("192.168.2.0", "192.168.2.0/33", "hallo", "224.0.0.1"):
            with self.assertRaises(ValueError, msg=bad):
                self.parse(bad)

    def test_server_mit_netz(self):
        lib = Library(tempfile.mkdtemp(), Cache(tempfile.mkdtemp()), Tools())
        srv = make_server(lib, netaccess.parse("192.0.2.0/24"), 0, geocoding=False,
                          index_dir=tempfile.mkdtemp(), data_dir=tempfile.mkdtemp())
        try:
            # 127.0.0.1 ist immer erlaubt, fremde Adressen nicht
            self.assertTrue(srv.access.permits("127.0.0.1"))
            self.assertFalse(srv.verify_request(_FakeSock(), ("198.51.100.4", 5555)))
            self.assertTrue(srv.verify_request(_FakeSock(), ("192.0.2.4", 5555)))
        finally:
            srv.server_close()


class _FakeSock:
    sent = b""

    def getsockname(self):
        return ("192.0.2.1", 8080)

    def sendall(self, b):
        self.sent += b


class TestServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.root = os.path.join(cls.tmp, "fotos")
        os.makedirs(os.path.join(cls.root, "ausflug"))
        cls.motion_info = fixtures.make_motion_photo(os.path.join(cls.root, "ausflug", "motion.jpg"))
        fixtures.make_pano(os.path.join(cls.root, "ausflug", "pano.jpg"))
        fixtures.make_photo(os.path.join(cls.root, "ausflug", "foto.jpg"), gps=(53.55, 9.99))
        if hasattr(os, "symlink"):
            try:
                os.symlink("/etc", os.path.join(cls.root, "ausbruch"))
            except OSError:
                pass
        lib = Library(cls.root, Cache(os.path.join(cls.tmp, "cache")), Tools())
        cls.export_dir = os.path.join(cls.tmp, "export")
        cls.srv = make_server(lib, "127.0.0.1", 0, export_dir=cls.export_dir,
                              index_dir=os.path.join(cls.tmp, "index"), geocoding=False,
                              data_dir=os.path.join(cls.tmp, "daten"))
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def get(self, path, headers=None):
        req = urllib.request.Request(self.base + path, headers=headers or {})
        return urllib.request.urlopen(req, timeout=120)

    def post(self, path, data):
        req = urllib.request.Request(self.base + path, data=json.dumps(data).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        return urllib.request.urlopen(req, timeout=120)

    def test_ordner(self):
        raw = self.get("/api/folder?path=ausflug").read()
        self.assertNotIn(b"NaN", raw)
        d = json.loads(raw)
        self.assertEqual(sorted(i["kind"] for i in d["items"]), ["motion", "pano", "photo"])

    def test_pfad_ausbruch(self):
        for p in ("/api/folder?path=../", "/api/folder?path=ausbruch",
                  "/api/original?path=ausbruch/passwd", "/vendor/../server.py"):
            with self.assertRaises(urllib.error.HTTPError) as cm:
                self.get(p)
            self.assertEqual(cm.exception.code, 404)
            cm.exception.close()

    def test_oberflaeche_und_typen(self):
        r = self.get("/static/app.js")
        self.assertTrue(r.headers["Content-Type"].startswith("application/javascript"))
        cfg = json.load(self.get("/api/config"))
        self.assertIn("vendor", cfg)   # Leaflet ist eine externe Abhängigkeit

    def test_vorschaubild(self):
        r = self.get("/api/image?path=ausflug/foto.jpg&v=thumb")
        self.assertIn(r.headers["Content-Type"], ("image/webp", "image/jpeg"))
        self.assertGreater(len(r.read()), 100)

    def test_range(self):
        r = self.get("/api/original?path=ausflug/motion.jpg", {"Range": "bytes=10-19"})
        self.assertEqual(r.status, 206)
        self.assertEqual(len(r.read()), 10)

    @unittest.skipUnless(HAVE_FFMPEG, "ffmpeg fehlt")
    def test_motion_video_abspielbar(self):
        data = self.get("/api/video?path=ausflug/motion.jpg&motion=1").read()
        self.assertEqual(data[4:8], b"ftyp")
        info = json.load(self.get("/api/videoinfo?path=ausflug/motion.jpg&motion=1"))
        self.assertEqual(info["frames"], 20)

    @unittest.skipUnless(HAVE_FFMPEG, "ffmpeg fehlt")
    def test_bestes_foto_export(self):
        src = os.path.join(self.root, "ausflug", "motion.jpg")
        before = _sha(src)
        f = json.load(self.get("/api/frames?path=ausflug/motion.jpg"))
        self.assertEqual(len(f["times"]), 20)
        self.assertAlmostEqual(f["still_t"], 0.5, places=5)
        self.assertEqual(self.get(f["strip_url"]).read()[:2], b"\xff\xd8")
        target = os.path.join(self.export_dir, "neu")
        outs = [json.load(self.post("/api/export", {"path": "ausflug/motion.jpg", "what": "frame",
                                                    "t": f["times"][5], "dir": target, "name": "bild"}))["saved"]
                for _ in range(2)]   # zweimal -> kein Überschreiben
        self.assertEqual([os.path.basename(o) for o in outs], ["bild.jpg", "bild_1.jpg"])
        info = media.analyze(outs[0])
        self.assertEqual((info["width"], info["height"]), (320, 180))
        self.assertEqual(info["taken"], "2024-06-01T12:00:00+02:00")   # EXIF übernommen
        r = json.load(self.post("/api/export", {"path": "ausflug/motion.jpg", "what": "still",
                                                "dir": target, "name": "standbild"}))
        self.assertEqual(media.analyze(r["saved"])["kind"], "photo")  # ohne Video
        self.assertEqual(_sha(src), before)   # Original unverändert
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.post("/api/export", {"path": "ausflug/motion.jpg", "what": "frame", "dir": target, "name": "x"})
        self.assertEqual(cm.exception.code, 400)
        cm.exception.close()


class TestUebersetzung(unittest.TestCase):
    """Every interface text must have a German and a Spanish translation."""

    PKG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lichtkasten")
    STR = r'"((?:[^"\\]|\\.)*)"'

    def _dict(self):
        d = {}
        with open(os.path.join(self.PKG, "static", "i18n-dict.js"), encoding="utf-8") as f:
            for line in f:
                m = re.match(r'\s*' + self.STR + r': \{ de: ' + self.STR + r', es: ' + self.STR + r' \},$', line)
                if m:
                    d[json.loads(f'"{m[1]}"')] = (json.loads(f'"{m[2]}"'), json.loads(f'"{m[3]}"'))
        return d

    def _keys(self):
        S, keys = self.STR, set()
        static = os.path.join(self.PKG, "static")
        for name in os.listdir(static):
            if not name.endswith(".js") or name == "i18n-dict.js":
                continue
            with open(os.path.join(static, name), encoding="utf-8") as f:
                s = f.read()
            keys.update(m[1] for m in re.finditer(r"\bt\(\s*" + S, s))
            for m in re.finditer(r"\btn\([^,]+,\s*" + S + r"\s*,\s*" + S, s):
                keys.update((m[1], m[2]))
            for m in re.finditer(r'\[\s*"\w+",\s*' + S + r",\s*" + S + r"\s*\]", s):
                if "{n}" in m[1]:
                    keys.update((m[1], m[2]))
        with open(os.path.join(static, "index.html"), encoding="utf-8") as f:
            keys.update(m[1] for m in re.finditer(r"data-i18n(?:-title|-placeholder|-aria)?=" + S, f.read()))
        # texts from the server that the interface shows
        for name in ("server.py", "export.py", "library.py", "geocode.py", "gpx.py", "tiles.py"):
            with open(os.path.join(self.PKG, name), encoding="utf-8") as f:
                s = f.read()
            for m in re.finditer(r"(?:_error\(HTTPStatus\.\w+,|Error\()\s*f?" + S, s):
                if not m[1].startswith("{"):
                    keys.add(re.sub(r":\s*\{.*$", "", m[1]))
            keys.update(m[1] for m in re.finditer(r'"name":\s*' + S, s))
        return keys

    def test_alle_texte_uebersetzt(self):
        d = self._dict()
        self.assertGreater(len(d), 200)
        missing = sorted(k for k in self._keys() if k not in d)
        self.assertEqual(missing, [], "texts without translation")
        for key, (de, es) in d.items():
            ph = sorted(re.findall(r"\{\w+\}", key))
            self.assertEqual(sorted(re.findall(r"\{\w+\}", de)), ph, key)
            self.assertEqual(sorted(re.findall(r"\{\w+\}", es)), ph, key)


if __name__ == "__main__":
    unittest.main()
