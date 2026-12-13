"""Subject (person / pet) mask, used so doodles can pass *behind* the subject
(e.g. the back half of the crayon rings is hidden by the body, like ref 3).

Backends, in order: onnxruntime + bundled U^2-Net-p  ->  cv2.dnn + same model  ->  GrabCut.
The saliency map is restricted to the given subject boxes so background objects are ignored.
"""
from __future__ import annotations

import os

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(HERE, "u2netp.onnx")
_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)


def _u2net(rgb: np.ndarray, crop) -> np.ndarray | None:
    x0, y0, x1, y1 = crop
    im = rgb[y0:y1, x0:x1].astype(np.float32) / 255.0
    inp = ((cv2.resize(im, (320, 320), interpolation=cv2.INTER_AREA) - _MEAN) / _STD)
    inp = inp.transpose(2, 0, 1)[None].astype(np.float32)
    out = None
    try:
        import onnxruntime as ort  # noqa: WPS433
        sess = ort.InferenceSession(MODEL, providers=["CPUExecutionProvider"])
        out = sess.run(None, {sess.get_inputs()[0].name: inp})[0][0, 0]
    except Exception:
        try:
            net = cv2.dnn.readNetFromONNX(MODEL)
            net.setInput(inp)
            out = net.forward()[0, 0]
        except Exception:
            return None
    out = (out - out.min()) / (out.max() - out.min() + 1e-6)
    return cv2.resize(out, (x1 - x0, y1 - y0), interpolation=cv2.INTER_LINEAR)


def _grabcut(rgb, box):
    H, W = rgb.shape[:2]
    s = min(1.0, 640.0 / max(H, W))
    small = cv2.resize(rgb, (int(W * s), int(H * s))) if s < 1 else rgb.copy()
    x0, y0, x1, y1 = [int(v * s) for v in box]
    m = np.zeros(small.shape[:2], np.uint8)
    bg, fg = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    try:
        cv2.grabCut(cv2.cvtColor(small, cv2.COLOR_RGB2BGR), m, (x0, y0, max(2, x1 - x0), max(2, y1 - y0)),
                    bg, fg, 4, cv2.GC_INIT_WITH_RECT)
    except cv2.error:
        return None
    r = np.where((m == 1) | (m == 3), 1.0, 0.0).astype(np.float32)
    return cv2.resize(r, (W, H))


def subject_mask(rgb: np.ndarray, boxes, grow=0.04) -> np.ndarray:
    """float32 HxW in [0,1]; 1 = subject.  boxes: normalised [x0,y0,x1,y1] list."""
    H, W = rgb.shape[:2]
    mask = np.zeros((H, W), np.float32)
    if not boxes:
        return mask
    B = np.array(boxes, float)
    ux0, uy0 = max(0.0, B[:, 0].min() - 0.15), max(0.0, B[:, 1].min() - 0.15)
    ux1, uy1 = min(1.0, B[:, 2].max() + 0.15), min(1.0, B[:, 3].max() + 0.15)
    crop = (int(ux0 * W), int(uy0 * H), int(ux1 * W), int(uy1 * H))
    sal = _u2net(rgb, crop)
    if sal is not None:
        full = np.zeros((H, W), np.float32)
        full[crop[1]:crop[3], crop[0]:crop[2]] = sal
    else:
        px = [int(B[:, 0].min() * W), int(B[:, 1].min() * H), int(B[:, 2].max() * W), int(B[:, 3].max() * H)]
        full = _grabcut(rgb, px)
        if full is None:
            full = np.zeros((H, W), np.float32)
            for b in B:
                full[int(b[1] * H):int(b[3] * H), int(b[0] * W):int(b[2] * W)] = 1.0
    gate = np.zeros((H, W), np.float32)
    for b in B:
        gate[int(max(0, b[1] - grow) * H):int(min(1, b[3] + grow) * H),
             int(max(0, b[0] - grow) * W):int(min(1, b[2] + grow) * W)] = 1.0
    gate = cv2.GaussianBlur(gate, (0, 0), max(2, 0.01 * min(H, W)))
    mask = np.clip((full - 0.35) * 3.0, 0, 1) * gate
    mask = cv2.GaussianBlur(mask, (0, 0), max(0.8, 0.0015 * min(H, W)))
    return np.clip(mask, 0, 1).astype(np.float32)
