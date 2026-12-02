# Dependencies and external services

**English** · [Deutsch](THIRD-PARTY.de.md) · [Español](THIRD-PARTY.es.md)

Lichtkasten itself is licensed under the **GNU General Public License v3.0 or later**
(see `LICENSE`) and **contains no code and no works by third parties**. The icons of the
interface are original drawings.

The following programs and libraries are installed separately by the user and are not
distributed with Lichtkasten. They keep their own licences.

## To be installed separately

| Component | Licence | Use by Lichtkasten |
|---|---|---|
| Python | PSF License | runtime |
| Pillow | MIT-CMU (HPND) | imported as a Python library |
| tomli (Python 3.10 only) | MIT | imported as a Python library |
| ffmpeg / ffprobe (optional) | LGPL 2.1+ or GPL 2+ (depending on the build) | called as a separate program |
| Leaflet (optional, for the map) | BSD-2-Clause | delivered by the server to the browser if installed |
| Leaflet.markercluster (optional) | MIT | like Leaflet |

## External services (data, not software)

| Service | Terms |
|---|---|
| OpenStreetMap map tiles (tile.openstreetmap.org) | data © OpenStreetMap contributors, ODbL; Tile Usage Policy (attribution, low load, unique User-Agent) |
| OpenStreetMap Germany (tile.openstreetmap.de) | © OpenStreetMap contributors, ODbL; terms of openstreetmap.de |
| OpenTopoMap | map style CC-BY-SA 3.0, data ODbL |
| CyclOSM, Humanitarian OSM (OSM France) | data ODbL; terms of OSM France |
| Waymarked Trails (hiking/cycling routes) | CC-BY-SA 3.0 |
| Esri World Imagery (satellite) | Esri terms of use; attribution required |
| Nominatim (place search) | data ODbL; Usage Policy: at most 1 request/s, unique User-Agent, no bulk queries |

The attributions are shown on the map. Requests to these services carry a User-Agent with the
project address. Every user runs their own server and is responsible for complying with the
terms of use of these services.
