"""Render articulated shoulder, elbow and wrist rotations with a perspective camera."""

import ctypes
import json
import subprocess

import cv2
import numpy as np
from lips import base, work
from scipy.interpolate import CubicSpline
from scipy.spatial.transform import Rotation

cv2.setNumThreads(3)

src = cv2.imread(str(base / "achui.png"))
H, W = src.shape[:2]
outw, outh = 720, 900
scale = outw / W
f = 3600
cx, cy = W / 2, H / 2
mesh = ctypes.CDLL(str(work / "raster.dylib")).render
mesh.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_int] * 4
mesh.restype = None


def mask(poly, blur=1.4):
    a = np.zeros((H, W), np.uint8)
    cv2.fillPoly(a, [np.int32(poly)], 255, cv2.LINE_AA)
    return cv2.GaussianBlur(a, (0, 0), blur)


def unit(x):
    return np.clip(x, 0, 1)


def ease(x):
    x = unit(x)
    return x * x * (3 - 2 * x)


def world(x, y, z):
    return np.stack([(x - cx) * (1 - z / f), (y - cy) * (1 - z / f), z], axis=-1)


def project(P):
    return (P[..., :2] / (1 - P[..., 2:] / f) + np.array([cx, cy])) * scale


def rot(P, center, angles):
    return (P - center) @ Rotation.from_euler("xyz", angles, degrees=True).as_matrix().T + center


def skin(P, Q, factor):
    return P + factor[..., None] * (Q - P)


class Layer:
    def __init__(self, alpha, depth, motion, tex=src):
        self.motion = motion
        x, y, w, h = cv2.boundingRect(alpha)
        v, u = np.mgrid[y - 9 : y + h + 18 : 7, x - 9 : x + w + 18 : 7]
        self.u, self.v = u, v
        self.P = world(u, v, depth(u, v))
        self.tex = np.dstack([tex, alpha])

    def render(self, dst, q):
        P = self.motion(self.P, self.u, self.v, q)
        xy = project(P)
        x, y, w, h = cv2.boundingRect(xy.astype("f").reshape(-1, 2))
        x, y = max(0, x), max(0, y)
        w = min(w + 4, outw - x)
        h = min(h + 4, outh - y)
        grid = np.ascontiguousarray(np.dstack([xy - [x, y], f - P[..., 2], self.u, self.v]), "f")
        uv = np.full((h, w, 2), -100, "f")
        mesh(uv.ctypes.data, grid.ctypes.data, grid.shape[1], grid.shape[0], w, h)
        crop = cv2.remap(self.tex, uv, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        crop[uv[..., 0] < 0, 3] = 0
        region = dst[y : y + h, x : x + w]
        a = crop[:, :, 3:].astype("f") / 255
        region[:] = (region * (1 - a) + a * crop[:, :, :3] + 0.5).astype("uint8")


# Material boundaries traced in the neutral camera view.
R = [
    (265, 671),
    (251, 687),
    (228, 750),
    (215, 822),
    (206, 904),
    (204, 944),
    (199, 1041),
    (197, 1105),
    (209, 1149),
    (233, 1161),
    (258, 1164),
    (289, 1157),
    (316, 1143),
    (332, 1117),
    (344, 1020),
    (348, 912),
    (332, 830),
    (299, 725),
]
L = [
    (882, 654),
    (900, 668),
    (924, 736),
    (943, 826),
    (955, 920),
    (968, 991),
    (993, 1040),
    (1007, 1060),
    (1007, 1096),
    (992, 1135),
    (957, 1154),
    (922, 1172),
    (882, 1162),
    (858, 1130),
    (860, 1075),
    (855, 1062),
    (833, 1040),
    (816, 992),
    (822, 884),
    (846, 781),
]
RH = [
    (253, 1028),
    (245, 1007),
    (226, 973),
    (208, 950),
    (171, 928),
    (143, 913),
    (129, 897),
    (113, 890),
    (103, 891),
    (97, 896),
    (97, 906),
    (106, 920),
    (132, 943),
    (144, 956),
    (130, 956),
    (93, 949),
    (72, 948),
    (63, 953),
    (61, 960),
    (66, 966),
    (93, 981),
    (113, 1005),
    (119, 1013),
    (134, 1018),
    (146, 1030),
    (170, 1041),
    (166, 1060),
    (155, 1129),
    (158, 1161),
    (169, 1191),
    (188, 1205),
    (215, 1210),
    (247, 1201),
    (280, 1186),
    (307, 1174),
    (326, 1155),
    (329, 1110),
    (307, 1072),
    (283, 1047),
]
LH = [
    (811, 1106),
    (776, 1115),
    (753, 1128),
    (730, 1123),
    (694, 1100),
    (680, 1096),
    (647, 1098),
    (604, 1102),
    (591, 1108),
    (590, 1118),
    (598, 1127),
    (622, 1133),
    (655, 1132),
    (676, 1138),
    (654, 1156),
    (622, 1171),
    (602, 1175),
    (573, 1165),
    (549, 1162),
    (530, 1154),
    (520, 1155),
    (516, 1162),
    (526, 1175),
    (524, 1181),
    (540, 1205),
    (555, 1224),
    (580, 1238),
    (617, 1245),
    (652, 1243),
    (712, 1220),
    (752, 1209),
    (776, 1267),
    (787, 1290),
    (802, 1301),
    (820, 1297),
    (843, 1273),
    (888, 1237),
    (965, 1158),
    (992, 1136),
    (1006, 1102),
    (1007, 1069),
    (967, 1056),
    (890, 1052),
    (853, 1061),
    (836, 1074),
]
# Fill the hidden jacket and sleeve surfaces using nearby matching cloth UVs.
torso = src.copy()


def fabric(img, area, vshift):
    a = mask(area, 2.2)[:, :, None].astype("f") / 255
    img[:] = np.uint8(a * np.roll(img, vshift, axis=0) * 0.9 + (1 - a) * img)


fabric(torso, [(486, 1073), (793, 1073), (834, 1290), (492, 1271)], 254)
for row in range(1020, 1326):
    blend = ease((row - 1020) / 73) * (1 - ease((row - 1292) / 34))
    patch = cv2.resize(src[889 + abs(row % 228 - 114) : 890 + abs(row % 228 - 114), 552:785], (410, 1))[0]
    factor = blend * ease((np.arange(410)[:, None]) / 78) * 0.96
    torso[row, 445:855] = np.uint8(torso[row, 445:855] * (1 - factor) + patch * factor * 0.85)

# Shadow beneath the forearms.
yy, xx = np.mgrid[:H, :W]
shade = np.exp(-((xx - 699) ** 2 / 73000 + (yy - 1180) ** 2 / 11000))
torso[:] = np.uint8(torso * (1 - shade[:, :, None] * 0.22))
sleeves = src.copy()
for row in range(864, 1180):
    amt = ease((row - 864) / 87)
    patch = cv2.resize(src[830 + abs(row % 144 - 72) : 831 + abs(row % 144 - 72), 222:339], (167, 1))[0]
    sleeves[row, 183:350] = np.uint8(
        (1 - amt) * src[row, 183:350] + amt * patch * (1 - 0.40 * ease((row - 867) / 124))
    )
# Unoccluded wood slats and wall texture, projected onto the cyclorama.
bg = src.copy()
for row in range(H):
    k = unit((row - 477) / 470)
    matte = np.array([164, 187, 207]) * (1 - k) + k * np.array([134, 153, 175])
    blend = ease((row - 484) / 340) * ease((xx[row] - 844) / 119)
    wall = (1 - blend[:, None]) * matte + blend[:, None] * src[231 + (row % 324)]
    if row > 489:
        wall[914:] = src[231 + (row % 324), 914:]
    x = xx[row]
    side = ease((x - 300) / 120) * ease((841 - x) / 155) * ease((row - 18) / 228)
    a = np.maximum(side, ease((row - 450) / 189) * ease((x - 73) / 169))
    a = np.maximum(a, ease((row - 717) / 159))
    bg[row] = np.uint8(a[:, None] * wall + src[row] * (1 - a[:, None]))
bg = cv2.resize(cv2.GaussianBlur(bg, (0, 0), 6), (outw, outh))
torsoAlpha = mask(
    [
        (372, 73),
        (746, 73),
        (785, 515),
        (711, 599),
        (762, 613),
        (815, 622),
        (861, 637),
        (887, 655),
        (899, 685),
        (870, 850),
        (818, 1000),
        (805, 1053),
        (803, 1111),
        (792, 1190),
        (813, 1253),
        (832, 1290),
        (857, 1348),
        (864, 1402),
        (289, 1402),
        (295, 1369),
        (302, 1320),
        (321, 1251),
        (333, 1186),
        (337, 1139),
        (343, 1023),
        (313, 866),
        (259, 697),
        (264, 670),
        (298, 651),
        (356, 634),
        (421, 613),
        (461, 591),
        (350, 527),
    ],
    2,
)
# Use the original backdrop around the moving head, with a soft perimeter.
neck = mask([(334, 25), (800, 25), (784, 480), (680, 554), (658, 597), (481, 597), (454, 540), (336, 475)], 36)
torsoAlpha[:528, :] = neck[:528]
torsoAlpha[510:609] = np.maximum(
    neck[510:609],
    mask([(420, 467), (712, 467), (655, 561), (697, 600), (697, 611), (430, 611), (476, 577)], 13)[510:609],
)
torsoAlpha[580:624] = np.maximum(
    torsoAlpha[580:624],
    mask([(475, 574), (657, 574), (713, 620), (720, 660), (386, 667), (410, 614)], 5)[580:624],
)
torsoAlpha[528:610] = np.maximum(
    torsoAlpha[528:610],
    mask([(490, 477), (657, 477), (661, 526), (705, 602), (448, 602), (482, 529)], 3)[528:610],
)
# Keep the seam from collar to shoulder continuous behind the jaw.
torsoAlpha[543:641] = np.maximum(
    torsoAlpha[543:641],
    mask(
        [
            (481, 531),
            (662, 531),
            (687, 588),
            (714, 603),
            (797, 624),
            (808, 651),
            (356, 651),
            (386, 625),
            (459, 590),
        ],
        1.6,
    )[543:641],
)


def torsoMotion(P, u, v, q):
    sway, breathe, tilt = q[:3]
    r = rot(P, [0, 645, 0], [0, tilt * 0.7, tilt])
    a = ease((1500 - v) / 750)
    r[..., 0] += sway * a
    r[..., 1] += breathe * ease((1450 - v) / 650)
    return r


body = Layer(torsoAlpha, lambda u, v: 65 - (u - 564) ** 2 * 0.0007, torsoMotion, torso)
layers = [body]


def arm(right):
    sx, sy = (282, 700) if right else (874, 694)
    ex, ey = (247, 1115) if right else (921, 1086)
    wx, wy = (218, 1055) if right else (768, 1169)
    shoulder = world(sx, sy, 0)
    elbow = world(ex, ey, 44)
    wrist = world(wx, wy, 378)

    def armMotion(P, u, v, q):
        # Skeleton ordering is wrist, elbow, shoulder, torso.
        lift, spread, flex = q[3:6] if right else q[6:9]
        if right:
            wristWeight = ease((1095 - v) / 85)
            elbowWeight = 0.84 + 0.16 * ease((344 - u) / 94)
        else:
            wristWeight = ease((831 - u) / 112)
            elbowWeight = 0.6 + 0.4 * ease((993 - u) / 186)
        P = skin(P, rot(P, wrist, [flex, flex * 0.33, flex * 0.65]), wristWeight)
        P = skin(P, rot(P, elbow, [lift, spread, 0]), elbowWeight)
        return upperMotion(P, u, v, q)

    def upperMotion(P, u, v, q):
        lift, spread, flex = q[3:6] if right else q[6:9]
        side = 1 if right else -1
        P = skin(
            P, rot(P, shoulder, [lift * 0.17, 0, side * lift * 0.09 - spread * 0.19]), ease((v - 676) / 340)
        )
        return torsoMotion(P, u, v, q)

    def depth(u, v):
        # Local radii of the forearm and palm + forward extension from elbow.
        if right:
            return 55 + 315 * unit((368 - u + 0.14 * (1042 - v)) / 105) + 63 * ease((1064 - v) / 126)
        return 44 + 334 * unit((994 - u) / 226) + 68 * ease((767 - u) / 226)

    layers.append(Layer(mask(R if right else L), lambda u, v: 44 * ease((v - sy) / 390), upperMotion, sleeves))
    layers.append(Layer(mask(RH if right else LH, 0.95), depth, armMotion))


arm(True)
arm(False)
# Breathing and asymmetric beats, angles in degrees.
keys = np.array(
    [
        [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
        [0.35, -2, -3, -0.3, 6, 2, 2, 1, 0, 0],
        [0.8, 0, 2, 0.1, 1, 3, 5, 1, -1, 2],
        [1.6, 6, 1, 0.45, -5, 7, 2, 6, 2, -4],
        [2.12, 10, -2, 0.6, -5, 6, 0, 10, 7, 4],
        [2.9, 6, 2, 0.4, -4, 8, -5, 4, 3, 1],
        [3.28, 0, -2, -0.1, 8, 1, -6, 6, 0, 4],
        [3.66, -4, 0, -0.5, 5, 0, 0, 4, 0, 1],
        [4.06, -6, 2, -0.6, 10, -1, 3, 5, -3, 4],
        [4.83, -4, -4, -0.3, 0, 4, 5, 3, -4, -2],
        [5.42, 1, 1, 0.05, -7, 9, 5, 0, -4, -3],
        [6.15, 5, 2, 0.35, -3, 7, 0, 9, 2, 5],
        [6.62, 10, -1, 0.6, 3, 7, -4, 7, 3, 1],
        [7.1, 7, 0, 0.45, 6, 4, 2, 11, 7, 5],
        [7.59, 5, -1, 0.3, 2, 5, 1, 7, 6, 1],
        [8.28, 0, -3, 0.1, -4, 9, 2, 2, -2, -4],
        [9, -7, -1, -0.4, 1, 5, -4, 0, -5, -3],
        [9.47, -8, 2, -0.55, 9, 2, 1, 1, -4, 2],
        [9.91, -6, -1, -0.32, 6, 0, 0, 3, -3, 3],
        [10.4, -2, -3, 0.1, 2, 2, 5, 7, -1, 5],
        [11.1, 3, 1, 0.3, -4, 8, 0, 2, -5, 0],
        [11.6, 2, 1, 0.2, -3, 5, 0, 1, -3, -1],
        [12, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    ]
)
motion = CubicSpline(keys[:, 0], keys[:, 1:], bc_type="periodic")
y, x = np.mgrid[0:640, 0:640]
alpha = unit((1 - ((x - 320) / 306) ** 2 - ((y - 287) / 313) ** 2) * 4)[:, :, None]
alpha *= ease((572 - y) / 72)[:, :, None]


def head(i):
    return cv2.resize(
        cv2.imread(str(work / "heads" / ("%03d.png" % i))), (640, 640), interpolation=cv2.INTER_CUBIC
    )


def render(i, face):
    q = motion(i / 20)
    body.tex[41:681, 244:884, :3] = np.uint8(face * alpha + torso[41:681, 244:884] * (1 - alpha))
    frame = bg.copy()
    for layer in layers:
        layer.render(frame, q)
    return frame


def lips(frame):
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


points = np.float32([[(x, y)] for x in [337, 346, 356, 365, 373, 383, 392] for y in [275, 282, 288, 294]])


def track(frame, ref):
    curr, status, error = cv2.calcOpticalFlowPyrLK(ref, lips(frame), points, None, winSize=(23, 23), maxLevel=3)
    A, _ = cv2.estimateAffinePartial2D(points, curr, method=cv2.LMEDS)
    sc = np.hypot(*A[0, :2])
    angle = np.arctan2(A[1, 0], A[0, 0])
    x, y = A @ [365, 285, 1]
    return [x, y, np.clip(sc, 0.91, 1.13), angle]


if __name__ == "__main__":
    from scipy.ndimage import gaussian_filter1d

    enc = subprocess.Popen(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-s",
            "720x900",
            "-pix_fmt",
            "bgr24",
            "-r",
            "20",
            "-i",
            "-",
            "-c:v",
            "libx264",
            # RGB source values use sRGB. swscale converts BGR to limited-range
            # BT.601 YUV. Label both explicitly for consistent browser decoding.
            "-vf",
            "scale=out_color_matrix=bt601:out_range=tv",
            "-pix_fmt",
            "yuv420p",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "iec61966-2-1",
            "-colorspace",
            "smpte170m",
            "-threads",
            "4",
            "-crf",
            "15",
            "-g",
            "20",
            "-movflags",
            "+faststart+write_colr",
            str(base / "gestures.mp4"),
        ],
        stdin=subprocess.PIPE,
    )
    key = []
    for i in range(240):
        frame = render(i, head(i))
        if not i:
            ref = lips(frame)
        key.append(track(frame, ref))
        enc.stdin.write(frame.tobytes())
    enc.stdin.close()
    if enc.wait():
        raise RuntimeError("FFmpeg failed")
    key = gaussian_filter1d(key, 0.7, axis=0, mode="wrap").round(4)
    print(key.min(0), key.max(0))
    (base / "motion.json").write_text(json.dumps(key.tolist(), separators=(",", ":")) + "\n")
