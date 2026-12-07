#!/usr/bin/env python3
"""Quota-conscious scheduled discovery of public 1M+ short-form candidates.

This collects public metadata only. It never downloads footage or uploads videos.
"""
import argparse
import logging
import os
import signal
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
LOCK_FILE = DATA_DIR / "shorts_monitor.lock"
LOG_FILE = DATA_DIR / "shorts_monitor.log"
PID_FILE = DATA_DIR / "shorts_monitor.pid"
MIN_VIEWS = 1_000_000
TOPICS = ("Minecraft", "Fortnite", "GTA", "viral entertainment")
STOP = False


def stop_handler(_signum, _frame):
    global STOP
    STOP = True


def acquire_lock():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(str(LOCK_FILE), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(str(os.getpid()))
        return True
    except FileExistsError:
        try:
            old_pid = int(LOCK_FILE.read_text(encoding="utf-8").strip())
            os.kill(old_pid, 0)
            return False
        except (OSError, ValueError):
            LOCK_FILE.unlink(missing_ok=True)
            return acquire_lock()


def release_lock():
    try:
        if LOCK_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
            LOCK_FILE.unlink(missing_ok=True)
    except OSError:
        pass
    try:
        if PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
            PID_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def discover_once():
    # Import after setting BASE_DIR so the existing local API-key configuration is reused.
    sys.path.insert(0, str(BASE_DIR))
    import app as dashboard
    from intelligence.shorts_review_queue import add_candidates

    found = []
    errors = []
    for topic in TOPICS:
        if STOP:
            break
        videos, error = dashboard.search_youtube(topic + " shorts", max_results=25)
        if error:
            errors.append(f"{topic}: {error}")
            logging.warning("Search failed for %s: %s", topic, error)
            continue
        for video in videos:
            duration = int(video.get("duration", 0) or 0)
            views = int(video.get("views", 0) or 0)
            if views >= MIN_VIEWS and 1 <= duration <= 180:
                item = dict(video)
                item["topic"] = topic
                found.append(item)
    added, duplicates = add_candidates(
        dashboard.SHORTS_QUEUE_FILE, found, MIN_VIEWS
    )
    logging.info(
        "Cycle complete: %d qualifying results, %d new queue entries, %d duplicates, %d topic errors",
        len(found), added, duplicates, len(errors),
    )
    return added


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval-hours", type=float, default=12.0)
    parser.add_argument("--run-once", action="store_true")
    args = parser.parse_args()
    interval = max(6.0, min(args.interval_hours, 24.0)) * 3600

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(LOG_FILE), logging.StreamHandler()],
    )
    signal.signal(signal.SIGTERM, stop_handler)
    signal.signal(signal.SIGINT, stop_handler)

    if not acquire_lock():
        logging.error("Another Shorts monitor instance is already running.")
        return 2
    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    logging.info("Monitor started; interval %.1f hours; minimum views %s", interval / 3600, MIN_VIEWS)
    try:
        while not STOP:
            try:
                discover_once()
            except Exception:
                logging.exception("Discovery cycle failed; will retry at next interval.")
            if args.run_once:
                break
            # Sleep in short increments so SIGTERM is handled promptly.
            deadline = time.monotonic() + interval
            while not STOP and time.monotonic() < deadline:
                time.sleep(min(30, max(1, deadline - time.monotonic())))
    finally:
        release_lock()
        logging.info("Monitor stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
