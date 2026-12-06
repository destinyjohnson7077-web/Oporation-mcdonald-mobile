import tempfile
import unittest
from pathlib import Path

from security.local_secrets import load_or_create_secret_key


class LocalSecretKeyTests(unittest.TestCase):
    def test_creates_and_reuses_a_persistent_random_key(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config" / "flask_secret_key"
            first = load_or_create_secret_key(path)
            second = load_or_create_secret_key(path)
        self.assertEqual(first, second)
        self.assertEqual(len(first), 64)
        self.assertNotEqual(first, "change-this-local-development-secret")

    def test_environment_secret_takes_precedence_without_writing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config" / "flask_secret_key"
            value = load_or_create_secret_key(path, "  externally-configured-secret  ")
            self.assertEqual(value, "externally-configured-secret")
            self.assertFalse(path.exists())

    def test_empty_existing_file_is_replaced_with_random_key(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "flask_secret_key"
            path.write_text("", encoding="utf-8")
            key = load_or_create_secret_key(path)
            self.assertEqual(path.read_text(encoding="utf-8"), key)
            self.assertEqual(len(key), 64)

    def test_existing_local_key_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "flask_secret_key"
            path.write_text("existing-secret", encoding="utf-8")
            self.assertEqual(load_or_create_secret_key(path), "existing-secret")


if __name__ == "__main__":
    unittest.main()
