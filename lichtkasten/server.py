# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""HTTP-Server auf Basis der Python-Standardbibliothek.

Endpunkte (alle nur lesend):
  GET /                         Oberfläche (static/index.html)
  GET /static/...               Oberfläche: JS, CSS, Bibliotheken
  GET /api/config               Server-Fähigkeiten
  GET /api/tree?path=           Unterordner eines Ordners
  GET /api/folder?path=         Inhalt eines Ordners inkl. Metadaten
  GET /api/image?path=&v=       Vorschaubild (thumb | preview | pano)
  GET /api/original?path=       Originaldatei (Range-fähig)
  GET /api/video?path=[&motion=1]      abspielbares Video (Range-fähig)
  GET /api/videoinfo?path=[&motion=1]  Codec, Dauer, Bildrate
  GET /tiles/<ebene>/<z>/<x>/<y>.png   Kartenkacheln (zwischengespeichert)
"""

from __future__ import annotations

import json
import logging
import math
import mimetypes
import os
import re
import socket
import subprocess
import time
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__
from . import export as export_mod
from . import netaccess
from .dirindex import DirIndex
from .geocode import GeocodeError, Geocoder
from .guess import Guesser
from .userdata import Rotations
from .vendor import Vendor
from .photoindex import PhotoIndex
from .library import Library, PathError
from .tiles import TileError, TileProxy

log = logging.getLogger("lichtkasten")
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
_RANGE = re.compile(r"bytes=(\d*)-(\d*)$")
CHUNK = 256 * 1024
# Feste Typen für die Oberfläche: unter Windows kann die Registry z. B. .js als
# text/plain melden – dann lädt der Browser die JavaScript-Module nicht.
STATIC_TYPES = {".html": "text/html", ".js": "application/javascript", ".css": "text/css",
                ".svg": "image/svg+xml", ".png": "image/png", ".json": "application/json",
                ".txt": "text/plain"}
MEDIA_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
               ".gif": "image/gif", ".avif": "image/avif", ".mp4": "video/mp4", ".m4v": "video/mp4",
               ".webm": "video/webm", ".mov": "video/quicktime", ".mkv": "video/x-matroska"}
SEARCH_LIMIT = 600   # höchstens so viele Treffer werden vollständig ausgeliefert


class Handler(BaseHTTPRequestHandler):
    server_version = f"Lichtkasten/{__version__}"
    protocol_version = "HTTP/1.1"
    library: Library  # wird in make_server gesetzt
    export_dir: str = ""  # leer = Export abgeschaltet
    dirindex = None
    photoindex = None
    geocoder = None
    guesser = None
    vendor = None
    tiles: TileProxy

    # ------------------------------------------------------------ Grundgerüst
    def log_message(self, fmt, *args):  # leiser als die Voreinstellung
        log.debug("%s %s", self.address_string(), fmt % args)

    def do_HEAD(self):
        self._dispatch(head=True)

    def do_GET(self):
        self._dispatch(head=False)

    def do_POST(self):
        self.head = False
        url = urllib.parse.urlsplit(self.path)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 64 * 1024:
                return self._error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "too large")
            body = json.loads(self.rfile.read(n) or b"{}")
            if url.path == "/api/export":
                return self.post_export(body)
            if url.path == "/api/rotate":
                return self.post_rotate(body)
            return self._error(HTTPStatus.NOT_FOUND, "not found")
        except (export_mod.ExportError, PathError) as e:
            return self._error(HTTPStatus.BAD_REQUEST, str(e))
        except ValueError:
            return self._error(HTTPStatus.BAD_REQUEST, "invalid request")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            log.exception("Error in POST %s", self.path)
            self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "internal error")

    def _dispatch(self, head: bool):
        self.head = head
        url = urllib.parse.urlsplit(self.path)
        q = {k: v[-1] for k, v in urllib.parse.parse_qs(url.query).items()}
        route = url.path
        try:
            if route == "/" or route == "/index.html":
                return self._static("index.html")
            if route.startswith("/tiles/"):
                return self._tile(route)
            if route.startswith("/vendor/"):
                p = self.vendor.path(urllib.parse.unquote(route[len("/vendor/"):]))
                if not p:
                    return self._error(HTTPStatus.NOT_FOUND, "library not installed (see README: Map)")
                mime = STATIC_TYPES.get(os.path.splitext(p)[1].lower(), "application/octet-stream")
                if mime.startswith("text/") or mime == "application/javascript":
                    mime += "; charset=utf-8"
                return self._file(p, mime, cache="public, max-age=86400")
            if route.startswith("/static/"):
                return self._static(urllib.parse.unquote(route[len("/static/"):]))
            handler = getattr(self, "api_" + route[len("/api/"):], None) \
                if route.startswith("/api/") and route[5:].isidentifier() else None
            if handler is None:
                return self._error(HTTPStatus.NOT_FOUND, "not found")
            return handler(q)
        except PathError as e:
            return self._error(HTTPStatus.NOT_FOUND, str(e))
        except export_mod.ExportError as e:
            return self._error(HTTPStatus.BAD_REQUEST, str(e))
        except subprocess.CalledProcessError as e:
            log.warning("ffmpeg error: %s", (e.stderr or b"")[-500:])
            return self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "ffmpeg error")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            log.exception("Error in %s", self.path)
            try:
                self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "internal error")
            except Exception:
                pass

    # ------------------------------------------------------------ Antworten
    def _json(self, data, status=HTTPStatus.OK):
        body = json.dumps(_finite(data), ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if not self.head:
            self.wfile.write(body)

    def _error(self, status, msg):
        self._json({"error": msg}, status)

    def _file(self, path: str, mime: str, offset: int = 0, length: int | None = None,
              cache: str = "private, max-age=86400", download_name: str | None = None):
        """Datei (oder Bereich einer Datei) mit Range-Unterstützung senden."""
        if length is None:
            length = os.path.getsize(path) - offset
        start, end = 0, length - 1
        status = HTTPStatus.OK
        rng = self.headers.get("Range")
        if rng:
            m = _RANGE.match(rng.strip())
            if m and (m[1] or m[2]):
                if m[1]:
                    start = int(m[1])
                    end = min(int(m[2]), length - 1) if m[2] else length - 1
                else:  # Suffix: letzte n Bytes
                    start = max(0, length - int(m[2]))
                if start > end or start >= length:
                    self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    self.send_header("Content-Range", f"bytes */{length}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                status = HTTPStatus.PARTIAL_CONTENT
        n = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(n))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", cache)
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {start}-{end}/{length}")
        if download_name:
            self.send_header("Content-Disposition",
                             "attachment; filename*=UTF-8''" + urllib.parse.quote(download_name))
        self.end_headers()
        if self.head:
            return
        with open(path, "rb") as f:
            f.seek(offset + start)
            while n > 0:
                chunk = f.read(min(CHUNK, n))
                if not chunk:
                    break
                self.wfile.write(chunk)
                n -= len(chunk)

    def _static(self, rel: str):
        p = os.path.realpath(os.path.join(STATIC_DIR, rel))
        if not p.startswith(STATIC_DIR + os.sep) or not os.path.isfile(p):
            return self._error(HTTPStatus.NOT_FOUND, "not found")
        mime = STATIC_TYPES.get(os.path.splitext(p)[1].lower()) \
            or mimetypes.guess_type(p)[0] or "application/octet-stream"
        if mime.startswith("text/") or mime in ("application/javascript",):
            mime += "; charset=utf-8"
        self._file(p, mime, cache="no-cache")

    def _tile(self, route: str):
        m = re.fullmatch(r"/tiles/(\w+)/(\d+)/(\d+)/(\d+)\.png", route)
        if not m:
            return self._error(HTTPStatus.NOT_FOUND, "not found")
        try:
            path = self.tiles.get(m[1], int(m[2]), int(m[3]), int(m[4]))
        except TileError as e:
            return self._error(HTTPStatus.BAD_GATEWAY, str(e))
        except KeyError:
            return self._error(HTTPStatus.NOT_FOUND, "unknown map layer")
        with open(path, "rb") as f:
            mime = "image/jpeg" if f.read(2) == b"\xff\xd8" else "image/png"
        self._file(path, mime, cache="public, max-age=604800")

    # ------------------------------------------------------------ API
    def api_config(self, q):
        lib = self.library
        self._json({
            "version": __version__,
            "root_name": os.path.basename(lib.root) or "/",
            "ffmpeg": bool(lib.tools.ffmpeg),
            "h264_encoder": lib.tools.encoder,
            "transcode": lib.tools.transcode,
            "export": bool(self.export_dir),
            "vendor": self.vendor.status(),
            "map_layers": self.tiles.public_layers(),
            "tiles_via_server": True,
        })

    # ------------------------------------------------------------ Bestes Foto / Export
    def api_frames(self, q):
        data = export_mod.frames_info(self.library, q.get("path", ""))
        data["strip_url"] = "/api/strip?key=" + data.pop("strip_key")
        self._json(data)

    def api_strip(self, q):
        self._file(export_mod.strip_path(self.library, q.get("key", "")), "image/jpeg")

    def api_dirs(self, q):
        if not self.export_dir:
            return self._error(HTTPStatus.FORBIDDEN, "export is disabled")
        data = export_mod.list_dirs(q.get("path") or self.export_dir)
        data["default"] = self.export_dir
        self._json(data)

    def post_rotate(self, body):
        rel = str(body.get("path", "")).strip("/")
        p, info = self.library.media_file(rel)
        if info["kind"] in ("video", "pano"):
            return self._error(HTTPStatus.BAD_REQUEST, "videos and panoramas cannot be rotated")
        try:
            self.library.rotations.set(rel, int(body.get("deg", 0)))
        except OSError as e:
            return self._error(HTTPStatus.INTERNAL_SERVER_ERROR, f"saving failed: {e.strerror}")
        self._json(self.library.present(info, rel))

    def post_export(self, body):
        if not self.export_dir:
            return self._error(HTTPStatus.FORBIDDEN, "export is disabled")
        t = body.get("t")
        out = export_mod.export(self.library, str(body.get("path", "")), str(body.get("what", "")),
                                str(body.get("dir", "")), str(body.get("name", "")),
                                float(t) if t is not None else None)
        log.info("Exportiert: %s", out)
        self._json({"saved": out})

    def api_search(self, q):
        text = (q.get("q") or "").strip()[:200]
        if not text:
            return self._error(HTTPStatus.BAD_REQUEST, "no search term")
        pidx, lib = self.photoindex, self.library
        st = pidx.state
        if not st["running"] and (st["finished"] is None or time.time() - st["finished"] > 600):
            pidx.start_background()  # neue Fotos aufnehmen
        result = {"query": text, "places": [], "place": None, "note": None}
        try:
            result["places"] = self.geocoder.lookup(text, q.get("lang", "en"))
        except GeocodeError as e:
            result["note"] = str(e)
        hits: dict[str, dict] = {}
        if result["places"]:
            try:
                i = min(max(int(q.get("place", 0)), 0), len(result["places"]) - 1)
            except ValueError:
                i = 0
            place = dict(result["places"][i])
            try:
                if q.get("radius"):
                    place["radius_km"] = min(max(float(q["radius"]), 0.1), 500.0)
            except ValueError:
                pass
            result["place"] = place
            for rel, name, dist in pidx.near(place["lat"], place["lon"], place["radius_km"], 1500):
                p = f"{rel}/{name}" if rel else name
                hits[p] = {"reason": "radius", "dist_km": round(dist, 2)}
        files, folders = pidx.text(text, 1500)
        for rel, name, why in files:
            p = f"{rel}/{name}" if rel else name
            hits.setdefault(p, {"reason": why})
        paths = list(hits)[:SEARCH_LIMIT]
        items = []
        for p, info in zip(paths, lib._pool.map(lambda p: lib._safe_info(lib.resolve(p)), paths)):
            if info:
                info = lib.present(info, p)
                info["match"] = hits[p]
                items.append(info)
        result["guess_pending"] = self._attach_guesses(items, q.get("g", "1") == "1")
        items.sort(key=lambda i: (i.get("taken") or "", i["path"]))
        result.update(items=items, total=len(hits), limited=len(hits) > SEARCH_LIMIT,
                      folders=[{"name": os.path.basename(f), "path": f} for f in folders[:60]],
                      index={"running": st["running"], "dirs_done": st["dirs_done"], "photos": st["photos"]})
        self._json(result)

    def _attach_guesses(self, items, enabled=True) -> int:
        """Fotos ohne GPS bekommen eine Ortsschätzung aus dem Ordnernamen (gps_guess)."""
        if not enabled or not self.guesser:
            return 0
        cache, pending = {}, 0
        for it in items:
            if it.get("gps"):
                continue
            f = it.get("folder", "")
            if f not in cache:
                cache[f] = self.guesser.guess(f)
                pending += cache[f][1] and not cache[f][0]
            g = cache[f][0]
            if g:
                it["gps_guess"] = g
        return pending

    def api_overview(self, q):
        ov = self.dirindex.overview(q.get("path", ""))
        pending = 0
        if q.get("g", "1") == "1" and self.guesser:
            for d in ov["dirs"]:
                if d.get("lat") is None:
                    g, p = self.guesser.guess(d["path"])
                    if g:
                        d["guess"] = g
                    elif p:
                        pending += 1
        ov["guess_pending"] = pending
        self._json(ov)

    def api_gpx(self, q):
        self._json(self.library.track(q.get("path", "")))

    def api_tree(self, q):
        self._json(self.library.tree(q.get("path", "")))

    def api_folder(self, q):
        data = self.library.folder(q.get("path", ""), recursive=q.get("r") == "1")
        data["guess_pending"] = self._attach_guesses(data["items"], q.get("g", "1") == "1")
        self._json(data)

    def api_image(self, q):
        path, mime = self.library.rendition(q.get("path", ""), q.get("v", "thumb"))
        self._file(path, mime)

    def api_original(self, q):
        p, info = self.library.media_file(q.get("path", ""))
        mime = MEDIA_TYPES.get(os.path.splitext(p)[1].lower()) or mimetypes.guess_type(p)[0] or "application/octet-stream"
        self._file(p, mime, download_name=info["name"] if q.get("download") else None)

    def api_video(self, q):
        path, offset, length, mime = self.library.playable(
            q.get("path", ""), motion=q.get("motion") == "1", small=q.get("q") == "s")
        self._file(path, mime, offset, length)

    def api_videoinfo(self, q):
        if q.get("motion") == "1":
            raw, _, m = self.library.motion_raw(q.get("path", ""))
            data = self.library.video_info(raw)
            data["ts_us"] = m.get("ts_us")
        else:
            p, _ = self.library.media_file(q.get("path", ""))
            data = self.library.video_info(p)
        self._json(data)


def _finite(v):
    """NaN/Unendlich sind kein gültiges JSON -> durch null ersetzen."""
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, dict):
        return {k: _finite(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_finite(x) for x in v]
    return v


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    access: netaccess.Access | None = None

    def server_bind(self):
        if self.address_family == socket.AF_INET6:
            try:  # "::" nimmt auch IPv4-Verbindungen an
                self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            except (OSError, AttributeError):
                pass
        super().server_bind()

    def verify_request(self, request, client_address) -> bool:
        acc = self.access
        if acc is None or (acc.allow is None and acc.local_only is None):
            return True
        try:
            local = request.getsockname()[0]
        except OSError:
            local = None
        if acc.permits(client_address[0], local):
            return True
        log.info("access denied: %s (not allowed by bind)", client_address[0])
        try:
            msg = b"403 Forbidden - this device is not allowed (see bind in the Lichtkasten configuration)\n"
            request.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain\r\n"
                            b"Connection: close\r\nContent-Length: " + str(len(msg)).encode()
                            + b"\r\n\r\n" + msg)
        except OSError:
            pass
        return False


def make_server(library: Library, host, port: int,
                tile_upstream: str | None = None, tile_cache=None,
                tile_max_age_days: float = 60, export_dir: str = "",
                index_dir: str | None = None, geocoding: bool = True,
                data_dir: str | None = None, vendor_dirs: list | None = None) -> Server:
    tiles = TileProxy(tile_cache or library.cache, tile_upstream, tile_max_age_days)
    idx_dir = index_dir or os.path.dirname(library.cache.base)
    dirindex = DirIndex(library, idx_dir)
    photoindex = PhotoIndex(library, idx_dir)
    photoindex.start_background()
    geocoder = Geocoder(idx_dir, geocoding)
    library.rotations = Rotations(data_dir or os.path.join(idx_dir, "daten"), library.root)
    handler = type("BoundHandler", (Handler,), {"library": library, "tiles": tiles,
                                                "export_dir": export_dir, "dirindex": dirindex,
                                                "photoindex": photoindex, "geocoder": geocoder,
                                                "guesser": Guesser(geocoder),
                                                "vendor": Vendor(vendor_dirs)})
    access = host if isinstance(host, netaccess.Access) else netaccess.parse(host)
    cls = type("BoundServer", (Server,), {"address_family": access.family, "access": access})
    try:
        return cls((access.host, port), handler)
    except OSError:
        if access.host != "::":
            raise
        # Rechner ohne IPv6: auf allen IPv4-Schnittstellen lauschen
        access.host = "0.0.0.0"
        cls.address_family = access.family
        return cls((access.host, port), handler)
