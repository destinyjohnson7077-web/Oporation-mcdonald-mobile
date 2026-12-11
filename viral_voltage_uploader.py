#!/usr/bin/env python3
"""Viral Voltage local YouTube uploader with durable, duplicate-aware state.

Uploads remain opt-in: approved and rights_confirmed are both required.
Public visibility additionally requires publish_approved=true.
"""
import argparse
import json
import logging
import os
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
TOKEN_FILE = BASE / "token.json"
QUEUE_FILE = BASE / "data" / "upload_queue.json"
STATE_FILE = BASE / "data" / "upload_state.json"
LOCK_FILE = BASE / "data" / "upload_worker.lock"
LOG_FILE = BASE / "data" / "viral_voltage_upload.log"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/yt-analytics-monetary.readonly",
    "https://www.googleapis.com/auth/youtube.upload",
]
ALLOWED_ROOTS = (BASE / "outputs").resolve(), (BASE / "uploads").resolve()
MAX_CHUNK_RETRIES = 5
BACKOFF_BASE_SECONDS = 2
BACKOFF_MAX_SECONDS = 60

LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                    handlers=[logging.FileHandler(LOG_FILE), logging.StreamHandler()])
log = logging.getLogger("viral-voltage-uploader")


class RetryExhaustedError(RuntimeError):
    """A resumable upload could not continue; its remote outcome may be uncertain."""


class UploadLimitReached(RuntimeError):
    """YouTube refused uploads for the channel; pause the entire queue."""


def youtube_error_reason(exc):
    content = getattr(exc, "content", b"")
    if isinstance(content, bytes):
        content = content.decode("utf-8", errors="replace")
    try:
        payload = json.loads(content)
        errors = payload.get("error", {}).get("errors", [])
        for entry in errors:
            if entry.get("reason"):
                return str(entry["reason"])
    except (TypeError, ValueError, AttributeError):
        pass
    message = str(exc).lower()
    if "uploadlimitexceeded" in message or "exceeded the number of videos they may upload" in message:
        return "uploadLimitExceeded"
    return ""


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, data):
    """Atomically replace a JSON state file so a crash cannot leave partial JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".{os.getpid()}.tmp")
    try:
        temp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def worker_lock(path=LOCK_FILE):
    """Allow only one uploader process; remove a lock only when its PID is dead."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(str(os.getpid()))
            break
        except FileExistsError:
            try:
                pid = int(path.read_text(encoding="utf-8").strip())
                os.kill(pid, 0)
            except ProcessLookupError:
                path.unlink(missing_ok=True)
                continue
            except (OSError, ValueError):
                # Permission errors mean another process may still own the lock.
                raise RuntimeError("Uploader lock exists; refusing to start a second worker.")
            raise RuntimeError("Uploader is already running (lock is held).")
    try:
        yield
    finally:
        try:
            if path.read_text(encoding="utf-8").strip() == str(os.getpid()):
                path.unlink(missing_ok=True)
        except OSError:
            pass


def get_client():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    if not TOKEN_FILE.is_file():
        raise RuntimeError("YouTube is not connected. Connect the channel in the dashboard first.")
    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        write_json(TOKEN_FILE, json.loads(creds.to_json()))
    if not creds.valid:
        raise RuntimeError("Google credentials are invalid; reconnect YouTube in the dashboard.")
    granted = set(getattr(creds, "granted_scopes", None) or [])
    if "https://www.googleapis.com/auth/youtube.upload" not in granted:
        raise RuntimeError("Upload permission is missing. Reconnect YouTube and approve upload permission.")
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


def is_retryable(exc):
    """Retry only transient transport and server/rate-limit failures."""
    status = getattr(exc, "status_code", None)
    response = getattr(exc, "resp", None)
    if status is None and response is not None:
        status = getattr(response, "status", None)
    if status is not None:
        try:
            return int(status) in {408, 429, 500, 502, 503, 504}
        except (TypeError, ValueError):
            return False
    return isinstance(exc, (TimeoutError, ConnectionError, OSError))


def retry_delay(exc, retry_number, base=BACKOFF_BASE_SECONDS, maximum=BACKOFF_MAX_SECONDS):
    response = getattr(exc, "resp", None)
    headers = getattr(response, "headers", {}) or {}
    retry_after = headers.get("retry-after") or headers.get("Retry-After")
    if retry_after:
        try:
            return min(maximum, max(0.0, float(retry_after)))
        except (TypeError, ValueError):
            pass
    return min(maximum, base * (2 ** max(0, retry_number - 1)))


def finish_resumable_upload(request, sleep_fn=time.sleep, max_retries=MAX_CHUNK_RETRIES):
    """Retry the SAME resumable request/session; never create a second upload."""
    retries = 0
    while True:
        try:
            _, response = request.next_chunk()
            if response is not None:
                return response
        except Exception as exc:
            if not is_retryable(exc):
                raise
            retries += 1
            if retries > max_retries:
                raise RetryExhaustedError(
                    "Transient upload failures exhausted retries. Remote completion is uncertain; "
                    "check YouTube Studio before retrying this item manually."
                ) from exc
            delay = retry_delay(exc, retries)
            log.warning("Transient upload error; retry %d/%d in %.1fs: %s",
                        retries, max_retries, delay, exc)
            sleep_fn(delay)


def upload_one(youtube, item, sleep_fn=time.sleep):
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
    body = {"snippet": {
        "title": str(item.get("title", "Viral Voltage Short"))[:100],
        "description": str(item.get("description", ""))[:5000],
        "tags": [str(tag)[:30] for tag in item.get("tags", [])[:30]],
        "categoryId": str(item.get("categoryId", "24")),
    }, "status": status}
    from googleapiclient.http import MediaFileUpload
    request = youtube.videos().insert(
        part="snippet,status", body=body,
        media_body=MediaFileUpload(str(media_path), chunksize=8 * 1024 * 1024, resumable=True),
    )
    return finish_resumable_upload(request, sleep_fn=sleep_fn)["id"]


def process_queue():
    with worker_lock():
        queue = read_json(QUEUE_FILE, [])
        if not isinstance(queue, list):
            raise RuntimeError("data/upload_queue.json must contain a JSON list.")
        state = read_json(STATE_FILE, {})
        if not isinstance(state, dict):
            state = {}

        # A process may have died after YouTube accepted an upload but before the
        # response/state write. Never blindly repeat that potentially completed upload.
        for item in queue:
            if not isinstance(item, dict):
                continue
            key = str(item.get("id") or item.get("file") or "")
            if item.get("status") == "uploading" or state.get(key, {}).get("status") == "uploading":
                item["status"] = "needs_review"
                item["error"] = "Worker stopped during upload. Check YouTube Studio before manually retrying."
                state[key] = {"status": "needs_review", "updated_at": utc_now(),
                              "reason": "interrupted_upload_outcome_uncertain"}
        write_json(QUEUE_FILE, queue)
        write_json(STATE_FILE, state)

        pause = state.get("_global_pause", {})
        if isinstance(pause, dict) and pause.get("reason") == "uploadLimitExceeded":
            log.warning("Queue paused after YouTube upload limit. Check YouTube Studio, then resume manually.")
            return {"uploaded": 0, "failed": 0, "needs_review": 0, "paused": True}

        eligible = [item for item in queue if isinstance(item, dict)
                    and item.get("status", "pending") == "pending"
                    and item.get("approved") is True
                    and item.get("rights_confirmed") is True]
        if not eligible:
            log.info("No approved pending uploads.")
            return {"uploaded": 0, "failed": 0, "needs_review": 0}

        youtube = get_client()
        uploaded = failed = needs_review = 0
        paused = False
        known_remote_ids = {str(item.get("youtube_video_id")) for item in queue
                            if isinstance(item, dict) and item.get("youtube_video_id")}
        for item in eligible:
            key = str(item.get("id") or item.get("file") or "")
            if not key:
                item["status"] = "failed"
                item["error"] = "Each queue entry needs an id or file."
                failed += 1
                continue
            previous = state.get(key, {})
            if previous.get("status") == "uploaded" or item.get("youtube_video_id") in known_remote_ids:
                item["status"] = "uploaded"
                continue

            item["status"] = "uploading"
            item["attempt_count"] = int(item.get("attempt_count", 0)) + 1
            item["last_attempt_at"] = utc_now()
            item.pop("error", None)
            state[key] = {"status": "uploading", "attempt_count": item["attempt_count"],
                          "started_at": item["last_attempt_at"]}
            write_json(QUEUE_FILE, queue)
            write_json(STATE_FILE, state)
            try:
                video_id = upload_one(youtube, item)
                item["status"] = "uploaded"
                item["youtube_video_id"] = video_id
                item["uploaded_at"] = utc_now()
                state[key] = {"status": "uploaded", "youtube_video_id": video_id,
                              "uploaded_at": item["uploaded_at"]}
                known_remote_ids.add(video_id)
                uploaded += 1
                log.info("Uploaded %s as https://youtu.be/%s", key, video_id)
            except RetryExhaustedError as exc:
                item["status"] = "needs_review"
                item["error"] = str(exc)[:1000]
                state[key] = {"status": "needs_review", "updated_at": utc_now(), "error": str(exc)[:1000]}
                needs_review += 1
                log.exception("Upload outcome uncertain for %s", key)
            except Exception as exc:
                reason = youtube_error_reason(exc)
                if reason == "uploadLimitExceeded":
                    item["status"] = "paused_upload_limit"
                    item["error"] = "YouTube channel upload limit reached. Check YouTube Studio; queue paused to avoid repeated failures."
                    state[key] = {"status": "paused_upload_limit", "updated_at": utc_now(),
                                  "reason": reason, "error": item["error"]}
                    state["_global_pause"] = {"reason": reason, "updated_at": utc_now(),
                                              "message": "Resume manually after YouTube allows uploads again."}
                    paused = True
                    log.error("YouTube upload limit reached; pausing remaining queue items.")
                else:
                    item["status"] = "failed"
                    item["error"] = str(exc)[:1000]
                    state[key] = {"status": "failed", "updated_at": utc_now(), "error": str(exc)[:1000]}
                    failed += 1
                    log.exception("Upload failed for %s", key)
            write_json(QUEUE_FILE, queue)
            write_json(STATE_FILE, state)
            if paused:
                break
        return {"uploaded": uploaded, "failed": failed, "needs_review": needs_review, "paused": paused}


def main():
    parser = argparse.ArgumentParser(description="Upload approved Viral Voltage videos.")
    parser.add_argument("--once", action="store_true", help="Process the queue once and exit.")
    parser.add_argument("--interval", type=int, default=300, help="Seconds between queue checks (minimum 60).")
    parser.add_argument("--resume-upload-limit", action="store_true",
                        help="Clear the global upload-limit pause after confirming YouTube allows uploads again.")
    args = parser.parse_args()
    interval = max(60, args.interval)
    if args.resume_upload_limit:
        state = read_json(STATE_FILE, {})
        if isinstance(state, dict):
            state.pop("_global_pause", None)
            write_json(STATE_FILE, state)
        queue = read_json(QUEUE_FILE, [])
        if isinstance(queue, list):
            for item in queue:
                if isinstance(item, dict) and item.get("status") == "paused_upload_limit":
                    item["status"] = "pending"
                    item.pop("error", None)
            write_json(QUEUE_FILE, queue)
        log.info("Global upload-limit pause cleared. Paused items returned to pending; only approved, rights-confirmed items will be processed.")
        if args.once:
            process_queue()
            return
    if args.once:
        process_queue()
        return
    log.info("Viral Voltage uploader running; checking every %s seconds.", interval)
    while True:
        try:
            process_queue()
        except Exception:
            log.exception("Queue check failed; will retry.")
        time.sleep(interval)


if __name__ == "__main__":
    main()
