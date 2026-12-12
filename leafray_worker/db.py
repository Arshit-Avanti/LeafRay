"""SQLite persistence, versioned migrations, and online backup/restore."""

from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
from typing import Iterator

from .errors import WorkerError, WorkerFailure

MIGRATIONS: list[tuple[int, str, str]] = [
    (
        1,
        "Initial Stage 00-D worker, project, job queue, permission, and artifact schema.",
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL,
            description TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS projects (
            project_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('active', 'archived', 'read_only_fixture')),
            revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
            workspace_root TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS project_revisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
            revision INTEGER NOT NULL CHECK (revision >= 1),
            summary TEXT NOT NULL,
            actor TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (project_id, revision)
        );

        CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
            task_type TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN (
                'queued', 'running', 'succeeded', 'failed',
                'cancellation_requested', 'cancelled', 'interrupted', 'blocked'
            )),
            priority INTEGER NOT NULL DEFAULT 50 CHECK (priority BETWEEN 0 AND 100),
            progress REAL NOT NULL DEFAULT 0.0 CHECK (progress >= 0.0 AND progress <= 1.0),
            attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
            max_attempts INTEGER NOT NULL DEFAULT 3 CHECK (max_attempts BETWEEN 1 AND 10),
            retry_delay_seconds REAL NOT NULL DEFAULT 0.2 CHECK (retry_delay_seconds >= 0.0),
            next_run_at TEXT,
            timeout_seconds REAL NOT NULL DEFAULT 30.0 CHECK (timeout_seconds > 0.0),
            resource_class TEXT NOT NULL DEFAULT 'light' CHECK (resource_class IN ('light', 'heavy')),
            idempotency_key TEXT,
            error_code TEXT,
            error_message TEXT,
            result_json TEXT,
            worker_id TEXT,
            lease_expires_at TEXT,
            heartbeat_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            started_at TEXT,
            completed_at TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_jobs_status_priority
            ON jobs(status, priority DESC, created_at ASC);
        CREATE INDEX IF NOT EXISTS idx_jobs_project
            ON jobs(project_id, created_at DESC);

        CREATE TABLE IF NOT EXISTS job_attempts (
            attempt_id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
            attempt_number INTEGER NOT NULL CHECK (attempt_number >= 1),
            worker_id TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('running', 'succeeded', 'failed', 'cancelled', 'interrupted')),
            error_code TEXT,
            error_message TEXT,
            started_at TEXT NOT NULL,
            ended_at TEXT,
            UNIQUE (job_id, attempt_number)
        );

        CREATE TABLE IF NOT EXISTS job_dependencies (
            job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
            depends_on_job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
            PRIMARY KEY (job_id, depends_on_job_id),
            CHECK (job_id != depends_on_job_id)
        );

        CREATE TABLE IF NOT EXISTS job_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
            event_type TEXT NOT NULL,
            status TEXT,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_job_events_job
            ON job_events(job_id, event_id ASC);

        CREATE TABLE IF NOT EXISTS scoped_permissions (
            grant_id TEXT PRIMARY KEY,
            client_id TEXT NOT NULL,
            project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
            scopes_json TEXT NOT NULL,
            token_hash TEXT NOT NULL,
            revoked INTEGER NOT NULL DEFAULT 0 CHECK (revoked IN (0, 1)),
            expires_at TEXT,
            created_at TEXT NOT NULL,
            revoked_at TEXT
        );

        CREATE TABLE IF NOT EXISTS idempotency_records (
            project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
            idempotency_key TEXT NOT NULL,
            request_hash TEXT NOT NULL,
            job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            PRIMARY KEY (project_id, idempotency_key)
        );

        CREATE TABLE IF NOT EXISTS artifacts (
            artifact_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
            job_id TEXT REFERENCES jobs(job_id) ON DELETE SET NULL,
            kind TEXT NOT NULL,
            relative_path TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            size_bytes INTEGER NOT NULL CHECK (size_bytes >= 0),
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS worker_state (
            worker_id TEXT PRIMARY KEY,
            status TEXT NOT NULL CHECK (status IN ('starting', 'running', 'stopping', 'stopped')),
            pid INTEGER NOT NULL,
            started_at TEXT NOT NULL,
            heartbeat_at TEXT NOT NULL,
            active_heavy_job_id TEXT,
            active_light_count INTEGER NOT NULL DEFAULT 0 CHECK (active_light_count >= 0)
        );
        """,
    ),
    (2, "Worker-owned media manifest and durable local export intents.", """
        CREATE TABLE media_assets (
            asset_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(project_id),
            file_identity TEXT NOT NULL, sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL,
            source_identity TEXT NOT NULL, streams_json TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE export_intents (
            job_id TEXT PRIMARY KEY REFERENCES jobs(job_id),
            stage_id TEXT NOT NULL, file_identity TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('rendering','validated','published','conflict')),
            result_json TEXT, size_bytes INTEGER
        );
    """),
    (3, "Multi-format media assets, 540p proxies, and versioned project timelines.", """
        ALTER TABLE media_assets ADD COLUMN asset_kind TEXT NOT NULL DEFAULT 'video';
        ALTER TABLE media_assets ADD COLUMN container_format TEXT NOT NULL DEFAULT 'mov';
        ALTER TABLE media_assets ADD COLUMN relative_path TEXT NOT NULL DEFAULT '';
        ALTER TABLE media_assets ADD COLUMN has_video INTEGER NOT NULL DEFAULT 1;
        ALTER TABLE media_assets ADD COLUMN has_audio INTEGER NOT NULL DEFAULT 1;
        ALTER TABLE media_assets ADD COLUMN duration_seconds REAL NOT NULL DEFAULT 0.0;

        CREATE TABLE IF NOT EXISTS media_proxies (
            asset_id TEXT PRIMARY KEY REFERENCES media_assets(asset_id) ON DELETE CASCADE,
            project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
            relative_path TEXT NOT NULL,
            file_identity TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            size_bytes INTEGER NOT NULL,
            width INTEGER NOT NULL,
            height INTEGER NOT NULL,
            fps REAL NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS timelines (
            timeline_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
            spec_json TEXT NOT NULL,
            spec_sha256 TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS timeline_revisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timeline_id TEXT NOT NULL REFERENCES timelines(timeline_id) ON DELETE CASCADE,
            revision INTEGER NOT NULL CHECK (revision >= 1),
            spec_json TEXT NOT NULL,
            spec_sha256 TEXT NOT NULL,
            summary TEXT NOT NULL,
            actor TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (timeline_id, revision)
        );
    """),

    (4, "Idempotent scoped timeline proposal application.", """
        CREATE TABLE timeline_proposals (
            timeline_id TEXT NOT NULL REFERENCES timelines(timeline_id) ON DELETE CASCADE,
            proposal_id TEXT NOT NULL,
            request_sha256 TEXT NOT NULL,
            provenance_json TEXT NOT NULL,
            revision INTEGER NOT NULL,
            PRIMARY KEY (timeline_id, proposal_id),
            FOREIGN KEY (timeline_id, revision) REFERENCES timeline_revisions(timeline_id, revision)
        );
    """),
    (5, "Versioned footage evidence and integrity-keyed analysis reuse.", """
        CREATE TABLE footage_analyses (
            analysis_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
            asset_id TEXT NOT NULL REFERENCES media_assets(asset_id) ON DELETE CASCADE,
            source_sha256 TEXT NOT NULL,
            configuration_sha256 TEXT NOT NULL,
            start_us INTEGER NOT NULL CHECK(start_us >= 0),
            end_us INTEGER NOT NULL CHECK(end_us > start_us),
            schema_version TEXT NOT NULL,
            engine_version TEXT NOT NULL,
            reusable INTEGER NOT NULL CHECK(reusable IN (0, 1)),
            created_at TEXT NOT NULL,
            result_json TEXT NOT NULL
        );
        CREATE UNIQUE INDEX footage_analyses_cache
            ON footage_analyses(project_id, asset_id, source_sha256, configuration_sha256) WHERE reusable=1;
        CREATE INDEX footage_analyses_asset
            ON footage_analyses(project_id, asset_id, created_at DESC, analysis_id DESC);
    """),
    (6, "Project creative briefs (independent niche, sub-niche, 11-template intent, and delivery settings).", """
        CREATE TABLE IF NOT EXISTS project_briefs (
            project_id TEXT PRIMARY KEY REFERENCES projects(project_id) ON DELETE CASCADE,
            prompt TEXT NOT NULL DEFAULT '',
            niche TEXT NOT NULL DEFAULT 'General Creator',
            sub_niche TEXT NOT NULL DEFAULT '',
            template_id TEXT NOT NULL DEFAULT 'ai-auto-director',
            audience TEXT NOT NULL DEFAULT '',
            objective TEXT NOT NULL DEFAULT '',
            platform TEXT NOT NULL DEFAULT 'YouTube',
            brand_name TEXT NOT NULL DEFAULT '',
            brand_accent_hex TEXT NOT NULL DEFAULT '#2DD4BF',
            brand_constraints_json TEXT NOT NULL DEFAULT '[]',
            target_duration_seconds INTEGER NOT NULL DEFAULT 30 CHECK(target_duration_seconds BETWEEN 3 AND 300),
            aspect_ratio TEXT NOT NULL DEFAULT '16:9' CHECK(aspect_ratio IN ('16:9', '9:16', '1:1')),
            render_quality_preset TEXT NOT NULL DEFAULT 'standard' CHECK(render_quality_preset IN ('preview', 'standard', 'high')),
            updated_at TEXT NOT NULL
        );
    """),
]


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


class Database:
    """Authoritative SQLite persistence manager with WAL and versioned migrations."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._apply_migrations()

    def connect(self) -> sqlite3.Connection:
        """Open a configured SQLite connection with foreign keys and busy timeout."""
        conn = sqlite3.connect(self.db_path, timeout=15.0, isolation_level=None)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout = 15000;")
            conn.execute("PRAGMA foreign_keys = ON;")
            for attempt in range(5):
                try:
                    conn.execute("PRAGMA journal_mode = WAL;")
                    break
                except sqlite3.OperationalError:
                    if attempt == 4:
                        raise
                    time.sleep(0.05 * (attempt + 1))
            conn.execute("PRAGMA synchronous = NORMAL;")
            return conn
        except Exception:
            conn.close()
            raise

    @contextmanager
    def write_transaction(self) -> Iterator[sqlite3.Connection]:
        """Execute a serialized IMMEDIATE write transaction."""
        conn = self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            yield conn
            conn.execute("COMMIT;")
        except Exception as exc:
            try:
                conn.execute("ROLLBACK;")
            except sqlite3.Error:
                pass
            if isinstance(exc, WorkerError):
                raise
            if isinstance(exc, sqlite3.Error):
                raise WorkerError(WorkerFailure.DATABASE_ERROR) from None
            raise
        finally:
            conn.close()

    @contextmanager
    def read_connection(self) -> Iterator[sqlite3.Connection]:
        """Read a consistent snapshot across queries on this connection."""
        conn = self.connect()
        try:
            conn.execute("PRAGMA query_only = ON;")
            conn.execute("BEGIN;")
            yield conn
        except sqlite3.Error:
            raise WorkerError(WorkerFailure.DATABASE_ERROR) from None
        finally:
            conn.close()

    def _apply_migrations(self) -> None:
        with self.write_transaction() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL,
                    description TEXT NOT NULL
                );
                """
            )
            applied = {
                row["version"]
                for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }
            for version, description, sql in MIGRATIONS:
                if version not in applied:
                    # executescript() commits an existing transaction on Python 3.12.
                    statement = ""
                    for line in sql.splitlines(keepends=True):
                        statement += line
                        if sqlite3.complete_statement(statement):
                            conn.execute(statement)
                            statement = ""
                    if statement.strip():
                        raise WorkerError(WorkerFailure.DATABASE_ERROR)
                    conn.execute(
                        "INSERT INTO schema_migrations (version, applied_at, description) VALUES (?, ?, ?)",
                        (version, utc_now_iso(), description),
                    )

    def current_version(self) -> int:
        """Return the highest applied migration version."""
        with self.read_connection() as conn:
            row = conn.execute("SELECT COALESCE(MAX(version), 0) AS v FROM schema_migrations").fetchone()
            return int(row["v"])

    def integrity_check(self) -> bool:
        """Run SQLite PRAGMA integrity_check."""
        with self.read_connection() as conn:
            row = conn.execute("PRAGMA integrity_check;").fetchone()
            return row is not None and row[0] == "ok"

    def backup_to(self, target_path: Path) -> None:
        """Create a consistent online SQLite backup at target_path."""
        target_path.parent.mkdir(parents=True, exist_ok=True)
        if target_path.exists() or target_path.is_symlink() or target_path in (
                Path(str(self.db_path) + suffix) for suffix in ("-wal", "-shm", "-journal")):
            raise WorkerError(WorkerFailure.DENIED)
        with TemporaryDirectory(prefix=".leafray-backup-", dir=target_path.parent) as scratch:
            staged = Path(scratch) / "database.sqlite3"
            with closing(self.connect()) as src, closing(sqlite3.connect(staged)) as dst:
                src.backup(dst)
            try:
                staged.rename(target_path)
            except FileExistsError:
                raise WorkerError(WorkerFailure.DENIED) from None

    @classmethod
    def restore_from(cls, backup_path: Path, target_db_path: Path) -> "Database":
        """Validate a staged backup and publish it to a new database path."""
        if not backup_path.is_file():
            raise WorkerError(WorkerFailure.NOT_FOUND)
        if target_db_path.exists():
            raise WorkerError(WorkerFailure.DENIED)
        target_db_path.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".leafray-restore-", dir=target_db_path.parent) as scratch:
            staged_path = Path(scratch) / "restored.sqlite3"
            src = sqlite3.connect(backup_path.resolve().as_uri() + "?mode=ro", uri=True)
            try:
                dst = sqlite3.connect(staged_path)
                try:
                    src.backup(dst)
                    if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise WorkerError(WorkerFailure.DATABASE_ERROR)
                    if dst.execute("PRAGMA foreign_key_check").fetchone() is not None:
                        raise WorkerError(WorkerFailure.DATABASE_ERROR)
                finally:
                    dst.close()
            finally:
                src.close()
            staged = cls(staged_path)
            # Revoke historical credentials before the restored copy is opened.
            with staged.write_transaction() as conn:
                conn.execute(
                    "UPDATE scoped_permissions SET revoked = 1, revoked_at = ? WHERE revoked = 0",
                    (utc_now_iso(),),
                )
            try:
                staged_path.rename(target_db_path)  # No replacement on Windows.
            except FileExistsError:
                raise WorkerError(WorkerFailure.DENIED) from None
        return cls(target_db_path)
