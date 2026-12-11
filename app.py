import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from flask import Flask, flash, redirect, render_template_string, request, send_from_directory, url_for

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
JOBS_DIR = BASE_DIR / "jobs"
POOL_FILE = BASE_DIR / "data" / "clip_pool.json"
for folder in (UPLOAD_DIR, OUTPUT_DIR, JOBS_DIR):
    folder.mkdir(exist_ok=True)

# Keep the YouTube API key in a local, ignored file or environment variable.
# Never commit or share the key. Rotate any key that was previously exposed.
KEY_FILE = BASE_DIR / "config" / "youtube_api_key"
YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY", "").strip()
if not YOUTUBE_API_KEY and KEY_FILE.is_file():
    YOUTUBE_API_KEY = KEY_FILE.read_text(encoding="utf-8").strip()

CLIENT_SECRET_FILE = BASE_DIR / "client_secret.json"
TOKEN_FILE = BASE_DIR / "token.json"
# Local-only development exception: OAuth callback is bound to localhost on this device.
# Do not expose this Flask server to the public internet with this setting enabled.
os.environ.setdefault("OAUTHLIB_INSECURE_TRANSPORT", "1")

REDIRECT_URI = "http://localhost:5000/oauth2callback"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/yt-analytics-monetary.readonly",
    "https://www.googleapis.com/auth/youtube.upload",
]

app = Flask(__name__)
from security.local_secrets import load_or_create_secret_key
app.secret_key = load_or_create_secret_key(
    BASE_DIR / "config" / "flask_secret_key", os.environ.get("FLASK_SECRET_KEY")
)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024 * 1024

JOBS_STATE_FILE = BASE_DIR / "data" / "production_jobs.json"
from intelligence.production_jobs import load_jobs, recover_jobs, upsert_job
jobs = recover_jobs(JOBS_STATE_FILE)
jobs_lock = threading.RLock()
production_worker_lock = threading.Lock()

def persist_job(job):
    saved = upsert_job(JOBS_STATE_FILE, dict(job))
    with jobs_lock:
        jobs[str(job["id"])] = saved
    return saved

scheduled_job_ids = set()

def launch_clip_job(job_id):
    with jobs_lock:
        job = jobs.get(str(job_id))
        if not job or job.get("status") != "queued" or str(job_id) in scheduled_job_ids:
            return False
        source = Path(job.get("source_path", "")).resolve()
        if source.parent != UPLOAD_DIR.resolve() or not source.is_file():
            job["status"] = "error"
            job["error"] = "The original uploaded source is missing or its path is invalid."
            job["finished_at"] = datetime.now().isoformat()
            snapshot = dict(job)
        else:
            scheduled_job_ids.add(str(job_id))
            snapshot = dict(job)
    if snapshot.get("status") == "error":
        persist_job(snapshot)
        return False

    def worker():
        try:
            run_clip_job(
                str(job_id), source, snapshot.get("clip_seconds", 30),
                snapshot.get("clip_count", 5), snapshot.get("permission_record_id", ""),
            )
        finally:
            with jobs_lock:
                scheduled_job_ids.discard(str(job_id))

    threading.Thread(target=worker, daemon=True).start()
    return True
ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
pool_lock = threading.Lock()


def load_clip_pool():
    try:
        data = json.loads(POOL_FILE.read_text(encoding="utf-8"))
        return {
            "videos": data.get("videos", []),
            "blocked_creators": data.get("blocked_creators", []),
        }
    except (OSError, ValueError, TypeError):
        return {"videos": [], "blocked_creators": []}


def save_clip_pool(pool):
    POOL_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp_file = POOL_FILE.with_suffix(".tmp")
    temp_file.write_text(json.dumps(pool, indent=2, ensure_ascii=False), encoding="utf-8")
    temp_file.replace(POOL_FILE)


def safe_name(value):
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", value)
    return value[:100] or "video"


def get_youtube_client():
    if not TOKEN_FILE.exists():
        return None
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
        if creds and creds.expired and creds.refresh_token:
            from google.auth.transport.requests import Request
            creds.refresh(Request())
            TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        if not creds or not creds.valid:
            return None
        return build("youtube", "v3", credentials=creds, cache_discovery=False)
    except Exception:
        return None


def parse_youtube_duration(duration_text):
    """Convert a YouTube ISO-8601 duration (for example PT1H2M3S) to seconds."""
    match = re.fullmatch(
        r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?",
        str(duration_text or ""),
    )
    if not match:
        return 0
    hours, minutes, seconds = (int(value or 0) for value in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def search_youtube(query, max_results=10):
    if not YOUTUBE_API_KEY:
        return [], "Add your YouTube Data API v3 key in the dashboard to enable public search."
    try:
        from googleapiclient.discovery import build
        yt = build("youtube", "v3", developerKey=YOUTUBE_API_KEY, cache_discovery=False)
        response = yt.search().list(
            part="snippet", q=query, type="video", maxResults=max(1, min(int(max_results), 25)),
            order="viewCount"
        ).execute()
        search_items = response.get("items", [])
        ids = [item.get("id", {}).get("videoId") for item in search_items]
        ids = [video_id for video_id in ids if video_id]
        details_response = yt.videos().list(
            part="statistics,contentDetails,snippet", id=",".join(ids)
        ).execute() if ids else {"items": []}
        details = {item.get("id"): item for item in details_response.get("items", [])}
        videos = []
        for item in search_items:
            snippet = item.get("snippet", {})
            video_id = item.get("id", {}).get("videoId")
            if not video_id:
                continue
            detail = details.get(video_id, {})
            stats = detail.get("statistics", {})
            content = detail.get("contentDetails", {})
            duration_text = content.get("duration", "PT0S")
            duration = parse_youtube_duration(duration_text)
            views = int(stats.get("viewCount", 0) or 0)
            likes = int(stats.get("likeCount", 0) or 0)
            comments = int(stats.get("commentCount", 0) or 0)
            engagement = (likes + comments) / max(views, 1)
            # Transparent discovery score, not a trained prediction model.
            view_score = min(views / 100000, 1.0) * 35
            engagement_score = min(engagement / 0.05, 1.0) * 40
            short_score = 15 if 1 <= duration <= 180 else 0
            duration_score = 10 if 15 <= duration <= 90 else (5 if 1 <= duration <= 180 else 0)
            score = round(view_score + engagement_score + short_score + duration_score, 1)
            videos.append({
                "id": video_id,
                "title": snippet.get("title", "Untitled"),
                "channel": snippet.get("channelTitle", ""),
                "thumbnail": snippet.get("thumbnails", {}).get("medium", {}).get("url", ""),
                "url": "https://www.youtube.com/watch?v=" + video_id,
                "views": views, "likes": likes, "comments": comments,
                "duration": duration, "engagement": round(engagement * 100, 2),
                "score": score, "format_hint": "Short-form candidate" if 1 <= duration <= 180 else "Long-form",
            })
        videos.sort(key=lambda video: video["score"], reverse=True)
        return videos, None
    except Exception as exc:
        details = getattr(exc, "content", b"")
        try:
            payload = json.loads(details.decode("utf-8") if isinstance(details, bytes) else details)
            error = payload.get("error", {})
            reason = (error.get("errors") or [{}])[0].get("reason", "")
            message = error.get("message", str(exc))
            if reason in ("keyInvalid", "API_KEY_INVALID"):
                return [], "Google rejected this API key. Check that the key was copied correctly."
            if reason in ("accessNotConfigured", "SERVICE_DISABLED"):
                return [], "YouTube Data API v3 is not enabled for the Google Cloud project used by this key."
            if reason in ("quotaExceeded", "dailyLimitExceeded"):
                return [], "This Google Cloud project's YouTube API quota has been exhausted."
            if reason in ("ipRefererBlocked", "refererNotAllowed"):
                return [], "The API key's application restrictions are blocking this local Termux request. Set application restrictions to None and keep the YouTube Data API v3 API restriction enabled."
            return [], "YouTube API error (" + str(getattr(exc, "status_code", "")) + "): " + message
        except Exception:
            return [], "YouTube API error: " + str(exc)


def video_duration_seconds(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True
    )
    return float(result.stdout.strip())


def run_clip_job(job_id, source_path, clip_seconds, clip_count, permission_record_id):
    def update(**values):
        with jobs_lock:
            jobs[job_id].update(values)
            snapshot = dict(jobs[job_id])
        persist_job(snapshot)

    production_worker_lock.acquire()
    update(status="processing", started_at=datetime.now().isoformat())
    try:
        from intelligence.clip_production import produce_clips
        from intelligence.clip_review_queue import add_candidate
        def progress(percent, clip_names):
            update(progress=percent, clips=clip_names[:])
        results = produce_clips(
            source_path, OUTPUT_DIR,
            clip_seconds=max(10, min(int(clip_seconds), 180)),
            clip_count=max(1, min(int(clip_count), 10)),
            progress_callback=progress,
            filename_prefix=job_id,
        )
        submitted = []
        for result in results:
            ok, message = add_candidate(
                CLIP_REVIEW_QUEUE_FILE, OUTPUT_DIR, result["filename"],
                permission_record_id, True,
            )
            if ok:
                submitted.append(result["filename"])
            else:
                update(review_queue_warnings=[message])
        update(
            status="complete", progress=100,
            clips=[item["filename"] for item in results],
            review_submitted=submitted,
            clip_results=results,
            finished_at=datetime.now().isoformat(),
        )
    except Exception as exc:
        update(status="error", error=str(exc), finished_at=datetime.now().isoformat())
    finally:
        production_worker_lock.release()


PAGE = """
<!doctype html>
<html lang="en"><head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#111018">
<title>Operation McDonald Mobile</title>
<style>
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;background:#111018;color:#f4f0f8;font:15px system-ui}
header{padding:24px 18px;background:linear-gradient(135deg,#211b2b,#121019);border-bottom:1px solid #393044}
h1{font-size:23px;margin:0 0 5px}header p,.muted{color:#b9afc5;margin:0}
main{max-width:760px;margin:auto;padding:16px}.card{background:#1c1924;border:1px solid #393044;border-radius:16px;padding:16px;margin:0 0 14px}
h2{font-size:17px;margin:0 0 12px}.row{display:flex;gap:9px;flex-wrap:wrap}input,button{font:inherit;border-radius:10px;padding:12px;border:1px solid #51465e}
input{background:#100e16;color:white;width:100%;margin:5px 0 10px}button,.button{background:#b78ad8;color:#170f20;border:0;font-weight:700;cursor:pointer;text-decoration:none;display:inline-block;padding:11px 14px;border-radius:10px}
.secondary{background:#393044;color:#fff}.video{display:flex;gap:12px;padding:10px 0;border-bottom:1px solid #393044}.video img{width:112px;object-fit:cover;border-radius:8px}.video a{color:#e0c5f6}
small{color:#b9afc5}.bar{height:7px;background:#393044;border-radius:10px;overflow:hidden;margin-top:8px}.bar span{display:block;height:100%;background:#b78ad8}
</style></head><body>
<header><h1>Operation McDonald</h1><p>Mobile creator research & authorized clip production</p></header>
<main><p style="margin:0 0 12px"><a class="button secondary" href="/scout-status">Open Scout Video Status</a> <a class="button secondary" href="/scout-intelligence">Open Scout Intelligence</a></p>
<p style="margin:0 0 12px"><a class="button secondary" href="/scout-sources">Open External Scout Sources</a></p>
<p style="margin:0 0 12px"><a class="button" href="/shorts-queue">Open 1M+ Shorts Approval Queue</a></p>
<p style="margin:0 0 12px"><a class="button secondary" href="/shorts-monitor">Shorts monitor controls</a></p>
<p style="margin:0 0 12px"><a class="button secondary" href="/upload-queue">Viral Voltage upload queue</a></p>
<p style="margin:0 0 12px"><a class="button" href="/clip-review">Viral Voltage clip approval studio</a></p>
{% with messages = get_flashed_messages() %}{% for message in messages %}<div class="card">{{message}}</div>{% endfor %}{% endwith %}
<section class="card"><h2>YouTube API key</h2>
<p class="muted">{% if api_key_configured %}A key is saved locally on this device. The key itself is never displayed.{% else %}No API key is configured on this device yet. Add the existing key from Google Cloud here.{% endif %}</p>
<form method="post" action="{{url_for('save_api_key')}}">
<input type="password" name="api_key" placeholder="Paste existing YouTube Data API v3 key" autocomplete="off" required>
<button>Verify and save API key</button></form>
<small>The key is verified before saving and stored in the ignored config/youtube_api_key file, never in GitHub.</small>
</section>
<section class="card"><h2>YouTube account</h2>
<p class="muted">{% if connected %}Your Google YouTube account is connected. The app requests read access, Analytics access, and upload permission; uploads still require a separate local queue item with rights confirmation.{% else %}Connect your YouTube account for channel access, Analytics, and the separate manually approved upload workflow.{% endif %}</p>
<div style="margin-top:12px"><a class="button" href="{{url_for('connect_youtube')}}"> {{'Reconnect account / approve analytics' if connected else 'Connect YouTube'}} </a>
{% if connected %} <a class="button secondary" href="{{url_for('analytics_dashboard')}}">Open Channel Intelligence</a> <a class="button secondary" href="{{url_for('disconnect_youtube')}}">Disconnect</a>{% endif %}</div>
<small>The app can upload only local media through the separate uploader after explicit approval and rights confirmation. It does not edit or delete existing channel videos.</small>
</section>
<section class="card"><h2>Find videos</h2><form method="post" action="{{url_for('search')}}">
<input name="query" placeholder="Search YouTube topics or creators" required value="{{query}}">
<button>Search YouTube</button></form>
{% if search_error %}<p class="muted">{{search_error}}</p>{% endif %}
{% for video in videos %}<div class="video">{% if video.thumbnail %}<img src="{{video.thumbnail}}" alt="">{% endif %}<div style="flex:1"><a href="{{video.url}}" target="_blank" rel="noopener">{{video.title}}</a><br><small>{{video.channel}} · {{video.format_hint}} · {{video.duration}}s</small>
<p><small>Discovery score: {{video.score}}/100 · {{video.views}} views · {{video.engagement}}% likes + comments per view</small></p>
<div class="row" style="margin:6px 0"><form method="post" action="{{url_for('rate_video')}}"><input type="hidden" name="video_id" value="{{video.id}}"><input type="hidden" name="rating" value="good"><button class="secondary">👍 Good pick</button></form><form method="post" action="{{url_for('rate_video')}}"><input type="hidden" name="video_id" value="{{video.id}}"><input type="hidden" name="rating" value="bad"><button class="secondary">👎 Poor pick</button></form></div>
{% if video.id in pool_ids %}<p><small>Already in Clip Pool</small></p>{% elif video.channel in blocked_creators %}<p><small>Creator is blocked</small></p>{% else %}<form method="post" action="{{url_for('add_to_pool')}}"><input type="hidden" name="video_id" value="{{video.id}}"><input type="hidden" name="title" value="{{video.title}}"><input type="hidden" name="channel" value="{{video.channel}}"><input type="hidden" name="thumbnail" value="{{video.thumbnail}}"><input type="hidden" name="url" value="{{video.url}}"><button class="secondary">+ Add to Clip Pool</button></form>{% endif %}</div></div>{% endfor %}
</section>
<section class="card"><h2>Clip Pool · {{pool|length}} videos</h2>
<p class="muted">Saved locally on this device. New discoveries need permission verification before they can be treated as authorized footage.</p>
{% if pool %}{% for item in pool %}<div class="video">{% if item.thumbnail %}<img src="{{item.thumbnail}}" alt="">{% endif %}<div style="flex:1"><b>{{item.title}}</b><br><small>{{item.channel}} · {{item.status|replace('_',' ')|title}}</small><p><a href="{{item.url}}" target="_blank" rel="noopener">Open on YouTube</a></p>
{% if item.status == 'permission_required' %}<form method="post" action="{{url_for('authorize_pool_item')}}"><input type="hidden" name="video_id" value="{{item.id}}"><label style="display:flex;gap:8px;align-items:center"><input type="checkbox" name="permission_confirmed" value="yes" required style="width:auto;margin:8px 0"> I have permission from this creator/rightsholder to edit this video.</label><button>Confirm permission</button></form>{% else %}<small>Authorized source file still needs to be supplied in Create vertical clips below.</small>{% endif %}
<form method="post" action="{{url_for('remove_pool_item')}}" style="margin-top:8px"><input type="hidden" name="video_id" value="{{item.id}}"><button class="secondary">Remove video</button></form>
<form method="post" action="{{url_for('block_pool_creator')}}" style="margin-top:8px"><input type="hidden" name="channel" value="{{item.channel}}"><button class="secondary">Flag & remove creator</button></form>
</div></div>{% endfor %}{% else %}<p class="muted">Your Clip Pool is empty. Search for videos above and tap + Add to Clip Pool.</p>{% endif %}
{% if blocked_creators %}<p class="muted">Blocked creators: {{blocked_creators|join(', ')}}</p>{% endif %}
</section>
<section class="card"><h2>Create vertical clips</h2>
<p class="muted">Upload a video you own or are authorized to edit. Search results are not downloadable media.</p>
<form method="post" action="{{url_for('upload')}}" enctype="multipart/form-data">
<input type="file" name="video" accept="video/*" required>
<label>Clip length (seconds)</label><input type="number" name="clip_seconds" value="30" min="10" max="180">
<label>Number of clips (maximum 10)</label><input type="number" name="clip_count" value="5" min="1" max="10">
<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" name="authorized" value="yes" required style="width:auto;margin:8px 0"> I own this video or have permission to edit it.</label>
<button>Upload and create clips</button></form>
</section>
<section class="card"><h2>Processing jobs</h2>
<form method="post" action="/production-jobs/start-queued"><button class="secondary">Start saved queued jobs</button></form>
<p class="muted">Jobs are saved locally. If the app restarts during rendering, the job is marked Needs review and is not automatically rerun.</p>
{% if jobs %}{% for job in jobs %}<div style="padding:10px 0;border-bottom:1px solid #393044"><b>{{job.filename}}</b><p class="muted">{{job.status}}{% if job.error %} — {{job.error}}{% endif %}</p><div class="bar"><span style="width:{{job.progress}}%"></span></div>
{% for clip in job.clips %}<p><a href="{{url_for('download_clip',filename=clip)}}">Download {{clip}}</a></p>{% endfor %}</div>{% endfor %}{% else %}<p class="muted">No processing jobs yet.</p>{% endif %}
</section>
<p class="muted" style="text-align:center;padding:8px">Mobile Edition · Local processing on your device</p>
</main></body></html>
"""


@app.route("/settings/api-key", methods=["POST"])
def save_api_key():
    global YOUTUBE_API_KEY
    candidate = request.form.get("api_key", "").strip()
    if not candidate:
        flash("Paste your YouTube API key first.")
        return redirect(url_for("index"))
    try:
        from googleapiclient.discovery import build
        yt = build("youtube", "v3", developerKey=candidate, cache_discovery=False)
        yt.videos().list(part="id", id="dQw4w9WgXcQ").execute()
        KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        KEY_FILE.write_text(candidate, encoding="utf-8")
        YOUTUBE_API_KEY = candidate
        flash("YouTube API key verified and saved on this device. It is not stored in GitHub.")
    except Exception as exc:
        details = getattr(exc, "content", b"")
        try:
            payload = json.loads(details.decode("utf-8") if isinstance(details, bytes) else details)
            error = payload.get("error", {})
            reason = (error.get("errors") or [{}])[0].get("reason", "")
            if reason in ("keyInvalid", "API_KEY_INVALID"):
                message = "Google rejected that key. Copy the API key again from Google Cloud."
            elif reason in ("accessNotConfigured", "SERVICE_DISABLED"):
                message = "Enable YouTube Data API v3 in the Google Cloud project that owns this key."
            elif reason in ("ipRefererBlocked", "refererNotAllowed"):
                message = "The key's application restriction is blocking Termux. Set Application restrictions to None; keep API restrictions limited to YouTube Data API v3."
            elif reason in ("quotaExceeded", "dailyLimitExceeded"):
                message = "The YouTube API quota for this Google Cloud project is exhausted."
            else:
                message = error.get("message", str(exc))
        except Exception:
            message = str(exc)
        flash("API key was not saved: " + message)
    return redirect(url_for("index"))


@app.route("/feedback/rate", methods=["POST"])
def rate_video():
    video_id = request.form.get("video_id", "").strip()
    rating = request.form.get("rating", "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,20}", video_id) or rating not in ("good", "bad"):
        flash("Invalid video feedback.")
        return redirect(url_for("index"))
    feedback_file = BASE_DIR / "data" / "ai_feedback.json"
    with pool_lock:
        try:
            entries = json.loads(feedback_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            entries = []
        entries.append({"video_id": video_id, "rating": rating, "rated_at": datetime.now().isoformat()})
        feedback_file.parent.mkdir(parents=True, exist_ok=True)
        feedback_file.write_text(json.dumps(entries[-5000:], indent=2), encoding="utf-8")
    flash("Feedback saved locally. It will help calibrate future recommendations.")
    return redirect(url_for("index"))


@app.route("/pool/add", methods=["POST"])
def add_to_pool():
    video_id = request.form.get("video_id", "").strip()
    title = request.form.get("title", "").strip()
    channel = request.form.get("channel", "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,20}", video_id) or not title or not channel:
        flash("Could not add that video: its YouTube details were incomplete.")
        return redirect(url_for("index"))
    with pool_lock:
        pool = load_clip_pool()
        if channel in pool["blocked_creators"]:
            flash("This creator is blocked and cannot be added to the Clip Pool.")
        elif any(item.get("id") == video_id for item in pool["videos"]):
            flash("That video is already in your Clip Pool.")
        else:
            pool["videos"].append({
                "id": video_id, "title": title[:300], "channel": channel[:200],
                "thumbnail": request.form.get("thumbnail", "").strip(),
                "url": "https://www.youtube.com/watch?v=" + video_id,
                "status": "permission_required",
                "added_at": datetime.now().isoformat(),
            })
            save_clip_pool(pool)
            flash("Added to Clip Pool. Verify editing permission before using the footage.")
    return redirect(url_for("index"))


@app.route("/pool/authorize", methods=["POST"])
def authorize_pool_item():
    video_id = request.form.get("video_id", "").strip()
    if request.form.get("permission_confirmed") != "yes":
        flash("Permission confirmation is required.")
        return redirect(url_for("index"))
    with pool_lock:
        pool = load_clip_pool()
        item = next((v for v in pool["videos"] if v.get("id") == video_id), None)
        if not item:
            flash("That video is no longer in your Clip Pool.")
        elif item.get("channel") in pool["blocked_creators"]:
            flash("This creator is blocked; the video cannot be authorized.")
        else:
            item["status"] = "authorized_source_needed"
            item["permission_confirmed_at"] = datetime.now().isoformat()
            save_clip_pool(pool)
            flash("Permission marked as confirmed. Supply your authorized source file below to create clips.")
    return redirect(url_for("index"))


@app.route("/pool/remove", methods=["POST"])
def remove_pool_item():
    video_id = request.form.get("video_id", "").strip()
    with pool_lock:
        pool = load_clip_pool()
        before = len(pool["videos"])
        pool["videos"] = [v for v in pool["videos"] if v.get("id") != video_id]
        save_clip_pool(pool)
    flash("Video removed from Clip Pool." if len(pool["videos"]) < before else "Video was not found in Clip Pool.")
    return redirect(url_for("index"))


@app.route("/pool/block-creator", methods=["POST"])
def block_pool_creator():
    channel = request.form.get("channel", "").strip()
    if not channel:
        flash("Creator name was missing.")
        return redirect(url_for("index"))
    with pool_lock:
        pool = load_clip_pool()
        pool["blocked_creators"] = sorted(set(pool["blocked_creators"] + [channel]))
        pool["videos"] = [v for v in pool["videos"] if v.get("channel") != channel]
        save_clip_pool(pool)
    flash("Creator flagged and removed. Their videos are blocked from being added again.")
    return redirect(url_for("index"))


@app.route("/")
def index():
    connected = get_youtube_client() is not None
    with jobs_lock:
        job_list = [dict(v) for v in jobs.values()]
    job_list.reverse()
    pool_data = load_clip_pool()
    return render_template_string(PAGE, connected=connected, jobs=job_list,
                                  videos=[], query="", search_error=None,
                                  api_key_configured=bool(YOUTUBE_API_KEY),
                                  pool=pool_data["videos"],
                                  pool_ids=[v.get("id") for v in pool_data["videos"]],
                                  blocked_creators=pool_data["blocked_creators"])


@app.route("/search", methods=["POST"])
def search():
    query = request.form.get("query", "").strip()
    videos, error = search_youtube(query) if query else ([], "Enter a search term.")
    connected = get_youtube_client() is not None
    with jobs_lock:
        job_list = list(jobs.values())
    pool_data = load_clip_pool()
    return render_template_string(PAGE, connected=connected, jobs=job_list,
                                  videos=videos, query=query, search_error=error,
                                  api_key_configured=bool(YOUTUBE_API_KEY),
                                  pool=pool_data["videos"],
                                  pool_ids=[v.get("id") for v in pool_data["videos"]],
                                  blocked_creators=pool_data["blocked_creators"])


@app.route("/connect")
def connect_youtube():
    if not CLIENT_SECRET_FILE.exists():
        flash("Add your Google OAuth client_secret.json file to the project folder first.")
        return redirect(url_for("index"))
    try:
        from google_auth_oauthlib.flow import Flow
        flow = Flow.from_client_secrets_file(
            str(CLIENT_SECRET_FILE), scopes=SCOPES, redirect_uri=REDIRECT_URI,
            autogenerate_code_verifier=True
        )
        authorization_url, state = flow.authorization_url(
            access_type="offline", include_granted_scopes="true", prompt="consent")
        (BASE_DIR / "oauth_state.txt").write_text(state, encoding="utf-8")
        if not flow.code_verifier:
            raise RuntimeError("OAuth PKCE code verifier was not generated.")
        (BASE_DIR / "oauth_code_verifier.txt").write_text(
            flow.code_verifier, encoding="utf-8"
        )
        return redirect(authorization_url)
    except Exception as exc:
        flash("Could not start Google sign-in: " + str(exc))
        return redirect(url_for("index"))


@app.route("/oauth2callback")
def oauth_callback():
    try:
        from google_auth_oauthlib.flow import Flow
        saved_state = (BASE_DIR / "oauth_state.txt").read_text(encoding="utf-8")
        verifier_file = BASE_DIR / "oauth_code_verifier.txt"
        if not verifier_file.exists():
            raise RuntimeError("The OAuth code verifier is missing. Start sign-in again from the dashboard.")
        saved_verifier = verifier_file.read_text(encoding="utf-8").strip()
        flow = Flow.from_client_secrets_file(
            str(CLIENT_SECRET_FILE), scopes=SCOPES, state=saved_state,
            redirect_uri=REDIRECT_URI, autogenerate_code_verifier=True
        )
        flow.code_verifier = saved_verifier
        flow.fetch_token(authorization_response=request.url, code_verifier=saved_verifier)
        TOKEN_FILE.write_text(flow.credentials.to_json(), encoding="utf-8")
        (BASE_DIR / "oauth_state.txt").unlink(missing_ok=True)
        verifier_file.unlink(missing_ok=True)
        flash("YouTube account connected.")
    except Exception as exc:
        flash("Google sign-in failed: " + str(exc))
    return redirect(url_for("index"))


@app.route("/analytics")
def analytics_dashboard():
    client = get_youtube_client()
    if client is None:
        flash("Connect your YouTube account first.")
        return redirect(url_for("index"))
    from datetime import date, timedelta
    end_date = date.today() - timedelta(days=2)
    start_date = end_date - timedelta(days=27)
    report = []
    headers = []
    error = None
    warning = None
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
        yt_analytics = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)
        query_args = {
            "ids": "channel==MINE",
            "startDate": start_date.isoformat(),
            "endDate": end_date.isoformat(),
            "dimensions": "video",
            "metrics": "views,engagedViews,averageViewDuration,averageViewPercentage,estimatedMinutesWatched,likes,comments,shares,subscribersGained,estimatedRevenue",
            "sort": "-subscribersGained",
            "maxResults": 50,
        }
        try:
            response = yt_analytics.reports().query(**query_args).execute()
        except Exception as monetary_exc:
            # Revenue metrics require both the monetary OAuth scope and YPP eligibility.
            # Keep the useful audience report available if revenue access is unavailable.
            query_args["metrics"] = query_args["metrics"].replace(",estimatedRevenue", "")
            response = yt_analytics.reports().query(**query_args).execute()
            warning = "Revenue data unavailable for this account or permission; showing audience metrics instead."
        headers = [item.get("name", "") for item in response.get("columnHeaders", [])]
        report = response.get("rows", [])
        # Rank the channel's own videos by subscriber acquisition, not raw views.
        if "subscribersGained" in headers:
            sub_index = headers.index("subscribersGained")
            views_index = headers.index("views") if "views" in headers else None
            report.sort(key=lambda row: float(row[sub_index] or 0), reverse=True)
        else:
            sub_index, views_index = None, None
        total_subscribers = sum(float(row[sub_index] or 0) for row in report) if sub_index is not None else 0
        total_views = sum(float(row[views_index] or 0) for row in report) if views_index is not None else 0
        subscriber_conversion = (total_subscribers / total_views * 100) if total_views else 0
        top_subscriber_video = report[0] if report and sub_index is not None else None
    except Exception as exc:
        details = getattr(exc, "content", b"")
        try:
            payload = json.loads(details.decode("utf-8") if isinstance(details, bytes) else details)
            error = payload.get("error", {}).get("message", str(exc))
        except Exception:
            error = str(exc)
    page = """
    <!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="theme-color" content="#111018"><title>Channel Intelligence</title>
    <style>:root{color-scheme:dark}body{margin:0;background:#111018;color:#f4f0f8;font:14px system-ui}
    main{max-width:900px;margin:auto;padding:18px}.card{background:#1c1924;border:1px solid #393044;border-radius:14px;padding:16px;margin-bottom:14px}
    h1{font-size:22px}p,small{color:#b9afc5}a{color:#e0c5f6}.tablewrap{overflow-x:auto}table{border-collapse:collapse;width:100%;white-space:nowrap}
    th,td{text-align:right;padding:9px;border-bottom:1px solid #393044}th:first-child,td:first-child{text-align:left;max-width:220px;overflow:hidden;text-overflow:ellipsis}
    </style></head><body><main><p><a href="/">← Dashboard</a></p><h1>Channel Intelligence</h1>
    <section class="card"><b>Subscriber Growth · Last 28 reporting days</b><p>Ranked by subscribers gained per video, not just views. Recent days may be delayed by YouTube.</p>
    {% if error %}<p><b>Analytics could not load:</b> {{error}}</p><p>If Google says insufficient permissions, reconnect YouTube to approve Analytics access.</p>
    {% else %}{% if warning %}<p>{{warning}}</p>{% endif %}
    <div style="display:flex;gap:12px;flex-wrap:wrap;margin:14px 0"><div style="background:#100e16;border:1px solid #393044;border-radius:10px;padding:12px;flex:1;min-width:130px"><small>Subscribers gained</small><h2>{{"%.0f"|format(total_subscribers)}}</h2></div><div style="background:#100e16;border:1px solid #393044;border-radius:10px;padding:12px;flex:1;min-width:130px"><small>Views in report</small><h2>{{"%.0f"|format(total_views)}}</h2></div><div style="background:#100e16;border:1px solid #393044;border-radius:10px;padding:12px;flex:1;min-width:130px"><small>Subscriber conversion</small><h2>{{"%.2f"|format(subscriber_conversion)}}%</h2></div></div>
    {% if report %}<div class="tablewrap"><table><thead><tr>{% for h in headers %}<th>{{h}}</th>{% endfor %}</tr></thead><tbody>
    {% for row in report %}<tr>{% for value in row %}<td>{{"%.2f"|format(value) if value is number else value}}</td>{% endfor %}</tr>{% endfor %}
    </tbody></table></div><p>Revenue is estimated reporting data, not a guaranteed payout.</p>
    {% else %}<p>No video-level analytics rows were returned for this period yet.</p>{% endif %}{% endif %}</section>
    <section class="card"><b>Save first-party outcomes for Scout</b><p>Use this button to explicitly save the latest 28-day, read-only analytics for your own channel. Data is stored only on this device in an ignored local file, separate from public competitor snapshots.</p><form method="post" action="/analytics/sync"><button type="submit">Sync my channel analytics locally</button></form></section><section class="card"><b>How Scout will use this</b><p>These results are the first feedback source for comparing published-video outcomes with Scout's predictions. They are channel analytics, not public competitor data or a trained AI model.</p></section>
    </main></body></html>
    """
    return render_template_string(page, headers=headers, report=report, error=error, warning=warning, total_subscribers=total_subscribers if "total_subscribers" in locals() else 0, total_views=total_views if "total_views" in locals() else 0, subscriber_conversion=subscriber_conversion if "subscriber_conversion" in locals() else 0, top_subscriber_video=top_subscriber_video if "top_subscriber_video" in locals() else None)


@app.route("/analytics/sync", methods=["POST"])
def sync_channel_analytics():
    """Explicitly sync read-only analytics for the authenticated user's channel."""
    if get_youtube_client() is None:
        flash("Connect your YouTube account first.")
        return redirect(url_for("index"))
    from datetime import date, timedelta
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from intelligence.channel_analytics import (
        normalize_analytics_rows, upsert_analytics_records, fetch_all_analytics_pages,
    )

    end_date = date.today() - timedelta(days=2)
    start_date = end_date - timedelta(days=27)
    try:
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
        analytics = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)
        metrics = "views,engagedViews,averageViewDuration,averageViewPercentage,estimatedMinutesWatched,likes,comments,shares,subscribersGained,estimatedRevenue"
        base_args = {"ids": "channel==MINE", "startDate": start_date.isoformat(),
                     "endDate": end_date.isoformat(), "dimensions": "video",
                     "metrics": metrics, "sort": "-views"}

        def query_page(start_index, page_size):
            args = dict(base_args, startIndex=start_index, maxResults=page_size)
            return analytics.reports().query(**args).execute()

        try:
            response = fetch_all_analytics_pages(query_page, page_size=200)
        except Exception:
            # If revenue access is unavailable, retry all pages with audience metrics.
            base_args["metrics"] = metrics.replace(",estimatedRevenue", "")
            response = fetch_all_analytics_pages(query_page, page_size=200)
        headers = [column.get("name", "") for column in response.get("columnHeaders", [])]
        records = normalize_analytics_rows(headers, response.get("rows", []),
            start_date=start_date.isoformat(), end_date=end_date.isoformat())
        path = BASE_DIR / "data" / "channel_video_analytics.jsonl"
        total = upsert_analytics_records(path, records)
        flash(f"Synced {len(records)} of your channel analytics rows. {total} unique video/reporting-window records are saved locally.")
    except Exception as exc:
        flash("Analytics sync failed: " + str(exc))
    return redirect(url_for("analytics_dashboard"))


@app.route("/disconnect")
def disconnect_youtube():
    TOKEN_FILE.unlink(missing_ok=True)
    flash("Local YouTube token removed.")
    return redirect(url_for("index"))


@app.route("/upload", methods=["POST"])
def upload():
    if request.form.get("authorized") != "yes":
        flash("Confirm that you own or are authorized to edit this video.")
        return redirect(url_for("index"))
    video = request.files.get("video")
    if not video or not video.filename:
        flash("Choose a video file.")
        return redirect(url_for("index"))
    extension = Path(video.filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        flash("Unsupported video format. Use MP4, MOV, MKV, WEBM, or M4V.")
        return redirect(url_for("index"))
    job_id = uuid.uuid4().hex[:10]
    source = UPLOAD_DIR / f"{job_id}_{safe_name(video.filename)}"
    video.save(source)
    permission_record_id = "user-upload-confirmation-" + job_id
    job = {"id": job_id, "filename": video.filename, "source_path": str(source),
           "clip_seconds": request.form.get("clip_seconds", "30"),
           "clip_count": request.form.get("clip_count", "5"),
           "permission_record_id": permission_record_id, "rights_confirmed": True,
           "status": "queued", "progress": 0, "clips": [],
           "created_at": datetime.now().isoformat()}
    persist_job(job)
    launch_clip_job(job_id)
    flash("Video uploaded. Ranked highlight analysis and rendering started; completed clips will enter Clip Approval Studio.")
    return redirect(url_for("index"))


@app.route("/production-jobs/start-queued", methods=["POST"])
def start_queued_production_jobs():
    with jobs_lock:
        queued_ids = [job_id for job_id, job in jobs.items()
                      if job.get("status") == "queued"]
    started = sum(1 for job_id in queued_ids if launch_clip_job(job_id))
    flash(f"Started {started} queued production job(s). Jobs run one at a time; interrupted jobs require review.")
    return redirect(url_for("index"))


@app.route("/outputs/<path:filename>")
def download_clip(filename):
    return send_from_directory(OUTPUT_DIR, filename, as_attachment=True)


@app.route("/scout-intelligence")
def scout_intelligence():
    """Display Scout Brain's explainable public-metadata ranking report."""
    report_file = BASE_DIR / "data" / "scout_intelligence.json"
    report = {}
    try:
        report = json.loads(report_file.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        pass
    topics = report.get("topic_summaries", [])
    candidates = report.get("top_candidates", [])
    from intelligence.channel_analytics import read_analytics_records, join_first_party_outcomes, summarize_score_outcomes
    analytics_path = BASE_DIR / "data" / "channel_video_analytics.jsonl"
    own_outcomes = join_first_party_outcomes(candidates, read_analytics_records(analytics_path))
    score_calibration = summarize_score_outcomes(own_outcomes)
    page = """
    <!doctype html><html lang="en"><head>
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="refresh" content="60">
    <meta name="theme-color" content="#111018"><title>Scout Intelligence</title>
    <style>
    :root{color-scheme:dark}body{margin:0;background:#111018;color:#f4f0f8;font:14px system-ui}
    main{max-width:1100px;margin:auto;padding:18px}.card{background:#1c1924;border:1px solid #393044;border-radius:14px;padding:16px;margin:12px 0}
    h1{font-size:22px}p,small,.muted{color:#b9afc5}a{color:#e0c5f6}
    .tablewrap{overflow-x:auto}table{border-collapse:collapse;width:100%;min-width:650px}
    th,td{text-align:right;padding:9px;border-bottom:1px solid #393044}th:first-child,td:first-child{text-align:left}
    .pill{display:inline-block;padding:3px 8px;border-radius:20px;background:#342b40}
    </style></head><body><main>
    <p><a href="/">← Dashboard</a> · <a href="/scout-status">Video status</a></p>
    <h1>Scout Brain · Intelligence report</h1>
    <section class="card">
      {% if report %}
      <b>Report updated:</b> {{report.get('generated_at','Unknown')}}<br>
      <b>Valid snapshots:</b> {{report.get('valid_snapshot_records',0)}} ·
      <b>Tracked pairs:</b> {{report.get('unique_video_topic_pairs',0)}} ·
      <b>Malformed skipped:</b> {{report.get('malformed_records_skipped',0)}}
      <p>This is an explainable metadata heuristic, not a trained model or a prediction of virality. It ranks public discovery metrics only.</p>
      {% else %}
      <b>No Scout Brain report yet.</b>
      <p class="muted">Start or resume train_scout.py. A report is generated after each completed collection round.</p>
      {% endif %}
    </section>
    <section class="card"><h2>Topic comparison</h2>
      {% if topics %}<div class="tablewrap"><table><thead><tr>
      <th>Topic</th><th>Tracked videos</th><th>Snapshots</th><th>Median views/hour</th><th>Median engagement</th><th>Median score</th><th>Median trend / 1000</th><th>Sample</th>
      </tr></thead><tbody>
      {% for topic in topics %}<tr>
      <td>{{topic.get('category','')}}</td><td>{{topic.get('tracked_video_count',0)}}</td>
      <td>{{topic.get('snapshot_count',0)}}</td><td>{{topic.get('median_views_per_hour',0)}}</td>
      <td>{{"%.2f"|format(topic.get('median_engagement_rate',0)*100)}}%</td>
      <td>{{topic.get('median_brain_score',0)}} / 100</td><td>{{topic.get('median_trend_rating',0)}}</td><td>{{topic.get('sample_status','')}}</td>
      </tr>{% endfor %}</tbody></table></div>
      {% else %}<p class="muted">Topic summaries will appear after Scout collects data.</p>{% endif %}
    </section>
    <section class="card"><h2>Highest-ranked public-metadata candidates</h2>
      {% if candidates %}<div class="tablewrap"><table><thead><tr>
      <th>Video</th><th>Topic</th><th>Brain score</th><th>Trend / 1000</th><th>Priority</th><th>Views/hour</th><th>Engagement</th><th>Observed views/hour</th><th>Snapshots</th>
      </tr></thead><tbody>
      {% for item in candidates %}<tr>
      <td><a href="{{item.get('watch_url','#')}}" target="_blank" rel="noopener">{{item.get('title','Untitled')}}</a><br><small>{{item.get('channel_title','')}}</small></td>
      <td>{{item.get('category','')}} · #{{item.get('topic_rank','—')}}</td><td>{{item.get('scout_brain_score',0)}} / 100</td>
      <td>{{item.get('trend_rating',0)}}</td><td>{{item.get('recommendation','monitor')|replace('_',' ')|title}}</td>
      <td>{{item.get('views_per_hour',0)}}</td>
      <td>{{"%.2f"|format(item.get('engagement_rate',0)*100)}}%</td>
      <td>{{item.get('observed_views_per_hour') if item.get('observed_views_per_hour') is not none else 'Awaiting second snapshot'}}</td>
      <td>{{item.get('snapshot_count',0)}}</td>
      </tr>{% endfor %}</tbody></table></div>
      {% else %}<p class="muted">No candidates have been ranked yet.</p>{% endif %}
    </section>
    <section class="card"><h2>Your channel · matched first-party outcomes</h2>
      <p class="muted">Only exact video-ID matches between Scout candidates and your locally saved YouTube Analytics are shown. These are observed outcomes, not predictions or competitor metrics. Estimated revenue appears only when YouTube reports it and is not a guaranteed payout.</p>
      {% if own_outcomes %}<div class="tablewrap"><table><thead><tr>
      <th>Video</th><th>Scout score</th><th>Views</th><th>Engaged views</th><th>Avg. view duration</th><th>Avg. viewed</th><th>Watch minutes</th><th>Likes</th><th>Comments</th><th>Shares</th><th>Subs gained</th><th>Est. revenue</th>
      </tr></thead><tbody>
      {% for item in own_outcomes %}<tr>
      <td>{{item.get('title','Untitled')}}</td><td>{{item.get('scout_brain_score','—')}}</td>
      <td>{{item.get('views','—')}}</td><td>{{item.get('engagedViews','—')}}</td>
      <td>{{item.get('averageViewDuration','—')}}</td><td>{{item.get('averageViewPercentage','—')}}%</td>
      <td>{{item.get('estimatedMinutesWatched','—')}}</td><td>{{item.get('likes','—')}}</td>
      <td>{{item.get('comments','—')}}</td><td>{{item.get('shares','—')}}</td>
      <td>{{item.get('subscribersGained','—')}}</td><td>{{item.get('estimatedRevenue','—')}}</td>
      </tr>{% endfor %}</tbody></table></div>
      {% else %}<p class="muted">No exact matches yet. Sync your channel analytics from Channel Intelligence after connecting YouTube. Scout will not guess or infer matches.</p>{% endif %}
    </section>
    <section class="card"><h2>Observed score calibration</h2>
      <p class="muted">This compares Scout's existing score bands with actual outcomes from your own matched videos. It is descriptive feedback, not model training or a claim that higher scores cause better results. Bands with fewer than five videos are marked as small samples.</p>
      <div class="tablewrap"><table><thead><tr>
      <th>Scout score band</th><th>Matched videos</th><th>Median views</th><th>Median engaged views</th><th>Median average viewed</th><th>Sample quality</th>
      </tr></thead><tbody>
      {% for band in score_calibration %}<tr>
      <td>{{band.get('score_band')}}</td><td>{{band.get('sample_count')}}</td>
      <td>{{band.get('median_views') if band.get('median_views') is not none else '—'}}</td>
      <td>{{band.get('median_engaged_views') if band.get('median_engaged_views') is not none else '—'}}</td>
      <td>{{band.get('median_average_view_percentage') if band.get('median_average_view_percentage') is not none else '—'}}{% if band.get('median_average_view_percentage') is not none %}%{% endif %}</td>
      <td>{{band.get('sample_warning')}}</td></tr>{% endfor %}
      </tbody></table></div>
    </section>
    <section class="card"><b>Scoring components</b>
      <p class="muted">35% view velocity · 25% engagement rate · 25% observed growth acceleration · 15% snapshot confidence and freshness. Trend rating is the same heuristic rescaled to 0–1000; priority labels only queue human review.</p>
      <p class="muted">A high metadata score does not grant permission to use footage. Clip production must use local media the user owns or is authorized to edit, with human review before publishing.</p>
    </section>
    </main></body></html>
    """
    return render_template_string(page, report=report, topics=topics, candidates=candidates, own_outcomes=own_outcomes, score_calibration=score_calibration)


@app.route("/scout-sources")
def scout_sources():
    """Show external-source health and topic coverage without blending unlike metrics."""
    from intelligence.cross_source_intelligence import build_source_report
    report = build_source_report(BASE_DIR / "data" / "scout_intelligence.sqlite3")
    page = """
    <!doctype html><html lang="en"><head>
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="theme-color" content="#111018"><title>Scout Sources</title>
    <style>
    :root{color-scheme:dark}body{margin:0;background:#111018;color:#f4f0f8;font:14px system-ui}
    main{max-width:1000px;margin:auto;padding:18px}.card{background:#1c1924;border:1px solid #393044;border-radius:14px;padding:16px;margin:12px 0}
    h1{font-size:22px}p,small,.muted{color:#b9afc5}a{color:#e0c5f6}
    table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:9px;border-bottom:1px solid #393044;vertical-align:top}
    </style></head><body><main>
    <p><a href="/">← Dashboard</a> · <a href="/scout-intelligence">Video intelligence</a></p>
    <h1>Scout · External source intelligence</h1>
    <section class="card"><b>Stored observations:</b> {{report.total_observations}}
    <p class="muted">External discovery coverage is separate from YouTube performance scoring. These counts are not virality predictions.</p></section>
    <section class="card"><h2>Source health and coverage</h2>
    {% if report.sources %}<table><tr><th>Source</th><th>Records stored</th><th>Last run</th><th>Categories</th></tr>
    {% for source in report.sources %}<tr><td>{{source.source_id}}</td><td>{{source.observation_count}}</td>
    <td>{{source.last_run.status}}{% if source.last_run.error %}<br><small>{{source.last_run.error}}</small>{% endif %}</td>
    <td>{{source.categories}}</td></tr>{% endfor %}</table>
    {% else %}<p>No external-source records yet. Run the Scout source scheduler once.</p>{% endif %}
    </section>
    <section class="card"><h2>Topic coverage across sources</h2>
    {% if report.topic_signals %}<table><tr><th>Topic</th><th>Matched metadata</th><th>Source coverage</th><th>By source</th></tr>
    {% for topic in report.topic_signals %}<tr><td>{{topic.topic}}</td><td>{{topic.matched_observations}}</td>
    <td>{{topic.source_coverage}}</td><td>{{topic.by_source}}</td></tr>{% endfor %}</table>
    {% else %}<p>No topic matches yet. Broader source metadata may still be present.</p>{% endif %}
    </section>
    <section class="card"><small>Keyword-based discovery coverage only. Source metrics are not combined, and external metadata is not automatically approved for model training or media reuse.</small></section>
    </main></body></html>
    """
    return render_template_string(page, report=report)


@app.route("/scout-status")
def scout_status():
    """Show the latest public-metadata snapshot for each video tracked by Scout."""
    data_dir = BASE_DIR / "data"
    profile_file = data_dir / "scout_topic_profile.json"
    snapshots_file = data_dir / "scout_training_data.jsonl"
    profile = {}
    try:
        profile = json.loads(profile_file.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        pass

    from intelligence.scout_brain import read_snapshots

    grouped, _, _ = read_snapshots(snapshots_file)
    videos = [rows[-1] for rows in grouped.values() if rows]
    videos.sort(key=lambda item: item.get("collected_at", ""), reverse=True)
    page = """
    <!doctype html><html lang="en"><head>
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="refresh" content="30">
    <meta name="theme-color" content="#111018"><title>Scout Video Status</title>
    <style>
    :root{color-scheme:dark}body{margin:0;background:#111018;color:#f4f0f8;font:14px system-ui}
    main{max-width:1100px;margin:auto;padding:18px}.card{background:#1c1924;border:1px solid #393044;border-radius:14px;padding:16px;margin:12px 0}
    h1{font-size:22px}p,small,.muted{color:#b9afc5}a{color:#e0c5f6}
    .tablewrap{overflow-x:auto}table{border-collapse:collapse;width:100%;min-width:850px}
    th,td{text-align:right;padding:9px;border-bottom:1px solid #393044}
    th:first-child,td:first-child{text-align:left;max-width:320px}
    td:first-child a{font-weight:600} .pill{display:inline-block;padding:3px 8px;border-radius:20px;background:#342b40}
    </style></head><body><main>
    <p><a href="/">← Dashboard</a></p><h1>Scout · Video-by-video status</h1>
    <section class="card">
    <b>Run status: <span class="pill">{{ profile.get('status','waiting for first checkpoint') }}</span></b>
    <p>Started: {{profile.get('run_started_at','Not started')}} · Last checkpoint: {{profile.get('last_updated_at','No checkpoint yet')}}</p>
    <p>Rounds: {{profile.get('rounds_completed',0)}} · Search requests: {{profile.get('search_calls_this_run',0)}} / 60 · Tracked video/topic pairs: {{videos|length}}</p>
    <small>This page refreshes every 30 seconds. It shows public YouTube metadata snapshots, not live view counts. A video appears after its first successful collection; metric changes appear after later hourly snapshots.</small>
    </section>
    <section class="card"><b>{{videos|length}} tracked video/topic records</b>
    {% if videos %}<div class="tablewrap"><table><thead><tr>
    <th>Video / channel</th><th>Topic</th><th>Status</th><th>Views</th><th>Likes</th><th>Comments</th><th>Δ Views</th><th>Δ Likes</th><th>Δ Comments</th><th>Engagement</th><th>Scout score</th><th>Snapshots</th><th>Last collected</th>
    </tr></thead><tbody>
    {% for v in videos %}<tr>
    <td><a href="{{v.get('watch_url','#')}}" target="_blank" rel="noopener">{{v.get('title','Untitled video')}}</a><br><small>{{v.get('channel_title','Unknown channel')}}</small></td>
    <td>{{v.get('category','')}}</td><td><span class="pill">Tracked</span></td>
    <td>{{"{:,}".format(v.get('views',0))}}</td><td>{{"{:,}".format(v.get('likes',0))}}</td><td>{{"{:,}".format(v.get('comments',0))}}</td>
    <td>{{v.get('views_delta') if v.get('views_delta') is not none else '—'}}</td>
    <td>{{v.get('likes_delta') if v.get('likes_delta') is not none else '—'}}</td>
    <td>{{v.get('comments_delta') if v.get('comments_delta') is not none else '—'}}</td>
    <td>{{"%.2f"|format(v.get('engagement_rate',0)*100)}}%</td>
    <td>{{v.get('scout_score',0)}} / 100</td><td>{{v.get('snapshot_number',1)}}</td>
    <td>{{v.get('collected_at','')}}</td></tr>{% endfor %}
    </tbody></table></div>
    {% else %}<p class="muted">No videos have been collected yet. Start the Scout run and refresh after its first successful search round.</p>{% endif %}
    </section></main></body></html>
    """
    return render_template_string(page, profile=profile, videos=videos)



SHORTS_QUEUE_FILE = BASE_DIR / "data" / "shorts_review_queue.json"
SHORTS_MIN_VIEWS = 1_000_000
SHORTS_TOPICS = ("Minecraft", "Fortnite", "GTA", "viral entertainment")

SHORTS_MONITOR_PID = BASE_DIR / "data" / "shorts_monitor.pid"
SHORTS_MONITOR_LOG = BASE_DIR / "data" / "shorts_monitor.log"


def shorts_monitor_status():
    try:
        pid = int(SHORTS_MONITOR_PID.read_text(encoding="utf-8").strip())
        os.kill(pid, 0)
        return {"running": True, "pid": pid}
    except (OSError, ValueError):
        return {"running": False, "pid": None}


@app.route("/shorts-monitor")
def shorts_monitor_page():
    status = shorts_monitor_status()
    page = """
    <!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="theme-color" content="#111018"><title>Viral Voltage · Monitor</title>
    <style>:root{color-scheme:dark}body{margin:0;background:#111018;color:#f4f0f8;font:14px system-ui}main{max-width:760px;margin:auto;padding:18px}.card{background:#1c1924;border:1px solid #393044;border-radius:14px;padding:16px;margin:12px 0}p,small{color:#b9afc5}a{color:#e0c5f6}button{background:#b78ad8;color:#170f20;border:0;border-radius:9px;padding:11px 14px;font-weight:700}.secondary{background:#393044;color:white}</style></head>
    <body><main><p><a href="/shorts-queue">← Approval queue</a> · <a href="/">Dashboard</a></p><h1>Automatic 1M+ Shorts monitor</h1>
    <section class="card"><b>Status: {{ "Running" if status.running else "Stopped" }}</b>
    <p>When running, it searches Minecraft, Fortnite, GTA, and viral entertainment every 12 hours, adds new candidates with at least 1,000,000 views and a duration up to 180 seconds, and leaves them pending for your manual review.</p>
    <p>It does not download videos or publish anything. Four search requests per cycle are approximately 400 YouTube Data API quota units per cycle, plus small metadata lookup costs. Actual Short/vertical status still needs your inspection.</p>
    {% if status.running %}<form method="post" action="/shorts-monitor/stop"><button class="secondary">Stop monitor</button></form>{% else %}<form method="post" action="/shorts-monitor/start"><button>Start 12-hour monitor</button></form>{% endif %}
    </section><section class="card"><b>Android background note</b><p>The monitor runs as a local Termux background process while Android allows it. Keep Termux battery use set to Unrestricted; a wake lock can help, but Android can still stop the process. Restarting the Flask dashboard does not automatically restart a stopped monitor.</p></section></main></body></html>
    """
    return render_template_string(page, status=status)


@app.route("/shorts-monitor/start", methods=["POST"])
def shorts_monitor_start():
    status = shorts_monitor_status()
    if status["running"]:
        flash("The Shorts monitor is already running.")
        return redirect(url_for("shorts_monitor_page"))
    if not YOUTUBE_API_KEY:
        flash("Save your YouTube Data API key on the dashboard before starting the monitor.")
        return redirect(url_for("shorts_monitor_page"))
    SHORTS_MONITOR_PID.parent.mkdir(parents=True, exist_ok=True)
    log_handle = SHORTS_MONITOR_LOG.open("a", encoding="utf-8")
    try:
        process = subprocess.Popen(
            [sys.executable, str(BASE_DIR / "shorts_monitor.py"), "--interval-hours", "12"],
            cwd=str(BASE_DIR), stdin=subprocess.DEVNULL, stdout=log_handle,
            stderr=subprocess.STDOUT, start_new_session=True, close_fds=True,
        )
        SHORTS_MONITOR_PID.write_text(str(process.pid), encoding="utf-8")
        flash("12-hour Shorts monitor started. New finds will enter the review queue, not the upload queue.")
    except Exception as exc:
        flash("Could not start the monitor: " + str(exc)[:250])
    finally:
        log_handle.close()
    return redirect(url_for("shorts_monitor_page"))


@app.route("/shorts-monitor/stop", methods=["POST"])
def shorts_monitor_stop():
    status = shorts_monitor_status()
    if status["running"]:
        try:
            import signal
            os.kill(status["pid"], signal.SIGTERM)
            flash("Stop signal sent to the Shorts monitor.")
        except OSError as exc:
            flash("Could not stop monitor: " + str(exc))
    else:
        flash("The Shorts monitor is not running.")
    return redirect(url_for("shorts_monitor_page"))



@app.route("/shorts-queue")
def shorts_queue():
    from intelligence.shorts_review_queue import load_queue
    items = load_queue(SHORTS_QUEUE_FILE)
    page = """
    <!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="theme-color" content="#111018"><title>Viral Voltage · Shorts Review Queue</title>
    <style>
    :root{color-scheme:dark}body{margin:0;background:#111018;color:#f4f0f8;font:14px system-ui}
    main{max-width:900px;margin:auto;padding:18px}.card{background:#1c1924;border:1px solid #393044;border-radius:14px;padding:16px;margin:12px 0}
    h1{font-size:22px}p,small{color:#b9afc5}a{color:#e0c5f6}button{background:#b78ad8;color:#170f20;border:0;border-radius:9px;padding:10px 13px;font-weight:700}
    .secondary{background:#393044;color:#fff}.item{border-bottom:1px solid #393044;padding:14px 0}.pill{display:inline-block;padding:3px 8px;border-radius:20px;background:#342b40}
    </style></head><body><main><p><a href="/">← Dashboard</a></p>
    <h1>Viral Voltage · 1M+ Shorts Review Queue</h1>
    <section class="card"><b>Minimum views: 1,000,000</b>
    <p>Discover searches YouTube for short-form candidates in Minecraft, Fortnite, GTA, and viral entertainment. The YouTube API does not expose a definitive Shorts/vertical flag here, so candidates are duration-filtered (3 minutes or less) and must be checked manually.</p>
    <form method="post" action="/shorts-discover"><button>Search for qualifying videos</button></form>
    <p><small>Search is user-triggered to control YouTube API quota. It does not download footage or publish anything.</small></p></section>
    <section class="card"><b>{{items|length}} saved candidates</b>
    {% for item in items %}<div class="item"><b>{{item.title}}</b><br><small>{{item.channel}} · {{ "{:,}".format(item.views) }} views · {{item.duration}} sec · {{item.topic}}</small>
    <p><a href="{{item.url}}" target="_blank" rel="noopener">Open original on YouTube</a> · <span class="pill">{{item.status|replace('_',' ')|title}}</span></p>
    <p><small>Discovered: {{item.discovered_at}} · Video ID: {{item.id}}</small></p>
    {% if item.status == "pending_approval" %}
    <form method="post" action="/shorts-review" style="display:inline"><input type="hidden" name="video_id" value="{{item.id}}"><input type="hidden" name="decision" value="approve"><button>Approve candidate</button></form>
    <form method="post" action="/shorts-review" style="display:inline"><input type="hidden" name="video_id" value="{{item.id}}"><input type="hidden" name="decision" value="reject"><button class="secondary">Reject</button></form>
    {% endif %}
    {% if item.status == "approved" %}<p><small>Approved by you for consideration. Rights are still unverified; this is not publish authorization.</small></p>{% endif %}
    </div>{% else %}<p>No candidates yet. Run a search above.</p>{% endfor %}
    </section><section class="card"><b>Publishing safety</b><p>Approval only marks a discovery candidate as interesting. The app does not download or reupload third-party Shorts. Only your own content or content with documented rights can proceed to a separate publishing workflow.</p></section>
    </main></body></html>
    """
    return render_template_string(page, items=items)


@app.route("/shorts-discover", methods=["POST"])
def shorts_discover():
    from intelligence.shorts_review_queue import add_candidates
    found = []
    errors = []
    for topic in SHORTS_TOPICS:
        videos, error = search_youtube(topic + " shorts", max_results=25)
        if error:
            errors.append(error)
            continue
        for video in videos:
            duration = int(video.get("duration", 0) or 0)
            views = int(video.get("views", 0) or 0)
            if views < SHORTS_MIN_VIEWS or not (1 <= duration <= 180):
                continue
            candidate = dict(video)
            candidate["topic"] = topic
            found.append(candidate)
    added, duplicates = add_candidates(SHORTS_QUEUE_FILE, found, SHORTS_MIN_VIEWS)
    if errors and not found:
        flash("Discovery could not complete: " + errors[0])
    else:
        flash(f"Found {len(found)} qualifying short-form candidates; added {added} new items and skipped {duplicates} duplicates.")
    return redirect(url_for("shorts_queue"))


@app.route("/shorts-review", methods=["POST"])
def shorts_review():
    from intelligence.shorts_review_queue import update_decision
    video_id = request.form.get("video_id", "").strip()
    decision = request.form.get("decision", "").strip()
    if decision not in ("approve", "reject") or not video_id:
        flash("Invalid review action.")
    elif update_decision(SHORTS_QUEUE_FILE, video_id, decision):
        flash("Candidate " + ("approved for consideration. Rights still need verification." if decision == "approve" else "rejected.") )
    else:
        flash("Candidate not found.")
    return redirect(url_for("shorts_queue"))




CLIP_REVIEW_QUEUE_FILE = BASE_DIR / "data" / "clip_review_queue.json"


@app.route("/clip-review")
def clip_review_page():
    from intelligence.clip_review_queue import list_output_media, read_queue
    media = list_output_media(OUTPUT_DIR)
    items = list(reversed(read_queue(CLIP_REVIEW_QUEUE_FILE)))
    page = """
    <!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="theme-color" content="#111018"><title>Viral Voltage · Clip Approval Studio</title>
    <style>:root{color-scheme:dark}body{margin:0;background:#111018;color:#f4f0f8;font:14px system-ui}main{max-width:850px;margin:auto;padding:18px}.card{background:#1c1924;border:1px solid #393044;border-radius:14px;padding:16px;margin:12px 0}p,small{color:#b9afc5}a{color:#e0c5f6}input,textarea,button{font:inherit;border-radius:9px;padding:10px;border:1px solid #51465e;background:#100e16;color:white;width:100%;margin:5px 0 10px}button{background:#b78ad8;color:#170f20;border:0;font-weight:700;cursor:pointer}.secondary{background:#393044;color:white}.clip{border-bottom:1px solid #393044;padding:14px 0}video{width:100%;max-height:480px;background:#000;border-radius:10px}.row{display:flex;gap:8px;flex-wrap:wrap}.row form{flex:1;min-width:140px}</style></head>
    <body><main><p><a href="/">← Dashboard</a> · <a href="/upload-queue">Upload Control Center</a></p>
    <h1>Viral Voltage · Clip Approval Studio</h1>
    <section class="card"><b>Review workflow</b><p>Only local clips in outputs/ appear here. Confirm ownership or documented permission and provide a permission record reference before adding a clip. Approval here is not YouTube upload approval.</p></section>
    <section class="card"><h2>New clips ready for review</h2>
    {% if media %}{% for file in media %}<div class="clip"><b>{{file}}</b>
    <video controls preload="metadata" src="{{url_for('clip_review_media', filename=file)}}"></video>
    <form method="post" action="/clip-review/add">
    <input type="hidden" name="filename" value="{{file}}">
    <label>Permission record reference</label><input name="permission_record_id" placeholder="owner-created or permission document ID" required>
    <label style="display:flex;gap:8px;align-items:center"><input type="checkbox" name="rights_confirmed" value="yes" required style="width:auto"> I own this clip or have documented permission to publish it.</label>
    <button>Add to review queue</button></form></div>{% endfor %}{% else %}<p>No rendered clips found in outputs/. Generate a clip from authorized source media first.</p>{% endif %}
    </section>
    <section class="card"><h2>Review queue · {{items|length}} records</h2>
    {% for item in items %}<div class="clip"><b>{{item.title}}</b><p><small>{{item.file}} · {{item.status|replace('_',' ')|title}} · Rights: {{'confirmed' if item.rights_confirmed else 'not confirmed'}} · Permission: {{item.permission_record_id}}</small></p>
    <video controls preload="metadata" src="{{url_for('clip_review_media', filename=item.file)}}"></video>
    {% if item.status == "pending_review" %}
    <div class="row"><form method="post" action="/clip-review/decision"><input type="hidden" name="id" value="{{item.id}}"><input type="hidden" name="decision" value="approve"><button>Approve clip</button></form>
    <form method="post" action="/clip-review/decision"><input type="hidden" name="id" value="{{item.id}}"><input type="hidden" name="decision" value="reject"><button class="secondary">Reject clip</button></form></div>
    {% elif item.status == "approved" %}
    <p><b>Suggested upload metadata</b> <small>(editable; generated from the filename, not AI analysis)</small></p>
    <form method="post" action="/clip-review/send-to-upload">
    <input type="hidden" name="id" value="{{item.id}}">
    <label>Title</label><input name="title" maxlength="100" value="{{item.title}}" required>
    <label>Description</label><textarea name="description" rows="3" maxlength="5000">{{item.description}}</textarea>
    <label>Tags (comma separated)</label><input name="tags" value="{{item.tags|join(', ')}}">
    <button>Add to private upload drafts</button></form>
    <small>This creates an unapproved private draft. You must separately approve it in the Upload Control Center.</small>
    {% elif item.status == "added_to_upload_queue" %}<p><small>Added to upload drafts on {{item.sent_to_upload_at}}. Find it in the Upload Control Center for separate approval.</small></p>
    {% endif %}
    </div>{% else %}<p>No clips have been submitted for review.</p>{% endfor %}
    </section></main></body></html>
    """
    return render_template_string(page, media=media, items=items)


@app.route("/clip-review/media/<path:filename>")
def clip_review_media(filename):
    from intelligence.clip_review_queue import ALLOWED_EXTENSIONS
    if Path(filename).name != filename or Path(filename).suffix.lower() not in ALLOWED_EXTENSIONS:
        return "Invalid media path", 404
    media = OUTPUT_DIR / filename
    if not media.is_file():
        return "Media not found", 404
    return send_from_directory(str(OUTPUT_DIR), filename, as_attachment=False)


@app.route("/clip-review/add", methods=["POST"])
def clip_review_add():
    from intelligence.clip_review_queue import add_candidate
    ok, message = add_candidate(
        CLIP_REVIEW_QUEUE_FILE, OUTPUT_DIR,
        request.form.get("filename", ""),
        request.form.get("permission_record_id", ""),
        request.form.get("rights_confirmed") == "yes",
    )
    flash(message)
    return redirect(url_for("clip_review_page"))


@app.route("/clip-review/decision", methods=["POST"])
def clip_review_decision():
    from intelligence.clip_review_queue import update_review
    ok, result = update_review(
        CLIP_REVIEW_QUEUE_FILE, request.form.get("id", ""),
        request.form.get("decision", ""),
    )
    flash("Clip " + ("approved for upload-draft preparation." if result == "approved" else "rejected." if result == "rejected" else result))
    return redirect(url_for("clip_review_page"))


@app.route("/clip-review/send-to-upload", methods=["POST"])
def clip_review_send_to_upload():
    from intelligence.clip_review_queue import mark_added_to_upload
    candidate_id = request.form.get("id", "").strip()
    current = read_upload_queue()
    review_items = __import__("intelligence.clip_review_queue", fromlist=["read_queue"]).read_queue(CLIP_REVIEW_QUEUE_FILE)
    candidate = next((item for item in review_items if item.get("id") == candidate_id), None)
    if not candidate or candidate.get("status") != "approved":
        flash("Only approved clips can enter upload drafts.")
        return redirect(url_for("clip_review_page"))
    if candidate.get("rights_confirmed") is not True or not candidate.get("permission_record_id"):
        flash("Rights confirmation and permission record are required.")
        return redirect(url_for("clip_review_page"))
    if any(item.get("clip_review_id") == candidate_id for item in current):
        flash("This clip is already in the upload drafts.")
        return redirect(url_for("clip_review_page"))
    filename = candidate.get("file", "")
    media_path = (OUTPUT_DIR / filename).resolve()
    if media_path.parent != OUTPUT_DIR.resolve() or not media_path.is_file():
        flash("The rendered clip is missing or its path is invalid.")
        return redirect(url_for("clip_review_page"))
    title = request.form.get("title", candidate.get("title", "" )).strip()[:100]
    if not title:
        flash("Enter a title before creating the upload draft.")
        return redirect(url_for("clip_review_page"))
    tags = [tag.strip()[:30] for tag in request.form.get("tags", "").split(",") if tag.strip()][:30]
    draft = {
        "id": uuid.uuid4().hex,
        "clip_review_id": candidate_id,
        "file": "outputs/" + filename,
        "title": title,
        "description": request.form.get("description", "")[:5000],
        "tags": tags,
        "categoryId": "24",
        "privacyStatus": "private",
        "approved": False,
        "rights_confirmed": True,
        "permission_record_id": candidate["permission_record_id"],
        "publish_approved": False,
        "status": "pending",
    }
    current.append(draft)
    write_upload_queue(current)
    ok, _, message = mark_added_to_upload(CLIP_REVIEW_QUEUE_FILE, candidate_id)
    if not ok:
        current = [item for item in current if item.get("clip_review_id") != candidate_id]
        write_upload_queue(current)
        flash(message)
    else:
        flash("Added as an unapproved private upload draft. Open Upload Control Center for the separate upload approval.")
    return redirect(url_for("clip_review_page"))


UPLOAD_QUEUE_FILE = BASE_DIR / "data" / "upload_queue.json"
UPLOAD_WORKER_PID = BASE_DIR / "data" / "uploader_worker.pid"
UPLOAD_WORKER_LOG = BASE_DIR / "data" / "uploader_worker.out"


def read_upload_queue():
    try:
        payload = json.loads(UPLOAD_QUEUE_FILE.read_text(encoding="utf-8"))
        return payload if isinstance(payload, list) else []
    except (OSError, ValueError, TypeError):
        return []


def write_upload_queue(items):
    UPLOAD_QUEUE_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = UPLOAD_QUEUE_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(UPLOAD_QUEUE_FILE)


def upload_worker_status():
    try:
        pid = int(UPLOAD_WORKER_PID.read_text(encoding="utf-8").strip())
        os.kill(pid, 0)
        return {"running": True, "pid": pid}
    except (OSError, ValueError):
        return {"running": False, "pid": None}


@app.route("/upload-queue")
def upload_queue_page():
    items = read_upload_queue()
    media = []
    for root in (OUTPUT_DIR, UPLOAD_DIR):
        if root.exists():
            for path in sorted(root.iterdir()):
                if path.is_file() and path.suffix.lower() in ALLOWED_EXTENSIONS:
                    media.append(path.relative_to(BASE_DIR).as_posix())
    queued_files = {item.get("file") for item in items if isinstance(item, dict)}
    available_media = [file for file in media if file not in queued_files]
    status = upload_worker_status()
    page = """
    <!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="theme-color" content="#111018"><title>Viral Voltage · Upload Control Center</title>
    <style>:root{color-scheme:dark}body{margin:0;background:#111018;color:#f4f0f8;font:14px system-ui}main{max-width:800px;margin:auto;padding:18px}.card{background:#1c1924;border:1px solid #393044;border-radius:14px;padding:16px;margin:12px 0}p,small{color:#b9afc5}a{color:#e0c5f6}input,select,textarea,button{font:inherit;border-radius:9px;padding:10px;border:1px solid #51465e;background:#100e16;color:white;width:100%;margin:5px 0 10px}button{background:#b78ad8;color:#170f20;border:0;font-weight:700;cursor:pointer}.secondary{background:#393044;color:white}.item{border-bottom:1px solid #393044;padding:12px 0}</style></head>
    <body><main><p><a href="/">← Dashboard</a></p><h1>Viral Voltage · Upload Control Center</h1>
    <section class="card"><b>Uploader: {{ "Running" if status.running else "Stopped" }}</b>
    <p>The worker checks every five minutes. Each item must be added with rights confirmation and then separately approved. Uploads default to private. Nothing in the public discovery queue is copied here.</p>
    {% if status.running %}<form method="post" action="/upload-worker/stop"><button class="secondary">Stop uploader</button></form>{% else %}<form method="post" action="/upload-worker/start"><button>Start uploader</button></form>{% endif %}
    <p><a href="/connect-youtube">Reconnect YouTube and approve upload permission</a></p></section>
    <section class="card"><h2>Add an authorized local video</h2>
    {% if media %}<form method="post" action="/upload-queue/add">
    <label>Video file</label><select name="file" required>{% for file in media %}<option value="{{file}}">{{file}}</option>{% endfor %}</select>
    <label>Video title</label><input name="title" maxlength="100" required placeholder="Viral Voltage Short">
    <label>Description</label><textarea name="description" rows="3" maxlength="5000"></textarea>
    <label>Tags (comma separated)</label><input name="tags" placeholder="shorts, viral, entertainment">
    <label style="display:flex;gap:8px;align-items:center"><input type="checkbox" name="rights_confirmed" value="yes" required style="width:auto"> I own this video or have documented permission to publish it.</label>
    <button>Add as unapproved private draft</button></form>{% else %}<p>No local videos found. Create clips or upload authorized media from the main dashboard first.</p>{% endif %}
    </section>
    <section class="card"><h2>Queue a PUBLIC batch</h2>
    <p>Choose clips from the same original creator/video source. This action is your explicit approval to publish the selected videos publicly. Each selected clip must be covered by the permission reference you enter.</p>
    {% if available_media %}<form method="post" action="/upload-queue/batch-public">
    <label>Rendered clips not already in the upload queue</label>
    {% for file in available_media %}<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" name="files" value="{{file}}" style="width:auto">{{file}}</label>{% endfor %}
    <label>Creator handle</label><input name="creator_handle" required maxlength="100" placeholder="@creator">
    <label>Original video URL</label><input name="original_video_url" type="url" required placeholder="https://www.youtube.com/watch?v=...">
    <label>Permission record reference</label><input name="permission_record_id" required maxlength="200" placeholder="Permission email, message, contract, or record ID">
    <label style="display:flex;gap:8px;align-items:center"><input type="checkbox" name="rights_confirmed" value="yes" required style="width:auto"> I have explicit permission to edit and publicly publish every selected clip, and the permission covers this creator/source.</label>
    <button>Queue selected videos for PUBLIC upload</button></form>
    {% else %}<p>No unqueued rendered clips are available. New clips will appear here after production finishes.</p>{% endif %}
    </section><section class="card"><h2>Upload status overview</h2>
    <p><b>{{counts.pending}}</b> pending · <b>{{counts.uploading}}</b> uploading · <b>{{counts.uploaded}}</b> uploaded · <b>{{counts.failed}}</b> failed · <b>{{counts.needs_review}}</b> need review</p>
    <p><small>Uncertain uploads are never retried automatically. Check YouTube Studio before confirming that an item is safe to retry.</small></p>
    </section>
    <section class="card"><h2>{{items|length}} upload records</h2>
    {% for item in items %}<div class="item"><b>{{item.title}}</b><p><small>{{item.file}} · <b>{{item.status|replace('_',' ')|title}}</b> · {{item.privacyStatus}} · Attempts: {{item.attempt_count|default(0)}}</small></p>
    {% if item.last_attempt_at %}<p><small>Last attempt: {{item.last_attempt_at}}</small></p>{% endif %}
    {% if item.uploaded_at %}<p><small>Uploaded: {{item.uploaded_at}}</small></p>{% endif %}
    {% if item.youtube_video_id %}<p><a href="https://youtu.be/{{item.youtube_video_id}}" target="_blank" rel="noopener">Open uploaded video</a></p>{% endif %}
    {% if item.status == "pending" and not item.approved %}<form method="post" action="/upload-queue/approve"><input type="hidden" name="id" value="{{item.id}}"><button>Approve private upload</button></form>{% endif %}
    {% if item.error %}<p><small>Details: {{item.error}}</small></p>{% endif %}
    {% if item.status in ("failed", "error") and item.approved and item.rights_confirmed %}
    <form method="post" action="/upload-queue/retry"><input type="hidden" name="id" value="{{item.id}}"><button class="secondary">Retry failed upload</button></form>
    {% elif item.status == "needs_review" and item.approved and item.rights_confirmed %}
    <form method="post" action="/upload-queue/retry">
    <input type="hidden" name="id" value="{{item.id}}">
    <label style="display:flex;gap:8px;align-items:center"><input type="checkbox" name="confirmed_not_uploaded" value="yes" required style="width:auto"> I checked YouTube Studio and confirmed this video was not uploaded.</label>
    <button class="secondary">Confirm and retry upload</button></form>
    {% endif %}
    </div>{% else %}<p>No upload items yet.</p>{% endfor %}
    </section></main></body></html>
    """
    counts = {key: sum(1 for item in items if item.get("status", "pending") == key)
              for key in ("pending", "uploading", "uploaded", "failed", "needs_review")}
    counts["failed"] += sum(1 for item in items if item.get("status") == "error")
    return render_template_string(page, items=items, media=media, available_media=available_media,
                                  status=status, counts=counts)


@app.route("/upload-queue/add", methods=["POST"])
def upload_queue_add():
    relative = request.form.get("file", "").strip()
    title = request.form.get("title", "").strip()
    if request.form.get("rights_confirmed") != "yes" or not title:
        flash("Confirm publishing rights and enter a title.")
        return redirect(url_for("upload_queue_page"))
    try:
        media_path = (BASE_DIR / relative).resolve()
        if not any(media_path == root.resolve() or root.resolve() in media_path.parents for root in (OUTPUT_DIR, UPLOAD_DIR)):
            raise ValueError("Choose a local file inside outputs/ or uploads/.")
        if not media_path.is_file() or media_path.suffix.lower() not in ALLOWED_EXTENSIONS:
            raise ValueError("The selected video file is missing or unsupported.")
        tags = [tag.strip()[:30] for tag in request.form.get("tags", "").split(",") if tag.strip()][:30]
        item = {
            "id": uuid.uuid4().hex,
            "file": media_path.relative_to(BASE_DIR).as_posix(),
            "title": title[:100],
            "description": request.form.get("description", "")[:5000],
            "tags": tags,
            "categoryId": "24",
            "privacyStatus": "private",
            "approved": False,
            "rights_confirmed": True,
            "publish_approved": False,
            "status": "pending",
        }
        items = read_upload_queue()
        items.append(item)
        write_upload_queue(items)
        flash("Added as an unapproved private draft. Tap Approve private upload when ready.")
    except (OSError, ValueError) as exc:
        flash("Could not add video: " + str(exc)[:250])
    return redirect(url_for("upload_queue_page"))


@app.route("/upload-queue/batch-public", methods=["POST"])
def upload_queue_batch_public():
    selected = request.form.getlist("files")
    creator_handle = request.form.get("creator_handle", "").strip()
    original_video_url = request.form.get("original_video_url", "").strip()
    permission_record_id = request.form.get("permission_record_id", "").strip()
    if (not selected or request.form.get("rights_confirmed") != "yes"
            or not creator_handle or not original_video_url or not permission_record_id):
        flash("Select clips and provide creator attribution, original URL, permission reference, and public-rights confirmation.")
        return redirect(url_for("upload_queue_page"))
    if not re.fullmatch(r"https?://\\S+", original_video_url):
        flash("Enter a valid original video URL.")
        return redirect(url_for("upload_queue_page"))
    try:
        current = read_upload_queue()
        queued_files = {item.get("file") for item in current if isinstance(item, dict)}
        added = 0
        for relative in selected:
            media_path = (BASE_DIR / relative).resolve()
            if not any(media_path == root.resolve() or root.resolve() in media_path.parents
                       for root in (OUTPUT_DIR, UPLOAD_DIR)):
                raise ValueError("A selected path is outside outputs/ or uploads/.")
            if not media_path.is_file() or media_path.suffix.lower() not in ALLOWED_EXTENSIONS:
                raise ValueError("A selected video is missing or unsupported.")
            safe_relative = media_path.relative_to(BASE_DIR).as_posix()
            if safe_relative in queued_files:
                continue
            stem = media_path.stem.replace("_", " ").replace("-", " ").strip()
            title = ("Viral Voltage | " + (stem or "Short"))[:100]
            description = (
                f"Edited and published with permission from {creator_handle}.\\n"
                f"Original creator: {creator_handle}\\n"
                f"Original video: {original_video_url}\\n\\n"
                "Follow Viral Voltage for more. #Shorts"
            )
            current.append({
                "id": uuid.uuid4().hex,
                "file": safe_relative,
                "title": title,
                "description": description[:5000],
                "tags": ["shorts", "ViralVoltage", "viral", "entertainment"],
                "categoryId": "24",
                "privacyStatus": "public",
                "approved": True,
                "rights_confirmed": True,
                "permission_record_id": permission_record_id[:200],
                "creator_handle": creator_handle[:100],
                "original_video_url": original_video_url[:1000],
                "publish_approved": True,
                "public_approved_at": datetime.now().isoformat(),
                "status": "pending",
            })
            queued_files.add(safe_relative)
            added += 1
        if not added:
            flash("No new clips were added; the selected files are already in the upload queue.")
            return redirect(url_for("upload_queue_page"))
        write_upload_queue(current)
        if TOKEN_FILE.is_file() and not upload_worker_status()["running"]:
            UPLOAD_WORKER_PID.parent.mkdir(parents=True, exist_ok=True)
            handle = UPLOAD_WORKER_LOG.open("a", encoding="utf-8")
            try:
                process = subprocess.Popen(
                    [sys.executable, str(BASE_DIR / "viral_voltage_uploader.py"), "--interval", "300"],
                    cwd=str(BASE_DIR), stdin=subprocess.DEVNULL, stdout=handle,
                    stderr=subprocess.STDOUT, start_new_session=True, close_fds=True,
                )
                UPLOAD_WORKER_PID.write_text(str(process.pid), encoding="utf-8")
                flash(f"{added} clips queued for PUBLIC upload. Uploader started automatically.")
            finally:
                handle.close()
        else:
            flash(f"{added} clips queued for PUBLIC upload. Start the uploader in this page if it is not running.")
    except (OSError, ValueError) as exc:
        flash("Could not queue public batch: " + str(exc)[:250])
    return redirect(url_for("upload_queue_page"))


@app.route("/upload-queue/approve", methods=["POST"])
def upload_queue_approve():
    item_id = request.form.get("id", "").strip()
    items = read_upload_queue()
    for item in items:
        if item.get("id") == item_id and item.get("status", "pending") == "pending":
            if item.get("rights_confirmed") is not True:
                flash("Rights confirmation is missing.")
                return redirect(url_for("upload_queue_page"))
            item["approved"] = True
            item["privacyStatus"] = "private"
            write_upload_queue(items)
            flash("Approved for private upload. The worker will upload it when running.")
            return redirect(url_for("upload_queue_page"))
    flash("Pending upload item not found.")
    return redirect(url_for("upload_queue_page"))


@app.route("/upload-queue/retry", methods=["POST"])
def upload_queue_retry():
    """Requeue a definite failure, or a reviewed ambiguous upload, without relaxing rights gates."""
    item_id = request.form.get("id", "").strip()
    confirmed_not_uploaded = request.form.get("confirmed_not_uploaded") == "yes"
    items = read_upload_queue()
    for item in items:
        if not isinstance(item, dict) or item.get("id") != item_id:
            continue
        if item.get("approved") is not True or item.get("rights_confirmed") is not True:
            flash("Retry blocked: the item must retain its approval and rights confirmation.")
            return redirect(url_for("upload_queue_page"))
        current = item.get("status", "pending")
        if current in ("failed", "error"):
            pass
        elif current == "needs_review" and confirmed_not_uploaded:
            item["manual_retry_confirmed_at"] = datetime.now().isoformat()
        elif current == "needs_review":
            flash("Retry blocked: check YouTube Studio and confirm the video was not uploaded.")
            return redirect(url_for("upload_queue_page"))
        else:
            flash("Only failed or manually verified uploads can be retried.")
            return redirect(url_for("upload_queue_page"))
        item["status"] = "pending"
        item.pop("error", None)
        item["retry_queued_at"] = datetime.now().isoformat()
        write_upload_queue(items)
        # The worker's state file is a local cache; clear only this item's failed/review marker.
        state_path = BASE_DIR / "data" / "upload_state.json"
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(state, dict):
                state.pop(item_id, None)
                temp = state_path.with_name(state_path.name + ".tmp")
                temp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
                temp.replace(state_path)
        except (OSError, ValueError, TypeError):
            pass
        flash("Upload returned to the pending queue. It will remain private unless a separate public-publishing approval exists.")
        return redirect(url_for("upload_queue_page"))
    flash("Upload record not found.")
    return redirect(url_for("upload_queue_page"))


@app.route("/upload-worker/start", methods=["POST"])
def upload_worker_start():
    if upload_worker_status()["running"]:
        flash("Uploader is already running.")
        return redirect(url_for("upload_queue_page"))
    if not TOKEN_FILE.is_file():
        flash("Connect YouTube first and approve the upload permission.")
        return redirect(url_for("upload_queue_page"))
    UPLOAD_WORKER_PID.parent.mkdir(parents=True, exist_ok=True)
    handle = UPLOAD_WORKER_LOG.open("a", encoding="utf-8")
    try:
        process = subprocess.Popen(
            [sys.executable, str(BASE_DIR / "viral_voltage_uploader.py"), "--interval", "300"],
            cwd=str(BASE_DIR), stdin=subprocess.DEVNULL, stdout=handle,
            stderr=subprocess.STDOUT, start_new_session=True, close_fds=True,
        )
        UPLOAD_WORKER_PID.write_text(str(process.pid), encoding="utf-8")
        flash("Uploader started. It will only publish items you separately approve.")
    except Exception as exc:
        flash("Could not start uploader: " + str(exc)[:250])
    finally:
        handle.close()
    return redirect(url_for("upload_queue_page"))


@app.route("/upload-worker/stop", methods=["POST"])
def upload_worker_stop():
    status = upload_worker_status()
    if status["running"]:
        try:
            import signal
            os.kill(status["pid"], signal.SIGTERM)
            flash("Stop signal sent to uploader.")
        except OSError as exc:
            flash("Could not stop uploader: " + str(exc))
    else:
        flash("Uploader is not running.")
    return redirect(url_for("upload_queue_page"))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
