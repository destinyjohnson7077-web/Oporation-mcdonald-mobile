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
