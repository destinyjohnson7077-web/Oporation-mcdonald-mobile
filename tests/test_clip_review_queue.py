import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as dashboard
from intelligence.clip_review_queue import add_candidate, read_queue, update_review


class ClipReviewQueueServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.output = self.root / "outputs"
        self.output.mkdir()
        self.queue = self.root / "data" / "clip_review_queue.json"
        (self.output / "sample_clip.mp4").write_bytes(b"test-video")

    def tearDown(self):
        self.temp.cleanup()

    def test_add_requires_rights_and_permission_reference(self):
        ok, _ = add_candidate(self.queue, self.output, "sample_clip.mp4", "owner-created", False)
        self.assertFalse(ok)
        ok, _ = add_candidate(self.queue, self.output, "sample_clip.mp4", "", True)
        self.assertFalse(ok)
        self.assertEqual(read_queue(self.queue), [])

    def test_add_valid_clip_and_prevent_duplicate(self):
        ok, message = add_candidate(self.queue, self.output, "sample_clip.mp4", "owner-created", True)
        self.assertTrue(ok, message)
        item = read_queue(self.queue)[0]
        self.assertEqual(item["status"], "pending_review")
        self.assertTrue(item["rights_confirmed"])
        self.assertEqual(item["permission_record_id"], "owner-created")
        ok, _ = add_candidate(self.queue, self.output, "sample_clip.mp4", "owner-created", True)
        self.assertFalse(ok)

    def test_reject_and_approve_transitions_are_guarded(self):
        add_candidate(self.queue, self.output, "sample_clip.mp4", "owner-created", True)
        item = read_queue(self.queue)[0]
        ok, status = update_review(self.queue, item["id"], "approve")
        self.assertTrue(ok)
        self.assertEqual(status, "approved")
        ok, message = update_review(self.queue, item["id"], "reject")
        self.assertFalse(ok)
        self.assertIn("awaiting review", message)


class ClipReviewDashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.output = self.root / "outputs"
        self.output.mkdir()
        (self.output / "rendered.mp4").write_bytes(b"test-video")
        data = self.root / "data"
        data.mkdir()
        self.review_path = data / "clip_review_queue.json"
        self.upload_path = data / "upload_queue.json"
        self.client = dashboard.app.test_client()
        self.patches = [
            patch.object(dashboard, "OUTPUT_DIR", self.output),
            patch.object(dashboard, "CLIP_REVIEW_QUEUE_FILE", self.review_path),
            patch.object(dashboard, "UPLOAD_QUEUE_FILE", self.upload_path),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def test_review_page_lists_rendered_clip_and_preview(self):
        response = self.client.get("/clip-review")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"rendered.mp4", response.data)
        preview = self.client.get("/clip-review/media/rendered.mp4")
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.data, b"test-video")

    def test_end_to_end_review_creates_unapproved_private_upload_draft(self):
        self.client.post("/clip-review/add", data={
            "filename": "rendered.mp4",
            "permission_record_id": "owner-created",
            "rights_confirmed": "yes",
        })
        item = json.loads(self.review_path.read_text(encoding="utf-8"))[0]
        self.assertEqual(item["status"], "pending_review")
        self.client.post("/clip-review/decision", data={"id": item["id"], "decision": "approve"})
        self.client.post("/clip-review/send-to-upload", data={
            "id": item["id"],
            "title": "My reviewed clip",
            "description": "Reviewed and ready for a separate approval.",
            "tags": "shorts, gaming",
        })
        draft = json.loads(self.upload_path.read_text(encoding="utf-8"))[0]
        updated = json.loads(self.review_path.read_text(encoding="utf-8"))[0]
        self.assertEqual(updated["status"], "added_to_upload_queue")
        self.assertEqual(draft["file"], "outputs/rendered.mp4")
        self.assertEqual(draft["title"], "My reviewed clip")
        self.assertTrue(draft["rights_confirmed"])
        self.assertFalse(draft["approved"])
        self.assertFalse(draft["publish_approved"])
        self.assertEqual(draft["privacyStatus"], "private")

    def test_unapproved_clip_cannot_be_sent_to_upload_queue(self):
        self.client.post("/clip-review/add", data={
            "filename": "rendered.mp4",
            "permission_record_id": "owner-created",
            "rights_confirmed": "yes",
        })
        item = json.loads(self.review_path.read_text(encoding="utf-8"))[0]
        response = self.client.post("/clip-review/send-to-upload", data={"id": item["id"]})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(self.upload_path.exists())

    def test_media_route_rejects_path_traversal(self):
        response = self.client.get("/clip-review/media/%2e%2e%2fsecret.mp4")
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
