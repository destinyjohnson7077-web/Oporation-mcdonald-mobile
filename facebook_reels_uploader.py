#!/usr/bin/env python3
"""Facebook Page Reels publisher using the existing Viral Voltage upload queue.

Facebook approval is independent from YouTube approval. Drafts are the default;
publishing requires facebook_publish_approved=true.
"""
import argparse
import json
import logging
import os
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent
QUEUE_FILE = BASE / "data" / "upload_queue.json"
STATE_FILE = BASE / "data" / "facebook_upload_state.json"
LOCK_FILE = BASE / "data" / "facebook_upload_worker.lock"
LOG_FILE = BASE / "data" / "facebook_reels_upload.log"
PAGE_ID_FILE = BASE / "config" / "facebook_page_id"
TOKEN_FILE = BASE / "config" / "facebook_page_access_token"
API_VERSION = os.environ.get("META_GRAPH_API_VERSION", "v27.0")
GRAPH_ROOT = f"https://graph.facebook.com/{API_VERSION}"
ALLOWED_ROOTS = ((BASE / "outputs").resolve(), (BASE / "uploads").resolve())
CHUNK_SIZE = 8 * 1024 * 1024
REQUEST_TIMEOUT = (20, 180)

LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                    handlers=[logging.FileHandler(LOG_FILE), logging.StreamHandler()])
log = logging.getLogger("viral-voltage-facebook")


class FacebookUploadUncertain(RuntimeError):
    """A Reels upload session started but completion could not be confirmed."""


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, data):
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
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            break
        except FileExistsError as exc:
            try:
                pid = int(path.read_text(encoding="utf-8").strip())
                os.kill(pid, 0)
            except ProcessLookupError:
                path.unlink(missing_ok=True)
                continue
            except (OSError, ValueError):
                raise RuntimeError("Facebook uploader lock exists; refusing to start another worker.") from exc
            raise RuntimeError("Facebook uploader is already running (lock is held).") from exc
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))
    try:
        yield
    finally:
        try:
            if path.read_text(encoding="utf-8").strip() == str(os.getpid()):
                path.unlink(missing_ok=True)
        except OSError:
            pass


def get_config():
    page_id = os.environ.get("FACEBOOK_PAGE_ID", "").strip()
    token = os.environ.get("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip()
    if not page_id and PAGE_ID_FILE.is_file():
        page_id = PAGE_ID_FILE.read_text(encoding="utf-8").strip()
    if not token and TOKEN_FILE.is_file():
        token = TOKEN_FILE.read_text(encoding="utf-8").strip()
    if not page_id or not token:
        raise RuntimeError(
            "Facebook is not configured. Add config/facebook_page_id and "
            "config/facebook_page_access_token, or set FACEBOOK_PAGE_ID and "
            "FACEBOOK_PAGE_ACCESS_TOKEN."
        )
    return page_id, token


def resolve_media(value):
    path = (BASE / str(value)).resolve()
    if not any(path == root or root in path.parents for root in ALLOWED_ROOTS):
        raise ValueError("Video path must be inside outputs/ or uploads/.")
    if not path.is_file() or path.suffix.lower() not in {".mp4", ".mov", ".mkv", ".webm", ".m4v"}:
        raise ValueError("Video file is missing or its format is unsupported.")
    return path


def graph_post(path, token, data, files=None, timeout=REQUEST_TIMEOUT):
    response = requests.post(path, data={**data, "access_token": token},
                             files=files, timeout=timeout)
    try:
        payload = response.json()
    except ValueError:
        payload = {"error": {"message": response.text[:500]}}
    if not response.ok or (isinstance(payload, dict) and payload.get("error")):
        error = payload.get("error", {}) if isinstance(payload, dict) else {}
        raise RuntimeError(f"Meta Graph API {response.status_code}: {error.get('message', response.text[:500])}")
    return payload


def upload_reel(item, page_id=None, token=None, session=requests):
    if item.get("facebook_approved") is not True:
        raise ValueError("Skipped: facebook_approved=true is required.")
    if item.get("facebook_rights_confirmed") is not True:
        raise ValueError("Skipped: facebook_rights_confirmed=true is required.")
    page_id, token = (page_id, token) if page_id and token else get_config()
    media = resolve_media(item["file"])
    size = media.stat().st_size
    title = str(item.get("facebook_title") or item.get("title") or media.stem)[:255]
    description = str(item.get("facebook_description") or item.get("description") or "")[:10000]
    publish = item.get("facebook_publish_approved") is True

    start = graph_post(
        f"{GRAPH_ROOT}/{page_id}/video_reels", token,
        {"upload_phase": "START", "file_size": str(size), "title": title},
    )
    video_id = str(start.get("video_id") or "")
    upload_url = start.get("upload_url")
    if not video_id or not upload_url:
        raise RuntimeError("Meta did not return a video_id and upload_url for the Reels session.")
    from urllib.parse import urlparse
    parsed_upload_url = urlparse(upload_url)
    if parsed_upload_url.scheme != "https" or not ((parsed_upload_url.hostname or "") == "facebook.com" or (parsed_upload_url.hostname or "").endswith(".facebook.com")):
        raise RuntimeError("Meta returned an unexpected Reels upload URL; refusing to send the Page token.")

    # The Reels upload URL accepts the raw file body with the required offset headers.
    try:
        with media.open("rb") as handle:
            response = session.post(
                upload_url, data=handle,
                headers={"Authorization": f"OAuth {token}", "offset": "0",
                         "file_size": str(size), "Content-Type": "application/octet-stream"},
                timeout=REQUEST_TIMEOUT,
            )
        response.raise_for_status()
        transfer_result = response.json() if response.content else {}
        if isinstance(transfer_result, dict) and transfer_result.get("error"):
            raise RuntimeError(transfer_result["error"].get("message", "Meta media transfer failed."))
        finish = graph_post(
            f"{GRAPH_ROOT}/{page_id}/video_reels", token,
            {"upload_phase": "FINISH", "video_id": video_id,
             "description": description,
             "video_state": "PUBLISHED" if publish else "DRAFT"},
        )
    except Exception as exc:
        raise FacebookUploadUncertain(
            f"Facebook Reels session {video_id} started, but completion was not confirmed. "
            "Check the Page's Reels/drafts before retrying."
        ) from exc

    if finish.get("success") is not True and not finish.get("post_id"):
        raise FacebookUploadUncertain(
            f"Meta did not confirm completion for Reels video {video_id}. Check Facebook before retrying."
        )
    return {"video_id": video_id, "post_id": finish.get("post_id"),
            "video_state": "PUBLISHED" if publish else "DRAFT"}


def process_queue():
    with worker_lock():
        queue = read_json(QUEUE_FILE, [])
        if not isinstance(queue, list):
            raise RuntimeError("data/upload_queue.json must contain a JSON list.")
        state = read_json(STATE_FILE, {})
        if not isinstance(state, dict):
            state = {}

        # Never blindly repeat a session that may have completed before a crash.
        for item in queue:
            if isinstance(item, dict) and item.get("facebook_status") == "uploading":
                item["facebook_status"] = "needs_review"
                item["facebook_error"] = "Worker stopped during upload. Check Facebook Page Reels and drafts before retrying."
        write_json(QUEUE_FILE, queue)

        pause = state.get("_global_pause")
        if isinstance(pause, dict) and pause.get("reason"):
            return {"uploaded": 0, "failed": 0, "needs_review": 0, "paused": True}

        eligible = [item for item in queue if isinstance(item, dict)
                    and item.get("facebook_status", "pending") == "pending"
                    and item.get("facebook_approved") is True
                    and item.get("facebook_rights_confirmed") is True]
        if not eligible:
            log.info("No Facebook-approved pending uploads.")
            return {"uploaded": 0, "failed": 0, "needs_review": 0}

        page_id, token = get_config()
        uploaded = failed = needs_review = 0
        for item in eligible:
            key = str(item.get("id") or item.get("file") or "")
            if not key:
                item["facebook_status"] = "failed"
                item["facebook_error"] = "Queue item needs an id or file."
                failed += 1
                continue
            old = state.get(key, {})
            if old.get("status") == "uploaded":
                item["facebook_status"] = "uploaded"
                item["facebook_video_id"] = old.get("video_id")
                continue
            item["facebook_status"] = "uploading"
            item["facebook_last_attempt_at"] = utc_now()
            item["facebook_attempt_count"] = int(item.get("facebook_attempt_count", 0)) + 1
            item.pop("facebook_error", None)
            state[key] = {"status": "uploading", "started_at": utc_now()}
            write_json(QUEUE_FILE, queue)
            write_json(STATE_FILE, state)
            try:
                result = upload_reel(item, page_id, token)
                item["facebook_status"] = "uploaded"
                item["facebook_video_id"] = result["video_id"]
                item["facebook_post_id"] = result.get("post_id")
                item["facebook_video_state"] = result["video_state"]
                item["facebook_uploaded_at"] = utc_now()
                state[key] = {"status": "uploaded", **result, "uploaded_at": item["facebook_uploaded_at"]}
                uploaded += 1
                log.info("Uploaded %s to Facebook Reels as %s", key, result["video_id"])
            except FacebookUploadUncertain as exc:
                item["facebook_status"] = "needs_review"
                item["facebook_error"] = str(exc)[:1000]
                state[key] = {"status": "needs_review", "updated_at": utc_now(), "error": str(exc)[:1000]}
                needs_review += 1
                log.exception("Facebook upload outcome uncertain for %s", key)
            except Exception as exc:
                item["facebook_status"] = "failed"
                item["facebook_error"] = str(exc)[:1000]
                state[key] = {"status": "failed", "updated_at": utc_now(), "error": str(exc)[:1000]}
                failed += 1
                log.exception("Facebook upload failed for %s", key)
            write_json(QUEUE_FILE, queue)
            write_json(STATE_FILE, state)
        return {"uploaded": uploaded, "failed": failed, "needs_review": needs_review}


def main():
    parser = argparse.ArgumentParser(description="Publish Facebook-approved items from the Viral Voltage queue.")
    parser.add_argument("--once", action="store_true", help="Process the shared queue once and exit.")
    parser.add_argument("--interval", type=int, default=300, help="Seconds between checks (minimum 60).")
    parser.add_argument("--retry-reviewed", help="Queue item id to retry after manually confirming no Reel was created.")
    args = parser.parse_args()
    if args.retry_reviewed:
        queue = read_json(QUEUE_FILE, [])
        for item in queue if isinstance(queue, list) else []:
            if isinstance(item, dict) and str(item.get("id") or item.get("file")) == args.retry_reviewed and item.get("facebook_status") == "needs_review":
                item["facebook_status"] = "pending"
                item.pop("facebook_error", None)
        write_json(QUEUE_FILE, queue)
    if args.once:
        print(json.dumps(process_queue(), indent=2))
        return
    interval = max(60, args.interval)
    log.info("Facebook Reels worker running; checking every %s seconds.", interval)
    while True:
        try:
            process_queue()
        except Exception:
            log.exception("Facebook queue check failed; will retry.")
        time.sleep(interval)


if __name__ == "__main__":
    main()
