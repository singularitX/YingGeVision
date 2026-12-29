"""验证讲解音轨、三语文稿、口型、动作片与方言模型。"""

import json
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import app
from culture_engine import NODES, explain_script
from teochew_tts import Teochew
from tools.presenter.voice import VOICE as DIALECT_VOICE

HUMAN = app.ROOT / "static" / "human"


class PresenterTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()

    @patch("app.human_speak", side_effect=AssertionError("虚拟讲解员不得进入旧版合成路径"))
    def test_all_tracks_are_local(self, _):
        for node in NODES:
            for lang in ("zh", "dialect", "en"):
                with self.subTest(node=node["id"], lang=lang):
                    result = self.client.post("/api/culture/speak", json={"node": node["id"], "lang": lang})
                    self.assertEqual(result.status_code, 200)
                    data = result.get_json()
                    track = data["track"]
                    self.assertEqual(track["text"], explain_script(node["id"], lang)["script"]["text"])
                    self.assertEqual(data["mode"], "presenter")
                    self.assertEqual(data["audio_url"], f"/static/human/voice/{lang}/{node['id']}.mp3")
                    self.assertTrue(track["words"])
                    self.assertGreater((app.ROOT / data["audio_url"][1:]).stat().st_size, 4000)
                    self.assertEqual(track["voice"].startswith("CSY-Teochew"), lang == "dialect")
                    if lang == "dialect":
                        self.assertEqual(track["voice"], DIALECT_VOICE)
                    self.assertEqual(data["lips_url"], "/static/human/speech.webp")
                    shapes = track["visemes"]
                    self.assertRegex(shapes, r"^[0-9abc]+$")
                    self.assertLessEqual(abs(2 * len(shapes) - len(track["levels"])), 1)
                    self.assertGreater(len(set(shapes)), 5)
                    aperture = [int(shape, 16) % 7 for shape in shapes]
                    self.assertLessEqual(np.abs(np.diff(aperture)).max(), 2)
                    # No single-frame flashes of teeth or closed lips during speech.
                    changes = np.flatnonzero(np.diff(np.asarray(aperture) > 0))
                    self.assertTrue((np.diff(changes) >= 2).all())
                    for edge in changes:
                        self.assertEqual(max(aperture[edge : edge + 2]), 1)
                    for i, shape in enumerate(shapes):
                        if not track["levels"][max(0, 2 * i - 3) : 2 * i + 3].strip("0"):
                            self.assertEqual(shape, "0")

    def test_pose_and_jaw_atlas(self):
        motion = json.loads((HUMAN / "motion.json").read_text(encoding="utf-8"))
        atlas = cv2.imread(str(HUMAN / "speech.webp"))
        rest = cv2.imread(str(HUMAN / "rest.webp"))
        self.assertEqual(atlas.shape[:2], (len(motion) // 6 * 120, 12 * 144))
        self.assertEqual(rest.shape[:2], (atlas.shape[0], 144))
        for still, speech in zip(np.vsplit(rest, len(motion) // 6), np.vsplit(atlas, len(motion) // 6)):
            delta = cv2.absdiff(still, speech[:, :144])
            self.assertLess(delta[20:60, 28:44].mean(), 5)
            self.assertGreater(delta[25:46, 52:92].mean(), 3)
        for row in np.vsplit(atlas, len(motion) // 6):
            small, wide = row[:, :144], row[:, 5 * 144 : 6 * 144]
            diff = cv2.absdiff(small, wide)
            self.assertGreater(diff[24:52, 46:98].mean(), 12)
            self.assertGreater(diff[69:95, 50:94].mean(), 3)

    def test_no_legacy_dialect_fallback(self):
        data = self.client.post(
            "/api/culture/speak", json={"lang": "dialect", "presenter": "legacy"}
        ).get_json()
        self.assertEqual(data["track"]["voice"], DIALECT_VOICE)
        for payload in ({"lang": "foo"}, {"node": "../app"}, [], {"node": []}):
            self.assertEqual(self.client.post("/api/culture/speak", json=payload).status_code, 400)

    def test_motion_track(self):
        motion = json.loads((HUMAN / "motion.json").read_text(encoding="utf-8"))
        video = cv2.VideoCapture(str(HUMAN / "gestures.mp4"))
        try:
            self.assertEqual(video.get(cv2.CAP_PROP_FPS), 20)
            self.assertEqual(video.get(cv2.CAP_PROP_FRAME_COUNT), len(motion))
            self.assertTrue(np.isfinite(motion).all())
            self.assertGreater(np.ptp(np.array(motion)[:, 0]), 12)
            _, first = video.read()
            video.set(cv2.CAP_PROP_POS_FRAMES, 42)
            _, second = video.read()
            delta = cv2.absdiff(first, second)
            for part in (delta[170:258, 286:460], delta[500:790, :203], delta[600:810, 390:640]):
                self.assertGreater(part.mean(), 5)
        finally:
            video.release()

    def test_teochew_inference(self):
        engine = Teochew("st")
        self.assertEqual(engine.pengim("英歌槌"), "eeng1 go1 tui5")
        pcm = engine.synthesize("大家好，我是阿槌。")
        self.assertGreater(len(pcm), engine.rate // 2)
        self.assertGreater(np.std(pcm), 0.005)
