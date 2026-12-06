# Operation McDonald Mobile — Multi-Source Data Intelligence Roadmap

## Mission

Build a modular research and learning system that can discover, evaluate, ingest, normalize, and learn from many relevant datasets and permitted APIs. The objective is better highlight candidate ranking for creator-authorized videos—not indiscriminate collection or a promise of virality.

## Important distinction

A dataset catalog may index millions of datasets, but that does not mean every dataset is relevant, reusable, or safe to ingest. We will measure useful, validated sources and data quality rather than chase a raw count of databases.

## Data-source families

### 1. Video discovery and public performance metadata
- YouTube Data API: public video/channel metadata and permitted discovery workflows.
- YouTube Analytics API: read-only performance data for the user's own authorized channel.
- Other platform APIs only when their current terms and approved access permit the intended use.

### 2. Speech and audio research datasets
- Search Hugging Face Datasets, Zenodo, OpenML, and research repositories for licensed speech, sound-event, emotion/prosody, and audio-event datasets.
- Record each dataset's exact license, provenance, intended use, language, sampling rate, annotation schema, and restrictions before use.
- Do not assume that publicly downloadable audio grants rights to train on it or republish it.

### 3. Video and visual research datasets
- Search curated computer-vision and video datasets for scene boundaries, action/event recognition, shot changes, and visual activity.
- Prefer documented research releases with explicit reuse terms and stable versions.
- Do not download or process third-party creator videos unless the project has permission or another valid right to do so.

### 4. General dataset discovery catalogs
Initial discovery adapters to evaluate:
- Hugging Face Datasets
- Kaggle Datasets (respect dataset-specific licenses and platform terms)
- OpenML
- Zenodo
- Data.gov / CKAN-compatible public catalogs
- AWS Registry of Open Data
- Google Dataset Search (discovery/indexing, not a universal data API)
- UCI Machine Learning Repository
- Figshare / Dataverse where useful

These are discovery gateways, not blanket permissions. Every individual dataset must pass review.

### 5. First-party learning data
- User's Good pick / Poor pick feedback.
- Human-reviewed candidate timestamps and clip-quality labels.
- Own-channel Analytics outcomes where available and authorized.
- Controlled experiment results (hook, pacing, caption style, clip length, topic).
This is the most directly relevant signal for personalizing the ranking model.

## Architecture

1. **Source registry** — source ID, provider, endpoint/catalog URL, source type, access method, auth requirement, terms URL, license, rate limits, last checked, status.
2. **Discovery adapters** — search catalog metadata without automatically downloading every result.
3. **Eligibility gate** — reject unknown, incompatible, revoked, or prohibited licenses; require human approval for ambiguous terms.
4. **Ingestion adapters** — source-specific clients with retries, rate limits, checkpoints, and clear opt-in.
5. **Normalization** — common dataset manifest and stable IDs; retain original source metadata and version.
6. **Deduplication and quality checks** — hashes, duplicate detection, missingness, schema validation, provenance, stale-data checks.
7. **Local data store** — SQLite for manifests/jobs and JSONL or Parquet for records; keep large media out of the phone's storage unless explicitly needed.
8. **Feature extraction** — silence, loudness/energy, speech timing, scene changes, transcript structure (when lawful), pacing, and human labels.
9. **Learning and evaluation** — train only on eligible labeled data; split by creator/video/time to reduce leakage; compare against simple baselines.
10. **Feedback loop** — compare rankings with human selections and authorized channel outcomes; track precision@k and other measurable ranking metrics.

## Mobile constraints

The Android/Termux phone should orchestrate small metadata jobs, run lightweight FFmpeg analysis, and checkpoint results. It should not attempt to download or hold thousands of large datasets locally. Large model training or large-scale media processing may require a separate computer or approved cloud compute later.

## Phased implementation

### Phase 1 — Registry and governance
Create a machine-readable source registry and dataset manifest. Add license/provenance checks, deduplication IDs, and source status. No bulk downloads.

### Phase 2 — High-value discovery
Start with a small set of relevant catalogs and search for datasets in:
- speech activity and speech timing
- audio event / loudness / prosody
- scene boundary and video event recognition
- short-form engagement and retention research
Only retain candidates with clear provenance and usable terms.

### Phase 3 — First-party feedback
Join reviewed clip candidates to Good/Poor feedback and, where available, the user's own authorized Analytics outcomes. This is the core personalized learning dataset.

### Phase 4 — Stronger clip intelligence
Add real audio-energy measurements, speech segmentation/transcription where compatible, and improved visual signals. Keep transparent component scores and human review.

### Phase 5 — Model training and evaluation
Only after sufficient clean labels exist, train and evaluate a model. Keep held-out creator/video/time splits, compare against baseline heuristics, and report uncertainty. Do not call metadata collection "model training."

## Non-negotiable safeguards

- No credential harvesting, access-control bypass, private database access, or scraping behind logins.
- No unauthorized downloading of creator videos.
- No Reddit user-generated content for ML training unless the applicable rights holders and platform terms expressly permit it.
- Respect API quotas, rate limits, robots/terms where applicable, and takedown or deletion requirements.
- Never commit API keys, OAuth secrets, tokens, private user data, raw videos, or generated clips to GitHub.
- Store source URL, provider, retrieval date, dataset version, license, and processing history with every imported record.
- A dataset's presence in a public catalog is not proof of permission to use it.

## Success metrics

- Number of validated, relevant datasets (not just discovered links).
- Percentage with confirmed license and provenance.
- Ingestion success and duplicate rate.
- Label volume and label agreement.
- Candidate ranking precision@k against human review.
- Improvement over the current FFmpeg heuristic baseline on held-out videos.
- Performance, battery, storage, and API quota usage on Android.

## Current baseline

The current `intelligence/clip_intelligence.py` module uses FFmpeg silence detection and scene-change counts. Its score is a transparent heuristic, not a trained model or virality prediction. The existing `train_scout.py` collects a limited amount of public YouTube metadata; it does not train a predictive model.


## Implementation update — Dataset Discovery Engine v1

Implemented in the repository:
- `intelligence/dataset_discovery.py`: standard-library-only metadata discovery CLI.
- `config/dataset_sources.json`: source registry with three active adapters (Hugging Face, Zenodo, Data.gov CKAN) and planned source entries.
- `tests/test_dataset_discovery.py`: unit tests for conservative license classification, relevance scoring, stable IDs, and active-source boundaries.
- Local SQLite metadata registry at `data/dataset_registry.sqlite3` (created on first run; ignored local data).

The first release is deliberately metadata-only. It does not fetch dataset payload files. The license classifier is a triage aid, not legal approval. All imported records still require source-level review.
