"""Restartable, quota-conscious scheduler for approved free Scout metadata sources.

Run: python -m intelligence.scout_scheduler
Stop with Ctrl+C. This process never activates paid/restricted sources.
"""
from __future__ import annotations

import argparse
import logging
import signal
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from intelligence.connectors.public_sources import CONNECTORS, SourceHTTPError
from intelligence.scout_database import connect, record_run, upsert_observation
from intelligence.source_registry import load_registry, source_enabled

ROOT = Path(__file__).resolve().parents[1]
LOG_PATH = ROOT / "data" / "scout_sources.log"
STOP = False
POLL_SECONDS = 60 * 60
MAX_COOLDOWN_SECONDS = 6 * 60 * 60


def _stop(signum, frame):
    global STOP
    STOP = True


def _cooldown_seconds(exc: Exception, consecutive_failures: int) -> int:
    if isinstance(exc, SourceHTTPError):
        if exc.status == 429:
            return 15 * 60
        if exc.status in (401, 403):
            return 24 * 60 * 60
    return min(5 * 60 * (2 ** max(0, consecutive_failures - 1)), MAX_COOLDOWN_SECONDS)


def _source_is_cooling_down(db, source_id: str, now: datetime) -> bool:
    row = db.execute("SELECT next_allowed_at FROM source_state WHERE source_id=?", (source_id,)).fetchone()
    if not row or not row["next_allowed_at"]:
        return False
    try:
        next_allowed = datetime.fromisoformat(row["next_allowed_at"])
        if next_allowed.tzinfo is None:
            next_allowed = next_allowed.replace(tzinfo=timezone.utc)
        return next_allowed > now
    except (TypeError, ValueError):
        return False


def run_once(db_path=None) -> dict[str, int]:
    registry = load_registry()
    results: dict[str, int] = {}
    db = connect(db_path) if db_path else connect()
    try:
        for source_id, connector in CONNECTORS.items():
            if not source_enabled(source_id, registry):
                continue
            now = datetime.now(timezone.utc)
            if _source_is_cooling_down(db, source_id, now):
                results[source_id] = -2
                logging.info("%s: skipped; source cooldown is active", source_id)
                continue
            started = now.isoformat()
            try:
                records = connector()
                for item in records:
                    upsert_observation(db, item)
                record_run(db, source_id, "success", len(records), started_at=started)
                results[source_id] = len(records)
                logging.info("%s: stored %d metadata records", source_id, len(records))
            except Exception as exc:
                message = f"{type(exc).__name__}: {exc}"
                record_run(db, source_id, "error", 0, message, started_at=started)
                row = db.execute("SELECT consecutive_failures FROM source_state WHERE source_id=?", (source_id,)).fetchone()
                failures = int(row["consecutive_failures"]) if row else 1
                cooldown = _cooldown_seconds(exc, failures)
                next_allowed = (datetime.now(timezone.utc) + timedelta(seconds=cooldown)).isoformat()
                db.execute("UPDATE source_state SET next_allowed_at=? WHERE source_id=?", (next_allowed, source_id))
                db.commit()
                results[source_id] = -1
                logging.warning("%s: %s; retry no sooner than %s", source_id, message, next_allowed)
    finally:
        db.close()
    return results


def main():
    parser = argparse.ArgumentParser(description="Scout free-source metadata scheduler")
    parser.add_argument("--once", action="store_true", help="Run each enabled connector once and exit")
    parser.add_argument("--interval", type=int, default=POLL_SECONDS, help="Seconds between collection rounds")
    args = parser.parse_args()
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(LOG_PATH, encoding="utf-8"), logging.StreamHandler()])
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    logging.info("Scout source scheduler starting; paid and restricted sources remain disabled.")
    while not STOP:
        started = time.monotonic()
        results = run_once()
        logging.info("Collection round complete: %s", results)
        if args.once:
            break
        wait = max(1, args.interval - int(time.monotonic() - started))
        for _ in range(wait):
            if STOP:
                break
            time.sleep(1)
    logging.info("Scout source scheduler stopped cleanly.")


if __name__ == "__main__":
    main()
