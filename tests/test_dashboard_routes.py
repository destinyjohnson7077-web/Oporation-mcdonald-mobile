import unittest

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


if __name__ == "__main__":
    unittest.main()
