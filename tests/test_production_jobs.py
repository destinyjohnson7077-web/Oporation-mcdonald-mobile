import json
import tempfile
import unittest
from pathlib import Path

from intelligence.production_jobs import delete_job, load_jobs, recover_jobs, save_jobs, upsert_job


class ProductionJobStoreTests(unittest.TestCase):
    def test_upsert_persists_and_updates_timestamp(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "data" / "jobs.json"
            first = upsert_job(path, {"id": "abc", "status": "queued", "progress": 0})
            second = upsert_job(path, {"id": "abc", "status": "processing", "progress": 25})
            self.assertEqual(load_jobs(path)["abc"]["status"], "processing")
            self.assertGreaterEqual(second["updated_at"], first["updated_at"])
            self.assertFalse(path.with_name(path.name + ".tmp").exists())

    def test_recovery_marks_inflight_for_review_but_keeps_queued(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "jobs.json"
            save_jobs(path, {
                "running": {"id": "running", "status": "processing"},
                "waiting": {"id": "waiting", "status": "queued"},
                "done": {"id": "done", "status": "complete"},
            })
            recovered = recover_jobs(path)
            self.assertEqual(recovered["running"]["status"], "needs_review")
            self.assertIn("automatic rerun is disabled", recovered["running"]["error"])
            self.assertEqual(recovered["waiting"]["status"], "queued")
            self.assertEqual(recovered["done"]["status"], "complete")

    def test_delete_removes_only_record(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "jobs.json"
            save_jobs(path, {"abc": {"id": "abc", "source_path": "uploads/source.mp4"}})
            self.assertTrue(delete_job(path, "abc"))
            self.assertFalse(delete_job(path, "abc"))
            self.assertEqual(load_jobs(path), {})


if __name__ == "__main__":
    unittest.main()
