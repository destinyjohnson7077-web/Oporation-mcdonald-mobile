import json
import tempfile
import unittest
from pathlib import Path

from intelligence.shorts_review_queue import add_candidates, load_queue, update_decision


class ShortsReviewQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "queue.json"

    def tearDown(self):
        self.temp.cleanup()

    def candidate(self, video_id="abc", views=1_000_000, duration=45):
        return {
            "id": video_id, "title": "Test Short", "channel": "Test Creator",
            "views": views, "duration": duration, "topic": "Minecraft",
        }

    def test_adds_qualifying_candidate_pending_and_rights_unverified(self):
        added, duplicates = add_candidates(self.path, [self.candidate()])
        self.assertEqual((added, duplicates), (1, 0))
        item = load_queue(self.path)[0]
        self.assertEqual(item["status"], "pending_approval")
        self.assertEqual(item["rights_status"], "unverified")
        self.assertFalse(item["publish_eligible"])

    def test_rejects_below_threshold_and_over_three_minutes(self):
        added, _ = add_candidates(self.path, [
            self.candidate("low", views=999_999),
            self.candidate("long", duration=181),
        ])
        self.assertEqual(added, 0)
        self.assertEqual(load_queue(self.path), [])

    def test_deduplicates_by_video_id(self):
        added, duplicates = add_candidates(
            self.path, [self.candidate(), self.candidate()]
        )
        self.assertEqual((added, duplicates), (1, 1))

    def test_approval_never_grants_publish_eligibility(self):
        add_candidates(self.path, [self.candidate()])
        self.assertTrue(update_decision(self.path, "abc", "approve"))
        item = load_queue(self.path)[0]
        self.assertEqual(item["status"], "approved")
        self.assertFalse(item["publish_eligible"])
        self.assertEqual(item["rights_status"], "unverified")

    def test_rejects_invalid_decision_target(self):
        add_candidates(self.path, [self.candidate()])
        self.assertFalse(update_decision(self.path, "missing", "approve"))


if __name__ == "__main__":
    unittest.main()
