from flask import Flask, request, redirect, render_template_string, send_from_directory
from datetime import datetime
import json
import os
import re
import math
import time
import threading
import urllib.request
import urllib.parse
import urllib.error
from youtube_client import get_youtube_client
from scripts import processor

BASE = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE)

# Keep API credentials out of source control and chat uploads.
KEY_FILE = os.path.join(BASE, "config", "youtube_api_key")
YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY", "")
if not YOUTUBE_API_KEY and os.path.isfile(KEY_FILE):
    with open(KEY_FILE, "r", encoding="utf-8") as key_file:
        YOUTUBE_API_KEY = key_file.read().strip()


def search_youtube(query, max_results=10):
    if not YOUTUBE_API_KEY:
        return None
    url = "https://www.googleapis.com/youtube/v3/search?" + urllib.parse.urlencode({
        "part": "snippet", "q": query, "type": "video",
        "maxResults": max_results, "key": YOUTUBE_API_KEY
    })
    try:
        with urllib.request.urlopen(url, timeout=20) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        print("YouTube API error:", exc.code, exc.read().decode())
        return None


app = Flask(__name__)
secret_path = os.path.join(BASE, "config", "flask_secret_key")
with open(secret_path, "r", encoding="utf-8") as secret_file:
    app.secret_key = secret_file.read().strip()
from oauth import oauth
from discovery_routes import discovery_routes
app.register_blueprint(oauth)
app.register_blueprint(discovery_routes)

DATA = os.path.join(BASE, "jobs.json")
worker_lock = threading.RLock()
worker_thread = None
worker_enabled = True
worker_state = "Starting"


def load_jobs():
    return processor.load_jobs()


def save_jobs(jobs):
    processor.save_jobs(jobs)


def get_clips():
    os.makedirs(processor.OUTPUT, exist_ok=True)
    return sorted([name for name in os.listdir(processor.OUTPUT) if name.lower().endswith(".mp4")], reverse=True)


def worker_loop():
    global worker_state
    worker_state = "Running - watching queue"
    while True:
        with worker_lock:
            enabled = worker_enabled
        if enabled:
            try:
                found = processor.process_next_job()
                worker_state = "Running - processing queue" if found else "Running - waiting for videos"
            except Exception as exc:
                worker_state = "Worker error: " + str(exc)[:180]
                print("Worker error:", exc)
        else:
            worker_state = "Paused"
        time.sleep(3)


def start_worker():
    global worker_thread
    with worker_lock:
        if worker_thread is None or not worker_thread.is_alive():
            worker_thread = threading.Thread(target=worker_loop, name="clip-worker", daemon=True)
            worker_thread.start()


PAGE = """
<!DOCTYPE html><html><head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="8">
<title>Operation McDonald</title>
<style>
*{box-sizing:border-box}body{background:#101014;color:white;font-family:Arial,sans-serif;padding:18px;margin:0;max-width:900px;margin:auto}
h1{color:#c49aff}.card{background:#1d1d26;padding:18px;border-radius:15px;margin:14px 0}
input[type=text],input:not([type]){width:100%;padding:13px;margin:10px 0;border-radius:8px;border:0}
button,.button{display:inline-block;background:#a66cff;color:white;border:0;padding:12px 17px;border-radius:9px;font-weight:bold;text-decoration:none;margin:4px 4px 4px 0}
.secondary{background:#414152}.small{color:#aaa;font-size:13px;overflow-wrap:anywhere}.job{border-bottom:1px solid #444;padding:12px 0}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px}.metric{background:#292936;padding:9px;border-radius:8px}.metric-title{color:#aaa;font-size:11px}.metric-value{font-size:14px;font-weight:bold;margin-top:5px;overflow-wrap:anywhere}
.status{color:#cdb4ff;font-weight:bold}.clip{padding:8px 0;border-bottom:1px solid #444}
@media(max-width:420px){body{padding:12px}.grid{gap:6px}.card{padding:14px}}
</style></head><body>
<h1>OPERATION McDONALD</h1><a href="/discover">OPEN VIDEO DISCOVERY</a>
<p class="small">MOBILE EDITION • AUTOMATIC PROCESSING</p>
<div class="card"><h2>Processing Center</h2>
<p>Engine: <span class="status">{{ worker_state }}</span></p>
<p>Queued: {{ queued }} &nbsp; Processing: {{ processing }} &nbsp; Completed: {{ completed }}</p>
<form method="POST" action="/worker/start" style="display:inline"><button>START AUTO-PROCESSING</button></form>
<form method="POST" action="/worker/pause" style="display:inline"><button class="secondary">PAUSE</button></form>
<p class="small">The app checks the queue automatically while this Termux server is running. Android may stop background work if it closes Termux or restricts battery use.</p></div>
<div class="card"><h2>Google Account</h2><p>Connect your YouTube account for authorized account access.</p><a class="button" href="/connect-google">CONNECT GOOGLE</a><p class="small">Read-only YouTube permissions.</p></div>
<div class="card"><h2>Add Creator Video</h2><form method="POST" action="/add">
<input name="url" type="text" placeholder="Paste YouTube video URL" required>
<p class="small">Only submit videos from creators who have authorized your use of their content.</p>
<label><input type="checkbox" name="authorized" required> I confirm I have permission to use this content.</label><br><br>
<button type="submit">ADD TO QUEUE</button></form></div>
<div class="card"><h2>Clip Settings</h2><p>Target: YouTube Shorts • Up to 5 clips per video • 30 seconds each • Vertical 1080 × 1920</p><p class="small">Source downloads are temporary; rendered clips remain in the clips folder.</p></div>
<div class="card"><h2>Job Queue</h2>
{% for job in jobs %}<div class="job"><strong>{{ job.get('time','') }}</strong><p class="small">{{ job.get('url','') }}</p>
<div class="grid">{% for field,title,suffix in [('viewer_engagement','Viewer Engagement','%'),('trend_rating','Trend Rating','/1000'),('clip_potential','AI Clip Potential',''),('virality_prediction','Virality Prediction',''),('engagement_momentum','Engagement Momentum',''),('creator_reliability','Creator Reliability',''),('content_category','Content Category',''),('funny_probability','Funny Moment Probability',''),('video_length','Video Length',''),('published_date','Published Date',''),('content_freshness','Content Freshness','')] %}
<div class="metric"><div class="metric-title">{{ title }}</div><div class="metric-value">{{ job.get(field) if job.get(field) is not none else 'Pending' }}{{ suffix if job.get(field) is not none else '' }}</div></div>{% endfor %}</div>
<p class="small status">{{ job.get('status','Unknown') }}</p>
{% for clip in job.get('clips',[]) %}<p><a href="/clips/{{ clip }}">Open {{ clip }}</a></p>{% endfor %}</div>{% else %}<p class="small">No videos added yet.</p>{% endfor %}</div>
<div class="card"><h2>Finished Clips</h2>{% for clip in clips %}<div class="clip"><a href="/clips/{{ clip }}">{{ clip }}</a></div>{% else %}<p class="small">No clips rendered yet.</p>{% endfor %}</div>
</body></html>
"""


@app.route("/")
def dashboard():
    jobs = load_jobs()
    return render_template_string(
        PAGE, jobs=jobs, clips=get_clips(), worker_state=worker_state,
        queued=sum(str(j.get("status", "")).startswith("Queued") for j in jobs),
        processing=sum(str(j.get("status", "")).startswith("Processing") for j in jobs),
        completed=sum(str(j.get("status", "")).startswith("Completed") for j in jobs)
    )


@app.route("/clips/<path:filename>")
def serve_clip(filename):
    return send_from_directory(processor.OUTPUT, filename, as_attachment=False)


@app.route("/worker/start", methods=["POST"])
def worker_start():
    global worker_enabled
    with worker_lock:
        worker_enabled = True
    start_worker()
    return redirect("/")


@app.route("/worker/pause", methods=["POST"])
def worker_pause():
    global worker_enabled, worker_state
    with worker_lock:
        worker_enabled = False
        worker_state = "Pausing after current clip job"
    return redirect("/")


@app.route("/add", methods=["POST"])
def add():
    if not request.form.get("authorized"):
        return "Authorization required", 403
    url = request.form.get("url", "").strip()
    parsed = urllib.parse.urlparse(url)
    if parsed.hostname not in ("www.youtube.com", "youtube.com", "youtu.be", "m.youtube.com"):
        return "Please enter a valid YouTube URL.", 400
    video_id = None
    if parsed.hostname == "youtu.be":
        video_id = parsed.path.strip("/").split("/")[0]
    elif parsed.path == "/watch":
        video_id = urllib.parse.parse_qs(parsed.query).get("v", [None])[0]
    else:
        match = re.match(r"/(?:shorts|embed|live)/([^/?]+)", parsed.path)
        if match:
            video_id = match.group(1)
    if not video_id or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        return "Could not identify YouTube video.", 400
    jobs = load_jobs()
    if any(job.get("video_id") == video_id for job in jobs):
        return "This video is already in your queue. <a href='/'>Back</a>"
    job = {
        "video_id": video_id,
        "url": "https://www.youtube.com/watch?v=" + video_id,
        "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "status": "Queued - waiting for automatic processing",
        "viewer_engagement": None, "trend_rating": None,
        "clip_potential": "Pending", "virality_prediction": "Pending",
        "engagement_momentum": "Pending", "creator_reliability": "Pending",
        "content_category": "Pending", "funny_probability": "Pending",
        "video_length": "Pending", "published_date": "Pending", "content_freshness": "Pending"
    }
    try:
        youtube = get_youtube_client()
        response = youtube.videos().list(part="snippet,statistics,contentDetails", id=video_id).execute()
        items = response.get("items", [])
        if not items:
            return "YouTube video not found or unavailable.", 404
        video = items[0]
        snippet = video.get("snippet", {})
        stats = video.get("statistics", {})
        views = int(stats.get("viewCount", 0))
        likes = int(stats.get("likeCount", 0))
        comments = int(stats.get("commentCount", 0))
        engagement = min(100, ((likes + comments) / views) * 100) if views else 0
        published = snippet.get("publishedAt", "")
        age_hours = 0
        if published:
            published_dt = datetime.fromisoformat(published.replace("Z", "+00:00"))
            age_hours = max(1, (datetime.now(published_dt.tzinfo) - published_dt).total_seconds() / 3600)
            job["published_date"] = published_dt.strftime("%Y-%m-%d")
            job["content_freshness"] = f"{age_hours / 24:.1f} days old"
        duration = video.get("contentDetails", {}).get("duration", "")
        parts = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", duration)
        if parts:
            h, m, s = [int(x or 0) for x in parts.groups()]
            total = h * 3600 + m * 60 + s
            job["video_length"] = f"{total // 3600:02}:{(total % 3600) // 60:02}:{total % 60:02}" if h else f"{total // 60:02}:{total % 60:02}"
        category_id = snippet.get("categoryId", "")
        job["content_category"] = "Category " + category_id if category_id else "Unknown"
        views_per_hour = views / age_hours if age_hours else 0
        job["viewer_engagement"] = round(engagement, 2)
        job["trend_rating"] = min(1000, int(100 * math.log10(1 + views_per_hour) + min(engagement, 20) * 15))
        job["status"] = "Queued - metadata loaded"
    except Exception as exc:
        print("Metadata lookup error:", str(exc))
        job["status"] = "Queued - metadata unavailable; processing will retry"
    jobs.append(job)
    save_jobs(jobs)
    start_worker()
    return redirect("/")


if __name__ == "__main__":
    start_worker()
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
