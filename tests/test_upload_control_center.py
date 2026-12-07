import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as dashboard


class UploadControlCenterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        (root / "data").mkdir()
        (root / "uploads").mkdir()
        (root / "outputs").mkdir()
        self.queue_path = root / "data" / "upload_queue.json"
        self.state_path = root / "data" / "upload_state.json"
        self.client = dashboard.app.test_client()
        self.patches = [
            patch.object(dashboard, "UPLOAD_QUEUE_FILE", self.queue_path),
            patch.object(dashboard, "UPLOAD_WORKER_PID", root / "data" / "uploader.pid"),
            patch.object(dashboard, "UPLOAD_DIR", root / "uploads"),
            patch.object(dashboard, "OUTPUT_DIR", root / "outputs"),
            patch.object(dashboard, "BASE_DIR", root),
            patch.object(dashboard, "upload_worker_status", return_value={"running": False, "pid": None}),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def save_queue(self, items):
        self.queue_path.write_text(json.dumps(items), encoding="utf-8")

    def load_queue(self):
        return json.loads(self.queue_path.read_text(encoding="utf-8"))

    def test_control_center_shows_status_counts_and_history(self):
        self.save_queue([
            {"id": "a", "status": "pending"},
            {"id": "b", "status": "uploaded", "uploaded_at": "2026-12-07T10:00:00"},
            {"id": "c", "status": "failed", "attempt_count": 2, "error": "Network error"},
            {"id": "d", "status": "needs_review"},
        ])
        response = self.client.get("/upload-queue")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Upload status overview", response.data)
        self.assertIn(b">1</b> pending", response.data)
        self.assertIn(b">1</b> uploaded", response.data)
        self.assertIn(b"Network error", response.data)
        self.assertIn(b"2026-12-07T10:00:00", response.data)

    def test_failed_upload_can_be_requeued_without_changing_approvals(self):
        self.save_queue([{"id": "failed-1", "status": "failed", "approved": True,
                          "rights_confirmed": True, "privacyStatus": "private",
                          "attempt_count": 3, "error": "Temporary error"}])
        response = self.client.post("/upload-queue/retry", data={"id": "failed-1"})
        self.assertEqual(response.status_code, 302)
        item = self.load_queue()[0]
        self.assertEqual(item["status"], "pending")
        self.assertTrue(item["approved"])
        self.assertTrue(item["rights_confirmed"])
        self.assertEqual(item["privacyStatus"], "private")
        self.assertEqual(item["attempt_count"], 3)
        self.assertNotIn("error", item)

    def test_legacy_error_status_is_counted_and_retryable(self):
        self.save_queue([{"id": "legacy-1", "status": "error", "approved": True,
                          "rights_confirmed": True, "privacyStatus": "private"}])
        page = self.client.get("/upload-queue")
        self.assertIn(b">1</b> failed", page.data)
        self.client.post("/upload-queue/retry", data={"id": "legacy-1"})
        self.assertEqual(self.load_queue()[0]["status"], "pending")

    def test_uncertain_upload_requires_explicit_manual_confirmation(self):
        self.save_queue([{"id": "uncertain-1", "status": "needs_review", "approved": True,
                          "rights_confirmed": True, "privacyStatus": "private"}])
        self.client.post("/upload-queue/retry", data={"id": "uncertain-1"})
        self.assertEqual(self.load_queue()[0]["status"], "needs_review")
        response = self.client.post("/upload-queue/retry", data={
            "id": "uncertain-1", "confirmed_not_uploaded": "yes"
        })
        self.assertEqual(response.status_code, 302)
        item = self.load_queue()[0]
        self.assertEqual(item["status"], "pending")
        self.assertIn("manual_retry_confirmed_at", item)

    def test_retry_is_blocked_when_rights_or_approval_missing(self):
        self.save_queue([{"id": "blocked-1", "status": "failed",
                          "approved": True, "rights_confirmed": False}])
        self.client.post("/upload-queue/retry", data={"id": "blocked-1"})
        self.assertEqual(self.load_queue()[0]["status"], "failed")

    def test_uploaded_item_cannot_be_retried(self):
        self.save_queue([{"id": "done-1", "status": "uploaded",
                          "approved": True, "rights_confirmed": True}])
        self.client.post("/upload-queue/retry", data={"id": "done-1"})
        self.assertEqual(self.load_queue()[0]["status"], "uploaded")


if __name__ == "__main__":
    unittest.main()
