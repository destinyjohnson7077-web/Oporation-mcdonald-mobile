"""Central registry for Scout data sources and their access/rights policies."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "data" / "source_registry.json"

DEFAULT_SOURCES = {
    "youtube_data": {"name": "YouTube Data API", "access": "existing", "enabled": True, "cost": "quota", "requires_approval": False, "training_allowed": False, "purpose": "Public video metadata discovery; existing train_scout.py integration."},
    "youtube_analytics": {"name": "YouTube Analytics API", "access": "oauth", "enabled": True, "cost": "quota", "requires_approval": False, "training_allowed": True, "purpose": "First-party analytics for the authenticated channel only."},
    "gdelt": {"name": "GDELT DOC API", "access": "free", "enabled": True, "cost": "free", "requires_approval": False, "training_allowed": False, "purpose": "News and event discovery metadata."},
    "bluesky": {"name": "Bluesky public API", "access": "public", "enabled": True, "cost": "free", "requires_approval": False, "training_allowed": False, "purpose": "Public topic discussion signals; do not ingest private data."},
    "github": {"name": "GitHub API", "access": "public", "enabled": True, "cost": "free", "requires_approval": False, "training_allowed": False, "purpose": "Discover software tools and repositories, not audience-performance labels."},
    "huggingface": {"name": "Hugging Face Hub", "access": "public", "enabled": True, "cost": "free", "requires_approval": False, "training_allowed": False, "purpose": "Discover models and datasets; verify each license before use."},
    "google_trends": {"name": "Google Trends", "access": "restricted", "enabled": False, "cost": "free_or_restricted", "requires_approval": False, "training_allowed": False, "purpose": "Enable only when an authorized official access method is configured."},
    "reddit": {"name": "Reddit API", "access": "permission_required", "enabled": False, "cost": "approval_or_paid", "requires_approval": True, "training_allowed": False, "purpose": "Disabled until commercial API permission and content-use terms are verified."},
    "tiktok_research": {"name": "TikTok Research API", "access": "restricted", "enabled": False, "cost": "restricted", "requires_approval": True, "training_allowed": False, "purpose": "Research access is restricted; not a dependency for Scout."},
    "meta_content_library": {"name": "Meta Content Library", "access": "restricted", "enabled": False, "cost": "restricted", "requires_approval": True, "training_allowed": False, "purpose": "Research access only; disabled unless eligibility is confirmed."},
    "paid_data": {"name": "Third-party paid trend data", "access": "paid", "enabled": False, "cost": "paid", "requires_approval": True, "training_allowed": False, "purpose": "Never activate or spend without explicit user approval."},
}

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

def load_registry(path: str | Path = REGISTRY_PATH) -> dict[str, dict[str, Any]]:
    path = Path(path)
    registry = {key: dict(value) for key, value in DEFAULT_SOURCES.items()}
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        saved_sources = saved.get("sources", saved) if isinstance(saved, dict) else {}
        if isinstance(saved_sources, dict):
            for key, value in saved_sources.items():
                if key in registry and isinstance(value, dict):
                    registry[key].update(value)
    except (OSError, ValueError, TypeError):
        pass
    return registry

def save_registry(registry: dict[str, dict[str, Any]], path: str | Path = REGISTRY_PATH) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps({"updated_at": _now(), "sources": registry}, indent=2), encoding="utf-8")
    temp.replace(path)

def source_enabled(source_id: str, registry: dict[str, dict[str, Any]] | None = None) -> bool:
    registry = registry or load_registry()
    source = registry.get(source_id, {})
    if not source.get("enabled", False):
        return False
    if source.get("requires_approval") and os.environ.get("SCOUT_APPROVED_PAID_SOURCES", "").lower() != "true":
        return False
    return True
