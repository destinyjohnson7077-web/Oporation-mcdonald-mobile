import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import facebook_reels_uploader as uploader


class FacebookQueueTests(unittest.TestCase):
    def test_queue_requires_separate_facebook_approval(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            queue = [{"id": "yt-only", "file": "outputs/a.mp4",
                      "approved": True, "rights_confirmed": True}]
            uploader.write_json(root / "queue.json", queue)
            with patch.multiple(uploader, QUEUE_FILE=root / "queue.json",
                                STATE_FILE=root / "state.json", LOCK_FILE=root / "lock"):
                result = uploader.process_queue()
                self.assertEqual(result["uploaded"], 0)
                self.assertEqual(result["failed"], 0)

    def test_reels_draft_is_default_and_public_requires_explicit_flag(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            media_dir = root / "outputs"
            media_dir.mkdir()
            media = media_dir / "clip.mp4"
            media.write_bytes(b"video")
            item = {"file": "outputs/clip.mp4", "facebook_approved": True,
                    "facebook_rights_confirmed": True}
            with patch.object(uploader, "BASE", root), \
                 patch.object(uploader, "ALLOWED_ROOTS", ((root / "outputs").resolve(), (root / "uploads").resolve())), \
                 patch.object(uploader, "graph_post", side_effect=[
                     {"video_id": "fb1", "upload_url": "https://upload.example"},
                     {"success": True, "post_id": "post1"}]) as graph_post, \
                 patch.object(uploader.requests, "post") as upload:
                upload.return_value.ok = True
                upload.return_value.content = b"{}"
                upload.return_value.json.return_value = {}
                result = uploader.upload_reel(item, "page1", "token")
                finish_args = graph_post.call_args_list[-1].args[2]
                self.assertEqual(finish_args["video_state"], "DRAFT")
                self.assertEqual(result["video_id"], "fb1")

    def test_public_reels_requires_separate_publish_approval(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "outputs").mkdir()
            (root / "outputs" / "clip.mp4").write_bytes(b"video")
            item = {"file": "outputs/clip.mp4", "facebook_approved": True,
                    "facebook_rights_confirmed": True, "facebook_publish_approved": True}
            with patch.object(uploader, "BASE", root), \
                 patch.object(uploader, "ALLOWED_ROOTS", ((root / "outputs").resolve(), (root / "uploads").resolve())), \
                 patch.object(uploader, "graph_post", side_effect=[
                     {"video_id": "fb1", "upload_url": "https://upload.example"},
                     {"success": True, "post_id": "post1"}]) as graph_post, \
                 patch.object(uploader.requests, "post") as upload:
                upload.return_value.ok = True
                upload.return_value.content = b"{}"
                upload.return_value.json.return_value = {}
                uploader.upload_reel(item, "page1", "token")
                finish_args = graph_post.call_args_list[-1].args[2]
                self.assertEqual(finish_args["video_state"], "PUBLISHED")


if __name__ == "__main__":
    unittest.main()
