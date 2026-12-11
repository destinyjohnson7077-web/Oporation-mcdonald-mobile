import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import viral_voltage_uploader as uploader


class HttpFailure(Exception):
    def __init__(self, status):
        super().__init__(f"HTTP {status}")
        self.status_code = status


class FakeRequest:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def next_chunk(self):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return None, outcome


class UploadReliabilityTests(unittest.TestCase):
    def test_retries_transient_error_on_same_resumable_request(self):
        request = FakeRequest([HttpFailure(503), {"id": "yt123"}])
        delays = []
        result = uploader.finish_resumable_upload(request, sleep_fn=delays.append)
        self.assertEqual(result, {"id": "yt123"})
        self.assertEqual(request.calls, 2)
        self.assertEqual(delays, [2])

    def test_exponential_backoff_is_capped(self):
        self.assertEqual(uploader.retry_delay(HttpFailure(503), 1), 2)
        self.assertEqual(uploader.retry_delay(HttpFailure(503), 2), 4)
        self.assertEqual(uploader.retry_delay(HttpFailure(503), 9), 60)

    def test_retry_after_header_is_respected_and_capped(self):
        exc = HttpFailure(429)
        exc.resp = type("Response", (), {"headers": {"Retry-After": "120"}})()
        self.assertEqual(uploader.retry_delay(exc, 1), 60)

    def test_non_transient_error_is_not_retried(self):
        request = FakeRequest([HttpFailure(400)])
        delays = []
        with self.assertRaises(HttpFailure):
            uploader.finish_resumable_upload(request, sleep_fn=delays.append)
        self.assertEqual(request.calls, 1)
        self.assertEqual(delays, [])

    def test_retry_exhaustion_marks_uncertain_not_safe_to_repeat(self):
        request = FakeRequest([HttpFailure(503)] * 6)
        delays = []
        with self.assertRaises(uploader.RetryExhaustedError):
            uploader.finish_resumable_upload(request, sleep_fn=delays.append)
        self.assertEqual(request.calls, 6)
        self.assertEqual(delays, [2, 4, 8, 16, 32])

    def test_worker_lock_rejects_second_process_and_releases(self):
        with tempfile.TemporaryDirectory() as folder:
            lock = Path(folder) / "worker.lock"
            with uploader.worker_lock(lock):
                self.assertTrue(lock.exists())
                with self.assertRaisesRegex(RuntimeError, "already running"):
                    with uploader.worker_lock(lock):
                        pass
            self.assertFalse(lock.exists())

    def test_successful_upload_is_persisted_and_not_repeated(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            queue_path, state_path, lock_path = root / "queue.json", root / "state.json", root / "lock"
            item = {"id": "job-1", "file": "outputs/clip.mp4", "status": "pending",
                    "approved": True, "rights_confirmed": True, "privacyStatus": "private"}
            uploader.write_json(queue_path, [item])
            with patch.multiple(uploader, QUEUE_FILE=queue_path, STATE_FILE=state_path, LOCK_FILE=lock_path), \
                 patch.object(uploader, "get_client", return_value=object()) as get_client, \
                 patch.object(uploader, "upload_one", return_value="remote-1") as upload_one:
                first = uploader.process_queue()
                second = uploader.process_queue()
                saved = uploader.read_json(queue_path, [])
                self.assertEqual(first["uploaded"], 1)
                self.assertEqual(second["uploaded"], 0)
                self.assertEqual(saved[0]["status"], "uploaded")
                self.assertEqual(saved[0]["youtube_video_id"], "remote-1")
                upload_one.assert_called_once()
                get_client.assert_called_once()

    def test_channel_upload_limit_pauses_remaining_queue(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            queue_path, state_path, lock_path = root / "queue.json", root / "state.json", root / "lock"
            items = [
                {"id": "limited", "file": "outputs/a.mp4", "status": "pending",
                 "approved": True, "rights_confirmed": True, "privacyStatus": "public",
                 "publish_approved": True},
                {"id": "later", "file": "outputs/b.mp4", "status": "pending",
                 "approved": True, "rights_confirmed": True, "privacyStatus": "public",
                 "publish_approved": True},
            ]
            uploader.write_json(queue_path, items)
            failure = Exception("upload limit")
            failure.content = b'{"error":{"errors":[{"reason":"uploadLimitExceeded"}]}}'
            with patch.multiple(uploader, QUEUE_FILE=queue_path, STATE_FILE=state_path, LOCK_FILE=lock_path), \\
                 patch.object(uploader, "get_client", return_value=object()), \\
                 patch.object(uploader, "upload_one", side_effect=failure) as upload_one:
                result = uploader.process_queue()
                saved = uploader.read_json(queue_path, [])
                state = uploader.read_json(state_path, {})
                self.assertTrue(result["paused"])
                self.assertEqual(saved[0]["status"], "paused_upload_limit")
                self.assertEqual(saved[1]["status"], "pending")
                self.assertEqual(state["_global_pause"]["reason"], "uploadLimitExceeded")
                self.assertEqual(upload_one.call_count, 1)
                second = uploader.process_queue()
                self.assertTrue(second["paused"])
                upload_one.assert_called_once()

    def test_interrupted_upload_is_quarantined_for_manual_review(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            queue_path, state_path, lock_path = root / "queue.json", root / "state.json", root / "lock"
            item = {"id": "job-2", "file": "outputs/clip.mp4", "status": "uploading",
                    "approved": True, "rights_confirmed": True}
            uploader.write_json(queue_path, [item])
            with patch.multiple(uploader, QUEUE_FILE=queue_path, STATE_FILE=state_path, LOCK_FILE=lock_path), \
                 patch.object(uploader, "get_client") as get_client:
                result = uploader.process_queue()
                saved = uploader.read_json(queue_path, [])
                self.assertEqual(result["uploaded"], 0)
                self.assertEqual(saved[0]["status"], "needs_review")
                self.assertIn("Check YouTube Studio", saved[0]["error"])
                get_client.assert_not_called()


if __name__ == "__main__":
    unittest.main()
