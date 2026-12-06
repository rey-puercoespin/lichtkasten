# Lichtkasten

[English](README.md) · **Deutsch** · [Español](README.es.md)

![Galerie mit Karte: Fotos, GPX-Track und Ordner einer Reise](docs/screenshots/trip.jpg)

Schlanker, lokaler Fotobetrachter für den Browser (Firefox, Tablet oder Handy im LAN). Er zeigt
die Fotoordner zusammen mit Karte, GPX-Tracks und Zeitleiste – und kann mit den besonderen
Formaten von Google-Pixel-Smartphones richtig umgehen, die die meisten Betrachter nur als
einfache Bilder zeigen:

* Karte der Fotos und Ordner (OpenStreetMap-Stile, OpenTopoMap, Wander- und Radwege)
* GPX-Tracks, Zeitleiste, Suche nach Ort oder Dateiname – Galerie, Karte und Zeitleiste filtern sich gegenseitig
* Motion Photos (auch mit Ultra HDR; HEVC-Video wird automatisch nach H.264 umkodiert)
* „Bestes Foto wählen“ aus dem Motion-Video (Top-Foto) und Export in einen frei wählbaren Ordner
* Panoramen und Photo Spheres in 3D – auch wenn sie nur ein Segment der Kugel abdecken; auch
  Panoramen neuerer Pixel-Handys, aus Hugin und (geschätzt) von anderen Handys wie Samsung
* Serienaufnahmen neuerer Pixel-Handys („Magische Aufnahme“, `.MC.jpg`) werden gruppiert
* Datensparmodus für den Zugriff über Mobilfunk/VPN
* Oberfläche auf Englisch, Deutsch und Spanisch

Kein Datenbankserver, kein Docker. Die Originaldateien werden nie verändert.

## Bildschirmfotos

| | |
|---|---|
| ![Startseite: Reisen auf der Karte und in der Zeitleiste](docs/screenshots/home.jpg) | ![Foto mit Info-Bereich und Mini-Karte](docs/screenshots/viewer.jpg) |
| Startseite: Reisen auf der Karte und in der Zeitleiste | Foto mit Info-Bereich und Mini-Karte |
| ![Panorama im 3D-Viewer](docs/screenshots/pano.jpg) | ![Bestes Foto aus einem Motion Photo wählen](docs/screenshots/best.jpg) |
| Panorama im 3D-Viewer | Bestes Foto aus einem Motion Photo wählen |

<img src="docs/screenshots/mobile.jpg" alt="Am Handy" width="280"> 

Am Handy

*Die Demo-Bilder auf den Bildschirmfotos sind vom Autor per Programm erzeugt (keine echten Fotos; siehe `tools/make_demo_library.py`). Kartendaten © OpenStreetMap-Mitwirkende (ODbL), Kartendarstellung openstreetmap.org (CC BY-SA 2.0).*

## Über dieses Projekt

* **Vollständig mit Claude erstellt.** Programmcode, Dokumentation, Symbole und Übersetzungen
  hat Claude, der KI-Assistent von Anthropic, nach meinen Vorgaben und Tests geschrieben.
* **Privat, nicht kommerziell.** Dies ist ein rein privates Hobby-Repository ohne kommerzielle
  Interessen. Es wird nichts verkauft, es gibt keine Werbung und es werden keine Daten erhoben.
* **Rechteverletzungen.** Wer meint, dass dieses Projekt seine Rechte verletzt (Urheberrecht,
  Markenrecht oder sonstige), möge mich bitte direkt kontaktieren – z. B. über ein Issue auf
  GitHub oder über mein GitHub-Profil [rey-puercoespin](https://github.com/rey-puercoespin).
  Ich entferne dann die betroffenen Inhalte bzw. lösche das Repository, ohne dass es eines
  rechtlichen Vorgehens bedarf.
* **Kaum oder keine Weiterentwicklung.** Das Projekt wird voraussichtlich nicht oder höchstens
  sporadisch weiterentwickelt. Issues und Pull Requests bleiben eventuell unbeantwortet. Wer
  mehr daraus machen möchte, erstellt bitte einen Fork – die GPL erlaubt das ausdrücklich.

## Haftungsausschluss

Diese Software wird **„wie besehen“ und ohne jede Gewährleistung** bereitgestellt, weder
ausdrücklich noch stillschweigend, einschließlich – aber nicht beschränkt auf – die
Gewährleistung der Marktgängigkeit, der Eignung für einen bestimmten Zweck und der
Nichtverletzung von Rechten Dritter. **Die Nutzung erfolgt auf eigene Gefahr.** Soweit
gesetzlich zulässig, haftet der Autor nicht für Schäden, die aus der Nutzung oder der
Unmöglichkeit der Nutzung entstehen – insbesondere nicht für Datenverlust, beschädigte Dateien,
Hardwareschäden, Kosten für mobile Daten oder Probleme durch Dienste Dritter. Es gelten die
Abschnitte 15 und 16 der GNU General Public License (`LICENSE`). Zwingende gesetzliche
Haftung (z. B. bei Vorsatz) bleibt unberührt.

Lichtkasten ist so gebaut, dass es die Originaldateien nie verändert; es schreibt nur in den
Zwischenspeicher, in seinen Datenordner und – auf ausdrücklichen Wunsch – in den gewählten
Exportordner. Trotzdem gilt: **Sichern Sie Ihre Fotos.** Wer den Server in einem Netzwerk
erreichbar macht, ist für dessen Absicherung selbst verantwortlich; er hat kein Passwort und ist
nur für ein privates LAN gedacht. Ebenso ist jeder Benutzer selbst für die Einhaltung der
Nutzungsbedingungen der angesprochenen externen Dienste verantwortlich (Kartenkacheln,
Ortssuche – siehe [THIRD-PARTY.de.md](THIRD-PARTY.de.md)).

Das Projekt wurde mit einer KI erzeugt. Der Code wurde getestet, aber nicht Zeile für Zeile von
einer Fachperson geprüft und kann Fehler enthalten.

## Voraussetzungen

Lichtkasten ist reines Python – es gibt nichts zu kompilieren und keinen Installer.
Benötigt werden nur:

| Was | Mindestversion | Wofür |
|---|---|---|
| **Python** | 3.10 (empfohlen ≥ 3.11) | Programm |
| **Pillow** (Python-Paket) | 9.1, mit JPEG- und WebP-Unterstützung | Vorschaubilder, EXIF |
| **tomli** (Python-Paket) | nur bei Python 3.10 | Konfigurationsdatei lesen |
| **ffmpeg** inkl. **ffprobe** (Programm), mit H.264-Encoder (libx264 oder libopenh264) | – | Motion-Videos (HEVC → H.264), Video-Vorschaubilder, „Bestes Foto“ |
| **Leaflet** (JavaScript-Bibliothek) | 1.7 | Karte |
| **Leaflet.markercluster** (JavaScript-Bibliothek) | 1.4 | Gruppieren der Marker auf der Karte (optional) |

ffmpeg ist optional: Ohne ffmpeg funktionieren Fotos, Panoramen, Karte und Suche, aber
HEVC-Motion-Videos spielen in Firefox evtl. nicht und „Bestes Foto wählen“ fehlt.
Leaflet ist ebenfalls optional, wird aber für die Karte gebraucht – Lichtkasten enthält keine
Fremdbibliotheken, siehe Abschnitt **Karte (Leaflet)** unten.
Ein Browser (Firefox, Chrome …) auf dem anzeigenden Gerät genügt – dort wird nichts installiert.

Die Python-Pakete stehen auch in `requirements.txt`.

### Gentoo (nur Haupt-Repository, keine Overlays)

```bash
emerge --ask dev-lang/python dev-python/pillow media-video/ffmpeg
```

* `dev-python/pillow` mit USE `jpeg webp`, `media-video/ffmpeg` mit USE `x264`

### Debian 12 / Ubuntu 24.04 und neuer (auch Linux Mint, Raspberry Pi OS)

```bash
sudo apt install python3 python3-pil ffmpeg
```

Ubuntu 22.04 bringt zu altes Python/Pillow mit – dort den Weg über **venv** (unten) nehmen,
ffmpeg aber trotzdem mit `sudo apt install ffmpeg python3-venv` installieren.

### Fedora

```bash
sudo dnf install python3 python3-pillow ffmpeg-free
```

Für libx264 statt libopenh264 das `ffmpeg` aus RPM Fusion verwenden.

### Arch Linux / Manjaro

```bash
sudo pacman -S python python-pillow ffmpeg
```

### Windows 10/11

* Python ≥ 3.11 von python.org oder `winget install Python.Python.3.12`
  (bei der Installation „Add python.exe to PATH“ anhaken)
* ffmpeg: `winget install Gyan.FFmpeg` (enthält ffprobe und libx264); danach neues Terminal öffnen
* Pillow im Lichtkasten-Ordner: `py -m pip install -r requirements.txt`
* Start: `py -m lichtkasten "C:\Users\<Name>\Pictures"`
* Für Zugriff im LAN fragt die Windows-Firewall beim ersten Start mit `--bind 0.0.0.0` nach – „Private Netzwerke“ erlauben.
* Cache, Konfiguration und Daten liegen unter `%LOCALAPPDATA%\Lichtkasten\`.

### macOS (Homebrew)

```bash
brew install python ffmpeg
```

Pillow dann über **venv** (unten) installieren.

### Android mit Termux

```bash
pkg install python python-pillow ffmpeg
```

```bash
termux-setup-storage
```

Fotos liegen dann z. B. unter `~/storage/dcim/Camera`. Start im Lichtkasten-Ordner mit
`python -m lichtkasten ~/storage/dcim/Camera` und im Browser des Handys
`http://127.0.0.1:8080/` öffnen (mit `--bind 0.0.0.0` auch für andere Geräte im WLAN).

### Beliebiges System mit venv und pip

Funktioniert überall, wo Python ≥ 3.10 läuft; ffmpeg kommt aus dem System (siehe oben).

```bash
python3 -m venv .venv
```

```bash
. .venv/bin/activate
```

(Windows: `.venv\Scripts\activate`)

```bash
pip install -r requirements.txt
```

Danach im selben Terminal `python -m lichtkasten …` starten.

### Karte (Leaflet)

Lichtkasten enthält keinen Code von Dritten. Für die Karte wird **Leaflet** benötigt, für das
Gruppieren der Marker zusätzlich **Leaflet.markercluster**. Ohne Leaflet funktioniert alles
außer der Karte. Beim Start zeigt Lichtkasten an, ob und wo Leaflet gefunden wurde. Gesucht wird
automatisch an diesen Orten:

* Debian/Ubuntu-Pakete: `/usr/share/javascript/leaflet/`
* `~/.local/share/lichtkasten/vendor/` (Windows: `%LOCALAPPDATA%\Lichtkasten\Daten\vendor\`)
* `vendor/` im Lichtkasten-Ordner
* jeweils auch in `node_modules/leaflet/dist` und `node_modules/leaflet.markercluster/dist`
  (npm), sowie globale npm-Installationen
* weitere Ordner über `vendor_dirs` in der Konfigurationsdatei

Benötigt werden aus Leaflet `leaflet.js`, `leaflet.css` und der Ordner `images/`, aus
Leaflet.markercluster `leaflet.markercluster.js` und `MarkerCluster.css`.

**Debian / Ubuntu / Raspberry Pi OS:**

```bash
sudo apt install libjs-leaflet libjs-leaflet.markercluster
```

**Alle Systeme mit npm** (Node.js), in den Datenordner von Lichtkasten:

```bash
npm install --prefix ~/.local/share/lichtkasten/vendor leaflet@1.9 leaflet.markercluster@1.5
```

(Windows: `--prefix "%LOCALAPPDATA%\Lichtkasten\Daten\vendor"`)

**Ohne Paketverwaltung:** Leaflet von der offiziellen Webseite herunterladen
(leafletjs.com, „Download“) bzw. Leaflet.markercluster von seiner Projektseite, entpacken und
die genannten Dateien nach `~/.local/share/lichtkasten/vendor/` kopieren (Leaflet direkt dort,
markercluster ebenfalls dort oder in einem Unterordner `leaflet.markercluster/`).

## Start

```bash
cd lichtkasten
python -m lichtkasten ~/Bilder                    # nur dieser Rechner
python -m lichtkasten ~/Bilder --bind 0.0.0.0     # auch im LAN (Tablet, Handy)
python -m lichtkasten ~/Bilder --bind 192.168.2.0/24             # nur Geräte aus diesem Netz
python -m lichtkasten ~/Bilder --bind 192.168.2.17,192.168.2.23  # nur diese zwei Geräte
python -m lichtkasten ~/Bilder --bind 10.8.0.1    # nur über diese Netzwerkschnittstelle (z. B. VPN)
```

**Wer zugreifen darf (`--bind` / `bind`)** – ein Eintrag oder mehrere, durch Komma getrennt:

| Eintrag | Bedeutung |
| --- | --- |
| `127.0.0.1` | nur dieser Rechner (Voreinstellung) |
| `0.0.0.0` | jedes Gerät, das diesen Rechner erreicht (alle Netzwerkschnittstellen) |
| eine Adresse **dieses** Rechners, z. B. `192.168.2.5` oder die VPN-Adresse `10.8.0.1` | nur über diese Netzwerkschnittstelle – nützlich bei mehreren Netzwerkkarten oder VPN |
| ein Netz, z. B. `192.168.2.0/24` | nur Geräte aus diesem Netz |
| ein anderes Gerät, z. B. `192.168.2.17` | nur dieses Gerät |

Netze und einzelne Geräte lassen sich kombinieren (`192.168.2.0/24,10.8.0.7`); dieser Rechner
selbst darf immer. Andere Geräte erhalten „403 Forbidden“. Ein Netz braucht die Präfixlänge:
`192.168.2.0` allein wird mit dem Hinweis auf `192.168.2.0/24` abgelehnt. IPv6 funktioniert
genauso (`fd00::/8`). Die erlaubten Geräte werden beim Start angezeigt.

Dann im Browser `http://127.0.0.1:8080/` öffnen. Weitere Optionen: `python -m lichtkasten --help`.

**Sprache:** Voreingestellt ist Englisch. Deutsch und Spanisch lassen sich in den Einstellungen
(Zahnrad, erster Eintrag „Language · Sprache · Idioma“) wählen. Die Einstellung gilt pro Gerät.
Die Ausgaben im Terminal sind englisch.

Bedienung: Ordnerbaum links (Taste `M` blendet ihn ein/aus), Bildgröße mit dem Regler,
`+`/`-` oder Strg + Mausrad, `Rücktaste` = übergeordneter Ordner. Motion Photos spielen
beim Überfahren mit der Maus ab.

Vollbildansicht: `←`/`→` blättern, `Esc` schließen, `I` Informationen, `F` Vollbild,
Mausrad/Doppelklick/zwei Finger = Zoom, Wischen = blättern, nach unten wischen = schließen.
Einmal auf das Bild tippen/klicken blendet alle Schaltflächen aus (nur noch das Bild ist zu
sehen), nochmal tippen/klicken blendet sie wieder ein.
Motion Photos spielen beim Öffnen einmal ab (`Leertaste` = erneut). Panoramen öffnen in 3D:
ziehen zum Umschauen, `P` wechselt zwischen 3D und flach, `Leertaste` = automatischer Schwenk.

Welche Panoramen in 3D öffnen:

* **mit genauer Geometrie:** Panoramen und Photo Spheres älterer Pixel-Handys, z. B. Pixel 6 (und
  alles andere mit GPano-Metadaten) sowie mit **Hugin** zusammengesetzte Panoramen
  (equirektangulare, zylindrische oder Mercator-Projektion – aus dem Kommentar, den Hugin in die
  Datei schreibt).
* **neuere Pixel-Handys (ab Pixel 8):** Die Kamera-App schreibt kein GPano mehr, nur noch eine
  Panorama-Kennung. Lichtkasten erkennt sie und berechnet die Geometrie aus Brennweite und
  Seitenverhältnis; das wurde an echten Panoramen nachgemessen (Abweichung wenige Prozent). Das
  Symbol zeigt „≈“.
* **geschätzt:** Panoramen ganz ohne solche Angaben, z. B. von **Samsung**-Handys oder anderen
  Kamera-Apps. Lichtkasten schätzt den Bildwinkel aus Seitenverhältnis und Brennweite; das
  Symbol zeigt dann „≈“. Der Eintrag „3D für Panoramen ohne Metadaten“ in den Einstellungen
  steuert das: *aus*, *erkennbare Panoramen* (Voreinstellung: Dateiname mit PANO/Panorama oder
  die Samsung-Panorama-Kennung) oder *alle Breitbilder* (Seitenverhältnis ab 2,5 : 1). Wirkt ein
  geschätztes Panorama gestreckt oder gestaucht, zeigt `P` es flach.

**Serienaufnahmen** („Magische Aufnahme“ neuerer Pixel-Handys, Dateien `….MC.jpg`): mehrere
Standbilder aus einer kurzen Aufnahme. Lichtkasten fasst sie zusammen – das Info-Panel (`I`)
zeigt die Serie mit Schaltflächen, um zwischen ihren Fotos zu springen.

**Bestes Foto wählen** (Motion Photos, Taste `B`): Filmstreifen mit allen Einzelbildern des
Motion-Videos, das Originalstandbild ist gelb markiert. Antippen/Ziehen wählt ein Bild, `,`/`.` oder
`←`/`→` gehen Bild für Bild. **Exportieren** (Taste `E`) speichert das gewählte Bild
(Videoauflösung, mit Datum/GPS/Kamera des Originals), das Standbild ohne Video, das Motion-Video
oder eine Kopie des Originals in einen frei wählbaren Ordner auf dem Server. Die Originaldatei
wird nie verändert, vorhandene Dateien werden nie überschrieben. Vorgeschlagener Ordner:
`export_dir` in der Konfiguration (Standard `Lichtkasten-Export` im Bilderordner); `--no-export`
bzw. `allow_export = false` schaltet den Export ab.

**Karte** (Taste `K` oder Kartensymbol): alle Fotos des Ordners mit Ortsangabe, gruppiert,
mit Blickrichtungen und optionaler Route. Kacheln laufen über den Lichtkasten-Server und werden
zwischengespeichert. Kartenstile: OpenStreetMap Standard (Mapnik, voreingestellt),
OpenStreetMap Deutschland, OpenTopoMap, CyclOSM, Humanitär (HOT), Satellit (Esri);
Overlays: Wanderwege, Radwege (Waymarked Trails). Der Server braucht Internetzugang zu den
Kachelservern; schlägt ein Abruf fehl, steht der Grund im Terminal („Map tile … failed“).
Alternativ lädt der Browser die Kacheln direkt (Einstellung „Kartenkacheln direkt laden“).

**GPX-Tracks:** Liegen im „Reiseordner“ (Ordner direkt unter dem Fotoordner, z. B.
`~/Bilder/2024 Norwegen/`) GPX-Dateien – direkt darin oder in Unterordnern wie `gpx/` –,
erscheinen sie auf der Karte des Reiseordners und aller seiner Unterordner. Im Fotoordner selbst
wird nicht gesucht. Tracks, deren Zeit zu den Fotos des geöffneten Ordners passt, werden farbig
hervorgehoben, die übrigen grau gestrichelt. Klick auf einen Track zeigt Name, Datum, Dauer,
Strecke und Höhenmeter. Ein-/ausblendbar über „GPX-Tracks“ in der Ebenenauswahl – auch in der
Mini-Karte im Info-Bereich der Einzelbildansicht; dort wird der Track hervorgehoben, der zur
Aufnahmezeit des Fotos passt.

**Ordner auf der Karte:** Hat der geöffnete Ordner Unterordner (z. B. im Hauptordner die
Reisen, in einer Reise die Tage), erscheint jeder Unterordner mit Vorschaubild und Namen an
seinem mittleren Aufnahmeort; ein Klick öffnet ihn. Ermittelt wird das aus **Stichproben**
(höchstens 6 Fotos je Ordner, nur der Dateikopf) und den Dateinamen; das Ergebnis wird in
`~/.cache/lichtkasten/index/ordner.json` gespeichert und nur bei Änderungen eines Ordners neu
berechnet. Ein-/ausblendbar über „Unterordner“ in der Ebenenauswahl.

**Zeitleiste** (Taste `Z` oder Symbol oben): Unterordner als Balken über ihren Zeitraum mit
Namensschild, Fotos des Ordners als orange Striche. Klick auf ein Schild öffnet den Ordner,
Klick auf einen Strich das Foto. Mausrad/zwei Finger zoomen (Jahre → Monate → Tage → Stunden),
Ziehen verschiebt, „Alles“ zeigt den gesamten Zeitraum.

**Ansicht „Ordner | Alle Fotos“:** Im Ordnerkopf umschaltbar. „Alle Fotos“ zeigt die Bilder
aller Unterordner (bis 6 Ebenen, höchstens 3000), gruppiert nach Unterordner mit klickbarer
Überschrift.

**Synchron filtern** (ein Schalter – in der Karte unten links, in der Zeitleiste und in den
Einstellungen): Galerie, Karte und Zeitleiste zeigen dann dieselben Fotos und Ordner, nämlich
nur, was im **Kartenausschnitt** und im **Zeitraum der Zeitleiste** liegt. Zoomt man die Karte,
passt sich die Zeitleiste an die verbleibenden Fotos an; schränkt man die Zeitleiste ein, zeigt
die Karte nur noch Fotos/Ordner aus diesem Zeitraum (die Karte selbst springt dabei nicht).
Ordnerkarten und Suchergebnisse werden genauso gefiltert. Eine Leiste über der Galerie zeigt
„x von y“ und hebt den Filter auf. Fotos und Ordner ohne bekannten Ort (weder GPS noch
geschätzter Ort) sind nicht auf der Karte und werden daher ebenfalls ausgeblendet; solange Orte
aus Ordnernamen noch ermittelt werden, steht ein Hinweis in der Leiste. Der Filter bleibt
aktiv, wenn Karte/Zeitleiste geschlossen werden (z. B. am Handy, um die Galerie zu sehen).
Die Zeitleiste hat Knöpfe ‹ › zum Verschieben (praktisch auf dem Handy, wo Wischen am Rand mit
den Systemgesten kollidiert).

**Größen einstellen:** Breite des Ordnerbaums (rechter Rand), Breite der Karte (linker Rand) und
Höhe der Zeitleiste (oberer Rand) lassen sich durch Ziehen am Rand ändern. Am Handy liegt die
Karte oben (Galerie darunter sichtbar) und ihre Höhe wird am Balken am unteren Kartenrand
verstellt; Zeitleiste und Ordnermenü haben dort gut greifbare Griffe. Die Größen werden pro
Gerät gespeichert (getrennt für Handy- und PC-Ansicht); Doppelklick/-tippen auf einen Griff
stellt die Standardgröße wieder her.

**Home-Knopf** (Haus oben links): zurück zur Startseite (Fotoordner). Am Handy lässt sich die
obere Leiste seitlich wischen, falls sie nicht in voller Breite passt.

**Drehen** (Viewer: Knöpfe oder `R` / `Umschalt+R`): Die Originaldatei bleibt unverändert; die
Drehung wird in `~/.local/share/lichtkasten/drehungen.json` gespeichert (bewusst nicht im Cache)
und gilt für Galerie, Viewer und Export (Standbild, Einzelbild).

**Ort aus Ordnernamen schätzen:** Fotos ohne GPS erscheinen auf der Karte am Ort, der zum
Ordnernamen passt (z. B. „2024 Norwegen/Tag 3 Bergen“ → Bergen; Jahreszahlen und Füllwörter wie
„Tag“, „Urlaub“ werden entfernt – auch englische und spanische). Nachgeschlagen über Nominatim im
Hintergrund, zwischengespeichert. Geschätzte Orte sind gestrichelt und mit „?“ markiert.
Ein-/ausschaltbar in der Ebenenauswahl der Karte („Geschätzte Orte“) oder in den Einstellungen.

**Farbschema:** hell, dunkel oder wie System (Einstellungen).

**Zeitangaben nach Aufnahmezeit oder Dateidatum** (Einstellungen): Das Dateidatum (Änderungszeit)
ist oft falsch, z. B. nach dem Kopieren. Standard ist die Aufnahmezeit aus den Metadaten (EXIF;
ersatzweise aus dem Pixel-Dateinamen, zuletzt das Dateidatum). Die Einstellung wirkt auf
Zeitleiste, Tagesüberschriften, die Sortierung „Datum“ und den Zeitfilter. Der Info-Bereich
zeigt immer beide Angaben, woher die Aufnahmezeit stammt und ob das Dateidatum abweicht.

**Suche** (Feld oben, Taste `/`): findet gleichzeitig
* **Orte** – z. B. „Hamburg“: Der Name wird über OpenStreetMap **Nominatim** in Koordinaten
  umgerechnet, gefunden werden alle Fotos im Umkreis (Radius automatisch nach Größe des Orts,
  wählbar 0,5–100 km; bei mehrdeutigen Namen ist der Ort auswählbar). Auch Koordinaten wie
  `53.55, 9.99` sind möglich. Gesendet wird nur der Suchbegriff; Ergebnisse werden in
  `~/.cache/lichtkasten/index/orte.json` gespeichert. Abschaltbar mit `geocoding = false`
  bzw. `--no-geocoding`.
* **Datei- und Ordnernamen** (ohne Rücksicht auf Groß-/Kleinschreibung und Akzente),
* **Ortsfelder in den Metadaten** (XMP `photoshop:City/State/Country`, IPTC-Location, Titel),
  falls vorhanden – Pixel-Fotos selbst enthalten nur Koordinaten.

Dafür liest der Server im Hintergrund einmalig von allen Fotos den Dateikopf (GPS, Datum,
Ortsfelder) und speichert das in `~/.cache/lichtkasten/index/fotos.json`; danach werden nur
geänderte Ordner neu gelesen. Ergebnisse erscheinen wie ein Ordner (Galerie, Viewer, Karte mit
Suchkreis, Zeitleiste).

**Einstellungen** (Zahnrad, pro Gerät): Sprache, Farbschema, Zeitangaben, Datensparmodus
(kleinere Bilder/Videos, kein Vorladen – für Mobilfunk/VPN), Anzahl Ordner-Spalten, Motion
Photos automatisch einmal/endlos/aus, geschätzte Orte, synchron filtern, Kacheln direkt laden.

**Zwischenspeicher:** standardmäßig `~/.cache/lichtkasten/` mit den Unterordnern `media`
(Vorschaubilder, umkodierte Videos; Limit 2 GB) und `tiles` (Kartenkacheln; Limit 2 GB,
Kacheln werden nach 60 Tagen erneuert – ist der Kachelserver nicht erreichbar, wird die alte
Kachel weiter verwendet). Der Ordner darf jederzeit gelöscht werden.

**Konfigurationsdatei:** `~/.config/lichtkasten/config.toml` (Windows:
`%LOCALAPPDATA%\Lichtkasten\Konfiguration\config.toml`) – wird beim ersten Start automatisch
angelegt. Darin u. a. `bind` (wer zugreifen darf, siehe Start – ein Eintrag oder eine Liste wie
`["192.168.2.0/24", "10.8.0.7"]`) und `port`, außerdem
Fotoordner, Cache-Ort und -Größen, Umkodierung, Export, Ortssuche, Datenordner.
Kommandozeilen-Optionen haben Vorrang.

## Tests

```bash
python -m unittest -v
```

Die Tests erzeugen ihre Testdateien (Motion Photo, Panorama, Fotos mit GPS) selbst; echte
Fotos werden nicht benötigt. Ein Test prüft außerdem, dass jeder Text der Oberfläche eine
deutsche und eine spanische Übersetzung hat.

## Übersetzungen

Die Texte der Oberfläche stehen in `lichtkasten/static/i18n-dict.js`; der englische Text ist der
Schlüssel. Für eine weitere Sprache diese in `LANGS` und `LOCALES` in
`lichtkasten/static/i18n.js`, im Sprachmenü in `index.html` und in jedem Eintrag des
Wörterbuchs ergänzen. Die Kommentare im Code sind teilweise deutsch.

## Technische Hinweise zu den Pixel-Formaten

**Motion Photo:** XMP `GCamera:MotionPhoto="1"` (Präfix kann auch `Camera:` heißen –
ausgewertet wird die Namensraum-URI). `Container:Directory` enthält *Primary*, *GainMap*
(Ultra HDR) und *MotionPhoto*. Das Video liegt am Dateiende: Offset = Dateigröße − `Item:Length`,
geprüft über die MP4-Kennung `ftyp`. Das Video ist bei neueren Geräten oft HEVC;
`MotionPhotoPresentationTimestampUs` = Zeitpunkt des Standbilds.

**Panorama-Modus und Photo Sphere:** Beide sind `GPano:ProjectionType="equirectangular"`
und nur Segmente einer Kugel (`CroppedArea*` innerhalb von `FullPano*`).
`UsePanoramaViewer`/`IsPhotosphere` können fehlen. Kompassrichtung nur über
`PoseHeadingDegrees` (bezogen auf die Mitte der vollen Kugel);
`InitialViewHeadingDegrees` ist eine Panorama-Koordinate, keine Kompassrichtung.
EXIF-Breite/-Höhe können 0 sein → Größe wird aus dem JPEG-Kopf gelesen.
Extended XMP kann ein zweites Bild als Base64 ohne Padding enthalten (wird ignoriert).

**Panoramen aus anderen Quellen:** Hugin schreibt GPano nur bei equirektangularer Ausgabe; bei
anderen Projektionen steht im EXIF-`UserComment` z. B. `Projection: Cylindrical (1)` und
`FOV: 230 x 40`. Der Bildwinkel gilt vor dem Zuschneiden – passt das Seitenverhältnis nicht,
wird die knappere Richtung verwendet. Samsung-Panoramen enthalten gar keine Winkel, nur einen
Eintrag `Panorama_Shot_Info` im Samsung-Anhang (`SEFT`) am Dateiende.

**Pixel ab Pixel 8:** Panoramen tragen statt GPano `GCamera:SpecialTypeID =
…SpecialType-PANORAMA` im *Extended* XMP; die verschlüsselte `HdrPlusMakernote` enthält nichts
Verwertbares. Vermessen an einem normalen Foto derselben Szene (Merkmalsabgleich, angepasstes
Kameramodell): Die Panoramahöhe umfasst etwa 95 % des Bildwinkels einer hochkant gehaltenen
Einzelaufnahme, und der Winkel wächst gleichmäßig mit der Breite (rund 39 Pixel pro Grad in
voller Auflösung). Schätzungen für andere Panoramen nutzen dasselbe Modell mit Horizont in der
Mitte (Handy: lange Seite, hochkant; Kamera: kurze Seite), berechnet aus
`FocalLengthIn35mmFilm`; ohne bekannten Kamerahersteller (z. B. wenn die EXIF-Daten beim Teilen
verloren gingen) wird ein Handy angenommen. **Serienaufnahmen** (`.MC.jpg`) sind Ultra-HDR-JPEGs,
deren `GCamera:GFileMetadata` (Base64-Protobuf) eine Serien-ID (Feld 4) und das
Aufnahmefenster (Feld 5.4.4/5.4.5, Unix-Zeit) enthält. Ihr GPS-Block nennt
`GPSProcessingMethod = MediaMetadataRetriever` (Standbilder aus einem Video): Nur die
Koordinaten sind echt; Höhe, Richtung und GPS-Zeit sind Platzhalter und werden ignoriert.

## API

Siehe die Tabelle in der [englischen README](README.md#api).

## Lizenz

Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)

Dieses Programm ist freie Software: Sie können es unter den Bedingungen der
GNU General Public License, wie von der Free Software Foundation veröffentlicht,
weitergeben und/oder verändern, entweder gemäß Version 3 der Lizenz oder
(nach Ihrer Wahl) jeder späteren Version.

Dieses Programm wird in der Hoffnung verbreitet, dass es nützlich ist, aber
OHNE JEDE GEWÄHRLEISTUNG – sogar ohne die implizite Gewährleistung der
MARKTFÄHIGKEIT oder EIGNUNG FÜR EINEN BESTIMMTEN ZWECK. Einzelheiten finden
Sie in der GNU General Public License (Datei `LICENSE`, englischer Originaltext,
der allein rechtsverbindlich ist).

Lichtkasten enthält keinen Code und keine Werke von Dritten. Separat zu installierende
Abhängigkeiten (Python, Pillow, ffmpeg, Leaflet) und genutzte Dienste (Kartenkacheln,
Ortssuche) haben eigene Lizenzen und Nutzungsbedingungen – siehe
[THIRD-PARTY.de.md](THIRD-PARTY.de.md).

„Google“, „Pixel“ und „Google Fotos“ sind Marken der Google LLC. Lichtkasten ist ein
unabhängiges Projekt und steht in keiner Verbindung zu Google.
„Samsung“ und „Galaxy“ sind Marken der Samsung Electronics Co., Ltd.; auch zu Samsung besteht
keine Verbindung. Produktnamen werden nur genannt, um zu beschreiben, welche Dateien
Lichtkasten lesen kann.
„Claude“ und „Anthropic“ sind Marken der Anthropic PBC; dieses Projekt ist kein Produkt von
Anthropic.
