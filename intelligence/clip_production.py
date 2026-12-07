"""Rank, render, and quality-check vertical clips from authorized local media.

The ranking is an explainable FFmpeg signal heuristic, not a trained model or
a prediction of virality. This module never downloads or uploads media.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

from intelligence.clip_intelligence import analyze_video


def select_ranked_candidates(candidates: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """Choose highest-scoring non-overlapping windows, returned chronologically."""
    chosen: list[dict[str, Any]] = []
    for candidate in sorted(candidates, key=lambda item: float(item.get("score", 0)), reverse=True):
        start = float(candidate["start"])
        end = float(candidate["end"])
        if end <= start:
            continue
        if all(
            min(end, float(item["end"])) <= max(start, float(item["start"]))
            for item in chosen
        ):
            chosen.append(candidate)
        if len(chosen) >= max(1, min(int(limit), 10)):
            break
    return sorted(chosen, key=lambda item: float(item["start"]))


def probe_clip(path: str | Path) -> dict[str, Any]:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration:stream=codec_type,width,height",
            "-of", "json", str(path),
        ],
        capture_output=True, text=True, timeout=120, check=True,
    )
    payload = json.loads(result.stdout or "{}")
    video = next((s for s in payload.get("streams", []) if s.get("codec_type") == "video"), {})
    duration = float(payload.get("format", {}).get("duration", 0) or 0)
    width, height = int(video.get("width", 0)), int(video.get("height", 0))
    if duration <= 0 or width != 1080 or height != 1920:
        raise RuntimeError(f"Rendered clip failed QC: duration={duration:.2f}s, dimensions={width}x{height}.")
    return {
        "duration_seconds": round(duration, 2),
        "width": width,
        "height": height,
        "has_audio": any(s.get("codec_type") == "audio" for s in payload.get("streams", [])),
        "quality_status": "passed",
    }


def produce_clips(
    source_path: str | Path,
    output_dir: str | Path,
    clip_seconds: int = 30,
    clip_count: int = 5,
    progress_callback: Callable[[int, list[str]], None] | None = None,
    filename_prefix: str = "clip",
) -> list[dict[str, Any]]:
    source = Path(source_path).expanduser().resolve()
    root = Path(output_dir).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError("Authorized source video was not found.")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("FFmpeg and ffprobe are required. In Termux, install them with: pkg install ffmpeg.")
    root.mkdir(parents=True, exist_ok=True)
    clip_seconds = max(10, min(int(clip_seconds), 180))
    clip_count = max(1, min(int(clip_count), 10))
    report = analyze_video(source, clip_seconds=clip_seconds, max_candidates=25)
    selected = select_ranked_candidates(report["candidates"], clip_count)
    if not selected:
        raise RuntimeError("The analyzer did not find any usable clip windows.")
    results: list[dict[str, Any]] = []
    made: list[str] = []
    for index, candidate in enumerate(selected, start=1):
        filename = f"{filename_prefix}_highlight_{index:02d}.mp4"
        output = (root / filename).resolve()
        if output.parent != root:
            raise RuntimeError("Invalid output filename.")
        command = [
            "ffmpeg", "-hide_banner", "-y", "-ss", str(candidate["start"]),
            "-i", str(source), "-t", str(candidate["duration"]),
            "-map", "0:v:0", "-map", "0:a?",
            "-vf", "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2",
            "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(output),
        ]
        try:
            subprocess.run(command, capture_output=True, text=True, timeout=3600, check=True)
            quality = probe_clip(output)
        except Exception:
            output.unlink(missing_ok=True)
            raise
        result = {
            "filename": filename,
            "start_seconds": candidate["start"],
            "end_seconds": candidate["end"],
            "score": candidate["score"],
            "score_type": candidate.get("score_type", "heuristic_signal_score_not_a_virality_prediction"),
            "signals": candidate.get("signals", []),
            "quality": quality,
        }
        results.append(result)
        made.append(filename)
        if progress_callback:
            progress_callback(int(index / len(selected) * 100), made[:])
    return results
