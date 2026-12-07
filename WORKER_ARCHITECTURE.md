# LeafRay Stage 00-D Worker Architecture

**VERIFIED** Stage 00-D introduces `leafray_worker`, one authoritative local Python 3.12 service owning mutable project state, SQLite persistence, durable job scheduling, resource enforcement, and same-user Windows Named Pipe IPC.

## Components

| Module | Responsibility |
| --- | --- |
| `leafray_worker/worker.py` | `LeafRayWorker` execution loop, startup recovery, cooperative/forced cancellation, and authorized client methods. |
| `leafray_worker/db.py` | SQLite WAL connection management, `BEGIN IMMEDIATE` write serialization, versioned migrations, online backup/restore. |
| `leafray_worker/scheduler.py` | `JobScheduler` state machine, priority ordering, dependencies, idempotency, bounded retries, lease/heartbeat, recovery. |
| `leafray_worker/repository.py` | `ProjectRepository` optimistic revision checks (`expected_revision`) and SHA-256 artifact registration. |
| `leafray_worker/tasks.py` | `TaskRegistry` allowlist of strictly typed handlers (`noop_echo`, `synthetic_probe`, `synthetic_preview`, `failing_task`). |
| `leafray_worker/security.py` | `PermissionManager` revocable/expiring SHA-256-hashed grants and Windows path/reparse/handle checks. |
| `leafray_worker/resources.py` | `ResourceManager` laptop-tuned limits (`max_heavy_jobs=1`, `max_light_jobs=2`, RAM/disk thresholds, job temp cleanup). |
| `leafray_worker/orchestration.py` | `OrchestrationRouter` separating untrusted plan proposals from authorized worker execution. |
| `leafray_worker/ipc.py` | `WorkerPipeServer` and `WorkerPipeClient` over `\\.\pipe\leafray_*` with current-user SID DACL and `PIPE_REJECT_REMOTE_CLIENTS`. |
| `leafray_worker/cli.py` | Local CLI (`leafray_worker_cli.py`) for DB setup, projects, grants, backups, and daemon operation without external AI. |

## Startup, shutdown and recovery

```powershell
$python = 'D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe'
& $python leafray_worker_cli.py --data-root D:\LeafRayData health
& $python leafray_worker_cli.py --data-root D:\LeafRayData serve --pipe-name '\\.\pipe\leafray_worker_dev'
```

On startup, `LeafRayWorker.startup()` acquires a Windows file lock beside the canonical database before recording the active PID in `worker_state` and recovering interrupted runs. Jobs with remaining retry budget are requeued, and jobs with pending cancellation are marked `cancelled`. File publication and job completion still require crash reconciliation before production use. [Foundation audit](FOUNDATION_AUDIT.md)
