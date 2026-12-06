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
- OAuth credentials, API keys, tokens, uploaded videos, and generated clips must remain local and must not be committed to GitHub.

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

Analytics are for the user's own authorized channel, not competitor channels. Recent reporting dates may be delayed. Estimated revenue is not a guaranteed payout. The app does not upload, edit, or delete YouTube content.

This is the first outcome-feedback foundation for Scout. It does not yet automatically join analytics rows to Scout candidate records, train a predictive model, or infer monetization eligibility.

## Notes
This is the initial repository foundation. The clipper creates short vertical excerpts from locally uploaded, authorized source files. Advanced speech-based highlight ranking and caption transcription are follow-on features, not yet implemented.


## 10-hour AI Scout research run

The repository includes `train_scout.py`, a Termux research collector for four topic groups: Minecraft, Reddit story-time videos, Fortnite, and GTA. It searches recent (last 30 days), short-duration YouTube videos, gathers public metadata (views, likes, comments, upload date, and duration), calculates views-per-hour and engagement signals, and saves a local JSONL dataset plus a topic profile.

Start the app's dashboard once to save your YouTube API key locally, then in Termux run:

```bash
cd ~/OperationMcDonaldMobile
python train_scout.py
```

The run lasts up to 10 hours and checks the topic groups hourly. Keep Termux running; Android may stop background work, so disable battery optimization for Termux if needed. If installed, `termux-wake-lock` can help keep the device awake (run `termux-wake-lock` in a separate Termux session before starting).

Outputs are local only: `data/scout_training_data.jsonl` and `data/scout_topic_profile.json`. They are ignored by Git and never include API credentials. The collector uses YouTube Data API search quota (roughly 800 units per full hourly round with these eight queries; actual use may vary) and can stop early if quota or connectivity fails.

**Important:** This is a 10-hour research/data-collection run, not a guarantee of a trained machine-learning model. It collects examples and calibrates observable topic momentum; a true personalized model needs enough labeled Good pick/Poor pick feedback. YouTube's API does not provide reliable vertical-orientation data or authoritative live player counts for Fortnite/GTA, so the collector uses recent upload activity, views-per-hour, and engagement as public interest proxies. It does not download videos or bypass creator permissions.


## Reliability and entertainment research

The 10-hour collector now supports append-only data checkpoints, atomic progress files, a log, temporary-network retries, a single-run lock, stale-lock recovery, and resume without duplicating already-recorded video/topic pairs. It caps itself at 80 YouTube search requests per run to leave quota room for interactive searches. YouTube quota allocations and request buckets can change; check the current Google Cloud quota page before running.

Before a long run on Android:
1. Open Android Settings → Apps → Termux → Battery and set battery use to **Unrestricted** (wording varies by device).
2. In Termux, run `termux-wake-lock` before starting the collector. This helps prevent sleep but does not guarantee Android will never stop the process.
3. Run `python train_scout.py`. Keep Termux available and check `data/scout_training.log` and `data/scout_topic_profile.json` for progress.
4. If Termux or the phone restarts, open Termux and run the same command again. The collector resumes from saved records and avoids duplicate video/topic rows. Do not delete the local data folder if you want to resume.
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
