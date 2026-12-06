import json
import tempfile
import unittest
from pathlib import Path

from intelligence.channel_analytics import normalize_analytics_rows, upsert_analytics_records


class ChannelAnalyticsTests(unittest.TestCase):
    def test_normalizes_columns_and_excludes_rows_without_video_id(self):
        headers = ["video", "views", "averageViewDuration", "estimatedRevenue"]
        rows = [["owned001", "125", "42.5", "1.25"], ["", "9", "2", "0"]]
        result = normalize_analytics_rows(
            headers, rows, start_date="2026-11-01", end_date="2026-11-28",
            synced_at="2026-12-01T00:00:00+00:00",
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["video_id"], "owned001")
        self.assertEqual(result[0]["views"], 125)
        self.assertEqual(result[0]["averageViewDuration"], 42.5)
        self.assertEqual(result[0]["source"], "youtube_analytics_own_channel")

    def test_missing_revenue_is_supported_and_bad_numbers_are_skipped(self):
        result = normalize_analytics_rows(
            ["video", "views", "likes"], [["owned002", "bad", "4"]],
            start_date="2026-11-01", end_date="2026-11-28",
        )
        self.assertNotIn("estimatedRevenue", result[0])
        self.assertNotIn("views", result[0])
        self.assertEqual(result[0]["likes"], 4)

    def test_upsert_replaces_same_video_reporting_window_atomically(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "analytics.jsonl"
            first = {"video_id": "owned003", "start_date": "2026-11-01",
                     "end_date": "2026-11-28", "views": 10}
            newer = dict(first, views=20)
            self.assertEqual(upsert_analytics_records(path, [first]), 1)
            self.assertEqual(upsert_analytics_records(path, [newer]), 1)
            saved = [json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["views"], 20)


if __name__ == "__main__":
    unittest.main()
