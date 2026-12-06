#!/usr/bin/env python3
"""Multi-catalog dataset discovery registry. Metadata only; never downloads dataset files."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "dataset_registry.sqlite3"
USER_AGENT = "OperationMcDonaldMobile-DatasetDiscovery/1.0 (metadata-only; contact via repository)"
TIMEOUT = 25
MAX_RETRIES = 3

SOURCES = {
    "huggingface": {
        "kind": "dataset_hub",
        "base": "https://huggingface.co/api/datasets",
        "terms": "https://huggingface.co/terms",
        "note": "Public dataset Hub metadata; gated/private datasets may be inaccessible.",
    },
    "zenodo": {
        "kind": "research_repository",
        "base": "https://zenodo.org/api/records/",
        "terms": "https://zenodo.org/terms",
        "note": "Published research-record metadata; files are not downloaded.",
    },
    "ckan_datagov": {
        "kind": "open_data_catalog",
        "base": "https://api.gsa.gov/technology/datagov/v4/search",
        "terms": "https://www.data.gov/privacy-policy/",
        "note": "Data.gov CKAN catalog metadata; individual dataset terms still apply.",
    },
}

TOPIC_TERMS = {
    "speech_audio": ["speech", "audio", "voice", "prosody", "emotion recognition", "sound event"],
    "video_visual": ["video", "scene detection", "shot boundary", "action recognition", "visual event"],
    "engagement": ["engagement", "viewer retention", "watch time", "short video", "content popularity"],
    "language": ["transcript", "dialogue", "conversation", "sentiment", "storytelling"],
}

PERMISSIVE_LICENSES = {
    "cc0-1.0", "cc-by-4.0", "cc-by-3.0", "mit", "apache-2.0", "bsd-3-clause",
    "bsd-2-clause", "isc", "unlicense", "odc-by", "odbl-1.0",
}
RESTRICTIVE_HINTS = ("non-commercial", "noncommercial", "no-derivatives",
                     "cc-by-nc", "cc-by-nd", "cc-by-sa", "-nc-", "-nd-", "-sa-",
                     "research only", "personal use", "all rights reserved")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def http_json(url: str, timeout: int = TIMEOUT, headers: dict | None = None) -> dict | list:
    last_error = None
    for attempt in range(MAX_RETRIES):
        try:
            request_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
            if headers:
                request_headers.update(headers)
            request = Request(url, headers=request_headers)
            with urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            last_error = f"HTTP {exc.code}"
            if exc.code not in (408, 429, 500, 502, 503, 504):
                raise RuntimeError(f"{last_error} from {url}") from exc
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        if attempt < MAX_RETRIES - 1:
            time.sleep(min(8, 2 ** attempt))
    raise RuntimeError(f"Request failed after {MAX_RETRIES} attempts: {last_error}")


def clean_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ", ".join(clean_text(v) for v in value if v is not None)
    if isinstance(value, dict):
        return clean_text(value.get("id") or value.get("title") or value.get("name") or "")
    return re.sub(r"\s+", " ", str(value)).strip()


def license_status(license_value: str) -> str:
    value = license_value.lower().strip()
    if not value:
        return "unknown_review_required"

    # Catalogs use inconsistent spellings (e.g. "CC BY-NC 4.0",
    # "cc_by_nc_4_0", and SPDX-like identifiers). Compact separators first.
    compact = re.sub(r"[^a-z0-9]+", "", value)
    if any(token in compact for token in (
        "noncommercial", "bync", "bynd", "bysa", "researchonly",
        "personaluse", "allrightsreserved",
    )):
        return "restricted_or_conditional_review"

    normalized = re.sub(r"[^a-z0-9.]+", "-", value).strip("-")
    permissive = {
        "cc0-1.0", "cc-by-4.0", "cc-by-3.0", "mit", "apache-2.0",
        "bsd-3-clause", "bsd-2-clause", "isc", "unlicense",
        "odc-by", "odbl-1.0",
    }
    if normalized in permissive:
        return "candidate_permissive_verify_terms"
    return "unknown_review_required"


def relevance_score(query: str, title: str, description: str, tags: str) -> int:
    terms = [x.lower() for x in re.findall(r"[a-z0-9]+", query.lower()) if len(x) > 2]
    haystack = f"{title} {description} {tags}".lower()
    if not terms:
        return 0
    matched = sum(1 for term in terms if term in haystack)
    return round(100 * matched / len(set(terms)))


def stable_id(provider: str, external_id: str, url: str) -> str:
    raw = f"{provider}|{external_id}|{url}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def normalize(provider: str, external_id: str, title: str, description: str, url: str,
              license_value: str, tags, query: str, raw: dict) -> dict:
    tags_text = clean_text(tags)
    title = clean_text(title)
    description = clean_text(description)[:5000]
    url = clean_text(url)
    license_value = clean_text(license_value)
    return {
        "id": stable_id(provider, clean_text(external_id), url),
        "provider": provider,
        "external_id": clean_text(external_id),
        "title": title,
        "description": description,
        "url": url,
        "license": license_value,
        "license_status": license_status(license_value),
        "tags": tags_text,
        "query": query,
        "relevance": relevance_score(query, title, description, tags_text),
        "discovered_at": now_iso(),
        "metadata_json": json.dumps(raw, ensure_ascii=False)[:20000],
    }


def search_huggingface(query: str, limit: int) -> list[dict]:
    url = SOURCES["huggingface"]["base"] + "?" + urlencode({"search": query, "limit": limit, "full": "true"})
    payload = http_json(url)
    rows = []
    for item in payload if isinstance(payload, list) else []:
        card = item.get("cardData") or {}
        tags = item.get("tags") or []
        license_value = card.get("license") or next(
            (tag.split(":", 1)[1] for tag in tags if tag.startswith("license:")), ""
        )
        repo_id = item.get("id") or item.get("modelId") or ""
        rows.append(normalize(
            "huggingface", repo_id, repo_id, card.get("description", ""),
            "https://huggingface.co/datasets/" + quote(repo_id, safe="/"),
            license_value, tags, query, item
        ))
    return rows


def search_zenodo(query: str, limit: int) -> list[dict]:
    url = SOURCES["zenodo"]["base"] + "?" + urlencode({"q": query, "size": min(limit, 100), "sort": "bestmatch"})
    payload = http_json(url, timeout=45)
    hits = (payload.get("hits") or {}).get("hits") or []
    rows = []
    for item in hits:
        meta = item.get("metadata") or {}
        lic = meta.get("license") or {}
        identifier = item.get("id") or item.get("doi") or ""
        record_url = item.get("links", {}).get("html") or item.get("doi_url") or ""
        rows.append(normalize(
            "zenodo", identifier, meta.get("title", ""), meta.get("description", ""),
            record_url, lic.get("id") or lic.get("title") or lic,
            meta.get("keywords") or [], query, item
        ))
    return rows


def search_ckan(query: str, limit: int) -> list[dict]:
    """Search the current Data.gov Catalog API v4 (the former CKAN API was retired)."""
    base = SOURCES["ckan_datagov"]["base"]
    url = base + "?" + urlencode({"q": query, "per_page": min(limit, 100), "sort": "relevance"})
    payload = http_json(url, headers={"X-Api-Key": "DEMO_KEY"})
    rows = []
    for item in payload.get("results") or []:
        dcat = item.get("dcat") or {}
        identifier = item.get("identifier") or item.get("slug") or ""
        dataset_url = item.get("landingPage") or (
            "https://catalog.data.gov/dataset/" + clean_text(item.get("slug"))
        )
        tags = item.get("keyword") or []
        publisher = item.get("publisher") or ""
        description = item.get("description") or ""
        if publisher:
            description = f"{description} Publisher: {publisher}".strip()
        rows.append(normalize(
            "ckan_datagov", identifier, item.get("title", ""), description,
            dataset_url, dcat.get("license") or dcat.get("rights") or "",
            tags, query, item
        ))
    return rows


ADAPTERS = {
    "huggingface": search_huggingface,
    "zenodo": search_zenodo,
    "ckan_datagov": search_ckan,
}


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.execute("""
        CREATE TABLE IF NOT EXISTS datasets (
            id TEXT PRIMARY KEY, provider TEXT NOT NULL, external_id TEXT,
            title TEXT, description TEXT, url TEXT, license TEXT, license_status TEXT,
            tags TEXT, query TEXT, relevance INTEGER, discovered_at TEXT,
            metadata_json TEXT
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS idx_datasets_provider ON datasets(provider)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_datasets_relevance ON datasets(relevance)")
    db.commit()
    return db


def save_rows(rows: list[dict]) -> int:
    if not rows:
        return 0
    with connect() as db:
        before = db.total_changes
        db.executemany("""
            INSERT INTO datasets VALUES (
                :id,:provider,:external_id,:title,:description,:url,:license,
                :license_status,:tags,:query,:relevance,:discovered_at,:metadata_json
            )
            ON CONFLICT(id) DO UPDATE SET
                title=excluded.title, description=excluded.description,
                license=excluded.license, license_status=excluded.license_status,
                tags=excluded.tags, query=excluded.query,
                relevance=MAX(datasets.relevance, excluded.relevance),
                discovered_at=excluded.discovered_at, metadata_json=excluded.metadata_json
        """, rows)
        return db.total_changes - before


def run_search(query: str, providers: list[str], limit: int) -> None:
    total = 0
    for provider in providers:
        print(f"\n[{provider}] searching: {query}", flush=True)
        try:
            rows = ADAPTERS[provider](query, limit)
            changed = save_rows(rows)
            total += len(rows)
            print(f"  discovered {len(rows)}; new/updated {changed}", flush=True)
            for row in sorted(rows, key=lambda x: x["relevance"], reverse=True)[:5]:
                print(f"  - {row['title'][:100]} | relevance {row['relevance']} | {row['license_status']}")
        except Exception as exc:
            print(f"  source error: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
    print(f"\nComplete. {total} metadata records returned. Registry: {DB_PATH}", flush=True)


def show_stats() -> None:
    with connect() as db:
        total = db.execute("SELECT COUNT(*) FROM datasets").fetchone()[0]
        print(f"Registry records: {total}")
        for provider, count in db.execute("SELECT provider, COUNT(*) FROM datasets GROUP BY provider ORDER BY provider"):
            print(f"  {provider}: {count}")
        for status, count in db.execute("SELECT license_status, COUNT(*) FROM datasets GROUP BY license_status ORDER BY license_status"):
            print(f"  license {status}: {count}")


def export_json(path: str) -> None:
    target = Path(path).expanduser()
    with connect() as db:
        db.row_factory = sqlite3.Row
        rows = [dict(row) for row in db.execute(
            "SELECT id,provider,external_id,title,description,url,license,license_status,tags,query,relevance,discovered_at FROM datasets ORDER BY relevance DESC"
        )]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Exported {len(rows)} metadata records to {target}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Discover dataset metadata from public catalogs; does not download dataset files.")
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search", help="Search multiple public dataset catalogs")
    search.add_argument("query", help="Topic, e.g. speech emotion recognition")
    search.add_argument("--limit", type=int, default=25, help="Maximum results per provider (1-100)")
    search.add_argument("--providers", nargs="+", choices=sorted(ADAPTERS), default=list(ADAPTERS))
    sub.add_parser("stats", help="Show local registry counts and license-review status")
    export = sub.add_parser("export", help="Export metadata registry to JSON")
    export.add_argument("--output", default=str(DATA_DIR / "dataset_registry_export.json"))
    args = parser.parse_args()
    if args.command == "search":
        if not args.query.strip():
            parser.error("query cannot be empty")
        run_search(args.query.strip(), args.providers, max(1, min(args.limit, 100)))
    elif args.command == "stats":
        show_stats()
    elif args.command == "export":
        export_json(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
