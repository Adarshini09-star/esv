"""TerraSense tutorial video renderer, version 2 (editable source; adapted from the first tutorial's renderer).

Draws every frame with Pillow at 1920x1080, 30 fps, and pipes each scene to ffmpeg (H.264, one file per scene).
The storyboard (what appears when) is in storyboard.py; narration timing comes from build/timing.json (src/tts.py);
screenshots and replay frame sequences come from the running app (src/capture.mjs).

    python src/render.py                 # all scenes  -> build/scenes/<id>.mp4
    python src/render.py home workflow   # only these scenes
    python src/render.py --still home 12.5 out.png   # one frame for checking
"""
from __future__ import annotations

import json
import math
import os
import pathlib
import subprocess
import sys
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[1]
W, H, FPS = 1920, 1080, 30

# TerraSense palette (app/globals.css --ts-* tokens)
PAGE = (232, 232, 216); CARD = (246, 243, 234); CARD2 = (239, 233, 220); SAND = (217, 203, 180)
SAGE = (168, 185, 160); FOREST = (82, 107, 84); OLIVE = (52, 72, 59); INK = (37, 48, 42); INK2 = (79, 91, 81)
INK3 = (95, 104, 92); LINE = (214, 207, 189); AMBER = (174, 124, 36); AMBER_INK = (111, 79, 27); AMBER_BG = (243, 230, 200)
CREAM = (246, 243, 234); NAVINK = (223, 228, 214)

FONTS = ROOT / "assets/fonts"
os.environ.setdefault("PYTHONUTF8", "1")


@lru_cache(None)
def font(kind: str, size: int, weight: int = 600) -> ImageFont.FreeTypeFont:
    if kind == "display":
        f = ImageFont.truetype(str(FONTS / "Archivo-Variable.ttf"), size)
        f.set_variation_by_axes([weight])
        return f
    return ImageFont.truetype(str(FONTS / ("AtkinsonHyperlegible-Bold.ttf" if weight >= 700 else "AtkinsonHyperlegible-Regular.ttf")), size)


def ease(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def ease_out(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def ramp(t: float, t0: float, d: float = 0.5) -> float:
    return ease((t - t0) / d) if d > 0 else float(t >= t0)


def lerp(a, b, k):
    return a + (b - a) * k


# ---------------------------------------------------------------- text and layers
def wrap(text: str, f: ImageFont.FreeTypeFont, maxw: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split(" "):
        test = (cur + " " + word).strip()
        if f.getlength(test) <= maxw or not cur:
            cur = test
        else:
            lines.append(cur); cur = word
    if cur:
        lines.append(cur)
    return lines


@lru_cache(None)
def text_layer(text: str, kind: str, size: int, weight: int, color: tuple, maxw: int = 10000, lh: float = 1.22,
               align: str = "left") -> Image.Image:
    f = font(kind, size, weight)
    lines = []
    for para in text.split("\n"):
        lines += wrap(para, f, maxw)
    asc, desc = f.getmetrics()
    step = int(size * lh)
    w = int(max(f.getlength(l) for l in lines)) + 4
    h = step * (len(lines) - 1) + asc + desc + 4
    im = Image.new("RGBA", (w, h), color + (0,))
    d = ImageDraw.Draw(im)
    for i, l in enumerate(lines):
        x = (w - f.getlength(l)) / 2 if align == "center" else 0
        d.text((x, i * step), l, font=f, fill=color + (255,))
    return im


def put(dst: Image.Image, layer: Image.Image, x: float, y: float, alpha: float = 1.0):
    if alpha <= 0.003:
        return
    if alpha < 0.997:
        layer = layer.copy()
        a = layer.getchannel("A").point(lambda v: int(v * alpha))
        layer.putalpha(a)
    dst.alpha_composite(layer, (int(round(x)), int(round(y))))


def rrect(size, radius, fill, outline=None, width=0, dashed=False) -> Image.Image:
    w, h = size
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=fill, outline=None if dashed else outline, width=width)
    if dashed and outline:
        for x in range(radius, w - radius, 18):
            d.line((x, 1, min(x + 10, w - radius), 1), fill=outline, width=width)
            d.line((x, h - 2, min(x + 10, w - radius), h - 2), fill=outline, width=width)
        for y in range(radius, h - radius, 18):
            d.line((1, y, 1, min(y + 10, h - radius)), fill=outline, width=width)
            d.line((w - 2, y, w - 2, min(y + 10, h - radius)), fill=outline, width=width)
    return im


@lru_cache(None)
def shadow(size, radius=26, blur=28, opacity=70, offset=14):
    w, h = size
    pad = blur * 2
    im = Image.new("RGBA", (w + 2 * pad, h + 2 * pad + offset), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((pad, pad + offset, pad + w, pad + h + offset), radius, fill=(40, 50, 40, opacity))
    return im.filter(ImageFilter.GaussianBlur(blur)), pad


@lru_cache(None)
def card(size, fill=CARD, radius=26, outline=LINE, width=2, dashed=False):
    return rrect(size, radius, fill + (255,), outline + (255,) if outline else None, width, dashed)


def put_card(dst, x, y, w, h, alpha=1.0, fill=CARD, outline=LINE, dashed=False, shadow_on=True, radius=26):
    if shadow_on:
        s, pad = shadow((w, h), radius)
        put(dst, s, x - pad, y - pad, alpha)
    put(dst, card((w, h), fill, radius, outline, 2, dashed), x, y, alpha)


# chips: what kind of feature is on screen
CHIP = {
    "existing": ("HISTORICAL RECORDS", OLIVE, CREAM, False),
    "replay": ("RECORDED READINGS · ILLUSTRATION ONLY", OLIVE, CREAM, False),
    "experimental": ("EXPERIMENTAL · PAST DATES ONLY", AMBER_BG, AMBER_INK, False),
    "guidance": ("HISTORICAL RESEARCH · NOT A LIVE WARNING SERVICE", CARD2, INK, False),
}
CHAPTERS = 7


@lru_cache(None)
def chip(kind: str) -> Image.Image:
    label, bg, fg, dashed = CHIP[kind]
    t = text_layer(label, "body", 21, 700, fg)
    w, h = t.width + 40, 46
    im = rrect((w, h), 23, bg + (255,), AMBER if dashed else (bg if bg != CARD2 else LINE), 2, dashed)
    im.alpha_composite(t, (20, (h - t.height) // 2 + 1))
    return im


@lru_cache(None)
def logo(size=72) -> Image.Image:
    im = rrect((size, size), int(size * 0.24), OLIVE + (255,))
    d = ImageDraw.Draw(im)
    for i in range(3):
        y0 = size * (0.34 + 0.16 * i)
        pts = [(size * 0.2 + k * size * 0.6 / 24, y0 + math.sin(k / 24 * 2 * math.pi) * size * 0.045) for k in range(25)]
        d.line(pts, fill=CREAM + (255,), width=max(2, size // 22), joint="curve")
    return im


# ---------------------------------------------------------------- backgrounds and environment graphics
@lru_cache(None)
def page_bg() -> Image.Image:
    im = Image.new("RGBA", (W, H), PAGE + (255,))
    d = ImageDraw.Draw(im)
    for i in range(9):                                       # faint contour lines (topography)
        cx, cy, r = 1700, -120, 260 + i * 120
        d.ellipse((cx - r * 1.4, cy - r, cx + r * 1.4, cy + r), outline=(222, 222, 204, 255), width=2)
    return im


def waves(dst, t, y0=760, amp=26, colors=((168, 185, 160), (127, 154, 124), (82, 107, 84), (52, 72, 59)), alpha=1.0, phase=0.0):
    """Layered river bands flowing to the right (environmental motif from the landing page)."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    xs = np.linspace(0, W, 97)
    for i, c in enumerate(colors):
        base = y0 + i * 62
        ys = base + amp * np.sin(xs / (310 + 40 * i) + t * (0.55 + 0.12 * i) + phase + i) \
            + amp * 0.45 * np.sin(xs / 150 - t * 0.8 + i * 2)
        poly = [(0, H)] + list(zip(xs.tolist(), ys.tolist())) + [(W, H)]
        d.polygon(poly, fill=c + (255,))
        # dashed flow line on each band
        for k in range(0, 96, 4):
            off = (t * 40 + i * 30) % (W / 24)
            x1 = xs[k] + off; x2 = x1 + 40
            y1 = base + 26 + amp * np.sin(x1 / (310 + 40 * i) + t * (0.55 + 0.12 * i) + phase + i)
            d.line((x1, y1, x2, y1), fill=(246, 243, 234, 70), width=3)
    put(dst, layer, 0, 0, alpha)


@lru_cache(None)
def stations_xy():
    import csv
    rows = list(csv.DictReader(open(ROOT / "assets/stations.csv", encoding="utf-8")))
    return [(float(r["latitude"]), float(r["longitude"]), r["station_type"]) for r in rows]


def station_map(dst, t, box, t0=0.0, alpha=1.0, pulse=True):
    """The 155 real gauge locations (lat/lon from the app's station table); no basemap, like the app's own map."""
    x0, y0, w, h = box
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for gx in range(70, 100, 5):
        X = (gx - 68) / 30 * w
        d.line((X, 0, X, h), fill=(205, 205, 186, 255), width=1)
    for gy in range(10, 40, 5):
        Y = h - (gy - 6) / 31 * h
        d.line((0, Y, w, Y), fill=(205, 205, 186, 255), width=1)
    pts = stations_xy()
    for i, (lat, lon, typ) in enumerate(pts):
        k = ramp(t, t0 + i * 0.012, 0.35)
        if k <= 0:
            continue
        X = (lon - 68) / 30 * w; Y = h - (lat - 6) / 31 * h
        r = 7 * k
        col = OLIVE if typ == "river" else (FOREST if typ in ("reservoir", "barrage") else INK3)
        if typ in ("reservoir", "barrage"):
            d.rectangle((X - r, Y - r, X + r, Y + r), fill=col + (255,))
        elif typ == "river":
            d.ellipse((X - r, Y - r, X + r, Y + r), fill=col + (255,))
        else:
            d.ellipse((X - r, Y - r, X + r, Y + r), outline=col + (255,), width=2)
        if pulse and k >= 1:
            ph = (t * 0.5 + i * 0.37) % 3.0
            if ph < 1.0:
                rr = 8 + ph * 18
                d.ellipse((X - rr, Y - rr, X + rr, Y + rr), outline=FOREST + (int(120 * (1 - ph)),), width=2)
    put(dst, lay, x0, y0, alpha)


def rain(dst, t, box, alpha=1.0, n=36, seed=3):
    x0, y0, w, h = box
    rng = np.random.default_rng(seed)
    xs = rng.uniform(0, w, n); sp = rng.uniform(160, 260, n); ph = rng.uniform(0, h, n)
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for x, s, p in zip(xs, sp, ph):
        y = (p + t * s) % (h + 30) - 30
        d.line((x, y, x - 5, y + 22), fill=FOREST + (150,), width=3)
    put(dst, lay, x0, y0, alpha)




# ---------------------------------------------------------------- screenshots in a browser frame
FRAME_X, FRAME_Y, FRAME_W, FRAME_H = 610, 120, 1230, 764
BAR = 50
VW, VH = FRAME_W, FRAME_H - BAR


@lru_cache(None)
def screen(name: str) -> Image.Image:
    return Image.open(ROOT / f"assets/screens/{name}.jpg").convert("RGB")


@lru_cache(64)
def seq_frame(seq: str, n: int) -> Image.Image:
    return Image.open(ROOT / f"assets/screens/{seq}/{n:03d}.jpg").convert("RGB")


@lru_cache(None)
def browser_chrome(path: str) -> Image.Image:
    im = Image.new("RGBA", (FRAME_W, BAR), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, FRAME_W - 1, BAR + 30), 22, fill=OLIVE + (255,))
    for i, c in enumerate([(201, 143, 112), (217, 203, 180), (168, 185, 160)]):
        d.ellipse((22 + i * 26, 18, 36 + i * 26, 32), fill=c + (255,))
    d.rounded_rectangle((120, 10, FRAME_W - 120, 40), 15, fill=(70, 92, 76, 255))
    tl = text_layer(f"terrasense  {path}", "body", 19, 400, NAVINK)
    im.alpha_composite(tl, ((FRAME_W - tl.width) // 2, 13))
    return im


def crop_rect(img: Image.Image, x, y, w):
    w = min(w, img.width)
    h = w * VH / VW
    if h > img.height:                                     # short image: fit its height instead
        h = img.height; w = h * VW / VH
    x = max(0.0, min(x, img.width - w)); y = max(0.0, min(y, img.height - h))
    return x, y, w, h


def shot_image(shot, t_shot, dur):
    """A full-page screenshot, or the frame of a captured replay sequence that plays during the shot."""
    if "seq" not in shot:
        return screen(shot["img"])
    a, b = shot["frames"]
    hold = shot.get("hold", 0.6)
    k = min(1.0, max(0.0, (t_shot - hold) / max(0.1, shot.get("play", dur - hold - 0.5))))
    return seq_frame(shot["seq"], int(round(lerp(a, b, k))))


def viewport(shot, k, t_shot, dur=10.0) -> Image.Image:
    img = shot_image(shot, t_shot, dur)
    a = shot["from"]; b = shot.get("to", a)
    x, y, w = (lerp(a[i], b[i], ease(k)) for i in range(3))
    x, y, w, h = crop_rect(img, x, y, w)
    v = img.resize((VW, VH), Image.BICUBIC, box=(x, y, x + w, y + h)).convert("RGBA")
    hls = shot.get("hl", [])
    if hls:
        ov = Image.new("RGBA", (VW, VH), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        dim, boxes = 0.0, []
        for (rx, ry, rw, rh, t_on) in hls:
            q = ramp(t_shot, t_on, 0.6)
            if q <= 0:
                continue
            sx, sy = (rx - x) * VW / w, (ry - y) * VH / h
            boxes.append((sx, sy, rw * VW / w, rh * VH / h, q)); dim = max(dim, q)
        if boxes:
            d.rectangle((0, 0, VW, VH), fill=(30, 40, 34, int(70 * dim)))
            for sx, sy, sw, sh, q in boxes:
                d.rounded_rectangle((sx - 10, sy - 10, sx + sw + 10, sy + sh + 10), 14, fill=(0, 0, 0, 0))
            v.alpha_composite(ov)
            d2 = ImageDraw.Draw(v)
            for sx, sy, sw, sh, q in boxes:
                pad = 10 + 8 * (1 - q)
                d2.rounded_rectangle((sx - pad, sy - pad, sx + sw + pad, sy + sh + pad), 14, outline=AMBER + (int(255 * q),), width=5)
    return v


def draw_screen(dst, seg, t):
    """Browser frame with the active shot (crossfading 0.5 s from the previous one)."""
    shots = seg["shots"]
    s, pad = shadow((FRAME_W, FRAME_H), 22, 30, 80, 16)
    put(dst, s, FRAME_X - pad, FRAME_Y - pad)
    idx = max(i for i, sh in enumerate(shots) if sh["t"] <= t or i == 0)
    cur = shots[idx]
    nxt_t = shots[idx + 1]["t"] if idx + 1 < len(shots) else seg["t1"]
    dur = max(0.1, nxt_t - cur["t"])
    hold = cur.get("hold", 0.4)
    k = (t - cur["t"] - hold) / max(0.1, dur - hold - 0.4)
    v = viewport(cur, k, t - cur["t"], dur)
    fade = ramp(t, cur["t"], 0.5) if idx > 0 else 1.0
    path = cur.get("path", seg["path"])
    if fade < 1 and idx > 0:
        prev = shots[idx - 1]
        pv = viewport(prev, 1.0, t - prev["t"], cur["t"] - prev["t"])
        v = Image.blend(pv, v, fade)
        if fade <= 0.5:
            path = prev.get("path", seg["path"])
    mask = Image.new("L", (VW, VH), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, -30, VW - 1, VH - 1), 22, fill=255)
    dst.paste(v.convert("RGB"), (FRAME_X, FRAME_Y + BAR), mask)
    put(dst, browser_chrome(path), FRAME_X, FRAME_Y)


def draw_side(dst, seg, t, scene):
    """Left column: chapter number, title, kind of content, and the key points that appear with the narration."""
    x = 96
    put(dst, text_layer(f"{scene['n']:02d} / {CHAPTERS:02d}", "body", 22, 700, FOREST), x, 128, ramp(t, 0.5))
    tl = text_layer(scene["title"], "display", 48, 640, INK, 450, 1.08)
    k = ramp(t, 0.55, 0.6)
    put(dst, tl, x - 30 * (1 - k), 168, k)
    yc = 168 + tl.height + 26
    ch = chip(seg["chip"])
    if ch.width > 470:
        ch = ch.resize((470, int(ch.height * 470 / ch.width)), Image.LANCZOS)
    put(dst, ch, x, yc, ramp(t, 0.8))
    y = yc + 78
    pts = seg.get("points", [])
    for i, (tp, txt) in enumerate(pts):
        q = ramp(t, tp, 0.5)
        if q <= 0:
            continue
        active = i == max(j for j, (tq, _) in enumerate(pts) if tq <= t)
        lay = text_layer(txt, "body", 26, 700 if active else 400, INK if active else INK3, 430, 1.25)
        dot = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
        ImageDraw.Draw(dot).ellipse((0, 0, 15, 15), fill=(AMBER if active else SAGE) + (255,))
        put(dst, dot, x, y + 9, q)
        put(dst, lay, x + 30 + 20 * (1 - q), y, q)
        y += lay.height + 20


# ---------------------------------------------------------------- full-frame segments
FACTS = [("4,548", "recorded floods (INDOFLOODS, 1965–2020)"), ("155", "measuring stations across India"),
         ("8.1 million", "river-level readings from CWC"), ("1991–2023", "daily catchment rainfall (IPED)")]


def seg_intro(dst, seg, t, scene):
    S = scene["S"]
    waves(dst, t, y0=800, amp=22)
    station_map(dst, t, (1240, 80, 560, 580), t0=0.6, alpha=0.95)
    put(dst, logo(96), 120, 170, ramp(t, 0.3))
    put(dst, text_layer("TerraSense", "display", 112, 680, INK), 240, 156, ramp(t, 0.45))
    put(dst, text_layer("Historical flood intelligence and decision support", "display", 42, 520, FOREST, 1050), 124, 300, ramp(t, 0.9))
    put(dst, text_layer("Product tutorial", "body", 30, 400, INK2, 1000), 126, 366, ramp(t, 1.3))
    for i, (big, small) in enumerate(FACTS):                      # the data, as the narration names it
        q = ramp(t, S[3] + 0.3 + i * 0.6, 0.6)
        if q <= 0:
            continue
        x, y = 120 + (i % 2) * 530, 440 + (i // 2) * 128
        put_card(dst, x, y + 16 * (1 - q), 500, 108, q, shadow_on=False)
        put(dst, text_layer(big, "display", 40, 680, OLIVE), x + 28, y + 14 + 16 * (1 - q), q)
        put(dst, text_layer(small, "body", 22, 400, INK2, 450), x + 28, y + 66 + 16 * (1 - q), q)
    q = ramp(t, S[4], 0.6)
    if q > 0:
        note = text_layer("Historical records only · a research tool, not a live flood-warning service", "body", 24, 700, CREAM, 1000)
        put_card(dst, 120, 712, note.width + 56, note.height + 34, q, fill=OLIVE, outline=OLIVE, shadow_on=False)
        put(dst, note, 148, 729, q)
    put(dst, text_layer("The 155 real station locations", "body", 20, 400, INK3), 1250, 666, ramp(t, 3.0))


SUMMARY = ["Recorded floods", "River readings", "Rainfall", "Flood replay", "24-hour river-level model (experimental)"]


def seg_outro(dst, seg, t, scene):
    S = scene["S"]
    waves(dst, t, y0=820, amp=20)
    put(dst, logo(100), 910, 110, ramp(t, 0.4))
    tl = text_layer("TerraSense", "display", 92, 680, INK)
    put(dst, tl, (W - tl.width) / 2, 230, ramp(t, 0.6))
    sub = text_layer("Historical flood intelligence and decision support", "display", 34, 520, FOREST)
    put(dst, sub, (W - sub.width) / 2, 352, ramp(t, 0.9))
    chips = [text_layer(s, "display", 26, 600, OLIVE) for s in SUMMARY]
    widths = [c.width + 48 for c in chips]
    x = (W - (sum(widths) + 16 * (len(chips) - 1))) / 2
    for i, (c, w) in enumerate(zip(chips, widths)):
        q = ramp(t, S[0] + 0.6 + i * 0.5, 0.5)
        put_card(dst, int(x), 440 + int(12 * (1 - q)), w, 60, q, shadow_on=False, radius=30)
        put(dst, c, x + 24, 452 + 12 * (1 - q), q)
        x += w + 16
    q = ramp(t, S[2], 0.6)
    if q > 0:
        m = text_layer("For official flood warnings, follow the Central Water Commission and your local authorities.", "body", 28, 700, CREAM, 1500, align="center")
        put_card(dst, (W - m.width - 72) // 2, 560, m.width + 72, m.height + 40, q, fill=OLIVE, outline=OLIVE, shadow_on=False)
        put(dst, m, (W - m.width) / 2, 580, q)
    q = ramp(t, S[3] - 0.2, 0.6)
    m2 = text_layer("Thank you for watching", "display", 40, 620, INK)
    put(dst, m2, (W - m2.width) / 2, 680, q)


# ---------------------------------------------------------------- scenes
def wipe(dst, t, dur, n_in=0.6, n_out=0.6):
    """Forest-green panel: uncovers the scene at its start and covers it at its end, so scene files cut cleanly."""
    if t < n_in:
        ImageDraw.Draw(dst).rectangle((int(W * ease_out(t / n_in)), 0, W, H), fill=OLIVE + (255,))
    if t > dur - n_out:
        ImageDraw.Draw(dst).rectangle((0, 0, int(W * ease((t - (dur - n_out)) / n_out)), H), fill=OLIVE + (255,))


def progress(dst, t, scene):
    """Thin chapter bar at the very top."""
    d = ImageDraw.Draw(dst)
    seg_w = (W - 192 - 8 * (CHAPTERS - 1)) / CHAPTERS
    for i in range(CHAPTERS):
        x = 96 + i * (seg_w + 8)
        d.rounded_rectangle((x, 52, x + seg_w, 58), 3, fill=SAND + (255,))
        if i + 1 < scene["n"]:
            d.rounded_rectangle((x, 52, x + seg_w, 58), 3, fill=FOREST + (255,))
        elif i + 1 == scene["n"]:
            d.rounded_rectangle((x, 52, x + seg_w * min(1.0, t / scene["dur"]), 58), 3, fill=AMBER + (255,))


def frame(scene, t) -> Image.Image:
    segs = scene["segments"]
    i = max(j for j, s in enumerate(segs) if s["t0"] <= t or j == 0)

    def draw(seg, tt):
        lay = page_bg().copy()
        if seg["type"] == "screen":
            draw_side(lay, seg, tt, scene); draw_screen(lay, seg, tt)
        elif seg["type"] == "intro":
            seg_intro(lay, seg, tt, scene)
        elif seg["type"] == "outro":
            seg_outro(lay, seg, tt, scene)
        return lay

    cur = draw(segs[i], t)
    k = ramp(t, segs[i]["t0"], 0.6) if i > 0 else 1.0
    if k < 1:
        cur = Image.blend(draw(segs[i - 1], t), cur, k)
    if scene["id"] not in ("intro", "outro"):
        progress(cur, t, scene)
    wipe(cur, t, scene["dur"], 0.6, 0.6 if scene["id"] != "outro" else 1.2)
    return cur.convert("RGB")


FFMPEG = os.environ.get("FFMPEG", "ffmpeg")


def render_scene(scene, out: pathlib.Path):
    n = int(round(scene["dur"] * FPS))
    tmp = out.with_name(out.stem + ".part.mp4")
    cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS), "-movflags", "+faststart", str(tmp)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(n):
        p.stdin.write(frame(scene, f / FPS).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise SystemExit(f"ffmpeg failed for {scene['id']}")
    tmp.replace(out)
    print(f"{scene['id']}: {n} frames", flush=True)


def scenes():
    from storyboard import build
    return build(json.loads((ROOT / "build/timing.json").read_text(encoding="utf-8")),
                 json.loads((ROOT / "build/capture.json").read_text(encoding="utf-8")))


def main():
    sc_all = scenes()
    args = sys.argv[1:]
    if args and args[0] == "--still":
        sc = next(s for s in sc_all if s["id"] == args[1])
        frame(sc, float(args[2])).save(args[3]); return
    out = ROOT / "build/scenes"; out.mkdir(parents=True, exist_ok=True)
    for sc in sc_all:
        if not args or sc["id"] in args:
            render_scene(sc, out / f"{sc['n']:02d}_{sc['id']}.mp4")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "src"))
    main()
