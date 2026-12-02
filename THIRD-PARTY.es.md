# Dependencias y servicios externos

[English](THIRD-PARTY.md) · [Deutsch](THIRD-PARTY.de.md) · **Español**

Lichtkasten se publica bajo la **Licencia Pública General GNU v3.0 o posterior**
(véase `LICENSE`) y **no contiene código ni obras de terceros**. Los iconos de la interfaz son
dibujos propios.

Los siguientes programas y bibliotecas los instala el usuario por separado y no se distribuyen
con Lichtkasten. Conservan sus propias licencias.

## Para instalar por separado

| Componente | Licencia | Uso por parte de Lichtkasten |
|---|---|---|
| Python | PSF License | entorno de ejecución |
| Pillow | MIT-CMU (HPND) | importado como biblioteca de Python |
| tomli (solo Python 3.10) | MIT | importado como biblioteca de Python |
| ffmpeg / ffprobe (opcional) | LGPL 2.1+ o GPL 2+ (según la compilación) | invocado como programa independiente |
| Leaflet (opcional, para el mapa) | BSD-2-Clause | el servidor lo entrega al navegador si está instalado |
| Leaflet.markercluster (opcional) | MIT | igual que Leaflet |

## Servicios externos (datos, no software)

| Servicio | Condiciones |
|---|---|
| Teselas de OpenStreetMap (tile.openstreetmap.org) | datos © colaboradores de OpenStreetMap, ODbL; Tile Usage Policy (atribución, poca carga, User-Agent identificable) |
| OpenStreetMap Alemania (tile.openstreetmap.de) | © colaboradores de OpenStreetMap, ODbL; condiciones de openstreetmap.de |
| OpenTopoMap | estilo del mapa CC-BY-SA 3.0, datos ODbL |
| CyclOSM, Humanitarian OSM (OSM France) | datos ODbL; condiciones de OSM France |
| Waymarked Trails (senderos/rutas en bici) | CC-BY-SA 3.0 |
| Esri World Imagery (satélite) | condiciones de uso de Esri; atribución obligatoria |
| Nominatim (búsqueda de lugares) | datos ODbL; Usage Policy: como máximo 1 solicitud/s, User-Agent identificable, sin consultas masivas |

Las atribuciones se muestran en el mapa. Las solicitudes a estos servicios llevan un User-Agent
con la dirección del proyecto. Cada usuario ejecuta su propio servidor y es responsable de cumplir
las condiciones de uso de estos servicios.
