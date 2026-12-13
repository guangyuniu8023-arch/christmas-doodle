"""doodlekit - vivid dry-crayon, flat pop-sticker, and felt-window engine for christmas-doodle.

Pure deterministic numpy + OpenCV + Pillow rendering.
Original photo pixels are never altered except where strokes, stickers, or
real RGBA felt windows (with optical wide-angle lens warp) are composited.

Brushes:
    crayon  干蜡笔    opaque saturated dry wax stroke with subtle paper-tooth grain
    chalk   干粉笔    textured opaque white/pastel chalk with powdery edges
    marker  马克笔    clean matte organic gouache/marker fill (confetti dots, sparkles)
    flat    扁平贴纸  crisp hand-cut flat-illustration sticker fill (gifts, sack icons)
    sketch  连笔草稿  multi-pass hand-scribbled line with overshoot (01 tree-top star)
    fluffy  毛绒边    soft woolly trim (Santa hat cuff & pom-pom, stocking fluff)
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
FONT_DIR = os.path.join(SKILL_DIR, "fonts")
ASSET_DIR = os.path.join(SKILL_DIR, "assets")

FONTS = {
    "bold": "Schoolbell-Regular.ttf",             # chunky hand-lettered display (06 MERRY CHRISTMAS)
    "tall": "SueEllenFrancisco-Regular.ttf",      # playful tall handwritten caps
    "kid": "AnnieUseYourTelescope-Regular.ttf",   # airy diary hand
    "coming": "ComingSoon-Regular.ttf",           # friendly comic print
    "indie": "IndieFlower-Regular.ttf",           # relaxed marker print
    "caps": "WaitingfortheSunrise.ttf",           # slim marker caps
    "script": "LaBelleAurore.ttf",                # cursive pen script
    "cn": "ZCOOLKuaiLe-Regular.ttf",              # playful Chinese hand (only if explicitly requested)
}

# Warm matte Christmas dry-crayon & illustrated sticker palette (matching references/01..09-*.png)
PALETTE = {
    "red": "#DC3232",
    "red_dark": "#B82424",
    "red_light": "#EC554D",
    "green": "#28B44B",
    "green_dark": "#1B8A3A",
    "green_light": "#5EC959",
    "yellow": "#F5DF44",
    "gold": "#E6BE46",
    "white": "#F9F8F3",
    "cream": "#FFF6E5",
    "blue": "#367BE5",
    "cyan": "#4BCAC7",
    "pink": "#EE6FA8",
    "lavender": "#967CE3",
    "brown": "#C47D48",
    "brown_dark": "#7B4A27",
    "orange": "#EC6C35",
    "ink": "#262320",
}

BRUSH_W = {
    "crayon": 0.0078,
    "chalk": 0.0058,
    "marker": 0.0066,
    "flat": 0.0038,
    "sketch": 0.0046,
    "fluffy": 0.0046,
}

_font_cache: dict = {}


def font(key: str, px: int) -> ImageFont.FreeTypeFont:
    path = FONTS.get(key, key)
    if not os.path.isabs(path):
        path = os.path.join(FONT_DIR, path)
    if not os.path.exists(path):
        path = os.path.join(FONT_DIR, FONTS["bold"])
    k = (path, int(px))
    if k not in _font_cache:
        _font_cache[k] = ImageFont.truetype(path, int(max(8, px)))
    return _font_cache[k]


def has_cjk(s: str) -> bool:
    return any("\u2e80" <= ch <= "\u9fff" or "\uf900" <= ch <= "\ufaff" or "\u3000" <= ch <= "\u303f"
               for ch in s)


def hex2rgb(c) -> tuple[float, float, float]:
    if isinstance(c, str) and c in PALETTE:
        c = PALETTE[c]
    if isinstance(c, (list, tuple)):
        v = [float(x) for x in c[:3]]
        return tuple(x / 255.0 if max(v) > 1.0 else x for x in v)
    c = str(c).lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return tuple(int(c[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


# ----------------------------------------------------------------------------
# geometry helpers
# ----------------------------------------------------------------------------

def catmull(pts, closed: bool = False, n: int = 14) -> np.ndarray:
    P = np.asarray(pts, float)
    if len(P) < 3:
        return P
    if closed:
        P = np.vstack([P[-1], P, P[0], P[1]])
    else:
        P = np.vstack([P[0], P, P[-1]])
    out = []
    t = np.linspace(0, 1, n, endpoint=False)[:, None]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        out.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                          + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P[-2][None])
    return np.vstack(out)


def arc(cx, cy, rx, ry, a0, a1, n=None, rot=0.0) -> np.ndarray:
    n = n or max(14, int(abs(a1 - a0) / (2 * math.pi) * 90))
    a = np.linspace(a0, a1, n)
    x, y = rx * np.cos(a), ry * np.sin(a)
    if rot:
        c, s = math.cos(rot), math.sin(rot)
        x, y = x * c - y * s, x * s + y * c
    return np.stack([cx + x, cy + y], 1)


def resample(path: np.ndarray, step: float) -> np.ndarray:
    path = np.asarray(path, float)
    if len(path) < 2:
        return path
    d = np.sqrt((np.diff(path, axis=0) ** 2).sum(1))
    s = np.concatenate([[0], np.cumsum(d)])
    if s[-1] < 1e-6:
        return path[:1]
    n = max(2, int(s[-1] / step) + 1)
    t = np.linspace(0, s[-1], n)
    return np.stack([np.interp(t, s, path[:, 0]), np.interp(t, s, path[:, 1])], 1)


def smooth_noise(n: int, rng, corr: float) -> np.ndarray:
    corr = max(1.0, corr)
    k = int(corr * 3) + 1
    raw = rng.normal(size=n + 2 * k)
    x = np.arange(-k, k + 1)
    ker = np.exp(-0.5 * (x / corr) ** 2)
    ker /= ker.sum()
    sm = np.convolve(raw, ker, mode="same")[k:k + n]
    return sm / (np.sqrt((ker ** 2).sum()) + 1e-9)


def wobble(path: np.ndarray, amp: float, rng, corr_px: float = 36.0, step: float = 1.5) -> np.ndarray:
    p = resample(path, step)
    if len(p) < 3 or amp <= 0:
        return p
    tan = np.gradient(p, axis=0)
    tan /= (np.linalg.norm(tan, axis=1, keepdims=True) + 1e-9)
    nrm = np.stack([-tan[:, 1], tan[:, 0]], 1)
    disp = smooth_noise(len(p), rng, corr_px / step) * amp
    return p + nrm * disp[:, None]


def rot2(pts: np.ndarray, deg: float) -> np.ndarray:
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return pts @ np.array([[c, s], [-s, c]])


# ----------------------------------------------------------------------------
# shape geometry container
# ----------------------------------------------------------------------------

@dataclass
class Part:
    role: str = "main"
    color: object = None
    brush: str | None = None
    width: float = 1.0
    paths: list = field(default_factory=list)   # (pts, closed, poly)
    fills: list = field(default_factory=list)   # pts
    masks: list = field(default_factory=list)   # (float mask, x0, y0)


class Geo:
    def __init__(self):
        self.parts: list[Part] = []

    def part(self, role="main", color=None, brush=None, width=1.0, separate=False) -> Part:
        if not separate:
            for p in self.parts:
                if p.role == role and p.color == color and p.brush == brush and p.width == width:
                    return p
        p = Part(role, color, brush, width)
        self.parts.append(p)
        return p

    def path(self, pts, closed=False, poly=False, **kw):
        self.part(**kw).paths.append((np.asarray(pts, float), closed, poly))

    def fill(self, pts, **kw):
        self.part(**kw).fills.append(np.asarray(pts, float))

    def dot(self, x, y, r, rx_ratio=1.0, rot=0.0, **kw):
        self.fill(arc(x, y, r * rx_ratio, r, 0, 2 * math.pi, 26, rot=rot), **kw)

    def transform(self, fn):
        for p in self.parts:
            p.paths = [(fn(a), c, q) for a, c, q in p.paths]
            p.fills = [fn(a) for a in p.fills]
        return self


# ----------------------------------------------------------------------------
# bespoke christmas-doodle shapes (centered in [-1, 1]^2, y down)
# ----------------------------------------------------------------------------

def sh_scribble_star(g: Geo, rng, rays=True, **_):
    """01-tree-star.png: multi-pass hand-scribbled dry-yellow 5-point star + little radial dashes."""
    order = [0, 2, 4, 1, 3, 0]
    base_a = -math.pi / 2
    for pass_i in range(3):
        pts = []
        scale = rng.uniform(0.84, 1.05) if pass_i > 0 else 1.0
        for idx in order:
            a = base_a + idx * 2 * math.pi / 5 + rng.normal(0, 0.05)
            r = scale * rng.uniform(0.92, 1.06)
            pts.append((r * math.cos(a) + rng.normal(0, 0.04),
                        r * math.sin(a) + rng.normal(0, 0.04)))
        g.path(pts, closed=False, color="yellow", brush="crayon", width=1.15 - 0.12 * pass_i)
    # outer perimeter pass for bold silhouette
    a10 = -math.pi / 2 + np.arange(10) * math.pi / 5
    r10 = np.tile([1.02, 0.44], 5) * rng.uniform(0.92, 1.06, 10)
    g.path(np.stack([np.cos(a10) * r10, np.sin(a10) * r10], 1), closed=True,
           color="yellow", brush="crayon", width=1.2)
    if rays:
        for deg in (-145, -35, 160, 20):
            rad = math.radians(deg)
            p0 = (1.22 * math.cos(rad), 1.22 * math.sin(rad))
            p1 = (1.48 * math.cos(rad), 1.48 * math.sin(rad))
            g.path([p0, p1], color="yellow", brush="crayon", width=0.65)


def sh_solid_star(g: Geo, rng, color="yellow", **_):
    """09-ribbon-tree.png: chunky filled dry-crayon yellow 5-point star."""
    a = -math.pi / 2 + np.arange(10) * math.pi / 5
    r = np.tile([1.0, 0.48], 5) * rng.uniform(0.92, 1.07, 10)
    pts = np.stack([np.cos(a) * r, np.sin(a) * r], 1)
    g.fill(catmull(pts, closed=True, n=6), color=color, brush="crayon")


def sh_confetti_dot(g: Geo, rng, **_):
    """01 / 03 / 04: organic hand-painted matte polka dot."""
    n = 12
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    rx = rng.uniform(0.92, 1.08)
    ry = rng.uniform(0.86, 1.04)
    r = rng.uniform(0.92, 1.04, n)
    pts = np.stack([np.cos(a) * r * rx, np.sin(a) * r * ry], 1)
    pts = rot2(pts, rng.uniform(-35, 35))
    g.fill(catmull(pts, closed=True, n=6), brush="marker")


def sh_sparkle4(g: Geo, rng, **_):
    """09 / 07: clean 4-point pop sparkle star."""
    pts = []
    for k in range(4):
        a = k * math.pi / 2 - math.pi / 2
        pts.append((math.cos(a) * rng.uniform(0.92, 1.06), math.sin(a) * rng.uniform(0.92, 1.06)))
        b = a + math.pi / 4
        pts.append((0.25 * math.cos(b), 0.25 * math.sin(b)))
    g.fill(catmull(pts, closed=True, n=6), brush="marker")


def sh_music_note(g: Geo, rng, **_):
    """02-red-window.png: chunky white chalk beamed eighth notes."""
    g.fill(arc(-0.52, 0.56, 0.28, 0.20, 0, 2 * math.pi, 26, rot=-0.35), brush="chalk")
    g.fill(arc(0.42, 0.42, 0.28, 0.20, 0, 2 * math.pi, 26, rot=-0.35), brush="chalk")
    g.path([(-0.28, 0.50), (-0.28, -0.68)], brush="chalk", width=1.6)
    g.path([(0.66, 0.36), (0.66, -0.82)], brush="chalk", width=1.6)
    g.fill([(-0.34, -0.74), (0.72, -0.92), (0.72, -0.58), (-0.34, -0.40)], brush="chalk")


def sh_snowflake_chalk(g: Geo, rng, **_):
    """02-red-window.png: crisp hand-drawn white 6-spoke chalk snowflake."""
    rot = rng.uniform(-0.2, 0.2)
    for k in range(6):
        a = k * math.pi / 3 - math.pi / 2 + rot
        d = np.array([math.cos(a), math.sin(a)])
        g.path([(0, 0), tuple(d * 0.96)], brush="chalk", width=1.05)
        base = d * 0.54
        for s in (1, -1):
            b = np.array([math.cos(a + s * 0.85), math.sin(a + s * 0.85)])
            g.path([tuple(base), tuple(base + b * 0.32)], brush="chalk", width=0.95)


def sh_asterisk_chalk(g: Geo, rng, **_):
    """Small 6-arm chalk snow asterisk."""
    rot = rng.uniform(0, math.pi / 3)
    for k in range(3):
        a = rot + k * math.pi / 3
        c, s = math.cos(a), math.sin(a)
        g.path([(-0.92 * c, -0.92 * s), (0.92 * c, 0.92 * s)], brush="chalk", width=1.15)


def sh_excl2(g: Geo, rng, **_):
    """05-felt-tree.png: playful pair of chunky white chalk exclamation marks !!"""
    for ox, oy, deg in ((-0.36, 0.04, -12), (0.34, -0.04, -6)):
        bar = np.array([(-0.14, -0.86), (0.14, -0.86), (0.10, 0.22), (-0.10, 0.22)])
        dot = arc(0, 0.62, 0.17, 0.17, 0, 2 * math.pi, 20)
        bar = rot2(bar, deg) + (ox, oy)
        dot = rot2(dot, deg) + (ox, oy)
        g.fill(bar, brush="chalk")
        g.fill(dot, brush="chalk")


def sh_cute_speech(g: Geo, rng, **_):
    """07-palm-gift.png top: playful cyan chalk speech bubble / smiley loop."""
    pts = [(-0.85, 0.15), (-0.45, -0.55), (0.28, -0.78), (0.82, -0.35),
           (0.84, 0.35), (0.30, 0.72), (-0.38, 0.62), (-0.82, 0.22)]
    g.path(catmull(pts, closed=True, n=10), color="cyan", brush="chalk", width=1.35)
    g.dot(0.18, -0.10, 0.08, color="cyan", brush="chalk")
    g.path(arc(0.15, 0.12, 0.28, 0.22, -0.3, 1.35, 16), color="cyan", brush="chalk", width=1.0)


def sh_pop_gift_green(g: Geo, rng, **_):
    """03-gift-spiral.png: isometric green gift box with yellow ribbon & red bow + holly."""
    # Left face (bright green), Right face (slightly deeper green), Top lid
    g.fill([(-0.82, -0.34), (0.04, -0.22), (0.04, 0.88), (-0.82, 0.76)], color="green", brush="flat", separate=True)
    g.fill([(0.04, -0.22), (0.82, -0.34), (0.82, 0.76), (0.04, 0.88)], color="green_dark", brush="flat", separate=True)
    # Lid rim slightly wider
    g.fill([(-0.88, -0.46), (0.04, -0.32), (0.04, -0.10), (-0.88, -0.24)], color="#22CD48", brush="flat", separate=True)
    g.fill([(0.04, -0.32), (0.88, -0.46), (0.88, -0.24), (0.04, -0.10)], color="#15A43A", brush="flat", separate=True)
    # Yellow vertical ribbons on both faces
    g.fill([(-0.50, -0.40), (-0.30, -0.37), (-0.30, 0.82), (-0.50, 0.79)], color="yellow", brush="flat", separate=True)
    g.fill([(0.34, -0.38), (0.52, -0.41), (0.52, 0.79), (0.34, 0.82)], color="#E8CF1E", brush="flat", separate=True)
    # Red festive bow on top
    left_loop = catmull([(0.0, -0.36), (-0.42, -0.82), (-0.54, -0.52), (-0.18, -0.34)], closed=True)
    right_loop = catmull([(0.0, -0.36), (0.44, -0.82), (0.54, -0.52), (0.18, -0.34)], closed=True)
    g.fill(left_loop, color="red", brush="flat", separate=True)
    g.fill(right_loop, color="red_dark", brush="flat", separate=True)
    g.dot(0.0, -0.42, 0.14, color="red_light", brush="flat", separate=True)
    # Tiny holly leaves accent behind bow
    g.fill([(-0.12, -0.52), (-0.34, -0.92), (-0.04, -0.78)], color="green", brush="flat", separate=True)
    g.fill([(0.12, -0.52), (0.34, -0.92), (0.04, -0.78)], color="green_light", brush="flat", separate=True)


def sh_pop_gift_red(g: Geo, rng, variant="stars", **_):
    """07-palm-gift.png: bold flat red isometric gift box with green ribbons/bow + stars or googly eyes."""
    # Two-tone red isometric box body
    g.fill([(-0.88, -0.34), (0.04, -0.52), (0.04, 0.86), (-0.82, 0.74)], color="red", brush="flat", separate=True)
    g.fill([(0.04, -0.52), (0.88, -0.28), (0.78, 0.76), (0.04, 0.86)], color="red_dark", brush="flat", separate=True)
    if variant == "stars":
        for sx, sy, sr in [(-0.56, -0.04, 0.12), (-0.20, 0.24, 0.13), (-0.60, 0.48, 0.11),
                           (0.32, -0.10, 0.12), (0.58, 0.34, 0.12), (0.24, 0.56, 0.10)]:
            a = -math.pi / 2 + np.arange(10) * math.pi / 5
            r = np.tile([sr, sr * 0.45], 5)
            g.fill(np.stack([sx + np.cos(a) * r, sy + np.sin(a) * r], 1), color="white", brush="flat")
    else:
        for dx, dy, dr in [(-0.58, -0.05, 0.14), (-0.18, 0.45, 0.14), (0.48, 0.02, 0.14), (0.28, 0.56, 0.13)]:
            g.dot(dx, dy, dr, color="#F24B3E", brush="flat")
    # Bright green ribbons crossing both faces
    g.fill([(-0.52, -0.42), (-0.30, -0.46), (-0.26, 0.80), (-0.48, 0.77)], color="green_dark", brush="flat", separate=True)
    g.fill([(0.34, -0.44), (0.54, -0.38), (0.48, 0.80), (0.28, 0.82)], color="green", brush="flat", separate=True)
    # Big playful green bow on top
    g.fill(catmull([(0.02, -0.48), (-0.54, -0.96), (-0.68, -0.60), (-0.26, -0.42)], closed=True),
           color="green_dark", brush="flat", separate=True)
    g.fill(catmull([(0.02, -0.48), (0.56, -0.96), (0.68, -0.58), (0.26, -0.42)], closed=True),
           color="green", brush="flat", separate=True)
    g.dot(0.02, -0.50, 0.16, color="green_light", brush="flat", separate=True)
    if variant == "eyes":
        # Cute googly chalk eyes right below the bow!
        g.dot(-0.18, -0.12, 0.17, color="white", brush="chalk", separate=True)
        g.dot(0.18, -0.10, 0.17, color="white", brush="chalk", separate=True)
        g.dot(-0.14, -0.14, 0.075, color="ink", brush="flat", separate=True)
        g.dot(0.22, -0.12, 0.075, color="ink", brush="flat", separate=True)


def sh_gingerbread(g: Geo, rng, **_):
    """08-santa-sack.png: adorable flat gingerbread man with green bowtie & icing trim."""
    # Head
    g.dot(0.0, -0.52, 0.36, rx_ratio=1.08, color="brown", brush="flat", separate=True)
    # Arms
    g.fill(catmull([(-0.84, -0.10), (-0.30, -0.22), (0.30, -0.22), (0.84, -0.10),
                    (0.76, 0.14), (0.32, 0.08), (-0.32, 0.08), (-0.76, 0.14)], closed=True),
           color="brown", brush="flat", separate=True)
    # Torso & Legs
    g.fill(catmull([(-0.34, -0.22), (0.34, -0.22), (0.40, 0.34), (0.52, 0.84), (0.22, 0.90),
                    (0.02, 0.46), (-0.02, 0.46), (-0.22, 0.90), (-0.52, 0.84), (-0.40, 0.34)], closed=True),
           color="brown", brush="flat", separate=True)
    # Icing bands on wrists & ankles
    for pts in [[(-0.74, -0.06), (-0.64, 0.10)], [(0.74, -0.06), (0.64, 0.10)],
                [(-0.46, 0.72), (-0.20, 0.78)], [(0.46, 0.72), (0.20, 0.78)]]:
        g.path(pts, color="cream", brush="chalk", width=1.15)
    # Face & rosy cheeks
    g.dot(-0.13, -0.56, 0.05, color="ink", brush="flat", separate=True)
    g.dot(0.13, -0.56, 0.05, color="ink", brush="flat", separate=True)
    g.dot(-0.24, -0.45, 0.065, color="red_light", brush="flat", separate=True)
    g.dot(0.24, -0.45, 0.065, color="red_light", brush="flat", separate=True)
    g.path(arc(0.0, -0.46, 0.13, 0.10, 0.2, math.pi - 0.2, 14), color="ink", brush="flat", width=0.8)
    # Green bowtie
    g.fill([(0.0, -0.14), (-0.22, -0.25), (-0.22, -0.03)], color="green", brush="flat", separate=True)
    g.fill([(0.0, -0.14), (0.22, -0.25), (0.22, -0.03)], color="green", brush="flat", separate=True)
    g.dot(0.0, -0.14, 0.06, color="green_dark", brush="flat", separate=True)
    # White icing buttons
    g.dot(0.0, 0.08, 0.065, color="cream", brush="flat", separate=True)
    g.dot(0.0, 0.28, 0.065, color="cream", brush="flat", separate=True)


def sh_snowman_pop(g: Geo, rng, **_):
    """08-santa-sack.png: cute snowman with striped green-yellow party hat & red scarf."""
    g.dot(0.0, 0.44, 0.50, rx_ratio=1.12, color="white", brush="flat", separate=True)
    g.dot(0.0, -0.16, 0.35, rx_ratio=1.08, color="white", brush="flat", separate=True)
    # Striped green cone hat
    g.fill([(-0.28, -0.42), (0.04, -0.96), (0.30, -0.38)], color="green", brush="flat", separate=True)
    g.path([(-0.18, -0.58), (0.20, -0.54)], color="yellow", brush="crayon", width=1.1)
    g.path([(-0.10, -0.74), (0.14, -0.72)], color="white", brush="crayon", width=0.9)
    g.dot(0.04, -0.96, 0.10, color="yellow", brush="flat", separate=True)
    # Red scarf
    g.fill([(-0.34, 0.04), (0.34, 0.04), (0.36, 0.20), (-0.36, 0.20)], color="red", brush="flat", separate=True)
    g.fill([(0.12, 0.14), (0.30, 0.14), (0.34, 0.44), (0.16, 0.44)], color="red_dark", brush="flat", separate=True)
    # Eyes, carrot nose, red buttons
    g.dot(-0.12, -0.22, 0.045, color="ink", brush="flat", separate=True)
    g.dot(0.12, -0.22, 0.045, color="ink", brush="flat", separate=True)
    g.fill([(0.0, -0.14), (0.22, -0.10), (0.0, -0.04)], color="orange", brush="flat", separate=True)
    g.dot(0.0, 0.38, 0.065, color="red", brush="flat", separate=True)
    g.dot(0.0, 0.60, 0.065, color="red", brush="flat", separate=True)


def sh_candy_cane_pop(g: Geo, rng, **_):
    """08-santa-sack.png: crisp red-and-white striped candy cane with tiny green ribbon."""
    hook = arc(-0.10, -0.44, 0.34, 0.34, math.pi, 2 * math.pi, 24)
    stem = np.array([(0.24, -0.44), (0.24, 0.84)])
    cane = np.vstack([hook, stem])
    g.path(cane, color="white", brush="flat", width=3.4)
    # Red stripes along the cane
    p = resample(cane, 0.10)
    for i in range(1, len(p) - 1, 2):
        g.path(p[i:min(len(p), i + 2)], color="red", brush="flat", width=3.2)
    # Tiny green ribbon on stem
    g.fill([(0.24, -0.10), (0.0, -0.22), (0.02, 0.02)], color="green", brush="flat", separate=True)
    g.fill([(0.24, -0.10), (0.48, -0.22), (0.46, 0.02)], color="green", brush="flat", separate=True)


def sh_gold_bell(g: Geo, rng, **_):
    """08-santa-sack.png: golden Christmas bell with bright red bow."""
    bell = catmull([(-0.62, 0.54), (-0.48, -0.26), (-0.18, -0.58), (0.18, -0.58),
                    (0.48, -0.26), (0.62, 0.54), (0.34, 0.68), (-0.34, 0.68)], closed=True)
    g.fill(bell, color="gold", brush="flat", separate=True)
    g.path([(-0.46, 0.44), (0.46, 0.44)], color="#C99A22", brush="flat", width=1.1)
    g.dot(0.0, 0.72, 0.15, color="#C99A22", brush="flat", separate=True)
    # Red bow at top
    g.fill(catmull([(0.0, -0.58), (-0.46, -0.92), (-0.54, -0.58), (-0.16, -0.50)], closed=True),
           color="red", brush="flat", separate=True)
    g.fill(catmull([(0.0, -0.58), (0.46, -0.92), (0.54, -0.58), (0.16, -0.50)], closed=True),
           color="red_light", brush="flat", separate=True)
    g.dot(0.0, -0.58, 0.12, color="red_dark", brush="flat", separate=True)


def sh_stocking_pop(g: Geo, rng, **_):
    """08-santa-sack.png: red polka-dot Christmas stocking with cream fluff cuff + candy cane + stars."""
    # Mini candy cane & yellow star peeking out top
    hook = arc(0.28, -0.68, 0.22, 0.22, math.pi, 2 * math.pi, 18)
    g.path(np.vstack([hook, [(0.50, -0.68), (0.42, -0.20)]]), color="white", brush="flat", width=2.2)
    g.path(hook[::2], color="red", brush="flat", width=2.1)
    a = -math.pi / 2 + np.arange(10) * math.pi / 5
    r = np.tile([0.26, 0.12], 5)
    g.fill(np.stack([-0.14 + np.cos(a) * r, -0.66 + np.sin(a) * r], 1), color="yellow", brush="flat", separate=True)
    # Red boot body
    boot = catmull([(-0.42, -0.34), (0.40, -0.34), (0.44, 0.34), (0.76, 0.52),
                    (0.74, 0.84), (0.28, 0.90), (-0.36, 0.84), (-0.44, 0.42)], closed=True)
    g.fill(boot, color="orange", brush="flat", separate=True)
    # Polka dots on boot
    for dx, dy in [(-0.18, 0.08), (0.16, 0.02), (-0.12, 0.44), (0.24, 0.46), (0.48, 0.68), (-0.20, 0.68)]:
        g.dot(dx, dy, 0.055, color="cream", brush="flat")
    # Fluffy cream cuff
    g.fill(catmull([(-0.54, -0.44), (0.50, -0.44), (0.54, -0.14), (-0.54, -0.14)], closed=True),
           color="cream", brush="fluffy", separate=True)


def sh_wreath_pop(g: Geo, rng, **_):
    """08-santa-sack.png: festive green holly wreath with berries, red bow & mini snowman center."""
    g.dot(0.0, 0.10, 0.74, color="green", brush="flat", separate=True)
    g.dot(0.0, 0.10, 0.38, color="white", brush="flat", separate=True)
    # Snowman face peeking inside wreath
    g.dot(-0.12, 0.04, 0.045, color="ink", brush="flat", separate=True)
    g.dot(0.12, 0.04, 0.045, color="ink", brush="flat", separate=True)
    g.fill([(0.0, 0.10), (0.18, 0.14), (0.0, 0.18)], color="orange", brush="flat", separate=True)
    # Yellow & red ornament dots on wreath ring
    for k in range(8):
        ang = k * math.pi / 4 + 0.2
        col = "yellow" if k % 2 == 0 else "red_light"
        g.dot(0.56 * math.cos(ang), 0.10 + 0.56 * math.sin(ang), 0.08, color=col, brush="flat")
    # Big red bow on top
    g.fill(catmull([(0.0, -0.62), (-0.42, -0.92), (-0.48, -0.54), (-0.14, -0.48)], closed=True),
           color="red", brush="flat", separate=True)
    g.fill(catmull([(0.0, -0.62), (0.42, -0.92), (0.48, -0.54), (0.14, -0.48)], closed=True),
           color="red_dark", brush="flat", separate=True)
    g.dot(0.0, -0.60, 0.12, color="red_light", brush="flat", separate=True)


def sh_bauble_pop(g: Geo, rng, **_):
    """08-santa-sack.png: striped red Christmas ornament ball with green top bow."""
    g.dot(0.0, 0.16, 0.68, color="red", brush="flat", separate=True)
    for y in (-0.14, 0.18, 0.48):
        hw = math.sqrt(max(0.05, 0.66 ** 2 - (y - 0.16) ** 2))
        pts = np.array([(-hw, y), (-hw * 0.35, y - 0.08), (hw * 0.35, y + 0.08), (hw, y)])
        g.path(catmull(pts, n=8), color="cream", brush="crayon", width=1.2)
    # Gold cap + green bow
    g.fill([(-0.18, -0.66), (0.18, -0.66), (0.18, -0.48), (-0.18, -0.48)], color="gold", brush="flat", separate=True)
    g.fill([(0.0, -0.64), (-0.34, -0.88), (-0.36, -0.58)], color="green", brush="flat", separate=True)
    g.fill([(0.0, -0.64), (0.34, -0.88), (0.36, -0.58)], color="green", brush="flat", separate=True)


def sh_santa_hat_pop(g: Geo, rng, flip=False, **_):
    """06 / santa_hat_pop: soft dry-crayon red Santa hat with woolly cream cuff & pom-pom."""
    s = -1.0 if flip else 1.0
    crown = catmull([(-0.74 * s, 0.42), (-0.36 * s, -0.44), (0.18 * s, -0.78),
                     (0.76 * s, -0.34), (0.56 * s, -0.02), (0.72 * s, 0.42)], closed=True)
    g.fill(crown, color="red", brush="crayon", separate=True)
    # Soft darker fold crease for hand-illustrated depth
    g.path(catmull([(-0.18 * s, 0.30), (0.12 * s, -0.20), (0.52 * s, -0.22)], n=10),
           color="red_dark", brush="crayon", width=0.8)
    # Woolly cream cuff
    cuff = catmull([(-0.84, 0.34), (0.0, 0.28), (0.84, 0.34),
                    (0.88, 0.64), (0.0, 0.60), (-0.88, 0.64)], closed=True)
    g.fill(cuff, color="cream", brush="fluffy", separate=True)
    # Fluffy pom-pom at drooping tip
    g.dot(0.78 * s, -0.18, 0.22, color="cream", brush="fluffy", separate=True)


def sh_crayon_bow(g: Geo, rng, **_):
    """ribbon_bow: hand-drawn dry-crayon festive bow with airy loops & trailing tails."""
    left_loop = catmull([(0.0, -0.04), (-0.52, -0.58), (-0.90, -0.24), (-0.72, 0.22), (-0.12, 0.04)], closed=True, n=12)
    right_loop = catmull([(0.0, -0.04), (0.52, -0.58), (0.90, -0.24), (0.72, 0.22), (0.12, 0.04)], closed=True, n=12)
    g.path(left_loop, brush="crayon", width=1.18)
    g.path(right_loop, brush="crayon", width=1.18)
    g.path(catmull([(-0.08, 0.06), (-0.34, 0.46), (-0.58, 0.88)], n=10), brush="crayon", width=1.12)
    g.path(catmull([(0.08, 0.06), (0.34, 0.48), (0.52, 0.90)], n=10), brush="crayon", width=1.12)
    g.dot(0.0, 0.0, 0.14, brush="crayon", separate=True)


def sh_holly_cluster(g: Geo, rng, **_):
    """holly_frame: pair of vivid green holly leaves + 3 red berries."""
    leaf1 = catmull([(0.0, 0.0), (-0.32, -0.46), (-0.82, -0.42), (-0.64, -0.06),
                     (-0.88, 0.24), (-0.34, 0.32)], closed=True)
    leaf2 = catmull([(0.0, 0.0), (0.36, -0.44), (0.86, -0.32), (0.64, 0.04),
                     (0.84, 0.38), (0.32, 0.34)], closed=True)
    g.fill(leaf1, color="green", brush="crayon", separate=True)
    g.fill(leaf2, color="green_dark", brush="crayon", separate=True)
    for bx, by in [(-0.14, 0.08), (0.14, 0.06), (0.0, -0.14)]:
        g.dot(bx, by, 0.15, color="red", brush="marker", separate=True)


SHAPES = {
    "scribble_star": sh_scribble_star,
    "solid_star": sh_solid_star,
    "confetti_dot": sh_confetti_dot,
    "sparkle4": sh_sparkle4,
    "music_note": sh_music_note,
    "snowflake_chalk": sh_snowflake_chalk,
    "asterisk_chalk": sh_asterisk_chalk,
    "excl2": sh_excl2,
    "cute_speech": sh_cute_speech,
    "pop_gift_green": sh_pop_gift_green,
    "pop_gift_red": sh_pop_gift_red,
    "gingerbread": sh_gingerbread,
    "snowman_pop": sh_snowman_pop,
    "crayon_bow": sh_crayon_bow,
    "candy_cane_pop": sh_candy_cane_pop,
    "gold_bell": sh_gold_bell,
    "stocking_pop": sh_stocking_pop,
    "wreath_pop": sh_wreath_pop,
    "bauble_pop": sh_bauble_pop,
    "santa_hat_pop": sh_santa_hat_pop,
    "holly_cluster": sh_holly_cluster,
}


def build_shape(kind: str, rng, **kw) -> Geo:
    if kind not in SHAPES:
        raise ValueError(f"unknown shape: {kind}")
    g = Geo()
    SHAPES[kind](g, rng, **kw)
    return g


# ----------------------------------------------------------------------------
# text mask (bold crayon/chalk lettering with optional slight arc / shear)
# ----------------------------------------------------------------------------

def text_mask(text: str, font_key: str, px: int, stroke_dilate: int = 0,
              letter_spacing: int = 0) -> tuple[np.ndarray, int, int]:
    if has_cjk(text) and font_key not in ("cn",):
        font_key = "cn"
    f = font(font_key, px)
    lines = text.split("\n")
    pad = max(12, int(px * 0.25))
    dummy = ImageDraw.Draw(Image.new("L", (4, 4), 0))
    line_boxes = []
    max_w, total_h = 0, 0
    for ln in lines:
        if letter_spacing and len(ln) > 1:
            w_ln = 0
            h_ln = px
            for ch in ln:
                bb = dummy.textbbox((0, 0), ch, font=f)
                w_ln += (bb[2] - bb[0]) + letter_spacing
                h_ln = max(h_ln, bb[3] - bb[1])
            w_ln -= letter_spacing
        else:
            bb = dummy.textbbox((0, 0), ln, font=f)
            w_ln = bb[2] - bb[0]
            h_ln = max(px, bb[3] - bb[1])
        line_boxes.append((ln, w_ln, h_ln))
        max_w = max(max_w, w_ln)
        total_h += int(h_ln * 1.15)
    W = int(max_w + 2 * pad)
    H = int(total_h + 2 * pad)
    im = Image.new("L", (max(4, W), max(4, H)), 0)
    dr = ImageDraw.Draw(im)
    y = pad
    for ln, w_ln, h_ln in line_boxes:
        x = (W - w_ln) // 2
        if letter_spacing and len(ln) > 1:
            cx = x
            for ch in ln:
                bb = dummy.textbbox((0, 0), ch, font=f)
                dr.text((cx - bb[0], y), ch, fill=255, font=f)
                cx += (bb[2] - bb[0]) + letter_spacing
        else:
            bb = dummy.textbbox((0, 0), ln, font=f)
            dr.text((x - bb[0], y - bb[1]), ln, fill=255, font=f)
        y += int(h_ln * 1.15)
    arr = np.asarray(im, np.float32) / 255.0
    if stroke_dilate > 0:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * stroke_dilate + 1, 2 * stroke_dilate + 1))
        arr = cv2.dilate(arr, k)
    ys, xs = np.where(arr > 0.05)
    if len(xs):
        x0, x1 = max(0, xs.min() - 4), min(W, xs.max() + 5)
        y0, y1 = max(0, ys.min() - 4), min(H, ys.max() + 5)
        arr = arr[y0:y1, x0:x1]
    return arr, arr.shape[1], arr.shape[0]


# ----------------------------------------------------------------------------
# brush textures (dry crayon, powdery chalk, organic marker, flat pop sticker)
# ----------------------------------------------------------------------------

def _grain(shape, rng, scale=1.0) -> np.ndarray:
    h, w = shape
    sh, sw = max(2, int(round(h / max(scale, 0.5)))), max(2, int(round(w / max(scale, 0.5))))
    n = rng.random((sh, sw)).astype(np.float32)
    return cv2.resize(n, (w, h), interpolation=cv2.INTER_LINEAR)


def _fur2x(core: np.ndarray, length: float, rng, per=3, val=(0.45, 1.0), spread=0.95, step=2):
    h, w = core.shape
    big = cv2.resize(core, (w * 2, h * 2), interpolation=cv2.INTER_LINEAR)
    binm = (big > 0.45).astype(np.uint8)
    out = np.zeros_like(binm)
    cnts, _ = cv2.findContours(binm, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    L2 = length * 2
    for c in cnts:
        pts = c[:, 0, :].astype(np.float32)
        n = len(pts)
        if n < 3:
            continue
        tan = np.roll(pts, -2, 0) - np.roll(pts, 2, 0)
        nang = np.arctan2(tan[:, 0], -tan[:, 1])
        sel = np.arange(0, n, step)
        pts, nang = pts[sel], nang[sel]
        m = len(pts)
        ang = nang[:, None] + rng.normal(0, spread, (m, per)) + np.where(rng.random((m, per)) < 0.5, 0, math.pi)
        L = L2 * rng.uniform(0.25, 1.0, (m, per)) ** 0.9
        v = (rng.uniform(*val, (m, per)) * 255).astype(int)
        ex = pts[:, None, 0] + np.cos(ang) * L
        ey = pts[:, None, 1] + np.sin(ang) * L
        for i in range(m):
            px_, py_ = int(pts[i, 0]), int(pts[i, 1])
            for k in range(per):
                cv2.line(out, (px_, py_), (int(ex[i, k]), int(ey[i, k])), int(v[i, k]), 1, cv2.LINE_AA)
    return cv2.resize(out.astype(np.float32) / 255.0, (w, h), interpolation=cv2.INTER_AREA) * 1.4


def stylize(core: np.ndarray, brush: str, t: float, rng):
    """Convert coverage mask [0,1] into textured dry-crayon / chalk / flat alpha. No fake neon glow."""
    core = np.clip(core, 0, 1).astype(np.float32)
    if brush == "crayon":
        # Rich dry oil-pastel / wax crayon: organic toothy edge + subtle dry paper texture
        g_fine = _grain(core.shape, rng, 0.85)
        g_coarse = _grain(core.shape, rng, 2.4)
        soft = cv2.GaussianBlur(core, (0, 0), max(0.75, t * 0.18))
        ragged = np.clip((soft - 0.43 + 0.42 * (g_coarse - 0.5)) * 2.7 + 0.5, 0, 1)
        tooth = np.clip(0.72 + 0.38 * (g_fine - 0.22), 0.58, 1.0)
        alpha = np.clip(ragged * tooth, 0, 1) * 0.94
        return alpha
    if brush == "chalk":
        # Powdery matte white/pastel dry chalk (02 notes/snowflake, 05 !!, 07 doodle)
        g_fine = _grain(core.shape, rng, 0.7)
        g_med = _grain(core.shape, rng, 1.8)
        soft = cv2.GaussianBlur(core, (0, 0), max(0.75, t * 0.20))
        ragged = np.clip((soft - 0.42 + 0.44 * (g_med - 0.5)) * 2.7 + 0.5, 0, 1)
        dust = np.clip(0.68 + 0.46 * (g_fine - 0.2), 0.52, 1.0)
        alpha = np.clip(ragged * dust, 0, 1) * 0.94
        return alpha
    if brush == "marker":
        # Matte gouache / dry-pastel dab (hand-dabbed confetti dots & sparkles, never sharp MS-Paint circles!)
        g_edge = _grain(core.shape, rng, 2.2)
        g_tex = _grain(core.shape, rng, 1.0)
        soft = cv2.GaussianBlur(core, (0, 0), max(0.75, t * 0.16))
        edge = np.clip((soft - 0.45 + 0.32 * (g_edge - 0.5)) * 3.0 + 0.5, 0, 1)
        tex = np.clip(0.84 + 0.22 * (g_tex - 0.35), 0.74, 1.0)
        return np.clip(edge * tex, 0, 1) * 0.95
    if brush == "flat":
        # Warm matte hand-cut illustrated sticker (gentle paper grain so it blends naturally onto film photos)
        g_edge = _grain(core.shape, rng, 1.8)
        g_tex = _grain(core.shape, rng, 1.1)
        soft = cv2.GaussianBlur(core, (0, 0), 0.55)
        edge = np.clip((soft - 0.47 + 0.18 * (g_edge - 0.5)) * 3.8 + 0.5, 0, 1)
        tex = np.clip(0.88 + 0.16 * (g_tex - 0.35), 0.80, 1.0)
        return np.clip(edge * tex, 0, 1) * 0.96
    if brush == "sketch":
        g = _grain(core.shape, rng, 0.9)
        return np.clip(core * (0.82 + 0.25 * g), 0, 1) * 0.94
    if brush == "fluffy":
        # Soft woolly cuff / pom-pom
        g = _grain(core.shape, rng, 1.0)
        soft = cv2.GaussianBlur(core, (0, 0), max(0.8, t * 0.25))
        body = np.clip((soft - 0.36 + 0.35 * (g - 0.5)) * 2.4 + 0.5, 0, 1)
        fur = np.clip(_fur2x(core, max(2.0, t * 0.9), rng, per=3, spread=1.0, val=(0.4, 0.95)), 0, 1)
        return np.clip(np.maximum(body, fur * 0.82), 0, 1) * 0.97
    raise ValueError(f"unknown brush: {brush}")


# ----------------------------------------------------------------------------
# optical fisheye / wide-angle warp + real RGBA felt window compositor
# ----------------------------------------------------------------------------

def warp_wide_angle(rgb: np.ndarray, cx: float, cy: float, k1: float = 0.42,
                    zoom: float = 1.22, tilt_y: float = 0.0,
                    valid_mask: np.ndarray | None = None,
                    face_deadzone: float = 0.28) -> np.ndarray:
    """Apply tasteful 12-15mm outer-barrel fisheye / top-down wide-angle perspective around (cx, cy).

    - Inside `r <= face_deadzone` (the central face/IP zone), radial distortion stays strictly
      flat (0% warp) so human faces, pet faces, and IP proportions NEVER bloat or distort!
    - Outside `face_deadzone`, smooth cubic barrel curvature bends surrounding floor/bench/wall
      lines outward while gentle top-down perspective guides the eye smoothly from crown downward.
    """
    H, W = rgb.shape[:2]
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    u = min(H, W)
    nx = (xs - cx * W) / (0.5 * u)
    ny = (ys - cy * H) / (0.5 * u)
    r = np.sqrt(nx * nx + ny * ny)
    # Face-protected outer barrel curve: 0% distortion inside face_deadzone, smooth bend outside!
    r_out = np.maximum(0.0, r - face_deadzone)
    r2_out = r_out * r_out
    radial = (1.0 + k1 * r2_out + 0.10 * k1 * r2_out * r2_out) / max(zoom, 0.5)
    sx = nx * radial
    sy = ny * radial
    if abs(tilt_y) > 1e-4:
        # Gentle top-down taper starting below the head center (ny > 0) so head stays undistorted
        ny_down = np.maximum(0.0, ny)
        persp_x = np.clip(1.0 + tilt_y * ny_down, 1.0, 1.42)
        persp_y = np.clip(1.0 + 0.28 * tilt_y * ny_down, 1.0, 1.22)
        sx = sx * persp_x
        sy = sy * persp_y
    map_x = (cx * W + sx * (0.5 * u)).astype(np.float32)
    map_y = (cy * H + sy * (0.5 * u)).astype(np.float32)
    # Guarantee no out-of-bounds replicate streaks inside the visible cutout hole only
    if valid_mask is not None and np.any(valid_mask):
        mx_v, my_v = map_x[valid_mask], map_y[valid_mask]
    else:
        mx_v, my_v = map_x, map_y
    over_bot = float((my_v.max() - cy * H) / max(1.0, (H - 1.0) - cy * H))
    over_top = float((cy * H - my_v.min()) / max(1.0, cy * H))
    over_r = float((mx_v.max() - cx * W) / max(1.0, (W - 1.0) - cx * W))
    over_l = float((cx * W - mx_v.min()) / max(1.0, cx * W))
    shrink = max(1.0, over_bot, over_top, over_r, over_l)
    if shrink > 1.001:
        map_x = (cx * W + (map_x - cx * W) / shrink).astype(np.float32)
        map_y = (cy * H + (map_y - cy * H) / shrink).astype(np.float32)
    out = cv2.remap(rgb, map_x, map_y, interpolation=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    # Subtle wide-angle optical vignette near rim for authentic lens depth
    vig = np.clip(1.0 - 0.10 * np.clip(r * r - 0.35, 0.0, 2.0), 0.82, 1.0)[..., None].astype(np.float32)
    return np.clip(out * vig, 0.0, 1.0)


def composite_felt_window(rgb: np.ndarray, felt_name: str,
                          target_cx: float = 0.50, target_cy: float = 0.44,
                          head_top: float | None = None,
                          hole_cx: float = 0.50, hole_cy: float = 0.50,
                          safe_head_y: float = 0.29,
                          k1: float = 0.42, zoom: float = 1.22,
                          tilt_y: float = 0.0,
                          apply_warp: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """Composite the bundled real RGBA felt cutout (`round-felt.png` or `tree-felt.png`) over
    the photo, automatically shifting the photo down/centered within the opaque felt border so
    the top ~1/3 felt NEVER clips the subject's head, hat, or raised hands.

    Returns (composited_rgb_float01, felt_alpha_float01).
    """
    felt_path = os.path.join(ASSET_DIR, felt_name)
    if not os.path.exists(felt_path):
        raise FileNotFoundError(f"missing felt asset: {felt_path}")

    H, W = rgb.shape[:2]
    # 1. Fit the real RGBA felt overlay cleanly to (W, H) first so we know exact opaque margins
    felt_im = Image.open(felt_path).convert("RGBA")
    felt_raw = np.asarray(felt_im, np.float32) / 255.0
    fh, fw = felt_raw.shape[:2]
    target_ar = W / float(H)
    felt_ar = fw / float(fh)
    if target_ar > felt_ar * 1.02:
        need_w = int(round(fh * target_ar))
        pad_l = (need_w - fw) // 2
        pad_r = need_w - fw - pad_l
        strip_l = felt_raw[:, :max(16, fw // 16), :]
        strip_r = felt_raw[:, -max(16, fw // 16):, :]
        # Mirror-flip strips so boundary pixels match felt_raw seamlessly with zero crease!
        left_fill = cv2.resize(strip_l[:, ::-1, :], (max(1, pad_l), fh), interpolation=cv2.INTER_LINEAR)
        right_fill = cv2.resize(strip_r[:, ::-1, :], (max(1, pad_r), fh), interpolation=cv2.INTER_LINEAR)
        felt_pad = np.concatenate([left_fill, felt_raw, right_fill], axis=1)
    elif target_ar < felt_ar * 0.98:
        need_h = int(round(fw / target_ar))
        pad_t = (need_h - fh) // 2
        pad_b = need_h - fh - pad_t
        top_solid = felt_raw[:max(20, fh // 10), :, :]
        bot_cand = felt_raw[-max(20, fh // 10):, :, :]
        if float(bot_cand[..., 3].min()) > 0.95:
            bot_solid = bot_cand
        else:
            # Color-match top felt texture to the bottom opaque felt shade so there is zero color seam
            bot_solid = top_solid.copy()
            opaq = bot_cand[..., 3] > 0.95
            if np.any(opaq):
                ratio = bot_cand[opaq, :3].mean(axis=0) / np.maximum(top_solid[..., :3].mean(axis=(0, 1)), 1e-4)
                bot_solid[..., :3] = np.clip(bot_solid[..., :3] * ratio[None, None, :], 0.0, 1.0)
        top_fill = cv2.resize(top_solid[::-1, :, :], (fw, max(1, pad_t)), interpolation=cv2.INTER_LINEAR)
        bot_fill = cv2.resize(bot_solid[::-1, :, :], (fw, max(1, pad_b)), interpolation=cv2.INTER_LINEAR)
        felt_pad = np.concatenate([top_fill, felt_raw, bot_fill], axis=0)
    else:
        felt_pad = felt_raw
    felt_arr = cv2.resize(felt_pad, (W, H), interpolation=cv2.INTER_AREA)
    felt_rgb = felt_arr[..., :3]
    felt_a = np.clip(felt_arr[..., 3], 0.0, 1.0)

    # Measure exact opaque felt border margins so any pan keeps image edges strictly behind felt
    ys_h, xs_h = np.where(felt_a < 0.85)
    min_hx = float(xs_h.min()) / W if len(xs_h) else 0.08
    max_hx = float(xs_h.max()) / W if len(xs_h) else 0.92
    min_hy = float(ys_h.min()) / H if len(ys_h) else 0.19
    max_hy = float(ys_h.max()) / H if len(ys_h) else 0.84

    # Compute desired shift: ensure head_top sits BELOW the top ~1/3 felt obstruction (safe_head_y)
    dx_n = float(np.clip(hole_cx - target_cx, -0.14, 0.14))
    if head_top is not None and head_top < safe_head_y:
        dy_n = safe_head_y - head_top
    else:
        dy_n = float(np.clip(hole_cy - target_cy, -0.10, 0.14))

    if apply_warp:
        safe_margin_x = max(0.0, min_hx - 0.01) + max(0.0, (zoom - 1.0) * 0.25)
        safe_margin_r = max(0.0, (1.0 - max_hx) - 0.01) + max(0.0, (zoom - 1.0) * 0.25)
        safe_margin_t = max(0.0, min_hy - 0.01) + max(0.0, (zoom - 1.0) * 0.25)
        safe_margin_b = max(0.0, (1.0 - max_hy) - 0.01) + max(0.0, (zoom - 1.0) * 0.15)
        dx_n = float(np.clip(dx_n, -safe_margin_r, safe_margin_x))
        dy_n = float(np.clip(dy_n, -safe_margin_b, safe_margin_t))

        M = np.array([[1.0, 0.0, dx_n * W], [0.0, 1.0, dy_n * H]], np.float32)
        shifted = cv2.warpAffine(rgb, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        warped = warp_wide_angle(shifted, hole_cx, hole_cy, k1=k1, zoom=zoom, tilt_y=tilt_y,
                                 valid_mask=(felt_a < 0.85))
    else:
        # no_warp mode (for Step W1 already-fisheye base):
        # Safely shift downward/centered strictly inside opaque felt margins so top 1/3 felt
        # NEVER slices off the head, hat, or raised hands (zero visible seam inside cutout!)
        safe_margin_l = max(0.0, min_hx - 0.008)
        safe_margin_r = max(0.0, (1.0 - max_hx) - 0.008)
        safe_margin_t = max(0.0, min_hy - 0.008)
        safe_margin_b = max(0.0, (1.0 - max_hy) - 0.008)
        dx_n = float(np.clip(dx_n, -safe_margin_r, safe_margin_l))
        dy_n = float(np.clip(dy_n, -safe_margin_b, safe_margin_t))
        if abs(dx_n) > 1e-3 or abs(dy_n) > 1e-3:
            M = np.array([[1.0, 0.0, dx_n * W], [0.0, 1.0, dy_n * H]], np.float32)
            warped = cv2.warpAffine(rgb.astype(np.float32), M, (W, H),
                                    flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        else:
            warped = rgb.astype(np.float32)

    # Subtle realistic inner-edge depth shadow cast by the felt thickness onto the warped photo
    inner_shadow = cv2.GaussianBlur(felt_a, (0, 0), max(5.0, min(H, W) * 0.018))
    shadow_k = np.clip(inner_shadow * (1.0 - felt_a) * 0.44, 0.0, 0.40)[..., None]
    out = warped * (1.0 - shadow_k)
    a3 = felt_a[..., None]
    out = out * (1.0 - a3) + felt_rgb * a3
    return np.clip(out, 0.0, 1.0).astype(np.float32), felt_a.astype(np.float32)


def estimate_existing_felt_mask(rgb: np.ndarray, kind: str) -> np.ndarray:
    """For Hybrid `--felt-mode accent_only`: estimate the existing red or green felt foreground
    mask on a photo already shot/generated through a real felt cutout, so chalk accents land
    strictly inside the open cutout hole."""
    H, W = rgb.shape[:2]
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    if kind == "red":
        felt = ((r - np.maximum(g, b)) > 0.24) & (r > 0.32)
    else:
        felt = ((g - np.maximum(r, b)) > 0.14) & (g > 0.24)
    # Keep only border-connected felt component (so a red sweater or green scarf inside the hole is NOT treated as felt!)
    u8 = felt.astype(np.uint8)
    num, labels = cv2.connectedComponents(u8)
    border_ids = set(np.unique(np.concatenate([labels[0, :], labels[-1, :], labels[:, 0], labels[:, -1]])))
    border_ids.discard(0)
    mask = np.isin(labels, list(border_ids)).astype(np.float32)
    mask = cv2.dilate(mask, np.ones((max(5, int(min(H, W) * 0.012)),) * 2, np.uint8))
    return cv2.GaussianBlur(mask, (0, 0), max(2.0, min(H, W) * 0.005))


# ----------------------------------------------------------------------------
# painter
# ----------------------------------------------------------------------------

class Painter:
    def __init__(self, rgb: np.ndarray):
        self.img = rgb.astype(np.float32)
        self.H, self.W = rgb.shape[:2]
        self.u = min(self.H, self.W)

    def composite(self, alpha: np.ndarray, color, x0: int, y0: int):
        h, w = alpha.shape
        ax0, ay0 = max(0, -x0), max(0, -y0)
        bx0, by0 = max(0, x0), max(0, y0)
        bx1, by1 = min(self.W, x0 + w), min(self.H, y0 + h)
        if bx1 <= bx0 or by1 <= by0:
            return
        a = np.clip(alpha[ay0:ay0 + by1 - by0, ax0:ax0 + bx1 - bx0], 0, 1)[..., None]
        dst = self.img[by0:by1, bx0:bx1]
        col = np.asarray(color, np.float32)[None, None]
        dst[:] = dst * (1.0 - a) + col * a

    def draw_geo(self, geo: Geo, colors: dict, brush: str, t: float, rng, size_px: float,
                 wob: float = 1.0, opacity: float = 1.0, occlude: np.ndarray | None = None):
        allpts = []
        for p in geo.parts:
            allpts += [a for a, _, _ in p.paths] + list(p.fills)
            for m, mx, my in p.masks:
                allpts.append(np.array([[mx, my], [mx + m.shape[1], my + m.shape[0]]], float))
        if not allpts:
            return
        P = np.vstack(allpts)
        pad = int(t * 5 + 14)
        x0, y0 = np.floor(P.min(0)).astype(int) - pad
        x1, y1 = np.ceil(P.max(0)).astype(int) + pad
        x0, y0 = max(x0, -pad), max(y0, -pad)
        x1, y1 = min(x1, self.W + pad), min(y1, self.H + pad)
        if x1 <= x0 or y1 <= y0:
            return
        w, h = int(x1 - x0), int(y1 - y0)
        ss = 2
        for p in geo.parts:
            b = p.brush or brush
            tt = t * p.width * (BRUSH_W[b] / BRUSH_W[brush] if p.brush else 1.0)
            core_ss = np.zeros((h * ss, w * ss), np.uint8)
            passes = 2 if b == "sketch" else 1
            for pts, closed, poly in p.paths:
                for _ in range(passes):
                    q = pts.copy()
                    if closed:
                        q = np.vstack([q, q[:1]])
                    amp = min(max(0.5, size_px * 0.012), 3.0 + tt * 0.45) * wob
                    L = np.sqrt((np.diff(q, axis=0) ** 2).sum(1)).sum()
                    q2 = wobble(q, amp, rng, corr_px=max(10.0, min(32.0, L / 5)))
                    self._stroke(core_ss, (q2 - (x0, y0)) * ss, tt * ss,
                                 taper=(b == "crayon" and not closed and len(q2) > 6))
            for f in p.fills:
                f_wob = 0.25 if b == "flat" else 0.75
                q = wobble(np.vstack([f, f[:1]]), max(0.25, size_px * 0.005) * wob * f_wob, rng, corr_px=22)
                cv2.fillPoly(core_ss, [np.round((q - (x0, y0)) * ss * 16).astype(np.int32)], 255,
                             cv2.LINE_AA, shift=4)
            core = cv2.resize(core_ss, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
            for m, mx, my in p.masks:
                ox, oy = int(mx - x0), int(my - y0)
                a0, b0 = max(0, ox), max(0, oy)
                a1, b1 = min(w, ox + m.shape[1]), min(h, oy + m.shape[0])
                if a1 > a0 and b1 > b0:
                    core[b0:b1, a0:a1] = np.maximum(core[b0:b1, a0:a1], m[b0 - oy:b1 - oy, a0 - ox:a1 - ox])
            if core.max() <= 0:
                continue
            alpha = stylize(core, b, tt, rng)
            if occlude is not None:
                oy0, ox0 = max(0, y0), max(0, x0)
                oy1, ox1 = min(self.H, y0 + h), min(self.W, x0 + w)
                if oy1 > oy0 and ox1 > ox0:
                    occ = np.zeros_like(alpha)
                    occ[oy0 - y0:oy1 - y0, ox0 - x0:ox1 - x0] = occlude[oy0:oy1, ox0:ox1]
                    alpha = alpha * (1.0 - occ)
            col = hex2rgb(p.color) if p.color else colors.get(p.role, colors["main"])
            self.composite(alpha * opacity, col, int(x0), int(y0))

    @staticmethod
    def _stroke(canvas, pts, t, taper=False):
        n = len(pts)
        if n < 2:
            if n == 1:
                cv2.circle(canvas, tuple(np.round(pts[0] * 16).astype(int)), int(max(1, t / 2) * 16), 255,
                           -1, cv2.LINE_AA, shift=4)
            return
        if not taper:
            th = max(1, int(round(t)))
            cv2.polylines(canvas, [np.round(pts * 16).astype(np.int32)], False, 255, th, cv2.LINE_AA, shift=4)
            return
        seg = np.sqrt((np.diff(pts, axis=0) ** 2).sum(1))
        s = np.concatenate([[0], np.cumsum(seg)])
        L = s[-1]
        tl = min(L * 0.25, t * 4.5)
        for i in range(n - 1):
            d = min(s[i], L - s[i])
            k = 1.0 if tl <= 0 else min(1.0, 0.45 + 0.55 * (d / tl) ** 0.6)
            th = max(1, int(round(t * k)))
            p0 = tuple(np.round(pts[i] * 16).astype(int))
            p1 = tuple(np.round(pts[i + 1] * 16).astype(int))
            cv2.line(canvas, p0, p1, 255, th, cv2.LINE_AA, shift=4)
