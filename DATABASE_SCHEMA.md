# LeafRay SQLite Database Schema

**VERIFIED** Schema version `6` lives outside OneDrive under `<data_root>\projects\leafray.sqlite3` (default `D:\LeafRayData\projects\leafray.sqlite3`) with `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, `PRAGMA synchronous = NORMAL`, and `PRAGMA busy_timeout = 5000`.

## Tables

| Table | Purpose |
| --- | --- |
| `schema_migrations` | Tracks applied migration versions and timestamps (v1–v6). |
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
| `media_assets` | Schema v2/v3 worker-owned manifest of imported immutable assets (`asset_id`, NTFS `file_identity`, `sha256`, `size_bytes`, `source_identity`, `streams_json`, `created_at`, plus v3 `asset_kind`, `container_format`, `relative_path`, `has_video`, `has_audio`, `duration_seconds`). |
| `media_proxies` | Schema v3 cached 540p H.264/AAC proxy metadata (`asset_id`, `project_id`, `relative_path`, `file_identity`, `sha256`, `size_bytes`, `width`, `height`, `fps`, `created_at`). |
| `timelines` | Schema v3 project timeline state (`timeline_id`, `project_id`, `name`, monotonic `revision`, canonical `spec_json`, `spec_sha256`, `created_at`, `updated_at`). |
| `timeline_revisions` | Schema v3 immutable revision history (`timeline_id`, `revision`, `spec_json`, `spec_sha256`, `summary`, `actor`, `created_at`). |
| `timeline_proposals` | Schema v4 receipt keyed by timeline and proposal ID. Stores canonical request hash, bounded producer provenance and a foreign key to the resulting revision. |
| `footage_analyses` | Schema v5 validated JSON reports with opaque ID, project, asset, source SHA-256, configuration SHA-256, coverage, schema and engine versions, creation time and cache eligibility. |
| `project_briefs` | Schema v6 creative intent storage per project (`prompt`, `niche`, `sub_niche`, `template_id`, `audience`, `objective`, `platform`, `brand_name`, `brand_accent_hex`, `brand_constraints_json`, `target_duration_seconds`, `aspect_ratio`, `render_quality_preset`, `updated_at`). |
| `export_intents` | Schema v2 durable two-phase export log (`job_id`, `stage_id`, `file_identity`, `state` in `rendering`/`validated`/`published`/`conflict`, `result_json`, `size_bytes`). |

Render jobs store the pinned timeline ID, revision, and spec hash in their durable payload. The completed job result links those fields to the artifact, whose row retains the job ID. V4 adds proposal receipts without rewriting earlier specifications or hashes.

V5 adds a partial unique cache index on project, asset, source digest and configuration digest for reusable reports. Report insertion, job success and receipt publication share one transaction. Optional model failures can publish a deterministic report while keeping the job eligible for a fresh analysis on re-submission. Original media, frame pixels and PCM are outside the report store.

## Backup and restore

`Database.backup_to()` stages SQLite's online `Connection.backup()` API in a temporary directory and atomically creates a new backup file (refusing existing targets or `-wal`/`-shm`/`-journal` sidecars). `Database.restore_from()` checks staged SQLite integrity and foreign keys, revokes historical grants and publishes only to a new database path. The restored database retains original project workspace references. Review those paths before serving it.
