import unittest

from app import parse_youtube_duration


class YouTubeDurationTests(unittest.TestCase):
    def test_parses_seconds_minutes_and_hours(self):
        self.assertEqual(parse_youtube_duration("PT42S"), 42)
        self.assertEqual(parse_youtube_duration("PT3M7S"), 187)
        self.assertEqual(parse_youtube_duration("PT1H2M3S"), 3723)

    def test_parses_zero_and_rejects_invalid_duration(self):
        self.assertEqual(parse_youtube_duration("PT0S"), 0)
        self.assertEqual(parse_youtube_duration(""), 0)
        self.assertEqual(parse_youtube_duration("not-a-duration"), 0)
        self.assertEqual(parse_youtube_duration(None), 0)


if __name__ == "__main__":
    unittest.main()
