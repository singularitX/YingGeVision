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
from pathlib import Path

import cv2
import numpy as np
from flask import Flask, jsonify, request, send_from_directory
from werkzeug.serving import make_server

import deepseek_qa
from culture_engine import culture_bundle, explain_script, scan_card, search_nodes
from culture_kb import NODE_BY_ID, action_culture
from digital_human import CACHE as HUMAN_CACHE
from digital_human import speak as human_speak
from pose_engine import PoseAnalyzer, SimpleTracker
from standard_actions import STANDARD_SEQUENCE

ROOT = Path(__file__).resolve().parent
MEDIA = ROOT / "media"
UPLOADS = ROOT / "uploads"
CACHE = ROOT / "cache"
for folder in (MEDIA, UPLOADS, CACHE):
    folder.mkdir(exist_ok=True)

app = Flask(__name__, static_folder=str(ROOT / "static"), static_url_path="/static")
analyzer = None
analyzer_lock = threading.Lock()
jobs = {}
jobs_lock = threading.Lock()
prefer_video = {".mp4", ".webm", ".mov", ".avi"}
video_formats = prefer_video | {".m4v", ".mkv", ".wmv", ".mpeg", ".mpg", ".3gp", ".ts", ".ogv", ".flv"}
live_lock = threading.Lock()
live_state = {
    "active": False,
    "tracker": None,
    "hist": None,
    "started": 0.0,
    "frames": 0,
}


def get_analyzer():
    global analyzer
    with analyzer_lock:
        if analyzer is None:
            analyzer = PoseAnalyzer()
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
    order = {"教学视频.mp4": 0, "教学视频2.mp4": 1, "1.mp4": 2, "2.mp4": 3, "3.mp4": 4}
    items.sort(key=lambda x: (0 if x["kind"] == "sample" else 1, order.get(x["name"], 50), x["name"]))
    return items


def resolve_video(video_id: str) -> Path:
    if ":" not in video_id:
        raise FileNotFoundError(video_id)
    kind, name = video_id.split(":", 1)
    if kind not in {"sample", "upload"} or Path(name).name != name:
        raise FileNotFoundError(video_id)
    folder = MEDIA if kind == "sample" else UPLOADS
    path = (folder / name).resolve()
    if folder.resolve() not in path.parents and path != folder.resolve():
        raise FileNotFoundError(video_id)
    if not path.is_file() or path.suffix.lower() not in video_formats:
        raise FileNotFoundError(video_id)
    return path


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
        "videos": list_videos(),
        "standards": [
            {k: v for k, v in item.items() if k not in ("targets", "weights")}
            for item in STANDARD_SEQUENCE
        ],
        "algorithm": {
            "pose": "YOLO11-Pose",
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
def analyze():
    data = request.get_json(force=True, silent=True) or {}
    video_id = data.get("video_id")
    try:
        sample_fps = float(data.get("sample_fps") or 6)
        if not math.isfinite(sample_fps) or sample_fps <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "采样帧率必须是正数"}), 400
    force = bool(data.get("force"))
    try:
        path = resolve_video(video_id)
    except Exception:
        return jsonify({"ok": False, "error": "视频不存在"}), 404

    rate = str(int(sample_fps)) if sample_fps.is_integer() else str(sample_fps)
    cache_key = f"{path.stem}_{rate}_{path.stat().st_mtime_ns}.json"
    cache_path = CACHE / cache_key
    if cache_path.exists() and not force:
        try:
            result = json.loads(cache_path.read_text(encoding="utf-8"))
            if (isinstance(result, dict) and result.get("video") == path.name
                    and result.get("sample_fps") == sample_fps and result.get("frames")
                    and isinstance(result.get("people"), list)):
                return jsonify({"ok": True, "cached": True, "job_id": None, "result": result})
        except (OSError, ValueError):
            app.logger.warning("无法读取缓存，将重新分析 %s", path.name)

    job_id = uuid.uuid4().hex[:10]
    info = {"status": "running", "progress": 0.02, "message": "正在加载模型", "result": None, "error": None}
    with jobs_lock:
        jobs[job_id] = info

    def worker():
        try:
            engine = get_analyzer()

            def cb(p, msg):
                with jobs_lock:
                    info.update(progress=float(p), message=msg)

            with analyzer_lock:
                result = engine.analyze_video(path, sample_fps=sample_fps, progress_cb=cb)
            if not result["frames"]:
                raise RuntimeError("没有可分析的画面，请检查视频文件。")
            temporary = cache_path.with_suffix(f".{job_id}.tmp")
            temporary.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            temporary.replace(cache_path)
            with jobs_lock:
                info.update(status="done", progress=1.0, message="分析完成", result=result)
        except Exception as exc:
            with jobs_lock:
                info.update(status="error", error=str(exc), message=str(exc))
        finally:
            with jobs_lock:
                info["finished"] = time.monotonic()
                finished = sorted((v["finished"], k) for k, v in jobs.items() if "finished" in v)
                for _, key in finished[:-8]:
                    jobs.pop(key)

    threading.Thread(target=worker, daemon=True).start()
    return jsonify({"ok": True, "cached": False, "job_id": job_id})


def reset_live():
    live_state["active"] = True
    live_state["tracker"] = SimpleTracker()
    live_state["hist"] = {}
    live_state["started"] = time.time()
    live_state["frames"] = 0


@app.post("/api/live/start")
def live_start():
    with live_lock:
        reset_live()
    return jsonify({"ok": True})


@app.post("/api/live/stop")
def live_stop():
    with live_lock:
        live_state["active"] = False
        hist = live_state.get("hist") or {}
        duration = max(time.time() - float(live_state.get("started") or time.time()), 0.1)
        frames_done = live_state.get("frames", 0)
        live_state["hist"] = live_state["tracker"] = None
    engine = get_analyzer()
    people = engine.summarize_live(hist, duration) if hist else []
    return jsonify({"ok": True, "people": people, "frames": frames_done})


@app.post("/api/live/frame")
def live_frame():
    raw = request.get_data()
    if not raw:
        return jsonify({"ok": False, "error": "空帧"}), 400
    frame = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        return jsonify({"ok": False, "error": "无法解码画面"}), 400

    with live_lock:
        if not live_state["active"] or live_state["tracker"] is None:
            reset_live()
        tracker = live_state["tracker"]
        hist = live_state["hist"]
        started = live_state["started"]

    engine = get_analyzer()
    with analyzer_lock:
        people = engine.detect_frame(frame, tracker, min_ratio=0.08)

    now = time.time()
    t = now - started
    with live_lock:
        if not live_state["active"] or live_state["hist"] is not hist:
            return jsonify({"ok": False, "error": "实时会话已重置"}), 409
        for item in people:
            hist.setdefault(int(item["id"]), []).append({"t": t, **item})
        live_state["frames"] += 1
        frames_done = live_state["frames"]
        snapshot = {pid: list(rows) for pid, rows in hist.items()}

    summary = engine.summarize_live(snapshot, max(t, 0.1))
    current = []
    for item in people:
        current.append({
            "id": item["id"],
            "action": item["action"],
            "pose_score": item["pose_score"],
            "tips": item["tips"],
        })
    return jsonify({
        "ok": True,
        "width": int(frame.shape[1]),
        "height": int(frame.shape[0]),
        "t": round(t, 2),
        "frames": frames_done,
        "people": people,
        "summary": summary,
        "current": current,
    })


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
    return jsonify(deepseek_qa.ask(question.strip(), history, offline)), {"Cache-Control": "no-store"}


@app.get("/api/culture/explain")
def culture_explain():
    node_id = request.args.get("node") or "yingge"
    lang = request.args.get("lang") or "zh"
    return jsonify({"ok": True, **explain_script(node_id, lang)})


@app.post("/api/culture/speak")
def culture_speak():
    data = request.get_json(force=True, silent=True) or {}
    node_id = data.get("node") or "yingge"
    lang = data.get("lang") or "zh"
    packed = explain_script(node_id, lang)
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


@app.get("/api/job/<job_id>")
def job(job_id):
    with jobs_lock:
        info = jobs.get(job_id, {}).copy()
    if not info:
        return jsonify({"ok": False, "error": "任务不存在"}), 404
    payload = {k: info[k] for k in ("status", "progress", "message", "error")}
    if info["status"] == "done":
        payload["result"] = info["result"]
    payload["ok"] = True
    return jsonify(payload)


def main():
    host, port = "127.0.0.1", 7865
    url = f"http://{host}:{port}"
    with socket.socket() as probe:
        if probe.connect_ex((host, port)) == 0:
            raise SystemExit(f"端口 {port} 已被占用。若已启动，请直接访问 {url} ；否则请关闭占用端口的程序后重试。")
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
