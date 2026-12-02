# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Create a demo photo library for the README screenshots.

All pictures are drawn by this script (landscapes from noise; no real photos, no
third-party works). Usage:  python tools/make_demo_library.py <empty target folder>
Needs numpy, Pillow and ffmpeg (for the Motion Photos).
"""
import io, os, sys, math, shutil, subprocess, tempfile, random, struct
from fractions import Fraction
import numpy as np
from PIL import Image, ImageFilter
from PIL.TiffImagePlugin import IFDRational as R

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.fixtures import _with_xmp, RDF

OUT = sys.argv[1]


# ------------------------------------------------------------ noise
def noise1d(n, rng, octaves=6, base=4, rough=0.5):
    x = np.linspace(0, 1, n)
    y = np.zeros(n)
    amp, freq = 1.0, base
    for _ in range(octaves):
        pts = rng.uniform(-1, 1, freq + 2)
        xs = np.linspace(0, 1, freq + 2)
        # cosine interpolation
        idx = np.clip((x * (freq + 1)).astype(int), 0, freq)
        t = x * (freq + 1) - idx
        t = (1 - np.cos(t * np.pi)) / 2
        y += amp * (pts[idx] * (1 - t) + pts[idx + 1] * t)
        amp *= rough
        freq *= 2
    return y


def lerp(a, b, t):
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t


# ------------------------------------------------------------ scenes
def render(scene, W, H, seed, phase=0.0):
    rng = np.random.default_rng(seed)
    yy = np.linspace(0, 1, H)[:, None, None]
    sky = lerp(scene["sky_top"], scene["sky_hor"], yy ** scene.get("sky_curve", 0.8))
    img = np.repeat(sky, W, axis=1)
    X = np.arange(W)[None, :]
    Y = np.arange(H)[:, None]

    if scene.get("stars"):
        n = int(W * H / 900)
        sx, sy = rng.integers(0, W, n), rng.integers(0, int(H * 0.6), n)
        b = rng.uniform(0.3, 1, n)[:, None] * 255
        img[sy, sx] = np.maximum(img[sy, sx], b)

    if scene.get("aurora"):
        for k in range(3):
            base = H * (0.18 + 0.08 * k) + 40 * noise1d(W, rng, 4, 2) + 25 * np.sin(X[0] / W * 6 + phase * 2 + k)
            d = (Y - base[None, :]) / (H * 0.25)
            curtain = np.where(d > 0, np.exp(-d * 2.2), np.exp(d * 10)) * (0.65 + 0.35 * np.sin(X / W * 9 + phase * 3 + k * 2 + 3 * np.sin(X / W * 3))) ** 2
            col = np.array([[60, 255, 140], [80, 230, 200], [170, 90, 220]][k], float)
            img += curtain[..., None] * col * (0.55 - 0.15 * k)

    if "sun" in scene:
        sxp, syp, r, col = scene["sun"]
        cx, cy = sxp * W, (syp - 0.03 * phase) * H
        dist = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2) / W
        glow = np.exp(-dist / 0.05)[..., None] * 0.9 + np.exp(-dist / 0.25)[..., None] * 0.35
        img = img + glow * np.array(col, float)
        disk = (dist < r)[..., None]
        img = np.where(disk, np.array([255, 250, 235], float), img)

    if scene.get("clouds"):
        for k in range(5):
            cy = H * rng.uniform(0.08, 0.35)
            cx = (rng.uniform(0, 1) + 0.04 * phase) * W
            w, h = W * rng.uniform(0.15, 0.35), H * rng.uniform(0.02, 0.05)
            d = ((X - cx) / w) ** 2 + ((Y - cy) / h) ** 2
            a = np.clip(1 - d, 0, 1) ** 1.5 * 0.55
            img = lerp(img, scene["cloud"], a[..., None])

    horizon = scene.get("water_at")
    layers = scene["layers"]
    hmax = H if horizon is None else int(horizon * H)
    for i, L in enumerate(layers):
        ridge = (L["y"] - L["amp"] * np.clip(0.5 + 0.4 * noise1d(W, rng, 7, L.get("freq", 3), L.get("rough", 0.5)), 0, 1) ** L.get("peak", 1.0)) * H
        if L.get("flat"):
            ridge = np.full(W, L["y"] * H) + 4 * noise1d(W, rng, 3, 8)
        mask = Y >= ridge[None, :]
        kw = max(3, W // 60)
        rs = np.convolve(np.pad(ridge, kw, mode="edge"), np.ones(kw) / kw, mode="same")[kw:-kw]
        depth = np.clip((Y - rs[None, :]) / (H * 0.35), 0, 1)
        col = lerp(L["top"], L["bottom"], depth[..., None])
        if L.get("peak", 1) > 1.3:
            sl = np.tanh(np.gradient(rs) * 0.4)[None, :, None] * (1 - depth[..., None]) ** 2
            col = col * (0.95 + 0.07 * sl)
        if L.get("snow"):
            alt = np.clip(((L["y"] - L["amp"] * 0.25) * H - rs) / (L["amp"] * H * 0.35), 0, 1)
            sn = (Y - ridge[None, :]) < (L["snow"] * H * alt * (0.55 + 0.45 * noise1d(W, rng, 4, 3, 0.4)))[None, :]
            slope = np.gradient(rs)
            shade = 0.84 + 0.16 * np.tanh(slope * 0.8)[None, :] * scene.get("light", 1)
            col = np.where(sn[..., None], np.array(L.get("snow_col", (240, 244, 250)), float) * shade[..., None], col)
        if L.get("trees"):
            tmask = np.zeros((H, W), bool)
            for tx in rng.integers(0, W, L["trees"]):
                th = rng.uniform(0.03, 0.08) * H
                ty = ridge[tx] + rng.uniform(-0.005, 0.03) * H
                tw = th * 0.28
                xs = np.arange(max(0, int(tx - tw)), min(W, int(tx + tw)))
                for x in xs:
                    top = ty - th * (1 - abs(x - tx) / tw)
                    tmask[int(max(0, top)):int(min(H, ty + 5)), x] = True
            mask = mask | tmask
            col = np.where(tmask[..., None], np.array(L["tree_col"], float), col)
        haze = L.get("haze", 0)
        col = lerp(col, scene["sky_hor"], haze)
        img = np.where(mask[..., None], col, img)
        if L.get("mist"):
            m = np.exp(-((Y - ridge[None, :] - H * 0.04) / (H * 0.05)) ** 2) * L["mist"]
            img = lerp(img, scene.get("mist_col", scene["sky_hor"]), m[..., None])

    if horizon is not None:
        hy = int(horizon * H)
        above = img[:hy]
        refl = above[::-1][: H - hy]
        if refl.shape[0] < H - hy:
            refl = np.concatenate([refl, np.repeat(refl[-1:], H - hy - refl.shape[0], 0)])
        rows = np.arange(H - hy)
        shift = (np.sin(rows / 3.0 + phase * 4) * (1 + rows / (H - hy) * 6)).astype(int)
        refl = np.stack([np.roll(refl[r], shift[r], axis=0) for r in rows])
        water = lerp(refl, scene["water"], 0.35 + 0.35 * (rows / (H - hy))[:, None, None])
        img = np.concatenate([above, water * 0.9])
        if scene.get("shore"):
            sh = scene["shore"]
            edge = hy + (sh[0] + sh[1] * noise1d(W, rng, 5, 3)) * H
            m = Y > edge[None, :]
            depth = np.clip((Y - edge[None, :]) / (H * 0.2), 0, 1)
            img = np.where(m[..., None], lerp(sh[2], sh[3], depth[..., None]), img)

    # vignette + grain
    vx = (X / W - 0.5) * 2
    vy = (Y / H - 0.5) * 2
    v = 1 - 0.22 * (vx ** 2 + vy ** 2)
    img = img * v[..., None]
    img += rng.normal(0, 3.2, img.shape)
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6))


# scene presets ----------------------------------------------------
def alps(time="day"):
    if time == "sunrise":
        return dict(sky_top=(70, 90, 160), sky_hor=(250, 180, 150), sun=(0.78, 0.62, 0.018, (255, 170, 90)),
                    layers=[dict(y=0.62, amp=0.45, freq=2, peak=1.8, top=(190, 120, 120), bottom=(110, 80, 100), snow=0.25,
                                 snow_col=(255, 205, 190), haze=0.25),
                            dict(y=0.82, amp=0.22, freq=3, top=(60, 70, 80), bottom=(30, 40, 45), trees=160, tree_col=(25, 40, 35), mist=0.4),
                            dict(y=0.97, amp=0.1, freq=4, top=(40, 55, 40), bottom=(20, 30, 20), trees=120, tree_col=(15, 28, 20))],
                    mist_col=(240, 190, 170))
    return dict(sky_top=(40, 100, 200), sky_hor=(185, 215, 240), clouds=True, cloud=(250, 250, 255),
                layers=[dict(y=0.6, amp=0.42, freq=2, peak=1.7, top=(130, 140, 160), bottom=(80, 90, 110), snow=0.22, haze=0.3),
                        dict(y=0.78, amp=0.2, freq=3, top=(70, 110, 70), bottom=(40, 80, 45), trees=200, tree_col=(25, 60, 35), haze=0.1),
                        dict(y=0.95, amp=0.08, freq=5, top=(110, 160, 70), bottom=(70, 120, 50))])


def alps_lake():
    s = alps()
    s.update(water_at=0.7, water=(40, 90, 110), shore=(0.18, 0.04, (90, 130, 60), (50, 80, 40)))
    s["layers"] = s["layers"][:2]
    return s


def highlands(mist=True):
    return dict(sky_top=(70, 110, 170), sky_hor=(215, 220, 225), clouds=True, cloud=(240, 242, 245), sun=(random.uniform(0.2, 0.8), 0.3, 0.0, (180, 170, 140)),
                layers=[dict(y=0.6, amp=0.26, freq=2, rough=0.45, top=(95, 120, 115), bottom=(70, 95, 85), haze=0.4, mist=0.5 if mist else 0),
                        dict(y=0.76, amp=0.2, freq=2, rough=0.45, top=(120, 140, 70), bottom=(70, 100, 50), haze=0.08, mist=0.3 if mist else 0),
                        dict(y=0.95, amp=0.1, freq=3, top=(150, 95, 140), bottom=(100, 80, 60))], mist_col=(225, 228, 232))


def loch():
    s = highlands(False)
    s.update(water_at=0.68, water=(50, 80, 100))
    s["layers"] = s["layers"][:2]
    return s


def iceland_night():
    return dict(sky_top=(5, 10, 25), sky_hor=(20, 40, 60), stars=True, aurora=True, sky_curve=1.2,
                layers=[dict(y=0.7, amp=0.32, freq=1, peak=2.2, top=(40, 50, 65), bottom=(25, 30, 40), snow=0.06, snow_col=(120, 140, 160)),
                        dict(y=0.9, amp=0.03, flat=True, top=(70, 85, 100), bottom=(40, 50, 60))])


def iceland_day():
    return dict(sky_top=(120, 150, 185), sky_hor=(225, 230, 235), clouds=True, cloud=(240, 242, 245), sun=(0.25, 0.75, 0.012, (255, 210, 160)),
                water_at=0.72, water=(70, 120, 140),
                layers=[dict(y=0.65, amp=0.25, freq=2, peak=1.4, top=(220, 228, 236), bottom=(170, 185, 200), haze=0.3),
                        dict(y=0.715, amp=0.05, freq=6, top=(120, 190, 220), bottom=(90, 160, 200))],
                shore=(0.12, 0.02, (40, 40, 45), (20, 20, 25)))


def patagonia(time="sunrise"):
    return dict(sky_top=(50, 80, 150), sky_hor=(250, 190, 170) if time == "sunrise" else (200, 220, 240),
                clouds=time != "sunrise", cloud=(245, 245, 250),
                water_at=0.73, water=(60, 160, 170),
                layers=[dict(y=0.62, amp=0.5, freq=3, peak=3.0, rough=0.6,
                             top=(230, 120, 90) if time == "sunrise" else (120, 110, 115),
                             bottom=(110, 70, 80) if time == "sunrise" else (70, 70, 80), snow=0.08, haze=0.1,
                             snow_col=(255, 200, 180) if time == "sunrise" else (245, 245, 250)),
                        dict(y=0.72, amp=0.12, freq=3, top=(120, 110, 80), bottom=(80, 80, 60))],
                shore=(0.15, 0.03, (170, 150, 90), (110, 100, 60)))


# ------------------------------------------------------------ metadata
def exif(taken, offset, gps, model="Demo camera"):
    ex = Image.Exif()
    ex[0x010F] = "Lichtkasten"
    ex[0x0110] = model
    ex[0x8769] = {0x9003: taken, 0x9011: offset, 0x829D: R(18, 10), 0x829A: R(1, 500),
                  0x920A: R(69, 10), 0xA405: 24, 0x8827: 50}
    if gps:
        g = {}
        for k, v, pos, neg in ((2, gps[0], "N", "S"), (4, gps[1], "E", "W")):
            a = abs(v); deg = int(a); mins = (a - deg) * 60
            g[k] = (Fraction(deg), Fraction(int(mins)), Fraction(round((mins - int(mins)) * 6000), 100))
            g[k - 1] = pos if v >= 0 else neg
        if len(gps) > 2:
            g[6] = R(round(gps[2] * 10), 10); g[5] = b"\x00"
        g[17] = R(random.randint(0, 3599), 10); g[16] = "T"
        ex[0x8825] = g
    return ex


def jpeg(im, ex, q=88):
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q, exif=ex)
    return b.getvalue()


def stamp(dt):
    return dt.strftime("%Y:%m:%d %H:%M:%S")


def pxl(dt, mp=False):
    return dt.strftime("PXL_%Y%m%d_%H%M%S") + f"{dt.microsecond // 1000:03d}" + (".MP" if mp else "") + ".jpg"


def save_photo(folder, dt, offset, gps, scene, seed, size=(1600, 1200)):
    os.makedirs(folder, exist_ok=True)
    im = render(scene, size[0], size[1], seed)
    with open(os.path.join(folder, pxl(dt)), "wb") as f:
        f.write(jpeg(im, exif(stamp(dt), offset, gps)))


def save_motion(folder, dt, offset, gps, scene, seed, size=(1600, 1200)):
    os.makedirs(folder, exist_ok=True)
    tmp = tempfile.mkdtemp()
    n = 30
    for i in range(n):
        render(scene, 640, 480, seed, phase=i / n).save(os.path.join(tmp, f"f{i:03d}.png"))
    mp4 = os.path.join(tmp, "v.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "15", "-i", os.path.join(tmp, "f%03d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", mp4], check=True)
    video = open(mp4, "rb").read()
    shutil.rmtree(tmp)
    still = render(scene, size[0], size[1], seed, phase=0.5)
    gain = jpeg(Image.new("RGB", (size[0] // 4, size[1] // 4), (128, 128, 128)), Image.Exif())
    ts = 1_000_000
    xmp = (f'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF {RDF}>'
           '<rdf:Description rdf:about="" xmlns:GCamera="http://ns.google.com/photos/1.0/camera/" '
           'xmlns:Container="http://ns.google.com/photos/1.0/container/" '
           'xmlns:Item="http://ns.google.com/photos/1.0/container/item/" '
           f'GCamera:MotionPhoto="1" GCamera:MotionPhotoVersion="1" GCamera:MotionPhotoPresentationTimestampUs="{ts}">'
           '<Container:Directory><rdf:Seq>'
           '<rdf:li rdf:parseType="Resource"><Container:Item Item:Semantic="Primary" Item:Mime="image/jpeg"/></rdf:li>'
           f'<rdf:li rdf:parseType="Resource"><Container:Item Item:Semantic="GainMap" Item:Mime="image/jpeg" Item:Length="{len(gain)}"/></rdf:li>'
           f'<rdf:li rdf:parseType="Resource"><Container:Item Item:Mime="video/mp4" Item:Semantic="MotionPhoto" Item:Length="{len(video)}" Item:Padding="0"/></rdf:li>'
           '</rdf:Seq></Container:Directory></rdf:Description></rdf:RDF></x:xmpmeta>')
    with open(os.path.join(folder, pxl(dt, True)), "wb") as f:
        f.write(_with_xmp(jpeg(still, exif(stamp(dt), offset, gps)), xmp) + gain + video)


def save_pano(folder, dt, offset, gps, scene, seed, heading=200.0):
    os.makedirs(folder, exist_ok=True)
    W, H = 6000, 1600   # 225° x 60° of an 9600x4800 sphere
    im = render(scene, W, H, seed)
    full = (9600, 4800)
    left, top = (full[0] - W) // 2, (full[1] - H) // 2 - 150
    xmp = (f'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF {RDF}>'
           '<rdf:Description rdf:about="" xmlns:GPano="http://ns.google.com/photos/1.0/panorama/" '
           'GPano:ProjectionType="equirectangular" GPano:UsePanoramaViewer="True" '
           f'GPano:FullPanoWidthPixels="{full[0]}" GPano:FullPanoHeightPixels="{full[1]}" '
           f'GPano:CroppedAreaLeftPixels="{left}" GPano:CroppedAreaTopPixels="{top}" '
           f'GPano:CroppedAreaImageWidthPixels="{W}" GPano:CroppedAreaImageHeightPixels="{H}" '
           f'GPano:PoseHeadingDegrees="{heading}"/></rdf:RDF></x:xmpmeta>')
    with open(os.path.join(folder, dt.strftime("PXL_%Y%m%d_%H%M%S") + "000.PANO.jpg"), "wb") as f:
        f.write(_with_xmp(jpeg(im, exif(stamp(dt), offset, gps), 85), xmp))


# ------------------------------------------------------------ library
from datetime import datetime, timedelta


def trip(name, start, offset, spots, scenes, per_spot=3, seed0=0, sub=None):
    k = 0
    for si, (gps, sc) in enumerate(zip(spots, scenes)):
        folder = os.path.join(OUT, name, sub[si]) if sub else os.path.join(OUT, name)
        t = start + timedelta(days=si, hours=random.randint(0, 2))
        for j in range(per_spot):
            g = (gps[0] + random.uniform(-0.004, 0.004), gps[1] + random.uniform(-0.006, 0.006), gps[2] if len(gps) > 2 else 500)
            t += timedelta(minutes=random.randint(7, 70), seconds=random.randint(0, 59), milliseconds=random.randint(0, 999))
            scene = sc() if callable(sc) else sc
            yield folder, t, offset, g, scene, seed0 + k
            k += 1


random.seed(7)
if os.path.exists(OUT) and os.listdir(OUT):
    sys.exit(f"{OUT} is not empty")

# Swiss Alps, with day subfolders, a panorama, a motion photo and a GPX track
alps_spots = [(46.0207, 7.7491, 1620), (45.9834, 7.7854, 3089), (46.6242, 8.0414, 1034)]
alps_scenes = [alps, lambda: alps("sunrise"), alps_lake]
days = ["Day 1 Zermatt", "Day 2 Gornergrat", "Day 3 Grindelwald"]
items = list(trip("2025-07 Swiss Alps", datetime(2025, 7, 14, 8, 10), "+02:00", alps_spots, alps_scenes, 4, 100, days))
for i, (f, t, o, g, s, seed) in enumerate(items):
    if i == 5:
        save_pano(f, t, o, g, alps("sunrise"), seed)
    elif i == 2:
        save_motion(f, t, o, g, s, seed)
    else:
        save_photo(f, t, o, g, s, seed, (1600, 1200) if i % 3 else (1200, 1600))
# GPX hike Zermatt -> Riffelalp
os.makedirs(os.path.join(OUT, "2025-07 Swiss Alps", "gpx"), exist_ok=True)
pts = []
t0 = datetime(2025, 7, 14, 6, 30)
lat, lon, ele = 46.0207, 7.7491, 1620
for i in range(120):
    lat += (45.9890 - 46.0207) / 120 + random.uniform(-0.0004, 0.0004)
    lon += (7.7700 - 7.7491) / 120 + random.uniform(-0.0004, 0.0004)
    ele += (2580 - 1620) / 120 + random.uniform(-4, 4)
    pts.append(f'<trkpt lat="{lat:.6f}" lon="{lon:.6f}"><ele>{ele:.1f}</ele><time>{(t0 + timedelta(minutes=2 * i)).strftime("%Y-%m-%dT%H:%M:%SZ")}</time></trkpt>')
open(os.path.join(OUT, "2025-07 Swiss Alps", "gpx", "riffelalp-hike.gpx"), "w").write(
    '<?xml version="1.0" encoding="UTF-8"?><gpx version="1.1" creator="Lichtkasten demo" xmlns="http://www.topografix.com/GPX/1/1">'
    '<trk><name>Zermatt – Riffelalp</name><trkseg>' + "".join(pts) + '</trkseg></trk></gpx>')

# Iceland: aurora (motion), glacier lagoon
ice_spots = [(64.9416, -23.3070, 20), (64.0485, -16.1797, 5), (63.4040, -19.0450, 10)]
for i, (f, t, o, g, s, seed) in enumerate(trip("2025-02 Iceland", datetime(2025, 2, 10, 17, 30), "+00:00", ice_spots,
                                              [iceland_night, iceland_day, iceland_day], 3, 300)):
    (save_motion if i == 0 else save_photo)(f, t, o, g, s, seed)

# Scottish Highlands
sc_spots = [(56.6826, -5.1023, 150), (57.5076, -6.1838, 300), (57.2737, -5.5161, 10), (57.3229, -4.4244, 20)]
for f, t, o, g, s, seed in trip("2024-09 Scottish Highlands", datetime(2024, 9, 3, 9, 0), "+01:00", sc_spots,
                                [highlands, highlands, loch, loch], 3, 500):
    save_photo(f, t, o, g, s, seed)

# Patagonia
pa_spots = [(-50.9423, -72.9682, 100), (-49.2710, -72.9300, 400), (-50.4712, -73.0360, 200)]
for f, t, o, g, s, seed in trip("2026-01 Patagonia", datetime(2026, 1, 8, 6, 15), "-03:00", pa_spots,
                                [patagonia, lambda: patagonia("day"), lambda: patagonia("day")], 3, 700):
    save_photo(f, t, o, g, s, seed)
import time as _t
for root, _, files in os.walk(OUT):
    for fn in files:
        if fn.startswith("PXL_"):
            d = datetime.strptime(fn[4:19], "%Y%m%d_%H%M%S")
            ts = _t.mktime(d.timetuple())
            os.utime(os.path.join(root, fn), (ts, ts))
print("done")
