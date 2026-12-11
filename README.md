# Operation McDonald Mobile

A Flask-based Android/Termux dashboard for managing authorized YouTube research and video clipping.

## Current starter features
- Mobile-friendly dashboard
- YouTube Data API v3 public video search
- Google OAuth connection flow for the account's YouTube channel
- Read-only YouTube Analytics dashboard for the connected channel (video-level performance and estimated revenue where eligible)
- Local upload of videos you own or are explicitly authorized to edit
- FFmpeg-based vertical clip creation
- Background job status and clip listing

## Important boundaries
- YouTube Data API does not provide a video-download endpoint. Search results are metadata, not downloadable media.
- Only upload or process video files you own or have permission to edit. Do not use this app to bypass platform restrictions or download videos without authorization.
- OAuth credentials, API keys, tokens, uploaded videos, and generated clips must remain local and must not be committed to GitHub. The Flask session-signing key is generated randomly on first launch and persisted in the ignored `config/flask_secret_key` file; set `FLASK_SECRET_KEY` to override it in a managed deployment. Do not expose the local development server to the public internet.

## Install in Termux
```bash
pkg update -y
pkg install python ffmpeg -y
python -m pip install -r requirements.txt
termux-setup-storage
```

Clone the repository:
```bash
cd ~
git clone https://github.com/destinyjohnson7077-web/Oporation-mcdonald-mobile.git OperationMcDonaldMobile
cd OperationMcDonaldMobile
```

Create a local `client_secret.json` from a Google Cloud OAuth **Web application** credential. Keep it out of GitHub. The OAuth redirect URI must match the callback configured in Google Cloud. For local Termux use, configure:
`http://localhost:5000/oauth2callback`

Run:
```bash
python app.py
```
Open `http://127.0.0.1:5000` in your phone browser.

## Configure YouTube search
Start the app and paste your existing YouTube Data API v3 key into the **YouTube API key** section on the dashboard. The app verifies the key before saving it to `config/youtube_api_key` on your device. That path is ignored by Git and is never committed to this repository.

For a key used by a local Termux app, set Google Cloud **Application restrictions** to **None** and keep **API restrictions** limited to **YouTube Data API v3**. If Google reports that the API is disabled, enable YouTube Data API v3 in the same Google Cloud project that owns the key. Never paste API keys, OAuth client secrets, or access tokens into GitHub or chat.

## Video discovery ranking and feedback
Search results are enriched with public view, like, comment, and duration metadata, then ranked with a transparent 100-point discovery score. The initial score favors engagement, meaningful view counts, and short-form-friendly durations. Videos up to 180 seconds are labeled **Short-form candidate**; the YouTube Data API does not expose reliable frame orientation here, so this is not a guarantee that a video is a vertical YouTube Short.

Use **Good pick** and **Poor pick** on search results to save feedback locally. These labels create a training dataset for later personalization; the current score is a heuristic, not a trained AI model yet. Feedback is stored in ignored `data/ai_feedback.json` and is never committed to GitHub. Search results remain discovery metadata: only use footage you own or have permission to edit.

## Clip Pool
Search results can be added to the local Clip Pool from the dashboard. New entries start as **Permission required**. Confirm that you have editing permission from the creator or rightsholder before marking an entry authorized. An authorized entry still requires you to provide the authorized source video file in the clip-creation form; YouTube search metadata is not downloadable footage.

The pool is stored locally in `data/clip_pool.json`, which is ignored by Git. You can remove individual videos or flag and remove a creator; flagged creators are blocked from being added again on that device.

## Channel Intelligence and analytics

The dashboard includes a Channel Intelligence page at `/analytics`. It requests read-only YouTube Analytics access for the connected channel and displays up to 25 videos over the last 28 reporting days, including views, engaged views, average view duration, average percentage viewed, watch time, likes, comments, shares, subscribers gained, and estimated revenue where the channel and account are eligible.

After updating the app, reconnect YouTube from the dashboard and approve the additional read-only Analytics permissions. The OAuth scopes include `yt-analytics.readonly` and `yt-analytics-monetary.readonly`; the latter is needed for estimated revenue. If Google reports insufficient permissions, reconnect and consent again. If the Analytics API is unavailable or the channel has no reportable data yet, the page displays the returned error or an empty-state message.

Analytics are for the user's own authorized channel, not competitor channels. Recent reporting dates may be delayed. Estimated revenue is not a guaranteed payout. The analytics dashboard does not edit or delete existing YouTube content. A separate guarded uploader can publish local files only after explicit approval and rights confirmation; see the Viral Voltage publishing section below.

The Channel Intelligence page includes an explicit **Sync my channel analytics locally** action. It paginates through video-level rows (200 per API page) for the authenticated channel over the latest 28 available reporting days (ending two days before the current date), then upserts normalized records by video ID and reporting window into `data/channel_video_analytics.jsonl`. This file is ignored by Git and remains on the device. Sync is user-triggered; Scout does not silently collect account analytics. These first-party records are kept separate from public competitor snapshots. Scout Intelligence now displays an outcome row only when a public Scout candidate's exact video ID matches a saved first-party analytics record; it uses the newest synced record for that video. No fuzzy matching, competitor outcome inference, predictive model training, or monetization-eligibility inference is performed. The dashboard also groups matched first-party outcomes into fixed Scout score bands and reports median views, engaged views, and average viewed percentage. Bands with fewer than five matched videos are explicitly labeled small samples; this is descriptive calibration only, not model training.

## Run the test suite

From the repository root, install the project requirements and run:

```bash
python -m pip install -r requirements.txt
python -m compileall -q app.py train_scout.py intelligence tests
python -m unittest discover -s tests -v
```

The Scout Brain tests use temporary sample snapshots; they do not call YouTube, need an API key, or alter your saved Scout dataset. Dashboard smoke tests render the local Flask pages without connecting to Google.

## Notes
This is the initial repository foundation. The clipper creates short vertical excerpts from locally uploaded, authorized source files. Advanced speech-based highlight ranking and caption transcription are follow-on features, not yet implemented.


## 12-hour AI Scout overnight learning run

The repository includes `train_scout.py`, a resumable 12-hour research and feature-collection run for Minecraft, storytime-topic searches, Fortnite, and GTA. It samples public YouTube video metadata hourly, including views, likes, comments, duration, upload age, views-per-hour, engagement rate, and changes in views/likes/comments since the previous snapshot. It rotates the two search phrases per topic group to keep the planned run within a conservative API request cap.

At startup, it also scans up to 20 locally rendered clips in `outputs/` (if present) using the existing FFmpeg clip-intelligence module. It records silence/scene-change signals and candidate timestamps in a separate local feature file. It does not download or watch arbitrary YouTube videos, and it does not analyze files outside the app's local `outputs/` folder.

Start the app dashboard once to save your YouTube Data API v3 key locally. Then run:

```bash
cd ~/OperationMcDonaldMobile-Git
termux-wake-lock
nohup python train_scout.py > data/scout_console.log 2>&1 &
```

The `nohup` command lets the process continue after you close the terminal session, while `termux-wake-lock` helps prevent the phone from sleeping. Android battery restrictions can still stop Termux; set Termux battery use to **Unrestricted** in Android Settings. This is best-effort background operation, not a guarantee. Keep the phone charged and connected to Wi-Fi.

Check progress with:

```bash
tail -n 30 data/scout_training.log
cat data/scout_topic_profile.json
```

Open the live video-by-video status page in the app at `http://127.0.0.1:5000/scout-status`, or use the **Open Scout Video Status** shortcut on the dashboard. It refreshes every 30 seconds and displays the latest saved public metrics, snapshot deltas, topic status, and run checkpoint. The refresh is for viewing saved data; YouTube metrics are sampled on each successful collector round, not continuously.

The collector logs safe YouTube API error reasons and messages without logging request URLs or API keys. It checkpoints topic-level progress after each search and writes periodic five-minute heartbeat messages while waiting between hourly metric rounds. Global credential/quota configuration failures stop safely; transient network/server failures are retried.

Outputs stay local and are ignored by Git:
- `data/scout_training_data.jsonl` — hourly public-metric snapshots and changes.
- `data/clip_feature_training.jsonl` — FFmpeg features from local rendered clips.
- `data/scout_topic_profile.json` — checkpoint and run status.
- `data/scout_intelligence.json` — explainable candidate rankings and provisional topic summaries.
- `data/scout_training.log` and `data/scout_console.log` — run logs.

After each completed collection round, Scout Brain refreshes an explainable metadata ranking report at `data/scout_intelligence.json`. Open `/scout-intelligence` in the mobile dashboard to compare provisional topic summaries and inspect top-ranked public-metadata candidates. The ranking combines view velocity (35%), engagement rate (25%), observed snapshot momentum (25%), and snapshot confidence/freshness (15%). A single snapshot cannot establish momentum and receives a neutral momentum component. These are heuristic discovery rankings, not trained predictions or rights checks.

The collector caps itself at 60 YouTube search requests (four per hourly round, up to 15 rounds) to preserve API quota. It may stop early if quota, connectivity, or Android process limits intervene. If interrupted, run the same command again; it resumes from the saved metric history and avoids duplicate snapshots within a round. To stop it, use `pkill -f train_scout.py`, then release the wake lock with `termux-wake-unlock`.

**Important:** This is an overnight data-collection and feature-extraction run, not proof that a predictive AI model has trained. Public YouTube API data does not provide arbitrary-video audience retention, dislikes, or live concurrent viewers. Retention, average view duration, shares, subscribers gained, and estimated revenue can be collected only from the user's own authorized YouTube Analytics account, when OAuth permissions and reporting data are available. FFmpeg features are transparent heuristics; human labels and sufficient first-party outcome data are still required before training and evaluating a model. The "Reddit stories" category is a YouTube topic search only; no Reddit posts or comments are collected.

## Reliability and entertainment research

The 12-hour Scout collector supports append-only metric snapshots, view/like/comment deltas, atomic progress files, a log, temporary-network retries, a single-run lock, stale-lock recovery, and resume from the latest saved snapshot. It caps itself at 60 YouTube search requests per run to leave quota room for interactive searches. YouTube quota allocations and request buckets can change; check the current Google Cloud quota page before running.

Before a long run on Android:
1. Open Android Settings → Apps → Termux → Battery and set battery use to **Unrestricted** (wording varies by device).
2. In Termux, run `termux-wake-lock` before starting the collector. This helps prevent sleep but does not guarantee Android will never stop the process.
3. Start the background run with `nohup python train_scout.py > data/scout_console.log 2>&1 &`. Check `data/scout_training.log` and `data/scout_topic_profile.json` for progress.
4. If Termux or the phone restarts, open Termux and run the same background command again. The collector resumes from saved metric history. Do not delete the local data folder if you want to resume.
5. When finished, release the wake lock with `termux-wake-unlock`.

Read `GRABBY_ENTERTAINMENT_RESEARCH.md` for the topic map, clip-quality signals, scoring roadmap, platform metric limitations, and compliance guidance.

### Reddit data boundary

Reddit's current policies require approval for Reddit API data access and prohibit AI/ML training on Reddit data without express written permission from the relevant rightsholders. This project therefore treats "Reddit stories" as a topic category only; it does not scrape Reddit posts/comments or use them as training examples. Use original scripts, licensed submissions, or creator-authorized story material instead.


## Monetization and attention engineering

See `MONETIZATION_AND_ATTENTION_ENGINEERING.md` for the monetization strategy, YPP eligibility distinctions, reused-content and originality gates, category-specific editorial playbooks, AI scoring architecture, analytics plan, controlled experiments, and pre-publish go/no-go checklist.

The app's existing discovery score is not a prediction of monetization eligibility or revenue. Rights clearance, substantial original contribution, advertiser suitability, and human review are mandatory separate checks. Never forecast revenue from views alone.


## Multi-source dataset discovery registry

The metadata-only discovery engine searches three public catalog APIs: Hugging Face Datasets, Zenodo, and Data.gov's CKAN catalog. It stores normalized records in a local SQLite database at `data/dataset_registry.sqlite3`, deduplicates by stable source identity, tracks the reported license and a conservative review status, and can export a JSON metadata index.

Run from the repository root:

```bash
python intelligence/dataset_discovery.py search "speech emotion recognition" --limit 25
python intelligence/dataset_discovery.py stats
python intelligence/dataset_discovery.py export
```

You can search a specific provider with `--providers huggingface zenodo`. Each provider returns at most 100 metadata records per query. The engine does not download dataset files, bypass gated access, or declare a dataset approved for machine-learning use. A license label is only a preliminary signal: review the dataset card, terms, provenance, attribution, privacy restrictions, and intended use before importing anything. Unknown or conditional licenses require manual review.

Source definitions and planned adapters are in `config/dataset_sources.json`. OpenML, Kaggle, and AWS Registry of Open Data are listed as planned sources but are not yet active adapters.


## 1M+ short-form discovery review queue

Open **1M+ Shorts Approval Queue** from the dashboard or visit `/shorts-queue`. The user-triggered discovery search checks Minecraft, Fortnite, GTA, and viral-entertainment queries, then queues candidates with at least 1,000,000 public views and a duration of 1–180 seconds. Results are deduplicated by video ID and saved locally in the ignored `data/shorts_review_queue.json` file.

The YouTube Data API search response does not reliably identify vertical orientation or prove that a result is a YouTube Short. Treat these as short-form candidates and manually inspect the original link. Search is user-triggered to control API quota. Approve/reject only records your editorial review decision; approval does not grant rights, download footage, or make a video eligible for upload. Only content you own or have documented permission to use can move to a separate publishing workflow.


## Scheduled 1M+ Shorts monitor

The dashboard's **Shorts monitor controls** page starts or stops a local Termux monitor. It searches four topics every 12 hours, applying the 1,000,000-view and 180-second filters, then adds only new metadata records to the manual review queue. Four search calls per cycle are approximately 400 YouTube Data API quota units, plus small metadata lookup costs. The YouTube API does not prove vertical format, so manually inspect candidates. The monitor never downloads footage or publishes videos. It runs as a local background process; Android battery controls can still stop it. Keep Termux battery use unrestricted.

## Viral Voltage publishing

The **Viral Voltage upload queue** dashboard lets you select local files inside `outputs/` or `uploads/`, confirm rights, and separately approve a private upload. The `viral_voltage_uploader.py` worker checks every five minutes. Public visibility additionally requires a separate `publish_approved: true` flag; uploads default to private. See `VIRAL_VOLTAGE_AUTO_UPLOAD.md` for setup. The discovery review queue is not connected to the uploader: approving a public video candidate does not download it, transfer rights, or add it to the publishing queue.


## Scout multi-source intelligence expansion

The first source-expansion foundation adds:
- `intelligence/source_registry.py`: source catalog, enable/disable settings, and approval gates.
- `intelligence/scout_database.py`: SQLite storage for source runs, normalized observations, source health, human labels, and model-version metadata.
- `intelligence/connectors/public_sources.py`: metadata-only connectors for GDELT, Bluesky public search, GitHub repository discovery, and Hugging Face dataset discovery.
- `intelligence/scout_scheduler.py`: restartable hourly collector with a one-shot test mode.
- `tests/test_scout_sources.py`: tests for source approval defaults and database upserts.

Run a one-time collection round:
```bash
cd ~/OperationMcDonaldMobile
python -m intelligence.scout_scheduler --once
```

Start recurring hourly collection:
```bash
nohup python -m intelligence.scout_scheduler > data/scout_sources_console.log 2>&1 &
```

View source collection logs:
```bash
tail -n 40 data/scout_sources.log
```

The source scheduler is separate from the existing YouTube collector. Existing YouTube Data API and first-party YouTube Analytics integrations remain in the app. The new connectors store discovery metadata only. They do not download videos, republish social posts, or automatically add external content to model training. Dataset/model licenses and source terms must be reviewed before use.

Reddit, TikTok Research API, Meta Content Library, Google Trends restricted access, and paid third-party data remain disabled. Scout does not spend money or activate restricted sources automatically. Paid-source activation requires an explicit approval process. Public metadata observations are not training labels; use human-reviewed labels and authorized first-party outcomes for model training.

Validate the new code:
```bash
python -m compileall -q intelligence tests
python -m unittest discover -s tests -p 'test_scout_sources.py' -v
```

This is an initial connector foundation, not a guarantee of 24/7 execution on Android. Android battery management may stop Termux; reliable always-on operation may require an external server.


### Scout connector reliability

- GDELT requests use a narrower seven-day gaming query and a small result limit. HTTP 429 responses are persisted as a 15-minute source cooldown; Scout does not immediately retry a rate-limited source.
- Bluesky search uses the documented public AppView host and tries the documented alternate AppView hostname only after HTTP 403. It does not bypass access controls.
- GitHub discovery uses a broader repository query so the API's default AND matching is less restrictive.
- Source failures are stored in SQLite with a persistent `next_allowed_at` timestamp. HTTP 401/403 responses cool down for 24 hours; other failures use capped exponential backoff. A successful run clears the cooldown.
- All external-source observations remain metadata-only and are not automatically eligible for model training.


### Cross-source Scout intelligence

Run `python -m intelligence.cross_source_intelligence` to build `data/scout_source_intelligence.json`, or open `/scout-sources` in the Flask dashboard. The report shows source health, stored metadata coverage, and keyword-matched topic coverage by source. It deliberately does not merge stars, downloads, likes, news mentions, or other unlike metrics into a single trend or virality score. External metadata remains discovery context only and is not automatically eligible for model training or media reuse.


## Facebook Reels auto-upload

The Facebook Reels worker reads the **same** local `data/upload_queue.json` as the YouTube uploader and uses the same `outputs/` and `uploads/` media pool. It maintains separate `facebook_status` fields and `data/facebook_upload_state.json`, so Facebook publishing does not alter YouTube's status or approval.

Facebook needs its own explicit `facebook_approved: true` and `facebook_rights_confirmed: true` flags. Uploads default to a Page Reel **Draft**; public publishing additionally requires `facebook_publish_approved: true`. Credentials are stored locally in ignored `config/facebook_page_id` and `config/facebook_page_access_token` files. See `FACEBOOK_REELS_AUTO_UPLOAD.md` for Meta app permissions, setup, commands, and recovery.

Run the Facebook worker alongside the YouTube worker:

```bash
nohup python facebook_reels_uploader.py --interval 300 > data/facebook_worker.out 2>&1 &
```

The two workers are independent. Facebook upload sessions with uncertain outcomes are quarantined as `needs_review`; check the Page's Reels and drafts before retrying. Validate with:

```bash
python -m unittest discover -s tests -p "test_facebook_reels_uploader.py" -v
```
