"""Persistent, deduplicated queue for public YouTube Shorts discovery metadata.

Queue records are leads for human review, not copies of the source videos.
"""
import json
from datetime import datetime, timezone
from pathlib import Path


def load_queue(path):
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        return payload if isinstance(payload, list) else []
    except (OSError, ValueError, TypeError):
        return []


def _save(path, items):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def add_candidates(path, candidates, minimum_views=1_000_000):
    items = load_queue(path)
    known = {item.get("id") for item in items}
    added = 0
    duplicates = 0
    now = datetime.now(timezone.utc).isoformat()
    for video in candidates:
        video_id = str(video.get("id") or "").strip()
        views = int(video.get("views", 0) or 0)
        duration = int(video.get("duration", 0) or 0)
        if not video_id or views < int(minimum_views) or not 1 <= duration <= 180:
            continue
        if video_id in known:
            duplicates += 1
            continue
        items.append({
            "id": video_id,
            "title": str(video.get("title", "Untitled"))[:500],
            "channel": str(video.get("channel", ""))[:300],
            "url": "https://www.youtube.com/watch?v=" + video_id,
            "thumbnail": str(video.get("thumbnail", "")),
            "views": views,
            "duration": duration,
            "topic": str(video.get("topic", "Uncategorized"))[:100],
            "discovered_at": now,
            "status": "pending_approval",
            "reviewed_at": None,
            "rights_status": "unverified",
            "publish_eligible": False,
        })
        known.add(video_id)
        added += 1
    if added:
        _save(path, items)
    return added, duplicates


def update_decision(path, video_id, decision):
    items = load_queue(path)
    for item in items:
        if item.get("id") == video_id:
            item["status"] = "approved" if decision == "approve" else "rejected"
            item["reviewed_at"] = datetime.now(timezone.utc).isoformat()
            # Human interest approval never grants copyright or publishing rights.
            item["publish_eligible"] = False
            _save(path, items)
            return True
    return False
