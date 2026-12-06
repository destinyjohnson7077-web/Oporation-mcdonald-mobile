import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from app import app


class ScoutDashboardRouteTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        self.client = app.test_client()

    def test_scout_intelligence_page_renders_without_report(self):
        response = self.client.get("/scout-intelligence")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Scout Brain", response.data)
        self.assertIn(b"No Scout Brain report yet", response.data)

    def test_scout_status_page_renders_without_snapshots(self):
        response = self.client.get("/scout-status")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Video-by-video status", response.data)

    def test_home_page_links_to_intelligence(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"/scout-intelligence", response.data)


    def test_analytics_sync_requires_connected_account(self):
        with patch("app.get_youtube_client", return_value=None):
            response = self.client.post("/analytics/sync")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/", response.headers["Location"])

    def test_scout_status_reads_legacy_concatenated_snapshots(self):
        row = {
            "video_id": "abc12345678",
            "category": "minecraft",
            "title": "Legacy snapshot video",
            "channel_title": "Example",
            "collected_at": datetime.now(timezone.utc).isoformat(),
            "views": 123,
            "likes": 4,
            "comments": 1,
        }
        with tempfile.TemporaryDirectory() as folder:
            data_dir = Path(folder) / "data"
            data_dir.mkdir()
            (data_dir / "scout_training_data.jsonl").write_text(
                json.dumps(row) + r"\n", encoding="utf-8"
            )
            with patch("app.BASE_DIR", Path(folder)):
                response = self.client.get("/scout-status")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Legacy snapshot video", response.data)


if __name__ == "__main__":
    unittest.main()
