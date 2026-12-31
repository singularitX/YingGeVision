"""真实权重回归。用教学与练习视频的抽帧和公开 G1 静态照片构造可重复的输入。"""
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

import app
from person_reid import PersonTracker
from subject_detection import filter_humans

ROOT = Path(__file__).resolve().parents[1]


def sample(name, seconds, count=9):
    stream = cv2.VideoCapture(str(ROOT / 'media' / name))
    try:
        clip = []
        for i in range(count):
            stream.set(cv2.CAP_PROP_POS_MSEC, (seconds + i / 6) * 1000)
            ok, frame = stream.read()
            if not ok:
                raise RuntimeError(name)
            clip.append(cv2.resize(frame[:, 480:1440], (480, 540)))
        return clip
    finally:
        stream.release()


class SubjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = app.get_analyzer()
        cls.a = sample('教学视频.mp4', 15)
        cls.turn = sample('教学视频.mp4', 19)
        # 从练习视频开头取中间的舞者，裁掉周围的观众。
        stream = cv2.VideoCapture(str(ROOT / 'media/4.mp4'))
        cls.b = []
        try:
            for _ in range(9):
                ok, frame = stream.read()
                if not ok:
                    raise RuntimeError('4.mp4')
                dancer = cv2.resize(frame[380:755, 245:415], (244, 540))
                cls.b.append(cv2.copyMakeBorder(dancer, 0, 0, 118, 118, cv2.BORDER_CONSTANT))
        finally:
            stream.release()
        cls.blank = [np.zeros_like(cls.a[0])] * 18
        image = cv2.imread(str(ROOT / 'tests/fixtures/unitree-g1.jpg'))
        cls.robot = cv2.copyMakeBorder(cv2.resize(image, (320, 540)), 0, 0, 80, 80, cv2.BORDER_CONSTANT)

    def analyze(self, parts):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'practice.mp4'
            out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'mp4v'), 6, (960, 540))
            self.assertTrue(out.isOpened())
            try:
                for left, right, count in parts:
                    for i in range(count):
                        out.write(np.hstack([left[i], right[i]]))
            finally:
                out.release()
            return self.engine.analyze_video(path, sample_fps=6)

    def test_return_and_replacement(self):
        z = self.blank
        result = self.analyze([(self.a, z, 9), (z, z, 15), (z, self.turn, 9),
                               (z, z, 16), (self.a, z, 9), (z, z, 2), (self.b, z, 9)])
        self.assertEqual([(p['number'], p['frames']) for p in result['people']], [(1, 27), (2, 9)])
        self.assertEqual([len(result['frames'][i]['people']) for i in [0, 9, 24, 33, 49]], [1, 0, 1, 0, 1])

    def test_two_people(self):
        result = self.analyze([(self.a, self.b, 9), (self.blank, self.b * 2, 15), (self.turn, self.b, 9)])
        self.assertEqual(sorted(p['frames'] for p in result['people']), [18, 33])
        for frame in result['frames']:
            for row in frame['people']:
                self.assertEqual(row['number'], 1 if row['box'][0] < 480 else 2)

    def test_smooth_wall_projection(self):
        person = self.engine.detect_frame(self.a[0], PersonTracker())[0]
        box, points = np.array(person['box']), np.array(person['kpts'])
        # 在右侧低纹理背景上模拟一个较小的投影误检。
        frame = np.hstack([self.a[0], np.full_like(self.a[0], 80)])
        projection = points.copy()
        projection[:, :2] = points[:, :2] * .7 + [480, 0]
        candidates = [(box, points, .9, 'human'),
                      (box * .7 + [480, 0, 480, 0], projection, .7, 'human')]
        kept = filter_humans(frame, candidates)
        self.assertEqual(len(kept), 1)
        np.testing.assert_array_equal(kept[0][0], box)

    def test_solo_dancer(self):
        client = app.app.test_client()
        token = client.post('/api/live/start', json={'source': 'video'}).get_json()['session_id']
        headers = {'X-Session-ID': token}
        frames = self.a + self.turn
        rows = []
        try:
            for frame in frames:
                jpeg = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 94])[1].tobytes()
                data = client.post('/api/live/frame', headers=headers, data=jpeg).get_json()
                self.assertTrue(data['ok'])
                self.assertLessEqual(len(data['people']), 1, data['frames'])
                rows.extend(data['people'])
        finally:
            result = client.post('/api/live/stop', headers=headers).get_json()
        self.assertEqual(result['frames'], len(frames))
        self.assertGreater(len(rows) / result['frames'], .95)
        self.assertEqual({(p['kind'], p['number']) for p in rows}, {('human', 1)})
        self.assertEqual([(p['id'], p['frames']) for p in result['people']], [(1, len(rows))])

    def test_live_mixed(self):
        client = app.app.test_client()
        token = client.post('/api/live/start', json={'source': 'camera'}).get_json()['session_id']
        headers = {'X-Session-ID': token}
        try:
            for left in (self.a, self.blank, self.turn):
                frame = np.hstack([left[0], self.robot])
                jpeg = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 72])[1].tobytes()
                for _ in range(4):
                    data = client.post('/api/live/frame', data=jpeg, headers=headers).get_json()
                    active = {(p['kind'], p['number']) for p in data['people']}
                    expect = {('robot', 1)}
                    if left is not self.blank:
                        expect.add(('human', 1))
                    self.assertEqual(active, expect)
        finally:
            summary = client.post('/api/live/stop', headers=headers).get_json()['people']
        self.assertEqual([(p['kind'], p['frames']) for p in summary], [('human', 8), ('robot', 12)])
        self.assertNotEqual(summary[0]['id'], summary[1]['id'])
        self.assertNotIn(token, app.live_sessions)

    def test_robot_scoring_and_missing_data(self):
        # 同一套关键点分别按两种规则计分，单独验证评分逻辑，不作为实机准确率。
        person = self.engine.detect_frame(self.a[0], PersonTracker())[0]
        person.update(kind='robot', pose_score=83.5, action_id='shangju')
        hist = [{**person, 't': i / 6} for i in range(9)]
        row = self.engine.summarize_live({1: hist}, 1.5)[0]
        self.assertEqual((row['role'], row['score']), ('动作相似度', 83.5))
        for entry in hist:
            entry['action_id'] = 'other'
        self.assertIsNone(self.engine.summarize_live({1: hist}, 1.5)[0]['score'])
        for entry in hist:
            entry['pose_score'] = None
        self.assertIsNone(self.engine.summarize_live({1: hist}, 1.5)[0]['score'])
