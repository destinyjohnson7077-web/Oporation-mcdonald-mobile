import tempfile
import unittest
from pathlib import Path

from intelligence.scout_database import connect, count_observations, upsert_observation
from intelligence.source_registry import DEFAULT_SOURCES, source_enabled

class ScoutSourceTests(unittest.TestCase):
    def test_paid_and_restricted_sources_start_disabled(self):
        self.assertFalse(DEFAULT_SOURCES["reddit"]["enabled"])
        self.assertFalse(DEFAULT_SOURCES["paid_data"]["enabled"])
        self.assertFalse(source_enabled("paid_data", DEFAULT_SOURCES))

    def test_unknown_source_is_disabled(self):
        self.assertFalse(source_enabled("not_a_source", DEFAULT_SOURCES))


    def test_scheduler_persists_rate_limit_cooldown_and_skips_retry(self):
        from unittest.mock import patch
        from intelligence.connectors.public_sources import SourceHTTPError
        from intelligence.scout_scheduler import run_once

        calls = {"gdelt": 0}
        def limited():
            calls["gdelt"] += 1
            raise SourceHTTPError(429, "Too Many Requests")
        with tempfile.TemporaryDirectory() as folder:
            db_path = Path(folder) / "scout.sqlite3"
            with patch("intelligence.scout_scheduler.load_registry", return_value=DEFAULT_SOURCES), \
                 patch("intelligence.scout_scheduler.CONNECTORS", {"gdelt": limited}):
                first = run_once(db_path)
                second = run_once(db_path)
            self.assertEqual(first["gdelt"], -1)
            self.assertEqual(second["gdelt"], -2)
            self.assertEqual(calls["gdelt"], 1)
            db = connect(db_path)
            row = db.execute("SELECT next_allowed_at,consecutive_failures FROM source_state WHERE source_id='gdelt'").fetchone()
            self.assertIsNotNone(row["next_allowed_at"])
            self.assertEqual(row["consecutive_failures"], 1)
            db.close()

    def test_bluesky_uses_documented_alternate_host_after_403(self):
        from unittest.mock import patch
        from intelligence.connectors.public_sources import SourceHTTPError, bluesky

        response = {"posts": [{"post": {
            "uri": "at://did:plc:abc/app.bsky.feed.post/1",
            "record": {"text": "gaming trend", "createdAt": "2026-12-07T00:00:00Z"},
            "author": {"handle": "example.bsky.social"},
            "likeCount": 3, "repostCount": 1, "replyCount": 0,
        }}]}
        with patch("intelligence.connectors.public_sources._get_json",
                   side_effect=[SourceHTTPError(403, "Forbidden"), response]) as get_json:
            rows = bluesky("gaming", 10)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["metrics"]["likes"], 3)
        self.assertIn("api.bsky.app", get_json.call_args_list[1].args[0])

    def test_github_search_uses_broader_query(self):
        from unittest.mock import patch
        from intelligence.connectors.public_sources import github_repositories

        with patch("intelligence.connectors.public_sources._get_json", return_value={"items": []}) as get_json:
            github_repositories()
        self.assertIn("shorts", get_json.call_args.args[0])
        self.assertIn("clipper", get_json.call_args.args[0])


    def test_cross_source_report_keeps_source_metrics_separate(self):
        from intelligence.cross_source_intelligence import build_source_report

        with tempfile.TemporaryDirectory() as folder:
            db_path = Path(folder) / "scout.sqlite3"
            db = connect(db_path)
            upsert_observation(db, {
                "source_id": "github", "external_id": "repo-1",
                "category": "developer_tools", "title": "Minecraft Shorts clipper",
                "metrics": {"stars": 100}, "payload": {"language": "Python"},
            })
            upsert_observation(db, {
                "source_id": "huggingface", "external_id": "dataset-1",
                "category": "datasets", "title": "Fortnite gameplay dataset",
                "metrics": {"downloads": 500}, "payload": {"tags": ["video"]},
            })
            db.close()
            report = build_source_report(db_path)

        self.assertEqual(report["total_observations"], 2)
        self.assertEqual(len(report["sources"]), 2)
        by_topic = {item["topic"]: item for item in report["topic_signals"]}
        self.assertEqual(by_topic["minecraft"]["by_source"], {"github": 1})
        self.assertEqual(by_topic["fortnite"]["by_source"], {"huggingface": 1})
        self.assertEqual(by_topic["minecraft"]["interpretation"],
                         "discovery_coverage_only_not_a_virality_score")

    def test_observation_upsert_and_training_default(self):
        with tempfile.TemporaryDirectory() as folder:
            db = connect(Path(folder) / "scout.sqlite3")
            item = {"source_id": "gdelt", "external_id": "https://example.test/a",
                    "title": "Example", "category": "news"}
            upsert_observation(db, item)
            upsert_observation(db, {**item, "title": "Updated"})
            self.assertEqual(count_observations(db, "gdelt"), 1)
            row = db.execute("SELECT title,training_eligible,rights_status FROM observations").fetchone()
            self.assertEqual(row["title"], "Updated")
            self.assertEqual(row["training_eligible"], 0)
            self.assertEqual(row["rights_status"], "metadata_only")
            db.close()

if __name__ == "__main__":
    unittest.main()
