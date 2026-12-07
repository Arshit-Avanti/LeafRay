# Assignment 01/33 — Core Video Processing & First Functional Editing Engine Report

**Status**: **VERIFIED** locally on Windows 11 (`Intel Core Ultra 5 125H`, `16 GiB` RAM, zero additional software/API spend).

## 1. Architecture & Implemented Modules

- **Database Schema v3** ([db.py](leafray_worker/db.py)): Extended `media_assets` (`asset_kind`, `container_format`, `relative_path`, `has_video`, `has_audio`, `duration_seconds`) and added `media_proxies`, `timelines`, and `timeline_revisions`.
- **Multi-Format Media & Proxy Store** ([media_store.py](leafray_worker/media_store.py)): Added configurable `MediaPolicy` (`512 MiB` max asset, `4 GiB` max project, `512 MiB` max output), allowlisted container probing inside `LeafRay.LocalDecoder` (`.mp4/.mov/.m4v/.m4a`, `.mkv/.webm`, `.wav/.mp3/.flac`, `.png/.jpg/.jpeg`), audio-less & VFR video support, immutable copy-in preserving original source hashes/timestamps, cached 540p H.264/AAC proxies (`ensure_proxy`), two-phase `export_intents` reconciliation for `timeline_preview` and `timeline_final`, and startup `.part` cleanup in `imports/`, `proxies/`, and non-conflict `outputs/`.
- **Sandboxed Multi-FD AppContainer Execution** ([decoder.py](leafray_worker/decoder.py)): Implemented `run_codec_multi` passing read-only inherited input handles via Windows CRT `Startup.cbReserved2`/`lpReserved2` + `PROC_THREAD_ATTRIBUTE_HANDLE_LIST` (`-protocol_whitelist fd -f <demuxer> -fd <N> -i fd:`), `-progress pipe:2` parsing, Job Object peak memory accounting, and `RENDER_JOB_MEMORY_BYTES = 1536 MiB`.
- **Timeline Specification & Repository** ([timeline.py](leafray_worker/timeline.py)): Versioned `TimelineSpec` v1.0 (`OutputProfile` with `16:9`/`9:16`/`1:1`/`custom`, `VideoTrack`/`AudioTrack`, `VideoClip`/`AudioClip`, `ClipTransform` crop/`fit`/`fill`/`stretch`/position/opacity, `TransitionSpec` hard cut/`xfade` kinds, volume/mute/fade, plus future `effects`/`keyframes`/`captions` slots) and `TimelineRepository` (`create_timeline`, `add_clip`, `trim_clip`, `split_clip`, `reorder_clips`, `set_transition`, `REVISION_CONFLICT` protection).
- **Timeline Render Plan Compiler** ([compiler.py](leafray_worker/compiler.py)): Compiles `TimelineSpec` + asset/proxy records into deterministic FFmpeg graphs with VFR CFR normalization (`fps=`), gap black-fill, `xfade`, multi-layer `overlay`, synchronized 48 kHz stereo `anullsrc` + `amix` + `adelay` + `afade`, and `h264_qsv` / controlled `libx264` fallback.
- **Worker, IPC, CLI & Read-Only MCP** ([tasks.py](leafray_worker/tasks.py), [worker.py](leafray_worker/worker.py), [ipc.py](leafray_worker/ipc.py), [cli.py](leafray_worker/cli.py), [config.py](leafray_mcp/config.py), [service.py](leafray_mcp/service.py), [tools.py](leafray_mcp/tools.py)): Registered `timeline_render`, added `worker_endpoint.json` default PID + HMAC challenge authentication, added full CLI media/proxy/timeline/render/job subcommands, and exposed read-only `leafray_timeline_list` & `leafray_timeline_status` MCP tools while keeping raw IPC/MCP write/render paths closed.

## 2. Empirical Verification & Benchmarks (Intel Core Ultra 5 125H)

Measured in isolated sandboxed execution via `LeafRayWorker` (`h264_qsv` and controlled `libx264` fallback on a `4500 ms` `1920x1080` two-clip crossfade timeline):

| Scenario | Resolution | Encoder | Elapsed (s) | Peak Job RAM | Output Size |
| --- | --- | --- | --- | --- | --- |
| Cached 540p Proxy (`proxy_540p`) | `960x540` @ `30 fps` | `h264_qsv` | — | — | `586,766 B` |
| Proxy-Backed Timeline Preview (`preview_qsv`) | `960x540` (`used_proxies=1`) | `h264_qsv` | `3.687 s` | `391,237,632 B` (`~373.1 MiB`) | `559,091 B` |
| Full HD Timeline Master (`final_1080p_qsv`) | `1920x1080` (`used_proxies=0`) | `h264_qsv` | `5.187 s` | `473,587,712 B` (`~451.6 MiB`) | `1,904,931 B` |
| Full HD Controlled CPU Fallback (`final_1080p_cpu`) | `1920x1080` (`used_proxies=0`) | `libx264` | `4.532 s` | `1,519,943,680 B` (`~1449.5 MiB`) | `1,967,091 B` |

Synthetic output validation in [test_assignment01.py](tests/test_assignment01.py) verified FFprobe geometry/duration/A-V sync, RGB pixel sampling across trimmed/split/reordered clips, mid-crossfade blend values, PNG overlay coordinates, `9:16` `fit` letterbox vs `fill` crop frames, and `volumedetect` audibility (`> -30 dB`) where WAV audio backed a silent video clip.

## 3. Regression & Dependency Verification

- Full suite (`python -B -m unittest discover -s tests -v`): **60 tests in 185.293 s** — **59 passed**, **0 failures**, **1 skipped** (`test_symlink`, Windows error 1314).
- Dependency check (`python -m pip check`): exit code `0` (`No broken requirements found.`).
- Zero paid API calls, zero model credits spent, zero workspace credential/media leaks.
