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


    def test_exact_video_id_join_uses_only_first_party_records(self):
        from intelligence.channel_analytics import join_first_party_outcomes
        candidates = [
            {"video_id": "mine01", "title": "My upload", "scout_brain_score": 71.5},
            {"video_id": "other01", "title": "Competitor", "scout_brain_score": 90},
        ]
        analytics = [
            {"source": "youtube_analytics_own_channel", "video_id": "mine01",
             "views": 500, "estimatedRevenue": 3.25, "synced_at": "2026-12-01T00:00:00+00:00"},
            {"source": "public_metadata", "video_id": "other01",
             "views": 900000, "synced_at": "2026-12-01T00:00:00+00:00"},
        ]
        joined = join_first_party_outcomes(candidates, analytics)
        self.assertEqual(len(joined), 1)
        self.assertEqual(joined[0]["video_id"], "mine01")
        self.assertEqual(joined[0]["views"], 500)
        self.assertEqual(joined[0]["estimatedRevenue"], 3.25)
        self.assertEqual(joined[0]["source"], "first_party_channel_analytics_exact_video_id")

    def test_latest_reporting_record_wins_for_same_video(self):
        from intelligence.channel_analytics import join_first_party_outcomes
        candidates = [{"video_id": "mine02", "title": "My second upload"}]
        analytics = [
            {"source": "youtube_analytics_own_channel", "video_id": "mine02",
             "views": 100, "synced_at": "2026-11-01T00:00:00+00:00"},
            {"source": "youtube_analytics_own_channel", "video_id": "mine02",
             "views": 200, "synced_at": "2026-12-01T00:00:00+00:00"},
        ]
        self.assertEqual(join_first_party_outcomes(candidates, analytics)[0]["views"], 200)


    def test_score_band_summary_reports_observed_medians_and_small_samples(self):
        from intelligence.channel_analytics import summarize_score_outcomes
        joined = [
            {"scout_brain_score": 65, "views": 100, "engagedViews": 70,
             "averageViewPercentage": 45},
            {"scout_brain_score": 75, "views": 300, "engagedViews": 180,
             "averageViewPercentage": 55},
            {"scout_brain_score": 85, "views": 900, "engagedViews": 600,
             "averageViewPercentage": 70},
            {"scout_brain_score": "invalid", "views": 999999},
        ]
        result = summarize_score_outcomes(joined)
        band60 = next(row for row in result if row["score_band"] == "60–<80")
        band80 = next(row for row in result if row["score_band"] == "80–100")
        self.assertEqual(band60["sample_count"], 2)
        self.assertEqual(band60["median_views"], 200)
        self.assertEqual(band60["median_average_view_percentage"], 50)
        self.assertEqual(band60["sample_warning"], "Small sample")
        self.assertEqual(band80["sample_count"], 1)

    def test_fractional_scout_scores_are_assigned_to_contiguous_bands(self):
        from intelligence.channel_analytics import summarize_score_outcomes
        scores = [19.5, 20, 39.9, 40, 59.9, 60, 79.9, 80, 100]
        result = summarize_score_outcomes([
            {"scout_brain_score": score, "views": int(score * 10)}
            for score in scores
        ])
        self.assertEqual([row["sample_count"] for row in result], [1, 2, 2, 2, 2])
        self.assertEqual(result[0]["score_band"], "0–<20")
        self.assertEqual(result[-1]["score_band"], "80–100")

    def test_fetch_all_analytics_pages_combines_rows_and_stops_on_short_page(self):
        from intelligence.channel_analytics import fetch_all_analytics_pages
        calls = []
        def query(start, size):
            calls.append((start, size))
            if start == 1:
                return {"columnHeaders": [{"name": "video"}],
                        "rows": [[f"v{i}"] for i in range(size)]}
            return {"columnHeaders": [], "rows": [["last"]]}
        result = fetch_all_analytics_pages(query, page_size=3)
        self.assertEqual(calls, [(1, 3), (4, 3)])
        self.assertEqual(len(result["rows"]), 4)
        self.assertEqual(result["rows"][-1], ["last"])
        self.assertEqual(result["columnHeaders"], [{"name": "video"}])

    def test_fetch_all_analytics_pages_rejects_invalid_page_size(self):
        from intelligence.channel_analytics import fetch_all_analytics_pages
        with self.assertRaises(ValueError):
            fetch_all_analytics_pages(lambda *_: {}, page_size=201)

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
