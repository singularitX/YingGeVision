import unittest
from threading import Event
from unittest.mock import patch

import numpy as np

from person_reid import AppearanceEncoder, PersonTracker

LEFT, RIGHT = [0, 0, 80, 160], [200, 0, 280, 160]
A, B = np.eye(2, dtype=np.float32)


class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.tracker = PersonTracker()

    def test_return_twice_across_long_gaps(self):
        for box in (LEFT, RIGHT, LEFT):
            self.assertEqual(self.tracker.update([box], [A]), {0: 1})
            for _ in range(40):
                self.assertEqual(self.tracker.update([], []), {})
        self.assertEqual(len(self.tracker.tracks), 1)

    def test_two_people_and_swap(self):
        update = self.tracker.update
        self.assertEqual(update([LEFT, RIGHT], [A, B]), {0: 1, 1: 2})
        for _ in range(20):
            self.assertEqual(update([RIGHT], [B]), {0: 2})
        self.assertEqual(update([LEFT, RIGHT], [B, A]), {0: 2, 1: 1})

    def test_new_person_at_same_place_and_reset(self):
        self.tracker.update([LEFT], [A])
        self.tracker.update([], [])
        self.assertEqual(self.tracker.update([LEFT], [B]), {0: 2})
        self.assertEqual(PersonTracker().update([LEFT], [B]), {0: 1})

    def test_identical_embeddings_cannot_share_one_id(self):
        self.tracker.update([LEFT], [A])
        ids = self.tracker.update([LEFT, RIGHT], [A, A])
        self.assertEqual(len(set(ids.values())), 2)

    def test_same_appearance_across_categories(self):
        update = self.tracker.update
        self.assertEqual(update([LEFT], [A], ["human"]), {0: 1})
        self.assertEqual(update([LEFT], [A], ["robot"]), {0: 2})
        self.assertEqual(update([RIGHT, LEFT], [A, A], ["robot", "human"]), {0: 2, 1: 1})
        self.assertEqual([t["number"] for t in self.tracker.tracks.values()], [1, 1])

    def test_fading_overlay_or_new_dancer(self):
        update = self.tracker.update
        second = [42, 0, 122, 160]
        update([LEFT], [A])
        for _ in range(3):
            self.assertEqual(update([LEFT, second], [A, B]), {0: 1})
        self.assertEqual(update([LEFT], [A]), {0: 1})
        self.assertEqual(self.tracker.serial['human'], 1)
        for _ in range(4):
            result = update([LEFT, second], [A, B])
        self.assertEqual(result, {0: 1, 1: 2})
        self.assertEqual(update([LEFT, second], [B, A]), {0: 2, 1: 1})

    def test_seek_does_not_hide_people_in_paused_scene(self):
        self.tracker.update([LEFT], [A])
        self.tracker.discontinuity()
        self.assertEqual(self.tracker.update([LEFT, [42, 0, 122, 160]], [A, B]), {0: 1, 1: 2})

    def test_weak_similarity_after_exit_is_not_enough(self):
        self.tracker.update([LEFT], [A])
        self.tracker.update([], [])
        self.assertEqual(self.tracker.update([LEFT], [.4*A + np.sqrt(.84)*B]), {0: 2})

    def test_parallel_crop_and_fallback(self):
        encoder = AppearanceEncoder()
        self.addCleanup(encoder.worker.shutdown)
        self.tracker.update([LEFT], [A])
        frame = np.zeros((180, 320, 3), np.uint8)
        started, release = Event(), Event()

        def encode(image, boxes):
            self.assertIs(image, frame)
            if boxes == [LEFT]:
                started.set()
                self.assertTrue(release.wait(5))
                return [A]
            self.assertEqual(boxes, [RIGHT])
            return [B]

        with patch.object(encoder, 'encode', encode):
            pending = encoder.start(frame, self.tracker)
            self.assertTrue(started.wait(5))
            release.set()
            features = encoder.finish(frame, [RIGHT, LEFT], pending)
            np.testing.assert_array_equal(features, [B, A])


if __name__ == '__main__':
    unittest.main()
