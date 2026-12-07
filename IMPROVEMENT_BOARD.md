# Operation McDonald Mobile — Improvement Board

Last updated: 2026-12-07

This board is the source of truth for the mobile edition roadmap. Changes are implemented directly in this GitHub repository. Local datasets, API keys, OAuth tokens, source videos, and rendered clips remain on the user's device and are not committed.

## Completed in this GitHub pass

- [x] Upgrade Scout Brain ranking with a 0–1000 trend rating derived from its explainable 0–100 heuristic.
- [x] Add a human-review recommendation for each candidate: collect more data, stale/low confidence, priority review, promising review, or monitor.
- [x] Add overall and within-topic ranks to candidates.
- [x] Add median trend ratings to topic summaries.
- [x] Show trend rating, review priority, and topic rank on the Scout Intelligence dashboard.
- [x] Add regression tests for trend-rating bounds, ranks, review labels, and topic summaries.

## Completed reliability work — 2026-12-07

- [x] Add exclusive uploader process locking to prevent concurrent workers from processing the same queue.
- [x] Atomically persist upload queue and state JSON.
- [x] Retry transient resumable-upload chunk failures on the same upload session with exponential backoff and Retry-After support.
- [x] Persist upload attempts, timestamps, successful YouTube IDs, and final states.
- [x] Prevent already-uploaded queue items from being selected again.
- [x] Quarantine interrupted or ambiguous uploads as `needs_review` rather than risking a duplicate upload.
- [x] Add uploader reliability tests and run them in GitHub Actions on Python 3.11 and 3.14.
- [x] Document manual YouTube Studio verification for uncertain upload outcomes.

## Completed upload control center — 2026-12-07

- [x] Add dashboard status counts for pending, uploading, uploaded, failed, and needs-review items.
- [x] Show attempt count, last attempt, upload timestamp, error details, and YouTube video link.
- [x] Add manual retry for definite failures while preserving rights, approval, and privacy fields.
- [x] Require explicit YouTube Studio verification before retrying an ambiguous upload.
- [x] Preserve retry compatibility for legacy queue items marked `error`.
- [x] Add route tests for status display, retry gates, rights checks, and duplicate-safe history.

## Completed ranked clip production — 2026-12-07

- [x] Replace evenly spaced clip extraction with ranked windows from local FFmpeg silence and scene-change analysis.
- [x] Select the highest-scoring non-overlapping candidate windows and render them as 1080×1920 H.264/AAC MP4 files.
- [x] Preserve the full source frame with fit-and-pad framing rather than cropping off edges.
- [x] Probe each render and require valid duration and exact 9:16 output dimensions before accepting it.
- [x] Automatically submit completed authorized renders to Clip Approval Studio with the source upload's rights confirmation and a local permission-reference ID.
- [x] Keep review, private upload approval, and public publishing as separate human-controlled steps.
- [x] Add tests for candidate ranking, overlap avoidance, limits, rendering orchestration, and source validation.

## Next implementation queue

### P0 — Verify and harden
- [ ] Run the complete Python compile and unittest suite in a clean environment.
- [ ] Verify the Scout dashboard renders when the report is absent, empty, old-format, or populated.
- [ ] Verify existing collector checkpoints and JSONL data remain backward compatible.
- [ ] Keep all credentials, local datasets, analytics exports, uploads, and outputs excluded from Git.

### P1 — Connect intelligence to local clip selection
- [x] Add a local-media candidate manifest generated only from user-owned or explicitly authorized source files.
- [x] Rank candidate windows using silence/dead-air, scene activity, and duration; human review labels remain a future scoring input.
- [ ] Keep the five strongest non-overlapping candidate windows per source as suggestions, not automatic publishing decisions.
- [x] Require the upload form's explicit ownership/permission confirmation before local analysis and rendering.
- [ ] Show source filename, timestamps, quality components, and review status in a dedicated production-job detail view.

### P2 — Better creative intelligence
- [ ] Add optional speech transcription for authorized local files, with timestamps and a graceful no-transcription fallback.
- [ ] Add human labels for hook clarity, stakes, escalation, payoff, context independence, and originality.
- [ ] Keep audio/visual heuristic scores separate from creative/editorial scores.
- [ ] Add caption review and vertical-safe-area quality checks.

### P3 — First-party performance feedback
- [ ] Continue using explicit, read-only sync of the user's own YouTube Analytics.
- [ ] Match outcomes only by exact video ID and reporting window.
- [ ] Track viewed-vs-swiped-away, average view duration/percentage, shares, subscribers gained, and revenue only when the API returns them.
- [ ] Build a minimum-sample, time-aware evaluation set before fitting any predictive model.
- [ ] Compare model results with the current baseline and retain a holdout set.

### P4 — Operations and monetization readiness
- [ ] Add an exportable pre-publish checklist for rights, originality, music, privacy, advertiser suitability, captions, and human approval.
- [ ] Add dashboard controls for safely retrying failed uploads after explicit YouTube Studio verification.
- [ ] Add job cancellation and persistent recovery for media-processing jobs.
- [ ] Add performance summaries by category and content format.
- [ ] Never auto-publish or treat a public discovery result as permission to use footage.

## Scoring contract

- Brain score: explainable heuristic from 0 to 100.
- Trend rating: brain score rescaled to 0–1000; it is not a probability, forecast, or guarantee of virality.
- Recommendation: prioritizes human review only; it never grants rights or bypasses policy checks.
- Public third-party metadata cannot reveal retention, viewed-vs-swiped-away, or audience satisfaction.
- A trained predictive model requires sufficient labeled examples and first-party outcomes, plus a separate holdout evaluation.

## Current implementation notes

Scout Brain currently uses view velocity (35%), engagement rate (25%), observed growth acceleration (25%), and snapshot confidence/freshness (15%). A single snapshot cannot establish observed acceleration and is labeled as needing more data. Topic comparisons are provisional and should not be treated as causal.

The local clip analyzer uses FFmpeg silence and scene-change signals. It does not understand speech, jokes, story context, or emotional payoff. Human review remains required.

## 2026-12-06 — Million-view Shorts discovery

- [x] Add user-triggered discovery across Minecraft, Fortnite, GTA, and viral entertainment.
- [x] Enforce a 1,000,000-view minimum and 180-second maximum duration for short-form candidates.
- [x] Persist candidates locally and deduplicate by YouTube video ID.
- [x] Add manual approve/reject controls; approval never grants rights or publishing eligibility.
- [ ] Verify GitHub Actions and run the full test suite before merging.
- [ ] Consider a scheduled monitor only after measuring YouTube API quota use and adding a configurable cadence.

## Completed clip approval studio — 2026-12-07

- [x] List rendered local clips from outputs/ and provide browser previews.
- [x] Require a rights confirmation and permission record reference before review.
- [x] Add guarded approve/reject editorial review states.
- [x] Allow reviewed clips to become private, unapproved upload drafts with editable metadata.
- [x] Preserve the separate Upload Control Center approval gate and public-publishing lock.
- [x] Add service and dashboard tests for rights gates, transitions, preview path safety, and end-to-end draft creation.
