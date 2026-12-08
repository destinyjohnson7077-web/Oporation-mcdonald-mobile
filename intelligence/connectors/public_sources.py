"""Free public metadata connectors. No media downloading or model-training ingestion."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any

USER_AGENT = "OperationMcDonaldMobile-Scout/1.0 (metadata research)"


class SourceHTTPError(RuntimeError):
    def __init__(self, status: int, message: str = "", retry_after: str | None = None):
        self.status = int(status)
        self.retry_after = retry_after
        super().__init__(f"HTTP {self.status}: {message[:300]}")


def _get_json(url: str, headers: dict[str, str] | None = None) -> Any:
    request_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    request_headers.update(headers or {})
    request = urllib.request.Request(url, headers=request_headers)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            content_type = response.headers.get("Content-Type", "")
            body = response.read().decode("utf-8")
            if "json" not in content_type.lower():
                raise ValueError(f"Expected JSON response, received {content_type or 'unknown content type'}")
            return json.loads(body)
    except urllib.error.HTTPError as exc:
        retry_after = exc.headers.get("Retry-After") if exc.headers else None
        detail = exc.read(300).decode("utf-8", errors="replace") if exc.fp else exc.reason
        raise SourceHTTPError(exc.code, str(detail), retry_after) from exc


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def gdelt(query: str = '("Minecraft" OR "Fortnite" OR "Grand Theft Auto")', limit: int = 10) -> list[dict[str, Any]]:
    # GDELT asks clients to leave at least five seconds between DOC requests.
    # Scout runs this connector only once per scheduled collection round.
    params = urllib.parse.urlencode({
        "query": query, "mode": "ArtList", "format": "json",
        "maxrecords": max(1, min(int(limit), 10)), "sort": "DateDesc",
        "timespan": "7d",
    })
    data = _get_json("https://api.gdeltproject.org/api/v2/doc/doc?" + params)
    items = []
    for row in data.get("articles", []):
        url = row.get("url", "")
        if not url:
            continue
        items.append({
            "source_id": "gdelt", "external_id": url, "category": "news",
            "title": row.get("title", ""), "url": url,
            "published_at": row.get("seendate"), "observed_at": _now(),
            "metrics": {}, "payload": {"domain": row.get("domain"), "language": row.get("language"), "source_country": row.get("sourcecountry")},
            "rights_status": "metadata_only", "training_eligible": False,
        })
    return items


def bluesky(query: str = "gaming", limit: int = 25) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode({"q": query, "limit": max(1, min(int(limit), 50)), "sort": "latest"})
    path = "/xrpc/app.bsky.feed.searchPosts?" + params
    data = None
    last_error = None
    # Both hosts are documented Bluesky public AppView hosts. Do not bypass
    # access controls or retry a denied request with altered endpoint casing.
    for host in ("https://public.api.bsky.app", "https://api.bsky.app"):
        try:
            data = _get_json(host + path)
            break
        except SourceHTTPError as exc:
            last_error = exc
            if exc.status != 403:
                raise
    if data is None:
        raise last_error or RuntimeError("Bluesky public search unavailable")
    items = []
    for row in data.get("posts", []):
        post = row.get("post", {})
        record = post.get("record", {})
        uri = post.get("uri", "")
        if not uri:
            continue
        author = post.get("author", {})
        items.append({
            "source_id": "bluesky", "external_id": uri, "category": "social",
            "title": (record.get("text") or "")[:500], "url": "",
            "published_at": record.get("createdAt"), "observed_at": _now(),
            "metrics": {"likes": post.get("likeCount", 0), "reposts": post.get("repostCount", 0), "replies": post.get("replyCount", 0)},
            "payload": {"author_handle": author.get("handle"), "post_uri": uri},
            "rights_status": "metadata_only_no_republication", "training_eligible": False,
        })
    return items


def github_repositories(query: str = 'shorts OR "video highlights" OR clipper', limit: int = 20) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode({"q": query, "sort": "updated", "order": "desc", "per_page": max(1, min(int(limit), 30))})
    data = _get_json("https://api.github.com/search/repositories?" + params, {"Accept": "application/vnd.github+json"})
    items = []
    for row in data.get("items", []):
        url = row.get("html_url", "")
        if not url:
            continue
        items.append({
            "source_id": "github", "external_id": str(row.get("id")), "category": "developer_tools",
            "title": row.get("full_name", ""), "url": url, "published_at": row.get("updated_at"),
            "observed_at": _now(), "metrics": {"stars": row.get("stargazers_count", 0), "forks": row.get("forks_count", 0)},
            "payload": {"description": row.get("description"), "language": row.get("language"), "license_spdx": (row.get("license") or {}).get("spdx_id")},
            "rights_status": "repository_license_must_be_reviewed", "training_eligible": False,
        })
    return items


def huggingface_datasets(query: str = "short video", limit: int = 20) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode({"search": query, "limit": max(1, min(int(limit), 30))})
    data = _get_json("https://huggingface.co/api/datasets?" + params)
    items = []
    for row in data if isinstance(data, list) else []:
        dataset_id = row.get("id")
        if not dataset_id:
            continue
        items.append({
            "source_id": "huggingface", "external_id": dataset_id, "category": "datasets",
            "title": dataset_id, "url": "https://huggingface.co/datasets/" + dataset_id,
            "observed_at": _now(), "metrics": {"downloads": row.get("downloads", 0), "likes": row.get("likes", 0)},
            "payload": {"tags": row.get("tags", [])},
            "rights_status": "license_and_provenance_review_required", "training_eligible": False,
        })
    return items


CONNECTORS = {
    "gdelt": lambda: gdelt(),
    "bluesky": lambda: bluesky(),
    "github": lambda: github_repositories(),
    "huggingface": lambda: huggingface_datasets(),
}
