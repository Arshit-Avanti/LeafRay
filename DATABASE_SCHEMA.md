# LeafRay SQLite Database Schema

**VERIFIED** Schema version `2` lives outside OneDrive under `<data_root>\projects\leafray.sqlite3` (default `D:\LeafRayData\projects\leafray.sqlite3`) with `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, `PRAGMA synchronous = NORMAL`, and `PRAGMA busy_timeout = 5000`.

## Tables

| Table | Purpose |
| --- | --- |
| `schema_migrations` | Tracks applied migration versions and timestamps. |
| `projects` | Project metadata, status (`active`, `archived`, `read_only_fixture`), monotonic `revision`, and `workspace_root`. |
| `project_revisions` | Audit trail of every project revision increment with summary and actor. |
| `jobs` | Durable job queue with state, priority (`0–100`), progress (`0.0–1.0`), retry budget, timeout, `resource_class`, lease, and result. |
| `job_attempts` | Per-attempt execution history (`running`, `succeeded`, `failed`, `cancelled`, `interrupted`). |
| `job_dependencies` | Directed acyclic dependency edges (`job_id` -> `depends_on_job_id`). |
| `job_events` | Append-only lifecycle event log per job (`submitted`, `started`, `progress`, `blocked`, `retry_scheduled`, `succeeded`, `failed`, `cancelled`, `interrupted`, `requeued`). |
| `scoped_permissions` | Scoped, revocable, expiring client grants storing `token_hash` (SHA-256) only — never plaintext tokens or credentials. |
| `idempotency_records` | `(project_id, idempotency_key)` -> `request_hash` and `job_id` to prevent duplicate execution and detect conflicting reuse. |
| `artifacts` | Validated output metadata (`artifact_id`, `project_id`, `job_id`, `kind`, `relative_path`, `sha256`, `size_bytes`, `created_at`). |
| `worker_state` | Active worker PID, status, and heartbeat. |
| `media_assets` | Schema v2 worker-owned manifest of imported immutable `.mp4` assets (`asset_id`, NTFS `file_identity`, `sha256`, `size_bytes`, `source_identity`, `streams_json`, `created_at`). |
| `export_intents` | Schema v2 durable two-phase export log (`job_id`, `stage_id`, `file_identity`, `state` in `rendering`/`validated`/`published`/`conflict`, `result_json`, `size_bytes`). |

## Backup and restore

`Database.backup_to()` stages SQLite's online `Connection.backup()` API in a temporary directory and atomically creates a new backup file (refusing existing targets or `-wal`/`-shm`/`-journal` sidecars). `Database.restore_from()` checks staged SQLite integrity and foreign keys, revokes historical grants and publishes only to a new database path. The restored database retains original project workspace references. Review those paths before serving it.
