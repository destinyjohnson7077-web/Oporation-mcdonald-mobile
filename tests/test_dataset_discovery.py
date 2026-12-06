import importlib.util
import unittest
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "intelligence" / "dataset_discovery.py"
SPEC = importlib.util.spec_from_file_location("dataset_discovery", MODULE)
discovery = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(discovery)


class DatasetDiscoveryTests(unittest.TestCase):
    def test_license_status_is_conservative(self):
        self.assertEqual(
            discovery.license_status("cc-by-4.0"),
            "candidate_permissive_verify_terms",
        )
        self.assertEqual(
            discovery.license_status(""),
            "unknown_review_required",
        )
        self.assertEqual(
            discovery.license_status("CC BY-NC 4.0"),
            "restricted_or_conditional_review",
        )
        self.assertEqual(
            discovery.license_status("cc_by_nc_4_0"),
            "restricted_or_conditional_review",
        )
        self.assertEqual(
            discovery.license_status("CC BY-ND 4.0"),
            "restricted_or_conditional_review",
        )
        self.assertEqual(
            discovery.license_status("CC BY-SA 4.0"),
            "restricted_or_conditional_review",
        )
        self.assertEqual(
            discovery.license_status("Apache-2.0"),
            "candidate_permissive_verify_terms",
        )

    def test_relevance_score(self):
        score = discovery.relevance_score(
            "speech emotion",
            "Speech Emotion Recognition Dataset",
            "Audio clips labeled with emotion",
            "audio, speech",
        )
        self.assertGreaterEqual(score, 50)

    def test_normalized_record_has_stable_identity(self):
        first = discovery.normalize(
            "test", "123", "Audio Dataset", "Speech clips",
            "https://example.org/123", "cc-by-4.0", ["speech"],
            "speech", {"id": "123"},
        )
        second = discovery.normalize(
            "test", "123", "Audio Dataset", "Speech clips",
            "https://example.org/123", "cc-by-4.0", ["speech"],
            "speech", {"id": "123"},
        )
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(first["provider"], "test")
        self.assertIn("license_status", first)

    def test_metadata_only_source_policy(self):
        self.assertIn("huggingface", discovery.ADAPTERS)
        self.assertIn("zenodo", discovery.ADAPTERS)
        self.assertIn("ckan_datagov", discovery.ADAPTERS)
        self.assertNotIn("kaggle", discovery.ADAPTERS)


if __name__ == "__main__":
    unittest.main()
