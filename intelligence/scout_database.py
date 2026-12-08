"""SQLite storage for normalized Scout observations and provenance."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "scout_intelligence.sqlite3"

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS source_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, source_id TEXT NOT NULL,
  started_at TEXT NOT NULL, finished_at TEXT, status TEXT NOT NULL,
  records_seen INTEGER NOT NULL DEFAULT 0, error TEXT
);
CREATE TABLE IF NOT EXISTS observations (
  id INTEGER PRIMARY KEY AUTOINCREMENT, source_id TEXT NOT NULL,
  external_id TEXT NOT NULL, category TEXT NOT NULL DEFAULT 'general',
  title TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '',
  observed_at TEXT NOT NULL, published_at TEXT,
  metrics_json TEXT NOT NULL DEFAULT '{}', payload_json TEXT NOT NULL DEFAULT '{}',
  rights_status TEXT NOT NULL DEFAULT 'metadata_only',
  training_eligible INTEGER NOT NULL DEFAULT 0,
  UNIQUE(source_id, external_id)
);
CREATE INDEX IF NOT EXISTS idx_observations_category ON observations(category, observed_at);
CREATE INDEX IF NOT EXISTS idx_observations_source ON observations(source_id, observed_at);
CREATE TABLE IF NOT EXISTS source_state (
  source_id TEXT PRIMARY KEY, last_success_at TEXT, last_error TEXT,
  next_allowed_at TEXT, consecutive_failures INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS training_labels (
  id INTEGER PRIMARY KEY AUTOINCREMENT, example_id TEXT NOT NULL,
  label TEXT NOT NULL, label_source TEXT NOT NULL,
  created_at TEXT NOT NULL, reviewer TEXT NOT NULL DEFAULT 'human',
  UNIQUE(example_id, label_source)
);
CREATE TABLE IF NOT EXISTS model_versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, version TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL, metrics_json TEXT NOT NULL,
  artifact_path TEXT, status TEXT NOT NULL DEFAULT 'candidate'
);
"""

def connect(path: str | Path = DEFAULT_DB) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path), timeout=30)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db

def record_run(db: sqlite3.Connection, source_id: str, status: str,
               records_seen: int = 0, error: str | None = None,
               started_at: str | None = None) -> None:
    now = datetime.now(timezone.utc).isoformat()
    db.execute(
        "INSERT INTO source_runs(source_id, started_at, finished_at, status, records_seen, error) VALUES(?,?,?,?,?,?)",
        (source_id, started_at or now, now, status, int(records_seen), error[:1000] if error else None),
    )
    if status == "success":
        db.execute("""INSERT INTO source_state(source_id,last_success_at,last_error,consecutive_failures)
          VALUES(?,?,NULL,0) ON CONFLICT(source_id) DO UPDATE SET
          last_success_at=excluded.last_success_at,last_error=NULL,next_allowed_at=NULL,consecutive_failures=0""",
          (source_id, now))
    else:
        db.execute("""INSERT INTO source_state(source_id,last_error,consecutive_failures)
          VALUES(?,?,1) ON CONFLICT(source_id) DO UPDATE SET
          last_error=excluded.last_error,consecutive_failures=source_state.consecutive_failures+1""",
          (source_id, (error or "unknown error")[:1000]))
    db.commit()

def upsert_observation(db: sqlite3.Connection, item: dict[str, Any]) -> None:
    required = ("source_id", "external_id")
    if any(not item.get(key) for key in required):
        raise ValueError("source_id and external_id are required")
    db.execute("""INSERT INTO observations
      (source_id,external_id,category,title,url,observed_at,published_at,metrics_json,payload_json,rights_status,training_eligible)
      VALUES(?,?,?,?,?,?,?,?,?,?,?)
      ON CONFLICT(source_id,external_id) DO UPDATE SET
      category=excluded.category,title=excluded.title,url=excluded.url,
      observed_at=excluded.observed_at,published_at=excluded.published_at,
      metrics_json=excluded.metrics_json,payload_json=excluded.payload_json,
      rights_status=excluded.rights_status,training_eligible=excluded.training_eligible""",
      (item["source_id"], str(item["external_id"]), item.get("category", "general"),
       item.get("title", ""), item.get("url", ""),
       item.get("observed_at") or datetime.now(timezone.utc).isoformat(),
       item.get("published_at"), json.dumps(item.get("metrics", {}), ensure_ascii=False),
       json.dumps(item.get("payload", {}), ensure_ascii=False),
       item.get("rights_status", "metadata_only"),
       1 if item.get("training_eligible") is True else 0))
    db.commit()

def count_observations(db: sqlite3.Connection, source_id: str | None = None) -> int:
    if source_id:
        return int(db.execute("SELECT COUNT(*) FROM observations WHERE source_id=?", (source_id,)).fetchone()[0])
    return int(db.execute("SELECT COUNT(*) FROM observations").fetchone()[0])
