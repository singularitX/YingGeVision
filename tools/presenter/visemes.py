"""Render the presenter's speech poses with the original camera, jaw and expression."""

import json

import cv2
import numpy as np
from body import head, render
from head import Head, blink, interp, session
from lips import base, fps

# Ratio supplied to the lip retargeter, weight of its 3D displacement, rounding.
# 1–6 relaxed to wide, 7–12 pursed to open. 0 is the matching neutral expression.
SHAPES = [
    (0.78, 0.072, 0),
    (0.78, 0.153, 0),
    (1.1, 0.177, 0),
    (1.1, 0.236, 0),
    (1.1, 0.30, 0),
    (1.1, 0.374, 0),
    (1.8, 0, 0.48),
    (1.8, 0.032, 0.48),
    (1.8, 0.065, 0.45),
    (1.8, 0.10, 0.42),
    (1.8, 0.135, 0.4),
    (1.8, 0.17, 0.38),
]
STRIDE = 6
WIDTH, HEIGHT = 144, 120


def offsets(actor):
    retarget = session("lip_retargeter")
    for ratio, gain, rounding in SHAPES:
        shift = retarget(input=np.float32([list(actor.ref.flatten()) + [0.02, ratio]]))[0] * gain
        # Move lip corners and the forward axis separately from the jaw.
        amount = rounding * actor.scale.item()
        shift[0, 19, 1] += 0.005 * amount
        shift[0, 19, 2] += 0.022 * amount
        shift[0, 20, 2] -= 0.0018 * amount
        shift[0, 14, 1] += 0.015 * amount
        shift[0, 17, 1] -= 0.004 * amount
        shift[0, 20, 1] -= 0.007 * amount
        yield shift


def build_rest(motion):
    # Use the uncompressed head renders, before any MP4 colour conversion.
    rows = []
    for i in range(0, len(motion), STRIDE):
        x, y = np.rint(motion[i][:2]).astype(int)
        frame = render(i, head(i))
        rows.append(frame[y - 32 : y - 32 + HEIGHT, x - WIDTH // 2 : x + WIDTH // 2].copy())
    if not cv2.imwrite(str(base / "rest.webp"), np.vstack(rows), [cv2.IMWRITE_WEBP_QUALITY, 97]):
        raise OSError("rest.webp")


def build():
    actor = Head()
    shifts = list(offsets(actor))
    motion = json.loads((base / "motion.json").read_text())
    build_rest(motion)
    rows = []
    for i in range(0, len(motion), STRIDE):
        t = i / fps
        pitch, yaw, roll, smile, brow = interp(t)
        x, y = np.rint(motion[i][:2]).astype(int)
        row = []
        for shift in shifts:
            face = actor.render(pitch, yaw, roll, blink(t), smile, brow, shift)
            frame = render(i, cv2.resize(face, (640, 640), interpolation=cv2.INTER_CUBIC))
            row.append(frame[y - 32 : y - 32 + HEIGHT, x - WIDTH // 2 : x + WIDTH // 2].copy())
        rows.append(np.hstack(row))
        print(i, flush=True)
    if not cv2.imwrite(str(base / "speech.webp"), np.vstack(rows), [cv2.IMWRITE_WEBP_QUALITY, 97]):
        raise OSError("speech.webp")


if __name__ == "__main__":
    build()
