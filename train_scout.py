#!/usr/bin/env python3
"""Resumable, crash-tolerant 12-hour AI Scout research collector.

Collects public YouTube metadata and analyzes locally rendered output clips only.
It does not download media or use Reddit user-generated content as ML training data.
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

def describe_http_error(exc):
    """Return a safe, useful API error summary without logging request URLs or API keys."""
    status = getattr(getattr(exc, "resp", None), "status", "unknown")
    try:
        payload = json.loads(exc.content.decode("utf-8", errors="replace"))
        error = payload.get("error", {})
        reasons = [
            item.get("reason") for item in error.get("errors", [])
            if item.get("reason")
        ]
        message = error.get("message", "No API message supplied")
        reason_text = ", ".join(reasons) if reasons else "unspecified"
        return f"HTTP {status}; reason={reason_text}; message={message}"
    except Exception:
        return f"HTTP {status}; response body could not be parsed"


def retry_execute(request, label):
    for attempt in range(4):
        try:
            return request.execute()
        except HttpError as exc:
            status = getattr(exc.resp, "status", 0)
            detail = describe_http_error(exc)
            if status in (400, 401, 403) and ("quotaExceeded" in detail or "dailyLimitExceeded" in detail):
                raise RuntimeError("YouTube search quota exhausted. Stop now and resume after quota resets.") from exc
            if status in (400, 401, 403) and any(reason in detail for reason in (
                "keyInvalid", "API_KEY_INVALID", "accessNotConfigured",
                "SERVICE_DISABLED", "ipRefererBlocked", "refererNotAllowed",
            )):
                raise RuntimeError("YouTube API configuration problem: " + detail) from exc
            if status not in (408, 429, 500, 502, 503, 504):
                log(f"{label}: {detail}")
                raise
            if attempt == 3:
                log(f"{label}: retries exhausted; {detail}")
                raise
            delay = min(60, 5 * (2 ** attempt))
            log(f"{label}: {detail}; retrying in {delay}s (attempt {attempt + 1}/3)")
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

def analyze_local_output_clips():
    """Analyze locally rendered clips in outputs/; never fetch or download source media."""
    output_dir = ROOT / "outputs"
    feature_file = DATA / "clip_feature_training.jsonl"
    if not output_dir.is_dir():
        log("No local outputs/ folder yet; skipping local clip analysis.")
        return
    supported = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
    existing = set()
    if feature_file.exists():
        with feature_file.open(encoding="utf-8") as handle:
            for line in handle:
                try:
                    row = json.loads(line)
                    existing.add(row.get("file_fingerprint"))
                except (ValueError, TypeError):
                    continue
    files = sorted(p for p in output_dir.iterdir() if p.is_file() and p.suffix.lower() in supported)
    if not files:
        log("No rendered clips found in outputs/; public-metadata collection will continue.")
        return
    try:
        from intelligence.clip_intelligence import analyze_video
    except Exception as exc:
        log(f"Local clip analyzer unavailable; skipping clip scan: {type(exc).__name__}: {exc}")
        return
    processed = 0
    for path in files[:20]:
        try:
            stat = path.stat()
            fingerprint = f"{path.name}|{stat.st_size}|{stat.st_mtime_ns}"
            if fingerprint in existing:
                continue
            report = analyze_video(path, clip_seconds=30, max_candidates=8)
            record = {
                "file_fingerprint": fingerprint,
                "file_name": path.name,
                "file_size_bytes": stat.st_size,
                "analyzed_at": datetime.now(timezone.utc).isoformat(),
                "analysis": report.get("analysis", {}),
                "duration_seconds": report.get("duration_seconds"),
                "candidates": report.get("candidates", []),
                "label_status": "unlabeled_requires_human_review",
                "source": "local rendered output; user-authorized project workflow",
            }
            with feature_file.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            processed += 1
            log(f"Analyzed local clip {path.name}: {len(record['candidates'])} candidate windows.")
        except Exception as exc:
            log(f"Clip analysis failed for {path.name}: {type(exc).__name__}: {str(exc)[:200]}")
    log(f"Local clip scan finished: {processed} new clip feature reports. No video files were uploaded or downloaded.")



def refresh_scout_brain():
    """Refresh the explainable metadata ranking after each completed collector round."""
    try:
        from intelligence.scout_brain import build_report
        report = build_report(OUT, DATA / "scout_intelligence.json")
        log(
            "Scout Brain refreshed: "
            f"{report['unique_video_topic_pairs']} video/topic pairs ranked; "
            f"{len(report['topic_summaries'])} topic summaries."
        )
    except Exception as exc:
        # Intelligence reporting must never interrupt the metadata collector.
        log(f"Scout Brain refresh skipped: {type(exc).__name__}: {str(exc)[:200]}")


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
        except (ValueError, TypeError):
            started = time.time()
        if old_profile.get("target_hours") != HOURS or time.time() >= started + HOURS * 3600:
            started = time.time()
            old_profile = {}
        deadline = started + HOURS * 3600
        rounds = int(old_profile.get("rounds_completed", 0))
        totals = {name: 0 for name in TOPICS}
        for _, category in latest:
            if category in totals:
                totals[category] += 1
        search_calls = int(old_profile.get("search_calls_this_run", 0))
        topic_status = old_profile.get("topic_status", {})
        analyze_local_output_clips()
        log("Starting/resuming 12-hour Scout run. Hourly snapshots track views, likes, comments, engagement and metric changes.")
        log("Four topic groups are checked hourly; their two search phrases rotate each round to stay within API quota.")
        while time.time() < deadline and not STOP:
            if search_calls + len(TOPICS) > MAX_SEARCH_CALLS_PER_RUN:
                log("Safety quota cap reached (60 search requests); stopping before exhausting the API quota.")
                break
            rounds += 1
            new_count = 0
            round_seen = set()
            for category, queries in TOPICS.items():
                if STOP:
                    break
                query = queries[(rounds - 1) % len(queries)]
                try:
                    search_calls += 1
                    rows = collect(yt, category, query)
                    topic_status[category] = {
                        "status": "collected" if rows else "no_results",
                        "videos_in_latest_search": len(rows),
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                        "query": query,
                    }
                    log(f"{category}: search succeeded; {len(rows)} videos returned.")
                    with OUT.open("a", encoding="utf-8") as handle:
                        for row in rows:
                            key = (row["video_id"], category)
                            if key in round_seen:
                                continue
                            round_seen.add(key)
                            previous = latest.get(key)
                            row["snapshot_number"] = int(previous.get("snapshot_number", 0)) + 1 if previous else 1
                            row["previous_collected_at"] = previous.get("collected_at") if previous else None
                            row["views_delta"] = row["views"] - int(previous.get("views", row["views"])) if previous else None
                            row["likes_delta"] = row["likes"] - int(previous.get("likes", row["likes"])) if previous else None
                            row["comments_delta"] = row["comments"] - int(previous.get("comments", row["comments"])) if previous else None
                            if previous:
                                try:
                                    prior_time = datetime.fromisoformat(previous["collected_at"])
                                    row["hours_since_previous_snapshot"] = round(
                                        max(0.0, (datetime.fromisoformat(row["collected_at"]) - prior_time).total_seconds() / 3600), 2
                                    )
                                except (KeyError, ValueError, TypeError):
                                    row["hours_since_previous_snapshot"] = None
                            else:
                                row["hours_since_previous_snapshot"] = None
                            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                            latest[key] = row
                            if not previous:
                                totals[category] += 1
                            new_count += 1
                except RuntimeError as exc:
                    topic_status[category] = {
                        "status": "stopped",
                        "error": str(exc),
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                    }
                    log(str(exc))
                    STOP = True
                except Exception as exc:
                    detail = describe_http_error(exc) if isinstance(exc, HttpError) else f"{type(exc).__name__}: {str(exc)[:300]}"
                    topic_status[category] = {
                        "status": "error",
                        "error": detail,
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                        "query": query,
                    }
                    log(f"Query failed for {category} ({query}): {detail}")
                # Persist topic-level progress immediately so a crash cannot hide
                # which categories completed during a partially finished round.
                atomic_json(PROFILE, {
                    "run_started_at": datetime.fromtimestamp(started, timezone.utc).isoformat(),
                    "last_updated_at": datetime.now(timezone.utc).isoformat(),
                    "target_hours": HOURS,
                    "rounds_completed": rounds - 1,
                    "round_in_progress": rounds,
                    "unique_video_topic_pairs": len(latest),
                    "metric_snapshots_this_round": new_count,
                    "unique_records_by_topic": totals,
                    "search_calls_this_run": search_calls,
                    "topic_status": topic_status,
                    "data_file": OUT.name,
                    "clip_features_file": "clip_feature_training.jsonl",
                    "log_file": LOG.name,
                    "status": "running",
                    "note": "Topic progress is checkpointed after every search. Public API metrics are views, likes and comments; arbitrary-video retention and live concurrent viewers are not available.",
                })
            remaining = max(0, int(deadline - time.time()))
            profile = {
                "run_started_at": datetime.fromtimestamp(started, timezone.utc).isoformat(),
                "last_updated_at": datetime.now(timezone.utc).isoformat(),
                "target_hours": HOURS,
                "rounds_completed": rounds,
                "unique_video_topic_pairs": len(latest),
                "metric_snapshots_this_round": new_count,
                "unique_records_by_topic": totals,
                "topic_status": topic_status,
                "search_calls_this_run": search_calls,
                "data_file": OUT.name,
                "clip_features_file": "clip_feature_training.jsonl",
                "log_file": LOG.name,
                "status": "stopped" if STOP else ("complete" if remaining == 0 else "running"),
                "note": "This is data collection and feature extraction, not a trained predictive model. Public YouTube API snapshots expose views/likes/comments but not arbitrary-video retention or live concurrent viewers. Search duration does not prove vertical Shorts format. Local outputs are analyzed with FFmpeg heuristics only.",
            }
            atomic_json(PROFILE, profile)
            refresh_scout_brain()
            log(f"Checkpoint saved: round {rounds}, {new_count} metric snapshots, {len(latest)} unique video/topic pairs, {remaining//3600}h {(remaining%3600)//60}m remaining.")
            if STOP or remaining <= 0:
                break
            sleep_for = min(INTERVAL_SECONDS, remaining)
            last_heartbeat = time.monotonic()
            for _ in range(sleep_for):
                if STOP:
                    break
                time.sleep(1)
                if time.monotonic() - last_heartbeat >= 300:
                    remaining_now = max(0, int(deadline - time.time()))
                    log(f"Heartbeat: collector alive; {len(latest)} tracked video/topic pairs; {remaining_now//3600}h {(remaining_now%3600)//60}m remaining.")
                    last_heartbeat = time.monotonic()
        log("12-hour collector exited safely. Existing JSONL data is preserved; run the same command to resume.")
    finally:
        LOCK.unlink(missing_ok=True)

if __name__ == "__main__":
    main()
