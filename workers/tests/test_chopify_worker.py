import json
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chopify_worker import load_manifest, validate_source


class WorkerSafetyTests(unittest.TestCase):
    def test_rejects_unauthorized_job(self):
        with tempfile.TemporaryDirectory() as folder:
            manifest = Path(folder) / "job.json"
            manifest.write_text(json.dumps({
                "job_id": "test-1",
                "source_path": "video.mp4",
                "permission_record_id": "ref-1",
                "authorized": False
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not marked as authorized"):
                load_manifest(manifest)

    def test_rejects_missing_permission_reference(self):
        with tempfile.TemporaryDirectory() as folder:
            manifest = Path(folder) / "job.json"
            manifest.write_text(json.dumps({
                "job_id": "test-1",
                "source_path": "video.mp4",
                "permission_record_id": "",
                "authorized": True
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "permission_record_id"):
                load_manifest(manifest)

    def test_rejects_remote_url(self):
        with self.assertRaisesRegex(ValueError, "Only local source paths"):
            validate_source("https://youtube.com/watch?v=example")

    def test_rejects_nonexistent_file(self):
        with self.assertRaises(FileNotFoundError):
            validate_source("Z:/definitely-not-a-real-video.mp4")


if __name__ == "__main__":
    unittest.main()
