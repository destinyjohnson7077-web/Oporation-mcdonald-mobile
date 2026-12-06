import os
import json

from flask import Blueprint, request, redirect, render_template_string
from discovery import discover_videos

BASE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(BASE, "discovery_results.json")
EXCLUSIONS = os.path.join(BASE, "creator_exclusions.json")

discovery_routes = Blueprint("discovery_routes", __name__)


def read_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


PAGE = """
<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Video Discovery</title>
<style>
body {
    background:#101014;
    color:white;
    font-family:Arial;
    padding:18px;
}
.card {
    background:#202027;
    border-radius:12px;
    padding:15px;
    margin-bottom:14px;
}
input {
    padding:12px;
    margin:5px 0;
    width:90%;
}
button {
    padding:12px;
    margin-top:8px;
    background:#a98aff;
    border:0;
    border-radius:7px;
    font-weight:bold;
}
a { color:#b99aff; }
.small { color:#aaa; font-size:13px; }
</style>
</head>
<body>

<h1>VIDEO DISCOVERY</h1>
<a href="/">BACK TO DASHBOARD</a>

<div class="card">
<h2>Search Gaming Videos</h2>
<form method="POST" action="/discover">
<input name="query" placeholder="Gaming, funny moments, GTA..." value="gaming" required>
<input type="number" name="max_results" value="10" min="1" max="50">
<input type="number" name="min_views" value="10000" min="0">
<button type="submit">SEARCH YOUTUBE</button>
</form>
<p class="small">Public video metadata discovery. No automatic downloads.</p>
</div>

<div class="card">
<h2>Creator Exclusions</h2>
<p>Excluded creators: {{ exclusions|length }}</p>
{% for creator_id, info in exclusions.items() %}
<p>{{ info.get("name", "Creator") }} — {{ creator_id }}</p>
{% endfor %}
</div>

<h2>Discovery Results ({{ results|length }})</h2>

{% for item in results %}
<div class="card">
<h3>{{ item.title }}</h3>
<p>{{ item.channel }}</p>
<p class="small">
Views: {{ "{:,}".format(item.views) }} |
Likes: {{ "{:,}".format(item.likes) }} |
Duration: {{ item.duration_seconds }} sec
</p>
<a href="{{ item.url }}" target="_blank">OPEN ORIGINAL VIDEO</a>

{% if item.creator_id in exclusions %}
<p style="color:#ff7777">CREATOR EXCLUDED</p>
{% elif item.creator_id %}
<form method="POST" action="/creator-exclude">
<input type="hidden" name="creator_id" value="{{ item.creator_id }}">
<input type="hidden" name="creator_name" value="{{ item.channel }}">
<button type="submit">EXCLUDE CREATOR</button>
</form>

<form method="POST" action="/add">
<input type="hidden" name="url" value="{{ item.url }}">
<label>
<input type="checkbox" name="authorized" value="yes" checked>
I have rights to use this content.
</label>
<br>
<button type="submit">ADD TO PROCESSING QUEUE</button>
</form>
{% else %}
<p class="small">Creator ID unavailable.</p>
{% endif %}
</div>
{% else %}
<p>No discovery results yet.</p>
{% endfor %}

</body>
</html>
"""


@discovery_routes.route("/discover", methods=["GET", "POST"])
def discover_page():
    error = None

    if request.method == "POST":
        query = request.form.get("query", "gaming").strip()
        maximum = int(request.form.get("max_results", 10))
        minimum = int(request.form.get("min_views", 10000))

        if not query or not 1 <= maximum <= 50 or minimum < 0:
            error = "Invalid search settings."
        else:
            try:
                discover_videos(query, maximum, minimum)
            except Exception as exc:
                error = str(exc)

    results = read_json(RESULTS, [])
    exclusions = read_json(EXCLUSIONS, {})

    return render_template_string(
        PAGE,
        results=results[-50:][::-1],
        exclusions=exclusions,
        error=error
    )


@discovery_routes.route("/creator-exclude", methods=["POST"])
def exclude_creator():
    creator_id = request.form.get("creator_id", "").strip()
    creator_name = request.form.get("creator_name", "").strip()

    if not creator_id:
        return "Creator ID required.", 400

    exclusions = read_json(EXCLUSIONS, {})

    exclusions[creator_id] = {
        "name": creator_name,
        "excluded": True
    }

    save_json(EXCLUSIONS, exclusions)

    return redirect("/discover")
