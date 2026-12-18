"""Authoritative project repository with optimistic concurrency and artifact tracking."""

import hashlib
import json
from pathlib import Path
import re
import secrets

from .db import Database, utc_now_iso
from .errors import WorkerError, WorkerFailure, audit_event
from .security import resolve_within_root, unlinked_path
from .templates import CreativeChoicesModel, CreativeIntent, TEMPLATE_BY_ID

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

    def list_projects(self, limit: int = 100) -> list[dict]:
        """List projects ordered by most recently updated with summary counts and creative intent."""
        with self.db.read_connection() as conn:
            rows = conn.execute(
                """
                SELECT
                    p.project_id, p.name, p.status, p.revision, p.created_at, p.updated_at,
                    (SELECT COUNT(*) FROM media_assets m WHERE m.project_id = p.project_id) AS asset_count,
                    (SELECT COUNT(*) FROM timelines t WHERE t.project_id = p.project_id) AS timeline_count,
                    (SELECT COUNT(*) FROM artifacts a WHERE a.project_id = p.project_id) AS artifact_count,
                    (SELECT COUNT(*) FROM footage_analyses fa WHERE fa.project_id = p.project_id) AS analysis_count,
                    (SELECT COUNT(*) FROM jobs j WHERE j.project_id = p.project_id AND j.status IN ('queued','running','blocked','cancellation_requested')) AS active_job_count,
                    b.template_id, b.niche, b.sub_niche, b.aspect_ratio, b.prompt
                FROM projects p
                LEFT JOIN project_briefs b ON b.project_id = p.project_id
                ORDER BY p.updated_at DESC, p.created_at DESC
                LIMIT ?
                """,
                (max(1, min(limit, 200)),),
            ).fetchall()
        items = []
        for r in rows:
            items.append({
                "project_id": r["project_id"],
                "name": r["name"],
                "status": r["status"],
                "revision": int(r["revision"]),
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
                "asset_count": int(r["asset_count"]),
                "timeline_count": int(r["timeline_count"]),
                "artifact_count": int(r["artifact_count"]),
                "analysis_count": int(r["analysis_count"]),
                "active_job_count": int(r["active_job_count"]),
                "template_id": r["template_id"] or "ai-auto-director",
                "niche": r["niche"] or "General Creator",
                "sub_niche": r["sub_niche"] or "",
                "aspect_ratio": r["aspect_ratio"] or "16:9",
                "prompt": r["prompt"] or "",
            })
        return items

    def get_creative_intent(self, project_id: str) -> dict:
        """Return persisted creative intent for a project or validated defaults."""
        if not PROJECT_ID_RE.fullmatch(project_id):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        with self.db.read_connection() as conn:
            proj = conn.execute("SELECT 1 FROM projects WHERE project_id = ?", (project_id,)).fetchone()
            if proj is None:
                raise WorkerError(WorkerFailure.NOT_FOUND)
            row = conn.execute(
                "SELECT * FROM project_briefs WHERE project_id = ?", (project_id,)
            ).fetchone()
            choices_row = None
            has_choices_tbl = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='project_creative_choices'"
            ).fetchone()
            if has_choices_tbl is not None:
                choices_row = conn.execute(
                    "SELECT choices_json FROM project_creative_choices WHERE project_id = ?",
                    (project_id,),
                ).fetchone()
        choices_payload = CreativeChoicesModel().model_dump(mode="json")
        bollywood_sounds = False
        visual_archetype = "auto"
        if choices_row is not None:
            try:
                raw_c = json.loads(choices_row["choices_json"])
                if isinstance(raw_c, dict):
                    bollywood_sounds = bool(raw_c.pop("bollywood_sounds", False))
                    visual_archetype = str(raw_c.pop("visual_archetype", "auto") or "auto")
                choices_payload = CreativeChoicesModel.model_validate(raw_c).model_dump(mode="json")
            except Exception:
                pass
        if row is None:
            return CreativeIntent(
                creative_choices=choices_payload,
                bollywood_sounds=bollywood_sounds,
                visual_archetype=visual_archetype,
            ).model_dump(mode="json") | {"updated_at": None}
        return {
            "prompt": row["prompt"],
            "niche": row["niche"],
            "sub_niche": row["sub_niche"],
            "template_id": row["template_id"],
            "audience": row["audience"],
            "objective": row["objective"],
            "platform": row["platform"],
            "brand_name": row["brand_name"],
            "brand_accent_hex": row["brand_accent_hex"],
            "brand_constraints": json.loads(row["brand_constraints_json"]),
            "target_duration_seconds": int(row["target_duration_seconds"]),
            "aspect_ratio": row["aspect_ratio"],
            "render_quality_preset": row["render_quality_preset"],
            "creative_choices": choices_payload,
            "bollywood_sounds": bollywood_sounds,
            "visual_archetype": visual_archetype,
            "updated_at": row["updated_at"],
        }

    def save_creative_intent(self, project_id: str, raw_intent: dict) -> dict:
        """Validate and persist creative brief, independent niche, and template choice."""
        if not PROJECT_ID_RE.fullmatch(project_id):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        intent = CreativeIntent.model_validate(raw_intent)
        if intent.template_id not in TEMPLATE_BY_ID:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        now = utc_now_iso()
        with self.db.write_transaction() as conn:
            proj = conn.execute("SELECT status FROM projects WHERE project_id = ?", (project_id,)).fetchone()
            if proj is None:
                raise WorkerError(WorkerFailure.NOT_FOUND)
            if proj["status"] == "read_only_fixture":
                raise WorkerError(WorkerFailure.DENIED)
            conn.execute(
                """
                INSERT INTO project_briefs (
                    project_id, prompt, niche, sub_niche, template_id, audience, objective,
                    platform, brand_name, brand_accent_hex, brand_constraints_json,
                    target_duration_seconds, aspect_ratio, render_quality_preset, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    prompt=excluded.prompt,
                    niche=excluded.niche,
                    sub_niche=excluded.sub_niche,
                    template_id=excluded.template_id,
                    audience=excluded.audience,
                    objective=excluded.objective,
                    platform=excluded.platform,
                    brand_name=excluded.brand_name,
                    brand_accent_hex=excluded.brand_accent_hex,
                    brand_constraints_json=excluded.brand_constraints_json,
                    target_duration_seconds=excluded.target_duration_seconds,
                    aspect_ratio=excluded.aspect_ratio,
                    render_quality_preset=excluded.render_quality_preset,
                    updated_at=excluded.updated_at
                """,
                (
                    project_id,
                    intent.prompt,
                    intent.niche,
                    intent.sub_niche,
                    intent.template_id,
                    intent.audience,
                    intent.objective,
                    intent.platform,
                    intent.brand_name,
                    intent.brand_accent_hex,
                    json.dumps(intent.brand_constraints),
                    intent.target_duration_seconds,
                    intent.aspect_ratio,
                    intent.render_quality_preset,
                    now,
                ),
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS project_creative_choices (
                    project_id TEXT PRIMARY KEY REFERENCES projects(project_id) ON DELETE CASCADE,
                    choices_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                INSERT INTO project_creative_choices (project_id, choices_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    choices_json=excluded.choices_json,
                    updated_at=excluded.updated_at
                """,
                (
                    project_id,
                    json.dumps(
                        intent.creative_choices.model_dump(mode="json")
                        | {
                            "bollywood_sounds": bool(intent.bollywood_sounds),
                            "visual_archetype": str(getattr(intent, "visual_archetype", "auto") or "auto"),
                        }
                    ),
                    now,
                ),
            )
            conn.execute("UPDATE projects SET updated_at = ? WHERE project_id = ?", (now, project_id))
        audit_event("creative_intent_saved")
        return self.get_creative_intent(project_id)

    def get_artifact(self, project_id: str, artifact_id: str) -> dict:
        """Return a single project-scoped artifact record."""
        if not PROJECT_ID_RE.fullmatch(project_id) or not artifact_id:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        with self.db.read_connection() as conn:
            row = conn.execute(
                """
                SELECT artifact_id, project_id, job_id, kind, relative_path, sha256, size_bytes, created_at
                FROM artifacts WHERE project_id = ? AND artifact_id = ?
                """,
                (project_id, artifact_id),
            ).fetchone()
        if row is None:
            raise WorkerError(WorkerFailure.NOT_FOUND)
        return dict(row)
