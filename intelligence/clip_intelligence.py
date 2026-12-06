"""Lightweight, explainable clip intelligence using FFmpeg only.

This module analyzes a local video file that the user owns or is authorized to edit.
It does not download media, upload content, or claim to train a machine-learning model.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any


def _run(command: list[str], timeout: int = 1800) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=False
        )
    except FileNotFoundError as exc:
        raise RuntimeError(f"Required executable not found: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Analysis timed out while running {command[0]}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "Unknown FFmpeg error")[-3000:]
        raise RuntimeError(detail)
    return result


def probe_duration(video: Path) -> float:
    result = _run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(video)
    ])
    try:
        duration = float(result.stdout.strip())
    except ValueError as exc:
        raise RuntimeError("Could not read video duration with ffprobe.") from exc
    if duration <= 0:
        raise RuntimeError("Video duration must be greater than zero.")
    return duration


def detect_silence(video: Path, noise_db: float = -35.0,
                   minimum_seconds: float = 0.45) -> list[dict[str, float]]:
    """Return silence intervals from FFmpeg's silencedetect filter."""
    result = _run([
        "ffmpeg", "-hide_banner", "-i", str(video),
        "-map", "0:a:0", "-vn",
        "-af", f"silencedetect=noise={noise_db}dB:d={minimum_seconds}",
        "-f", "null", "-"
    ])
    starts: list[float] = []
    intervals: list[dict[str, float]] = []
    for line in result.stderr.splitlines():
        start_match = re.search(r"silence_start:\s*([0-9.]+)", line)
        end_match = re.search(
            r"silence_end:\s*([0-9.]+).*?silence_duration:\s*([0-9.]+)", line
        )
        if start_match:
            starts.append(float(start_match.group(1)))
        if end_match:
            end = float(end_match.group(1))
            length = float(end_match.group(2))
            start = starts.pop(0) if starts else max(0.0, end - length)
            intervals.append({"start": start, "end": end, "duration": length})
    if starts:
        intervals.append({
            "start": starts[-1], "end": -1.0, "duration": 0.0
        })
    return intervals


def detect_scene_changes(video: Path, threshold: float = 0.30) -> list[float]:
    """Return timestamps of frames whose FFmpeg scene-change score exceeds threshold."""
    result = _run([
        "ffmpeg", "-hide_banner", "-i", str(video), "-an",
        "-vf", f"select='gt(scene,{threshold})',showinfo",
        "-fps_mode", "passthrough", "-f", "null", "-"
    ])
    times = []
    for line in result.stderr.splitlines():
        if "showinfo" not in line:
            continue
        match = re.search(r"pts_time:([0-9.]+)", line)
        if match:
            times.append(float(match.group(1)))
    return sorted(set(times))


def _overlap_seconds(start: float, end: float,
                     intervals: list[dict[str, float]]) -> float:
    total = 0.0
    for item in intervals:
        left = max(start, item["start"])
        right = end if item["end"] < 0 else min(end, item["end"])
        if right > left:
            total += right - left
    return min(end - start, total)


def score_segments(duration: float, silence: list[dict[str, float]],
                   scenes: list[float], clip_seconds: int = 30,
                   step_seconds: int = 3, max_candidates: int = 10) -> list[dict[str, Any]]:
    """Rank overlapping windows using transparent audio/silence/visual-activity heuristics."""
    clip_seconds = max(5, min(int(clip_seconds), 180))
    step_seconds = max(1, min(int(step_seconds), 15))
    window = min(float(clip_seconds), duration)
    if duration <= window:
        starts = [0.0]
    else:
        last_start = max(0.0, duration - window)
        starts = []
        cursor = 0.0
        while cursor < last_start:
            starts.append(cursor)
            cursor += step_seconds
        starts.append(last_start)

    scored = []
    for start in starts:
        end = min(duration, start + window)
        silent_seconds = _overlap_seconds(start, end, silence)
        silence_ratio = silent_seconds / max(0.001, end - start)
        scene_count = sum(start <= point < end for point in scenes)
        scene_rate = scene_count / max(1.0, (end - start) / 10.0)
        # Bounded components: low dead-air is useful; scene changes suggest visual movement.
        audio_score = max(0.0, min(100.0, 100.0 * (1.0 - silence_ratio)))
        visual_score = min(100.0, scene_rate * 35.0)
        total = round(audio_score * 0.65 + visual_score * 0.35, 1)
        scored.append({
            "start": round(start, 2),
            "end": round(end, 2),
            "duration": round(end - start, 2),
            "score": total,
            "audio_activity_score": round(audio_score, 1),
            "visual_change_score": round(visual_score, 1),
            "silence_seconds": round(silent_seconds, 2),
            "scene_changes": scene_count,
            "signals": [
                "low dead-air" if silence_ratio < 0.15 else "some or substantial silence",
                "frequent scene changes" if scene_count >= 3 else "limited scene changes",
            ],
            "score_type": "heuristic_signal_score_not_a_virality_prediction",
        })

    scored.sort(key=lambda item: item["score"], reverse=True)
    selected: list[dict[str, Any]] = []
    for candidate in scored:
        # Avoid returning many nearly identical overlapping candidates.
        if all(
            abs(candidate["start"] - chosen["start"]) >= window * 0.75
            for chosen in selected
        ):
            selected.append(candidate)
        if len(selected) >= max(1, min(int(max_candidates), 25)):
            break
    return sorted(selected, key=lambda item: item["start"])


def analyze_video(video_path: str | Path, clip_seconds: int = 30,
                  max_candidates: int = 10) -> dict[str, Any]:
    video = Path(video_path).expanduser().resolve()
    if not video.is_file():
        raise FileNotFoundError(f"Video file does not exist: {video}")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("Install FFmpeg and ffprobe before running clip intelligence.")
    duration = probe_duration(video)
    try:
        silence = detect_silence(video)
    except RuntimeError as exc:
        # Silent/no-audio videos still receive visual-only candidate scores.
        if "matches no streams" not in str(exc).lower() and "stream map" not in str(exc).lower():
            raise
        silence = [{"start": 0.0, "end": duration, "duration": duration}]
    scenes = detect_scene_changes(video)
    candidates = score_segments(
        duration, silence, scenes, clip_seconds=clip_seconds,
        max_candidates=max_candidates
    )
    return {
        "video": video.name,
        "duration_seconds": round(duration, 2),
        "analysis": {
            "silence_intervals": len(silence),
            "scene_changes": len(scenes),
            "method": "FFmpeg silencedetect + scene filter; transparent heuristic scoring",
            "limitations": [
                "Does not understand speech, jokes, story context, or emotional meaning.",
                "A high score is not a prediction of views, retention, or virality.",
                "Human review is required before rendering or publishing clips."
            ],
        },
        "candidates": candidates,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Analyze an authorized local video and rank candidate highlight windows."
    )
    parser.add_argument("video", help="Path to a video you own or are authorized to edit")
    parser.add_argument("--clip-seconds", type=int, default=30)
    parser.add_argument("--max-candidates", type=int, default=10)
    parser.add_argument("--output", help="Optional JSON report path")
    args = parser.parse_args()
    report = analyze_video(
        args.video, clip_seconds=args.clip_seconds,
        max_candidates=args.max_candidates
    )
    rendered = json.dumps(report, indent=2)
    if args.output:
        Path(args.output).expanduser().write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
