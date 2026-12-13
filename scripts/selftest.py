#!/usr/bin/env python3
"""Self-test for christmas-doodle: exercises all 12 looks, felt window composites,
and cross-platform restore_original.py."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

import cv2
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import make_doodle as md


def make_synthetic_photo(path: str, w=720, h=960):
    img = np.zeros((h, w, 3), np.uint8)
    # Warm gray elevator wall gradient with vertical seam lines (to verify fisheye curve!)
    for y in range(h):
        v = int(68 + 24 * (y / h))
        img[y, :] = (v + 6, v + 2, v - 2)
    for x in (w // 4, w // 2, 3 * w // 4):
        cv2.line(img, (x, 0), (x, h), (45, 43, 40), 3)
    # Stylized person silhouette (red sweater + dark jeans)
    cx = w // 2
    cv2.circle(img, (cx, int(h * 0.30)), int(w * 0.085), (218, 184, 162), -1)  # face
    cv2.ellipse(img, (cx, int(h * 0.25)), (int(w * 0.095), int(w * 0.055)), 0, 180, 360, (165, 28, 32), -1)  # hat
    cv2.rectangle(img, (cx - int(w * 0.14), int(h * 0.38)), (cx + int(w * 0.14), int(h * 0.62)), (185, 36, 32), -1)
    cv2.rectangle(img, (cx - int(w * 0.11), int(h * 0.62)), (cx - int(w * 0.01), int(h * 0.90)), (28, 34, 52), -1)
    cv2.rectangle(img, (cx + int(w * 0.01), int(h * 0.62)), (cx + int(w * 0.11), int(h * 0.90)), (28, 34, 52), -1)
    Image.fromarray(img).save(path)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        photo = os.path.join(tmp, "person.png")
        make_synthetic_photo(photo)
        orig = np.asarray(Image.open(photo).convert("RGB"), np.float32)

        for look in md.ALL_LOOKS:
            out = os.path.join(tmp, f"{look}.png")
            info = md.render(photo, out, look=look, no_spec=True)
            assert os.path.exists(out), f"missing output for {look}"
            res = np.asarray(Image.open(out).convert("RGB"), np.float32)
            assert res.shape == orig.shape, f"shape mismatch for {look}: {res.shape} != {orig.shape}"
            diff = float(np.abs(res - orig).mean())
            assert diff > 0.3, f"look {look} barely changed the image (diff={diff:.3f})"
            print(f"  OK  {look:<15} diff={diff:5.2f}  faces={info['faces']}")

        # Test hybrid --felt-mode accent_only & no_warp
        red_out = os.path.join(tmp, "red_window.png")
        red_acc = os.path.join(tmp, "red_accent.png")
        md.render(red_out, red_acc, look="red_window", felt_mode="accent_only", no_spec=True)
        assert os.path.exists(red_acc)
        felt_nw = os.path.join(tmp, "felt_nowarp.png")
        md.render(photo, felt_nw, look="felt_tree", felt_mode="no_warp", no_spec=True)
        assert os.path.exists(felt_nw)
        print(f"  OK  felt_modes       accent_only & no_warp")

        # Test auto look
        out_auto = os.path.join(tmp, "auto.png")
        info_auto = md.render(photo, out_auto, look="auto", no_spec=True)
        assert os.path.exists(out_auto)
        print(f"  OK  {'auto':<15} picked={info_auto['look']}")

        # Test 5-photo full-body --batch diversity (0 repeats, human_tree family <= 1!)
        batch_photos = []
        for idx in range(5):
            bp = os.path.join(tmp, f"fullbody_{idx}.png")
            make_synthetic_photo(bp)
            batch_photos.append(bp)
        batch_dir = os.path.join(tmp, "batch_out")
        cmd_b = [sys.executable, os.path.join(HERE, "make_doodle.py"),
                 "--batch", *batch_photos, "--out-dir", batch_dir, "--no-spec"]
        rb = subprocess.run(cmd_b, capture_output=True, text=True)
        assert rb.returncode == 0, f"--batch failed: {rb.stderr}"
        batch_looks = []
        for line in rb.stdout.splitlines():
            if "look=" in line:
                lk = line.split("look=")[1].split()[0].strip(",)")
                batch_looks.append(lk)
        assert len(batch_looks) == 5, f"expected 5 batch outputs, got {batch_looks}"
        assert len(set(batch_looks)) == 5, f"duplicate looks in 5-photo batch: {batch_looks}"
        ht_count = sum(1 for lk in batch_looks if md.LOOK_FAMILY.get(lk) == "human_tree")
        assert ht_count <= 1, f"too many human_tree looks ({ht_count}) in 5-photo batch: {batch_looks}"
        print(f"  OK  {'batch(5)':<15} looks={batch_looks} human_tree_count={ht_count}")

        # Test 5-photo --batch --include-felt guarantees BOTH red_window & felt_tree
        felt_dir = os.path.join(tmp, "batch_felt")
        cmd_bf = [sys.executable, os.path.join(HERE, "make_doodle.py"),
                  "--batch", *batch_photos, "--out-dir", felt_dir, "--include-felt", "--no-spec"]
        rbf = subprocess.run(cmd_bf, capture_output=True, text=True)
        assert rbf.returncode == 0, f"--batch --include-felt failed: {rbf.stderr}"
        bf_looks = [ln.split("look=")[1].split()[0].strip(",)") for ln in rbf.stdout.splitlines() if "look=" in ln]
        assert len(bf_looks) == 5 and len(set(bf_looks)) == 5, f"bad felt batch: {bf_looks}"
        assert "red_window" in bf_looks and "felt_tree" in bf_looks, f"missing felt windows: {bf_looks}"
        print(f"  OK  {'batch_felt(5)':<15} looks={bf_looks}")

        # Test cross-platform restore_original.py
        fake_ai = orig.copy()
        # Simulate slight color shift everywhere + bright red doodle in center-right
        fake_ai = np.clip(fake_ai + 12.0, 0, 255)
        fake_ai[200:260, 460:520] = (235, 30, 30)
        ai_path = os.path.join(tmp, "ai_edit.png")
        Image.fromarray(fake_ai.astype(np.uint8)).save(ai_path)
        restored_path = os.path.join(tmp, "restored.png")
        cmd = [sys.executable, os.path.join(HERE, "restore_original.py"), photo, ai_path, "-o", restored_path]
        r = subprocess.run(cmd, capture_output=True, text=True)
        assert r.returncode == 0, f"restore_original failed: {r.stderr}"
        rest = np.asarray(Image.open(restored_path).convert("RGB"), np.float32)
        bg_err = float(np.abs(rest[50:120, 50:120] - orig[50:120, 50:120]).mean())
        assert bg_err < 1.0, f"restore_original did not protect background: {bg_err}"
        print(f"  OK  restore_original  outside-mask error={bg_err:.2f}")

    print("\nALL OK")


if __name__ == "__main__":
    main()
