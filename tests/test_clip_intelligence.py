import unittest

from intelligence.clip_intelligence import score_segments


class ClipIntelligenceScoringTests(unittest.TestCase):
    def test_scores_are_bounded_and_windows_stay_inside_video(self):
        results = score_segments(
            duration=95,
            silence=[{"start": 12.0, "end": 16.0, "duration": 4.0}],
            scenes=[5.0, 18.0, 29.0, 44.0, 61.0, 82.0],
            clip_seconds=30,
            step_seconds=3,
            max_candidates=5,
        )
        self.assertGreater(len(results), 0)
        self.assertLessEqual(len(results), 5)
        for item in results:
            self.assertGreaterEqual(item["start"], 0)
            self.assertLessEqual(item["end"], 95)
            self.assertLessEqual(item["score"], 100)
            self.assertGreaterEqual(item["score"], 0)

    def test_short_video_returns_one_complete_window(self):
        results = score_segments(
            duration=12,
            silence=[],
            scenes=[],
            clip_seconds=30,
            max_candidates=8,
        )
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["start"], 0)
        self.assertEqual(results[0]["end"], 12)


if __name__ == "__main__":
    unittest.main()
