# Clip intelligence adapter contracts

This directory documents stable interfaces between Operation McDonald Mobile and separate media-processing workers. The mobile Flask app remains the control plane; heavyweight transcription/video models should run in an isolated worker (for example, the Windows PC).

## Candidate schema

`schemas/clip-candidate.schema.json` defines the version 1.0 candidate record. Producers should validate output against it before adding candidates to the review queue.

## Adapter responsibilities

- **ASR**: produce word-level transcript segments with measured start/end timestamps, confidence, language and optional speaker IDs.
- **Audio evidence**: produce measurable audio features and event intervals; never label loudness alone as emotional importance.
- **Visual evidence**: produce scene boundaries, sampled-frame descriptions and crop/face tracking evidence where available.
- **Candidate selection**: return word indices and evidence references; map indices to measured timestamps rather than asking an LLM to invent precise times.
- **Rendering**: consume approved segments only, apply shot-aware crops/captions and return output paths plus a render manifest.
- **Feedback**: preserve keep/reject/adjust labels and post-publication analytics separately from model-generated scores.

## Rules

1. Keep rights/permission and originality checks as hard gates, not ranking features.
2. A candidate score is an editorial ranking, not a promise of virality.
3. Every model output must include model/version metadata and explainable evidence.
4. Do not pass arbitrary shell commands or output paths from model responses to a worker.
5. Validate timestamps: `end_seconds` must be greater than `start_seconds` and both must be within the source duration.
6. Keep raw media, transcripts, credentials, tokens and runtime analytics out of Git.
7. Keep this contract independent of any one clipping repository so the ASR, visual and ranking implementations can be swapped.

## Current status

Contract only. No runtime adapter or model dependency is installed by this change. Existing Scout and FFmpeg analyzer behavior remains unchanged.