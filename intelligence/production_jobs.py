"""Crash-safe local persistence for clip-production jobs.

The JSON file contains metadata only; media remains in uploads/ and outputs/.
Writes are atomic so a process interruption cannot leave half-written JSON.
"""
import json
import os
import threading
from datetime import datetime
from pathlib import Path

_lock = threading.RLock()


def _now():
    return datetime.now().isoformat()


def load_jobs(path):
    path = Path(path)
    with _lock:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return {}
        if not isinstance(payload, dict):
            return {}
        return {str(key): value for key, value in payload.items()
                if isinstance(value, dict)}


def save_jobs(path, jobs):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        temp = path.with_name(path.name + ".tmp")
        temp.write_text(json.dumps(jobs, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(str(temp), str(path))


def upsert_job(path, job):
    if not isinstance(job, dict) or not job.get("id"):
        raise ValueError("A job with an id is required.")
    with _lock:
        jobs = load_jobs(path)
        record = dict(jobs.get(str(job["id"]), {}))
        record.update(job)
        record["updated_at"] = _now()
        jobs[str(job["id"])] = record
        save_jobs(path, jobs)
        return dict(record)


def recover_jobs(path):
    """Mark in-flight work for human inspection; never auto-repeat media renders."""
    jobs = load_jobs(path)
    changed = False
    for job in jobs.values():
        if job.get("status") == "processing":
            job["status"] = "needs_review"
            job["error"] = (
                "App restarted while this job was processing. Inspect existing clips "
                "before retrying; automatic rerun is disabled to prevent duplicates."
            )
            job["recovered_at"] = _now()
            job["updated_at"] = job["recovered_at"]
            changed = True
    if changed:
        save_jobs(path, jobs)
    return jobs


def delete_job(path, job_id):
    """Delete only the metadata record. Never delete uploaded or rendered media."""
    with _lock:
        jobs = load_jobs(path)
        removed = jobs.pop(str(job_id), None) is not None
        if removed:
            save_jobs(path, jobs)
        return removed
