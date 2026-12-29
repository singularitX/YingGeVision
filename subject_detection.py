"""真人与人形机器人检测。类别由 YOLOE 给出，机器人补用框内姿态估计。"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
import torch
from ultralytics import YOLOE

from person_reid import iou

MODELS = Path(__file__).resolve().parent / "models"


CLASSES = ["person", "bipedal robot", "person in costume", "dancer"]


class SubjectDetector:
    def __init__(self, device):
        self.device = device
        self.model = YOLOE(str(MODELS / "yoloe-26s-seg.pt"))
        prompts = np.load(MODELS / "person-robot.npy", allow_pickle=False)
        self.model.set_classes(CLASSES, torch.from_numpy(prompts))
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="subject")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        self.pose = ort.InferenceSession(str(MODELS / "rtmpose-t-body7.onnx"), opts,
                                         providers=["CPUExecutionProvider"])

    def start(self, frame):
        return self.worker.submit(self.detect, frame)

    def detect(self, frame):
        result = self.model.predict(frame, device=self.device, verbose=False, imgsz=640,
                                    conf=.23, agnostic_nms=True)[0]
        return sorted(result.boxes.data.cpu().tolist(), key=lambda row: -row[4])

    def robot_pose(self, frame, box):
        # RTMPose-t / SimCC 的 192×256 仿射裁剪，按模型发布包 pipeline.json 归一化。
        x, y, r, b = box
        center = np.array([(x+r)/2, (y+b)/2], dtype=np.float32)
        scale = 1.25 * max((r-x)/192, (b-y)/256)
        offset = center - np.array([96, 128]) * scale
        matrix = np.array([[scale, 0, offset[0]], [0, scale, offset[1]]])
        crop = cv2.warpAffine(frame, matrix, (192, 256), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
        image = (crop[:, :, ::-1] - [123.675, 116.28, 103.53]) / [58.395, 57.12, 57.375]
        tensor = image.transpose(2, 0, 1)[None].astype(np.float32)
        sx, sy = self.pose.run(None, {self.pose.get_inputs()[0].name: tensor})
        xy = np.stack([sx[0].argmax(1), sy[0].argmax(1)], axis=1) * scale / 2 + offset
        conf = np.minimum(sx[0].max(1), sy[0].max(1))
        conf[:5] = 0  # 人脸点不适用于机器人
        return np.column_stack((xy, np.clip(conf, 0, 1))).astype(np.float32)

    def merge(self, frame, poses, detections, min_ratio, previous_robots=()):
        robots, humans = [], []
        for *box, confidence, label in detections:
            if box[3] - box[1] < frame.shape[0] * min_ratio:
                continue
            if label != 1:
                humans.append(box)
                continue
            # 戏服和头饰容易被误报为机械外壳。新机器人用高阈值，连续帧允许置信度波动。
            known = any(iou(box, old) >= .55 for old in previous_robots)
            threshold = .50 if known else .80
            if confidence < threshold or any(iou(box, row[0]) > .4 for row in robots):
                continue
            robots.append((box, self.robot_pose(frame, box), confidence, "robot"))
        merged = []
        for box, kp, conf in poses:
            # 排除画面边沿零散的腿、手等目标，避免将其作为独立练习者。
            if sum(kp[[5, 6, 11, 12], 2] >= .25) < 3:
                continue
            robot_overlap = max((iou(box, row[0]) for row in robots), default=0)
            human_overlap = max((iou(box, other) for other in humans), default=0)
            if robot_overlap > .26 and robot_overlap >= human_overlap:
                continue
            merged.append((box, kp, conf, "human" if human_overlap >= .3 else None))
        return filter_humans(frame, merged) + robots


def duplicate_pose(first, second):
    """相交框中至少三个同名关节接近，且肩部重合，才视作重复人体。"""
    box, kp = first[:2]
    other, points = second[:2]
    if iou(box, other) < .36:
        return False
    scale = max(box[3]-box[1], other[3]-other[1])
    visible = (kp[:, 2] >= .25) & (points[:, 2] >= .25)
    close = visible & (np.linalg.norm(kp[:, :2]-points[:, :2], axis=1) < .08*scale)
    return close[5:7].any() and close.sum() >= max(3, .5*visible.sum())


def body_detail(frame, box, points):
    """仅采样骨架附近，避免将墙面分界线或旁边的舞者当作衣物细节。"""
    x, y, r, b = map(int, box)
    patch = frame[y:b, x:r]
    if not patch.size:
        return None
    w, h = 112, 160
    crop = cv2.resize(patch, (w, h), interpolation=cv2.INTER_AREA)
    mask = np.zeros((h, w), np.uint8)
    xy = ((points[:, :2] - [x, y]) * [w/(r-x), h/(b-y)]).astype(np.int32)
    torso = np.linalg.norm(xy[[5, 6]].mean(0) - xy[[11, 12]].mean(0))
    for a, c in ((5,6),(5,11),(6,12),(11,12),(5,12),(6,11),(5,7),(6,8),
                 (7,9),(8,10),(11,13),(12,14),(0,5),(0,6)):
        if min(points[a, 2], points[c, 2]) >= .25:
            cv2.line(mask, tuple(xy[a]), tuple(xy[c]), 1, max(3, int(torso*.23)))
    valid = mask > 0
    if not valid.any():
        return None
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    edges = cv2.magnitude(cv2.Sobel(gray, cv2.CV_32F, 1, 0), cv2.Sobel(gray, cv2.CV_32F, 0, 1))
    low, high = np.percentile(gray[valid], (5, 95))
    return float(np.percentile(edges[valid], 90)), high-low, np.percentile(np.ptp(crop[valid], axis=1), 98)


def smooth_patch(frame, box):
    # 保留原分辨率检查细节。远处的小目标放大后也会显得平滑，容易误删。
    x, y, r, b = map(int, box)
    gray = cv2.cvtColor(frame[y:b, x:r], cv2.COLOR_BGR2GRAY)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1)
    return np.count_nonzero(gx * gx + gy * gy > 50**2) < .15 * gray.size


def filter_humans(frame, candidates):
    if len(candidates) < 2:
        return candidates
    unique = []
    for row in sorted(candidates, key=lambda p: -p[2]):
        if not any(duplicate_pose(row, other) for other in unique):
            unique.append(row)
    if len(unique) < 2:
        return unique
    details = [body_detail(frame, *row[:2]) for row in unique]
    result = []
    for row, texture in zip(unique, details):
        box = row[0]
        if texture is not None:
            edge, contrast, color = texture
            # 只排除同时存在更大、更清晰主体的平滑投影，不能单凭深色衣服判断。
            if edge < 100 and contrast < 105 and color < 85 and any(
                info is not None and info[0] > edge*1.7 and info[1] > contrast*1.3
                and other[0][3]-other[0][1] > (box[3]-box[1])*1.1
                for other, info in zip(unique, details)
            ) and smooth_patch(frame, box):
                continue
        result.append(row)
    return result
