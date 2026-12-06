#!/usr/bin/env python3
"""Collect a 10-hour, recent YouTube Shorts-candidate research set for AI Scout.

This is data collection and calibration, not a claim that a neural model is trained.
Uses only YouTube Data API metadata. It never downloads video or audio.
"""
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from googleapiclient.discovery import build

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
KEY_FILE = ROOT / "config" / "youtube_api_key"
OUT = DATA / "scout_training_data.jsonl"
PROFILE = DATA / "scout_topic_profile.json"
HOURS = 10
INTERVAL_SECONDS = 60 * 60
MAX_RESULTS = 25

TOPICS = {
    "minecraft": [
        "Minecraft Shorts new update",
        "Minecraft funny moments challenge Shorts",
    ],
    "reddit_stories": [
        "Reddit stories storytime Shorts",
        "Reddit relationship scary confession stories Shorts",
    ],
    "fortnite": [
        "Fortnite latest update season event Shorts",
        "Fortnite high skill funny gameplay Shorts",
    ],
    "gta": [
        "GTA Online latest update GTA 5 GTA 6 Shorts",
        "GTA roleplay funny moments Shorts",
    ],
}

def load_key():
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key and KEY_FILE.is_file():
        key = KEY_FILE.read_text(encoding="utf-8").strip()
    if not key:
        raise SystemExit("Missing API key. Save it in the app dashboard first.")
    return key

def parse_duration(value):
    # YouTube ISO-8601 duration, e.g. PT1M23S
    import re
    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", value or "")
    if not match:
        return 0
    return int(match.group(1) or 0) * 3600 + int(match.group(2) or 0) * 60 + int(match.group(3) or 0)

def collect(yt, category, query):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(timespec="seconds").replace("+00:00", "Z")
    found = yt.search().list(
        part="snippet", q=query, type="video", videoDuration="short",
        order="date", publishedAfter=cutoff, maxResults=MAX_RESULTS,
    ).execute().get("items", [])
    ids = [x.get("id", {}).get("videoId") for x in found]
    ids = [x for x in ids if x]
    if not ids:
        return []
    details = yt.videos().list(
        part="statistics,contentDetails,snippet", id=",".join(ids)
    ).execute().get("items", [])
    by_id = {x["id"]: x for x in details}
    now = datetime.now(timezone.utc)
    rows = []
    for hit in found:
        vid = hit.get("id", {}).get("videoId")
        item = by_id.get(vid)
        if not item:
            continue
        snippet = item.get("snippet", {})
        stats = item.get("statistics", {})
        published = snippet.get("publishedAt") or hit.get("snippet", {}).get("publishedAt")
        try:
            age_hours = max(1.0, (now - datetime.fromisoformat(published.replace("Z", "+00:00"))).total_seconds() / 3600)
        except Exception:
            age_hours = 24.0
        views = int(stats.get("viewCount", 0) or 0)
        likes = int(stats.get("likeCount", 0) or 0)
        comments = int(stats.get("commentCount", 0) or 0)
        duration = parse_duration(item.get("contentDetails", {}).get("duration"))
        engagement = (likes + comments) / max(views, 1)
        velocity = views / age_hours
        # Short-candidate relevance, recency, view velocity, and engagement.
        recency = max(0.0, 1.0 - age_hours / (30 * 24))
        velocity_score = min(35.0, (velocity / 1000.0) ** 0.5 * 5.0)
        engagement_score = min(30.0, engagement / 0.05 * 30.0)
        recency_score = recency * 20.0
        duration_score = 15.0 if 15 <= duration <= 90 else (8.0 if 1 <= duration <= 180 else 0.0)
        score = round(min(100.0, velocity_score + engagement_score + recency_score + duration_score), 2)
        rows.append({
            "video_id": vid, "category": category, "query": query,
            "title": snippet.get("title", ""), "channel_id": snippet.get("channelId", ""),
            "channel_title": snippet.get("channelTitle", ""), "published_at": published,
            "collected_at": now.isoformat(), "duration_seconds": duration,
            "views": views, "likes": likes, "comments": comments,
            "age_hours": round(age_hours, 2), "views_per_hour": round(velocity, 2),
            "engagement_rate": round(engagement, 6), "scout_score": score,
            "watch_url": "https://www.youtube.com/watch?v=" + vid,
            "source": "YouTube Data API metadata; no media downloaded",
        })
    return rows

def main():
    yt = build("youtube", "v3", developerKey=load_key(), cache_discovery=False)
    started = time.time()
    deadline = started + HOURS * 3600
    seen = set()
    totals = {name: 0 for name in TOPICS}
    rounds = 0
    print("AI Scout 10-hour research run started. Keep Termux open; use termux-wake-lock if available.")
    print("Research is limited to recent YouTube short-duration candidates and public metadata.")
    while time.time() < deadline:
        rounds += 1
        round_rows = []
        for category, queries in TOPICS.items():
            for query in queries:
                try:
                    rows = collect(yt, category, query)
                    for row in rows:
                        key = (row["video_id"], category)
                        if key in seen:
                            continue
                        seen.add(key)
                        round_rows.append(row)
                        totals[category] += 1
                except Exception as exc:
                    print("Query issue:", category, str(exc)[:240], flush=True)
        if round_rows:
            with OUT.open("a", encoding="utf-8") as handle:
                for row in round_rows:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        elapsed = int(time.time() - started)
        remaining = max(0, int(deadline - time.time()))
        print(f"Round {rounds}: {len(round_rows)} new records | total {len(seen)} | elapsed {elapsed//3600}h {(elapsed%3600)//60}m | remaining {remaining//3600}h {(remaining%3600)//60}m", flush=True)
        profile = {
            "run_started_at": datetime.fromtimestamp(started, timezone.utc).isoformat(),
            "last_updated_at": datetime.now(timezone.utc).isoformat(),
            "target_hours": HOURS, "rounds_completed": rounds,
            "unique_records": len(seen), "records_by_topic": totals,
            "data_file": str(OUT.name),
            "status": "running" if remaining else "complete",
            "note": "Research/calibration dataset only; not a trained predictive model. YouTube short-duration filter is not proof of vertical Shorts format. Topic player counts are not available from this API.",
        }
        PROFILE.write_text(json.dumps(profile, indent=2), encoding="utf-8")
        if remaining <= 0:
            break
        time.sleep(min(INTERVAL_SECONDS, remaining))
    print("10-hour research collection finished. Profile:", PROFILE, flush=True)

if __name__ == "__main__":
    main()
