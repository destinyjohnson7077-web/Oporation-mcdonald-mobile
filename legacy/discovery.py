import json
import re
import argparse
from datetime import datetime

from youtube_client import get_youtube_client

OUTPUT = "discovery_results.json"


def parse_duration(value):
    match = re.match(
        r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?",
        value
    )
    if not match:
        return 0

    hours, minutes, seconds = [
        int(x or 0) for x in match.groups()
    ]

    return hours * 3600 + minutes * 60 + seconds


def discover_videos(query, max_results=10, min_views=10000):
    youtube = get_youtube_client()

    print("Searching YouTube for:", query)

    search = youtube.search().list(
        part="snippet",
        q=query,
        type="video",
        order="viewCount",
        maxResults=max_results
    ).execute()

    video_ids = [
        item["id"]["videoId"]
        for item in search.get("items", [])
    ]

    if not video_ids:
        print("No videos found.")
        return []

    details = youtube.videos().list(
        part="snippet,statistics,contentDetails",
        id=",".join(video_ids)
    ).execute()

    results = []

    for video in details.get("items", []):
        stats = video.get("statistics", {})
        snippet = video.get("snippet", {})

        views = int(stats.get("viewCount", 0))
        likes = int(stats.get("likeCount", 0))
        comments = int(stats.get("commentCount", 0))

        if views < min_views:
            continue

        duration = parse_duration(
            video.get("contentDetails", {}).get("duration", "")
        )

        like_ratio = likes / views if views else 0
        comment_ratio = comments / views if views else 0

        engagement = (
            like_ratio * 0.7 +
            comment_ratio * 0.3
        )

        results.append({
            "video_id": video["id"],
            "title": snippet.get("title", ""),
            "channel": snippet.get("channelTitle", ""),
            "creator_id": snippet.get("channelId", ""),
            "url": "https://www.youtube.com/watch?v=" + video["id"],
            "views": views,
            "likes": likes,
            "comments": comments,
            "duration_seconds": duration,
            "like_view_ratio": round(like_ratio, 5),
            "comment_view_ratio": round(comment_ratio, 5),
            "engagement_score": round(engagement, 5),
            "discovered_at": datetime.now().isoformat()
        })

    results.sort(
        key=lambda item: (
            item["engagement_score"],
            item["views"]
        ),
        reverse=True
    )

    existing = []

    try:
        with open(OUTPUT, "r") as f:
            existing = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        pass

    saved_ids = {
        item["video_id"] for item in existing
    }

    for item in results:
        if item["video_id"] not in saved_ids:
            existing.append(item)
            saved_ids.add(item["video_id"])

    with open(OUTPUT, "w") as f:
        json.dump(existing, f, indent=2)

    print("\nDISCOVERY COMPLETE")
    print("Videos found:", len(results))
    print("Minimum views:", min_views)
    print("Saved to:", OUTPUT)

    for number, item in enumerate(results, 1):
        print(
            f"\n{number}. {item['title']}"
            f"\n   Views: {item['views']:,}"
            f"\n   Likes: {item['likes']:,}"
            f"\n   Duration: {item['duration_seconds']} seconds"
            f"\n   Engagement: {item['engagement_score']}"
            f"\n   Authorization: Not verified"
            f"\n   URL: {item['url']}"
        )

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument("query", nargs="?", default="gaming")
    parser.add_argument("--max-results", type=int, default=10)
    parser.add_argument("--min-views", type=int, default=10000)

    args = parser.parse_args()

    if not 1 <= args.max_results <= 50:
        parser.error("max-results must be between 1 and 50")

    if args.min_views < 0:
        parser.error("min-views cannot be negative")

    discover_videos(
        args.query,
        args.max_results,
        args.min_views
    )
