# -*- coding: utf-8 -*-
"""YOLO 多人骨骼检测 + 英歌舞动作评分引擎。"""

from __future__ import annotations

import math
import threading
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import torch
from ultralytics import YOLO

from person_reid import AppearanceEncoder, PersonTracker
from subject_detection import SubjectDetector
from standard_actions import ACTION_BY_ID, CORRECTION_BANK, SCORE_DIMS, STANDARD_SEQUENCE

ROOT = Path(__file__).resolve().parent
POSE_MODEL = ROOT / "models" / "yolo26l-pose.pt"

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


class PoseAnalyzer:
    def __init__(self):
        self.device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
        if not POSE_MODEL.is_file():
            raise FileNotFoundError(f"缺少姿态模型 {POSE_MODEL.name}")
        self.model_name = str(POSE_MODEL)
        self.image_size = 640 if self.device == "cpu" else 896
        self.model = YOLO(self.model_name)
        self.model.to(self.device)
        self.reid = AppearanceEncoder(self.device)
        # Metal 同时从两个线程提交模型可能发生命令缓冲区冲突，分类模型放在 CPU 并行。
        self.subjects = SubjectDetector("cpu" if self.device == "mps" else self.device)
        self.frame_lock = threading.Lock()

    def warmup(self):
        """启动时用空白图初始化常用画幅的运行算子，不读取任何练习视频。"""
        for h, w in ((360, 640), (640, 360), (480, 640)):
            self.detect_frame(np.zeros((h, w, 3), np.uint8), PersonTracker())
        self.reid.encode(np.zeros((256, 128, 3), np.uint8), [[0, 0, 128, 256]])

    def analyze_video(self, video_path, sample_fps=8.0, max_seconds=None, progress_cb=None):
        """供回归测试和独立评估使用，网页不通过此方法分析文件。"""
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
        tracker = PersonTracker()
        frames = []
        person_hist = defaultdict(list)
        idx = 0
        sampled = 0
        expect = max(math.ceil(duration * src_fps / step), 1)

        try:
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
                if progress_cb and (sampled == 1 or sampled % 3 == 0):
                    progress_cb(min(sampled / expect, 0.99), f"已分析 {sampled} 帧")
        finally:
            cap.release()
        summary = self._summarize(person_hist, duration, frame_count=sampled)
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
        # 只在模型处理单帧时互斥，摄像头和其他视频不必排队等待整片结束。
        with self.frame_lock:
            return self._detect_frame(frame, tracker, min_ratio)

    def _detect_frame(self, frame, tracker, min_ratio):
        height = frame.shape[0]
        subjects = self.subjects.start(frame)
        pending = self.reid.start(frame, tracker)
        results = self.model.predict(
            frame,
            verbose=False,
            device=self.device,
            conf=0.28,
            imgsz=self.image_size,
        )
        people = []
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
                    parsed.append((box.tolist(), kp, float(conf)))
        previous_robots = [track["box"] for track in tracker.tracks.values()
                           if track["kind"] == "robot" and track["miss"] <= 1]
        parsed = self.subjects.merge(frame, parsed, subjects.result(), min_ratio, previous_robots)
        boxes = [row[0] for row in parsed]
        features = self.reid.finish(frame, boxes, pending)
        id_map = tracker.update(boxes, features, [row[3] for row in parsed])
        for i, (box, kp, conf, _) in enumerate(parsed):
            if i not in id_map:
                continue
            pid = id_map[i]
            track = tracker.tracks[pid]
            feat = extract_features(kp)
            if track["kind"] == "robot" and np.count_nonzero(kp[5:, 2] >= .25) < 8:
                feat = None
            matched = match_action(feat) if feat else {
                "id": "other", "name": "未完整识别", "score": 0.2, "detail": {}
            }
            tips = corrections_for(feat, matched) if feat else ["关键点不完整，建议全身入镜、减少遮挡。"]
            people.append({
                "id": int(pid),
                "kind": track["kind"],
                "number": track["number"],
                "box": [round(float(x), 1) for x in box],
                "conf": round(conf, 3),
                "kpts": [[round(float(p[0]), 1), round(float(p[1]), 1), round(float(p[2]), 3)] for p in kp],
                "action_id": matched["id"],
                "action": matched["name"],
                "pose_score": round(float(matched["score"]) * 100, 1) if feat else None,
                "tips": tips,
                "feat": {k: round(float(v), 3) for k, v in (feat or {}).items() if isinstance(v, (int, float, np.floating))},
            })
        return people

    def summarize_live(self, person_hist, duration, frame_count=None):
        return self._summarize(person_hist, duration, min_frames=3, live=True, frame_count=frame_count)

    def _summarize(self, person_hist, duration, min_frames=8, live=False, frame_count=None):
        # 离线评估与实时入口使用相同评分规则。网页只走逐帧的 PracticeScores。
        scores = PracticeScores(min_frames, live)
        for pid, rows in person_hist.items():
            for row in rows:
                scores.add(row)
        result = scores.summary(frame_count)
        for subject in result:
            rows = [row for row in person_hist[subject["id"]] if row["pose_score"] is not None]
            subject["timeline"] = [
                {"t": round(row["t"], 2), "action": row["action"], "score": row["pose_score"]}
                for row in rows[::max(len(rows) // 24, 1)]
            ]
        return result


class PracticeScores:
    """一次练习的在线统计。只更新本帧的增量，不保留视频或历史骨架。"""

    def __init__(self, min_frames=3, live=True):
        self.min_frames = min_frames
        self.live = live
        self.records = {}

    def add(self, row):
        pid = row["id"]
        if pid not in self.records:
            self.records[pid] = SubjectScore(row)
        self.records[pid].add(row)

    def discontinuity(self):
        for subject in self.records.values():
            subject.previous = None

    def summary(self, frame_count):
        rows = [subject.summary(self.min_frames, self.live, frame_count)
                for subject in self.records.values() if subject.frames >= self.min_frames]
        return sorted(rows, key=lambda p: (p["kind"], p["role"] != "表演者", p["number"]))


class SubjectScore:
    def __init__(self, row):
        self.identity = {k: row[k] for k in ("id", "kind", "number")}
        self.frames = self.valid = self.recognized = self.pairs = 0
        self.sitting = self.height = self.motion = self.jitter = self.robot_sum = 0.
        self.totals = dict(pose=0., upper=0., lower=0., coord=0.)
        self.actions = defaultdict(int)
        self.seen = set()
        self.tips, self.keep_tips = [], []
        self.previous = None

    def add(self, row):
        self.frames += 1
        score = row["pose_score"]
        if score is None:
            return
        self.valid += 1
        feat, action = row.get("feat") or {}, row["action_id"]
        x, y, r, b = row["box"]
        self.height += b - y
        knee = feat.get("min_knee", 170)
        # 起势跪槌本身就要求屈膝。双臂展开符合该式时，不能将跪姿算作观众久坐。
        kneeling = action == "qishi" and feat.get("arm_span", 0) >= ACTION_BY_ID["qishi"]["targets"]["arm_span"][0]
        self.sitting += not kneeling and feat.get("leg_len", 1.4) < .95 and knee < 110
        if action != "other":
            self.seen.add(action)
            self.recognized += 1
            self.robot_sum += score
        self.actions[row["action"]] += 1
        for tip in row["tips"]:
            bucket = self.keep_tips if tip.startswith("当前接近") else self.tips
            if len(bucket) < 4 and tip not in bucket:
                bucket.append(tip)

        left, right, span = (feat.get(key, 0.) for key in ("lw_h", "rw_h", "arm_span"))
        center = ((x+r)/2, (y+b)/2)
        if self.previous is not None:
            old_center, old_left, old_right, old_span = self.previous
            self.pairs += 1
            self.jitter += _dist(old_center, center)
            self.motion += abs(left-old_left) + abs(right-old_right) + .5*abs(span-old_span)
        self.previous = center, left, right, span

        upper = 55 + 45 * (1 - min(abs(left) + abs(right), 2.2) / 4)
        lower = 100 - abs(feat.get("stance", .6) - .85) * 28 - max(0, 95-knee)*.15
        coord = 100 - feat.get("sym_h", .3) * 55
        if action in ("liao_you", "liao_zuo"):
            coord = 50 + feat.get("arm_diff", 0) * 40
        self.totals["pose"] += score
        self.totals["upper"] += .45 * upper + .55 * score
        self.totals["lower"] += max(35, min(98, lower))
        self.totals["coord"] += max(30 if action not in ("liao_you", "liao_zuo") else 35, min(98, coord))

    def summary(self, minimum, live, frame_count):
        if self.valid < minimum:
            return {**self.identity, "frames": self.frames, "role": "待补帧", "score": None,
                    "tips": ["有效关节帧不足，请保持全身入镜并减少遮挡。"]}
        motion = self.motion / max(self.pairs, 1)
        performer = (self.height / self.valid > 80 and self.sitting / self.valid < (.55 if live else .42)
                     and (live or motion >= .05))
        role = "表演者" if performer else "观众/陪练"
        dims = {key: value/self.valid for key, value in self.totals.items()}
        dims["complete"] = min(100., 38 + 8.5*len(self.seen)) * (1 if performer else .8)
        jitter = self.jitter / self.pairs if self.pairs else 8.
        dims["stable"] = min(98., max(40., 100 - jitter*.35))
        overall = round(.34*dims["pose"] + .18*dims["upper"] + .16*dims["lower"]
                        + .12*dims["coord"] + .12*dims["complete"] + .08*dims["stable"], 1)
        tips = (self.tips + self.keep_tips)[:4] if performer else ["动作幅度较小或长时间坐姿，当前评分仅供参考。"]
        robot_score = round(self.robot_sum/self.recognized, 1) if self.recognized >= minimum else None
        robot_tips = ["按可见关节与英歌舞动作模板的相似度计分，仅供动作对照。"
                      if robot_score is not None else "可识别的标准动作帧不足，暂不评分。"]
        profiles = {
            "human": {"role": role, "score": overall if performer else round(overall*.72, 1),
                      "tips": tips, "dim_labels": dict(SCORE_DIMS),
                      "dims": {key: round(value, 1) for key, value in dims.items()}},
            "robot": {"role": "动作相似度", "score": robot_score, "tips": robot_tips,
                      "dim_labels": {}, "dims": {}},
        }
        top = sorted(self.actions.items(), key=lambda kv: -kv[1])[:4]
        return {
            **self.identity, **profiles[self.identity["kind"]], "profiles": profiles, "frames": self.frames,
            "visible_ratio": round(self.frames / max(frame_count or self.frames, 1), 3),
            "motion": round(motion, 4), "coverage": len(self.seen), "valid": self.valid,
            "pose_mean": round(dims["pose"], 1),
            "top_actions": [{"name": name, "count": count} for name, count in top],
        }
