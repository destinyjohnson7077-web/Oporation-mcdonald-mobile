"""Local clip review queue for authorized, user-produced media.

This queue is separate from public Shorts discovery and YouTube upload approval.
It never downloads media or uploads anything.
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_queue(path: str | Path) -> list[dict]:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
        return value if isinstance(value, list) else []
    except (OSError, ValueError, TypeError):
        return []


def write_queue(path: str | Path, items: list[dict]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + f".{os.getpid()}.tmp")
    try:
        temp.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)


def list_output_media(output_dir: str | Path) -> list[str]:
    root = Path(output_dir).resolve()
    if not root.is_dir():
        return []
    return sorted(
        item.name for item in root.iterdir()
        if item.is_file() and item.suffix.lower() in ALLOWED_EXTENSIONS
    )


def add_candidate(queue_path: str | Path, output_dir: str | Path, filename: str,
                  permission_record_id: str, rights_confirmed: bool) -> tuple[bool, str]:
    if not rights_confirmed:
        return False, "Confirm that you own this clip or have documented permission to publish it."
    permission_record_id = str(permission_record_id or "").strip()
    if not permission_record_id:
        return False, "Enter a permission record reference (use owner-created for your own footage)."
    if Path(filename).name != filename or filename in {"", ".", ".."}:
        return False, "Invalid media filename."
    media = Path(output_dir).resolve() / filename
    if media.suffix.lower() not in ALLOWED_EXTENSIONS or not media.is_file():
        return False, "Choose an existing supported video inside outputs/."
    items = read_queue(queue_path)
    if any(item.get("file") == filename and item.get("status") != "rejected" for item in items):
        return False, "This clip is already in the review queue."
    stem = Path(filename).stem.replace("_", " ").replace("-", " ").strip()
    title = "Viral Voltage | " + (stem[:75] or "Short")
    items.append({
        "id": uuid.uuid4().hex,
        "file": filename,
        "source_title": stem,
        "title": title[:100],
        "description": "Edited short-form video. Publish only if you own the source or have documented permission.",
        "tags": ["shorts", "viral voltage", "entertainment"],
        "permission_record_id": permission_record_id[:200],
        "rights_confirmed": True,
        "status": "pending_review",
        "created_at": utc_now(),
        "reviewed_at": None,
    })
    write_queue(queue_path, items)
    return True, "Clip added to review. It is not approved for upload."


def update_review(queue_path: str | Path, candidate_id: str, decision: str) -> tuple[bool, str]:
    if decision not in {"approve", "reject"}:
        return False, "Invalid review decision."
    items = read_queue(queue_path)
    for item in items:
        if item.get("id") != candidate_id:
            continue
        if item.get("status") != "pending_review":
            return False, "Only clips awaiting review can be approved or rejected."
        if item.get("rights_confirmed") is not True or not item.get("permission_record_id"):
            return False, "Rights confirmation and a permission record are required."
        item["status"] = "approved" if decision == "approve" else "rejected"
        item["reviewed_at"] = utc_now()
        write_queue(queue_path, items)
        return True, item["status"]
    return False, "Clip not found."


def mark_added_to_upload(queue_path: str | Path, candidate_id: str) -> tuple[bool, dict | None, str]:
    items = read_queue(queue_path)
    for item in items:
        if item.get("id") != candidate_id:
            continue
        if item.get("status") != "approved":
            return False, None, "Only approved clips can enter upload drafts."
        if item.get("rights_confirmed") is not True or not item.get("permission_record_id"):
            return False, None, "Rights confirmation is missing."
        item["status"] = "added_to_upload_queue"
        item["sent_to_upload_at"] = utc_now()
        write_queue(queue_path, items)
        return True, dict(item), "Added to unapproved private upload drafts."
    return False, None, "Clip not found."


def suggested_metadata(filename: str) -> dict:
    """Conservative deterministic metadata suggestions; no generative AI claim."""
    stem = Path(filename).stem.replace("_", " ").replace("-", " ").strip()
    title = ("Viral Voltage | " + (stem or "Short"))[:100]
    return {
        "title": title,
        "description": "Watch this short from Viral Voltage.\n\n#Shorts",
        "tags": ["shorts", "viral voltage", "entertainment"],
    }
