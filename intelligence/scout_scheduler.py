"""Restartable, quota-conscious scheduler for approved free Scout metadata sources.

Run: python -m intelligence.scout_scheduler
Stop with Ctrl+C. This process never activates paid/restricted sources.
"""
from __future__ import annotations

import argparse
import logging
import signal
import time
from datetime import datetime, timezone
from pathlib import Path

from intelligence.connectors.public_sources import CONNECTORS
from intelligence.scout_database import connect, record_run, upsert_observation
from intelligence.source_registry import load_registry, source_enabled

ROOT = Path(__file__).resolve().parents[1]
LOG_PATH = ROOT / "data" / "scout_sources.log"
STOP = False
POLL_SECONDS = 60 * 60

def _stop(signum, frame):
    global STOP
    STOP = True

def run_once(db_path=None) -> dict[str, int]:
    registry = load_registry()
    results: dict[str, int] = {}
    db = connect(db_path) if db_path else connect()
    try:
        for source_id, connector in CONNECTORS.items():
            if not source_enabled(source_id, registry):
                continue
            started = datetime.now(timezone.utc).isoformat()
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
                results[source_id] = -1
                logging.warning("%s: %s", source_id, message)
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
