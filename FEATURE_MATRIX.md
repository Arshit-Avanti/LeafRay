# Feature matrix

| Capability | Baseline delivery | Optional or later | Evidence |
| --- | --- | --- | --- |
| Short prompt and 11 templates | Typed prompt (`project_briefs` Schema v6) and all 11 adaptive templates in `leafray_worker/templates.py` & Styles/Studios UI | Provider-assisted creative direction and automatic semantic niche detection | VERIFIED manual & brief persistence in Schema v6 and Liquid Sky UI. Automatic niche detection honestly marked in-development with optional manual override. |
| Multi-clip video editing & timelines | Multi-format import (MP4/MOV/MKV/WebM/WAV/MP3/FLAC/PNG/JPEG), 540p proxy cache, AppContainer JPEG thumbnails, versioned `TimelineSpec`, trim/split/reorder, crop/`fit`/`fill`/`stretch`, `16:9`/`9:16`/`1:1`, `xfade`, layer overlays, opacity, volume/fade/mix, desktop `QVideoSink` preview | Keyframe animation curves, effects/filters, autonomous AI cut execution | VERIFIED end-to-end on synthetic sources through both headless worker tests and live Liquid Sky desktop shell (`leafray_desktop`). See [ASSIGNMENT_01_REPORT.md](ASSIGNMENT_01_REPORT.md) & [ASSIGNMENT_04_REPORT.md](ASSIGNMENT_04_REPORT.md). |
| Motion graphics and audio | Multi-track WAV/AAC mixing, audio fade in/out, overlay track placement & opacity | Animated titles, shaders, captions, audio mastering | VERIFIED synchronized 48 kHz AAC mixing across video + WAV tracks including silent-video backing. PROPOSED kinetic typography and captions. |
| Video and visual generation | Procedural sequences, storyboard, approved media and composites | Small local asset model only if feasible under hardware and cost limits | UNVERIFIED for learned local video generation. BLOCKED for paid-only generation. |
| Footage intelligence | Original-clock cuts, dissolves, scene grouping, representative frames, motion, exposure, sharpness, repetition and audio activity, with source-linked planning evidence | Optional local semantic, person/face, object and voice activity adapters | VERIFIED on annotated synthetic footage, including VFR, silence, and scoped reuse. MISSING a shipping semantic model. [Assignment 03](ASSIGNMENT_03_REPORT.md) |
| Captions and transcription | Imported captions and synthetic burn-in | Validated local speech recognition | VERIFIED synthetic burn-in (Stage 00-B). UNVERIFIED speech recognition accuracy. |
| Thumbnail and YouTube SEO | Candidate stills, typography and deterministic metadata draft | AI refinement within eligible quotas | PROPOSED. |
| Publishing and analytics | Verified local export and user approval for publishing | Explicit autopilot policy, OAuth, private upload testing and opt-in analytics | UNVERIFIED API project eligibility. No publishing implemented. |
| Hardware acceleration | `h264_qsv` multi-clip encode (`451.6 MiB` peak at 1080p) and controlled `libx264` CPU fallback (`1449.5 MiB` peak at 1080p) | HEVC/AV1 profiles, additional decode matrices and OpenVINO | VERIFIED multi-clip QSV encode, 540p proxy preview encode, and controlled `libx264` fallback inside `LeafRay.LocalDecoder` (`1536 MiB` render cap). |
| Codex and Antigravity | Isolated development and controlled agent tasks | Shared project tools backed by the worker | VERIFIED six-tool discovery in both clients, live Hydrogen invocation, endpoint-file challenge auth, and read-only worker/timeline inspection over Named Pipe IPC. |
| MCP, plugins and controlled improvement | Core MCP tools + optional worker/timeline read-only bridge | Project skills, additional workflow modules | VERIFIED 81 automated tests (80 passed, 0 failed, 1 skipped `test_symlink`), `pip check` exited `0`. App operates fully offline. |

## CX-01 local production

| Capability | Status |
| --- | --- |
| Authenticated one-action Create Video in both AG-01 aspect ratios | VERIFIED with live desktop-to-worker acceptance tests on synthetic footage. |
| Evidence-driven trimming, adaptive timeline and sparse dissolves | VERIFIED on generated fixtures. |
| Procedural brand accent, source-aware fit/fill and local audio finish | VERIFIED on generated fixtures. |
| Preview, decode, geometry and A/V checks, local no-clobber export | VERIFIED on generated fixtures. |
| Antigravity advice JSON and Gemini API adapter | Available as contracts. Live authorized inference is BLOCKED. |
| Semantic recognition, transcription, animated captions and HyperFrames | BLOCKED or MISSING. See the integration dependencies. |

[Implementation and handoff](CX01_REPORT.md)

## V13 · 14 December 2026

**VERIFIED** Localized picture correction, measured mix correction, synchronized foreground rim on one authorized moving-human fixture, and offline Studio Create. **UNVERIFIED** Cross-project reuse, general person isolation and professional creative acceptance. [Scope and evidence](HANDOVER_V13.md)
