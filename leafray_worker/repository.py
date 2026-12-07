"""Authoritative project repository with optimistic concurrency and artifact tracking."""

import hashlib
from pathlib import Path
import re
import secrets

from .db import Database, utc_now_iso
from .errors import WorkerError, WorkerFailure, audit_event
from .security import resolve_within_root, unlinked_path

PROJECT_ID_RE = re.compile(r"^[a-z][a-z0-9-]{0,39}$")


class ProjectRepository:
    """Owns project metadata, optimistic revisions, and artifact records."""

    def __init__(self, db: Database):
        self.db = db

    def create_project(
        self,
        *,
        project_id: str,
        name: str,
        workspace_root: Path,
        status: str = "active",
        actor: str = "operator",
    ) -> dict:
        """Create a new project at revision 1 under a validated workspace root."""
        if not PROJECT_ID_RE.fullmatch(project_id) or not name or len(name) > 120:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        if status not in ("active", "archived", "read_only_fixture"):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        workspace_root.mkdir(parents=True, exist_ok=True)
        safe_root = unlinked_path(workspace_root)
        now = utc_now_iso()
        with self.db.write_transaction() as conn:
            existing = conn.execute(
                "SELECT 1 FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
            if existing is not None:
                raise WorkerError(WorkerFailure.REVISION_CONFLICT)
            conn.execute(
                """
                INSERT INTO projects (project_id, name, status, revision, workspace_root, created_at, updated_at)
                VALUES (?, ?, ?, 1, ?, ?, ?)
                """,
                (project_id, name, status, str(safe_root), now, now),
            )
            conn.execute(
                """
                INSERT INTO project_revisions (project_id, revision, summary, actor, created_at)
                VALUES (?, 1, ?, ?, ?)
                """,
                (project_id, "Project created", actor, now),
            )
        audit_event("project_created")
        return self.get_project(project_id)

    def get_project(self, project_id: str) -> dict:
        """Return project state, revision, and artifact summaries."""
        if not PROJECT_ID_RE.fullmatch(project_id):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        with self.db.read_connection() as conn:
            row = conn.execute(
                """
                SELECT project_id, name, status, revision, workspace_root, created_at, updated_at
                FROM projects WHERE project_id = ?
                """,
                (project_id,),
            ).fetchone()
            if row is None:
                raise WorkerError(WorkerFailure.NOT_FOUND)
            artifacts = [
                dict(a)
                for a in conn.execute(
                    """
                    SELECT artifact_id, job_id, kind, relative_path, sha256, size_bytes, created_at
                    FROM artifacts WHERE project_id = ? ORDER BY created_at ASC
                    """,
                    (project_id,),
                ).fetchall()
            ]
            job_counts = {
                r["status"]: r["cnt"]
                for r in conn.execute(
                    "SELECT status, COUNT(*) AS cnt FROM jobs WHERE project_id = ? GROUP BY status",
                    (project_id,),
                ).fetchall()
            }
        return {
            "project_id": row["project_id"],
            "name": row["name"],
            "status": row["status"],
            "revision": int(row["revision"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "artifact_count": len(artifacts),
            "artifacts": artifacts,
            "job_counts": job_counts,
        }

    def get_workspace_root(self, project_id: str) -> Path:
        """Return the validated workspace root for a project."""
        with self.db.read_connection() as conn:
            row = conn.execute(
                "SELECT workspace_root FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
        if row is None:
            raise WorkerError(WorkerFailure.NOT_FOUND)
        return unlinked_path(Path(row["workspace_root"]))

    def advance_revision(
        self,
        *,
        project_id: str,
        expected_revision: int,
        summary: str,
        actor: str | None = None,
        auth_check=None,
    ) -> dict:
        """Atomically advance project revision if expected_revision matches."""
        if expected_revision < 1 or not summary or len(summary) > 240:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        now = utc_now_iso()
        with self.db.write_transaction() as conn:
            resolved_actor = auth_check(conn) if auth_check is not None else (actor or "operator")
            row = conn.execute(
                "SELECT revision, status FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
            if row is None:
                raise WorkerError(WorkerFailure.NOT_FOUND)
            if row["status"] == "read_only_fixture":
                raise WorkerError(WorkerFailure.DENIED)
            if int(row["revision"]) != expected_revision:
                raise WorkerError(WorkerFailure.REVISION_CONFLICT)
            new_rev = expected_revision + 1
            cur = conn.execute(
                """
                UPDATE projects SET revision = ?, updated_at = ?
                WHERE project_id = ? AND revision = ?
                """,
                (new_rev, now, project_id, expected_revision),
            )
            if cur.rowcount != 1:
                raise WorkerError(WorkerFailure.REVISION_CONFLICT)
            conn.execute(
                """
                INSERT INTO project_revisions (project_id, revision, summary, actor, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (project_id, new_rev, summary, resolved_actor, now),
            )
        audit_event("project_revision_advanced")
        return self.get_project(project_id)

    def register_artifact(
        self,
        *,
        project_id: str,
        job_id: str | None,
        kind: str,
        relative_path: str,
    ) -> dict:
        """Validate an artifact file inside the project workspace and record its SHA-256."""
        root = self.get_workspace_root(project_id)
        artifact_path = resolve_within_root(root, relative_path)
        if not artifact_path.is_file():
            raise WorkerError(WorkerFailure.NOT_FOUND)
        data = artifact_path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        artifact_id = f"art-{secrets.token_hex(8)}"
        now = utc_now_iso()
        with self.db.write_transaction() as conn:
            conn.execute(
                """
                INSERT INTO artifacts (artifact_id, project_id, job_id, kind, relative_path, sha256, size_bytes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (artifact_id, project_id, job_id, kind, relative_path, digest, len(data), now),
            )
        return {
            "artifact_id": artifact_id,
            "project_id": project_id,
            "job_id": job_id,
            "kind": kind,
            "relative_path": relative_path,
            "sha256": digest,
            "size_bytes": len(data),
            "created_at": now,
        }
