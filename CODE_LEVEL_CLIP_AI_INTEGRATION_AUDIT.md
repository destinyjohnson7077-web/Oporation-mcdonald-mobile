# Code-Level Integration Audit: Operation McDonald x Open-Source Clippers

Audit date: 2026-12-07
Repositories inspected: Operation McDonald Mobile, Chopify, AutoClip.

## Executive decision

Do not merge a third-party clipper wholesale into the existing mobile app. Keep Operation McDonald as the orchestration/dashboard/Scout system and build a narrow adapter layer around selected proven components. First prototype Chopify as a separate Windows-side benchmark; port compatible ideas and schemas, not its whole codebase. AutoClip is a useful reference for transcript-first selection and review UX, but its pinned Python support excludes Python 3.13+ and its full environment requires Node for the UI build.

## 1. Current Operation McDonald baseline (source audit)

### intelligence/clip_intelligence.py
- Uses ffprobe/FFmpeg to inspect duration, detect silence and scene-change timestamps, then scores sliding windows from silence ratio and scene rate.
- It is transparent and lightweight, but does not transcribe speech, identify speakers, understand jokes or narrative, inspect semantic visual content, or learn from channel outcomes.
- Its output explicitly labels the score as a heuristic signal score, not a virality prediction.

### train_scout.py
- Collects public YouTube metadata using YouTube Data API search and video details, with topic categories including Minecraft, Reddit stories, Fortnite and GTA.
- It is a trend/discovery collector, not a video-content training pipeline. Public view/like/comment metadata cannot tell us which exact seconds caused retention.
- Continue to keep third-party source media out of the processing pipeline unless permission to edit and publish is documented.

### requirements.txt and .gitignore
- The mobile app currently has a compact Flask/Google API dependency set; avoid introducing large media/ML dependency trees into the Termux server.
- The ignore rules already exclude API credentials, OAuth state, runtime datasets, logs, uploads, outputs and queue state. Preserve and extend these protections before adding transcript/candidate artifacts.

## 2. Chopify: strongest first benchmark

Repository: https://github.com/mehbul/chopify
License: MIT (confirmed in repository LICENSE).
Python: 3.11+; Windows is the primary target. Requires FFmpeg/ffprobe with libx264, AAC and libass.

Observed architecture/features from README and source:
- Local browser Studio and CLI, resumable projects, batch queue, caption editor and SRT export.
- Transcription with sherpa-onnx Parakeet by default and faster-whisper fallback.
- Audio evidence timeline at 1 Hz and cached visual analysis at 2 fps; audio reactions/laughter/impacts and visual motion/scene/UI/faces contribute to discovery.
- Video-type profiles for podcast, gaming, movie, livestream, interview, tutorial and music.
- Candidate discovery is heuristic first; optional Ollama local LLM reranks candidates. Its documentation explicitly says scores are editing suggestions, not guarantees of virality.
- Candidate data and editable segment/render contracts are persisted, which is useful for resumability and human review.

Source-level note: score_clips.py contains lexical cue lists for hooks, shock, humour, controversy, insight and emotion, plus sentence/arc heuristics. This is more advanced than our current FFmpeg-only scorer, but it remains rule-based and can be fooled by words without context. Do not treat its score as trained virality.

Why it fits: MIT license, Windows-first, local workflow, no mandatory cloud provider, broad media workflow and a useful benchmark against our current engine.

Risks: It is a separate app with its own project format and dependency stack. It expects Python 3.11+ and local FFmpeg; its optional LLM requires Ollama. Do not blindly run a remote installer script. Inspect installer and pin a reviewed commit before installation.

## 3. AutoClip: useful second benchmark, not a Termux install

Repository: https://github.com/artbyjazi/autoclip
License: MIT (confirmed in repository LICENSE).
Python constraint from pyproject.toml: >=3.11,<3.13. MediaPipe/reframing dependencies prevent current Python 3.14 Termux use.

Observed design:
- Explicit stages: ingest, prepare, transcribe, highlight selection, reframe, captions and export.
- Supports local Whisper + Ollama or external text-only LLM providers; the README says only transcript text is sent to providers, not the video/audio.
- The model returns word indices; measured word timestamps are looked up afterwards. This avoids trusting LLM-generated timestamp arithmetic.
- Shot-aware crop paths avoid panning across edit boundaries.
- Optional diarization uses WhisperX and gated pyannote model terms; it adds a large PyTorch dependency.
- Project stages persist artifacts so failed jobs can resume.

Why it fits: excellent design reference for transcript-first candidate generation, exact timing, per-shot reframing and stage artifacts.

Risks: Alpha/pre-1.0; its README says reframing has not passed a fixed golden-set acceptance test. Requires Python 3.11/3.12, Node to build UI, and optional large diarization stack. Do not add its full stack to Termux.

## 4. Recommended architecture for our app

Keep the Android/Termux Flask app as control plane. Put heavy media processing in a separate worker environment (prefer Windows PC). The mobile app submits a job and displays status/results; it should not load Torch/MediaPipe or decode large videos itself.

Proposed adapters:
1. ASRAdapter: transcript words with start/end, text, confidence, language and optional speaker_id.
2. AudioEvidenceAdapter: speech activity, loudness/energy, transient/reaction/laughter cues, silence.
3. VisualEvidenceAdapter: scene boundaries, frame samples, motion, faces/speaker crop candidates and optional visual captions.
4. CandidateAdapter: start/end word indices, timestamp mapping, hook/setup/payoff, context completeness, evidence references and confidence.
5. RenderAdapter: vertical layout, crop path, captions, audio normalization, preview and export.
6. FeedbackAdapter: human keep/reject/adjust labels and post-publication analytics.

Each adapter should expose versioned JSON contracts and be independently testable. Do not let a model write arbitrary output paths or shell commands.

## 5. Candidate record schema (proposed)

Each candidate should include:
- candidate_id, source_id, source_permission_record_id, model_versions
- start_word_index, end_word_index, start_seconds, end_seconds
- transcript_excerpt, speaker_ids, language
- hook, setup, payoff, context_complete, narrative_summary
- audio_signals, visual_signals, scene_boundaries
- component_scores: story, hook, payoff, audio, visual, niche_fit, production
- confidence, explanation, warnings, created_at
- human_label: pending/keep/reject/adjusted and adjusted boundaries

Never collapse these dimensions into one opaque 'viral score'. Keep rights/originality and safety/advertiser suitability as hard gates outside the ranking score.

## 6. Training loop that can actually learn

Training labels must come from clips that humans review and from the user's own channel analytics after publication. Record source-video ID, clip ID, version, upload date, niche, title/hook variant, duration and the platform metrics available for that upload.

Useful outcomes include shown-in-feed, viewed-vs-swiped-away, engaged views, average view duration, average percentage viewed, retention curve, likes, comments, shares, subscribers gained and revenue where available.

Important safeguards:
- Use source-video-level train/validation/test splits; never let near-identical windows from the same source leak across splits.
- Keep a chronological holdout to test future generalization.
- Compare ranking models against simple baselines and report precision@k, recall@k, ranking correlation and calibration where sample sizes allow.
- Treat low sample counts and niche differences explicitly; do not claim causation from observational analytics.
- Use creator-owned/authorized media only; metadata-only discovery remains separate.

## 7. Implementation sequence

Phase 0 — safety and baseline: snapshot the working branch, verify secrets remain ignored, add a synthetic test video and a fixed benchmark manifest.

Phase 1 — Windows benchmark: install Chopify in an isolated folder/venv on the PC, using a reviewed release/commit. Process only one authorized 1–2 minute sample and compare its candidate timestamps against our current analyzer. Keep all generated media/transcripts local and out of Git.

Phase 2 — adapter contracts: add schema definitions and fixture tests to Operation McDonald. Do not yet add Chopify as a runtime dependency.

Phase 3 — ASR + semantic selection: add word-timestamp transcription, then candidate selection that returns word indices and maps them to measured timestamps. Human review remains required.

Phase 4 — visual/audio signals: add frame/audio evidence with cached, resumable stages. Add shot-aware crop boundaries and a preview review UI.

Phase 5 — feedback/analytics: collect human labels and our own channel outcomes; only then experiment with learned ranking.

## 8. Immediate next action

Create a separate Windows benchmark folder for Chopify, inspect/pin a release and run its tests before processing an authorized sample. Keep the existing Termux app unchanged during this benchmark. Once we know the benchmark output schema and quality, implement only the compatible adapters in our repository.

## 9. References

- Chopify: https://github.com/mehbul/chopify
- Chopify README and workflow: https://github.com/mehbul/chopify/blob/main/README.md
- Chopify scorer: https://github.com/mehbul/chopify/blob/main/score_clips.py
- Chopify license: https://github.com/mehbul/chopify/blob/main/LICENSE
- AutoClip: https://github.com/artbyjazi/autoclip
- AutoClip dependency pins: https://github.com/artbyjazi/autoclip/blob/main/pyproject.toml
- AutoClip architecture notes: https://github.com/artbyjazi/autoclip/blob/main/README.md
- AutoClip license: https://github.com/artbyjazi/autoclip/blob/main/LICENSE
- Operation McDonald current baseline: https://github.com/destinyjohnson7077-web/Oporation-mcdonald-mobile