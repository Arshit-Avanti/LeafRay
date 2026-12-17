# Architecture decisions

Stage 00-A findings remain recorded in [ENVIRONMENT.md](ENVIRONMENT.md). Stage 00-B measures the local pipeline in [BENCHMARKS.md](BENCHMARKS.md) and advances the following decisions.

| Decision | Status and rationale | Deferred option and revisit trigger |
| --- | --- | --- |
| Local checkpoint | VERIFIED commit `39dc430` on `main` contains the nine Stage 00-A documents and tested ignore rules. | No remote needed for this stage. |
| FFmpeg renderer and LeafRay timeline | PROPOSED. Direct FFmpeg builds on the measured Windows/QSV paths. A project-owned timeline supports validation, manual revision history and multiple render adapters. | Revisit MLT when preview parity or timeline playback cannot meet measured needs. Defer GStreamer until live capture or streaming. Use bespoke shaders only after profiling. |
| QSV H.264 and CPU fallback | VERIFIED fixture paths. PROPOSED H.264/AAC delivery default for broad compatibility. | Promote optional HEVC/AV1 after playback and compatibility coverage, and add OpenVINO only after a model/driver test. |
| Tauri UI, Python worker and local SQLite | PROPOSED. CLI-first core gives a testable worker and zero network dependency. React supports the progressive editor UI. SQLite permits a single durable writer. | Revisit PySide6 if Tauri fails packaging, memory or seek gate. Defer external queues and DB servers until local capacity is exhausted by a real use case. |
| Local data root | VERIFIED proposed path outside currently discovered OneDrive configuration. PROPOSED adopt D:\LeafRayData on approval and keep the present checkout until an authorized move. | Recheck resolved path and sync policy on setup. Move source to a clean local checkout later for build reliability and privacy. |
| Provider routing and agent isolation | PROPOSED deterministic/local defaults, verified free-tier opt-in and supported harness usage. | Reject paid and unverified fallback routes. Revisit broader model use once actual limits, licenses and performance are measured. |
| Shared stdio MCP | PROPOSED one adapter implementation and one state-owning worker. | A persistent HTTP service or plugin packaging requires a measured distribution or lifecycle benefit. |
| Publish policy | PROPOSED explicit manual approval or scoped, revocable prior consent. | Only enable after OAuth, quota, upload recovery and duplicate protection are proven. |

Open questions and owners are in [KNOWN_ISSUES.md](KNOWN_ISSUES.md). Test order and acceptance gates are in [PLANS.md](PLANS.md).

## Stage 00-C decisions

- **VERIFIED** Stage 00-B is checkpointed locally at `49f6af3`. Stage 00-C uses an isolated Python 3.12 environment, official MCP SDK 1.30.0, stdlib unittest and six read-only tools. One writer remains the design when mutable state is introduced in Stage 00-D.
- **VERIFIED** Codex App Server discovery and direct nonce invocation, Antigravity ACP startup and six-schema discovery, and normal-profile Antigravity desktop discovery and live Hydrogen invocation of all six read-only tools via `%USERPROFILE%\.gemini\config\mcp_config.json`. Stage 00-C connectivity is complete.

## Stage 00-D decisions

- **VERIFIED** Stage 00-C is checkpointed locally at `3c43dd3`. Stage 00-D implements `leafray_worker` using Python 3.12 stdlib (`sqlite3` WAL + `BEGIN IMMEDIATE` + `Connection.backup()`), `pywin32` Named Pipes with current-user SID DACL, and `pydantic` strict models — requiring ₹0 additional spend and zero new dependencies.
- **VERIFIED** Write-capable MCP tools (`leafray_job_submit`, `leafray_job_cancel`) stay disabled by default unless `--enable-worker-write-tools` is explicitly passed. Orchestration separates untrusted `PlanProposal` generation from authorized worker execution, with `deterministic-local-v1` functioning completely offline. Stage 00-E remains pending explicit authorization.

## Stage 00-E.1 decisions

- **VERIFIED** Stage 00-D is checkpointed locally at `3cfd1b8`. Stage 00-E.1 creates eight project-specific skills under `.agents/skills/<name>/SKILL.md` following the open Agent Skills specification natively supported by both OpenAI Codex and Google Antigravity, with supporting `references/` files only where progressive disclosure reduces `SKILL.md` size.
- **VERIFIED** Defer custom plugin packaging. Workspace `.agents/skills/` + the existing stdio MCP server cover single-repo discovery for both clients at ₹0 cost with zero global configuration edits or Windows symlinks.
- **VERIFIED** The local-only D: root was checked before setup. Only project/media and temporary validation directories were needed. Log, cache, model and export directory names remain planned boundaries. The source repository was left in place.

## Foundation audit & Stage 00-R remediation decisions

- **VERIFIED** Keep the current SQLite worker and stdio MCP architecture. Use one execution owner (`msvcrt` DB lock) per canonical database, and defer jobs when a resource slot is full.
- **VERIFIED** Run pinned FFmpeg/FFprobe binaries inside the zero-capability `LeafRay.LocalDecoder` Windows AppContainer (`Startup(desktop="")`, `LOCALAPPDATA=C:\NonExistent`) + Job Object (`768 MiB` RAM / `60 s` CPU / `ActiveProcessLimit=1`), streaming inputs over `fd:` and outputs over `pipe:1` without weakening security boundaries (both `h264_qsv` and `libx264` fallback verified).
- **VERIFIED** Agent submission through MCP and IPC stays limited to non-media fixture operations while operator CLI (`setup-decoder`, `import-media`, `local-render --wait`) owns media ingestion and durable two-phase `export_intents` reconciliation. See [STAGE_00_R_REPORT.md](STAGE_00_R_REPORT.md).

## Assignment 01/33 core video engine decisions

- **VERIFIED** Multi-input sandboxed decoding/composition inside zero-capability `LeafRay.LocalDecoder` uses Windows CRT `Startup.cbReserved2`/`lpReserved2` handle inheritance alongside `PROC_THREAD_ATTRIBUTE_HANDLE_LIST` and explicit FFmpeg 9.1 `-protocol_whitelist fd -f <demuxer> -fd <N> -i fd:` flags (`-enable_drefs 0 -use_absolute_path 0` conditional on `mov`), preserving zero filesystem permissions for codecs.
- **VERIFIED** Timeline authoring uses SQLite Schema v3 (`timelines` + `timeline_revisions`, optimistic `REVISION_CONFLICT`) with canonical Pydantic `TimelineSpec` v1.0 (rational/ms timebase, tracks, trim/split/reorder, `fit`/`fill`/`stretch`, transitions, extension dictionaries) compiled deterministically into `h264_qsv` or controlled `libx264` render graphs.
- **VERIFIED** Render Job Objects use a `1536 MiB` (`1610612736` byte) cap (`RENDER_JOB_MEMORY_BYTES`) rather than `768 MiB` because empirical 1080p `libx264` crossfade fallback measured `1,519,943,680` bytes (~`1449.5 MiB`) peak Job memory vs `473,587,712` bytes (~`451.6 MiB`) for `h264_qsv`.
- **VERIFIED** Default IPC security publishes ephemeral `worker_endpoint.json` (`expected_server_pid` + `server_auth_key_hex`) during `serve` and accepts `--worker-endpoint-file` in `leafray_mcp`, enforcing challenge-response HMAC auth without enabling write/render abuse over raw IPC. See [ASSIGNMENT_01_REPORT.md](ASSIGNMENT_01_REPORT.md).

## Assignment 02/33 composition decisions

- **VERIFIED** V2 uses frame addresses at a reduced rational rate and 48 kHz sample addresses for audio. V1 specs retain their original interpretation and hashes. Both versions pin timeline identity at enqueue.
- **VERIFIED** V2 preview and final sample original timestamps and use normalized coordinates. Current 540p proxies lack sufficient source-frame mapping to establish equivalence for v2.
- **VERIFIED** Bounded edit proposals share the worker timeline repository with manual edits. Applying a proposal requires a project-scoped `timeline:edit` grant. Template selection and niche remain independent planning inputs.
- **VERIFIED** The FFmpeg compiler evaluates position, uniform scale, rotation and opacity with a common frame clock. Keep the existing sandbox and Job Object limits, with preflight admission and bounded encoder threading. See [Assignment 02](ASSIGNMENT_02_REPORT.md).

## Assignment 03 footage analysis

**VERIFIED** Use the pinned AppContainer codecs and original container-relative presentation clock for footage evidence. Sample bounded RGB at periodic intervals and at scene-change candidates. Store validated report JSON and the successful job receipt together. Reuse by project, asset, source hash, request, schema, engine, decoder pins and model identity. Keep heuristic findings qualified and expose missing model capabilities. These choices preserve a ₹0 analysis route through the existing worker and let future planners cite immutable evidence. [Assignment 03 report](ASSIGNMENT_03_REPORT.md)

## Assignment 04/33 desktop UI/UX and architecture decisions

- **VERIFIED** Tauri 2 + React + TypeScript is blocked on this host by missing Rust (`rustc`/`cargo`/`rustup`), Visual Studio MSVC C++ build tools (`cl.exe`/`vswhere`), and Windows SDK (`Windows Kits\10\Lib`), combined with tight free space on `C:` (`~13.89 GiB` free vs `~242.8 GiB` on `D:`) and strict zero-cost minimal-installation constraints. LeafRay therefore adopts its documented fallback: **Python 3.12 + PySide6 6.12.1** (`PySide6-Essentials` + `PySide6-Addons` in the isolated `D:` virtual environment), preserving `leafray_worker` as the sole authoritative backend.
- **VERIFIED** Desktop-worker communication uses a dedicated `DesktopOperatorServer` Named Pipe (`\\.\pipe\leafray_desktop_*`) launched via `desktop-serve` with private stdin secret delivery, HMAC challenge auth, `QueryFullProcessImageNameW` checking against `sys._base_executable`, and `GetNamedPipeClientProcessId` parent-PID pinning — leaving untrusted MCP `WorkerPipeServer` boundaries completely isolated.
- **VERIFIED** Reconstructed the entire desktop UI in [leafray_desktop](leafray_desktop/__init__.py) to closely match the Maily Framer reference specification with an AG-01 autonomous-first studio workflow: 5-item floating white capsule navbar (`Studio`, `Projects`, `Brands`, `Settings`, `Activity`) plus contextual `Manual Editor`, `AutonomousRunCoordinator` executing `project_save_brief` → `media_generate_proxy` → `analysis_submit` → `timeline_create` → `timeline_render` → `artifact_preview_path` without intermediate clicks, `BrandStore` reusable profiles, 3 Operating Modes (`Fully Autonomous` default), Antigravity/AI provider routing & RSI hooks with planned-capability boundaries (Codex `170+` capability contracts excluding Blender), explicit `VideoPreviewPlayer.release_handles()` on close, and full E2E verification (`Tests A–F`). See [Assignment 04 report](ASSIGNMENT_04_REPORT.md).

## CX-01 · 2026-12-08

The desktop submits one production graph to the current worker. Existing analysis jobs provide cacheable evidence. The render root persists a deterministic first timeline revision and previews that revision with the same source clock before final rendering. A single preview simplification can remove optional dissolves and the intro graphic while retaining the original timeline. The renderer verifies the exact revision and output before publishing. The local workflow runs without external inference. Operator-approved, zero-cost advice uses a closed JSON format. [Implementation and handoff](CX01_REPORT.md)

## V13 · 14 December 2026

**VERIFIED** Keep content-addressed video reuse within the current job, compose transitions afresh and preserve a continuous audio clock. Reuse pinned project assets for mix-only candidates. Keep QSV encoding and software alpha after three failed overlay routes. Restrict experimental automatic matte processing to the exact approved public hash with external review off. [Evidence](HANDOVER_V13.md)

## V14 · 14 December 2026 (Creative Intelligence & Multi-Engine Editing)

**VERIFIED** Run `Qwen3.5-4B-Q4_K-U` + `mmproj-Qwen3.5-4B-F16` sequentially on CPU (`-ngl 0 -t 6 -tb 8`) gated by `available_commit_bytes()` + physical reserve instead of shared-RAM Vulkan (`-ngl 99`). Constrain local Qwen 4B structured schemas (`_director_schema_local`) using short clip aliases and `additionalProperties: false` enum controls so planning stays deterministic (~75 s) without hex-ID hallucinations or token truncation. Enforce separate `technical_passed` and `creative_passed` acceptance gates (`rejected_weak` on single static long takes or unintended near-silent mixes) and raise `WorkerFailure.RESOURCE_BLOCKED`/`TASK_FAILED` when an active local Qwen leader fails rather than falling back silently to offline deterministic templates. [Handover](HANDOVER_V14.md) · [Qwen qualification](QWEN_V14.md)

## Desktop Production & Engine Hardening · 2026-12-17

- **VERIFIED** Align `anullsrc` `[a0]` length in `leafray_worker/composition_render.py` to `(spec.sample_count // 1024) * 1024` (when `>= 2048`) so fragmented MP4 AAC encoder priming (`+1024` samples) never pushes `a_dur - v_dur` past `inspect_timeline_output`'s `end_tol` (`1/fps` at `30fps` = `0.03343s`), eliminating `30fps` final publish rejections while keeping lip-sync `start_time=0.0`.
- **VERIFIED** Replace the single-poll `128 MiB` physical RAM emergency abort in `leafray_stack/autonomous/local_inference.py` with a sustained `3.0s` (`15` consecutive 200ms samples `< 64 MiB`) physical floor plus immediate `< 256 MiB` commit abort so transient standby/pagecache pressure during 4B GGUF `mmap` does not falsely abort when `> 7 GiB` Windows commit headroom remains free.
- **VERIFIED** Keep all 20 creative repositories integrated behind `leafray_stack/pro_studio/` with AI Creative Director autonomy, deterministic craft pacing guards (4-clip commercial ordering, blurred intro trimming, opaque `.end-card` hero separation), `worker_runner.py` unbuffered piped logging, and real desktop exports verified via `leafray.sqlite3` SHA-256 provenance.
