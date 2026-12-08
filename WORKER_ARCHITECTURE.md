# LeafRay Worker Architecture

**VERIFIED** `leafray_worker` (v0.5.0, schema v6) owns project state, media ingestion, proxy caching, creative briefs and template catalogs, timeline management, sandboxed rendering and footage analysis, durable job scheduling, same-user MCP IPC, and parent-PID-pinned Desktop Operator IPC.

## Components

| Module | Responsibility |
| --- | --- |
| `leafray_worker/worker.py` | `LeafRayWorker` execution loop, startup recovery (`media.recover()` + `scheduler.recover_on_startup()`), cooperative/forced cancellation, and authorized read-only/job client methods. |
| `leafray_worker/db.py` | SQLite WAL connection management, `BEGIN IMMEDIATE` write serialization, v1–v6 versioned migrations, online backup/restore. |
| `leafray_worker/timeline.py` | Versioned `TimelineSpec` v1.0 (`OutputProfile`, `VideoTrack`, `AudioTrack`, `VideoClip`, `AudioClip`, `ClipTransform`, `CropSpec`, `TransitionSpec`, extension slots) and `TimelineRepository` (`create_timeline`, `add_clip`, `trim_clip`, `split_clip`, `reorder_clips`, `set_transition`) with `REVISION_CONFLICT` guards. |
| `leafray_worker/composition.py` and `composition_render.py` | V2 frame/sample-addressed layers, transforms and keyframes. Bounded compilation into the shared FFmpeg executor. V2 preview samples original media at the same cadence as final. |
| `leafray_worker/editing.py` | Versioned planning context, typed edit proposals and validation diagnostics. Scoped, transactional and idempotent proposal application adds a reversible timeline revision. |
| `leafray_worker/compiler.py` | Deterministic `compile_render_plan()` mapping `TimelineSpec` + asset/proxy records to explicit multi-fd FFmpeg arguments (`-fd 3..N -i fd:`, VFR normalization, `fit`/`fill`/`stretch`, `xfade`, `overlay`, `amix`, `h264_qsv`/`libx264`, `-progress pipe:2`). |
| `leafray_worker/scheduler.py` | `JobScheduler` state machine, priority ordering, dependencies, idempotency, bounded retries, lease/heartbeat, recovery. |
| `leafray_worker/repository.py` | `ProjectRepository` optimistic revision checks (`expected_revision`) and SHA-256 artifact registration. |
| `leafray_worker/tasks.py` | Strictly typed job handlers, including operator-queued `footage_analysis`, `local_render` and `timeline_render`. |
| `leafray_worker/analysis_store.py` and `footage*.py` | Source-clock visual and audio analysis, evidence schema v1.0, model adapter contract, durable cache and scoped queries. |
| `leafray_worker/decoder.py` | Zero-capability `LeafRay.LocalDecoder` AppContainer + Job Object runner (`768 MiB` probe/default, `1536 MiB` render cap, CRT `lpReserved2` `fd:3..N` inheritance, `-progress pipe:2` parsing, pinned FFmpeg/FFprobe SHA-256 verification). |
| `leafray_worker/local_files.py` & `publication.py` | Fixed-drive validation, `FILE_READ_ATTRIBUTES` ancestor directory pinning, handle-safe no-clobber rename (`FILE_RENAME_INFO`), and identity-checked cleanup. |
| `leafray_worker/media_store.py` | Configurable `MediaPolicy`, multi-format allowlisted imports (`.mp4/.mov/.m4v/.m4a`, `.mkv/.webm`, `.wav/.mp3/.flac`, `.png/.jpg/.jpeg`), cached 540p proxies (`media_proxies`), QSV/CPU timeline render, output verification, `export_intents` reconciliation, and orphaned `.part` cleanup. |
| `leafray_worker/security.py` | `PermissionManager` atomic in-transaction revocable/expiring SHA-256-hashed grants and Windows path/reparse/handle checks. |
| `leafray_worker/resources.py` | `ResourceManager` laptop-tuned limits (`max_heavy_jobs=1`, `max_light_jobs=2`, RAM/disk thresholds, job temp cleanup). |
| `leafray_worker/orchestration.py` | `OrchestrationRouter` separating untrusted plan proposals from authorized worker execution. |
| `leafray_worker/ipc.py` | Concurrent overlapped pipe server with current-user DACL and HMAC challenge, endpoint descriptor helpers, scoped read-only timeline and footage methods, and operator-only media task submission. |
| `leafray_worker/templates.py` | Canonical 11 adaptive `TEMPLATE_CATALOG` families, independent `NICHE_CATALOG` taxonomy, and `CreativeIntent` brief model. |
| `leafray_worker/desktop_ipc.py` | `DesktopOperatorServer` and `DesktopPipeClient` (`\\.\pipe\leafray_desktop_*`) with current-user SID DACL, `GetNamedPipeClientProcessId` parent-PID pinning, HMAC challenge auth, and strict desktop schemas without weakening MCP `WorkerPipeServer`. |
| `leafray_worker/cli.py` | Operator CLI (`leafray_worker_cli.py`) for decoder setup, multi-format media import/list, 540p proxy generation, timeline CRUD, `render-timeline`, `job-status`, `job-cancel`, grants, backups, `serve`, and `desktop-serve` (private stdin key/PID handshake). |

See [Assignment 02](ASSIGNMENT_02_REPORT.md) for v2 composition semantics, local edit entry points, and measured rendering limits.

## Footage analysis

`analyze-footage` queues one heavy job by asset ID and optional microsecond window. FFprobe and FFmpeg open only the worker's locked original handle inside the AppContainer. FFmpeg emits bounded RGB samples and time-stamped audio measurements over inherited pipes. The worker validates and atomically commits a report and its successful job receipt. `footage-list` and `footage-get` read the persisted reports. Scoped IPC supports `footage_list` and paged `footage_read`. The planner can request specific receipt IDs and cite stable shot IDs in a proposal. [Assignment 03](ASSIGNMENT_03_REPORT.md)

## Startup, shutdown and recovery

On startup, `LeafRayWorker.startup()` acquires a Windows file lock beside the canonical database before recording the active PID in `worker_state`, reconciling `export_intents` (`media.recover()`), sweeping orphaned `.part` files left in `imports/`, `proxies/`, or non-conflict `outputs/`, and recovering interrupted jobs. See [STAGE_00_R_REPORT.md](STAGE_00_R_REPORT.md) and [ASSIGNMENT_01_REPORT.md](ASSIGNMENT_01_REPORT.md).
