# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Start: python -m lichtkasten --root ~/Bilder"""

from __future__ import annotations

import argparse
import logging
import os
import socket
import sys
import threading
import webbrowser

from . import __version__, config, netaccess
from .cache import Cache
from .library import Library, PathError
from .server import make_server
from .video import Tools


def _lan_addresses() -> list[str]:
    addrs = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))  # keine Verbindung nötig, nur Routing
        addrs.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return sorted(addrs)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="lichtkasten", description="Local photo viewer",
                                 epilog=f"Configuration file: {config.default_path()}")
    ap.add_argument("root", nargs="?", default=None, help="photo folder (root)")
    ap.add_argument("--root", dest="root_opt", help="photo folder (alternative to the positional argument)")
    ap.add_argument("--port", type=int)
    ap.add_argument("--bind", help="who may connect, comma-separated: 127.0.0.1 = this computer only "
                    "(default), 0.0.0.0 = whole LAN, an address of this computer = only that network "
                    "interface (e.g. VPN), a network such as 192.168.2.0/24 or single devices such as "
                    "192.168.2.17 = only those (plus this computer)")
    ap.add_argument("--cache-dir", help="cache directory (default: ~/.cache/lichtkasten)")
    ap.add_argument("--cache-max-mb", type=int, help="limit for previews/videos")
    ap.add_argument("--tile-cache-max-mb", type=int, help="limit for map tiles")
    ap.add_argument("--transcode", choices=["auto", "always", "never"],
                    help="transcode videos to H.264 (auto: only when needed, e.g. HEVC)")
    ap.add_argument("--show-hidden", action="store_true", default=None, help="show hidden files/folders")
    ap.add_argument("--export-dir", help="suggested target folder for exports")
    ap.add_argument("--no-export", action="store_true", help="disable export (the server never writes)")
    ap.add_argument("--no-geocoding", action="store_true",
                    help="disable place search via Nominatim (file/folder names only)")
    ap.add_argument("--config", help="use another configuration file")
    ap.add_argument("--write-config", action="store_true",
                    help="write a configuration file with the current values and exit")
    ap.add_argument("--open", action="store_true", help="open the browser automatically")
    ap.add_argument("--tile-upstream", help=argparse.SUPPRESS)  # nur für Tests
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--version", action="version", version=__version__)
    a = ap.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    try:
        cfg, cfg_file = config.load(a.config)
    except (OSError, ValueError) as e:
        print(f"Error in the configuration: {e}", file=sys.stderr)
        return 2
    # Kommandozeile hat Vorrang
    for key, val in (("root", a.root_opt or a.root), ("port", a.port), ("bind", a.bind),
                     ("cache_dir", a.cache_dir), ("cache_max_mb", a.cache_max_mb),
                     ("tile_cache_max_mb", a.tile_cache_max_mb), ("transcode", a.transcode),
                     ("show_hidden", a.show_hidden), ("export_dir", a.export_dir)):
        if val is not None:
            cfg[key] = val
    cfg["root"] = os.path.abspath(os.path.expanduser(cfg["root"]))
    cfg["cache_dir"] = os.path.abspath(os.path.expanduser(cfg["cache_dir"]))
    if a.no_export:
        cfg["allow_export"] = False
    if a.no_geocoding:
        cfg["geocoding"] = False
    export_dir = os.path.abspath(os.path.expanduser(cfg["export_dir"])) if cfg["allow_export"] else ""

    try:
        access = netaccess.parse(cfg["bind"])
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2

    if a.write_config:
        path = a.config or config.default_path()
        if os.path.exists(path):
            print(f"{path} already exists – not overwritten.", file=sys.stderr)
            return 1
        config.write_template(path, cfg)
        print(f"Configuration written: {path}")
        return 0

    # Beim ersten Start eine Konfigurationsdatei mit Voreinstellungen anlegen,
    # damit man IP, Port, Fotoordner usw. dort einfach ändern kann.
    if not cfg_file and not a.config:
        try:
            tmpl = dict(config.DEFAULTS)
            tmpl["root"] = cfg["root"]
            config.write_template(config.default_path(), tmpl)
            cfg_file = config.default_path()
            print(f"Configuration file created: {cfg_file} (bind/port etc. can be changed there)")
        except OSError as e:
            logging.warning("Configuration file could not be created: %s", e)

    tools = Tools(cfg["transcode"])
    try:
        media_cache = Cache(os.path.join(cfg["cache_dir"], "media"), cfg["cache_max_mb"] * 1024 ** 2)
        tile_cache = Cache(os.path.join(cfg["cache_dir"], "tiles"), cfg["tile_cache_max_mb"] * 1024 ** 2)
        lib = Library(cfg["root"], media_cache, tools, cfg["show_hidden"])
    except PathError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"Error creating the cache {cfg['cache_dir']}: {e}", file=sys.stderr)
        return 2

    if not tools.available:
        logging.warning("ffmpeg/ffprobe not found – videos are served without transcoding "
                        "(HEVC Motion Photos may not play).")
    elif not tools.encoder:
        logging.warning("ffmpeg without H.264 encoder (Gentoo: media-video/ffmpeg with USE=x264) "
                        "– HEVC videos cannot be transcoded.")

    try:
        srv = make_server(lib, access, cfg["port"], a.tile_upstream, tile_cache,
                      cfg["tile_max_age_days"], export_dir, cfg["cache_dir"], cfg["geocoding"],
                          os.path.abspath(os.path.expanduser(cfg["data_dir"])), cfg["vendor_dirs"])
    except OSError as e:
        print(f"Error: cannot listen on {access.host} port {cfg['port']}: {e}", file=sys.stderr)
        return 2
    port = cfg["port"]
    if access.wildcard:
        urls = [str(a) for a in access.listen] or ["127.0.0.1"]
    else:
        urls = [access.host]
    url = f"http://{netaccess.url_host(urls[0])}:{port}/"
    print(f"Lichtkasten {__version__}")
    print(f"  Photos:     {lib.root}")
    print(f"  Cache:      {cfg['cache_dir']}")
    print(f"  Config:     {cfg_file}")
    v = srv.RequestHandlerClass.vendor
    if "leaflet" in v.found:
        print(f"  Leaflet:    {v.found['leaflet']}" + ("" if "markercluster" in v.found
              else "  (Leaflet.markercluster missing – map without clustering)"))
    else:
        print("  Leaflet:    not found – map not available (see README, section “Map (Leaflet)”)")
    print(f"  Address:    {url}")
    for ip in urls[1:]:
        print(f"              http://{netaccess.url_host(ip)}:{port}/")
    if access.wildcard and not access.listen:
        for ip in _lan_addresses():
            if ip != "127.0.0.1":
                print(f"  in LAN:     http://{ip}:{port}/")
    if access.allow is not None:
        print(f"  Allowed:    this computer, {access.describe_allowed()}")
    elif access.wildcard and not access.listen:
        print("  Allowed:    every device that can reach this computer")
    print("Quit with Ctrl+C")
    if a.open:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
