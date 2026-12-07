# Open-source training and implementation repository shortlist

Research date: 2026-12-07
Purpose: identify public repositories and datasets that can inform Operation McDonald's own authorized-video clipping pipeline. This is a curated engineering shortlist, not an endorsement or claim that any project contains a ready-made "viral model."

## Highest-priority repos to inspect

| Repository | What it contributes | Fit | Important caveat |
|---|---|---|---|
| https://github.com/gnilobaiter/clipgen | Windows desktop clipping workstation; WhisperX transcription/alignment, optional diarization, audio events, LLM highlight selection, FFmpeg rendering | Very high for architecture and Windows workflow | Uses external AI providers for transcript selection; inspect current license and dependency licenses before copying code |
| https://github.com/Aseiel/VideoHighlighter | Local multimodal highlight analysis, scene/action/object/audio/transcript signals, explainable scoring, custom model training | Very high for multimodal feature design | AGPL-3.0; network-hosted modified versions trigger source-sharing obligations; separate commercial license is advertised |
| https://github.com/Anil-matcha/AI-Youtube-Shorts-Generator | LLM highlight selection, Whisper transcription, vertical crop, modular pipeline | Very high for end-to-end workflow | MIT according to repo; verify current code, dependencies and input-media rights |
| https://github.com/seanng-1/hi-lite | Local faster-whisper transcription, segment review UI, optional local/API LLM scoring, clip export | High for gaming/creator review workflow | GPL-3.0-or-later; review obligations before incorporating code |
| https://github.com/LuisSotelo/vod-to-viral | Twitch/YouTube VOD highlight signals using audio/chat/motion/speech, vertical output | High for gaming/streamer-specific signals | MIT per repository; chat/VOD access and content rights must be authorized |
| https://github.com/line/lighthouse | Research framework for moment retrieval/highlight detection; multiple models and datasets, audio moment retrieval | Very high for model research | Apache-2.0; research datasets/features have separate terms; significant ML environment |
| https://github.com/TencentARC/UMT | Multimodal moment retrieval/highlight detection with training scripts and pretrained model zoo | High for research baseline | Older CUDA/PyTorch stack; inspect license, model and dataset terms |
| https://github.com/jayleicn/moment_detr | Moment-DETR implementation and QVHighlights moment/highlight annotations | High for temporal highlight ranking research | Dataset/feature terms and research use restrictions must be checked |
| https://github.com/VisualAIKHU/SRF | AAAI 2026 word-aware clip filtering using scene understanding | High for semantic candidate filtering research | Check repository license and underlying feature/dataset terms |
| https://github.com/Breakthrough/PySceneDetect | Robust scene boundary detection | High; complements existing FFmpeg detector | BSD-3-Clause; not semantic highlight understanding |
| https://github.com/m-bain/WhisperX | Word-level timestamps and speaker diarization pipeline | Very high for transcript alignment | BSD-2-Clause repo license; model weights and pyannote access/terms are separate |
| https://github.com/stanaka/video-analyzer | Offline transcription, diarization, scene detection and visual descriptions | High for local analysis architecture | Check its current license and hardware/model requirements |

## Recommended order for Operation McDonald

1. Read clipgen architecture first for a practical Windows creator workstation and end-to-end pipeline.
2. Study VideoHighlighter's signal timeline, explainable scoring, local model training and detector composition. Do not copy AGPL code into a closed-source product without understanding the obligations or obtaining a compatible license.
3. Use WhisperX concepts for word-level transcript timing and speaker turns; confirm model access terms separately.
4. Use PySceneDetect for reliable scene boundaries; retain FFmpeg for encoding, silence and media probing.
5. Study Lighthouse / Moment-DETR / UMT / SRF for temporal grounding and highlight ranking research. These are model-training research projects, not plug-and-play viral-Shorts models.
6. Compare AI-Youtube-Shorts-Generator and Hi-Lite for candidate review, prompt-guided ranking and export workflows.
7. Evaluate vod-to-viral specifically for Twitch/gameplay signals, but only process VODs and chat data that the user owns or is authorized to use.

## Datasets and benchmark starting points

- QVHighlights: https://github.com/jayleicn/moment_detr — moment retrieval and highlight annotations.
- TVSum: available through Lighthouse/UMT research instructions — video summarization/highlight labels.
- YouTube Highlights: available through Lighthouse/UMT research instructions — domain-specific highlight benchmark.
- ActivityNet Captions: https://cs.stanford.edu/people/ranjaykrishna/densevid/ — temporal descriptions/moment localization.
- Charades-STA: research benchmark for text-to-video temporal localization.
- Audio moment retrieval datasets referenced by Lighthouse include Clotho-Moment/TUT2017/UnAV100 subsets; verify dataset licenses and terms.

These benchmarks teach temporal localization, saliency, scene relevance and query-conditioned retrieval. They do not directly teach "will this become a viral YouTube Short?" That requires separately collected, rights-cleared examples and outcome labels from our own publishing experiments.

## Hardware and platform fit

Known project environment includes Windows 11 desktop with Ryzen 5 5600X, 16 GB RAM and Intel Arc A380, plus a separate Android Termux project. Prefer Windows/local CPU-compatible components first; validate Intel GPU acceleration individually. Do not assume CUDA-only research repositories will run on Intel Arc or Android Termux. Heavy research training may require a cloud GPU or a separate Linux/NVIDIA environment.

## Legal and data hygiene

- A public GitHub repo is code, not permission to use third-party footage.
- A repo's software license does not grant rights to its training datasets, pretrained weights, music, creator videos, chat logs or model outputs.
- Review each LICENSE, model card, dataset terms, attribution and commercial-use restrictions before integration.
- Do not scrape competitor websites or bypass their paid features.
- Do not train on Reddit posts/comments or other user-generated content without the required express rights and platform approvals.
- Use authorized source videos, explicit labels, and our own YouTube Analytics data for supervised performance learning.
- Keep API keys, OAuth tokens and private creator files out of Git.

## First practical integration target

Build a new adapter-based pipeline in our project rather than copying whole repositories:
- transcription adapter (WhisperX/faster-whisper)
- scene adapter (PySceneDetect)
- semantic ranking adapter (LLM prompt scorer first; research model later)
- candidate review and feedback schema
- render adapter (FFmpeg)
- outcome analytics adapter

Record provenance, versions, license review status, model version, candidate timestamps, human decisions and measured outcomes for every training example.
