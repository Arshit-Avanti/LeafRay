# LeafRay SQLite Database Schema

**VERIFIED** Schema version `1` lives outside OneDrive under `<data_root>\projects\leafray.sqlite3` (default `D:\LeafRayData\projects\leafray.sqlite3`) with `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, `PRAGMA synchronous = NORMAL`, and `PRAGMA busy_timeout = 5000`.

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
| `artifacts` | Validated output metadata (`kind`, `relative_path`, `sha256`, `size_bytes`). |
| `worker_state` | Active worker PID, status, and heartbeat. |

## Backup and restore

`Database.backup_to()` uses SQLite's online `Connection.backup()` API into a temporary file followed by atomic replace. `Database.restore_from()` checks staged SQLite integrity and foreign keys, revokes historical grants and publishes only to a new database path. The restored database retains original project workspace references. Review those paths before serving it.
