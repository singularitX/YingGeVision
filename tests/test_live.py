"""实时入口只接受当前帧，停止、重新开始和两个标签页之间不得复用结果。"""
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import app


class LiveTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.engine = self.enterContext(patch.object(app, "get_analyzer")).return_value
        self.engine.detect_frame.return_value = []
        self.jpeg = cv2.imencode(".jpg", np.zeros((120, 160, 3), np.uint8))[1].tobytes()

    def start(self, source="video"):
        data = self.client.post("/api/live/start", json={"source": source}).get_json()
        headers = {"X-Session-ID": data["session_id"]}
        self.addCleanup(self.client.post, "/api/live/stop", headers=headers)
        return headers

    def send(self, headers, stamp="5.2"):
        return self.client.post("/api/live/frame", data=self.jpeg,
                                headers={**headers, "X-Frame-Time": stamp})

    def test_each_frame_runs_inference_even_on_replay(self):
        headers = self.start()
        self.engine.detect_frame.assert_not_called()
        for n in range(1, 4):
            response = self.send(headers)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            data = response.get_json()
            self.assertEqual((data["frames"], data["t"], data["width"]), (n, 5.2, 160))
            self.assertEqual(self.engine.detect_frame.call_count, n)
        self.engine.analyze_video.assert_not_called()
        self.assertEqual(self.client.post("/api/analyze", json={"video_id": "sample:3.mp4"}).status_code, 410)

    def test_isolated_sessions_and_late_frames(self):
        video, cam = self.start(), self.start("camera")
        self.assertEqual(self.send(video).get_json()["frames"], 1)
        self.assertEqual(self.send(cam).get_json()["frames"], 1)
        self.assertEqual(self.send(video).get_json()["frames"], 2)
        trackers = [call.args[1] for call in self.engine.detect_frame.call_args_list]
        self.assertIs(trackers[0], trackers[2])
        self.assertIsNot(trackers[0], trackers[1])
        self.assertEqual(self.client.post("/api/live/stop", headers=video).get_json()["frames"], 2)
        self.assertEqual(self.send(video).status_code, 409)
        self.assertEqual(self.send(self.start()).get_json()["frames"], 1)
        self.assertEqual(self.send(cam).get_json()["frames"], 2)

    def test_seek_keeps_appearance_and_invalidates_position(self):
        headers = self.start()
        tracker = app.live_sessions[headers["X-Session-ID"]].tracker
        feature = np.array([0., 1.])
        tracker.update([[0, 0, 20, 60]], [feature])
        self.send({**headers, "X-Seek": "1"}, "0")
        self.assertGreater(tracker.tracks[1]["miss"], 12)
        self.assertEqual(tracker.update([[90, 50, 110, 110]], [feature]), {0: 1})

    def test_invalid_payload_does_not_affect_scores(self):
        headers = self.start()
        self.assertEqual(self.send(headers, "nan").status_code, 400)
        self.assertEqual(self.client.post("/api/live/frame", headers=headers, data=b"invalid").status_code, 400)
        self.engine.detect_frame.assert_not_called()
        self.assertEqual(self.send(headers).get_json()["frames"], 1)

    def test_kneeling_with_extended_arms_is_not_seated(self):
        pose = dict(kind="human", number=1, action_id="qishi", action="起势跪槌",
                    pose_score=95, box=[0, 0, 120, 110], tips=[])
        self.engine.detect_frame.return_value = [
            dict(pose, id=i, feat=dict(leg_len=.7, min_knee=70, arm_span=span))
            for i, span in [(1, 2.4), (2, .5)]
        ]
        headers = self.start("camera")
        for _ in range(3):
            data = self.send(headers).get_json()
        performer, seated = data["summary"]
        self.assertEqual((performer["role"], seated["role"]), ("表演者", "观众/陪练"))
        self.assertEqual((performer["valid"], performer["pose_mean"]), (3, 95))
        self.assertGreater(performer["score"], seated["score"])
