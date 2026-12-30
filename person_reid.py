"""练习内的匿名人物重识别。特征只随本次 tracker 存活。"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import warnings

import cv2
import numpy as np
import onnxruntime as ort
from scipy.optimize import linear_sum_assignment

WEIGHTS = Path(__file__).resolve().parent / "models" / "yolo26n-reid.onnx"


def unit(row):
    return row / max(np.linalg.norm(row), 1e-12)


def iou(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area = sum((x[2]-x[0]) * (x[3]-x[1]) for x in (a, b))
    return w * h / max(area - w * h, 1e-6)


def create_onnx_session(weights, opts, device="cpu"):
    providers = ["CPUExecutionProvider"]
    if device == "cuda":
        if "CUDAExecutionProvider" in ort.get_available_providers():
            # Reuse CUDA/cuDNN DLLs supplied by the installed PyTorch runtime.
            if hasattr(ort, "preload_dlls"):
                ort.preload_dlls()
            providers.insert(0, "CUDAExecutionProvider")
        else:
            warnings.warn("ONNX Runtime CUDA provider unavailable; using CPU.", RuntimeWarning)
    session = ort.InferenceSession(str(weights), opts, providers=providers)
    if device == "cuda" and "CUDAExecutionProvider" not in session.get_providers() and len(providers) > 1:
        warnings.warn("ONNX Runtime CUDA provider failed to initialize; using CPU.", RuntimeWarning)
    return session


class AppearanceEncoder:
    def __init__(self, device="cpu"):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        self.session = create_onnx_session(WEIGHTS, opts, device)
        self.input = self.session.get_inputs()[0].name
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reid")

    def encode(self, frame, boxes):
        h, w = frame.shape[:2]
        features = [None] * len(boxes)
        for start in range(0, len(boxes), 8):
            crops, indices = [], []
            for i in range(start, min(start + 8, len(boxes))):
                x, y, r, b = boxes[i]
                dx, dy = 5 + .01 * (r-x), 5 + .01 * (b-y)
                crop = frame[max(0, int(y-dy)):min(h, int(b+dy)),
                             max(0, int(x-dx)):min(w, int(r+dx))]
                if crop.size:
                    crops.append(cv2.resize(crop, (448, 448)))
                    indices.append(i)
            if crops:
                batch = np.ascontiguousarray(np.stack(crops)[:, :, :, ::-1].transpose(0, 3, 1, 2),
                                             dtype=np.float32)
                batch /= 255
                rows = self.session.run(None, {self.input: batch})[0]
                for i, row in zip(indices, rows, strict=True):
                    features[i] = unit(row.ravel())
        return features

    def start(self, frame, tracker):
        # 只借用上一帧的位置。与姿态检测并行编码的像素来自当前帧。
        proposals = [t["box"] for t in tracker.tracks.values() if t["miss"] == 0]
        return proposals, self.worker.submit(self.encode, frame, proposals)

    def finish(self, frame, boxes, pending):
        proposals, future = pending
        early = future.result()
        features = [None] * len(boxes)
        unused = set(range(len(proposals)))
        for i, box in enumerate(boxes):
            overlap, j = max(((iou(box, proposals[j]), j) for j in unused), default=(0, None))
            if overlap >= .85:
                features[i] = early[j]
                unused.remove(j)
        # 首帧、新人或快速移动时，按姿态模型给出的精确位置补算。
        missing = [i for i, feature in enumerate(features) if feature is None]
        if missing:
            for i, feature in zip(missing, self.encode(frame, [boxes[i] for i in missing]), strict=True):
                features[i] = feature
        return features


class PersonTracker:
    """一对一分配；离场后保留外观，位置只用于短期连续跟踪。"""

    def __init__(self):
        self.tracks = {}
        self.next_id = 1
        self.serial = {"human": 0, "robot": 0}
        self.pending = []

    def discontinuity(self):
        """用户跳转视频后，旧坐标不再代表当前位置。"""
        self.pending.clear()
        for track in self.tracks.values():
            track["miss"] = max(13, track["miss"])

    @staticmethod
    def affinity(track, box, feature, kind):
        if kind is not None and track["kind"] != kind:
            return 0
        gap = track["miss"]
        overlap = iou(track["box"], box) if gap <= 12 else 0
        gallery = track["gallery"]
        if feature is None or not gallery:
            return .5 * overlap if not gap and overlap >= .5 else 0
        sim = max(float(feature @ ref) for ref in gallery)
        # 长期样本之外也比较上一帧，避免运动中的视角尚未入库就被断开。
        recent = track.get("recent")
        if gap <= 2 and recent is not None:
            sim = max(sim, float(feature @ recent))
        center = track.get("center")
        if center is not None:
            sim = max(sim, float(feature @ center))
        if gap == 0:
            if overlap >= .15 and sim >= .32:
                return .75 * sim + .25 * overlap + .08
            return .75 * sim + .25 * overlap if sim >= .58 else 0
        if gap <= 12:
            if gap <= 2 and overlap >= .25 and sim >= .46:
                return .74 * sim + .26 * overlap
            if overlap >= .10 and sim >= .50:
                return .74 * sim + .26 * overlap
            return .80 * sim if sim >= .58 else 0
        return .80 * sim if sim >= .64 else 0

    def update(self, boxes, features, kinds=None):
        if kinds is None:
            kinds = ["human"] * len(boxes)
        if len(kinds) != len(boxes):
            raise ValueError("目标框与类别数量不一致")
        if len(features) != len(boxes):
            raise ValueError("人物框与外观特征数量不一致")
        ids = list(self.tracks)
        assigned = {}
        if ids and boxes:
            scores = np.array([[self.affinity(self.tracks[tid], box, feature, kind)
                                for box, feature, kind in zip(boxes, features, kinds)] for tid in ids])
            rows, cols = linear_sum_assignment(scores, maximize=True)
            assigned = {int(j): ids[i] for i, j in zip(rows, cols) if scores[i, j] > 0}
        # 叠化转场、投影会在已跟踪人体旁短暂形成第二副骨架。只将新出现且
        # 与已匹配真人重叠的候选延迟确认。两个既有目标交叉、首次同框均不受影响。
        matched = [boxes[j] for j, tid in assigned.items()
                   if self.tracks[tid]["kind"] == "human" and self.tracks[tid]["miss"] == 0]
        prior, self.pending = self.pending, []
        for tr in self.tracks.values():
            tr["miss"] += 1
        for i, (box, feature) in enumerate(zip(boxes, features)):
            if i not in assigned:
                if kinds[i] != "robot" and any(iou(box, old) >= .10 for old in matched):
                    overlap, j = max(((iou(box, old), j) for j, (old, _) in enumerate(prior)),
                                     default=(0, None))
                    observations = prior.pop(j)[1] + 1 if overlap >= .25 else 1
                    if observations < 4:
                        self.pending.append((box, observations))
                        continue
                assigned[i] = self.next_id
                self.next_id += 1
                kind = kinds[i] or "human"
                self.serial[kind] += 1
                self.tracks[assigned[i]] = {"gallery": [], "kind": kind, "number": self.serial[kind]}
            tr = self.tracks[assigned[i]]
            # 从全身切到近景时，近期外观可能和早期样本差异很大。连续两帧在位置
            # 和外观上都吻合，且未被其他人遮挡时，才将该视角纳入长期记忆。
            coherent = (tr.get("miss") == 1 and feature is not None and "recent" in tr
                        and iou(tr["box"], box) >= .55 and float(tr["recent"] @ feature) >= .65)
            tr.update(box=box, miss=0)
            gallery = tr["gallery"]
            if feature is None:
                continue
            tr["recent"] = feature
            if not gallery:
                gallery.append(feature)
            elif all(iou(box, other) < .45 for j, other in enumerate(boxes) if i != j):
                # 遮挡时不改写记忆。保留初次样本和最多五个不同视角。
                sims = [float(feature @ ref) for ref in gallery]
                if max(sims) < .93 and (max(sims) >= .47 or coherent):
                    if len(gallery) == 6:
                        gallery.pop(1)
                    gallery.append(feature)
            if len(gallery) >= 3:
                tr["center"] = unit(np.mean(gallery, axis=0))
        return assigned
