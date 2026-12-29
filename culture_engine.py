# -*- coding: utf-8 -*-
"""英歌文化问答、AR 识别卡与讲解检索。"""

from __future__ import annotations

import re
from pathlib import Path

import cv2
import numpy as np

from culture_kb import AR_CARDS, NODE_BY_ID, NODES, QA_BANK, graph_payload
from culture_materials import ARTICLES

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


# 通用疑问词和地名不能单独决定答案，例如“为什么”并不等于问队形。
_WEAK = {"为什么", "这么多", "变化", "不同", "区别", "含义", "潮汕", "英歌", "英歌舞",
         "普宁", "潮阳", "甲子", "陆丰", "汕头", "揭阳", "汕尾"}
_FAQS = [*QA_BANK, *ARTICLES]


def _terms(text):
    return re.sub(r"[^\w]", "", text.lower()).replace("锤", "槌").replace("女孩", "女生")


def _find_answer(query):
    ranked = []
    for item in _FAQS:
        title = _terms(item["q"])
        if query == title:
            return item, []
        keys = {_terms(word) for word in item["keys"]} - _WEAK
        score = sum(len(k) for k in keys if k and k in query)
        if score:
            ranked.append((score, item))
    if ranked:
        return max(ranked, key=lambda pair: pair[0])[1], []

    # 只按已知名称、别名和主题检索，避免把整句中的“英歌舞”当万能答案。
    hits = []
    for node in NODES:
        terms = [node["name"], *node.get("aliases", []), *node.get("tags", [])]
        matches = [t for t in map(_terms, terms) if t in query and len(t) > 1]
        if not matches:
            continue
        if node["id"] == "yingge" and not re.fullmatch(
                r"(请问|介绍一下|什么是|介绍|说说|讲讲|帮我介绍一下)?(潮汕)?(英歌舞?|唱英歌|鹰歌|中华战舞|秧歌)(是什么|简介|是啥|吧|吗|呢)?", query):
            continue
        score = max(map(len, matches)) + (3 if _terms(node["name"]) in query else 0)
        hits.append((score, node))
    hits.sort(key=lambda pair: -pair[0])
    return None, [node for _, node in hits[:4]]


def answer_question(question: str, history=()):
    """在本机命中一个可直接阅读的答案，在线时复用相同材料。"""
    q = _terms(question)
    best, hits = _find_answer(q)
    if not best and not hits and history and re.match(r"^(那|它|他|她|这个|还有|具体|再讲|详细|什么时候|哪年)", q):
        best, hits = _find_answer(_terms(history[-1]["question"]))
    if best:
        answer = best["a"]
        matched = best["q"]
        sources = best.get("sources", [])
        hits = [NODE_BY_ID[n] for n in best["nodes"]]
    elif hits:
        answer = hits[0]["detail"]
        matched = hits[0]["name"]
        sources = []
    else:
        answer = "本地资料暂时没有这个问题的答案。可以换个问法，或从「大家常问」里选一个问题。"
        matched, sources = None, []
    return {"ok": True, "answer": answer, "matched": matched, "mode": "local",
            "related": hits, "sources": sources, "notice": ""}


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
    payload["qa_examples"].extend(item["q"] for item in ARTICLES)
    payload["cards"] = ensure_ar_cards()
    return payload
