#!/usr/bin/env python3
"""Viral Voltage local YouTube uploader.

Queue entries are intentionally opt-in. A video is uploaded only when both
approved and rights_confirmed are true. Public publishing additionally requires
publish_approved=true. The default visibility is private.
"""
import argparse
import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

BASE = Path(__file__).resolve().parent
TOKEN_FILE = BASE / "token.json"
QUEUE_FILE = BASE / "data" / "upload_queue.json"
STATE_FILE = BASE / "data" / "upload_state.json"
LOG_FILE = BASE / "data" / "viral_voltage_upload.log"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/yt-analytics-monetary.readonly",
    "https://www.googleapis.com/auth/youtube.upload",
]
ALLOWED_ROOTS = (BASE / "outputs").resolve(), (BASE / "uploads").resolve()

LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler(LOG_FILE), logging.StreamHandler()],
)
log = logging.getLogger("viral-voltage-uploader")


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)


def get_client():
    if not TOKEN_FILE.is_file():
        raise RuntimeError("YouTube is not connected. Connect the channel in the dashboard first.")
    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    if not creds.valid:
        raise RuntimeError("Google credentials are invalid; reconnect YouTube in the dashboard.")
    # Use scopes actually granted by Google, not merely the scopes requested locally.
    granted = set(getattr(creds, "granted_scopes", None) or [])
    if "https://www.googleapis.com/auth/youtube.upload" not in granted:
        raise RuntimeError("Upload permission is missing. Reconnect YouTube and approve the upload permission.")
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def resolve_media(value):
    path = (BASE / str(value)).resolve()
    if not any(path == root or root in path.parents for root in ALLOWED_ROOTS):
        raise ValueError("Video path must be inside outputs/ or uploads/.")
    if not path.is_file():
        raise FileNotFoundError(f"Video file not found: {path}")
    if path.suffix.lower() not in {".mp4", ".mov", ".mkv", ".webm", ".m4v"}:
        raise ValueError("Unsupported video format.")
    return path


def upload_one(youtube, item):
    if item.get("approved") is not True or item.get("rights_confirmed") is not True:
        raise ValueError("Skipped: approved=true and rights_confirmed=true are both required.")
    visibility = item.get("privacyStatus", "private")
    if visibility not in {"private", "unlisted", "public"}:
        raise ValueError("privacyStatus must be private, unlisted, or public.")
    if visibility == "public" and item.get("publish_approved") is not True:
        raise ValueError("Public publishing requires publish_approved=true.")
    media_path = resolve_media(item["file"])
    status = {"privacyStatus": visibility, "selfDeclaredMadeForKids": bool(item.get("madeForKids", False))}
    if item.get("publishAt"):
        if visibility != "private":
            raise ValueError("Scheduled publishing requires privacyStatus=private.")
        status["publishAt"] = item["publishAt"]
    body = {
        "snippet": {
            "title": str(item.get("title", "Viral Voltage Short"))[:100],
            "description": str(item.get("description", ""))[:5000],
            "tags": [str(tag)[:30] for tag in item.get("tags", [])[:30]],
            "categoryId": str(item.get("categoryId", "24")),
        },
        "status": status,
    }
    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=MediaFileUpload(str(media_path), chunksize=8 * 1024 * 1024, resumable=True),
    )
    response = None
    while response is None:
        _, response = request.next_chunk()
    return response["id"]


def process_queue():
    queue = read_json(QUEUE_FILE, [])
    if not isinstance(queue, list):
        raise RuntimeError("data/upload_queue.json must contain a JSON list.")
    state = read_json(STATE_FILE, {})
    youtube = get_client()
    changed = False
    for item in queue:
        if not isinstance(item, dict) or item.get("status", "pending") != "pending":
            continue
        if item.get("approved") is not True or item.get("rights_confirmed") is not True:
            continue
        item_id = str(item.get("id") or item.get("file") or "")
        if not item_id:
            item["status"] = "error"
            item["error"] = "Each queue entry needs an id or file."
            changed = True
            continue
        try:
            log.info("Uploading approved item %s", item_id)
            video_id = upload_one(youtube, item)
            item["status"] = "uploaded"
            item["youtube_video_id"] = video_id
            item["uploaded_at"] = datetime.now(timezone.utc).isoformat()
            state[item_id] = {"status": "uploaded", "youtube_video_id": video_id}
            log.info("Uploaded %s as https://youtu.be/%s", item_id, video_id)
        except Exception as exc:
            item["status"] = "error"
            item["error"] = str(exc)[:1000]
            log.exception("Upload failed for %s", item_id)
        changed = True
        write_json(QUEUE_FILE, queue)
        write_json(STATE_FILE, state)
    if not changed:
        log.info("No approved pending uploads.")


def main():
    parser = argparse.ArgumentParser(description="Upload approved Viral Voltage videos.")
    parser.add_argument("--once", action="store_true", help="Process the queue once and exit.")
    parser.add_argument("--interval", type=int, default=300, help="Seconds between queue checks.")
    args = parser.parse_args()
    if args.once:
        process_queue()
        return
    log.info("Viral Voltage uploader running; checking every %s seconds.", args.interval)
    while True:
        try:
            process_queue()
        except Exception:
            log.exception("Queue check failed; will retry.")
        time.sleep(max(60, args.interval))


if __name__ == "__main__":
    main()
