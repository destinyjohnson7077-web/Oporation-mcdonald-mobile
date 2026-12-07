"""Windows-side adapter that runs a separately installed Chopify CLI.

This worker is intentionally stdlib-only. It accepts a local, permission-cleared
source file and never downloads URLs or executes model-generated shell commands.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SUPPORTED = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}


def load_manifest(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read valid job manifest: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Manifest root must be a JSON object.")
    required = ("job_id", "source_path", "permission_record_id", "authorized")
    missing = [key for key in required if key not in data]
    if missing:
        raise ValueError("Missing manifest fields: " + ", ".join(missing))
    if data["authorized"] is not True:
        raise ValueError("Source is not marked as authorized; refusing to process.")
    if not isinstance(data["permission_record_id"], str) or not data["permission_record_id"].strip():
        raise ValueError("A non-empty permission_record_id is required.")
    if not isinstance(data["job_id"], str) or not data["job_id"].strip():
        raise ValueError("job_id must be a non-empty string.")
    return data


def validate_source(value: str) -> Path:
    # URL inputs are deliberately rejected: this worker only processes local files
    # with an explicit permission record.
    if "://" in value:
        raise ValueError("Only local source paths are accepted by this worker.")
    source = Path(value).expanduser().resolve(strict=True)
    if not source.is_file():
        raise ValueError("source_path must point to a regular file.")
    if source.suffix.lower() not in SUPPORTED:
        raise ValueError(f"Unsupported media extension: {source.suffix}")
    return source


def run_job(manifest_path: Path, chopify_root: Path, projects_root: Path) -> dict[str, Any]:
    job = load_manifest(manifest_path)
    source = validate_source(str(job["source_path"]))
    root = chopify_root.expanduser().resolve(strict=True)
    cli = root / "chopify.py"
    if not cli.is_file():
        raise ValueError(f"Chopify CLI not found: {cli}")
    projects = projects_root.expanduser().resolve()
    projects.mkdir(parents=True, exist_ok=True)
    # Restrict job IDs to safe directory names; never use arbitrary manifest paths.
    safe_id = "".join(c for c in job["job_id"] if c.isalnum() or c in "-_")
    if not safe_id or safe_id != job["job_id"]:
        raise ValueError("job_id may contain only letters, digits, hyphens and underscores.")
    workdir = (projects / safe_id).resolve()
    if projects not in workdir.parents:
        raise ValueError("Resolved work directory escaped the projects root.")
    workdir.mkdir(parents=True, exist_ok=True)

    timeout_seconds = job.get("timeout_seconds", 21600)
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int):
        raise ValueError("timeout_seconds must be an integer.")
    if not 30 <= timeout_seconds <= 86400:
        raise ValueError("timeout_seconds must be between 30 and 86400.")

    command = [
        sys.executable, str(cli), str(source),
        "--action", "prepare",
        "--workdir", str(workdir),
        "--aspect", "9:16",
    ]
    started = time.time()
    result = subprocess.run(
        command,
        cwd=str(root),
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        check=False,
        shell=False,
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )
    report = {
        "job_id": safe_id,
        "status": "prepared" if result.returncode == 0 else "failed",
        "return_code": result.returncode,
        "source_path": str(source),
        "permission_record_id": job["permission_record_id"],
        "workdir": str(workdir),
        "elapsed_seconds": round(time.time() - started, 2),
        "stdout_tail": result.stdout[-8000:],
        "stderr_tail": result.stderr[-8000:],
        "command": command,
    }
    report_path = workdir / "worker_result.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    if result.returncode != 0:
        raise RuntimeError(f"Chopify failed; see {report_path}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a permission-cleared local video through Chopify prepare.")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--chopify-root", type=Path, required=True)
    parser.add_argument("--projects-root", type=Path, default=Path("worker_projects"))
    args = parser.parse_args()
    try:
        report = run_job(args.manifest, args.chopify_root, args.projects_root)
        print(json.dumps(report, indent=2))
        return 0
    except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"WORKER ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
