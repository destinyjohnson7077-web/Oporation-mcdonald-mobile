"""Local-only normalization and storage for first-party YouTube Analytics rows."""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

ANALYTICS_METRICS = (
    "views", "engagedViews", "averageViewDuration", "averageViewPercentage",
    "estimatedMinutesWatched", "likes", "comments", "shares",
    "subscribersGained", "estimatedRevenue",
)


def normalize_analytics_rows(
    headers: Iterable[str], rows: Iterable[Iterable[Any]], *,
    start_date: str, end_date: str, synced_at: str | None = None,
) -> list[dict[str, Any]]:
    """Map API column order to named values and retain only valid video rows."""
    names = list(headers)
    stamp = synced_at or datetime.now(timezone.utc).isoformat()
    normalized = []
    for values in rows:
        row = dict(zip(names, values))
        video_id = str(row.get("video") or "").strip()
        if not video_id:
            continue
        record: dict[str, Any] = {
            "source": "youtube_analytics_own_channel",
            "video_id": video_id,
            "start_date": start_date,
            "end_date": end_date,
            "synced_at": stamp,
        }
        for metric in ANALYTICS_METRICS:
            if metric not in row:
                continue
            try:
                value = float(row[metric])
                if not math.isfinite(value):
                    continue
                record[metric] = int(value) if value.is_integer() else value
            except (TypeError, ValueError):
                continue
        normalized.append(record)
    return normalized


def upsert_analytics_records(path: str | Path, records: Iterable[dict[str, Any]]) -> int:
    """Atomically upsert by video and reporting window; never stores OAuth credentials."""
    destination = Path(path)
    existing: dict[tuple[str, str, str], dict[str, Any]] = {}
    if destination.exists():
        try:
            for line in destination.read_text(encoding="utf-8").splitlines():
                try:
                    item = json.loads(line)
                    key = (str(item["video_id"]), str(item["start_date"]), str(item["end_date"]))
                    existing[key] = item
                except (ValueError, KeyError, TypeError):
                    continue
        except OSError:
            pass
    for item in records:
        key = (str(item["video_id"]), str(item["start_date"]), str(item["end_date"]))
        existing[key] = dict(item)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    payload = "".join(json.dumps(item, ensure_ascii=False, allow_nan=False) + "\n"
                      for _, item in sorted(existing.items()))
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(destination)
    return len(existing)


def read_analytics_records(path: str | Path) -> list[dict[str, Any]]:
    """Read local first-party analytics JSONL, skipping malformed records."""
    source = Path(path)
    if not source.exists():
        return []
    records = []
    for line in source.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
            if (isinstance(item, dict)
                    and item.get("source") == "youtube_analytics_own_channel"
                    and item.get("video_id")):
                records.append(item)
        except (ValueError, TypeError):
            continue
    return records


def join_first_party_outcomes(
    candidates: Iterable[dict[str, Any]],
    analytics_records: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Join public Scout candidates to own-channel outcomes by exact video ID only."""
    by_video: dict[str, dict[str, Any]] = {}
    for record in analytics_records:
        if record.get("source") != "youtube_analytics_own_channel":
            continue
        video_id = str(record.get("video_id") or "").strip()
        if not video_id:
            continue
        current = by_video.get(video_id)
        if current is None or str(record.get("synced_at", "")) > str(current.get("synced_at", "")):
            by_video[video_id] = record

    joined = []
    for candidate in candidates:
        video_id = str(candidate.get("video_id") or "").strip()
        outcome = by_video.get(video_id)
        if not outcome:
            continue
        joined.append({
            "video_id": video_id,
            "title": str(candidate.get("title") or "Untitled"),
            "scout_brain_score": candidate.get("scout_brain_score"),
            "views": outcome.get("views"),
            "engagedViews": outcome.get("engagedViews"),
            "averageViewDuration": outcome.get("averageViewDuration"),
            "averageViewPercentage": outcome.get("averageViewPercentage"),
            "estimatedMinutesWatched": outcome.get("estimatedMinutesWatched"),
            "likes": outcome.get("likes"),
            "comments": outcome.get("comments"),
            "shares": outcome.get("shares"),
            "subscribersGained": outcome.get("subscribersGained"),
            "estimatedRevenue": outcome.get("estimatedRevenue"),
            "start_date": outcome.get("start_date"),
            "end_date": outcome.get("end_date"),
            "source": "first_party_channel_analytics_exact_video_id",
        })
    return joined


def summarize_score_outcomes(
    joined_outcomes: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Describe observed own-channel outcomes by Scout score band; never fit a model."""
    from statistics import median

    bands = [(0, 20), (20, 40), (40, 60), (60, 80), (80, 100.0000001)]
    grouped: dict[tuple[int, float], list[dict[str, Any]]] = {band: [] for band in bands}
    for item in joined_outcomes:
        try:
            score = float(item.get("scout_brain_score"))
            if not math.isfinite(score) or score < 0 or score > 100:
                continue
        except (TypeError, ValueError):
            continue
        band = next((bounds for bounds in bands
                     if bounds[0] <= score < bounds[1]), None)
        if band:
            grouped[band].append(item)

    summaries = []
    for (low, high), items in grouped.items():
        def values(metric: str) -> list[float]:
            collected = []
            for item in items:
                try:
                    number = float(item.get(metric))
                    if math.isfinite(number):
                        collected.append(number)
                except (TypeError, ValueError):
                    continue
            return collected

        views = values("views")
        retention = values("averageViewPercentage")
        engaged = values("engagedViews")
        summaries.append({
            "score_band": f"{low}–{int(high)}" if high > 100 else f"{low}–<{int(high)}",
            "sample_count": len(items),
            "median_views": median(views) if views else None,
            "median_engaged_views": median(engaged) if engaged else None,
            "median_average_view_percentage": median(retention) if retention else None,
            "sample_warning": "Small sample" if len(items) < 5 else "Observed sample",
        })
    return summaries


def fetch_all_analytics_pages(query_page, *, page_size: int = 200) -> dict[str, Any]:
    """Fetch every video-dimension page; query_page(start_index, page_size) returns API JSON."""
    if not isinstance(page_size, int) or page_size < 1 or page_size > 200:
        raise ValueError("page_size must be between 1 and 200")
    combined_rows: list[Any] = []
    headers: list[dict[str, Any]] = []
    start_index = 1
    while True:
        response = query_page(start_index, page_size)
        if not headers:
            headers = response.get("columnHeaders", [])
        rows = response.get("rows", []) or []
        combined_rows.extend(rows)
        if len(rows) < page_size:
            break
        start_index += len(rows)
    return {"columnHeaders": headers, "rows": combined_rows}
