#!/usr/bin/env python3
"""restore_original.py - keep only the doodles from an image-model edit; put the original photo back
everywhere else.

Used by the optional "AI paint" mode: the image model draws doodles directly on the photo (more natural
occlusion and integration), but it usually also nudges faces, textures and colours.  This script:

  1. aligns the model output to the original (resize + ECC affine registration),
  2. removes the model's global colour drift (robust 3x4 colour-matrix fit),
  3. finds the doodle strokes = strong, connected differences (Lab ΔE hysteresis),
     with a stricter threshold on the people (they are re-rendered, not doodled, most of the time),
  4. never takes model pixels inside detected faces (unless --allow-face-edits),
  5. composites: original photo + model pixels only under the feathered doodle mask.

Outputs ONLY OUT to the output directory. Diagnostic files (check.jpg and mask.png) are written to
the system temp dir by default (override with --debug-dir) so agent toolboxes don't accidentally
surface extra debug images alongside the final deliverable.

  python3 restore_original.py ORIGINAL.jpg MODEL_EDIT.png -o OUT.png \
      [--subjects "x0,y0,x1,y1;..."] [--hi 24 --lo 11] [--allow-face-edits] [--debug-dir DIR]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageOps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def load_rgb(path):
    return np.asarray(ImageOps.exif_transpose(Image.open(path)).convert("RGB"))


def align(orig, ai):
    H, W = orig.shape[:2]
    ai_r = cv2.resize(ai, (W, H), interpolation=cv2.INTER_AREA if ai.shape[1] > W else cv2.INTER_CUBIC)
    s = 640.0 / max(H, W)
    sw, sh = max(32, int(W * s)), max(32, int(H * s))
    g0 = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(orig, (sw, sh)), cv2.COLOR_RGB2GRAY), (0, 0), 1.2)
    g1 = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(ai_r, (sw, sh)), cv2.COLOR_RGB2GRAY), (0, 0), 1.2)
    warp = np.eye(2, 3, dtype=np.float32)
    cc = None
    try:
        cc, warp = cv2.findTransformECC(g0.astype(np.float32), g1.astype(np.float32), warp, cv2.MOTION_AFFINE,
                                        (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6), None, 5)
    except cv2.error:
        warp = np.eye(2, 3, dtype=np.float32)
    warp = warp.copy()
    warp[:, 2] /= s
    out = cv2.warpAffine(ai_r, warp, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                         borderMode=cv2.BORDER_REFLECT)
    return out, (float(cc) if cc is not None else None), warp


def colour_match(orig, ai, iters=3):
    """Per-channel gain/offset fit orig ≈ g*ai + b (robust, inliers only) applied to the model image.
    Diagonal on purpose: a full colour matrix fitted on a mostly grey/white scene collapses saturation."""
    o = orig.reshape(-1, 3).astype(np.float32) / 255.0
    a = ai.reshape(-1, 3).astype(np.float32) / 255.0
    rng = np.random.default_rng(0)
    idx = rng.choice(len(o), size=min(len(o), 120000), replace=False)
    O, A = o[idx], a[idx]
    keep = np.ones(len(idx), bool)
    g, b = np.ones(3, np.float32), np.zeros(3, np.float32)
    for _ in range(iters):
        for c in range(3):
            X = np.stack([A[keep, c], np.ones(keep.sum(), np.float32)], 1)
            (g[c], b[c]), *_ = np.linalg.lstsq(X, O[keep, c], rcond=None)
        res = np.abs(A * g + b - O).max(1)
        keep = res < max(0.03, np.percentile(res, 70))
    g = np.clip(g, 0.7, 1.4)
    full = a * g + b
    drift = float(np.abs(g - 1).mean() + np.abs(b).mean())
    return (np.clip(full, 0, 1).reshape(ai.shape) * 255 + 0.5).astype(np.uint8), drift


def doodle_mask(orig, ai, subj=None, hi=24.0, lo=11.0):
    H, W = orig.shape[:2]
    u = min(H, W)
    sig = max(0.8, u * 0.0012)
    lab0 = cv2.cvtColor(cv2.GaussianBlur(orig, (0, 0), sig), cv2.COLOR_RGB2LAB).astype(np.float32)
    lab1 = cv2.cvtColor(cv2.GaussianBlur(ai, (0, 0), sig), cv2.COLOR_RGB2LAB).astype(np.float32)
    lab0[..., 0] *= 100 / 255.0
    lab1[..., 0] *= 100 / 255.0
    dE = np.sqrt(((lab0 - lab1) ** 2).sum(2))
    boost = 1.0 + (0.4 * subj if subj is not None else 0.0)  # stricter on the people
    # seeds: strong colour change, clearly brighter stroke, or faint white stroke on smooth light sky/snow
    L0, L1 = lab0[..., 0], lab1[..., 0]
    dL = L1 - L0
    dL_pos = np.maximum(dL, 0.0)
    dL_hp = dL_pos - cv2.GaussianBlur(dL_pos, (0, 0), max(9, int(u * 0.015)))
    g0 = np.abs(cv2.Sobel(L0, cv2.CV_32F, 1, 0, ksize=3)) + np.abs(cv2.Sobel(L0, cv2.CV_32F, 0, 1, ksize=3))
    g0 = cv2.GaussianBlur(g0, (0, 0), max(3, int(u * 0.005)))
    faint_white = (g0 < 4.0) & (L0 > 72) & (L1 > 92) & (dL > 0.5) & (dL_hp > 2.0)
    faint_white_weak = (g0 < 4.0) & (L0 > 72) & (L1 > 90) & (dL > 0.25) & (dL_hp > 0.9)
    brighter = dL > hi * 0.38 * boost
    strong = (dE > hi * boost) | brighter | faint_white
    weak = ((dE > lo * boost) | faint_white_weak).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(weak, 8)
    good = np.zeros(n, bool)
    good[np.unique(lab[strong])] = True
    good[0] = False
    min_area = max(6, int(u * u * 0.00002))
    good &= stats[:, cv2.CC_STAT_AREA] >= min_area
    m = good[lab].astype(np.uint8) * 255
    k = max(1, int(round(u * 0.0015)))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1)))
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1)))
    m = cv2.GaussianBlur(m.astype(np.float32) / 255.0, (0, 0), max(0.8, u * 0.0012))
    return np.clip(m * 1.3, 0, 1), dE


def check_sheet(orig, ai, out, mask, path):
    ims = [orig, ai, out, (orig * 0.45 + np.dstack([mask * 255, mask * 40, mask * 40]) * 0.55).astype(np.uint8)]
    tiles = []
    for im, lab in zip(ims, ["original", "model edit (aligned)", "result", "kept model pixels"]):
        t = Image.fromarray(im)
        t.thumbnail((640, 640))
        ImageDraw.Draw(t).rectangle([0, 0, 190, 20], fill=(0, 0, 0))
        ImageDraw.Draw(t).text((4, 4), lab, fill=(255, 255, 0))
        tiles.append(t)
    w, h = tiles[0].size
    S = Image.new("RGB", (w * 2, h * 2), (30, 30, 30))
    for i, t in enumerate(tiles):
        S.paste(t, ((i % 2) * w, (i // 2) * h))
    S.save(path, quality=88)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("original")
    ap.add_argument("model_edit")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--subjects", help='normalised boxes "x0,y0,x1,y1;..." (stricter threshold on people)')
    ap.add_argument("--hi", type=float, default=24.0, help="ΔE that certainly is a doodle (default 24)")
    ap.add_argument("--lo", type=float, default=11.0, help="ΔE a doodle stroke may fade to (default 11)")
    ap.add_argument("--allow-face-edits", action="store_true", help="also keep model pixels inside faces")
    ap.add_argument("--keep", help='boxes where model pixels are always kept, e.g. a faint white text "x0,y0,x1,y1;..."')
    ap.add_argument("--drop", help="boxes where the original is always restored (model changed something there)")
    ap.add_argument("--no-colour-match", action="store_true")
    ap.add_argument("--debug-dir", help="directory for mask.png & check.jpg (default: system temp dir)")
    a = ap.parse_args()

    orig = load_rgb(a.original)
    ai0 = load_rgb(a.model_edit)
    H, W = orig.shape[:2]
    ar0, ar1 = W / H, ai0.shape[1] / ai0.shape[0]
    warnings = []
    if abs(ar0 - ar1) / ar0 > 0.03:
        warnings.append(f"aspect ratio changed ({ar1:.3f} vs {ar0:.3f}); the model probably cropped or padded")
    ai, cc, _ = align(orig, ai0)
    if cc is None or cc < 0.8:
        warnings.append(f"alignment is weak (ECC={cc}); the model moved/re-framed the photo - regenerate")
    drift = 0.0
    if not a.no_colour_match:
        ai, drift = colour_match(orig, ai)
        if drift > 0.12:
            warnings.append(f"the model recoloured the photo strongly (drift {drift:.2f}); colours were matched back")
    subj = None
    if a.subjects:
        import segment
        boxes = [list(map(float, b.split(","))) for b in a.subjects.split(";") if b.strip()]
        subj = segment.subject_mask(orig, boxes)
    mask, dE = doodle_mask(orig, ai, subj, a.hi, a.lo)

    def boxes(s):
        return [list(map(float, b.split(","))) for b in (s or "").split(";") if b.strip()]
    for x0, y0, x1, y1 in boxes(a.keep):
        mask[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)] = 1.0
    for x0, y0, x1, y1 in boxes(a.drop):
        mask[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)] = 0.0
    faces = []
    if not a.allow_face_edits:
        from make_doodle import detect_faces
        faces = detect_faces(orig)
        for x0, y0, x1, y1 in faces:
            fh = y1 - y0
            fx0, fy0, fx1, fy1 = int(x0 * W), int((y0 + 0.12 * fh) * H), int(x1 * W), int(y1 * H)
            mask[fy0:fy1, fx0:fx1] = 0.0
        mask = cv2.GaussianBlur(mask, (0, 0), 1.0)
    out = (orig.astype(np.float32) * (1 - mask[..., None]) + ai.astype(np.float32) * mask[..., None])
    out = np.clip(out + 0.5, 0, 255).astype(np.uint8)
    cover = float((mask > 0.5).mean())
    if cover > 0.35:
        warnings.append(f"{cover * 100:.0f}% of the image was kept from the model - it changed far more than "
                        "doodles; regenerate with a stricter prompt or use the script mode")
    Image.fromarray(out).save(a.output, quality=95)
    stem = os.path.splitext(os.path.basename(a.output))[0]
    dbg_dir = a.debug_dir or os.path.join(tempfile.gettempdir(), "winter_doodle_debug")
    os.makedirs(dbg_dir, exist_ok=True)
    mask_path = os.path.join(dbg_dir, stem + ".mask.png")
    check_path = os.path.join(dbg_dir, stem + ".check.jpg")
    Image.fromarray((mask * 255).astype(np.uint8)).save(mask_path)
    check_sheet(orig, ai, out, mask, check_path)
    print(json.dumps({"output": a.output, "mask": mask_path, "check": check_path,
                      "kept_model_pixels": round(cover, 4), "ecc": cc, "colour_drift": round(drift, 3),
                      "faces_protected": len(faces), "warnings": warnings}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
