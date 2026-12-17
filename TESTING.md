# Stage 00-C tests

Run from the source checkout. The isolated Python 3.12 environment and synthetic fixture setup are described in [AGENT_INTEGRATION.md](AGENT_INTEGRATION.md).

```powershell
$stageTemp = 'D:\LeafRayData\temp\stage00c'
$env:TEMP = $stageTemp
$env:TMP = $stageTemp
$python = Join-Path $stageTemp '.venv\Scripts\python.exe'
& $python -B -m unittest discover -s tests -v
& $python -m pip check
```

**VERIFIED** 26 automated cases ran, 25 passed, and one was skipped on this Windows host. Windows refused symbolic-link creation with error 1314. The real junction and hard-link rejection tests passed. The test suite uses disposable fixture files and requires FFmpeg and FFprobe on PATH for the protocol/media cases.

| Coverage | Evidence |
| --- | --- |
| Startup and shutdown | JSON-RPC initialization negotiated MCP 2025-11-25. Clean exit on client EOF and oversized line. Invalid startup rejected with a fixed stderr event. |
| All six tools | Exact tool discovery, valid Draft 2020-12 input and output schemas, strict arguments, nonce echo, capability split, sanitized environment, project lookup, real synthetic probe. |
| Boundary and sanitization | Parent traversal, Windows paths, URL/UNC/ADS inputs, unauthorized IDs, extra process arguments, symlink where supported, junction, hard link, missing media, digest mismatch, malformed input, sanitized error and stderr handling. |
| FFprobe | H.264/AAC synthetic MP4 returned 160×90, 12 fps, mono, 1.0 s and the actual file size. Missing executables, timeout, oversized output, malformed media/metadata and failed processes were tested. |

Client-specific validation is recorded separately in [AGENT_INTEGRATION.md](AGENT_INTEGRATION.md). The automated suite does not require an account, network connection or model.

## Persistent desktop configuration correction

- **VERIFIED** The normal-profile CLI 1.5.25 lists enabled stdio `leafray`. The saved registration launches Python 3.12.10 with the absolute launcher and FFprobe paths, the checkout as working directory and the hashed synthetic fixture.
- **VERIFIED** A targeted process test using the saved entry negotiated MCP 2025-11-25, returned exactly six read-only input/output schemas, echoed `desktop-config-stdio` in structured content, and exited cleanly with JSON-RPC on stdout.
- **VERIFIED** After restarting the Antigravity desktop session on 2026-12-07, `%USERPROFILE%\.gemini\antigravity\mcp\leafray\` contains all six schema files, and all six read-only tools (`leafray_health`, `leafray_echo` with nonce `LEAFRAY-HYDROGEN-002`, `leafray_capabilities`, `leafray_environment_summary`, `leafray_project_status`, `leafray_media_probe`) were invoked live.
- **VERIFIED** Re-ran the 26-case automated suite (`unittest discover -s tests -v`) on 2026-12-07: 26 tests ran in 22.074 s, 25 passed, 1 skipped (`test_symlink`: `Symlink unavailable (1314)`). `pip check` exited 0 with `No broken requirements found.`.

## Stage 00-D worker and shared-state tests

- **VERIFIED** Full regression + Stage 00-D suite (`tests/test_mcp.py` + `tests/test_worker.py`) ran **38 tests in 22.419 s**: **37 passed**, **1 skipped** (`test_symlink`: Windows error 1314 — host does not grant `SeCreateSymbolicLinkPrivilege` without Developer Mode or elevation; Windows security settings were intentionally not altered). `pip check` exited 0 (`No broken requirements found.`).
- **VERIFIED coverage**: SQLite schema v1 migrations and online backup/restore integrity; job lifecycle transitions and invalid payload/arbitrary-code rejection; progress persistence; FFmpeg `synthetic_preview` artifact creation and SHA-256 tracking; concurrent idempotent submission and `IDEMPOTENCY_CONFLICT`; retry exhaustion and `DEPENDENCY_FAILED` blocking; cooperative/forced cancellation and timeouts; `RESOURCE_BLOCKED` RAM gating; simulated crash and restart recovery; optimistic `REVISION_CONFLICT`; revocable SHA-256-hashed grants; offline `OrchestrationRouter` fallback; and two independent MCP client processes sharing consistent worker state over a same-user Windows Named Pipe.

## Stage 00-E.1 skill validation and evaluation

- **VERIFIED** Deterministic validation suite (`tests/test_skills.py`) + `tests/skills_eval_fixture.json` (16 evaluation cases across positive, negative, ambiguous, overlapping, unavailable-functionality, and security/cost-conflict categories) verifies directory layout, unique Agent Skills frontmatter, <=100-line `SKILL.md` progressive disclosure, valid internal/repo references, planned-tool disclaimers, and `SECURITY.md` / `ZERO_COST_POLICY.md` consistency.
- **UNVERIFIED** Live model-selected skill activation in fresh Codex and Antigravity sessions was intentionally deferred to avoid consuming Codex quota during Stage 00-E.1; see [SKILLS_REGISTRY.md](SKILLS_REGISTRY.md) for the reproducible future test.

## Foundation audit, 2026-12-07

- **VERIFIED** Audit baseline `bdb75ea` ran 44 tests with 43 passes and one skip. After corrections, the same full-suite command ran 47 tests with 46 passes, zero failures and one skip (`test_symlink`, Windows error 1314). `pip check` reported no broken requirements in the existing Python 3.12.10 environment.
- **VERIFIED** Regression checks cover concurrent migration and enqueue, competing worker startup, retry after slot pressure without losing attempts, cancellation from a client thread, immutable preview output, and restore to a fresh database with historical grants revoked. FFmpeg preview, FFprobe metadata and two MCP subprocesses on an actual worker pipe ran locally. Recovery still uses simulated interrupted rows.
- **VERIFIED** Both saved fixture launch entries negotiated MCP 2025-11-25, discovered six tools and returned the exact audit nonce over direct stdio. The Antigravity desktop cache held six schemas. Model-selected invocation and skills activation were outside this run. [Audit](FOUNDATION_AUDIT.md)

## Stage 00-R remediation suite, 2026-12-07

- **VERIFIED** Full post-edit regression + Stage 00-R suite (`tests/test_mcp.py`, `tests/test_skills.py`, `tests/test_stage00r.py`, `tests/test_worker.py`) ran **53 tests in 67.842 s**: **52 passed**, **0 failures**, **1 skipped** (`test_symlink`: `Symlink unavailable (1314)`). `pip check` exited `0` (`No broken requirements found.`).
- **VERIFIED coverage**: AppContainer (`LeafRay.LocalDecoder`, `Low` integrity) filesystem/network isolation and binary pin checks; full operator CLI workflow (`setup-decoder` → `create-project` → `import-media` → `local-render --wait`) executing `h264_qsv` (180 frames, 320×180, 30 fps, `0.000000 s` A/V onset sync); controlled QSV failure triggering `libx264` fallback; crash recovery for `rendering` and `validated` export intents plus no-clobber conflict preservation; `run_codec` cancellation via `TerminateJobObject`; and hardened Named Pipe IPC (`FILE_FLAG_FIRST_PIPE_INSTANCE`, pre-grant HMAC challenge failure, stalled client isolation, strict request schemas, compact `job_list`, scheduling-option idempotency, backup no-clobber). [Stage 00-R report](STAGE_00_R_REPORT.md)

## Assignment 01/33 core video engine suite, 2026-12-07

- **VERIFIED** Full test suite (`tests/test_assignment01.py`, `tests/test_mcp.py`, `tests/test_skills.py`, `tests/test_stage00r.py`, `tests/test_worker.py`) ran **60 tests in 185.293 s**: **59 passed**, **0 failures**, **1 skipped** (`test_symlink`: `Symlink unavailable (1314)`). `pip check` exited `0` (`No broken requirements found.`).

## Assignment 02/33 composition suite, 2026-12-08

- **VERIFIED** Final `python -B -m unittest discover -s tests -v` ran 63 tests in 124.886 seconds, with 62 passed, zero failures and the existing Windows symlink test skipped with error 1314. `pip check` passed.
- **VERIFIED** `test_assignment02.py` exercised the rational frame and sample grids, resource admission, a scoped deterministic edit proposal, interrupted pinned rendering, VFR crop and trim, translucent animated transforms, overlapping audio, preview/final parity, and the six-layer Full HD CPU case. Set `LEAFRAY_KEEP_ASSIGNMENT02_OUTPUTS=1` to retain the synthetic output folder. The [Assignment 02 report](ASSIGNMENT_02_REPORT.md) records artifacts and measurements.
- **VERIFIED Assignment 01 coverage**: orphaned `.part` cleanup on worker startup; multi-format imports (MP4, silent MP4, VFR MP4, MKV, WAV, PNG) leaving source SHA-256 and `mtime_ns` intact; cached 540p proxy generation; timeline CRUD (`add_clip`, `trim_clip`, `split_clip`, `reorder_clips`, `set_transition`, `REVISION_CONFLICT`); multi-clip landscape & 9:16 vertical renders with frame pixel + `volumedetect` A/V mix checks; VFR CFR normalization; 540p preview vs 1080p final master on `h264_qsv` and controlled `libx264` fallback; `timeline_render` crash recovery and live cancellation; CLI workflow; IPC endpoint-file challenge auth; and read-only MCP `leafray_timeline_list` / `leafray_timeline_status` tools. See [Assignment 01 report](ASSIGNMENT_01_REPORT.md).

## Assignment 03/33 footage analysis, 2026-12-08

- **VERIFIED** `python -B -m unittest discover -s tests -v` ran 74 tests in 173.733 seconds. 73 passed, zero failed, and the Windows symlink test skipped with error 1314. `python -m pip check` reported no broken requirements.
- **VERIFIED** `test_assignment03.py` generated and processed VFR landscape, portrait, MOV/MKV with delayed audio, sharp/blurred images and audio-only controls. Its 11 cases exercised transition timing, duplicate shots, audio alignment, reports and caching, cancellation, restart recovery, changed-file denial, semantic adapter validation and degradation, scoped Named Pipe access, and planning proposal application. [Assignment 03 report](ASSIGNMENT_03_REPORT.md)

## Assignment 04/33 & AG-01 autonomous desktop application, 2026-12-08

- **VERIFIED** Final post-edit full suite (`D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`) ran **81 tests in 324.967 s**: **80 passed**, **0 failures**, and **1 skipped** (`test_symlink`: `Symlink unavailable (1314)` due to standard Windows privilege policy). `pip check` exited `0` (`No broken requirements found.`).
- **VERIFIED** `tests/test_ag01.py` and `tests/test_assignment04.py` verify Vertical (9:16) and Landscape (16:9) autonomous one-click production (`orchestrator.py` driving `project_save_brief` → `media_generate_proxy` → `analysis_submit` → `timeline_create` → `timeline_render` → `artifact_preview_path`), navigation & restart recovery (`recover_on_startup()`), honest `blocked_capability` / validation gates, optional contextual `Manual Editor` workspace, `BrandsView` persistence, `Settings` mode/provider controls, `DesktopOperatorServer` parent-PID pinning, and `VideoPreviewPlayer.release_handles()` shutdown cleanup. Side-by-side comparison (`ag01_01_studio_hero.png`–`ag01_08_studio_1024x826.png` vs `ref_frames/ref_sec_01..13.png`) passed with zero text clipping or delivery-fold obstruction. [Assignment 04 report](ASSIGNMENT_04_REPORT.md)


## CX-01 continuation recovery gate · 2026-12-09

**VERIFIED.** AG-01 and CX-01 integration ran 7 tests in 102.469 s, all passed. The targeted restart reproduction also passed in 19.336 s. The combined gate exercises state recovery from SQLite, playback and export after reopening the window, SHA-256 equality after copying, both aspect ratios, idempotency, cancellation, collision handling and a real preview rerender after an injected encoder failure. Qt preferences were isolated using an INI directory under the approved D: test root. Worker pip check passed.

The failed 85-test run is retained at D:\LeafRayData\temp\cx01-release-regression.log. It caught a test assuming recovery had completed after 250 ms and a WinError 32 on the reopened MP4. The integration shuts the bridge down before Qt dispatches media events during sink disposal, waits for the worker's actual terminal state in the test and explicitly disposes both test windows. The corrected targeted log is D:\LeafRayData\temp\cx01-recovery-gate.log.


## CX-01 continuation combined integration · 2026-12-09

**VERIFIED** Full desktop, worker and MCP discovery ran 85 tests in 315.803 s. 84 passed. The Windows symbolic-link privilege check was skipped with WinError 1314. Worker pip check passed. Log: D:\LeafRayData\temp\cx01-continuation-full.log.

Separate landscape CPU and portrait QSV fixture runs exercised the pinned Rec.709 look, two distinct excerpts from a single file, preview-driven EBU R128 gain and AG-02 VP9 alpha compositing. The final overlay fixture gate was checked with a successful hash-pinned import in a disposable project and a denial before media access for a regular projects-root destination. See [CX-01 continuation](CX01_CONTINUATION.md).

## CX-01 Assignment 03 · 2026-12-09

**VERIFIED** Full unittest discovery ran 88 tests in 429.908 seconds before the final publication reconciliation change. 87 passed and the Windows symlink test skipped with WinError 1314. Coverage includes sandbox containment, IPC scope, continuity, both desktop formats, cancellation, recovery, QSV/CPU fallback and A/V synchronization. The log is at D:\LeafRayData\temp\cx01-assignment-03-regression.log. Worker pip check passed.

**VERIFIED** The final focused rerun passed all five cases in 56.517 seconds. It covered publication of the selected comparison revision, original revision preservation, clipping and failure fallback, immutable job replay and independent rendered J/L-cut and onset fixtures. The publication case injected a black-interval measurement and performed two actual preview renders and final publication. The log is at D:\LeafRayData\temp\cx01-assignment-03-final-targeted.log.

## Assignment 07-C application control

Use the focused synthetic suite and operator-authorized Proton check documented in the [Assignment 07-C handover](HANDOVER_A07.md). Offline CapCut draft fixture checks validate only serialized project data. Native cross-engine routing is covered by a live import, compile, preview, and export through the worker, with repeat submission checked for idempotency.

## V13 offline regression

**VERIFIED** Worker Python 52 passed and seven array tests skipped, all seven passed in AG02. 59 distinct passes, zero failures. Worker log at `D:\LeafRayData\temp\v12\regression-v13-worker.log`. After the last onset and video-duration telemetry edits 13 focused tests passed. Worker pip check found no broken requirements. The V12 synthetic and V13 public Studio gates ran separately. The QSV overlay probe intentionally exits 1 on unqualified hardware. See [execution evidence](HANDOVER_V13.md). Full historic test discovery was not run.

```powershell
$env:TEMP=$env:TMP='D:\LeafRayData\temp\v12'
$env:PYTHONUTF8='1'
$env:QT_QPA_PLATFORM='offscreen'
$env:LEAFRAY_TEST_OFFLINE_AI='1'
$env:LEAFRAY_V12_ASR=$env:LEAFRAY_V12_MATTE=$env:LEAFRAY_V13_FX='1'
$py='D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe'
$ag='D:\LeafRayData\ag02\py_env\Scripts\python.exe'
& $py -B -m unittest tests.test_v09 tests.test_v10 tests.test_v11 tests.test_v12_fx tests.test_v12_review tests.test_v12_local tests.test_v12_matte tests.test_v13_render tests.test_v13_fx tests.test_v13_qwen tests.test_v13_matte -v
& $ag -B -m unittest tests.test_v12_matte.MatteMath tests.test_v13_matte.MatteEdges
& $py -B -m unittest tests.test_v12_review tests.test_v13_render
& $py -B -m pip check
& $py -B -m tests.qualify_v13_alpha
```

## V14 creative intelligence remediation · 2026-12-14

**VERIFIED** Qwen3.5-4B Q4_K-U CPU (`-ngl 0 -t 6 -tb 8 -b 512 -ub 256 -c 4096`) + `mmproj-Qwen3.5-4B-F16.gguf` qualified via [local qualification report](QWEN_V14.md), rejecting Vulkan on shared-RAM Intel Graphics.

**VERIFIED** Focused V14/V13/V12 worker suite (`tests.test_v14_intelligence`, `tests.test_v13_render`, `tests.test_v13_qwen`, `tests.test_v12_local`) passed cleanly (`27` tests run, `26` passed, `1` opt-in live Qwen test skipped, `0` failures). Legacy `_eval_schema()` schema-drift failures in `tests/test_recovery_a04.py` and `tests/test_v08_runtime.py` predate V14.

**VERIFIED** Full offscreen Studio benchmarks executed on moving-human (`moving_human_001.webm`), multi-scene cafe (`benchmark_001`), and dialogue race (`race-6w7tzbee/raw.mp4`) with `endpoints: {}`, `denied: 0`, and sequential local inference (`Qwen3.5-4B-Q4_K-U`, `Whisper Small Q5_1`, `MediaPipe` segmentation, `OCIO/WGPU`, `Chromium`, `FFmpeg QSV`). See [V14 handover](HANDOVER_V14.md).

