"""Cross-source discovery context kept separate from YouTube performance rankings.

External APIs provide discovery/coverage signals, not labels for predicting views.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from intelligence.scout_database import connect, DEFAULT_DB

TOPIC_TERMS = {
    "minecraft": ("minecraft", "mcpe"),
    "fortnite": ("fortnite",),
    "gta": ("grand theft auto", "gta5", "gta 5", "gta online", "gta6", "gta 6"),
    "gaming": ("gaming", "video game", "gameplay", "esports"),
    "short_form_video": ("shorts", "short-form", "short video", "vertical video", "tiktok"),
    "clip_editing_ai": ("clipper", "clipping", "video editing", "highlight detection", "opus clip"),
    "creator_tools": ("creator", "youtube", "content creation", "captioning", "subtitles"),
}


def _safe_json(value: str) -> Any:
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return {}


def build_source_report(db_path: str | Path = DEFAULT_DB) -> dict[str, Any]:
    db = connect(db_path)
    try:
        observations = db.execute(
            """SELECT source_id,external_id,category,title,url,observed_at,published_at,
                      metrics_json,payload_json,rights_status,training_eligible
               FROM observations ORDER BY observed_at DESC"""
        ).fetchall()
        runs = db.execute(
            """SELECT r.source_id,r.status,r.records_seen,r.error,r.finished_at
               FROM source_runs r JOIN (
                 SELECT source_id,MAX(id) AS max_id FROM source_runs GROUP BY source_id
               ) latest ON latest.max_id=r.id ORDER BY r.source_id"""
        ).fetchall()
    finally:
        db.close()

    per_source: dict[str, dict[str, Any]] = {}
    topic_sources: dict[str, Counter[str]] = defaultdict(Counter)
    topic_counts: Counter[str] = Counter()
    latest_seen: dict[str, str] = {}
    for row in observations:
        source = row["source_id"]
        entry = per_source.setdefault(source, {
            "source_id": source, "observation_count": 0,
            "categories": Counter(), "latest_observed_at": None,
            "training_eligible_count": 0,
        })
        entry["observation_count"] += 1
        entry["categories"][row["category"]] += 1
        entry["training_eligible_count"] += int(row["training_eligible"] or 0)
        observed = row["observed_at"] or ""
        if observed > (entry["latest_observed_at"] or ""):
            entry["latest_observed_at"] = observed

        payload = _safe_json(row["payload_json"])
        searchable = " ".join([
            str(row["title"] or ""),
            str(row["category"] or ""),
            json.dumps(payload, ensure_ascii=False, sort_keys=True),
        ]).lower()
        matched = [topic for topic, terms in TOPIC_TERMS.items()
                   if any(term in searchable for term in terms)]
        for topic in matched:
            topic_counts[topic] += 1
            topic_sources[topic][source] += 1

    for source, entry in per_source.items():
        entry["categories"] = dict(entry["categories"].most_common())
    run_status = {
        row["source_id"]: {
            "status": row["status"], "records_seen": row["records_seen"],
            "error": row["error"], "finished_at": row["finished_at"],
        } for row in runs
    }
    source_ids = sorted(set(per_source) | set(run_status))
    sources = []
    for source in source_ids:
        entry = per_source.get(source, {
            "source_id": source, "observation_count": 0,
            "categories": {}, "latest_observed_at": None,
            "training_eligible_count": 0,
        })
        entry["last_run"] = run_status.get(source, {"status": "not_run"})
        sources.append(entry)

    topics = []
    for topic, count in topic_counts.most_common():
        topics.append({
            "topic": topic, "matched_observations": count,
            "source_coverage": len(topic_sources[topic]),
            "by_source": dict(topic_sources[topic].most_common()),
            "interpretation": "discovery_coverage_only_not_a_virality_score",
        })
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_observations": len(observations),
        "sources": sources,
        "topic_signals": topics,
        "method": {
            "type": "cross_source_metadata_coverage",
            "limitations": [
                "Counts describe stored metadata coverage, not audience size or trend velocity.",
                "Different sources and metrics are not combined into one score.",
                "Keyword matches are approximate and require human interpretation.",
                "External-source metadata is not automatically eligible for model training.",
                "Public metadata does not grant rights to download, edit, or republish media.",
            ],
        },
    }


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Build a cross-source Scout discovery report.")
    parser.add_argument("--database", default=str(DEFAULT_DB))
    parser.add_argument("--output", default="data/scout_source_intelligence.json")
    args = parser.parse_args()
    report = build_source_report(args.database)
    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(destination)
    print(json.dumps({
        "output": str(destination),
        "total_observations": report["total_observations"],
        "sources": len(report["sources"]),
        "topic_signals": len(report["topic_signals"]),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
