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
