# Expanded Open-Source AI Clipping and Video Intelligence Research

Research snapshot: 2026-12-07. Curated engineering catalog; re-check activity, licenses, model cards, dataset rights and dependencies before integration.

## A. End-to-end clipping products

### Chopify — https://github.com/mehbul/chopify
- Local browser dashboard and CLI; batch/resumable projects; Faster-Whisper; editable word timings/SRT; optional local semantic search and LLM reranking; caption styles; face tracking; silence/filler handling; multiple aspect ratios.
- README states MIT. Scores are editing suggestions, not virality predictions. Strong workflow benchmark.

### AutoClip — https://github.com/artbyjazi/autoclip
- Local-first ingest, transcription, LLM highlight selection, speaker-tracked reframing, captions, export and review UI. Whisper + Ollama or provider option.
- README says pre-1.0 and reframing needs validation against a fixed golden set. Python 3.11/3.12; not a direct fit for Termux Python 3.14.

### Cutawan — https://github.com/JeremySNR/cutawan
- Desktop editor, transcript-first clip finding, word timestamps, chunked/checkpointed transcription, speaker-aware reframing and auto zoom. Check license and OS support.

### ViralMint — https://github.com/openclaw-easy/ViralMint
- Local-first editor with trend scouting, clipping, script-to-video, motion graphics and MCP tools. Repo states AGPL-3.0; review copyleft obligations before incorporating.

### ClippyMe — https://github.com/fralapo/clippyme
- Self-hosted clipping app with transcript-driven selection, Gemini ranking, sentence-boundary edges, active-speaker reframing, captions and publishing integrations. Verify API costs, terms and license.

### Clipify — https://github.com/sherlock-dev-ai/Clipify-AI-Video-Clipper-FREE
- Claims Windows and Android support, local highlight ranking, live-stream clipping and 9:16 editing. Verify binaries, maturity and performance independently.

### Shorts Engine AI — https://github.com/yashwont/shorts-engine-ai
- Local/cloud workflow, faster-whisper, LLM ranking, face-aware crops, captions and browser UI. Verify license and provider dependencies.

### AutoClip MVP — https://github.com/Farkoal2128/AutoClip-MVP
- Windows-first local clipper for Twitch VODs, YouTube and recordings; Whisper transcription, AI suggestions, review/edit and MP4 export. Check maturity and rights handling.

### Cutroom — https://github.com/Batuktech/Cutroom
- Local studio, transcript editing, optional local Qwen selection, captions and project management.

### Clipper — https://github.com/jameselle/clipper
- Transcript-selected self-contained clips, hook/payoff criteria, word-by-word captions and QA.

### Simple ClipGen — https://github.com/seppam/clipgen
- FFmpeg scene/audio-activity local clipper; useful as a transparent heuristic baseline, not semantic AI.

### AI Video Clipper — https://github.com/PriyeshPandey2000/ai-video-clipper
- Transcript-based candidate selection and review; macOS/Apple Silicon focus per README.

## B. Video-language models and long-video reasoning

### Qwen3-VL — https://github.com/QwenLM/Qwen3-VL
- Open multimodal family with video input and timestamp/frame processing. Potentially useful for describing sampled frames and grounding visible events. Large models may exceed our 16 GB RAM / Intel Arc A380 capacity; benchmark small variants and quantization.

### InternVideo — https://github.com/OpenGVLab/InternVideo
- Video foundation model family including InternVideo2/2.5/3 and long-context reasoning. Useful for video representation and retrieval research; likely needs GPU-heavy inference/training.

### TEMPURA — https://github.com/andy-cheng/TEMPURA
- COLM 2026 temporal grounding and timestamped event reasoning. README reports QVHighlights and Charades-STA evaluation. Tested stack includes Python 3.12, PyTorch 2.10, CUDA 12.8 and H100; cloud-GPU research only for our current setup.

### Lighthouse — https://github.com/line/lighthouse
- Reproducible moment retrieval, highlight detection and audio moment retrieval. Includes Moment-DETR, QD-DETR, EaTR, CG-DETR, UVCOM, TR-DETR, TaskWeave and R2-Tuning; datasets include QVHighlights, TVSum, YouTube Highlights, ActivityNet Captions and others.

### Additional temporal grounding
- QD-DETR: https://github.com/wjun0830/QD-DETR
- UniVTG: https://github.com/showlab/UniVTG
- TRACE: https://github.com/gyxxyg/TRACE
- VTG-LLM: https://github.com/gyxxyg/VTG-LLM
- NVIDIA Video Search and Summarization: https://github.com/NVIDIA-AI-Blueprints/video-search-and-summarization

## C. Speech, diarization and alignment

- WhisperX: https://github.com/m-bain/WhisperX — word-level alignment and diarization pipeline.
- pyannote.audio: https://github.com/pyannote/pyannote-audio — speaker diarization, speech activity, speaker changes and embeddings.
- faster-whisper: https://github.com/SYSTRAN/faster-whisper — efficient Whisper inference.
- Offline Video Analyzer: https://github.com/stanaka/video-analyzer — transcription, diarization, scene detection and visual descriptions.
- Batch video transcription: https://github.com/neurawork-git/video-transcription — resumable batch transcription and diarization.
- mp3-transcribe: https://github.com/vkorost/mp3-transcribe — local WhisperX + pyannote with synchronized transcript viewer.

Model access can be gated; pyannote weights may require accepting separate model terms. Code licenses do not automatically license model weights or data.

## D. Visual and audio building blocks

- PySceneDetect: https://github.com/Breakthrough/PySceneDetect — scene boundaries.
- SlowFast: https://github.com/facebookresearch/SlowFast — action recognition research.
- MMAction2: https://github.com/open-mmlab/mmaction2 — action recognition/localization toolbox; GPU-heavy.
- Ultralytics: https://github.com/ultralytics/ultralytics — object detection/tracking; review AGPL/enterprise licensing before commercial embedding.
- FFmpeg: https://github.com/FFmpeg/FFmpeg — decode, trim, crop, encode and filters.

## E. Datasets and evaluation

- QVHighlights — query-conditioned moment retrieval and highlight annotations; see Lighthouse and https://github.com/jayleicn/moment_detr.
- TVSum — human-annotated video summarization/highlights; see Lighthouse.
- YouTube Highlights — highlight benchmark; see Lighthouse.
- ActivityNet Captions — temporal event descriptions.
- Charades-STA — language-conditioned temporal localization.
- TEMPURA VER dataset: https://huggingface.co/datasets/andaba/TEMPURA-VER; verify terms/access.
- Panda-70M and Kinetics appear in broader video-understanding catalogs; verify original dataset rights and redistribution limits.

These benchmarks teach temporal localization, action recognition, saliency or summarization. They do not label Shorts retention, swipes, subscriber conversion or monetization. Our own rights-cleared examples and channel analytics are needed for performance learning.

## F. Research indexes

- Awesome Video Understanding: https://github.com/video-context/awesome-video-understanding
- Awesome Video Summarization: https://github.com/oguzhankir/awesome-video-summarization
- GitHub topics: https://github.com/topics/video-highlight-detection
- https://github.com/topics/moment-retrieval
- https://github.com/topics/video-grounding
- https://github.com/topics/video-summarization

Use indexes for discovery, not as proof of quality or permission.

## G. Priority for Operation McDonald

Tier 1 — inspect/prototype: Chopify workflow; AutoClip architecture; WhisperX or faster-whisper; PySceneDetect; pyannote.audio (subject to model terms); Lighthouse for evaluation.

Tier 2 — adapt later: Cutroom; ClippyMe; small Qwen3-VL variant; VideoHighlighter (AGPL implications); TEMPURA (cloud GPU); InternVideo (embedding/retrieval research).

Tier 3 — only after license/environment review: ViralMint (AGPL-3.0); Ultralytics (AGPL/enterprise); heavy CUDA action-recognition/foundation-model stacks.

## H. Integration architecture

1. Preserve the current Scout collector and FFmpeg analyzer; do not overwrite them.
2. Add independent adapters for transcription, diarization, scene detection, semantic ranking, rendering and analytics.
3. Standardize transcript JSON with word timestamps, speaker IDs, confidence and language.
4. Generate candidates with start/end times, source evidence, hook/setup/payoff explanation and required context.
5. Score transcript/story, audio, visual, niche fit and production separately; keep rights/originality/privacy as hard gates.
6. Collect human labels: keep, reject, adjust-in, adjust-out, hook quality, payoff quality and caption corrections.
7. Render only authorized source files; retain provenance and permission evidence.
8. Import our own channel analytics after publication and evaluate by niche/upload cohort.
9. Split train/validation/test by source video to avoid leakage.
10. Report ranking quality and confidence; do not market heuristic scores as measured virality.

## I. Hardware reality

Our Windows PC is Ryzen 5 5600X, 16 GB RAM and Intel Arc A380; Termux is separate on Android with Python 3.14. Prefer CPU-compatible small/quantized models first. Do not install CUDA-only stacks in Termux. Test each model on a 1–2 minute authorized sample. Heavy training may need cloud GPU. Check Python version pins; projects requiring Python 3.11/3.12 will not install unchanged into Termux Python 3.14.

## J. Legal and security checklist

- Public repo access is not permission to use datasets, weights or media.
- Review exact license and model/data terms for each component.
- Keep API keys, OAuth tokens, creator footage and generated private training records out of Git.
- Do not bypass paywalls or scrape competitor services.
- Do not train on Reddit posts/comments without required express rights and platform approvals.
- Public YouTube view counts are discovery signals, not retention labels.
- Use owned/authorized footage and our own YouTube Studio analytics for performance learning.