"""Explainable ranking and topic summaries for Scout's public-metadata snapshots.

This is a deterministic heuristic layer, not a trained predictive model. It only
uses public YouTube metadata already collected by train_scout.py.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any, Iterable


def _number(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError):
        return default


def _timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def iter_json_objects(text: str) -> Iterable[dict[str, Any]]:
    """Read JSONL and legacy concatenated records separated by literal backslash-n."""
    decoder = json.JSONDecoder()
    position = 0
    while position < len(text):
        while position < len(text):
            if text[position].isspace():
                position += 1
            elif text.startswith(r"\n", position):
                position += 2
            else:
                break
        if position >= len(text):
            break
        value, end = decoder.raw_decode(text, position)
        if isinstance(value, dict):
            yield value
        position = end


def read_snapshots(path: str | Path) -> tuple[dict[tuple[str, str], list[dict[str, Any]]], int, int]:
    source = Path(path)
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    if not source.exists():
        return grouped, 0, 0
    text = source.read_text(encoding="utf-8")
    valid = 0
    malformed = 0
    decoder = json.JSONDecoder()
    position = 0
    while position < len(text):
        while position < len(text):
            if text[position].isspace():
                position += 1
            elif text.startswith(r"\n", position):
                position += 2
            else:
                break
        if position >= len(text):
            break
        try:
            row, end = decoder.raw_decode(text, position)
        except json.JSONDecodeError:
            malformed += 1
            newline = text.find("\n", position)
            if newline < 0:
                break
            position = newline + 1
            continue
        position = end
        if not isinstance(row, dict):
            malformed += 1
            continue
        video_id = str(row.get("video_id") or "").strip()
        category = str(row.get("category") or "").strip()
        if not video_id or not category:
            malformed += 1
            continue
        grouped[(video_id, category)].append(row)
        valid += 1
    for rows in grouped.values():
        rows.sort(key=lambda row: (
            _timestamp(row.get("collected_at")) or datetime.min.replace(tzinfo=timezone.utc),
            int(_number(row.get("snapshot_number"), 0)),
        ))
    return grouped, valid, malformed


def _candidate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    latest = rows[-1]
    views = max(0.0, _number(latest.get("views")))
    likes = max(0.0, _number(latest.get("likes")))
    comments = max(0.0, _number(latest.get("comments")))
    age_hours = max(1.0, _number(latest.get("age_hours"), 24.0))
    velocity = max(0.0, _number(latest.get("views_per_hour"), views / age_hours))
    engagement = max(0.0, _number(
        latest.get("engagement_rate"),
        (likes + comments) / max(views, 1.0),
    ))

    previous = rows[-2] if len(rows) > 1 else None
    observed_velocity = None
    if previous:
        elapsed = _number(latest.get("hours_since_previous_snapshot"))
        if elapsed <= 0:
            first = _timestamp(previous.get("collected_at"))
            second = _timestamp(latest.get("collected_at"))
            if first and second:
                elapsed = max(0.0, (second - first).total_seconds() / 3600)
        delta = _number(latest.get("views_delta"), -1)
        if elapsed > 0 and delta >= 0:
            observed_velocity = delta / elapsed

    velocity_score = min(100.0, math.log1p(velocity) / math.log1p(10000.0) * 100.0)
    engagement_score = min(100.0, engagement / 0.05 * 100.0)
    if observed_velocity is None:
        momentum_score = 50.0
        momentum_status = "awaiting_second_snapshot"
    else:
        ratio = observed_velocity / max(velocity, 1.0)
        momentum_score = min(100.0, max(0.0, ratio * 50.0))
        momentum_status = "measured"

    snapshot_count = len(rows)
    freshness = 0.0
    collected_at = _timestamp(latest.get("collected_at"))
    if collected_at:
        age_days = max(0.0, (datetime.now(timezone.utc) - collected_at).total_seconds() / 86400)
        freshness = max(0.0, 1.0 - age_days / 7.0)
    confidence = min(100.0, 25.0 * snapshot_count) * freshness
    # Normalize the observed growth against the video's lifetime baseline.
    # Clamp noisy ratios so a tiny denominator cannot dominate the ranking.
    acceleration_score = 50.0 if observed_velocity is None else min(
        100.0, max(0.0, (observed_velocity / max(velocity, 25.0)) * 50.0)
    )
    score = (
        velocity_score * 0.35
        + engagement_score * 0.25
        + acceleration_score * 0.25
        + confidence * 0.15
    )
    trend_score = int(round(min(1000.0, max(0.0, score * 10.0))))
    if snapshot_count < 2:
        recommendation = "collect_more_data"
    elif confidence < 35:
        recommendation = "stale_or_low_confidence"
    elif trend_score >= 750:
        recommendation = "priority_review"
    elif trend_score >= 500:
        recommendation = "promising_review"
    else:
        recommendation = "monitor"
    return {
        "video_id": str(latest.get("video_id", "")),
        "category": str(latest.get("category", "")),
        "title": str(latest.get("title", "")),
        "channel_title": str(latest.get("channel_title", "")),
        "watch_url": str(latest.get("watch_url", "")),
        "views": int(views),
        "likes": int(likes),
        "comments": int(comments),
        "views_per_hour": round(velocity, 2),
        "engagement_rate": round(engagement, 6),
        "observed_views_per_hour": round(observed_velocity, 2) if observed_velocity is not None else None,
        "snapshot_count": snapshot_count,
        "last_collected_at": latest.get("collected_at"),
        "components": {
            "velocity": round(velocity_score, 1),
            "engagement": round(engagement_score, 1),
            "momentum": round(acceleration_score, 1),
            "data_confidence": round(confidence, 1),
        },
        "momentum_status": momentum_status,
        "scout_brain_score": round(score, 1),
        "trend_rating": trend_score,
        "recommendation": recommendation,
        "data_confidence": round(confidence, 1),
        "score_type": "explainable_metadata_heuristic_not_a_prediction",
    }


def build_report(input_path: str | Path, output_path: str | Path | None = None,
                 top_n: int = 25) -> dict[str, Any]:
    grouped, valid_records, malformed_records = read_snapshots(input_path)
    candidates = [_candidate(rows) for rows in grouped.values()]
    candidates.sort(
        key=lambda item: (item["scout_brain_score"], item["views_per_hour"]),
        reverse=True,
    )
    topic_positions: dict[str, int] = defaultdict(int)
    for overall_rank, item in enumerate(candidates, start=1):
        topic_positions[item["category"]] += 1
        item["overall_rank"] = overall_rank
        item["topic_rank"] = topic_positions[item["category"]]

    by_topic: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in candidates:
        by_topic[item["category"]].append(item)

    topics = []
    for category, items in sorted(by_topic.items()):
        topics.append({
            "category": category,
            "tracked_video_count": len(items),
            "snapshot_count": sum(item["snapshot_count"] for item in items),
            "median_views_per_hour": round(median(item["views_per_hour"] for item in items), 2),
            "median_engagement_rate": round(median(item["engagement_rate"] for item in items), 6),
            "median_brain_score": round(median(item["scout_brain_score"] for item in items), 1),
            "median_trend_rating": int(round(median(item["trend_rating"] for item in items))),
            "sample_status": "early_sample" if len(items) < 5 else "provisional_comparison",
            "note": "Topic comparisons are provisional and should not be treated as causal or predictive.",
        })
    topics.sort(key=lambda item: item["median_brain_score"], reverse=True)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_file": Path(input_path).name,
        "valid_snapshot_records": valid_records,
        "malformed_records_skipped": malformed_records,
        "unique_video_topic_pairs": len(candidates),
        "topic_summaries": topics,
        "top_candidates": candidates[:max(1, min(int(top_n), 100))],
        "method": {
            "name": "Scout Brain v2",
            "type": "deterministic_metadata_heuristic",
            "weights": {
                "views_velocity": 0.35,
                "engagement_rate": 0.25,
                "observed_momentum": 0.25,
                "snapshot_confidence_and_freshness": 0.15,
            },
            "limitations": [
                "This is not a trained machine-learning model or a guarantee of future performance.",
                "Public metadata does not expose arbitrary-video retention, swipe-away rate, or audience satisfaction.",
                "One snapshot cannot measure momentum; it receives a neutral acceleration component and low confidence.",
                "Topic comparisons are observational and may be biased by search phrases, upload age, and creator audience size.",
                "Public discovery metadata is not permission to download, edit, or publish source footage.",
                "Only analyze and clip local media that the user owns or is authorized to edit.",
                "Trend ratings are a 0-1000 rescaling of the heuristic score, not a probability or forecast.",
                "Recommendations prioritize human review; they never authorize footage use or automatic publishing.",
            ],
        },
    }
    if output_path is not None:
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".tmp")
        temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temporary.replace(destination)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Scout Brain's explainable metadata ranking report.")
    parser.add_argument("--input", default="data/scout_training_data.jsonl")
    parser.add_argument("--output", default="data/scout_intelligence.json")
    parser.add_argument("--top", type=int, default=25)
    args = parser.parse_args()
    report = build_report(args.input, args.output, args.top)
    print(json.dumps({
        "output": args.output,
        "valid_snapshot_records": report["valid_snapshot_records"],
        "malformed_records_skipped": report["malformed_records_skipped"],
        "unique_video_topic_pairs": report["unique_video_topic_pairs"],
        "topic_count": len(report["topic_summaries"]),
        "top_candidate_count": len(report["top_candidates"]),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
