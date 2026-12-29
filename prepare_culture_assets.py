# -*- coding: utf-8 -*-
"""把真实英歌照片裁成展陈卡片和角色图。"""

from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
PHOTOS = ROOT / "static" / "photos"
AR = ROOT / "static" / "ar"
ROLES = ROOT / "static" / "roles"


def load(name):
    path = PHOTOS / name
    img = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(path)
    return img


def save(path, img):
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 90])[1].tofile(str(path))


def crop(img, box):
    h, w = img.shape[:2]
    x1, y1, x2, y2 = box
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(w, x2), min(h, y2)
    return img[y1:y2, x1:x2].copy()


def fit(img, size=(480, 640)):
    tw, th = size
    h, w = img.shape[:2]
    scale = max(tw / w, th / h)
    nw, nh = int(w * scale), int(h * scale)
    resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)
    x = max(0, (nw - tw) // 2)
    y = max(0, (nh - th) // 2)
    return resized[y:y + th, x:x + tw]


def main():
    red = load("red_face.jpg")
    black = load("black_face.jpg")
    shiqian = load("shiqian.jpg")
    makeup = load("makeup.jpg")
    heroes = load("heroes.jpg")
    yingge1 = load("yingge1.jpg")
    luzhi = load("luzhishen.jpg")
    hero = load("hero.jpg")
    puning = load("puning.jpg")
    perform = load("perform.jpg")

    cards = {
        "card_touchui": fit(crop(red, (420, 180, 1750, 2100))),
        "card_likui": fit(crop(black, (620, 180, 1600, 1500))),
        "card_shiqian": fit(crop(shiqian, (280, 180, 1500, 2100))),
        "card_chui": fit(crop(black, (280, 980, 1750, 2100))),
        "card_costume": fit(crop(heroes, (280, 40, 1500, 1080))),
        "card_pattern": fit(crop(makeup, (1680, 2100, 3600, 4300))),
    }
    for name, img in cards.items():
        save(AR / f"{name}.jpg", img)
        old = AR / f"{name}.png"
        if old.exists():
            old.unlink()

    roles = {
        "role_touchui": fit(crop(red, (420, 180, 1750, 2100)), (540, 720)),
        "role_qinming": fit(crop(red, (420, 180, 1750, 2100)), (540, 720)),
        "role_guansheng": fit(crop(heroes, (280, 40, 1500, 1080)), (540, 720)),
        "role_erchui": fit(crop(black, (500, 120, 1700, 2000)), (540, 720)),
        "role_likui": fit(crop(black, (620, 180, 1600, 1500)), (540, 720)),
        "role_shiqian": fit(crop(shiqian, (280, 180, 1500, 2100)), (540, 720)),
        "role_luzhishen": fit(crop(luzhi, (420, 80, 1750, 2000)), (540, 720)),
        "role_wusong": fit(crop(hero, (40, 80, 900, 1080)), (540, 720)),
        "role_songjiang": fit(crop(perform, (80, 40, 980, 1080)), (540, 720)),
        "role_gongsunsheng": fit(crop(yingge1, (900, 700, 2100, 2300)), (540, 720)),
    }
    for name, img in roles.items():
        save(ROLES / f"{name}.jpg", img)

    save(ROOT / "static" / "photos" / "puning_show.jpg", puning)
    print("cards", len(cards), "roles", len(roles))


if __name__ == "__main__":
    main()
