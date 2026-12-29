# -*- coding: utf-8 -*-
"""英歌舞 AI 骨骼教学分析展示服务。"""

from __future__ import annotations

import json
import math
import socket
import threading
import time
import uuid
import webbrowser
from http.client import HTTPConnection, HTTPException
from pathlib import Path

import cv2
import numpy as np
from flask import Flask, Response, jsonify, request, send_from_directory
from werkzeug.serving import make_server

import deepseek_qa
from culture_engine import culture_bundle, explain_script, scan_card, search_nodes
from culture_kb import NODE_BY_ID, action_culture
from digital_human import CACHE as HUMAN_CACHE
from digital_human import speak as human_speak
from pose_engine import PoseAnalyzer, PracticeScores
from person_reid import PersonTracker, WEIGHTS
from standard_actions import STANDARD_SEQUENCE

ROOT = Path(__file__).resolve().parent
MEDIA = ROOT / "media"
UPLOADS = ROOT / "uploads"
for folder in (MEDIA, UPLOADS):
    folder.mkdir(exist_ok=True)

app = Flask(__name__, static_folder=str(ROOT / "static"), static_url_path="/static")
analyzer = None
analyzer_lock = threading.Lock()
prefer_video = {".mp4", ".webm", ".mov", ".avi"}
video_formats = prefer_video | {".m4v", ".mkv", ".wmv", ".mpeg", ".mpg", ".3gp", ".ts", ".ogv", ".flv"}
live_lock = threading.Lock()
live_sessions = {}


def get_analyzer():
    global analyzer
    with analyzer_lock:
        if analyzer is None:
            engine = PoseAnalyzer()
            engine.warmup()
            analyzer = engine
        return analyzer


def list_videos():
    items = []
    for folder, kind in ((MEDIA, "sample"), (UPLOADS, "upload")):
        if not folder.exists():
            continue
        for path in sorted(folder.glob("*")):
            if path.suffix.lower() in video_formats:
                items.append({
                    "id": f"{kind}:{path.name}",
                    "name": path.name,
                    "kind": kind,
                    "url": f"/files/{kind}/{path.name}",
                    "size": path.stat().st_size,
                })
    order = {"教学视频.mp4": 0, "1.mp4": 1, "2.mp4": 2, "3.mp4": 3}
    items.sort(key=lambda x: (0 if x["kind"] == "sample" else 1, order.get(x["name"], 50), x["name"]))
    return items


@app.get("/")
def home():
    return send_from_directory(ROOT, "index.html")


@app.get("/favicon.ico")
def favicon():
    return send_from_directory(ROOT / "static", "mask.svg")


@app.get("/culture")
def culture_page():
    return send_from_directory(ROOT, "culture.html")


@app.get("/files/<kind>/<path:name>")
def files(kind, name):
    folder = MEDIA if kind == "sample" else UPLOADS
    return send_from_directory(folder, name)


@app.get("/api/meta")
def meta():
    engine = None
    try:
        engine = get_analyzer()
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500
    return jsonify({
        "ok": True,
        "model": Path(engine.model_name).name,
        "device": engine.device,
        "image_size": engine.image_size,
        "videos": list_videos(),
        "standards": [
            {k: v for k, v in item.items() if k not in ("targets", "weights")}
            for item in STANDARD_SEQUENCE
        ],
        "algorithm": {
            "pose": "YOLO26L-Pose",
            "reid": WEIGHTS.name,
            "subjects": "YOLOE-26s",
            "reason": "可同时检测多人 17 个关节点，适合教学纠错与逐人评分。",
            "videomae": "VideoMAE 只能提取整段视频特征，无法给出关节角度和纠正建议，因此不作为本系统主算法。",
        },
    })


@app.post("/api/upload")
def upload():
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({"ok": False, "error": "未选择视频"}), 400
    suffix = Path(file.filename).suffix.lower() or ".mp4"
    if suffix not in video_formats:
        return jsonify({"ok": False, "error": "请选择视频文件，建议使用 MP4。"}), 400
    name = f"upload_{time.time_ns()}_{uuid.uuid4().hex[:6]}{suffix}"
    path = UPLOADS / name
    file.save(path)
    return jsonify({"ok": True, "video": {"id": f"upload:{name}", "name": file.filename, "url": f"/files/upload/{name}"}})


@app.post("/api/analyze")
def retired_batch():
    # 旧标签页不能再启动批处理，也不能读出旧分析文件。
    return jsonify(ok=False, error="已改为逐帧实时推理，请刷新页面后点击「开始实时分析」。"), 410


class LiveSession:
    def __init__(self, source):
        self.source = source
        self.tracker = PersonTracker()
        self.scores = PracticeScores()
        self.frames = 0
        self.touched = time.monotonic()
        self.lock = threading.Lock()


@app.after_request
def no_store_live(response):
    if request.path.startswith("/api/live/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/api/live/start")
def live_start():
    source = (request.get_json(silent=True) or {}).get("source", "camera")
    if source not in ("camera", "video"):
        return jsonify(ok=False, error="未知的练习来源"), 400
    session_id = uuid.uuid4().hex
    with live_lock:
        # 正常停止时直接释放。只回收意外断开后长时间未更新的会话。
        now = time.monotonic()
        for key, old in list(live_sessions.items()):
            if now - old.touched > 3600 and not old.lock.locked():
                live_sessions.pop(key)
        live_sessions[session_id] = LiveSession(source)
    return jsonify(ok=True, session_id=session_id)


@app.post("/api/live/stop")
def live_stop():
    with live_lock:
        state = live_sessions.pop(request.headers.get("X-Session-ID"), None)
    if state is None:
        return jsonify(ok=True, people=[], frames=0)
    with state.lock:
        return jsonify(ok=True, people=state.scores.summary(state.frames), frames=state.frames)


@app.post("/api/live/frame")
def live_frame():
    session_id = request.headers.get("X-Session-ID")
    with live_lock:
        state = live_sessions.get(session_id)
    if state is None:
        return jsonify(ok=False, error="本次练习已结束，请重新开始。"), 409
    try:
        stamp = float(request.headers.get("X-Frame-Time", 0))
        if not math.isfinite(stamp) or stamp < 0:
            raise ValueError
    except ValueError:
        return jsonify(ok=False, error="画面时间无效"), 400
    raw = request.get_data(cache=False)
    if not raw:
        return jsonify(ok=False, error="空帧"), 400
    frame = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        return jsonify(ok=False, error="无法解码画面"), 400
    # 同一个页面一次只允许一帧在途。拖动进度条后保留外观，跳过位置和抖动的跨段比较。
    if not state.lock.acquire(blocking=False):
        return jsonify(ok=False, error="上一帧尚未完成"), 429
    try:
        if request.headers.get("X-Seek") == "1":
            state.scores.discontinuity()
            state.tracker.discontinuity()
        started = time.monotonic()
        people = get_analyzer().detect_frame(frame, state.tracker, min_ratio=.08 if state.source == "camera" else .07)
        with live_lock:
            if live_sessions.get(session_id) is not state:
                return jsonify(ok=False, error="本次练习已结束。"), 409
        for item in people:
            state.scores.add(item)
        state.frames += 1
        state.touched = time.monotonic()
        return jsonify(
            ok=True, width=int(frame.shape[1]), height=int(frame.shape[0]), t=stamp,
            frames=state.frames, people=people, summary=state.scores.summary(state.frames),
            inference_ms=round((state.touched-started)*1000, 1),
        )
    finally:
        state.lock.release()


@app.get("/api/culture/graph")
def culture_graph():
    return jsonify({"ok": True, **culture_bundle()})


@app.get("/api/culture/node/<node_id>")
def culture_node(node_id):
    node = NODE_BY_ID.get(node_id)
    if not node:
        return jsonify({"ok": False, "error": "条目不存在"}), 404
    related = search_nodes(node["name"], limit=5)
    return jsonify({"ok": True, "node": node, "related": related})


@app.get("/api/culture/action/<action_id>")
def culture_action(action_id):
    role_id = request.args.get("role") or "role_touchui"
    return jsonify({"ok": True, **action_culture(action_id, role_id)})


@app.get("/api/culture/qa/status")
def culture_qa_status():
    return jsonify(deepseek_qa.status()), {"Cache-Control": "no-store"}


@app.post("/api/culture/ask")
def culture_ask():
    # 只接受本机同源 JSON，防止其他网页借本地服务发送付费请求。
    origin = request.headers.get("Origin")
    if (request.host.split(":")[0] not in {"127.0.0.1", "localhost"}
            or origin and origin != request.host_url.rstrip("/")):
        return jsonify(ok=False, error="请从本机教学网站提问。"), 403
    if not request.is_json:
        return jsonify(ok=False, error="请使用 JSON 发送问题。"), 415
    if (request.content_length or 0) > 65536:
        return jsonify(ok=False, error="对话过长，请清空后重试。"), 413
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(ok=False, error="请传入有效的对话。"), 400
    question = data.get("question")
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 500:
        return jsonify(ok=False, error="请输入 1 至 500 字的问题。"), 400
    offline, history = data.get("offline", False), data.get("history", [])
    if (not isinstance(offline, bool) or not isinstance(history, list) or len(history) > 4
            or any(not isinstance(turn, dict) or not isinstance(turn.get(k), str)
                   or not 1 <= len(turn[k]) <= size
                   for turn in history for k, size in (("question", 500), ("answer", 1500)))):
        return jsonify(ok=False, error="对话记录无效，请清空后重试。"), 400
    stream = data.get("stream", False)
    if not isinstance(stream, bool):
        return jsonify(ok=False, error="流式选项无效。"), 400
    if stream:
        return Response(deepseek_qa.stream_answer(question.strip(), history, offline),
                        mimetype="application/x-ndjson",
                        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})
    return jsonify(deepseek_qa.ask(question.strip(), history, offline)), {"Cache-Control": "no-store"}


@app.get("/api/culture/explain")
def culture_explain():
    node_id = request.args.get("node") or "yingge"
    lang = request.args.get("lang") or "zh"
    return jsonify({"ok": True, **explain_script(node_id, lang)})


@app.post("/api/culture/speak")
def culture_speak():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(ok=False, error="请选择讲解主题。"), 400
    node_id = data.get("node", "yingge")
    lang = data.get("lang", "zh")
    if not isinstance(node_id, str) or node_id not in NODE_BY_ID or lang not in ("zh", "dialect", "en"):
        return jsonify(ok=False, error="讲解主题或语言不存在。"), 400
    packed = explain_script(node_id, lang)
    # 讲解动画使用已对齐的本地语音。旧版头像接口仅供显式选择，不能代读方言。
    if data.get("presenter") != "legacy" or lang == "dialect":
        stem = ROOT / "static" / "human" / "voice" / lang / node_id
        try:
            track = json.loads(stem.with_suffix(".json").read_text(encoding="utf-8"))
            if (track["text"] != packed["script"]["text"] or not track.get("visemes")
                    or not stem.with_suffix(".mp3").is_file()
                    or not (ROOT / "static/human/speech.webp").is_file()):
                raise ValueError("asset mismatch")
        except (OSError, ValueError, KeyError):
            return jsonify(ok=False, error="此节语音或口型尚未更新，请先阅读讲解稿。"), 503
        url = f"/static/human/voice/{lang}/{node_id}"
        return jsonify(ok=True, mode="presenter", audio_url=url+".mp3", lips_url="/static/human/speech.webp",
                       video_url="/static/human/gestures.mp4", track=track, script=packed["script"],
                       node=packed["node"])
    try:
        result = human_speak(packed["script"]["text"], lang)
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500
    result.update({"node": packed["node"], "script": packed["script"]})
    return jsonify(result)


@app.get("/api/culture/human/audio/<name>")
def culture_human_audio(name):
    return send_from_directory(HUMAN_CACHE, name)


@app.get("/api/culture/human/video/<name>")
def culture_human_video(name):
    return send_from_directory(HUMAN_CACHE, name)


@app.post("/api/culture/scan")
def culture_scan():
    raw = request.get_data()
    if not raw:
        return jsonify({"ok": False, "error": "空帧"}), 400
    frame = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    return jsonify(scan_card(frame))


def is_our_site(host, port):
    """直接对照当前项目的首页，避免打开占用同一端口的其他程序。"""
    conn = HTTPConnection(host, port, timeout=3)
    try:
        expected = (ROOT / "index.html").read_bytes()
        conn.request("GET", "/")
        res = conn.getresponse()
        return res.status == 200 and res.read(len(expected) + 1) == expected
    except (OSError, HTTPException):
        return False
    finally:
        conn.close()


def main():
    host, port = "127.0.0.1", 7865
    url = f"http://{host}:{port}"
    with socket.socket() as probe:
        if probe.connect_ex((host, port)) == 0:
            if is_our_site(host, port):
                print(f"网站已启动，正在打开 {url}")
                if not webbrowser.open(url):
                    raise SystemExit(f"未能自动打开浏览器，请手动访问 {url}")
                return
            raise SystemExit(f"端口 {port} 已被占用，未能确认是本站。请检查占用端口的程序。")
    deepseek_qa.startup_check()
    print("正在准备 YOLO 姿态模型...")
    engine = get_analyzer()
    print(f"模型 {Path(engine.model_name).name}  |  设备 {engine.device}")
    with make_server(host, port, app, threaded=True) as server:
        print(f"服务已就绪，请访问 {url} ，按 Ctrl+C 退出。", flush=True)
        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
        server.serve_forever()


if __name__ == "__main__":
    main()
