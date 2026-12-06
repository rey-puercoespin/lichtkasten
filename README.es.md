# Lichtkasten

[English](README.md) · [Deutsch](README.de.md) · **Español**

![Galería con mapa: fotos, track GPX y carpetas de un viaje](docs/screenshots/trip.jpg)

Visor de fotos local y ligero para el navegador (Firefox, o una tableta/móvil en la red local).
Muestra las carpetas de fotos junto con un mapa, tracks GPX y una línea de tiempo, y trata
correctamente los formatos especiales de los móviles Google Pixel, que la mayoría de los visores
muestran solo como imágenes normales:

* Mapa de las fotos y carpetas (estilos de OpenStreetMap, OpenTopoMap, senderos y rutas en bici)
* Tracks GPX, línea de tiempo, búsqueda por lugar o nombre de archivo; la galería, el mapa y la línea de tiempo se filtran entre sí
* Motion Photos (también con Ultra HDR; el vídeo HEVC se convierte automáticamente a H.264)
* «Elegir la mejor foto» del vídeo motion (Top Shot) y exportarla a la carpeta que se desee
* Panoramas y Photo Spheres en 3D, aunque solo cubran un segmento de la esfera; también
  panoramas de móviles Pixel recientes, de Hugin y (estimados) de otros móviles como Samsung
* Las tomas en serie de los móviles Pixel recientes (`.MC.jpg`) se agrupan
* Modo de ahorro de datos para el acceso con datos móviles/VPN
* Interfaz en inglés, alemán y español

Sin servidor de bases de datos, sin Docker. Los archivos originales nunca se modifican.

*«Lichtkasten» significa «caja de luz» en alemán. El nombre se mantiene en alemán en todos los idiomas.*

## Capturas de pantalla

| | |
|---|---|
| ![Página de inicio: viajes en el mapa y en la línea de tiempo](docs/screenshots/home.jpg) | ![Foto con panel de información y minimapa](docs/screenshots/viewer.jpg) |
| Página de inicio: viajes en el mapa y en la línea de tiempo | Foto con panel de información y minimapa |
| ![Panorama en el visor 3D](docs/screenshots/pano.jpg) | ![Elegir la mejor foto de un Motion Photo](docs/screenshots/best.jpg) |
| Panorama en el visor 3D | Elegir la mejor foto de un Motion Photo |

<img src="docs/screenshots/mobile.jpg" alt="En el móvil" width="280"> 

En el móvil

*Las imágenes de demostración de las capturas las ha generado el autor por ordenador (no son fotos reales; véase `tools/make_demo_library.py`). Datos del mapa © colaboradores de OpenStreetMap (ODbL), representación del mapa openstreetmap.org (CC BY-SA 2.0).*

## Sobre este proyecto

* **Creado íntegramente con Claude.** El código, la documentación, los iconos y las
  traducciones los ha escrito Claude, el asistente de IA de Anthropic, siguiendo mis
  indicaciones y pruebas.
* **Privado, sin fines comerciales.** Es un repositorio de afición puramente privado, sin
  intereses comerciales. No se vende nada, no hay publicidad y no se recopilan datos.
* **Posibles infracciones de derechos.** Si considera que este proyecto vulnera sus derechos
  (derechos de autor, marcas u otros), le ruego que se ponga en contacto conmigo directamente,
  por ejemplo abriendo una incidencia (issue) en GitHub o a través de mi perfil de GitHub
  [rey-puercoespin](https://github.com/rey-puercoespin). En ese caso retiraré el contenido
  afectado o eliminaré el repositorio, sin necesidad de acciones legales.
* **Poco o ningún mantenimiento.** Previsiblemente el proyecto no se seguirá desarrollando, o
  solo de forma esporádica. Es posible que las incidencias y pull requests queden sin respuesta.
  Si alguien quiere hacer más con él, que cree un fork; la GPL lo permite expresamente.

## Exención de responsabilidad

Este software se proporciona **«tal cual», sin garantía de ningún tipo**, ni expresa ni
implícita, incluidas, entre otras, las garantías de comerciabilidad, idoneidad para un fin
determinado y no infracción. **Su uso es bajo su propio riesgo.** En la medida en que lo permita
la ley aplicable, el autor no se hace responsable de ningún daño derivado del uso o de la
imposibilidad de uso del software, en particular pérdida de datos, archivos dañados, daños en el
hardware, costes de datos móviles o problemas causados por servicios de terceros. Se aplican las
secciones 15 y 16 de la Licencia Pública General GNU (`LICENSE`).

Lichtkasten está diseñado para no modificar nunca los archivos originales; solo escribe en la
caché, en su carpeta de datos y, a petición expresa, en la carpeta de exportación elegida.
Aun así: **haga copias de seguridad de sus fotos.** Quien haga accesible el servidor en una red
es responsable de protegerlo; no tiene contraseña y está pensado solo para una red local privada.
Cada usuario es también responsable de cumplir las condiciones de uso de los servicios externos
a los que accede el programa (teselas de mapas, búsqueda de lugares; véase
[THIRD-PARTY.es.md](THIRD-PARTY.es.md)).

Este proyecto se ha generado con una IA. El código se ha probado, pero no ha sido revisado línea
por línea por un profesional y puede contener errores.

## Requisitos

Lichtkasten es Python puro: no hay nada que compilar ni ningún instalador. Solo se necesita:

| Qué | Versión mínima | Para qué |
|---|---|---|
| **Python** | 3.10 (se recomienda ≥ 3.11) | el programa |
| **Pillow** (paquete de Python) | 9.1, con soporte JPEG y WebP | miniaturas, EXIF |
| **tomli** (paquete de Python) | solo con Python 3.10 | leer el archivo de configuración |
| **ffmpeg** con **ffprobe** (programa), con codificador H.264 (libx264 o libopenh264) | – | vídeos motion (HEVC → H.264), miniaturas de vídeo, «Mejor foto» |
| **Leaflet** (biblioteca JavaScript) | 1.7 | mapa |
| **Leaflet.markercluster** (biblioteca JavaScript) | 1.4 | agrupar los marcadores del mapa (opcional) |

ffmpeg es opcional: sin ffmpeg funcionan las fotos, los panoramas, el mapa y la búsqueda, pero
es posible que los vídeos motion HEVC no se reproduzcan en Firefox y falta «Elegir la mejor
foto». Leaflet también es opcional, pero el mapa lo necesita; Lichtkasten no incluye bibliotecas
de terceros, véase la sección **Mapa (Leaflet)** más abajo. En el dispositivo que muestra las
fotos basta con un navegador (Firefox, Chrome …); allí no se instala nada.

Los paquetes de Python también figuran en `requirements.txt`.

### Gentoo (solo el repositorio principal, sin overlays)

```bash
emerge --ask dev-lang/python dev-python/pillow media-video/ffmpeg
```

* `dev-python/pillow` con USE `jpeg webp`, `media-video/ffmpeg` con USE `x264`

### Debian 12 / Ubuntu 24.04 y posteriores (también Linux Mint, Raspberry Pi OS)

```bash
sudo apt install python3 python3-pil ffmpeg
```

Ubuntu 22.04 trae un Python/Pillow demasiado antiguo: use allí la vía **venv** (más abajo), pero
instale igualmente ffmpeg con `sudo apt install ffmpeg python3-venv`.

### Fedora

```bash
sudo dnf install python3 python3-pillow ffmpeg-free
```

Para usar libx264 en lugar de libopenh264, utilice el paquete `ffmpeg` de RPM Fusion.

### Arch Linux / Manjaro

```bash
sudo pacman -S python python-pillow ffmpeg
```

### Windows 10/11

* Python ≥ 3.11 de python.org o `winget install Python.Python.3.12`
  (durante la instalación, marque «Add python.exe to PATH»)
* ffmpeg: `winget install Gyan.FFmpeg` (incluye ffprobe y libx264); después abra un terminal nuevo
* Pillow, en la carpeta de Lichtkasten: `py -m pip install -r requirements.txt`
* Inicio: `py -m lichtkasten "C:\Users\<Nombre>\Pictures"`
* Para el acceso en la red local, el cortafuegos de Windows pregunta en el primer inicio con `--bind 0.0.0.0`: permita «Redes privadas».
* La caché, la configuración y los datos se guardan en `%LOCALAPPDATA%\Lichtkasten\`.

### macOS (Homebrew)

```bash
brew install python ffmpeg
```

Después instale Pillow mediante **venv** (más abajo).

### Android con Termux

```bash
pkg install python python-pillow ffmpeg
```

```bash
termux-setup-storage
```

Las fotos están entonces, p. ej., en `~/storage/dcim/Camera`. Inicie en la carpeta de
Lichtkasten con `python -m lichtkasten ~/storage/dcim/Camera` y abra `http://127.0.0.1:8080/` en
el navegador del móvil (con `--bind 0.0.0.0` también para otros dispositivos de la wifi).

### Cualquier sistema con venv y pip

Funciona en cualquier sistema con Python ≥ 3.10; ffmpeg lo aporta el sistema (véase arriba).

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

Después inicie `python -m lichtkasten …` en el mismo terminal.

### Mapa (Leaflet)

Lichtkasten no contiene código de terceros. El mapa necesita **Leaflet** y, para agrupar los
marcadores, además **Leaflet.markercluster**. Sin Leaflet funciona todo excepto el mapa. Al
iniciarse, Lichtkasten indica si ha encontrado Leaflet y dónde. Se busca automáticamente en:

* paquetes de Debian/Ubuntu: `/usr/share/javascript/leaflet/`
* `~/.local/share/lichtkasten/vendor/` (Windows: `%LOCALAPPDATA%\Lichtkasten\Daten\vendor\`)
* `vendor/` en la carpeta de Lichtkasten
* en cada caso también en `node_modules/leaflet/dist` y `node_modules/leaflet.markercluster/dist`
  (npm), así como en instalaciones globales de npm
* otras carpetas mediante `vendor_dirs` en el archivo de configuración

De Leaflet se necesitan `leaflet.js`, `leaflet.css` y la carpeta `images/`; de
Leaflet.markercluster, `leaflet.markercluster.js` y `MarkerCluster.css`.

**Debian / Ubuntu / Raspberry Pi OS:**

```bash
sudo apt install libjs-leaflet libjs-leaflet.markercluster
```

**Cualquier sistema con npm** (Node.js), en la carpeta de datos de Lichtkasten:

```bash
npm install --prefix ~/.local/share/lichtkasten/vendor leaflet@1.9 leaflet.markercluster@1.5
```

(Windows: `--prefix "%LOCALAPPDATA%\Lichtkasten\Daten\vendor"`)

**Sin gestor de paquetes:** descargue Leaflet de su web oficial (leafletjs.com, «Download») y
Leaflet.markercluster de su página del proyecto, descomprímalos y copie los archivos indicados en
`~/.local/share/lichtkasten/vendor/` (Leaflet directamente allí; markercluster también allí o en
una subcarpeta `leaflet.markercluster/`).

## Inicio

```bash
cd lichtkasten
python -m lichtkasten ~/Imágenes                    # solo este ordenador
python -m lichtkasten ~/Imágenes --bind 0.0.0.0     # también en la red local (tableta, móvil)
python -m lichtkasten ~/Imágenes --bind 192.168.2.0/24             # solo dispositivos de esta red
python -m lichtkasten ~/Imágenes --bind 192.168.2.17,192.168.2.23  # solo estos dos dispositivos
python -m lichtkasten ~/Imágenes --bind 10.8.0.1    # solo a través de esta interfaz de red (p. ej. VPN)
```

**Quién puede acceder (`--bind` / `bind`)**: una entrada o varias, separadas por comas:

| Entrada | Significado |
| --- | --- |
| `127.0.0.1` | solo este ordenador (predeterminado) |
| `0.0.0.0` | cualquier dispositivo que llegue a este ordenador (todas las interfaces de red) |
| una dirección de **este** ordenador, p. ej. `192.168.2.5` o la dirección VPN `10.8.0.1` | solo a través de esa interfaz de red; útil con varias tarjetas de red o una VPN |
| una red, p. ej. `192.168.2.0/24` | solo dispositivos de esa red |
| otro dispositivo, p. ej. `192.168.2.17` | solo ese dispositivo |

Las redes y los dispositivos sueltos se pueden combinar (`192.168.2.0/24,10.8.0.7`); este
ordenador siempre tiene acceso. Los demás dispositivos reciben «403 Forbidden». Una red
necesita la longitud del prefijo: `192.168.2.0` sola se rechaza con la indicación de escribir
`192.168.2.0/24`. IPv6 funciona igual (`fd00::/8`). Los dispositivos permitidos se muestran al
iniciar.

Después abra `http://127.0.0.1:8080/` en el navegador. Más opciones: `python -m lichtkasten --help`.

**Idioma:** el idioma predeterminado es el inglés. El alemán y el español se pueden elegir en
los ajustes (icono de ajustes, primera entrada «Language · Sprache · Idioma»). El ajuste se
guarda por dispositivo. Los mensajes del terminal están en inglés.

Manejo: árbol de carpetas a la izquierda (la tecla `M` lo muestra/oculta), tamaño de las
miniaturas con el control deslizante, `+`/`-` o Ctrl + rueda del ratón, `Retroceso` = carpeta
superior. Los Motion Photos se reproducen al pasar el ratón por encima.

Vista a pantalla completa: `←`/`→` pasar fotos, `Esc` cerrar, `I` información, `F` pantalla
completa, rueda del ratón/doble clic/dos dedos = zoom, deslizar = pasar fotos, deslizar hacia
abajo = cerrar. Un toque/clic en la imagen oculta todos los botones (solo queda la imagen);
otro toque/clic los vuelve a mostrar. Los Motion Photos se reproducen una vez al abrirlos (`Espacio` = otra vez). Los
panoramas se abren en 3D: arrastrar para mirar alrededor, `P` alterna entre 3D y plano,
`Espacio` = giro automático.

Qué panoramas se abren en 3D:

* **con geometría exacta:** panoramas y Photo Spheres de móviles Pixel antiguos, p. ej. Pixel 6 (y todo
  lo que tenga metadatos GPano), así como panoramas unidos con **Hugin** (proyección
  equirrectangular, cilíndrica o Mercator, leída del comentario que Hugin escribe en el archivo).
* **móviles Pixel recientes (desde el Pixel 8):** la aplicación de cámara ya no escribe GPano,
  solo una marca de panorama. Lichtkasten la reconoce y calcula la geometría a partir de la
  distancia focal y la relación de aspecto; se ha comprobado midiendo panoramas reales
  (desviación de pocos por ciento). El distintivo muestra «≈».
* **estimados:** panoramas sin ninguno de esos datos, p. ej. de móviles **Samsung** u otras
  aplicaciones de cámara. Lichtkasten estima el ángulo de visión a partir de la relación de
  aspecto y la distancia focal; el distintivo muestra entonces «≈». La opción «3D para panoramas
  sin metadatos» de los ajustes lo controla: *desactivado*, *panoramas reconocibles*
  (predeterminado: nombre de archivo con PANO/Panorama o la marca de panorama de Samsung) o
  *todas las imágenes panorámicas* (relación de aspecto de 2,5 : 1 o más). Si un panorama
  estimado se ve estirado o comprimido, `P` lo muestra plano.

**Tomas en serie** (móviles Pixel recientes, archivos `….MC.jpg`; en la aplicación de cámara
alemana «Magische Aufnahme»): varias imágenes fijas de una grabación corta. Lichtkasten las
agrupa: el panel de información (`I`) muestra la serie con botones para saltar entre sus fotos.

**Elegir la mejor foto** (Motion Photos, tecla `B`): tira con todos los fotogramas del vídeo
motion; la imagen fija original está marcada en amarillo. Tocar/arrastrar elige un fotograma;
`,`/`.` o `←`/`→` avanzan fotograma a fotograma. **Exportar** (tecla `E`) guarda el fotograma
elegido (resolución de vídeo, con fecha/GPS/cámara del original), la imagen fija sin vídeo, el
vídeo motion o una copia del original en la carpeta del servidor que se elija. El archivo
original nunca se modifica y los archivos existentes nunca se sobrescriben. Carpeta sugerida:
`export_dir` en la configuración (por defecto `Lichtkasten-Export` dentro de la carpeta de
imágenes); `--no-export` o `allow_export = false` desactiva la exportación.

**Mapa** (tecla `K` o icono del mapa): todas las fotos de la carpeta con ubicación, agrupadas,
con direcciones de la vista y ruta opcional. Las teselas pasan por el servidor de Lichtkasten y
se guardan en caché. Estilos: OpenStreetMap estándar (Mapnik, predeterminado), OpenStreetMap
Alemania, OpenTopoMap, CyclOSM, humanitario (HOT), satélite (Esri); capas superpuestas: senderos
y rutas en bici (Waymarked Trails). El servidor necesita acceso a internet a los servidores de
teselas; si una descarga falla, el motivo aparece en el terminal («Map tile … failed»). También
puede cargarlas directamente el navegador (ajuste «Cargar teselas del mapa directamente»).

**Tracks GPX:** si una «carpeta de viaje» (carpeta situada directamente bajo la carpeta de
fotos, p. ej. `~/Imágenes/2024 Noruega/`) contiene archivos GPX, directamente o en subcarpetas
como `gpx/`, aparecen en el mapa de esa carpeta y de todas sus subcarpetas. En la propia carpeta
de fotos no se busca. Los tracks cuya hora coincide con las fotos de la carpeta abierta se
resaltan en color; los demás, en gris discontinuo. Un clic en un track muestra nombre, fecha,
duración, distancia y desnivel. Se muestran/ocultan con «Tracks GPX» en el selector de capas,
también en el minimapa del panel de información de la vista individual, donde se resalta el
track que coincide con la hora de captura de la foto.

**Carpetas en el mapa:** si la carpeta abierta tiene subcarpetas (p. ej. los viajes en la carpeta
principal, los días dentro de un viaje), cada subcarpeta aparece con miniatura y nombre en su
ubicación media; un clic la abre. Se calcula a partir de **muestras** (como máximo 6 fotos por
carpeta, solo la cabecera del archivo) y de los nombres de archivo; el resultado se guarda en
`~/.cache/lichtkasten/index/ordner.json` y solo se recalcula cuando cambia una carpeta. Se
muestra/oculta con «Subcarpetas» en el selector de capas.

**Línea de tiempo** (tecla `Z` o icono superior): subcarpetas como barras a lo largo de su periodo
con su nombre, fotos de la carpeta como marcas naranjas. Un clic en un nombre abre la carpeta; un
clic en una marca, la foto. Rueda del ratón/dos dedos = zoom (años → meses → días → horas),
arrastrar = desplazar, «Todo» muestra el periodo completo.

**Vista «Carpetas | Todas las fotos»:** se alterna en la cabecera de la carpeta. «Todas las
fotos» muestra las imágenes de todas las subcarpetas (hasta 6 niveles, como máximo 3000),
agrupadas por subcarpeta con un encabezado en el que se puede hacer clic.

**Filtrar sincronizado** (un solo interruptor: abajo a la izquierda en el mapa, en la línea de
tiempo y en los ajustes): la galería, el mapa y la línea de tiempo muestran entonces las mismas
fotos y carpetas, es decir, solo lo que está dentro de la **zona del mapa** y del **periodo de
la línea de tiempo**. Al hacer zoom en el mapa, la línea de tiempo se adapta a las fotos
restantes; al acotar la línea de tiempo, el mapa solo muestra fotos/carpetas de ese periodo (sin
que el mapa salte). Los mapas de carpetas y los resultados de búsqueda se filtran igual. Una barra
sobre la galería muestra «x de y» y permite quitar el filtro. Las fotos y carpetas sin ubicación
conocida (ni GPS ni lugar estimado) no están en el mapa y por tanto también se ocultan; mientras
se determinan lugares a partir de nombres de carpeta, la barra lo indica. El filtro sigue activo
al cerrar el mapa o la línea de tiempo (p. ej. en el móvil, para ver la galería). La línea de
tiempo tiene botones ‹ › para desplazarse (útil en el móvil, donde deslizar en el borde choca con
los gestos del sistema).

**Ajustar tamaños:** el ancho del árbol de carpetas (borde derecho), el ancho del mapa (borde
izquierdo) y la altura de la línea de tiempo (borde superior) se cambian arrastrando el borde. En
el móvil el mapa está arriba (con la galería visible debajo) y su altura se ajusta con la barra
del borde inferior del mapa; la línea de tiempo y el menú de carpetas tienen asas fáciles de
agarrar. Los tamaños se guardan por dispositivo (por separado para móvil y ordenador); un doble
clic/doble toque en un asa restablece el tamaño predeterminado.

**Botón de inicio** (casa, arriba a la izquierda): vuelve a la página de inicio (carpeta de
fotos). En el móvil, la barra superior se puede deslizar lateralmente si no cabe entera.

**Girar** (visor: botones o `R` / `Mayús+R`): el archivo original no se modifica; el giro se
guarda en `~/.local/share/lichtkasten/drehungen.json` (a propósito, no en la caché) y se aplica a
la galería, el visor y la exportación (imagen fija, fotograma).

**Estimar el lugar por el nombre de carpeta:** las fotos sin GPS aparecen en el mapa en el lugar
que corresponde al nombre de la carpeta (p. ej. «2024 Noruega/Día 3 Bergen» → Bergen; se eliminan
los años y palabras de relleno como «Día» o «Vacaciones», también en alemán e inglés). Se consulta
mediante Nominatim en segundo plano y se guarda en caché. Los lugares estimados aparecen con
línea discontinua y marcados con «?». Se activa/desactiva en el selector de capas del mapa
(«Lugares estimados») o en los ajustes.

**Esquema de colores:** claro, oscuro o como el sistema (ajustes).

**Fechas según la hora de captura o la fecha del archivo** (ajustes): la fecha del archivo (hora
de modificación) suele ser incorrecta, p. ej. tras copiarlo. Por defecto se usa la hora de
captura de los metadatos (EXIF; si no, la del nombre de archivo del Pixel y, por último, la fecha
del archivo). El ajuste afecta a la línea de tiempo, los encabezados de día, el orden «Fecha» y el
filtro temporal. El panel de información siempre muestra ambas, el origen de la hora de captura y
si la fecha del archivo difiere.

**Búsqueda** (campo superior, tecla `/`): encuentra a la vez
* **lugares**, p. ej. «Hamburgo»: el nombre se convierte en coordenadas mediante **Nominatim** de
  OpenStreetMap y se encuentran todas las fotos en un radio (elegido automáticamente según el
  tamaño del lugar, ajustable de 0,5 a 100 km; si el nombre es ambiguo, se puede elegir el
  lugar). También se admiten coordenadas como `53.55, 9.99`. Solo se envía el término de
  búsqueda; los resultados se guardan en `~/.cache/lichtkasten/index/orte.json`. Se desactiva con
  `geocoding = false` o `--no-geocoding`.
* **nombres de archivos y carpetas** (sin distinguir mayúsculas ni acentos),
* **campos de lugar en los metadatos** (XMP `photoshop:City/State/Country`, ubicación IPTC,
  título), si existen; las fotos del Pixel solo contienen coordenadas.

Para ello, el servidor lee una vez en segundo plano la cabecera de todas las fotos (GPS, fecha,
campos de lugar) y la guarda en `~/.cache/lichtkasten/index/fotos.json`; después solo vuelve a
leer las carpetas modificadas. Los resultados se muestran como una carpeta (galería, visor, mapa
con círculo de búsqueda, línea de tiempo).

**Ajustes** (icono de ajustes, por dispositivo): idioma, esquema de colores, origen de las
fechas, ahorro de datos (imágenes/vídeos más pequeños, sin precarga, para datos móviles/VPN),
número de columnas de carpetas, Motion Photos automáticamente una vez/en bucle/no, lugares
estimados, filtrar sincronizado, teselas directas.

**Caché:** por defecto `~/.cache/lichtkasten/` con las subcarpetas `media` (miniaturas, vídeos
convertidos; límite 2 GB) y `tiles` (teselas de mapa; límite 2 GB; se renuevan a los 60 días y,
si el servidor de teselas no está disponible, se sigue usando la tesela antigua). La carpeta se
puede borrar en cualquier momento.

**Archivo de configuración:** `~/.config/lichtkasten/config.toml` (Windows:
`%LOCALAPPDATA%\Lichtkasten\Konfiguration\config.toml`); se crea automáticamente en el primer
inicio. Contiene, entre otros, `bind` (quién puede acceder, véase Inicio; una entrada o una lista como
`["192.168.2.0/24", "10.8.0.7"]`) y `port`,
además de la carpeta de fotos, ubicación y tamaños de la caché, conversión de vídeo,
exportación, búsqueda de lugares y carpeta de datos. Las opciones de la línea de órdenes tienen
prioridad.

## Pruebas

```bash
python -m unittest -v
```

Las pruebas generan ellas mismas sus archivos (Motion Photo, panorama, fotos con GPS); no se
necesitan fotos reales. Una prueba comprueba además que cada texto de la interfaz tiene
traducción al alemán y al español.

## Traducciones

Los textos de la interfaz están en `lichtkasten/static/i18n-dict.js`; la clave es el texto en
inglés. Para añadir un idioma, agréguelo a `LANGS` y `LOCALES` en `lichtkasten/static/i18n.js`,
al menú de idioma en `index.html` y a cada entrada del diccionario. Los comentarios del código
están en parte en alemán.

## Notas técnicas sobre los formatos del Pixel

**Motion Photo:** XMP `GCamera:MotionPhoto="1"` (el prefijo también puede ser `Camera:`; se
evalúa el URI del espacio de nombres). `Container:Directory` contiene *Primary*, *GainMap*
(Ultra HDR) y *MotionPhoto*. El vídeo está al final del archivo: desplazamiento = tamaño del
archivo − `Item:Length`, comprobado mediante la firma MP4 `ftyp`. En dispositivos recientes el
vídeo suele ser HEVC; `MotionPhotoPresentationTimestampUs` = instante de la imagen fija.

**Modo panorama y Photo Sphere:** ambos son `GPano:ProjectionType="equirectangular"` y solo
segmentos de una esfera (`CroppedArea*` dentro de `FullPano*`). `UsePanoramaViewer`/`IsPhotosphere`
pueden faltar. La dirección de la brújula solo mediante `PoseHeadingDegrees` (respecto al centro
de la esfera completa); `InitialViewHeadingDegrees` es una coordenada del panorama, no una
dirección de brújula. El ancho/alto EXIF puede ser 0 → el tamaño se lee de la cabecera JPEG. El
XMP extendido puede contener una segunda imagen en Base64 sin relleno (se ignora).

**Panoramas de otras fuentes:** Hugin solo escribe GPano en la salida equirrectangular; con
otras proyecciones escribe en el `UserComment` EXIF, p. ej., `Projection: Cylindrical (1)` y
`FOV: 230 x 40`. El ángulo de visión es el de antes de recortar: si la relación de aspecto no
encaja, se usa la dirección más estrecha. Los panoramas de Samsung no contienen ningún ángulo,
solo una entrada `Panorama_Shot_Info` en el anexo de Samsung (`SEFT`) al final del archivo.

**Pixel desde el Pixel 8:** en lugar de GPano, los panoramas llevan `GCamera:SpecialTypeID =
…SpecialType-PANORAMA` en el XMP *extendido*; la `HdrPlusMakernote` cifrada no contiene nada
aprovechable. Medido frente a una foto normal de la misma escena (comparación de puntos
característicos, modelo de cámara ajustado): la altura del panorama abarca aproximadamente el
95 % del ángulo de visión de una toma individual en vertical, y el ángulo crece de forma
uniforme con el ancho (unos 39 píxeles por grado a resolución completa). Las estimaciones para
otros panoramas usan el mismo modelo con el horizonte en el centro (móvil: lado largo, en
vertical; cámara: lado corto), calculado a partir de `FocalLengthIn35mmFilm`; si no se conoce un
fabricante de cámaras (p. ej. porque los datos EXIF se perdieron al compartir), se supone un
móvil. Las **tomas en serie** (`.MC.jpg`) son JPEG Ultra HDR cuyo `GCamera:GFileMetadata`
(protobuf en Base64) contiene un ID de serie (campo 4) y el intervalo de grabación (campo
5.4.4/5.4.5, tiempo Unix). Su bloque GPS indica `GPSProcessingMethod = MediaMetadataRetriever`
(imágenes extraídas de un vídeo): solo las coordenadas son reales; la altitud, la dirección y la
hora GPS son marcadores de posición y se ignoran.

## API

Véase la tabla en el [README en inglés](README.md#api).

## Licencia

Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)

Este programa es software libre: puede redistribuirlo y/o modificarlo según los términos de la
Licencia Pública General GNU publicada por la Free Software Foundation, ya sea la versión 3 de la
Licencia o (a su elección) cualquier versión posterior.

Este programa se distribuye con la esperanza de que sea útil, pero SIN NINGUNA GARANTÍA; ni
siquiera la garantía implícita de COMERCIABILIDAD o IDONEIDAD PARA UN FIN DETERMINADO. Para más
detalles, véase la Licencia Pública General GNU (archivo `LICENSE`, texto original en inglés, que
es el único jurídicamente vinculante).

Lichtkasten no contiene código ni obras de terceros. Las dependencias que se instalan por
separado (Python, Pillow, ffmpeg, Leaflet) y los servicios utilizados (teselas de mapas, búsqueda
de lugares) tienen sus propias licencias y condiciones de uso; véase
[THIRD-PARTY.es.md](THIRD-PARTY.es.md).

«Google», «Pixel» y «Google Fotos» son marcas de Google LLC. Lichtkasten es un proyecto
independiente y no está vinculado a Google. «Samsung» y «Galaxy» son marcas de Samsung
Electronics Co., Ltd.; Lichtkasten tampoco está vinculado a Samsung. Los nombres de productos
solo se mencionan para describir qué archivos puede leer Lichtkasten. «Claude» y «Anthropic» son marcas de Anthropic PBC;
este proyecto no es un producto de Anthropic.
