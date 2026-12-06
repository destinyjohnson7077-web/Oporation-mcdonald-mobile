import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from intelligence.scout_brain import build_report, read_snapshots


class ScoutBrainTests(unittest.TestCase):
    def make_row(self, video_id, category, collected_at, views, views_delta=None,
                 hours_since_previous_snapshot=None, snapshot_number=1):
        row = {
            "video_id": video_id,
            "category": category,
            "title": f"Video {video_id}",
            "channel_title": "Example creator",
            "watch_url": f"https://www.youtube.com/watch?v={video_id}",
            "collected_at": collected_at,
            "views": views,
            "likes": max(1, views // 20),
            "comments": max(1, views // 100),
            "age_hours": 24,
            "views_per_hour": views / 24,
            "engagement_rate": 0.06,
            "snapshot_number": snapshot_number,
        }
        if views_delta is not None:
            row["views_delta"] = views_delta
        if hours_since_previous_snapshot is not None:
            row["hours_since_previous_snapshot"] = hours_since_previous_snapshot
        return row

    def test_reads_normal_jsonl_and_legacy_literal_separator(self):
        now = datetime.now(timezone.utc).isoformat()
        first = self.make_row("video01", "minecraft", now, 1200)
        second = self.make_row("video02", "fortnite", now, 2400)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "snapshots.jsonl"
            path.write_text(
                json.dumps(first) + r"\n" + json.dumps(second) + "\n",
                encoding="utf-8",
            )
            grouped, valid, malformed = read_snapshots(path)
        self.assertEqual(valid, 2)
        self.assertEqual(malformed, 0)
        self.assertEqual(len(grouped), 2)

    def test_builds_rankings_and_topic_summaries(self):
        now = datetime.now(timezone.utc)
        previous = (now - timedelta(hours=1)).isoformat()
        current = now.isoformat()
        rows = [
            self.make_row("video01", "minecraft", previous, 1000),
            self.make_row("video01", "minecraft", current, 3000, 2000, 1, 2),
            self.make_row("video02", "fortnite", current, 1200),
        ]
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "input.jsonl"
            destination = Path(folder) / "report.json"
            source.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            report = build_report(source, destination, top_n=10)
            saved = json.loads(destination.read_text(encoding="utf-8"))
        self.assertEqual(report["valid_snapshot_records"], 3)
        self.assertEqual(report["unique_video_topic_pairs"], 2)
        self.assertEqual(len(report["topic_summaries"]), 2)
        self.assertEqual(report["top_candidates"][0]["video_id"], "video01")
        self.assertEqual(report["top_candidates"][0]["momentum_status"], "measured")
        self.assertGreaterEqual(report["top_candidates"][0]["trend_rating"], 0)
        self.assertLessEqual(report["top_candidates"][0]["trend_rating"], 1000)
        self.assertEqual(report["top_candidates"][0]["overall_rank"], 1)
        self.assertEqual(report["top_candidates"][0]["topic_rank"], 1)
        self.assertIn(report["top_candidates"][0]["recommendation"], {
            "collect_more_data", "stale_or_low_confidence", "priority_review",
            "promising_review", "monitor",
        })
        self.assertEqual(report["top_candidates"][1]["recommendation"], "collect_more_data")
        self.assertIn("median_trend_rating", report["topic_summaries"][0])
        self.assertEqual(saved["method"]["type"], "deterministic_metadata_heuristic")

    def test_malformed_record_is_counted_without_losing_following_jsonl(self):
        now = datetime.now(timezone.utc).isoformat()
        row = self.make_row("video01", "gta", now, 500)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "snapshots.jsonl"
            path.write_text("{not json}\n" + json.dumps(row) + "\n", encoding="utf-8")
            grouped, valid, malformed = read_snapshots(path)
        self.assertEqual(valid, 1)
        self.assertEqual(malformed, 1)
        self.assertEqual(len(grouped), 1)


if __name__ == "__main__":
    unittest.main()
