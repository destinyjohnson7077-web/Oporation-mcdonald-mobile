import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from intelligence.clip_production import produce_clips, select_ranked_candidates


class CandidateSelectionTests(unittest.TestCase):
    def test_selects_highest_scoring_non_overlapping_windows(self):
        candidates = [
            {"start": 0, "end": 30, "score": 50},
            {"start": 10, "end": 40, "score": 99},
            {"start": 35, "end": 65, "score": 80},
            {"start": 70, "end": 100, "score": 75},
        ]
        selected = select_ranked_candidates(candidates, 3)
        self.assertEqual([item["start"] for item in selected], [10, 35, 70])
        self.assertEqual([item["score"] for item in selected], [99, 80, 75])

    def test_selection_respects_limit_and_discards_invalid_windows(self):
        candidates = [
            {"start": 0, "end": 0, "score": 100},
            {"start": 1, "end": 11, "score": 90},
            {"start": 20, "end": 30, "score": 80},
        ]
        self.assertEqual(len(select_ranked_candidates(candidates, 1)), 1)


class ProductionTests(unittest.TestCase):
    def test_production_renders_selected_windows_and_reports_qc(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.mp4"
            source.write_bytes(b"authorized test source")
            output = root / "outputs"
            candidates = [
                {"start": 0, "end": 20, "duration": 20, "score": 88,
                 "signals": ["low dead-air"]},
                {"start": 30, "end": 50, "duration": 20, "score": 76,
                 "signals": ["frequent scene changes"]},
            ]
            progress = []
            with patch("intelligence.clip_production.shutil.which", return_value="/usr/bin/ffmpeg"), \
                 patch("intelligence.clip_production.analyze_video",
                       return_value={"candidates": candidates}), \
                 patch("intelligence.clip_production.subprocess.run"), \
                 patch("intelligence.clip_production.probe_clip",
                       return_value={"duration_seconds": 20.0, "width": 1080,
                                     "height": 1920, "has_audio": True,
                                     "quality_status": "passed"}):
                result = produce_clips(
                    source, output, clip_seconds=20, clip_count=2,
                    progress_callback=lambda percent, names: progress.append((percent, names)),
                    filename_prefix="testjob",
                )
            self.assertEqual([item["filename"] for item in result],
                             ["testjob_highlight_01.mp4", "testjob_highlight_02.mp4"])
            self.assertEqual([item["score"] for item in result], [88, 76])
            self.assertEqual(progress[-1][0], 100)
            self.assertEqual(progress[-1][1], ["testjob_highlight_01.mp4", "testjob_highlight_02.mp4"])

    def test_missing_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(FileNotFoundError):
                produce_clips(Path(temp) / "missing.mp4", Path(temp) / "out")


if __name__ == "__main__":
    unittest.main()
