# Abhängigkeiten und externe Dienste

[English](THIRD-PARTY.md) · **Deutsch** · [Español](THIRD-PARTY.es.md)

Lichtkasten selbst steht unter der **GNU General Public License v3.0 oder später**
(siehe `LICENSE`) und **enthält keinen Code und keine Werke von Dritten**. Die
Symbole der Oberfläche sind eigene Zeichnungen.

Die folgenden Programme und Bibliotheken werden vom Benutzer separat installiert und
nicht mit Lichtkasten verbreitet. Sie behalten ihre eigenen Lizenzen.

## Separat zu installieren

| Komponente | Lizenz | Nutzung durch Lichtkasten |
|---|---|---|
| Python | PSF License | Laufzeitumgebung |
| Pillow | MIT-CMU (HPND) | als Python-Bibliothek importiert |
| tomli (nur Python 3.10) | MIT | als Python-Bibliothek importiert |
| ffmpeg / ffprobe (optional) | LGPL 2.1+ bzw. GPL 2+ (je nach Build) | als eigenständiges Programm aufgerufen |
| Leaflet (optional, für die Karte) | BSD-2-Clause | vom Server an den Browser ausgeliefert, wenn installiert |
| Leaflet.markercluster (optional) | MIT | wie Leaflet |

## Externe Dienste (Daten, keine Software)

| Dienst | Bedingungen |
|---|---|
| OpenStreetMap-Kartenkacheln (tile.openstreetmap.org) | Daten © OpenStreetMap-Mitwirkende, ODbL; Tile Usage Policy (Quellenangabe, geringe Last, eindeutiger User-Agent) |
| OpenStreetMap Deutschland (tile.openstreetmap.de) | © OpenStreetMap-Mitwirkende, ODbL; Nutzungsbedingungen von openstreetmap.de |
| OpenTopoMap | Kartenbild CC-BY-SA 3.0, Daten ODbL |
| CyclOSM, Humanitarian OSM (OSM France) | Daten ODbL; Nutzungsbedingungen von OSM France |
| Waymarked Trails (Wander-/Radwege) | CC-BY-SA 3.0 |
| Esri World Imagery (Satellit) | Nutzungsbedingungen von Esri; Quellenangabe erforderlich |
| Nominatim (Ortssuche) | Daten ODbL; Usage Policy: höchstens 1 Anfrage/s, eindeutiger User-Agent, keine Massenabfragen |

Die Quellenangaben erscheinen in der Karte. Anfragen an diese Dienste tragen einen
User-Agent mit der Projektadresse. Jeder Benutzer betreibt seinen eigenen Server und ist
für die Einhaltung der Nutzungsbedingungen dieser Dienste selbst verantwortlich.
