#!/usr/bin/env python3
"""Resumable, crash-tolerant 12-hour AI Scout research collector.

Collects public YouTube metadata only. It does not download media and does not
use Reddit user-generated content as ML training data.
"""
import json
import os
import re
import signal
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
KEY_FILE = ROOT / "config" / "youtube_api_key"
OUT = DATA / "scout_training_data.jsonl"
PROFILE = DATA / "scout_topic_profile.json"
LOG = DATA / "scout_training.log"
LOCK = DATA / "scout_training.lock"
HOURS = 12
INTERVAL_SECONDS = 60 * 60
# YouTube search.list has a separate daily request bucket. Leave room for
# interactive dashboard searches rather than exhausting the full allocation.
MAX_SEARCH_CALLS_PER_RUN = 60
MAX_RESULTS = 25
STOP = False

TOPICS = {
    "minecraft": [
        "Minecraft Shorts new update",
        "Minecraft funny moments challenge Shorts",
    ],
    "reddit_stories": [
        "Reddit storytime Shorts dramatic twist",
        "Reddit relationship confession scary story Shorts",
    ],
    "fortnite": [
        "Fortnite latest update season event Shorts",
        "Fortnite competitive funny gameplay Shorts",
    ],
    "gta": [
        "GTA Online latest update roleplay funny Shorts",
        "GTA 5 GTA Online viral moments Shorts",
    ],
}

def log(message):
    stamp = datetime.now(timezone.utc).isoformat()
    line = f"[{stamp}] {message}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")

def handle_stop(signum, frame):
    global STOP
    STOP = True
    log("Stop requested; finishing current safe checkpoint.")

def load_key():
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key and KEY_FILE.is_file():
        key = KEY_FILE.read_text(encoding="utf-8").strip()
    if not key:
        raise SystemExit("Missing API key. Save it in the app dashboard first.")
    return key

def atomic_json(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temp.replace(path)

def parse_duration(value):
    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", value or "")
    if not match:
        return 0
    return int(match.group(1) or 0) * 3600 + int(match.group(2) or 0) * 60 + int(match.group(3) or 0)

def read_existing():
    """Load the latest metric snapshot for each video/topic pair."""
    latest = {}
    if OUT.exists():
        with OUT.open(encoding="utf-8") as handle:
            for line in handle:
                try:
                    row = json.loads(line)
                    key = (row.get("video_id"), row.get("category"))
                    if all(key):
                        latest[key] = row
                except (ValueError, TypeError):
                    continue
    return latest

def retry_execute(request, label):
    for attempt in range(4):
        try:
            return request.execute()
        except HttpError as exc:
            status = getattr(exc.resp, "status", 0)
            body = str(exc)
            if status in (400, 401, 403) and ("quotaExceeded" in body or "dailyLimitExceeded" in body):
                raise RuntimeError("YouTube search quota exhausted. Stop now and resume after quota resets.") from exc
            if status not in (408, 429, 500, 502, 503, 504):
                raise
            if attempt == 3:
                raise
            delay = min(60, 5 * (2 ** attempt))
            log(f"{label}: HTTP {status}; retrying in {delay}s (attempt {attempt + 1}/3)")
            time.sleep(delay)
        except (TimeoutError, ConnectionError, OSError) as exc:
            if attempt == 3:
                raise
            delay = min(60, 5 * (2 ** attempt))
            log(f"{label}: network issue {exc}; retrying in {delay}s")
            time.sleep(delay)

def collect(yt, category, query):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(timespec="seconds").replace("+00:00", "Z")
    found = retry_execute(yt.search().list(
        part="snippet", q=query, type="video", videoDuration="short",
        order="date", publishedAfter=cutoff, maxResults=MAX_RESULTS,
    ), "YouTube search").get("items", [])
    ids = [x.get("id", {}).get("videoId") for x in found]
    ids = [x for x in ids if x]
    if not ids:
        return []
    details = retry_execute(yt.videos().list(
        part="statistics,contentDetails,snippet", id=",".join(ids)
    ), "Video details").get("items", [])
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
        recency = max(0.0, 1.0 - age_hours / (30 * 24))
        velocity_score = min(35.0, (velocity / 1000.0) ** 0.5 * 5.0)
        engagement_score = min(30.0, engagement / 0.05 * 30.0)
        recency_score = recency * 20.0
        duration_score = 15.0 if 15 <= duration <= 90 else (8.0 if 1 <= duration <= 180 else 0.0)
        rows.append({
            "video_id": vid, "category": category, "query": query,
            "title": snippet.get("title", ""), "channel_id": snippet.get("channelId", ""),
            "channel_title": snippet.get("channelTitle", ""), "published_at": published,
            "collected_at": now.isoformat(), "duration_seconds": duration,
            "views": views, "likes": likes, "comments": comments,
            "age_hours": round(age_hours, 2), "views_per_hour": round(velocity, 2),
            "engagement_rate": round(engagement, 6),
            "scout_score": round(min(100.0, velocity_score + engagement_score + recency_score + duration_score), 2),
            "watch_url": "https://www.youtube.com/watch?v=" + vid,
            "source": "YouTube Data API public metadata; no media downloaded",
        })
    return rows

def main():
    global STOP
    if LOCK.exists():
        try:
            old_pid = int(LOCK.read_text(encoding="utf-8").strip())
            os.kill(old_pid, 0)
            raise SystemExit("A Scout run appears active (PID " + str(old_pid) + "). Do not start a second copy.")
        except ProcessLookupError:
            LOCK.unlink(missing_ok=True)
        except (ValueError, OSError):
            LOCK.unlink(missing_ok=True)
    LOCK.write_text(str(os.getpid()), encoding="utf-8")
    signal.signal(signal.SIGINT, handle_stop)
    signal.signal(signal.SIGTERM, handle_stop)
    try:
        yt = build("youtube", "v3", developerKey=load_key(), cache_discovery=False)
        latest = read_existing()
        old_profile = {}
        if PROFILE.exists():
            try:
                old_profile = json.loads(PROFILE.read_text(encoding="utf-8"))
            except ValueError:
                pass
        started_text = old_profile.get("run_started_at")
        try:
            started = datetime.fromisoformat(started_text).timestamp() if started_text else time.time()
        except ValueError:
            started = time.time()
        if time.time() >= started + HOURS * 3600:
            started = time.time()
            old_profile = {}
        deadline = started + HOURS * 3600
        rounds = int(old_profile.get("rounds_completed", 0))
        totals = {name: 0 for name in TOPICS}
        for _, category in latest:
            if category in totals:
                totals[category] += 1
        search_calls = int(old_profile.get("search_calls_this_run", 0))
        log("Starting/resuming 12-hour Scout run. Hourly metric snapshots are appended so view/like/comment changes can be measured.")
        log("Research scope: recent YouTube short-duration candidates across Minecraft, storytime topic searches, Fortnite and GTA. No Reddit posts/comments are collected.")
        while time.time() < deadline and not STOP:
            if search_calls + len(TOPICS) > MAX_SEARCH_CALLS_PER_RUN:
                log("Safety quota cap reached (80 search requests). Stopping to preserve API quota.")
                break
            rounds += 1
            new_count = 0
            for category, queries in TOPICS.items():
                for query in queries:
                    if STOP:
                        break
                    try:
                        search_calls += 1
                        rows = collect(yt, category, query)
                        with OUT.open("a", encoding="utf-8") as handle:
                            for row in rows:
                                key = (row["video_id"], category)
                                if key in seen:
                                    continue
                                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                                seen.add(key)
                                totals[category] += 1
                                new_count += 1
                    except RuntimeError as exc:
                        log(str(exc))
                        STOP = True
                        break
                    except Exception as exc:
                        log(f"Query failed for {category} ({query}): {type(exc).__name__}: {str(exc)[:220]}")
            remaining = max(0, int(deadline - time.time()))
            profile = {
                "run_started_at": datetime.fromtimestamp(started, timezone.utc).isoformat(),
                "last_updated_at": datetime.now(timezone.utc).isoformat(),
                "target_hours": HOURS, "rounds_completed": rounds,
                "unique_records": len(latest),
                "metric_snapshots_this_round": new_count, "records_by_topic": totals,
                "search_calls_this_run": search_calls,
                "data_file": OUT.name, "log_file": LOG.name,
                "status": "stopped" if STOP else ("complete" if remaining == 0 else "running"),
                "note": "12-hour public metadata and metric-snapshot collection, not a trained predictive model. Views/likes/comments are periodically sampled; public API does not expose retention or live concurrent viewers for arbitrary videos. Short-duration filter does not prove vertical Shorts format.",
            }
            atomic_json(PROFILE, profile)
            log(f"Checkpoint saved: round {rounds}, {new_count} metric snapshots, {len(latest)} unique video/topic pairs, {remaining//3600}h {(remaining%3600)//60}m remaining.")
            if STOP or remaining <= 0:
                break
            sleep_for = min(INTERVAL_SECONDS, remaining)
            for _ in range(sleep_for):
                if STOP:
                    break
                time.sleep(1)
        log("12-hour collector exited safely. Existing JSONL data is preserved; run the same command to resume.")
    finally:
        LOCK.unlink(missing_ok=True)

if __name__ == "__main__":
    main()
