# -*- coding: utf-8 -*-
"""英歌文化问答、AR 识别卡与讲解检索。"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from culture_kb import AR_CARDS, NODE_BY_ID, NODES, QA_BANK, graph_payload

ROOT = Path(__file__).resolve().parent
CARD_DIR = ROOT / "static" / "ar"


def _norm(text: str) -> str:
    return "".join(ch for ch in (text or "").lower() if ch.strip())


def search_nodes(query: str, limit=8):
    q = _norm(query)
    scored = []
    for node in NODES:
        blob = _norm(node["name"] + node["summary"] + node["detail"] + "".join(node.get("aliases", [])) + "".join(node.get("tags", [])))
        score = 0
        if q and q in blob:
            score += 6
        for alias in [node["name"], *node.get("aliases", []), *node.get("tags", [])]:
            token = _norm(alias)
            if token and token in q:
                score += 4
        if score:
            scored.append((score, node))
    scored.sort(key=lambda x: (-x[0], x[1]["name"]))
    return [item[1] for item in scored[:limit]]


def answer_question(question: str):
    q = _norm(question)
    best = None
    best_score = 0
    for item in QA_BANK:
        score = 0
        if _norm(item["q"]) in q or q in _norm(item["q"]):
            score += 8
        for key in item["keys"]:
            if _norm(key) and _norm(key) in q:
                score += 2
        if score > best_score:
            best_score = score
            best = item
    hits = search_nodes(question, limit=4)
    if best and best_score >= 2:
        related = [NODE_BY_ID[nid] for nid in best["nodes"] if nid in NODE_BY_ID]
        return {
            "ok": True,
            "answer": best["a"],
            "matched": best["q"],
            "related": related,
            "mode": "知识图谱检索",
        }
    if hits:
        top = hits[0]
        extra = "；".join(n["name"] for n in hits[1:3])
        text = top["detail"]
        if extra:
            text += f" 还可继续了解：{extra}。"
        return {
            "ok": True,
            "answer": text,
            "matched": top["name"],
            "related": hits,
            "mode": "知识图谱检索",
        }
    return {
        "ok": True,
        "answer": "这个问题还可以再具体一些。你可以问：英歌舞为什么有这么多队形、不同地区有什么区别、头槌是谁、脸谱有什么含义。",
        "matched": None,
        "related": [NODE_BY_ID["yingge"], NODE_BY_ID["form_why"], NODE_BY_ID["school_puning"]],
        "mode": "知识图谱检索",
    }


def explain_script(node_id: str, lang="zh"):
    node = NODE_BY_ID.get(node_id) or NODE_BY_ID["yingge"]
    zh = f"我是英歌舞数字讲解员。今天介绍{node['name']}。{node['summary']}{node['detail']}"
    en = (
        f"I am a digital interpreter of Yingge Dance. Today we talk about {node['name']}. "
        f"{node['summary']} Yingge is a national intangible cultural heritage of the Chaoshan region."
    )
    dialect = (
        f"我是英歌舞数字讲解员。今旦来讲{node['name']}。"
        f"{node['summary']}英歌舞是阮潮汕人过年过节爱看的英歌舞，槌声一响，成阵人就精神起来。"
    )
    scripts = {
        "zh": {"label": "普通话", "voice": "zh-CN", "text": zh},
        "en": {"label": "English", "voice": "en-US", "text": en},
        "dialect": {"label": "潮汕话文稿", "voice": "zh-CN", "text": dialect, "note": "当前设备若无潮汕话语音，将以普通话朗读方言讲解稿。"},
    }
    return {"node": node, "script": scripts.get(lang, scripts["zh"]), "scripts": scripts}


def ensure_ar_cards():
    CARD_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for card in AR_CARDS:
        jpg = CARD_DIR / f"{card['id']}.jpg"
        png = CARD_DIR / f"{card['id']}.png"
        if jpg.exists():
            url = f"/static/ar/{card['id']}.jpg"
        elif png.exists():
            url = f"/static/ar/{card['id']}.png"
        else:
            raise FileNotFoundError(f"缺少真实脸谱卡图片：{card['id']}")
        paths.append({**card, "url": url})
    return paths


def _card_feature(image):
    small = cv2.resize(image, (64, 84))
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [24, 24], [0, 180, 0, 256])
    cv2.normalize(hist, hist)
    mean = small.mean(axis=(0, 1))
    return hist, mean


def scan_card(frame):
    ensure_ar_cards()
    if frame is None or frame.size == 0:
        return {"ok": False, "error": "空画面"}
    hist, mean = _card_feature(frame)
    best = None
    best_score = -1
    for card in AR_CARDS:
        path = CARD_DIR / f"{card['id']}.jpg"
        if not path.exists():
            path = CARD_DIR / f"{card['id']}.png"
        tmpl = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
        th, tm = _card_feature(tmpl)
        corr = float(cv2.compareHist(hist, th, cv2.HISTCMP_CORREL))
        dist = float(np.linalg.norm(mean - tm))
        score = corr * 0.72 + max(0.0, 1.0 - dist / 180.0) * 0.28
        if score > best_score:
            best_score = score
            best = card
    node = NODE_BY_ID.get(best["target"]) if best else None
    matched = best_score >= 0.42
    return {
        "ok": True,
        "matched": matched,
        "score": round(best_score, 3),
        "card": best,
        "node": node,
        "hint": "请把识别卡放到画面中央，保持光线均匀。" if not matched else f"已识别：{best['name']}",
    }


def culture_bundle():
    payload = graph_payload()
    payload["cards"] = ensure_ar_cards()
    return payload
