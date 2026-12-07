# Competitor Intelligence: AI Clipping Benchmark

Research snapshot: 2026-12-07
Purpose: translate publicly documented competitor capabilities into an original, rights-aware roadmap for Operation McDonald. This is product research, not reverse engineering. Do not scrape behind logins, bypass controls, copy proprietary models, or ingest competitor customer content.

## Sources reviewed

- OpusClip pricing/features: https://www.opus.pro/pricing
- OpusClip public mobile feature description: https://play.google.com/store/apps/details?id=pro.opus.clip
- Klap workflow (updated 2026-11-04): https://klap.app/how-it-works
- Klap API docs: https://docs.klap.app/
- Klap mobile feature description: https://play.google.com/store/apps/details?id=app.klap
- Vizard product site: https://vizard.ai/
- Vizard mobile feature description: https://apps.apple.com/us/app/vizard-ai-video-clip-maker/id6748490660
- Riverside Magic Clips help: https://support.riverside.com/hc/en-us/articles/12124048765981-About-Magic-Clips
- Riverside AI tools overview: https://support.riverside.com/hc/en-us/articles/13315511579037-AI-Tools-Overview
- Riverside Clipper agent: https://support.riverside.com/hc/en-us/articles/39993595164701-AI-Clipper-agent
- Descript features: https://www.descript.com/features

## Publicly documented capability observations

### OpusClip
- AI clipping and a Virality Score.
- AI animated captions and multilingual support.
- Filler and silence removal.
- AI hooks and prompt/refinement workflows in higher tiers.
- Reframing across aspect ratios, subject/object tracking, genre-specific reframing, dynamic layouts, gameplay/screenshare layouts, and text/timeline editing are listed in its plan comparison.
- AI B-roll and speech enhancement are also listed.
- Treat plan availability as changeable; verify current pricing/features before making purchasing decisions.

### Klap
- Transcript-first highlight selection: moments should make sense independently, get to the point quickly, resolve rather than cut off mid-sentence, and avoid intros/filler/tangents/sponsor messages.
- Prompt-guided clip selection (e.g. funny moments, stories, takeaways, surprising facts).
- Per-clip virality score with explanation.
- Active-speaker reframing, animated captions, titles/descriptions, transcript-based trimming.
- Public API; 99+ language support is claimed in its docs/product pages.
- Public docs describe support for gaming and sports commentary as well as podcasts, interviews, webinars and tutorials.

### Vizard
- AI-generated short clips, text/transcript editing, caption translation, aspect-ratio changes, timeline editing, brand templates and collaboration.
- Public app description mentions topic-based editing, silence removal, captions with keyword emphasis, clip scores and explanations. Availability may differ between app and web product.

### Riverside
- Magic Clips: highlight selection, pacing, animated captions and editable output.
- Configurable duration, speaker focus and topic keywords in its help documentation.
- Clip scores rank clips within a generated batch; score is relative to that batch, not a calibrated probability of virality.
- Additional tools include removing pauses/filler, AI layouts, audio cleanup, hooks, B-roll and an AI Clipper agent.

### Descript
- Transcript-based editing, transcription, AI co-editor workflows, recording, editing and repurposing.
- Useful benchmark for a text-first editing experience and transcript-linked timeline.

## Product lessons for Operation McDonald

1. Selection must be semantic, not just silence/scene heuristics. Build timestamped transcription, speaker turns, topic segmentation, event detection and narrative structure.
2. Every candidate needs a standalone-context test: does it make sense to a viewer who did not see the source?
3. Detect hook, setup, escalation, payoff and resolution. Avoid clips that begin after necessary context or end before the payoff.
4. Support prompt-conditioned discovery (e.g. "funniest squad interaction", "clutch comeback", "unexpected twist") while grounding every selected segment in actual source timestamps.
5. Explain every score with evidence and uncertainty. A score is a ranking aid, not a guarantee of views.
6. Build creator-controlled reframing: active speaker/face tracking where appropriate, gameplay/screen-share layouts, safe zones and manual correction.
7. Add accurate transcript-linked captions, word highlighting, style presets, multilingual transcription/translation only with quality checks.
8. Make silence/filler removal conservative and context-aware; do not cut pauses that create suspense or comedic timing.
9. Use brand presets, titles/descriptions, batch review, export profiles and eventually scheduling integrations.
10. Keep an editor in the loop. Manual correction and approval are essential, especially before publishing.

## Proposed original architecture

### Stage A — ingest and rights gate
- Accept local uploads or creator-authorized source integrations.
- Store source owner, authorization evidence reference, allowed uses, expiry and restrictions.
- Block processing/publishing when rights status is missing, expired or outside the permitted scope.
- Do not download third-party videos simply because they are publicly viewable.

### Stage B — multimodal analysis
- Audio transcription with word-level timestamps and language detection.
- Speaker diarization where feasible.
- Audio events, laughter, emphasis, pauses and speech/music separation.
- Video scene boundaries, face/person tracking, gameplay HUD/screen regions and visual event cues.
- Align audio/video/transcript into one timeline.
- Topic segmentation and context windows.

### Stage C — semantic candidate generation
Generate candidate windows around meaningful events, not only fixed sliding windows:
- hook / premise
- question or conflict
- funny or surprising moment
- skill / clutch / reveal
- escalation / reversal
- payoff / resolution
- self-contained explanation

Candidate boundaries must preserve enough context and must not fabricate or reorder speech.

### Stage D — scoring (initial interpretable model)
Maintain separate 0–100 subscores; calibrate only after enough labeled examples:
- Hook and opening clarity: 20%
- Standalone context and comprehension: 15%
- Narrative progression / pacing: 15%
- Payoff / resolution: 15%
- Emotional or entertainment signal: 10%
- Audio and caption quality: 10%
- Visual clarity / framing: 5%
- Audience and niche fit: 10%

This is an initial product hypothesis, not a trained or validated model. Keep rights, originality, privacy and advertiser-suitability as hard gates outside the weighted score.

### Stage E — edit and export
- 9:16, 1:1 and 16:9 presets.
- Face/active-speaker reframing plus gameplay/screen-share layouts.
- Transcript-synced captions with safe-zone checks and manual correction.
- Conservative silence/filler removal, audio leveling and optional licensed music.
- Titles and descriptions grounded in the actual clip; no invented claims.
- Human review queue before publication.

### Stage F — learning from outcomes
- Record user labels: keep/reject, edit boundaries, hook quality, payoff quality, caption/crop corrections.
- For the user's own channel, collect authorized YouTube Analytics outcomes: shown in feed, viewed vs swiped away, engaged views, average view duration, average percentage viewed, retention, likes, comments, shares, subscribers gained and revenue when available.
- Compare within niche, format, channel baseline and upload-age cohorts.
- Train on authorized footage/features and labels; use train/validation/test splits by source video and time to prevent leakage.
- Keep a holdout set; track calibration, precision@k, pairwise ranking accuracy and human acceptance rate.
- Never label third-party public view counts as retention. Public metadata is a weak discovery signal only.

## Category-specific feature profiles

- Fortnite: clutch context, remaining players/stakes, combat or movement event, squad dialogue, win/fail payoff, HUD visibility.
- GTA: roleplay conflict, mission/heist/stunt progression, NPC/player surprise, scenario comprehension, advertiser suitability.
- Minecraft: challenge objective, visible build/progression, survival risk, rare discovery, before/after payoff.
- Original storytelling: premise clarity, escalating details, character/context continuity, reveal, resolution. Use original or explicitly licensed stories; do not scrape Reddit posts/comments or train on them without required rights and approvals.

## Reliability and evaluation
- Preserve current Scout metadata collector as a discovery component, not the clip intelligence model.
- Keep FFmpeg silence/scene analysis as low-level features, not a virality predictor.
- Process locally authorized footage and checkpoint results.
- Log model version, feature version, scoring rationale and rights-gate outcome for every candidate.
- Test on unseen source videos; compare against human editors and a simple baseline.
- Never claim superiority to competitors without a repeatable head-to-head benchmark on the same authorized source videos and a predeclared rubric.

## First implementation milestones
1. Transcript + word timestamps + speaker turns.
2. Semantic segment and candidate generation with prompt filters.
3. Explainable hook/context/payoff ranking.
4. Transcript-linked captions and active-speaker/gameplay reframing.
5. Review UI with keep/reject/edit feedback.
6. YouTube Analytics outcome ingestion and offline model evaluation.
