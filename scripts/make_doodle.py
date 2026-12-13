#!/usr/bin/env python3
"""make_doodle.py - Deterministic vivid dry-crayon, flat pop-sticker, and real felt-window
renderer for christmas-doodle.

Supports all 9 iconic reference looks + 3 cohesive bonus looks (12 total):
  01  tree_star     Scribbled yellow star above head, green crayon pine boughs behind body,
                    thin red 3D looping garland, yellow dots + near/far matte confetti
  02  red_window    Real 14mm optical fisheye warp + bundled RGBA assets/round-felt.png +
                    white dry-chalk music notes / snowflakes inside open hole area
  03  gift_spiral   Flat isometric green gift box + 3D dry-green crayon wrap around actual
                    body silhouette + large colorful matte confetti dots
  04  confetti      Depth-layered vivid red/green/yellow/white/blue matte crayon polka dots
                    (huge edge-cropped foreground, medium mid, small dots occluded behind subject)
  05  felt_tree     Real 16mm wide-angle perspective warp + bundled RGBA assets/tree-felt.png +
                    playful white chalk '!!' exclamation marks beside the head
  06  lettering     Bold red dry-crayon 'MERRY' / 'CHRISTMAS' across upper wall/sky/floor,
                    green side dashes, mini Santa hat perched on 'I', head overlaps lower letters
  07  palm_gift     Bold flat isometric red gift box (stars or cute googly-eyes variant) at
                    hand/side anchor + cyan chalk speech doodle or yellow sparkles
  08  santa_sack    Sweeping red dry-crayon Santa sack ballooning from hand/shoulder into wide
                    open side, packed with near-to-far flat Christmas toys + light falling snow
  09  ribbon_tree   Conical dry-green crayon spiral hugging the body contour (3D front/back),
                    chunky yellow crayon star above head + colorful 4-point pop sparkles
  10  holly_frame   Vivid dry-crayon holly leaf & red berry corner clusters + clean English header
  11  santa_hat_pop Dry-red Santa hat with fluffy white trim fitted to head + yellow sparkles
  12  snow_doodle   Crisp white chalk snowflakes, 4-point sparkles, tiny red/green berries & caption
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import doodlekit as dk
import segment as seg

YUNET = os.path.join(HERE, "face_detection_yunet_2023mar.onnx")

ALL_LOOKS = (
    "tree_star", "red_window", "gift_spiral", "confetti", "felt_tree",
    "lettering", "palm_gift", "santa_sack", "ribbon_tree",
    "holly_frame", "santa_hat_pop", "snow_doodle", "fairy_garland", "ribbon_bow",
)


# ----------------------------------------------------------------------------
# Image I/O & coordinate grid
# ----------------------------------------------------------------------------

def load_rgb(path: str) -> np.ndarray:
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    return np.asarray(im, np.float32) / 255.0


def save_rgb(path: str, rgb: np.ndarray):
    arr = (np.clip(rgb, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    im = Image.fromarray(arr)
    ext = os.path.splitext(path)[1].lower()
    if ext in (".jpg", ".jpeg"):
        im.save(path, quality=94, subsampling=0)
    else:
        im.save(path)


def save_grid(rgb: np.ndarray, out_path: str):
    H, W = rgb.shape[:2]
    im = Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8))
    dr = ImageDraw.Draw(im)
    f = dk.font("coming", max(14, int(min(H, W) * 0.022)))
    for i in range(1, 10):
        x = int(W * i / 10)
        y = int(H * i / 10)
        dr.line([(x, 0), (x, H)], fill=(255, 255, 0), width=max(1, W // 600))
        dr.line([(0, y), (W, y)], fill=(255, 255, 0), width=max(1, H // 600))
        dr.text((x + 4, 6), f"0.{i}", fill=(255, 255, 0), font=f)
        dr.text((6, y + 4), f"0.{i}", fill=(255, 255, 0), font=f)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    im.save(out_path)


# ----------------------------------------------------------------------------
# Photo analysis: faces, saliency / foreground mask, open spaces
# ----------------------------------------------------------------------------

def detect_faces(rgb: np.ndarray, sal: np.ndarray | None = None) -> list[list[float]]:
    """Return normalised [x0, y0, x1, y1] face boxes sorted by foreground relevance & size."""
    H, W = rgb.shape[:2]
    if not os.path.exists(YUNET):
        return []
    scale = min(1.0, 640.0 / max(H, W))
    sw, sh = max(32, int(W * scale)), max(32, int(H * scale))
    bgr = cv2.cvtColor((cv2.resize(rgb, (sw, sh)) * 255).astype(np.uint8), cv2.COLOR_RGB2BGR)
    try:
        det = cv2.FaceDetectorYN.create(YUNET, "", (sw, sh), 0.78, 0.3, 20)
        _, faces = det.detect(bgr)
    except Exception:
        return []
    if faces is None:
        return []
    scored = []
    for f in faces:
        x, y, w, h = f[:4]
        conf = float(f[14]) if len(f) > 14 else 0.85
        x0 = max(0.0, x / sw)
        y0 = max(0.0, y / sh)
        x1 = min(1.0, (x + w) / sw)
        y1 = min(1.0, (y + h) / sh)
        area = (x1 - x0) * (y1 - y0)
        if area <= 0.0012:
            continue
        # Reject background wall/lamp false positives when saliency is available
        fg = 1.0
        if sal is not None:
            patch = sal[int(y0 * H):max(int(y0 * H) + 1, int(y1 * H)),
                        int(x0 * W):max(int(x0 * W) + 1, int(x1 * W))]
            fg = float(patch.mean()) if patch.size else 0.5
            if fg < 0.08 and conf < 0.90:
                continue
        scored.append((conf * (0.25 + fg) * math.sqrt(area), [x0, y0, x1, y1]))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [b for _, b in scored]


def estimate_subject_boxes(rgb: np.ndarray, faces: list[list[float]],
                           sal: np.ndarray | None = None) -> list[list[float]]:
    """Estimate normalised subject bounding boxes, anchored to detected faces when present
    so foreground architecture/furniture never steals the primary subject box."""
    H, W = rgb.shape[:2]
    if sal is None:
        rgb_u8 = (np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8) if rgb.dtype != np.uint8 else rgb
        sal = seg._u2net(rgb_u8, (0, 0, W, H))
    if faces:
        boxes = []
        for fx0, fy0, fx1, fy1 in faces[:3]:
            fw, fh = fx1 - fx0, fy1 - fy0
            fcx = 0.5 * (fx0 + fx1)
            # Small face in frame (<= 13% height) => standing full-body / 3/4 shot; include full legs!
            leg_mult = 7.4 if fh <= 0.135 else 4.8
            col_x0 = max(0.01, fcx - fw * 2.5)
            col_x1 = min(0.99, fcx + fw * 2.5)
            col_y0 = max(0.01, fy0 - fh * 0.65)
            col_y1 = min(0.98, fy1 + fh * leg_mult)
            bx0, by0, bx1, by1 = col_x0, col_y0, col_x1, col_y1
            if sal is not None:
                sub = sal[int(col_y0 * H):int(col_y1 * H), int(col_x0 * W):int(col_x1 * W)]
                ys, xs = np.where(sub > 0.25)
                if len(xs) > 40:
                    sx0 = col_x0 + float(np.percentile(xs, 2)) / W
                    sx1 = col_x0 + float(np.percentile(xs, 98)) / W
                    sy0 = col_y0 + float(np.percentile(ys, 1)) / H
                    sy1 = col_y0 + float(np.percentile(ys, 99)) / H
                    bx0 = min(fx0 - fw * 0.75, sx0)
                    bx1 = max(fx1 + fw * 0.75, sx1)
                    by0 = min(fy0 - fh * 0.45, sy0)
                    # Keep full standing body height (never chop shadowed jeans/legs short)
                    min_stand_y1 = min(0.95, fy1 + fh * (6.2 if fh <= 0.135 else 3.2))
                    by1 = max(sy1, min_stand_y1)
            boxes.append([max(0.01, bx0), max(0.01, by0), min(0.99, bx1), min(0.99, by1)])
        return boxes
    if sal is not None:
        binm = (sal > 0.42).astype(np.uint8)
        num, _, stats, _ = cv2.connectedComponentsWithStats(binm)
        boxes = []
        for i in range(1, num):
            area = stats[i, cv2.CC_STAT_AREA]
            if area < 0.015 * H * W:
                continue
            x0 = stats[i, cv2.CC_STAT_LEFT] / W
            y0 = stats[i, cv2.CC_STAT_TOP] / H
            x1 = (stats[i, cv2.CC_STAT_LEFT] + stats[i, cv2.CC_STAT_WIDTH]) / W
            y1 = (stats[i, cv2.CC_STAT_TOP] + stats[i, cv2.CC_STAT_HEIGHT]) / H
            boxes.append([x0, y0, x1, y1])
        if boxes:
            boxes.sort(key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), reverse=True)
            return boxes[:3]
    return [[0.20, 0.15, 0.80, 0.92]]


class PhotoContext:
    def __init__(self, rgb: np.ndarray, anchor=None, side="auto", variant=None,
                 text=None, font_key=None, felt_mode="composite"):
        self.rgb = rgb
        self.H, self.W = rgb.shape[:2]
        self.u = min(self.H, self.W)
        rgb_u8 = (np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8)
        sal = seg._u2net(rgb_u8, (0, 0, self.W, self.H))
        self.faces = detect_faces(rgb, sal=sal)
        self.subjects = estimate_subject_boxes(rgb, self.faces, sal=sal)
        self.mask = seg.subject_mask(rgb_u8, self.subjects, grow=0.05)
        self.primary = self.subjects[0]
        self.anchor = anchor
        self.side = side
        self.variant = variant
        self.text = text
        self.font_key = font_key
        self.felt_mode = felt_mode
        self.claimed: list[tuple[float, float, float, float]] = []

        # Busyness map (edges) for open-space placement
        gray = cv2.cvtColor((rgb * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        mag = np.sqrt(gx * gx + gy * gy) / 255.0
        self.busy = cv2.GaussianBlur(mag, (0, 0), max(6, int(self.u * 0.025)))

        # Compute body axis & torso proportions
        self._analyze_geometry()

    def _analyze_geometry(self):
        sx0, sy0, sx1, sy1 = self.primary
        self.subj_cx = 0.5 * (sx0 + sx1)
        self.subj_w = sx1 - sx0
        self.subj_h = sy1 - sy0
        if self.faces:
            fx0, fy0, fx1, fy1 = self.faces[0]
            self.face = [fx0, fy0, fx1, fy1]
            self.face_cx = 0.5 * (fx0 + fx1)
            self.face_cy = 0.5 * (fy0 + fy1)
            self.face_w = fx1 - fx0
            self.face_h = fy1 - fy0
            self.head_top = max(0.01, min(sy0, fy0 - 0.42 * self.face_h))
            # Body ratio: how many face heights tall is the segmented subject?
            self.body_heads = (sy1 - self.head_top) / max(self.face_h, 0.04)
        else:
            self.face = None
            self.face_cx = self.subj_cx
            self.face_cy = sy0 + 0.22 * self.subj_h
            self.face_w = self.subj_w * 0.30
            self.face_h = self.subj_h * 0.22
            self.head_top = sy0
            self.body_heads = 3.5

        # Estimate open space on left, right, top
        self.open_left = sx0
        self.open_right = 1.0 - sx1
        self.open_top = self.head_top
        self.best_side = "right" if self.open_right >= self.open_left else "left"
        if self.side in ("left", "right"):
            self.best_side = self.side

        # Is solo full-body or 3/4 standing?
        # Filter tiny background/poster faces (< 35% of largest face area) when counting primary subjects
        main_faces = [f for f in self.faces
                      if (f[2] - f[0]) * (f[3] - f[1]) >= 0.35 * (self.face_w * self.face_h)] if self.face else []
        self.is_solo = len(main_faces) <= 1
        self.is_full_body = self.is_solo and self.face is not None and self.body_heads >= 4.0 and self.subj_h >= 0.48

    def mask_band(self, y_norm: float, band_h: float = 0.045) -> tuple[float, float] | None:
        """Measure actual segmented foreground center-x and half-width at normalised y."""
        y0 = max(0, int((y_norm - band_h * 0.5) * self.H))
        y1 = min(self.H, int((y_norm + band_h * 0.5) * self.H))
        if y1 <= y0:
            return None
        row = self.mask[y0:y1, :]
        xs = np.where(row.max(axis=0) > 0.38)[0]
        if len(xs) < max(6, int(self.W * 0.025)):
            return None
        x_lo = float(np.percentile(xs, 4)) / self.W
        x_hi = float(np.percentile(xs, 96)) / self.W
        return 0.5 * (x_lo + x_hi), max(0.03, 0.5 * (x_hi - x_lo))

    def mask_centroid_at(self, y_norm: float) -> float:
        b = self.mask_band(y_norm)
        return b[0] if b is not None else self.subj_cx

    def find_open_spot(self, w_norm: float, h_norm: float,
                       y_range=(0.06, 0.92), x_range=(0.06, 0.94),
                       prefer_side: str | None = None,
                       w_subj: float = 12.0, w_face: float = 40.0,
                       w_busy: float = 1.4) -> tuple[float, float]:
        """Grid search for the cleanest open center (cx, cy) avoiding faces, subject & clutter."""
        hw, hh = 0.5 * w_norm, 0.5 * h_norm
        xs = np.linspace(max(hw + 0.03, x_range[0]), min(1.0 - hw - 0.03, x_range[1]), 17)
        ys = np.linspace(max(hh + 0.03, y_range[0]), min(1.0 - hh - 0.03, y_range[1]), 17)
        best_cost, best_pt = 1e9, (0.5 * (x_range[0] + x_range[1]), 0.5 * (y_range[0] + y_range[1]))

        for cy in ys:
            py0, py1 = max(0, int((cy - hh) * self.H)), min(self.H, int((cy + hh) * self.H))
            if py1 <= py0:
                continue
            for cx in xs:
                px0, px1 = max(0, int((cx - hw) * self.W)), min(self.W, int((cx + hw) * self.W))
                if px1 <= px0:
                    continue
                subj_pen = float(self.mask[py0:py1, px0:px1].mean()) * w_subj
                busy_pen = float(self.busy[py0:py1, px0:px1].mean()) * w_busy
                face_pen = 0.0
                for fx0, fy0, fx1, fy1 in self.faces:
                    ix = max(0.0, min(cx + hw, fx1 + 0.055) - max(cx - hw, fx0 - 0.055))
                    iy = max(0.0, min(cy + hh, fy1 + 0.055) - max(cy - hh, fy0 - 0.095))
                    if ix > 0.0 and iy > 0.0:
                        face_pen += 220.0 + (ix * iy) / max(w_norm * h_norm, 1e-4) * max(w_face, 400.0)
                claim_pen = 0.0
                for rx0, ry0, rx1, ry1 in self.claimed:
                    ix = max(0.0, min(cx + hw, rx1) - max(cx - hw, rx0))
                    iy = max(0.0, min(cy + hh, ry1) - max(cy - hh, ry0))
                    claim_pen += (ix * iy) / max(w_norm * h_norm, 1e-4) * 140.0
                side_pen = 0.0
                if prefer_side == "left":
                    side_pen = cx * 0.6
                elif prefer_side == "right":
                    side_pen = (1.0 - cx) * 0.6
                cost = subj_pen + busy_pen + face_pen + claim_pen + side_pen
                if cost < best_cost:
                    best_cost, best_pt = cost, (float(cx), float(cy))
        self.claimed.append((best_pt[0] - hw, best_pt[1] - hh, best_pt[0] + hw, best_pt[1] + hh))
        return best_pt

    def find_text_spot(self, text: str, font_key: str, px: int,
                       y_range=(0.08, 0.90), x_range=(0.06, 0.94),
                       w_subj: float = 24.0) -> tuple[float, float]:
        """Measure exact rendered text box before searching so letters NEVER touch a face."""
        _, tw, th = dk.text_mask(text, font_key, px, stroke_dilate=1)
        w_n = min(0.84, tw / float(self.W) + 0.06)
        h_n = min(0.32, th / float(self.H) + 0.04)
        return self.find_open_spot(w_n, h_n, y_range=y_range, x_range=x_range, w_subj=w_subj)

    def lum_at(self, cx: float, cy: float, r: float = 0.04) -> float:
        x0, x1 = max(0, int((cx - r) * self.W)), min(self.W, int((cx + r) * self.W))
        y0, y1 = max(0, int((cy - r) * self.H)), min(self.H, int((cy + r) * self.H))
        if x1 <= x0 or y1 <= y0:
            return 0.5
        patch = self.rgb[y0:y1, x0:x1]
        return float((patch * np.array([0.299, 0.587, 0.114])).sum(2).mean())


# ----------------------------------------------------------------------------
# Helper drawing primitives
# ----------------------------------------------------------------------------

def draw_shape_at(p: dk.Painter, kind: str, cx_n: float, cy_n: float, radius_n: float,
                  rng, brush="flat", color="red", rot_deg: float = 0.0,
                  occlude: np.ndarray | None = None, opacity: float = 1.0, **kw):
    g = dk.build_shape(kind, rng, **kw)
    r_px = radius_n * p.u
    cx_px, cy_px = cx_n * p.W, cy_n * p.H

    def xf(pts):
        q = dk.rot2(pts, rot_deg) if rot_deg else pts
        return q * r_px + np.array([cx_px, cy_px])

    g.transform(xf)
    t = dk.BRUSH_W[brush] * p.u
    p.draw_geo(g, {"main": dk.hex2rgb(color)}, brush, t, rng, size_px=r_px * 2,
               opacity=opacity, occlude=occlude)


def draw_3d_ring(p: dk.Painter, cx: float, cy: float, rx: float, ry: float, rot_rad: float,
                 color: str, brush: str, width_mult: float, mask: np.ndarray, rng):
    """Draw an elliptical ring passing BEHIND the subject on the upper/back arc
    and IN FRONT of the subject on the lower/front arc (exact 3D wrap)."""
    t = dk.BRUSH_W[brush] * p.u * width_mult
    # Back arc (angles pi .. 2*pi => upper half of tilted ellipse, occluded by person)
    back_pts = dk.arc(cx * p.W, cy * p.H, rx * p.W, ry * p.H,
                      math.pi - 0.10, 2 * math.pi + 0.10, n=72, rot=rot_rad)
    g_back = dk.Geo()
    g_back.path(back_pts, color=color, brush=brush, width=1.0)
    p.draw_geo(g_back, {"main": dk.hex2rgb(color)}, brush, t, rng, size_px=rx * p.W * 2,
               wob=0.85, occlude=mask)

    # Front arc (angles 0 .. pi => lower half crossing cleanly in front of clothes)
    front_pts = dk.arc(cx * p.W, cy * p.H, rx * p.W, ry * p.H,
                       -0.08, math.pi + 0.08, n=72, rot=rot_rad)
    g_front = dk.Geo()
    g_front.path(front_pts, color=color, brush=brush, width=1.05)
    p.draw_geo(g_front, {"main": dk.hex2rgb(color)}, brush, t, rng, size_px=rx * p.W * 2,
               wob=0.85, occlude=None)


def draw_text_crayon(p: dk.Painter, text: str, cx_n: float, cy_n: float,
                     font_key: str, px: int, color: str, brush: str,
                     rng, rot_deg: float = 0.0, dilate: int = 1,
                     occlude: np.ndarray | None = None, letter_spacing: int = 0):
    arr, tw, th = dk.text_mask(text, font_key, px, stroke_dilate=dilate, letter_spacing=letter_spacing)
    if abs(rot_deg) > 0.2:
        M = cv2.getRotationMatrix2D((tw / 2.0, th / 2.0), -rot_deg, 1.0)
        cos, sin = abs(M[0, 0]), abs(M[0, 1])
        nw, nh = int(th * sin + tw * cos), int(th * cos + tw * sin)
        M[0, 2] += nw / 2.0 - tw / 2.0
        M[1, 2] += nh / 2.0 - th / 2.0
        arr = cv2.warpAffine(arr, M, (nw, nh), flags=cv2.INTER_LINEAR)
        tw, th = nw, nh
    x0 = int(round(cx_n * p.W - tw / 2.0))
    y0 = int(round(cy_n * p.H - th / 2.0))
    g = dk.Geo()
    part = g.part(color=color, brush=brush)
    part.masks.append((arr, x0, y0))
    t = dk.BRUSH_W[brush] * p.u
    p.draw_geo(g, {"main": dk.hex2rgb(color)}, brush, t, rng, size_px=max(tw, th), occlude=occlude)
    return x0, y0, tw, th


def scatter_pop_confetti(p: dk.Painter, c: PhotoContext, rng, count_fg: int = 6,
                         count_mid: int = 6, count_bg: int = 5,
                         avoid_rect=None):
    """Scatter 3-tier vivid matte crayon polka dots (red/green/yellow/white/blue)."""
    colors = ["red", "green", "yellow", "white", "blue"]

    def too_close_to_face(cx, cy, r):
        for fx0, fy0, fx1, fy1 in c.faces:
            pad = max(0.055, r * 1.45)
            if fx0 - pad <= cx <= fx1 + pad and fy0 - pad <= cy <= fy1 + pad:
                return True
        if avoid_rect is not None:
            ax0, ay0, ax1, ay1 = avoid_rect
            if ax0 - r <= cx <= ax1 + r and ay0 - r <= cy <= ay1 + r:
                return True
        return False

    placed: list[tuple[float, float, float]] = []

    def try_place(r_min, r_max, edge_bias: bool, behind_subj: bool, col: str):
        for _ in range(50):
            r = float(rng.uniform(r_min, r_max))
            if edge_bias:
                side = int(rng.integers(0, 4))
                if side == 0:
                    cx, cy = float(rng.uniform(-0.01, 0.18)), float(rng.uniform(0.04, 0.96))
                elif side == 1:
                    cx, cy = float(rng.uniform(0.82, 1.01)), float(rng.uniform(0.04, 0.96))
                elif side == 2:
                    cx, cy = float(rng.uniform(0.06, 0.94)), float(rng.uniform(-0.01, 0.16))
                else:
                    cx, cy = float(rng.uniform(0.06, 0.94)), float(rng.uniform(0.84, 1.01))
            else:
                cx, cy = float(rng.uniform(0.05, 0.95)), float(rng.uniform(0.05, 0.95))
            if too_close_to_face(cx, cy, r):
                continue
            if any(math.hypot(cx - px, cy - py) < (r + pr) * 2.1 for px, py, pr in placed):
                continue
            # Mid/fg dots shouldn't sit right on the center of the torso
            if not behind_subj:
                ix = int(np.clip(cx * c.W, 0, c.W - 1))
                iy = int(np.clip(cy * c.H, 0, c.H - 1))
                if c.mask[iy, ix] > 0.45:
                    continue
            placed.append((cx, cy, r))
            draw_shape_at(p, "confetti_dot", cx, cy, r, rng, brush="marker", color=col,
                          occlude=(c.mask if behind_subj else None))
            return

    # 1. Background small dots (some naturally tucked behind person's silhouette)
    for i in range(count_bg):
        try_place(0.011, 0.020, edge_bias=False, behind_subj=True, col=colors[i % len(colors)])
    # 2. Mid-ground dots
    for i in range(count_mid):
        try_place(0.022, 0.036, edge_bias=False, behind_subj=False, col=colors[(i + 2) % len(colors)])
    # 3. Foreground huge near-camera dots around borders (some partially cropped at frame edge)
    for i in range(count_fg):
        try_place(0.044, 0.068, edge_bias=True, behind_subj=False, col=colors[(i + 1) % len(colors)])


# ----------------------------------------------------------------------------
# THE 12 LOOKS
# ----------------------------------------------------------------------------

def look_tree_star(p: dk.Painter, c: PhotoContext, rng):
    """01-tree-star.png: Authentic conical hand-sketched Christmas tree behind the person
    (diagonal fanning pine-bough scribbles in 4 layered triangular tiers), ONE continuous
    sweeping 3D red crayon S-garland, small yellow ornament dots, scribbled yellow star
    above the head, and bold edge confetti."""
    sx0, sy0, sx1, sy1 = c.primary
    # Apex sits neatly at head/neck level (never jutting up beside eyes like tall spikes!)
    apex_y = (c.face[1] + 0.15 * c.face_h) if c.face else max(0.10, c.head_top + 0.03)
    bot_y = min(0.90, sy1 - 0.05 * c.subj_h)
    tree_h = max(0.28, bot_y - apex_y)

    # Track the body's natural tilt axis from head/shoulders down to thighs/knees
    cx_top = c.face_cx if c.face else c.mask_centroid_at(min(0.85, apex_y + 0.10))
    cx_bot = c.mask_centroid_at(min(0.90, bot_y - 0.08))

    def spine_x(frac: float) -> float:
        return cx_top + (cx_bot - cx_top) * frac

    def tier_half_width(frac: float) -> float:
        # Classic evergreen triangular silhouette wider than body at every tier
        y_n = apex_y + frac * tree_h
        band = c.mask_band(y_n)
        body_hw = band[1] if band else c.subj_w * 0.30
        cone_hw = 0.045 + (frac ** 0.92) * 0.30
        # Add subtle tier stepping (boughs flare out at the bottom of each tier)
        return min(0.39, max(cone_hw, body_hw + 0.04 + frac * 0.14))

    # 1. Conical layered pine-bough scribbles BEHIND the person (diagonal fanning strokes!)
    g_tree = dk.Geo()
    t_crayon = dk.BRUSH_W["crayon"] * p.u * 0.95
    tier_defs = [
        # (f_start, f_end, n_sweeps, flare)
        (0.04, 0.27, 7,  0.88),
        (0.22, 0.50, 11, 0.96),
        (0.45, 0.74, 15, 1.02),
        (0.68, 0.98, 19, 1.08),
    ]
    bough_tips: list[tuple[float, float]] = []

    for tier_idx, (f0, f1, n_sw, flare) in enumerate(tier_defs):
        # Continuous loose diagonal sweeping scribble fanning DOWN-OUTWARD across this tier
        # Left half sweeps from center-upper outward-down-left, right half sweeps outward-down-right
        for side_s in (-1.0, 1.0):
            pts = []
            for k in range(n_sw):
                u = k / max(1, n_sw - 1)
                # Walk gradually down the tier while fanning outward toward the triangular tip
                f_in = f0 + u * (f1 - f0) * 0.72
                f_out = min(0.99, f0 + (0.28 + u * 0.72) * (f1 - f0) + 0.035)
                hw_out = tier_half_width(f_out) * flare * (0.45 + 0.58 * u) * rng.uniform(0.90, 1.08)
                hw_in = hw_out * rng.uniform(0.08, 0.28)
                # Alternate inner spine -> outer drooping pine tip (slanted diagonal branch strokes!)
                x_in = spine_x(f_in) + side_s * hw_in
                y_in = apex_y + f_in * tree_h
                x_out = spine_x(f_out) + side_s * hw_out
                y_out = apex_y + f_out * tree_h + rng.uniform(0.008, 0.024)
                pts.append((x_in * p.W, y_in * p.H))
                pts.append((x_out * p.W, y_out * p.H))
                if k in (n_sw // 2, n_sw - 1):
                    bough_tips.append((x_out, y_out))
            # Smooth slight curve so each bough stroke feels like swift natural marker/crayon sketching
            g_tree.path(dk.catmull(pts, n=5), color="green", brush="crayon", width=1.02)

        # Graceful drooping outer edge branch line defining each tier's classic Christmas-tree curve
        f_mid = 0.5 * (f0 + f1)
        hw_l = tier_half_width(f1) * flare
        y_top = apex_y + f0 * tree_h
        y_edge = apex_y + f1 * tree_h + 0.015
        cx_t = spine_x(f0)
        cx_e = spine_x(f1)
        g_tree.path(dk.catmull([
            ((cx_e - hw_l) * p.W, y_edge * p.H),
            ((cx_t - hw_l * 0.48) * p.W, (0.5 * (y_top + y_edge) + 0.012) * p.H),
            (cx_t * p.W, y_top * p.H),
            ((cx_t + hw_l * 0.48) * p.W, (0.5 * (y_top + y_edge) + 0.012) * p.H),
            ((cx_e + hw_l) * p.W, y_edge * p.H),
        ], n=10), color="#1FC846", brush="crayon", width=0.88)

    p.draw_geo(g_tree, {"main": dk.hex2rgb("green")}, "crayon", t_crayon, rng,
               size_px=tree_h * p.H, wob=0.95, occlude=c.mask)

    # 2. ONE continuous flowing 3D red crayon S-garland weaving back-and-front down the tree!
    # Build a smooth descending 3D helix sampled densely, split into back-half (occluded)
    # and front-half (crossing cleanly over clothes) segments!
    n_turns = 2.65
    theta = np.linspace(0.15 * math.pi, (0.15 + 2.0 * n_turns) * math.pi, 320)
    frac_arr = np.linspace(0.24, 0.92, len(theta))
    # Depth z = sin(theta): > 0 is FRONT of person, <= 0 is BEHIND person
    hx = np.zeros(len(theta))
    hy = np.zeros(len(theta))
    hz = np.sin(theta)
    for i in range(len(theta)):
        f = float(frac_arr[i])
        hw = tier_half_width(f) * 1.03
        ry = max(0.022, hw * 0.19)
        hx[i] = (spine_x(f) + hw * math.cos(float(theta[i]))) * p.W
        hy[i] = (apex_y + f * tree_h + ry * math.sin(float(theta[i]))) * p.H

    t_red = dk.BRUSH_W["crayon"] * p.u * 0.68

    def draw_helix_runs(front: bool):
        cond = (hz > 0.0) if front else (hz <= 0.0)
        idx = np.where(cond)[0]
        if len(idx) == 0:
            return
        splits = np.where(np.diff(idx) > 1)[0] + 1
        runs = np.split(idx, splits)
        g_r = dk.Geo()
        for run in runs:
            if len(run) < 2:
                continue
            # Slight overlap of 2 samples at transitions so front/back joins seamlessly
            i0 = max(0, int(run[0]) - 2)
            i1 = min(len(theta) - 1, int(run[-1]) + 2)
            seg_pts = np.stack([hx[i0:i1 + 1], hy[i0:i1 + 1]], 1)
            g_r.path(seg_pts, color="red", brush="crayon", width=1.05 if front else 0.92)
        p.draw_geo(g_r, {"main": dk.hex2rgb("red")}, "crayon", t_red, rng,
                   size_px=tree_h * p.H, wob=0.75, occlude=(None if front else c.mask))

    draw_helix_runs(front=False)
    draw_helix_runs(front=True)

    # 3. Delicate small yellow ornament dots nestled at pine branch tips (behind person edge)
    rng.shuffle(bough_tips)
    for ox, oy in bough_tips[:10]:
        if 0.05 < ox < 0.95 and 0.06 < oy < 0.94:
            draw_shape_at(p, "confetti_dot", ox, oy, rng.uniform(0.0075, 0.0115), rng,
                          brush="marker", color="yellow", occlude=c.mask)

    # 4. Scribbled multi-pass yellow star perched cleanly right above head / raised hands
    if c.anchor:
        star_x, star_y = c.anchor
    else:
        star_x = cx_top
        star_y = max(0.072, c.head_top - 0.048)
    draw_shape_at(p, "scribble_star", star_x, star_y, 0.062, rng, brush="crayon",
                  color="yellow", rot_deg=rng.uniform(-10, 10))

    # 5. Bold near-camera matte confetti dots around clean frame corners (avoiding star & face)
    scatter_pop_confetti(p, c, rng, count_fg=5, count_mid=1, count_bg=0,
                         avoid_rect=(star_x - 0.11, star_y - 0.11, star_x + 0.11, star_y + 0.11))


def look_red_window(p: dk.Painter, c: PhotoContext, rng):
    """02-red-window.png: Genuine 8-12mm optical fisheye warp + bundled real RGBA
    assets/round-felt.png + crisp white chalk music note & snowflakes inside open space.
    Supports --felt-mode:
      fisheye     (recommended for Step W2) strong 8mm optical fisheye bulge + safe top-1/3
                  headroom alignment + real round-felt.png + chalk accents
      composite   (pure local fallback) optical fisheye warp + real round-felt.png + accents
      no_warp     zero optical warp, safe headroom alignment + real round-felt.png + accents
      accent_only photo already shot through red felt; add ONLY chalk accents
    """
    if c.felt_mode == "accent_only":
        felt_a = dk.estimate_existing_felt_mask(p.img, "red")
    else:
        target_cx = c.face_cx if c.face else c.subj_cx
        target_cy = (c.face_cy + 0.07) if c.face else (c.primary[1] + 0.35 * c.subj_h)
        k1 = 0.58 if c.felt_mode == "fisheye" else 0.48
        zm = 1.12 if c.felt_mode == "fisheye" else 1.14
        comp, felt_a = dk.composite_felt_window(
            p.img, "round-felt.png",
            target_cx=target_cx, target_cy=target_cy,
            head_top=c.head_top,
            hole_cx=0.494, hole_cy=0.46,
            safe_head_y=0.28,
            k1=k1, zoom=zm, tilt_y=0.12 if c.felt_mode == "fisheye" else 0.0,
            apply_warp=(c.felt_mode != "no_warp"),
        )
        p.img = comp

    faces_w = detect_faces(p.img)
    hole_mask = (felt_a > 0.15).astype(np.float32)

    def pick_inside_hole(pref_x_range, pref_y_range, r_n, avoid_pts=()):
        best_cost, best_pt = 1e9, (0.5 * sum(pref_x_range), 0.5 * sum(pref_y_range))
        for cy in np.linspace(pref_y_range[0], pref_y_range[1], 13):
            for cx in np.linspace(pref_x_range[0], pref_x_range[1], 13):
                x0, x1 = max(0, int((cx - r_n) * p.W)), min(p.W, int((cx + r_n) * p.W))
                y0, y1 = max(0, int((cy - r_n) * p.H)), min(p.H, int((cy + r_n) * p.H))
                if x1 <= x0 or y1 <= y0:
                    continue
                felt_pen = float(hole_mask[y0:y1, x0:x1].mean()) * 140.0
                face_pen = 0.0
                for fx0, fy0, fx1, fy1 in faces_w:
                    # Generous head + hair-crown exclusion zone so chalk notes NEVER sit on hair/face
                    if fx0 - r_n - 0.07 <= cx <= fx1 + r_n + 0.07 and fy0 - r_n - 0.16 <= cy <= fy1 + r_n + 0.06:
                        face_pen += 160.0
                sep_pen = 0.0
                for ax, ay in avoid_pts:
                    if math.hypot(cx - ax, cy - ay) < 0.16:
                        sep_pen += 120.0
                patch = p.img[y0:y1, x0:x1]
                lum = float((patch * np.array([0.299, 0.587, 0.114])).sum(2).mean())
                cost = felt_pen + face_pen + sep_pen + lum * 1.2
                if cost < best_cost:
                    best_cost, best_pt = cost, (float(cx), float(cy))
        return best_pt

    # Place music note & snowflake cluster in clean open space inside the hole (never on face/hair!)
    face_cx_w = float(0.5 * (faces_w[0][0] + faces_w[0][2])) if faces_w else 0.50
    note_xr = (0.20, 0.44) if face_cx_w > 0.53 else (0.56, 0.80)
    snow_xr = (0.56, 0.80) if face_cx_w > 0.53 else (0.20, 0.44)
    nx, ny = pick_inside_hole(note_xr, (0.24, 0.44), 0.042)
    draw_shape_at(p, "music_note", nx, ny, 0.036, rng, brush="chalk", color="white",
                  rot_deg=rng.uniform(-12, 10), occlude=felt_a)

    sx, sy = pick_inside_hole(snow_xr, (0.34, 0.58), 0.042, avoid_pts=[(nx, ny)])
    # If the opposite side is blocked by the head/hair, place snowflake cleanly below the music note on the open side
    if faces_w and any(fx0 - 0.08 <= sx <= fx1 + 0.08 and fy0 - 0.15 <= sy <= fy1 + 0.08 for fx0, fy0, fx1, fy1 in faces_w):
        sx, sy = pick_inside_hole(note_xr, (0.44, 0.64), 0.040, avoid_pts=[(nx, ny)])
    draw_shape_at(p, "snowflake_chalk", sx, sy, 0.030, rng, brush="chalk", color="white", occlude=felt_a)
    draw_shape_at(p, "asterisk_chalk", sx - 0.055, sy - 0.052, 0.016, rng, brush="chalk", color="white", occlude=felt_a)
    draw_shape_at(p, "confetti_dot", sx - 0.050, sy + 0.025, 0.0085, rng, brush="chalk", color="white", occlude=felt_a)
    draw_shape_at(p, "confetti_dot", sx + 0.038, sy - 0.042, 0.0065, rng, brush="chalk", color="white", occlude=felt_a)


def look_gift_spiral(p: dk.Painter, c: PhotoContext, rng):
    """03-gift-spiral.png: Snug criss-cross dry-crayon green wrap hugging a standing body
    silhouette (3D occlusion) + green gift box ONLY on explicit --anchor / clean open side +
    soft matte dry-crayon polka dots."""
    sx0, sy0, sx1, sy1 = c.primary
    top_y = (c.face[3] + 0.03) if c.face else (sy0 + 0.24 * c.subj_h)
    bot_y = min(0.90, sy1 - 0.08 * c.subj_h)

    # 1. Thick dry-crayon green criss-cross coils hugging the real body silhouette (matches ref 03!)
    fracs = [0.06, 0.20, 0.34, 0.48, 0.76] if c.is_full_body else [0.10, 0.28, 0.48, 0.72]
    tilts = [-12, 11, -10, 9, -6]
    for idx, f in enumerate(fracs):
        ly = top_y + f * (bot_y - top_y)
        if ly > 0.92:
            continue
        band = c.mask_band(ly)
        rcx = band[0] if band else c.subj_cx
        body_hw = band[1] if band else c.subj_w * 0.36
        # Snug hug around real body width (~12-18% clearance, never wide floating loops)
        rx = min(0.28, body_hw * 1.15 + 0.014)
        ry = max(0.018, rx * 0.21)
        rot_r = math.radians(tilts[idx % len(tilts)])
        draw_3d_ring(p, rcx, ly, rx, ry, rot_r, "green", "crayon", 1.25, c.mask, rng)

    # 2. Isometric green gift box placed on explicit --anchor (outstretched palm) or clean outer side
    avoid = None
    if c.anchor:
        gx, gy = c.anchor
        draw_shape_at(p, "pop_gift_green", gx, gy, 0.056, rng, brush="flat", rot_deg=rng.uniform(-4, 4))
        avoid = (gx - 0.08, gy - 0.08, gx + 0.08, gy + 0.08)
    elif c.is_full_body and max(c.open_left, c.open_right) >= 0.20:
        band_mid = c.mask_band(min(0.75, top_y + 0.14 * (bot_y - top_y)))
        bcx, bhw = band_mid if band_mid else (c.subj_cx, c.subj_w * 0.32)
        sign = 1.0 if c.best_side == "right" else -1.0
        gx = float(np.clip(bcx + sign * (bhw + 0.07), 0.12, 0.88))
        gy = float(np.clip(top_y + 0.04, 0.22, 0.68))
        draw_shape_at(p, "pop_gift_green", gx, gy, 0.054, rng, brush="flat", rot_deg=rng.uniform(-4, 4))
        avoid = (gx - 0.08, gy - 0.08, gx + 0.08, gy + 0.08)

    # 3. Hand-dabbed matte dry-crayon polka dots around clean frame margins
    scatter_pop_confetti(p, c, rng, count_fg=4, count_mid=4, count_bg=0, avoid_rect=avoid)


def look_confetti(p: dk.Painter, c: PhotoContext, rng):
    """04-confetti.png: Playful 3-depth matte crayon polka dots (red/green/yellow/white/blue)
    with large edge-cropped foreground dots and small dots occluded behind subject."""
    scatter_pop_confetti(p, c, rng, count_fg=7, count_mid=7, count_bg=7)


def look_felt_tree(p: dk.Painter, c: PhotoContext, rng):
    """05-felt-tree.png: Pronounced 8-12mm fisheye + top-down wide-angle perspective + bundled
    real RGBA assets/tree-felt.png + crisp white chalk '!!' beside head.
    Supports --felt-mode: fisheye | composite | no_warp | accent_only.
    """
    if c.felt_mode == "accent_only":
        felt_a = dk.estimate_existing_felt_mask(p.img, "green")
    else:
        target_cx = c.face_cx if c.face else c.subj_cx
        face_big = (c.face_h > 0.22) if c.face else False
        target_cy = (c.face_cy + 0.02) if c.face else (c.primary[1] + 0.30 * c.subj_h)
        hole_cy = 0.48 if face_big else 0.44
        if c.felt_mode == "fisheye":
            k1, zm, ty, hcy = 0.52, 1.10, 0.14, 0.46
        else:
            k1, zm, ty, hcy = 0.42, (1.10 if face_big else 1.14), 0.24, hole_cy
        comp, felt_a = dk.composite_felt_window(
            p.img, "tree-felt.png",
            target_cx=target_cx, target_cy=target_cy,
            head_top=c.head_top,
            hole_cx=0.510, hole_cy=hcy,
            safe_head_y=0.33,
            k1=k1, zoom=zm, tilt_y=ty,
            apply_warp=(c.felt_mode != "no_warp"),
        )
        p.img = comp

    faces_w = detect_faces(p.img)
    hole_mask = (felt_a > 0.15).astype(np.float32)
    # Segment subject inside the framed hole so '!!' never lands on a raised hand or shoulder
    subj_w = c.mask if c.felt_mode in ("no_warp", "accent_only") else np.zeros((p.H, p.W), np.float32)

    # Search strictly BESIDE the head (never on chin/neck/collar or raised hands!) inside open tree space
    best_cost, best_pt = 1e9, (0.38, 0.40)
    if faces_w:
        fx0, fy0, fx1, fy1 = faces_w[0]
        y_lo, y_hi = max(0.24, fy0 - 0.04), min(0.54, fy1 - 0.01)
    else:
        y_lo, y_hi = 0.30, 0.50
    for cy in np.linspace(y_lo, y_hi, 11):
        for cx in np.linspace(0.24, 0.76, 17):
            r = 0.040
            x0, x1 = max(0, int((cx - r) * p.W)), min(p.W, int((cx + r) * p.W))
            y0, y1 = max(0, int((cy - r) * p.H)), min(p.H, int((cy + r) * p.H))
            if x1 <= x0 or y1 <= y0:
                continue
            felt_pen = float(hole_mask[y0:y1, x0:x1].mean()) * 140.0
            subj_pen = float(subj_w[y0:y1, x0:x1].mean()) * 45.0
            face_pen = 0.0
            dist_face = 0.0
            for fx0, fy0, fx1, fy1 in faces_w:
                if fx0 - 0.045 <= cx <= fx1 + 0.045 and fy0 - 0.05 <= cy <= fy1 + 0.08:
                    face_pen += 120.0
                dist_face = abs(cx - 0.5 * (fx0 + fx1)) + abs(cy - 0.5 * (fy0 + fy1))
            lum = float((p.img[y0:y1, x0:x1] * np.array([0.299, 0.587, 0.114])).sum(2).mean())
            cost = felt_pen + subj_pen + face_pen + dist_face * 2.5 + lum * 0.4
            if cost < best_cost:
                best_cost, best_pt = cost, (float(cx), float(cy))
    # Auto-contrast: white chalk on dark/medium backgrounds, vivid red crayon on bright snow sky!
    patch_l = float((p.img[max(0, int((best_pt[1] - 0.03) * p.H)):min(p.H, int((best_pt[1] + 0.03) * p.H)),
                           max(0, int((best_pt[0] - 0.03) * p.W)):min(p.W, int((best_pt[0] + 0.03) * p.W))]
                     * np.array([0.299, 0.587, 0.114])).sum(2).mean())
    excl_col = "white" if patch_l < 0.72 else "red"
    draw_shape_at(p, "excl2", best_pt[0], best_pt[1], 0.038, rng, brush="chalk", color=excl_col,
                  rot_deg=rng.uniform(-10, 6), occlude=felt_a)


def look_lettering(p: dk.Painter, c: PhotoContext, rng):
    """06-lettering.png: Bold red dry-crayon 'MERRY' / 'CHRISTMAS' across open upper wall/sky,
    green burst dashes on sides, mini Santa hat perched on 'I', subject head overlaps lower stroke."""
    text = (c.text or "MERRY\nCHRISTMAS").strip()
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    if len(lines) == 1 and " " in lines[0] and len(lines[0]) > 9:
        parts = lines[0].split(" ", 1)
        lines = [parts[0], parts[1]]
    font_key = c.font_key or "bold"

    # Decide vertical position: upper wall/sky/floor (classic 06), or bottom if top is tight
    if c.open_top >= 0.14 or c.face is None or c.face[1] >= 0.22:
        y_center = max(0.14, min(0.26, c.head_top * 0.72 + 0.07))
        occlude_mask = c.mask
    else:
        y_center = 0.84
        occlude_mask = None

    # Line 1 & Line 2 sizing to span ~72-84% of frame width cleanly
    max_len = max(len(ln) for ln in lines)
    px2 = int(np.clip((p.W * 0.84) / max(4.2, max_len * 0.62), p.u * 0.075, p.u * 0.165))
    px1 = int(px2 * 0.94)

    # Check luminance behind text; default vivid red dry-crayon (white chalk if background is deep red/very dark)
    bg_l = c.lum_at(0.50, y_center, 0.15)
    main_col = "red" if bg_l > 0.14 else "white"

    if len(lines) >= 2:
        l1_y = max(0.085, y_center - (px2 * 0.62) / p.H)
        l2_y = min(0.90, y_center + (px2 * 0.54) / p.H)
        x0_1, y0_1, w1, h1 = draw_text_crayon(
            p, lines[0], 0.50, l1_y, font_key, px1, main_col, "crayon", rng,
            rot_deg=rng.uniform(-2.0, 2.0), dilate=max(1, px1 // 38), occlude=occlude_mask,
        )
        x0_2, y0_2, w2, h2 = draw_text_crayon(
            p, lines[1], 0.50, l2_y, font_key, px2, main_col, "crayon", rng,
            rot_deg=rng.uniform(-2.0, 2.0), dilate=max(1, px2 // 36), occlude=occlude_mask,
        )
        # Green crayon burst dashes flanking Line 1 (signature 06 detail!)
        g_dash = dk.Geo()
        for side_s, edge_x in ((-1, x0_1 - p.u * 0.025), (1, x0_1 + w1 + p.u * 0.025)):
            cy_d = y0_1 + h1 * 0.5
            for dy_f, ang_d in ((-0.32, -22), (0.0, 0), (0.32, 22)):
                rad = math.radians(ang_d * side_s)
                p0 = (edge_x + side_s * p.u * 0.008, cy_d + dy_f * h1)
                p1 = (p0[0] + side_s * math.cos(rad) * p.u * 0.055,
                      p0[1] + math.sin(rad) * p.u * 0.055)
                if 8 < p1[0] < p.W - 8:
                    g_dash.path([p0, p1], color="green", brush="crayon", width=1.15)
        p.draw_geo(g_dash, {"main": dk.hex2rgb("green")}, "crayon", dk.BRUSH_W["crayon"] * p.u,
                   rng, size_px=p.u * 0.1, occlude=occlude_mask)

        # Mini Santa hat perched right on top of the 'I' in CHRISTMAS (or first letter)
        idx_i = lines[1].upper().find("I")
        if idx_i >= 0:
            frac_i = (idx_i + 0.5) / max(1, len(lines[1]))
        else:
            frac_i = 0.25
        hat_x = (x0_2 + w2 * frac_i) / p.W
        hat_y = (y0_2 - p.u * 0.012) / p.H
        if 0.06 < hat_x < 0.94 and 0.04 < hat_y < 0.94:
            draw_shape_at(p, "santa_hat_pop", hat_x, hat_y, 0.032, rng, brush="crayon",
                          rot_deg=-10, occlude=occlude_mask)
    else:
        draw_text_crayon(
            p, lines[0], 0.50, y_center, font_key, px2, main_col, "crayon", rng,
            rot_deg=rng.uniform(-2.0, 2.0), dilate=max(1, px2 // 36), occlude=occlude_mask,
        )

    # Playful small red crayon squiggle accent in lower open corner (classic 06 touch)
    sqx, sqy = c.find_open_spot(0.10, 0.12, y_range=(0.68, 0.90), x_range=(0.10, 0.90))
    g_sq = dk.Geo()
    pts_sq = [(sqx * p.W - 0.025 * p.u, sqy * p.H - 0.045 * p.u),
              (sqx * p.W + 0.028 * p.u, sqy * p.H - 0.030 * p.u),
              (sqx * p.W - 0.018 * p.u, sqy * p.H + 0.005 * p.u),
              (sqx * p.W + 0.025 * p.u, sqy * p.H + 0.040 * p.u),
              (sqx * p.W - 0.030 * p.u, sqy * p.H + 0.052 * p.u)]
    g_sq.path(dk.catmull(pts_sq, n=10), color="red", brush="crayon", width=0.95)
    p.draw_geo(g_sq, {"main": dk.hex2rgb("red")}, "crayon", dk.BRUSH_W["crayon"] * p.u,
               rng, size_px=p.u * 0.12, occlude=c.mask)


def look_palm_gift(p: dk.Painter, c: PhotoContext, rng):
    """07-palm-gift.png: Bold flat isometric red gift box (stars or cute googly-eyes variant)
    at hand/foreground side + cyan chalk speech doodle or yellow 4-point sparkles beside face."""
    variant = c.variant if c.variant in ("stars", "eyes") else ("eyes" if rng.random() < 0.5 else "stars")

    if c.anchor:
        gx, gy = c.anchor
    else:
        gx, gy = c.find_open_spot(0.24, 0.24, y_range=(0.36, 0.78),
                                  x_range=(0.12, 0.88), prefer_side=c.best_side)
    draw_shape_at(p, "pop_gift_red", gx, gy, 0.125, rng, brush="flat",
                  rot_deg=rng.uniform(-6, 6), variant=variant)

    # Opposite side of face: playful cyan speech bubble or yellow sparkles (exact 07 duo!)
    opp = "left" if gx > 0.5 else "right"
    if c.face:
        fx0, fy0, fx1, fy1 = c.face
        ax = (fx0 - 0.075) if opp == "left" else (fx1 + 0.075)
        ax = float(np.clip(ax, 0.10, 0.90))
        ay = float(np.clip(0.5 * (fy0 + fy1) + 0.01, 0.14, 0.70))
    else:
        ax, ay = c.find_open_spot(0.14, 0.14, y_range=(0.16, 0.45), prefer_side=opp)

    if variant == "stars":
        draw_shape_at(p, "cute_speech", ax, ay, 0.056, rng, brush="chalk", color="cyan",
                      rot_deg=rng.uniform(-8, 8))
    else:
        draw_shape_at(p, "sparkle4", ax, ay, 0.036, rng, brush="marker", color="yellow", rot_deg=-8)
        draw_shape_at(p, "sparkle4", ax + (0.038 if opp == "right" else -0.038), ay + 0.042,
                      0.022, rng, brush="marker", color="yellow", rot_deg=12)


def look_santa_sack(p: dk.Painter, c: PhotoContext, rng):
    """08-santa-sack.png: Sweeping red dry-crayon Santa sack ballooning from hand/shoulder into
    wide open side, filled with near-to-far flat Christmas toys + light falling snow flecks."""
    side = c.best_side
    s = 1.0 if side == "right" else -1.0

    # Anchor neck of the sack cleanly at the OUTER shoulder edge on the open side (NEVER over chest!)
    if c.anchor:
        nx, ny = c.anchor
    else:
        ny = float(np.clip((c.face[3] + 0.045) if c.face else (c.primary[1] + 0.28 * c.subj_h), 0.30, 0.56))
        band = c.mask_band(ny)
        bcx, bhw = band if band else (c.subj_cx, c.subj_w * 0.34)
        nx = float(np.clip(bcx + s * (bhw + 0.015), 0.16, 0.84))

    # Build plump rounded teardrop Santa sack expanding smoothly into the open side (matching ref 08!)
    far_x = 0.96 if side == "right" else 0.04
    span_x = max(0.32, abs(far_x - nx))
    top_y = max(0.06, ny - 0.38)
    bot_y = min(0.72, ny + 0.16)

    sack_pts = [
        (nx, ny - 0.015),
        (nx + s * span_x * 0.28, top_y + 0.12),
        (nx + s * span_x * 0.66, top_y),
        (nx + s * span_x * 0.96, top_y + 0.10),
        (nx + s * span_x * 1.03, 0.5 * (top_y + bot_y) + 0.04),
        (nx + s * span_x * 0.86, bot_y - 0.01),
        (nx + s * span_x * 0.42, bot_y),
        (nx + s * span_x * 0.12, ny + 0.04),
        (nx, ny + 0.025),
    ]
    sack_px = [(x * p.W, y * p.H) for x, y in sack_pts]
    g_sack = dk.Geo()
    g_sack.path(dk.catmull(sack_px, closed=False, n=14), color="red", brush="crayon", width=1.40)
    # Compact red flared sack-mouth + crisp white chalk bow tie right at the outer shoulder edge
    neck = [(nx * p.W, ny * p.H - 0.012 * p.u),
            ((nx - s * 0.036) * p.W, ny * p.H - 0.034 * p.u),
            ((nx - s * 0.042) * p.W, ny * p.H + 0.024 * p.u),
            (nx * p.W, ny * p.H + 0.018 * p.u)]
    g_sack.fill(neck, color="red", brush="crayon", separate=True)
    g_sack.path([((nx - s * 0.006) * p.W, ny * p.H - 0.020 * p.u),
                 ((nx - s * 0.006) * p.W, ny * p.H + 0.024 * p.u)],
                color="cream", brush="chalk", width=1.4)
    p.draw_geo(g_sack, {"main": dk.hex2rgb("red")}, "crayon", dk.BRUSH_W["crayon"] * p.u,
               rng, size_px=span_x * p.W)

    # Pack 7 classic flat Christmas toys inside the sack, scaled near-to-far!
    cx_bag = nx + s * span_x * 0.56
    cy_bag = 0.5 * (top_y + bot_y)
    toys = [
        # (shape, rel_x, rel_y, radius, rot)
        ("candy_cane_pop", -0.26, -0.10, 0.042, -16 * s),
        ("gold_bell",      -0.28,  0.14, 0.048, -12 * s),
        ("gingerbread",    -0.02, -0.24, 0.062, -10 * s),
        ("bauble_pop",      0.24, -0.34, 0.046,   6 * s),
        ("snowman_pop",     0.05,  0.12, 0.058,   4 * s),
        ("pop_gift_green", -0.05,  0.34, 0.044,  -4 * s),
        ("stocking_pop",    0.34,  0.02, 0.084,  -6 * s),
        ("wreath_pop",      0.28,  0.32, 0.064,   5 * s),
    ]
    for kind, rx_f, ry_f, rad, deg in toys:
        tx = cx_bag + s * rx_f * span_x * 0.85
        ty = cy_bag + ry_f * (bot_y - top_y) * 0.82
        if 0.05 < tx < 0.95 and 0.06 < ty < 0.92:
            # Skip if it would hit a face
            if any(fx0 - 0.03 <= tx <= fx1 + 0.03 and fy0 - 0.03 <= ty <= fy1 + 0.03 for fx0, fy0, fx1, fy1 in c.faces):
                continue
            draw_shape_at(p, kind, tx, ty, rad, rng, brush="flat", rot_deg=deg)

    # Light falling white snow flecks across the frame (signature 08 atmosphere)
    for _ in range(42):
        fx, fy = float(rng.uniform(0.02, 0.98)), float(rng.uniform(0.02, 0.98))
        if any(fx0 <= fx <= fx1 and fy0 <= fy <= fy1 for fx0, fy0, fx1, fy1 in c.faces):
            continue
        r = float(rng.uniform(0.0035, 0.0085))
        draw_shape_at(p, "confetti_dot", fx, fy, r, rng, brush="chalk", color="white",
                      opacity=float(rng.uniform(0.65, 0.95)))


def look_ribbon_tree(p: dk.Painter, c: PhotoContext, rng):
    """09-ribbon-tree.png: Bright green dry-crayon conical spiral hugging the real body
    contour (3D front/back occlusion), chunky solid yellow star above head + pop sparkles."""
    sx0, sy0, sx1, sy1 = c.primary
    top_y = (c.face[3] + 0.04) if c.face else (sy0 + 0.25 * c.subj_h)
    bot_y = min(0.93, sy1 - 0.02 * c.subj_h)
    n_rings = 5 if c.is_full_body else 4

    # 1. Conical silhouette-fitted green dry-crayon coils (narrow at chest, wide at hem)
    sparkle_cols = ["pink", "cyan", "yellow", "lavender", "pink", "cyan", "yellow"]
    ring_anchors = []
    for k in range(n_rings):
        frac = k / max(1, n_rings - 1)
        ly = top_y + frac * (bot_y - top_y)
        band = c.mask_band(ly)
        rcx = band[0] if band else c.subj_cx
        body_hw = band[1] if band else c.subj_w * 0.34
        # Smooth cone blended with actual body width so it hugs without ballooning
        cone_hw = 0.095 + frac * 0.21
        rx = min(0.36, max(body_hw * 1.18 + 0.015, cone_hw))
        ry = max(0.024, rx * 0.24)
        rot_r = math.radians(-11.0 + rng.uniform(-2.5, 2.5))
        draw_3d_ring(p, rcx, ly, rx, ry, rot_r, "green", "crayon", 1.18, c.mask, rng)
        ring_anchors.append((rcx, ly, rx, ry))

    # 2. Chunky filled yellow crayon star right above head / raised hands
    if c.anchor:
        star_x, star_y = c.anchor
    else:
        star_x = c.face_cx if c.face else c.subj_cx
        star_y = max(0.075, c.head_top - 0.038)
    draw_shape_at(p, "solid_star", star_x, star_y, 0.058, rng, brush="crayon",
                  color="yellow", rot_deg=rng.uniform(-16, 12))

    # 3. Playful colorful 4-point pop sparkles floating around the coils (pink/cyan/yellow/lavender)
    for k, (rcx, ly, rx, ry) in enumerate(ring_anchors):
        for side_s in (-1, 1):
            if (k + (0 if side_s < 0 else 1)) % 2 == 0:
                sp_x = rcx + side_s * (rx * rng.uniform(0.82, 1.18))
                sp_y = ly + rng.uniform(-0.045, 0.045)
                if 0.05 < sp_x < 0.95 and 0.06 < sp_y < 0.94:
                    col = sparkle_cols[(k * 2 + (0 if side_s < 0 else 1)) % len(sparkle_cols)]
                    draw_shape_at(p, "sparkle4", sp_x, sp_y, rng.uniform(0.016, 0.028), rng,
                                  brush="marker", color=col, rot_deg=rng.uniform(-15, 15))


def look_holly_frame(p: dk.Painter, c: PhotoContext, rng):
    """10 holly_frame (bonus): Vivid dry-crayon holly leaf & red berry corner clusters +
    clean English handwritten 'MERRY CHRISTMAS' caption in open space."""
    # Place holly clusters in two diagonal clean corners and register them in c.claimed
    corners = [(0.11, 0.11, -18), (0.89, 0.89, 162)] if c.best_side == "right" else [(0.89, 0.11, 18), (0.11, 0.89, -162)]
    for cx, cy, deg in corners:
        draw_shape_at(p, "holly_cluster", cx, cy, 0.078, rng, brush="crayon", rot_deg=deg)
        c.claimed.append((cx - 0.11, cy - 0.10, cx + 0.11, cy + 0.10))
    # Subtle red & green crayon framing L-dashes on the other two corners
    g = dk.Geo()
    for cx, cy in ([(0.88, 0.12), (0.12, 0.88)] if c.best_side == "right" else [(0.12, 0.12), (0.88, 0.88)]):
        s_x = -1 if cx > 0.5 else 1
        s_y = -1 if cy > 0.5 else 1
        g.path([(cx * p.W, cy * p.H), ((cx + s_x * 0.08) * p.W, cy * p.H)], color="red", brush="crayon", width=1.1)
        g.path([(cx * p.W, cy * p.H), (cx * p.W, (cy + s_y * 0.08) * p.H)], color="red", brush="crayon", width=1.1)
        c.claimed.append((min(cx, cx + s_x * 0.09) - 0.02, min(cy, cy + s_y * 0.09) - 0.02,
                          max(cx, cx + s_x * 0.09) + 0.02, max(cy, cy + s_y * 0.09) + 0.02))
    p.draw_geo(g, {"main": dk.hex2rgb("red")}, "crayon", dk.BRUSH_W["crayon"] * p.u, rng, size_px=p.u * 0.15)

    # Clean English header in the cleanest open strip (measured exact width so it never hits faces)
    text = c.text or "Merry Christmas"
    fk_h, px_h = c.font_key or "tall", int(p.u * 0.082)
    tx, ty = c.find_text_spot(text, fk_h, px_h, y_range=(0.08, 0.90), x_range=(0.12, 0.88), w_subj=18.0)
    col = "white" if c.lum_at(tx, ty, 0.10) < 0.48 else "red"
    draw_text_crayon(p, text, tx, ty, fk_h, px_h, col, "crayon",
                     rng, rot_deg=rng.uniform(-3, 3), dilate=1)
    # Small yellow pop sparkles near text
    draw_shape_at(p, "sparkle4", max(0.06, tx - 0.24), ty - 0.02, 0.020, rng, brush="marker", color="yellow")
    draw_shape_at(p, "sparkle4", min(0.94, tx + 0.24), ty + 0.02, 0.017, rng, brush="marker", color="green")


def look_santa_hat_pop(p: dk.Painter, c: PhotoContext, rng):
    """11 santa_hat_pop: Tasteful dry-crayon Santa hat with woolly cream cuff resting naturally
    ON TOP of the hair crown (never crushing eyebrows!) + chalk sparkles + short English greeting."""
    targets = c.faces[:2] if c.faces else [[c.subj_cx - 0.10, c.primary[1] + 0.06,
                                            c.subj_cx + 0.10, c.primary[1] + 0.26]]
    for idx, (fx0, fy0, fx1, fy1) in enumerate(targets):
        fw, fh = fx1 - fx0, fy1 - fy0
        # Sit lightly on the upper crown of the hair (above forehead, NEVER covering eyes/brows!)
        hr = float(np.clip(fw * 0.48, 0.048, 0.115))
        hx = 0.5 * (fx0 + fx1) + (0.015 * fw if idx % 2 == 0 else -0.015 * fw)
        hy = max(hr * 0.72 + 0.015, fy0 - fh * 0.36)
        draw_shape_at(p, "santa_hat_pop", hx, hy, hr, rng, brush="crayon",
                      rot_deg=(-11 if idx % 2 == 0 else 11), flip=(idx % 2 == 1))
        c.claimed.append((hx - hr * 1.25, hy - hr * 1.15, hx + hr * 1.25, hy + hr * 1.05))
        # Subtle warm sparkles & tiny snow dot near pom-pom
        sp_x = float(np.clip(hx + (hr * 1.05 if idx % 2 == 0 else -hr * 1.05), 0.06, 0.94))
        draw_shape_at(p, "sparkle4", sp_x, max(0.06, hy - 0.01), 0.019, rng, brush="chalk", color="yellow")
        draw_shape_at(p, "asterisk_chalk", float(np.clip(hx - (hr * 1.0 if idx % 2 == 0 else -hr * 1.0), 0.06, 0.94)),
                      max(0.06, hy - hr * 0.35), 0.015, rng, brush="chalk", color="cream")

    text = c.text or "merry & bright"
    fk_sh, px_sh = c.font_key or "coming", int(p.u * 0.064)
    tx, ty = c.find_text_spot(text, fk_sh, px_sh, y_range=(0.08, 0.92), x_range=(0.10, 0.90), w_subj=28.0)
    col = "cream" if c.lum_at(tx, ty, 0.08) < 0.50 else "red"
    draw_text_crayon(p, text, tx, ty, fk_sh, px_sh, col, "chalk",
                     rng, rot_deg=rng.uniform(-3.5, 3.5), dilate=1)
    # 2 delicate chalk snowflakes in remaining open corners
    for _ in range(2):
        sx, sy = c.find_open_spot(0.09, 0.09, y_range=(0.08, 0.92), x_range=(0.08, 0.92), w_subj=22.0)
        draw_shape_at(p, "snowflake_chalk", sx, sy, rng.uniform(0.022, 0.030), rng, brush="chalk", color="cream")


def look_fairy_garland(p: dk.Painter, c: PhotoContext, rng):
    """13 fairy_garland: Delicate draped white dry-chalk fairy-light wire along top edge with
    warm glowing red/yellow/green/cream crayon bulbs + subtle chalk sparkles & English greeting."""
    # Draped shallow catenary curve hugging the top margin cleanly above the head
    y_edge = 0.045
    dip = min(0.115, max(0.055, c.head_top * 0.42))
    xs = np.linspace(0.01, 0.99, 44)
    ys = y_edge + dip * np.sin(math.pi * xs) + 0.008 * np.sin(3.0 * math.pi * xs)
    wire_px = np.stack([xs * p.W, ys * p.H], 1)
    g = dk.Geo()
    g.path(wire_px, color="cream", brush="chalk", width=0.85)
    p.draw_geo(g, {"main": dk.hex2rgb("cream")}, "chalk", dk.BRUSH_W["chalk"] * p.u, rng, size_px=p.W)
    c.claimed.append((0.0, 0.0, 1.0, y_edge + dip + 0.055))

    bulb_cols = ["yellow", "red", "cream", "green", "yellow", "red", "cream"]
    for i, bx in enumerate(np.linspace(0.10, 0.90, 7)):
        by = float(y_edge + dip * math.sin(math.pi * bx) + 0.008 * math.sin(3.0 * math.pi * bx)) + 0.014
        col = bulb_cols[i % len(bulb_cols)]
        # Soft warm glow halo behind each bulb
        draw_shape_at(p, "confetti_dot", bx, by, 0.020, rng, brush="chalk", color=col, opacity=0.28)
        draw_shape_at(p, "confetti_dot", bx, by, 0.011, rng, brush="crayon", color=col, opacity=0.95)
        if i % 2 == 0:
            draw_shape_at(p, "sparkle4", bx + rng.uniform(-0.022, 0.022), by + 0.028,
                          0.014, rng, brush="chalk", color="yellow")

    # Clean English handwritten caption in the emptiest margin
    text = c.text or "warm winter"
    fk_fg, px_fg = c.font_key or "indie", int(p.u * 0.068)
    tx, ty = c.find_text_spot(text, fk_fg, px_fg, y_range=(0.16, 0.92), x_range=(0.10, 0.90), w_subj=26.0)
    col_t = "cream" if c.lum_at(tx, ty, 0.09) < 0.52 else "red"
    draw_text_crayon(p, text, tx, ty, fk_fg, px_fg, col_t, "chalk",
                     rng, rot_deg=rng.uniform(-3.0, 3.0), dilate=1)
    draw_shape_at(p, "asterisk_chalk", max(0.06, tx - 0.22), ty, 0.015, rng, brush="chalk", color="yellow")
    draw_shape_at(p, "asterisk_chalk", min(0.94, tx + 0.22), ty, 0.015, rng, brush="chalk", color="yellow")


def look_ribbon_bow(p: dk.Painter, c: PhotoContext, rng):
    """14 ribbon_bow: Hand-drawn dry-crayon red & cream festive bows in clean margins +
    delicate white chalk snowflakes/sparkles + editorial English greeting."""
    # Place 2 airy hand-drawn dry-crayon bows in well-separated clean margins
    for idx, (col_b, xr) in enumerate((("red", (0.08, 0.45)), ("cream", (0.55, 0.92)))):
        bx, by = c.find_open_spot(0.16, 0.14, y_range=(0.08, 0.88), x_range=xr, w_subj=28.0)
        if col_b == "cream" and c.lum_at(bx, by, 0.08) > 0.65:
            col_b = "green"
        draw_shape_at(p, "crayon_bow", bx, by, 0.058 if idx == 0 else 0.048, rng,
                      brush="crayon", color=col_b, rot_deg=rng.uniform(-16, 16))
        c.claimed.append((bx - 0.11, by - 0.10, bx + 0.11, by + 0.10))

    text = c.text or "cozy december"
    fk_rb, px_rb = c.font_key or "script", int(p.u * 0.072)
    tx, ty = c.find_text_spot(text, fk_rb, px_rb, y_range=(0.10, 0.90), x_range=(0.08, 0.92), w_subj=26.0)
    col_t = "cream" if c.lum_at(tx, ty, 0.09) < 0.52 else "red"
    draw_text_crayon(p, text, tx, ty, fk_rb, px_rb, col_t, "chalk",
                     rng, rot_deg=rng.uniform(-3.5, 3.5), dilate=1)
    for i in range(4):
        sx, sy = c.find_open_spot(0.08, 0.08, y_range=(0.06, 0.92), x_range=(0.06, 0.94), w_subj=20.0)
        kind = "sparkle4" if i % 2 == 0 else "snowflake_chalk"
        col_s = "yellow" if i % 2 == 0 else "cream"
        draw_shape_at(p, kind, sx, sy, rng.uniform(0.016, 0.025), rng, brush="chalk", color=col_s)


def look_snow_doodle(p: dk.Painter, c: PhotoContext, rng):
    """12 snow_doodle (bonus): Airy dry-chalk white snowflakes, 4-point yellow sparkles,
    small red/green berry dots & tilted English caption — works cleanly on ANY scene."""
    text = c.text or "let it snow"
    fk_sd, px_sd = c.font_key or "indie", int(p.u * 0.070)
    tx, ty = c.find_text_spot(text, fk_sd, px_sd, y_range=(0.08, 0.88), x_range=(0.10, 0.90), w_subj=20.0)
    col = "white" if c.lum_at(tx, ty, 0.09) < 0.52 else "red"
    draw_text_crayon(p, text, tx, ty, fk_sd, px_sd, col, "chalk",
                     rng, rot_deg=rng.uniform(-4, 4), dilate=1)

    # Crisp chalk snowflakes & asterisks around perimeter open zones
    for i in range(6):
        sx, sy = c.find_open_spot(0.10, 0.10, y_range=(0.06, 0.92), x_range=(0.06, 0.94), w_subj=16.0)
        kind = "snowflake_chalk" if i < 3 else "asterisk_chalk"
        rad = rng.uniform(0.026, 0.040) if i < 3 else rng.uniform(0.014, 0.022)
        draw_shape_at(p, kind, sx, sy, rad, rng, brush="chalk", color="white")

    # Small festive yellow/red/green pop accents
    for col_a in ("yellow", "red", "green", "yellow"):
        sx, sy = c.find_open_spot(0.07, 0.07, y_range=(0.08, 0.92), x_range=(0.08, 0.92), w_subj=14.0)
        kind = "sparkle4" if col_a == "yellow" else "confetti_dot"
        draw_shape_at(p, kind, sx, sy, rng.uniform(0.012, 0.020), rng, brush="marker", color=col_a)


LOOK_FNS = {
    "tree_star": look_tree_star,
    "red_window": look_red_window,
    "gift_spiral": look_gift_spiral,
    "confetti": look_confetti,
    "felt_tree": look_felt_tree,
    "lettering": look_lettering,
    "palm_gift": look_palm_gift,
    "santa_sack": look_santa_sack,
    "ribbon_tree": look_ribbon_tree,
    "holly_frame": look_holly_frame,
    "santa_hat_pop": look_santa_hat_pop,
    "snow_doodle": look_snow_doodle,
    "fairy_garland": look_fairy_garland,
    "ribbon_bow": look_ribbon_bow,
}


# Visual families to guarantee rich diversity across multi-photo batches
# (`tree_star` and `ribbon_tree` are BOTH "human Christmas tree" silhouettes -> max 1 combined for <=7 photos!)
LOOK_FAMILY = {
    "tree_star": "human_tree",
    "ribbon_tree": "human_tree",
    "gift_spiral": "body_wrap",
    "santa_sack": "big_sack",
    "lettering": "bold_text",
    "palm_gift": "gift_box",
    "confetti": "pop_dots",
    "santa_hat_pop": "hat_pop",
    "holly_frame": "corner_frame",
    "snow_doodle": "light_snow",
    "fairy_garland": "top_garland",
    "ribbon_bow": "bow_ribbon",
    "red_window": "felt_red",
    "felt_tree": "felt_tree",
}

# Pose-specific looks (`gift_spiral`, `palm_gift`) require an outstretched palm (--anchor) and
# are intentionally excluded from automatic `--batch` / `--look auto` selection so a floating
# gift box is NEVER randomly slapped onto a portrait or bouquet!
TRACK_A_LOOKS = (
    "tree_star", "santa_sack", "lettering", "confetti",
    "santa_hat_pop", "holly_frame", "snow_doodle", "fairy_garland",
    "ribbon_bow", "ribbon_tree",
)
AUTO_WITH_FELT_LOOKS = ("red_window", "felt_tree") + TRACK_A_LOOKS

BATCH_CAPTIONS = {
    "lettering": ("MERRY\nCHRISTMAS", "HAPPY\nHOLIDAYS", "WINTER\nMAGIC"),
    "holly_frame": ("Merry Christmas", "Warm Wishes", "Holiday Cheer", "Festive Days"),
    "santa_hat_pop": ("merry & bright", "ho ho ho!", "cozy christmas", "joyful days"),
    "snow_doodle": ("let it snow", "winter glow", "hello winter", "december magic"),
    "fairy_garland": ("warm winter", "silent night", "twinkle glow", "winter lights"),
    "ribbon_bow": ("cozy december", "sweet winter", "wrapped in joy", "holiday cheer"),
}


def score_look(c: PhotoContext, look: str) -> float:
    """Score how naturally a given Track A look fits this photo's geometry."""
    has_face = c.face is not None
    n_faces = len(c.faces)
    side_open = max(c.open_left, c.open_right)
    top_open = c.open_top
    s = 1.0
    is_true_full = (c.is_full_body and c.body_heads >= 4.8 and c.subj_w <= 0.58)
    if look == "tree_star":
        s = 9.6 if (is_true_full and top_open >= 0.10) else (5.2 if (c.is_full_body and c.subj_w <= 0.62) else 0.5)
    elif look == "ribbon_tree":
        s = 9.0 if is_true_full else (4.6 if (c.is_full_body and c.subj_w <= 0.62) else 0.4)
    elif look == "gift_spiral":
        s = 8.6 if (has_face and c.is_solo and c.body_heads >= 4.0 and c.subj_w <= 0.58) else (4.0 if (has_face and c.body_heads >= 3.3 and c.subj_w <= 0.64) else 0.8)
    elif look == "santa_sack":
        s = 8.6 if (has_face and is_true_full and side_open >= 0.30) else (6.0 if (has_face and side_open >= 0.24) else 1.8)
    elif look == "lettering":
        s = 9.2 if top_open >= 0.18 else (6.4 if top_open >= 0.12 else 3.2)
    elif look == "palm_gift":
        s = 8.2 if (has_face and side_open >= 0.15) else (6.0 if has_face else 3.0)
    elif look == "confetti":
        s = 9.5 if n_faces >= 2 else (7.6 if has_face else 6.8)
    elif look == "santa_hat_pop":
        s = 8.6 if (has_face and top_open >= 0.14) else (6.8 if has_face else 4.2)
    elif look == "fairy_garland":
        s = 8.8 if top_open >= 0.14 else (7.4 if has_face else 7.6)
    elif look == "ribbon_bow":
        s = 8.5 if (not is_true_full) else 7.0
    elif look == "holly_frame":
        s = 8.8 if not has_face else (6.6 if top_open >= 0.12 else 5.6)
    elif look == "snow_doodle":
        s = 8.6 if not has_face else (7.2 if c.lum_at(0.5, 0.5, 0.35) < 0.48 else 6.0)
    elif look == "red_window":
        s = 9.5 if (has_face and c.is_solo) else (9.2 if has_face else 9.1)
    elif look == "felt_tree":
        s = 9.4 if (has_face and c.is_solo) else (9.1 if has_face else 9.0)
    return s


def auto_look(c: PhotoContext, exclude: set[str] | None = None,
              photo_key: str = "", include_felt: bool = False) -> str:
    """Pick a well-matched look respecting `exclude` and hash-diversifying across top
    candidates so repeated single-photo `--look auto` calls don't collapse onto one look."""
    exclude = set(exclude or ())
    pool = list(AUTO_WITH_FELT_LOOKS if include_felt else TRACK_A_LOOKS)
    cands = [lk for lk in pool if lk not in exclude] or pool
    scored = sorted(((score_look(c, lk), lk) for lk in cands), key=lambda x: x[0], reverse=True)
    # Keep top candidates within 2.4 pts of the best and deterministically pick via photo_key
    best_s = scored[0][0]
    top = [lk for sc, lk in scored if sc >= best_s - 2.4]
    if len(top) <= 1 or not photo_key:
        return scored[0][1]
    h = int.from_bytes(hashlib.sha256(photo_key.encode("utf-8")).digest()[:4], "little")
    return top[h % len(top)]


def plan_batch_looks(contexts: list[PhotoContext], include_felt: bool = False) -> list[str]:
    """Globally assign 100% distinct looks with hard visual-family diversity caps:
    - At most ONE human-tree look (`tree_star` OR `ribbon_tree`) in any batch <= 7 photos
    - When `include_felt=True`, prioritizes including BOTH `red_window` and `felt_tree` (1 each)
    - Zero repeated looks for batches up to len(pool)
    """
    n = len(contexts)
    pool = list(AUTO_WITH_FELT_LOOKS if include_felt else TRACK_A_LOOKS)
    used_looks: set[str] = set()
    used_families: dict[str, int] = {}
    # Hard cap on human_tree family: max 1 for <=7 photos, max 2 for 8+ photos
    human_tree_cap = 1 if n <= 7 else 2

    assigned: list[str | None] = [None] * n
    # Assign the most constrained / highest-affinity photos first (greedy global max-score)
    remaining = set(range(n))
    while remaining:
        best_choice = None
        best_val = -1e9
        for idx in remaining:
            c = contexts[idx]
            for lk in pool:
                if len(used_looks) < len(pool) and lk in used_looks:
                    continue
                fam = LOOK_FAMILY.get(lk, lk)
                fam_cnt = used_families.get(fam, 0)
                if fam == "human_tree" and fam_cnt >= human_tree_cap:
                    continue
                # Strongly penalize repeating any visual family when other families are available
                val = score_look(c, lk) - fam_cnt * 6.0
                if val > best_val:
                    best_val = val
                    best_choice = (idx, lk)
        if best_choice is None:
            # Fallback if n > pool size
            idx = next(iter(remaining))
            lk = pool[idx % len(pool)]
        else:
            idx, lk = best_choice
        assigned[idx] = lk
        used_looks.add(lk)
        fam = LOOK_FAMILY.get(lk, lk)
        used_families[fam] = used_families.get(fam, 0) + 1
        remaining.remove(idx)
    return [lk or "confetti" for lk in assigned]


# ----------------------------------------------------------------------------
# Main build & CLI
# ----------------------------------------------------------------------------

def render(photo_path: str, out_path: str, look: str = "auto",
           text: str | None = None, font_key: str | None = None,
           anchor: tuple[float, float] | None = None,
           side: str = "auto", variant: str | None = None,
           felt_mode: str = "composite",
           seed: int | None = None, spec_out: str | None = None,
           no_spec: bool = False,
           exclude: set[str] | None = None,
           _ctx: PhotoContext | None = None) -> dict:
    rgb = _ctx.rgb if _ctx is not None else load_rgb(photo_path)
    c = _ctx if _ctx is not None else PhotoContext(
        rgb, anchor=anchor, side=side, variant=variant,
        text=text, font_key=font_key, felt_mode=felt_mode,
    )
    if _ctx is not None:
        c.anchor, c.side, c.variant, c.text, c.font_key, c.felt_mode = (
            anchor, side, variant, text, font_key, felt_mode
        )
        c.claimed = []
    chosen = auto_look(c, exclude=exclude, photo_key=os.path.basename(photo_path)) if look == "auto" else look
    if chosen not in LOOK_FNS:
        raise ValueError(f"Unknown look '{chosen}'. Available: {', '.join(ALL_LOOKS)}")
    if seed is None:
        h = hashlib.sha256(f"{os.path.basename(photo_path)}:{chosen}".encode("utf-8")).digest()
        seed = int.from_bytes(h[:4], "little") % 100000
    rng = np.random.default_rng(seed)
    p = dk.Painter(rgb)
    LOOK_FNS[chosen](p, c, rng)
    save_rgb(out_path, p.img)

    spec = {
        "photo": photo_path,
        "output": out_path,
        "look": chosen,
        "text": text,
        "font": font_key,
        "anchor": list(anchor) if anchor else None,
        "side": side,
        "variant": variant,
        "seed": int(seed),
        "faces": len(c.faces),
        "is_full_body": bool(c.is_full_body),
    }
    if not no_spec:
        sp = spec_out or (os.path.splitext(out_path)[0] + ".json")
        os.makedirs(os.path.dirname(os.path.abspath(sp)), exist_ok=True)
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False, indent=2)
    return spec


def parse_anchor(s: str | None) -> tuple[float, float] | None:
    if not s:
        return None
    parts = [float(v.strip()) for v in s.split(",")]
    if len(parts) != 2:
        raise ValueError("--anchor must be x,y in [0, 1] (e.g. 0.62,0.54)")
    x, y = parts
    if x > 1.0 or y > 1.0:
        x, y = x / 100.0, y / 100.0
    return (float(np.clip(x, 0.02, 0.98)), float(np.clip(y, 0.02, 0.98)))


def main():
    ap = argparse.ArgumentParser(description="christmas-doodle deterministic Python renderer")
    ap.add_argument("photo", nargs="?", help="Input photo path (omit when using --batch)")
    ap.add_argument("output", nargs="?", help="Output PNG/JPG path (omit when using --batch)")
    ap.add_argument("--batch", nargs="+", help="Render multiple photos in one shot with guaranteed zero-repeat diverse looks")
    ap.add_argument("--out-dir", default=None, help="Output directory for --batch mode")
    ap.add_argument("--include-felt", action="store_true", help="Allow local felt windows inside --batch auto planner")
    ap.add_argument("--look", default="auto", choices=["auto", *ALL_LOOKS],
                    help="Doodle look template (default: auto)")
    ap.add_argument("--exclude", default=None, help="Comma-separated looks to exclude when --look auto")
    ap.add_argument("--text", default=None, help="Custom caption (English by default)")
    ap.add_argument("--font", default=None, choices=list(dk.FONTS.keys()),
                    help="Handwritten font key")
    ap.add_argument("--anchor", default=None, help="Anchor x,y (0..1 or 0..100) for hand/gift/sack/star")
    ap.add_argument("--side", default="auto", choices=["auto", "left", "right"],
                    help="Expand direction for santa_sack / palm_gift")
    ap.add_argument("--variant", default=None, help="Sub-variant (e.g. stars / eyes for palm_gift)")
    ap.add_argument("--felt-mode", default="composite", choices=["fisheye", "composite", "no_warp", "accent_only"],
                    help="For red_window/felt_tree: fisheye (Step W2 strong 8mm optical fisheye + felt), composite (local optics+felt), no_warp (felt onto pre-warped photo), accent_only (chalk accents onto image_gen felt photo)")
    ap.add_argument("--seed", type=int, default=None, help="Deterministic random seed")
    ap.add_argument("--spec", default=None, help="Load parameters from JSON spec file")
    ap.add_argument("--spec-out", default=None, help="Save spec JSON to custom path")
    ap.add_argument("--no-spec", action="store_true", help="Do not write a .json sidecar file")
    ap.add_argument("--grid", default=None, help="Save a 10%% coordinate grid preview to this path and exit")
    args = ap.parse_args()

    if args.batch:
        out_dir = args.out_dir or os.path.dirname(os.path.abspath(args.batch[0]))
        os.makedirs(out_dir, exist_ok=True)
        eff_felt_mode = "fisheye" if (args.include_felt and args.felt_mode == "composite") else args.felt_mode
        ctxs = [PhotoContext(load_rgb(p), felt_mode=eff_felt_mode) for p in args.batch]
        plan = plan_batch_looks(ctxs, include_felt=args.include_felt)
        cap_idx: dict[str, int] = {}
        for i, (src_p, c, lk) in enumerate(zip(args.batch, ctxs, plan)):
            stem = os.path.splitext(os.path.basename(src_p))[0]
            dst_p = os.path.join(out_dir, f"{i + 1:02d}_{stem}_{lk}.png")
            txt = None
            if lk in BATCH_CAPTIONS:
                k = cap_idx.get(lk, 0)
                txt = BATCH_CAPTIONS[lk][k % len(BATCH_CAPTIONS[lk])]
                cap_idx[lk] = k + 1
            var = ("eyes" if i % 2 == 0 else "stars") if lk == "palm_gift" else None
            info = render(
                src_p, dst_p, look=lk, text=txt, variant=var,
                felt_mode=eff_felt_mode, no_spec=args.no_spec, _ctx=c,
            )
            print(f"[{i + 1}/{len(args.batch)}] OK  look={info['look']:<14} family={LOOK_FAMILY.get(lk, lk):<12} out={info['output']}")
        return

    if not args.photo:
        ap.error("Provide `photo output` or `--batch photo1 photo2 ... --out-dir DIR`")

    if args.grid:
        save_grid(load_rgb(args.photo), args.grid)
        print(f"Grid saved: {args.grid}")
        return

    if not args.output:
        ap.error("output path is required unless --grid or --batch is used")

    look, text, font_key = args.look, args.text, args.font
    anchor = parse_anchor(args.anchor)
    side, variant, seed = args.side, args.variant, args.seed
    excl = {x.strip() for x in args.exclude.split(",") if x.strip()} if args.exclude else None

    if args.spec:
        with open(args.spec, "r", encoding="utf-8-sig") as f:
            sp = json.load(f)
        look = sp.get("look", look)
        text = sp.get("text", text)
        font_key = sp.get("font", font_key)
        if sp.get("anchor"):
            anchor = (float(sp["anchor"][0]), float(sp["anchor"][1]))
        side = sp.get("side", side)
        variant = sp.get("variant", variant)
        seed = sp.get("seed", seed)

    info = render(
        args.photo, args.output, look=look, text=text, font_key=font_key,
        anchor=anchor, side=side, variant=variant, felt_mode=args.felt_mode, seed=seed,
        spec_out=args.spec_out, no_spec=args.no_spec, exclude=excl,
    )
    print(f"OK  look={info['look']}  faces={info['faces']}  full_body={info['is_full_body']}  out={info['output']}")


if __name__ == "__main__":
    main()
