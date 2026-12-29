import math

import cv2
import numpy as np
from lips import base, model, work
from scipy.interpolate import CubicSpline
from scipy.spatial.transform import Rotation


def rot(p, y, r):
    return Rotation.from_euler("xyz", [p, y, r], degrees=True).as_matrix().astype("f")


def session(name):
    s = model(name)
    return lambda **kw: s.run(None, kw)


class Head:
    def __init__(self):
        self.gen = session("generator")
        self.st = session("stitcher")
        self.eye = session("eye_retargeter")
        img = cv2.imread(str(base / "achui.png"))[41:681, 244:884]
        self.img = img
        x = (
            cv2.resize(img, (256, 256), interpolation=cv2.INTER_AREA)[:, :, ::-1]
            .transpose(2, 0, 1)[None]
            .astype("f")
            / 255
        )
        self.vol = session("feature_extractor")(input=x)[0]
        p, y, r, self.scale, self.trans, self.exp, self.k = session("motion_extractor")(input=x)
        self.angles = np.array([p, y, r])
        self.ref = self.scale * (self.k @ rot(p, y, r).T + self.exp) + self.trans
        self.blink = self.eye(input=np.float32([list(self.ref.flatten()) + [0.36, 0.36, 0]]))[0]
        print(self.angles, self.scale, self.trans)

    def render(self, p=0, y=0, r=0, blink=0, smile=0, brow=0, speech=0):
        d = self.exp.copy()
        d[0, [3, 7], 1] -= smile * 0.004
        d[0, 14, 1] -= 0.015 * smile
        d[0, 17, 1] += 0.008 * smile
        d[0, 20, 1] -= 0.007 * smile
        d[0, 1, 1] += 0.012 * brow
        d[0, 2, 1] -= 0.016 * brow
        d[0, [11, 15], 0] -= y * 0.00052
        q = self.scale * (self.k @ rot(*(self.angles + [p, y, r])).T + d) + self.trans + self.blink * blink
        q = self.st(source=q + speech, target=self.ref)[0]
        out = self.gen(feature_volume=self.vol, source=q, target=self.ref)[0]
        return (out[0].transpose(1, 2, 0)[:, :, ::-1].clip(0, 1) * 255).astype("uint8")


k = np.array(
    [
        # seconds, pitch, yaw, roll, smile, brows
        [0, 0, 0, 0, 0.12, 0.1],
        [0.32, -1.6, 0.6, 1, 0.32, 0.24],
        [0.68, 2, 0.4, 0.3, 0.42, 0.25],
        [1.02, 0.6, -0.6, -0.5, 0.48, 0.21],
        [1.9, -0.3, -3, -1.7, 0.16, 0.12],
        [2.25, 1.9, -4, -2.2, 0.04, 0.08],
        [2.6, 1.2, -3, -1.8, -0.13, 0],
        [3.1, -1, 1, 0.3, -0.12, 0.3],
        [3.8, 0, 1.8, 1, -0.22, 0.17],
        [4.2, 1.1, 2, 1, -0.16, 0.13],
        [4.7, 0.7, 1, 0, -0.12, 0.08],
        [5.1, 2.6, 0.1, -0.2, -0.14, -0.08],
        [5.4, -1.1, -0.8, 0, 0.11, 0.2],
        [6.35, -0.65, -2, 2, 0.19, 0.26],
        [6.8, 1, 2, 2.4, 0.14, 0.14],
        [7.3, 2.1, 4.8, 2, 0, 0.06],
        [7.7, 1.7, 3.3, 1.5, -0.12, 0.02],
        [8.15, 0.3, 0.1, -0.9, 0.04, 0.2],
        [8.6, 0.2, -1.8, -1.8, 0.2, 0.35],
        [9.1, -0.7, -0.7, -2, 0.27, 0.14],
        [9.5, 1.25, -0.1, -0.3, 0.17, 0.06],
        [10, 0, 1.3, 0.6, 0.01, 0.22],
        [10.6, -0.4, 1, 0.5, 0.12, 0.2],
        [11, 1.85, 0.55, -0.3, 0.26, 0.06],
        [11.43, 0.7, -0.3, -0.8, 0.28, 0.08],
        [12, 0, 0, 0, 0.12, 0.1],
    ]
)
interp = CubicSpline(k[:, 0], k[:, 1:], bc_type="periodic")


def blink(t):
    return max(math.exp(-(((t - x) / (0.056 if t < x else 0.091)) ** 2)) for x in [0.65, 3.85, 6.95, 9.4, 11.1])


if __name__ == "__main__":
    m = Head()
    dest = work / "heads"
    dest.mkdir(exist_ok=True)
    for i in range(240):
        f = dest / f"{i:03d}.png"

        t = i / 20
        p, y, r, s, b = interp(t)
        img = m.render(p, y, r, blink(t), s, b)
        cv2.imwrite(str(f), img)
        if i % 10 == 0:
            print(i, flush=True)
