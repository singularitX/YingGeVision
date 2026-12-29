# -*- coding: utf-8 -*-
"""YOLO 多人骨骼检测 + 英歌舞动作评分引擎。"""

from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import torch
from ultralytics import YOLO

from standard_actions import ACTION_BY_ID, CORRECTION_BANK, SCORE_DIMS, STANDARD_SEQUENCE

ROOT = Path(__file__).resolve().parent
MODEL_CANDIDATES = [
    ROOT / "models" / "yolo11s-pose.pt",
    ROOT / "models" / "yolo11n-pose.pt",
    ROOT / "yolo11s-pose.pt",
    ROOT / "yolo11n-pose.pt",
]

SKELETON = [
    (5, 6), (5, 7), (7, 9), (6, 8), (8, 10),
    (5, 11), (6, 12), (11, 12),
    (11, 13), (13, 15), (12, 14), (14, 16),
    (0, 5), (0, 6),
]


def _dist(a, b):
    return float(math.hypot(a[0] - b[0], a[1] - b[1]))


def _angle(a, b, c):
    ba = np.array([a[0] - b[0], a[1] - b[1]], dtype=np.float32)
    bc = np.array([c[0] - b[0], c[1] - b[1]], dtype=np.float32)
    na, nc = np.linalg.norm(ba), np.linalg.norm(bc)
    if na < 1e-6 or nc < 1e-6:
        return 180.0
    cos = float(np.clip(np.dot(ba, bc) / (na * nc), -1.0, 1.0))
    return math.degrees(math.acos(cos))


def _valid(pt, thr=0.25):
    return pt is not None and pt[2] >= thr


def extract_features(kpts):
    """从 COCO-17 关键点提取与尺度无关的姿态特征。"""
    if kpts is None or len(kpts) < 17:
        return None
    ls, rs = kpts[5], kpts[6]
    lh, rh = kpts[11], kpts[12]
    if not (_valid(ls) and _valid(rs) and _valid(lh) and _valid(rh)):
        return None

    mid_sh = ((ls[0] + rs[0]) / 2, (ls[1] + rs[1]) / 2)
    mid_hip = ((lh[0] + rh[0]) / 2, (lh[1] + rh[1]) / 2)
    torso = max(_dist(mid_sh, mid_hip), 1.0)

    def height(pt):
        if not _valid(pt):
            return None
        return (mid_hip[1] - pt[1]) / torso

    lw, rw = kpts[9], kpts[10]
    lk, rk = kpts[13], kpts[14]
    la, ra = kpts[15], kpts[16]
    lw_h, rw_h = height(lw), height(rw)
    feat = {
        "lw_h": lw_h if lw_h is not None else 0.0,
        "rw_h": rw_h if rw_h is not None else 0.0,
        "arm_span": (_dist(lw, rw) / torso) if _valid(lw) and _valid(rw) else 0.8,
        "wrist_gap": (_dist(lw, rw) / torso) if _valid(lw) and _valid(rw) else 1.2,
        "stance": (_dist(la, ra) / torso) if _valid(la) and _valid(ra) else 0.6,
        "lknee": _angle(lh, lk, la) if _valid(lk) and _valid(la) else 170.0,
        "rknee": _angle(rh, rk, ra) if _valid(rk) and _valid(ra) else 170.0,
        "l_knee_h": height(lk) if height(lk) is not None else -0.7,
        "r_knee_h": height(rk) if height(rk) is not None else -0.7,
        "torso_lean": abs(mid_sh[0] - mid_hip[0]) / torso,
        "leg_len": 1.4,
        "vis": float(np.mean([p[2] for p in kpts[:17]])),
    }
    if _valid(la) and _valid(ra):
        ankle_y = (la[1] + ra[1]) / 2
        feat["leg_len"] = max((ankle_y - mid_hip[1]) / torso, 0.2)
    feat["min_knee"] = min(feat["lknee"], feat["rknee"])
    feat["knee_diff"] = abs(feat["lknee"] - feat["rknee"])
    feat["knee_lift"] = abs(feat["l_knee_h"] - feat["r_knee_h"])
    feat["sym_h"] = abs(feat["lw_h"] - feat["rw_h"])
    feat["arm_diff"] = abs(feat["lw_h"] - feat["rw_h"])
    feat["mid_hip"] = mid_hip
    feat["torso"] = torso
    return feat


def _range_score(value, lo, hi):
    if value is None:
        return 0.45
    if lo <= value <= hi:
        return 1.0
    span = max(hi - lo, 1e-3)
    if value < lo:
        return float(max(0.0, 1.0 - (lo - value) / (span * 0.85)))
    return float(max(0.0, 1.0 - (value - hi) / (span * 0.85)))


def score_against_action(feat, action):
    total_w, total_s = 0.0, 0.0
    detail = {}
    for key, (lo, hi) in action["targets"].items():
        w = float(action["weights"].get(key, 1.0))
        s = _range_score(feat.get(key), lo, hi)
        detail[key] = s
        total_w += w
        total_s += w * s
    score = total_s / max(total_w, 1e-6)
    return score, detail


def _keys_ok(action_id, feat):
    """标准动作必须满足对应关键几何条件，避免把过渡姿态硬套进九式。"""
    lw, rw = feat.get("lw_h", 0.0), feat.get("rw_h", 0.0)
    arm_diff = feat.get("arm_diff", 0.0)
    if action_id == "qishi":
        return feat.get("leg_len", 1.4) < 1.05 or (max(lw, rw) < 0.40 and feat.get("arm_span", 0) > 1.6)
    if action_id == "pingju":
        return min(lw, rw) > 0.50 and feat.get("arm_span", 0) > 1.8 and arm_diff < 0.45
    if action_id == "shangju":
        return min(lw, rw) > 1.15
    if action_id == "gongbu":
        return feat.get("stance", 0) > 1.15
    if action_id == "tidian":
        return feat.get("knee_lift", 0) > 0.12 and feat.get("leg_len", 1.4) > 1.00
    if action_id == "liao_you":
        return rw > lw and arm_diff > 0.80 and rw > 1.10
    if action_id == "liao_zuo":
        return lw > rw and arm_diff > 0.80 and lw > 1.10
    if action_id == "xiongji":
        return feat.get("wrist_gap", 2.0) < 0.85 and -0.15 < lw < 0.80 and -0.15 < rw < 0.80
    if action_id == "shoushi":
        return feat.get("stance", 1.0) < 0.55 and lw < 0.45 and rw < 0.45
    return False


def match_action(feat):
    ranked = []
    for action in STANDARD_SEQUENCE:
        score, detail = score_against_action(feat, action)
        ranked.append({"id": action["id"], "name": action["name"], "score": score, "detail": detail})
    ranked.sort(key=lambda x: x["score"], reverse=True)
    best = ranked[0]

    # 用教学视频中的关键几何关系做一次可解释校正，避免平举/上举、撩击/提膝互相混淆。
    lw, rw = feat.get("lw_h", 0.0), feat.get("rw_h", 0.0)
    arm_diff = feat.get("arm_diff", 0.0)
    prefer = None
    # 跪姿时踝点容易丢失，腿长会回到默认值，因此起势同时看腕高和开臂。
    if max(lw, rw) < 0.35 and feat.get("arm_span", 0) > 1.8:
        prefer = "qishi"
    elif feat.get("leg_len", 1.4) < 0.95 and feat.get("arm_span", 0) > 1.4:
        prefer = "qishi"
    elif min(lw, rw) > 1.20:
        prefer = "shangju"
    elif min(lw, rw) > 0.55 and feat.get("arm_span", 0) > 1.8 and arm_diff < 0.40:
        prefer = "pingju"
    elif feat.get("knee_lift", 0) > 0.12 and feat.get("leg_len", 1.4) > 1.00:
        prefer = "tidian"
    elif feat.get("stance", 0) > 1.20 and feat.get("leg_len", 1.4) < 1.55:
        prefer = "gongbu"
    elif arm_diff > 0.85 and max(lw, rw) > 1.15:
        prefer = "liao_zuo" if lw > rw else "liao_you"
    elif feat.get("wrist_gap", 2) < 0.70 and 0.05 < lw < 0.75 and 0.05 < rw < 0.75:
        prefer = "xiongji"
    elif feat.get("stance", 0) < 0.45 and lw < 0.40 and rw < 0.40:
        prefer = "shoushi"
    if prefer:
        best = next(x for x in ranked if x["id"] == prefer)
    elif not _keys_ok(best["id"], feat):
        near = ranked[0]
        return {"id": "other", "name": "过渡动作", "score": near["score"], "detail": near["detail"], "near": near}

    if best["score"] < 0.45:
        near = ranked[0]
        return {"id": "other", "name": "过渡动作", "score": near["score"], "detail": near["detail"], "near": near}
    return best


def corrections_for(feat, matched):
    action_id = matched["id"] if matched["id"] != "other" else matched.get("near", {}).get("id")
    if not action_id or action_id not in ACTION_BY_ID:
        return ["当前姿态与标准序列差距较大，建议先对照教学视频完成起势和撩击槌。"]
    action = ACTION_BY_ID[action_id]
    bank = CORRECTION_BANK.get(action_id, {})
    tips = []
    ranked = sorted(matched.get("detail", {}).items(), key=lambda kv: kv[1])
    for key, s in ranked:
        if s >= 0.72:
            continue
        tip = bank.get(key)
        if tip and tip not in tips:
            tips.append(tip)
        if len(tips) >= 3:
            break
    if not tips:
        tips.append(f"当前接近「{action['name']}」，可继续保持教学视频中的节奏与幅度。")
    return tips


class SimpleTracker:
    """轻量 IoU 跟踪，避免额外依赖 lap。"""

    def __init__(self, iou_thr=0.25, max_miss=12):
        self.iou_thr = iou_thr
        self.max_miss = max_miss
        self.next_id = 1
        self.tracks = {}

    @staticmethod
    def iou(a, b):
        x1, y1 = max(a[0], b[0]), max(a[1], b[1])
        x2, y2 = min(a[2], b[2]), min(a[3], b[3])
        inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
        area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
        area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
        union = area_a + area_b - inter
        return inter / union if union > 0 else 0.0

    def update(self, boxes):
        assigned = {}
        used_tracks, used_dets = set(), set()
        pairs = []
        for tid, tr in self.tracks.items():
            for i, box in enumerate(boxes):
                pairs.append((self.iou(tr["box"], box), tid, i))
        pairs.sort(reverse=True)
        for iou, tid, i in pairs:
            if iou < self.iou_thr or tid in used_tracks or i in used_dets:
                continue
            used_tracks.add(tid)
            used_dets.add(i)
            assigned[i] = tid
            self.tracks[tid]["box"] = boxes[i]
            self.tracks[tid]["miss"] = 0
        for i, box in enumerate(boxes):
            if i in assigned:
                continue
            tid = self.next_id
            self.next_id += 1
            self.tracks[tid] = {"box": box, "miss": 0}
            assigned[i] = tid
        for tid in list(self.tracks):
            if tid not in used_tracks and tid not in assigned.values():
                self.tracks[tid]["miss"] += 1
                if self.tracks[tid]["miss"] > self.max_miss:
                    del self.tracks[tid]
        return assigned



class PoseAnalyzer:
    def __init__(self):
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        model_path = next((p for p in MODEL_CANDIDATES if p.exists() and p.stat().st_size > 1_000_000), None)
        self.model_name = str(model_path) if model_path else "yolo11n-pose.pt"
        self.model = YOLO(self.model_name)
        self.model.to(self.device)

    def analyze_video(self, video_path, sample_fps=8.0, max_seconds=None, progress_cb=None):
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise RuntimeError(f"无法打开视频: {video_path}")
        src_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        duration = total / src_fps if src_fps else 0.0
        if max_seconds:
            duration = min(duration, max_seconds)
        step = max(int(round(src_fps / sample_fps)), 1)
        tracker = SimpleTracker()
        frames = []
        person_hist = defaultdict(list)
        idx = 0
        sampled = 0
        expect = max(int(duration * sample_fps), 1)

        while True:
            ok, frame = cap.read()
            if not ok:
                break
            t = idx / src_fps
            if max_seconds and t > max_seconds:
                break
            if idx % step != 0:
                idx += 1
                continue
            people = self.detect_frame(frame, tracker)
            for item in people:
                person_hist[int(item["id"])].append({"t": t, **item})
            frames.append({"t": round(t, 3), "people": people})
            sampled += 1
            idx += 1
            if progress_cb and sampled % 3 == 0:
                progress_cb(min(sampled / expect, 0.99), f"已分析 {sampled} 帧")

        cap.release()
        summary = self._summarize(person_hist, duration)
        if progress_cb:
            progress_cb(1.0, "分析完成")
        return {
            "video": Path(video_path).name,
            "width": width,
            "height": height,
            "fps": src_fps,
            "duration": round(duration, 2),
            "sample_fps": sample_fps,
            "model": Path(self.model_name).name,
            "device": self.device,
            "frames": frames,
            "people": summary,
            "standards": [
                {k: v for k, v in item.items() if k not in ("targets", "weights")}
                for item in STANDARD_SEQUENCE
            ],
        }

    def detect_frame(self, frame, tracker, min_ratio=0.07):
        height = frame.shape[0]
        results = self.model.predict(
            frame,
            verbose=False,
            device=self.device,
            conf=0.28,
            imgsz=768,
        )
        people = []
        boxes = []
        parsed = []
        if results:
            r0 = results[0]
            if r0.boxes is not None and r0.keypoints is not None and len(r0.boxes) > 0:
                xyxy = r0.boxes.xyxy.cpu().numpy()
                kpts = r0.keypoints.data.cpu().numpy()
                confs = r0.boxes.conf.cpu().numpy()
                for box, kp, conf in zip(xyxy, kpts, confs):
                    if conf < 0.28:
                        continue
                    bh = float(box[3] - box[1])
                    if bh < height * min_ratio:
                        continue
                    boxes.append(box.tolist())
                    parsed.append((box, kp, float(conf)))
        id_map = tracker.update(boxes)
        for i, (box, kp, conf) in enumerate(parsed):
            pid = id_map.get(i, i + 1)
            feat = extract_features(kp)
            matched = match_action(feat) if feat else {
                "id": "other", "name": "未完整识别", "score": 0.2, "detail": {}
            }
            tips = corrections_for(feat, matched) if feat else ["关键点不完整，建议全身入镜、减少遮挡。"]
            people.append({
                "id": int(pid),
                "box": [round(float(x), 1) for x in box],
                "conf": round(conf, 3),
                "kpts": [[round(float(p[0]), 1), round(float(p[1]), 1), round(float(p[2]), 3)] for p in kp],
                "action_id": matched["id"],
                "action": matched["name"],
                "pose_score": round(float(matched["score"]) * 100, 1),
                "tips": tips,
                "feat": {k: round(float(v), 3) for k, v in (feat or {}).items() if isinstance(v, (int, float, np.floating))},
            })
        return people

    def summarize_live(self, person_hist, duration):
        return self._summarize(person_hist, duration, min_frames=3, live=True)

    def _summarize(self, person_hist, duration, min_frames=8, live=False):
        people = []
        for pid, hist in person_hist.items():
            if len(hist) < min_frames:
                continue
            motion = self._motion_level(hist)
            sit_ratio = self._sit_ratio(hist)
            mean_h = float(np.mean([row["box"][3] - row["box"][1] for row in hist]))
            if live:
                role = "表演者" if sit_ratio < 0.55 and mean_h > 80 else "观众/陪练"
            else:
                role = "表演者" if motion >= 0.05 and sit_ratio < 0.42 and mean_h > 80 else "观众/陪练"
            dims = self._dimension_scores(hist, role)
            overall = round(
                0.34 * dims["pose"]
                + 0.18 * dims["upper"]
                + 0.16 * dims["lower"]
                + 0.12 * dims["coord"]
                + 0.12 * dims["complete"]
                + 0.08 * dims["stable"],
                1,
            )
            action_count = defaultdict(int)
            tips, keep_tips = [], []
            for row in hist:
                action_count[row["action"]] += 1
                for tip in row["tips"]:
                    bucket = keep_tips if tip.startswith("当前接近") else tips
                    if tip not in bucket:
                        bucket.append(tip)
            tips = (tips + keep_tips)[:4]
            top_actions = sorted(action_count.items(), key=lambda kv: kv[1], reverse=True)[:4]
            coverage = len([k for k, v in action_count.items() if k != "过渡动作" and k != "未完整识别"])
            people.append({
                "id": pid,
                "role": role,
                "frames": len(hist),
                "visible_ratio": round(len(hist) / max(duration * 8.0, 1), 3),
                "motion": round(motion, 4),
                "score": overall if role == "表演者" else round(overall * 0.72, 1),
                "dims": {k: round(v, 1) for k, v in dims.items()},
                "dim_labels": {key: label for key, label in SCORE_DIMS},
                "top_actions": [{"name": n, "count": c} for n, c in top_actions],
                "coverage": coverage,
                "tips": tips[:4] if role == "表演者" else ["该目标动作幅度较小或长时间坐姿，系统将其标为观众/陪练，评分仅供参考。"],
                "timeline": [
                    {"t": round(row["t"], 2), "action": row["action"], "score": row["pose_score"]}
                    for row in hist[:: max(len(hist) // 24, 1)]
                ],
            })
        people.sort(key=lambda p: (0 if p["role"] == "表演者" else 1, -p["frames"], -p["score"]))
        return people[:12]

    @staticmethod
    def _motion_level(hist):
        vals = []
        prev = None
        for row in hist:
            feat = row.get("feat") or {}
            cur = (feat.get("lw_h", 0.0), feat.get("rw_h", 0.0), feat.get("arm_span", 0.0))
            if prev is not None:
                vals.append(abs(cur[0] - prev[0]) + abs(cur[1] - prev[1]) + 0.5 * abs(cur[2] - prev[2]))
            prev = cur
        return float(np.mean(vals)) if vals else 0.0

    @staticmethod
    def _sit_ratio(hist):
        hits = 0
        for row in hist:
            feat = row.get("feat") or {}
            if feat.get("leg_len", 1.4) < 0.95 and feat.get("min_knee", 170) < 110:
                hits += 1
        return hits / max(len(hist), 1)

    @staticmethod
    def _dimension_scores(hist, role):
        pose_scores = [row["pose_score"] for row in hist]
        upper, lower, coord, stable = [], [], [], []
        seen = set()
        prev_box = None
        jitter = []
        for row in hist:
            feat = row.get("feat") or {}
            seen.add(row["action_id"])
            upper.append(min(100.0, 55 + 45 * (1.0 - min(abs(feat.get("lw_h", 0)) + abs(feat.get("rw_h", 0)), 2.2) / 4)))
            # Prefer matched pose score for upper/lower
            detail_score = row["pose_score"]
            upper[-1] = 0.45 * upper[-1] + 0.55 * detail_score
            stance = feat.get("stance", 0.6)
            knee = feat.get("min_knee", 170)
            lower.append(float(np.clip(100 - abs(stance - 0.85) * 28 - max(0, 95 - knee) * 0.15, 35, 98)))
            coord.append(float(np.clip(100 - feat.get("sym_h", 0.3) * 55, 30, 98)))
            if row["action_id"] in ("liao_you", "liao_zuo"):
                coord[-1] = float(np.clip(50 + feat.get("arm_diff", 0) * 40, 35, 98))
            if prev_box is not None:
                jitter.append(_dist(((prev_box[0] + prev_box[2]) / 2, (prev_box[1] + prev_box[3]) / 2),
                                    ((row["box"][0] + row["box"][2]) / 2, (row["box"][1] + row["box"][3]) / 2)))
            prev_box = row["box"]
        complete = min(100.0, 38 + 8.5 * len([x for x in seen if x not in ("other",)]))
        mean_jitter = float(np.mean(jitter)) if jitter else 8.0
        stable_score = float(np.clip(100 - mean_jitter * 0.35, 40, 98))
        if role != "表演者":
            complete *= 0.8
        return {
            "upper": float(np.mean(upper) if upper else 50),
            "lower": float(np.mean(lower) if lower else 50),
            "coord": float(np.mean(coord) if coord else 50),
            "complete": complete,
            "stable": stable_score,
            "pose": float(np.mean(pose_scores) if pose_scores else 50),
        }
