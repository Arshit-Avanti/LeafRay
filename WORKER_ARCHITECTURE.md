# LeafRay Stage 00-D Worker Architecture

**VERIFIED** Stage 00-D introduces `leafray_worker`, one authoritative local Python 3.12 service owning mutable project state, SQLite persistence, durable job scheduling, resource enforcement, and same-user Windows Named Pipe IPC.

## Components

| Module | Responsibility |
| --- | --- |
| `leafray_worker/worker.py` | `LeafRayWorker` execution loop, startup recovery, cooperative/forced cancellation, and authorized client methods. |
| `leafray_worker/db.py` | SQLite WAL connection management, `BEGIN IMMEDIATE` write serialization, versioned migrations, online backup/restore. |
| `leafray_worker/scheduler.py` | `JobScheduler` state machine, priority ordering, dependencies, idempotency, bounded retries, lease/heartbeat, recovery. |
| `leafray_worker/repository.py` | `ProjectRepository` optimistic revision checks (`expected_revision`) and SHA-256 artifact registration. |
| `leafray_worker/tasks.py` | `TaskRegistry` allowlist of strictly typed handlers (`local_render`, `noop_echo`, `synthetic_probe`, `synthetic_preview`, `failing_task`). |
| `leafray_worker/decoder.py` | Zero-capability `LeafRay.LocalDecoder` AppContainer + Job Object runner with pinned FFmpeg/FFprobe SHA-256 verification. |
| `leafray_worker/local_files.py` & `publication.py` | Fixed-drive validation, `FILE_READ_ATTRIBUTES` ancestor directory pinning, handle-safe no-clobber rename (`FILE_RENAME_INFO`), and identity-checked cleanup. |
| `leafray_worker/media_store.py` | Worker-owned `.mp4` imports (`media_assets`), QSV H.264 render with CPU `libx264` fallback, fragmented MP4 validation, and crash reconciliation. |
| `leafray_worker/security.py` | `PermissionManager` atomic in-transaction revocable/expiring SHA-256-hashed grants and Windows path/reparse/handle checks. |
| `leafray_worker/resources.py` | `ResourceManager` laptop-tuned limits (`max_heavy_jobs=1`, `max_light_jobs=2`, RAM/disk thresholds, job temp cleanup). |
| `leafray_worker/orchestration.py` | `OrchestrationRouter` separating untrusted plan proposals from authorized worker execution. |
| `leafray_worker/ipc.py` | Concurrent overlapped `WorkerPipeServer` (`FILE_FLAG_FIRST_PIPE_INSTANCE`, `5000 ms` deadlines, current-user DACL) and `WorkerPipeClient` verifying server PID/SID and optional HMAC challenge before sending grants. |
| `leafray_worker/cli.py` | Local CLI (`leafray_worker_cli.py`) for `setup-decoder`, `import-media`, `local-render`, DB setup, projects, grants, backups, and daemon operation. |

## Startup, shutdown and recovery

```powershell
$python = 'D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe'
& $python leafray_worker_cli.py setup-decoder
& $python leafray_worker_cli.py --data-root D:\LeafRayData health
& $python leafray_worker_cli.py --data-root D:\LeafRayData serve --pipe-name '\\.\pipe\leafray_worker_dev'
```

On startup, `LeafRayWorker.startup()` acquires a Windows file lock beside the canonical database before recording the active PID in `worker_state`, reconciling `export_intents` (`media.recover()`), and recovering interrupted runs. Jobs with remaining retry budget are requeued, `validated` exports are atomically published via `FILE_RENAME_INFO`, and conflicts preserve both files for inspection. [Stage 00-R report](STAGE_00_R_REPORT.md)
