"""Durable SQLite job scheduler, state machine, retries, cancellation, and recovery."""

from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import secrets
from typing import Any

from .db import Database, utc_now_iso
from .errors import WorkerError, WorkerFailure, audit_event
from .production import PRODUCTION_TASK
from .tasks import TaskRegistry

JOB_STATES = frozenset({
    "queued",
    "running",
    "succeeded",
    "failed",
    "cancellation_requested",
    "cancelled",
    "interrupted",
    "blocked",
})

TERMINAL_STATES = frozenset({"succeeded", "failed", "cancelled"})

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "queued": frozenset({"running", "blocked", "failed", "cancelled", "cancellation_requested"}),
    "blocked": frozenset({"queued", "failed", "cancelled"}),
    "running": frozenset({"succeeded", "failed", "queued", "cancellation_requested", "cancelled", "interrupted"}),
    "cancellation_requested": frozenset({"cancelled", "interrupted", "succeeded", "failed"}),
    "interrupted": frozenset({"queued", "failed", "cancelled"}),
    "succeeded": frozenset(),
    "failed": frozenset(),
    "cancelled": frozenset(),
}


def validate_transition(current: str, target: str) -> None:
    """Enforce valid job lifecycle transitions."""
    if current not in ALLOWED_TRANSITIONS or target not in ALLOWED_TRANSITIONS[current]:
        raise WorkerError(WorkerFailure.INVALID_TRANSITION)


def compute_request_hash(
    project_id: str,
    task_type: str,
    payload: dict[str, Any],
    depends_on: list[str],
    *,
    priority: int = 50,
    max_attempts: int = 3,
    retry_delay_seconds: float = 0.2,
    timeout_seconds: float = 30.0,
) -> str:
    """Canonical SHA-256 hash of a job submission request for idempotency checks."""
    canonical = json.dumps(
        {
            "project_id": project_id,
            "task_type": task_type,
            "payload": payload,
            "depends_on": sorted(depends_on),
            "priority": priority,
            "max_attempts": max_attempts,
            "retry_delay_seconds": retry_delay_seconds,
            "timeout_seconds": timeout_seconds,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class JobScheduler:
    """Persistent job lifecycle manager backed by SQLite."""

    def __init__(self, db: Database, registry: TaskRegistry, worker_id: str, lease_seconds: float = 10.0):
        self.db = db
        self.registry = registry
        self.worker_id = worker_id
        self.lease_seconds = lease_seconds

    def submit_job(
        self,
        *,
        project_id: str,
        task_type: str,
        payload: dict[str, Any],
        priority: int = 50,
        max_attempts: int = 3,
        retry_delay_seconds: float = 0.2,
        timeout_seconds: float = 30.0,
        idempotency_key: str | None = None,
        depends_on: list[str] | None = None,
        expected_revision: int | None = None,
        auth_check=None,
        _connection=None,
    ) -> dict[str, Any]:
        """Validate and persist a new job, enforcing idempotency, dependencies, and optional revision."""
        if (not 0 <= priority <= 100 or not 1 <= max_attempts <= 10
                or not math.isfinite(timeout_seconds) or timeout_seconds <= 0
                or not 0 <= retry_delay_seconds <= timedelta(days=1).total_seconds()):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        if idempotency_key is not None and (not idempotency_key or len(idempotency_key) > 80):
            raise WorkerError(WorkerFailure.INVALID_INPUT)

        spec = self.registry.get(task_type)
        validated_payload = self.registry.validate_payload(task_type, payload).model_dump(mode="json")
        deps = sorted(set(depends_on or []))
        now = utc_now_iso()

        transaction = self.db.write_transaction() if _connection is None else nullcontext(_connection)
        with transaction as conn:
            if auth_check is not None:
                auth_check(conn)
            proj = conn.execute(
                "SELECT status, revision FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
            if proj is None:
                raise WorkerError(WorkerFailure.NOT_FOUND)
            if proj["status"] == "read_only_fixture":
                raise WorkerError(WorkerFailure.DENIED)

            idem = conn.execute(
                "SELECT i.request_hash,i.job_id,j.task_type,j.payload_json "
                "FROM idempotency_records i JOIN jobs j USING(job_id) "
                "WHERE i.project_id=? AND i.idempotency_key=?",
                (project_id, idempotency_key),
            ).fetchone() if idempotency_key is not None else None
            if task_type == "timeline_render":
                self._pin_timeline_render(conn, project_id, validated_payload, idem)
            req_hash = compute_request_hash(
                project_id, task_type, validated_payload, deps, priority=priority,
                max_attempts=max_attempts, retry_delay_seconds=retry_delay_seconds,
                timeout_seconds=timeout_seconds,
            )
            if idem is not None:
                if idem["request_hash"] != req_hash:
                    raise WorkerError(WorkerFailure.IDEMPOTENCY_CONFLICT)
                audit_event("job_idempotent_hit")
                return self._get_job_in_conn(conn, idem["job_id"])

            if expected_revision is not None and int(proj["revision"]) != expected_revision:
                raise WorkerError(WorkerFailure.REVISION_CONFLICT)

            for dep_id in deps:
                dep_row = conn.execute(
                    "SELECT project_id FROM jobs WHERE job_id = ?", (dep_id,)
                ).fetchone()
                if dep_row is None:
                    raise WorkerError(WorkerFailure.NOT_FOUND)
                if dep_row["project_id"] != project_id:
                    raise WorkerError(WorkerFailure.DENIED)

            job_id = f"job-{secrets.token_hex(8)}"
            conn.execute(
                """
                INSERT INTO jobs (
                    job_id, project_id, task_type, payload_json, status, priority, progress,
                    attempt_count, max_attempts, retry_delay_seconds, timeout_seconds,
                    resource_class, idempotency_key, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, 'queued', ?, 0.0, 0, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    project_id,
                    task_type,
                    json.dumps(validated_payload),
                    priority,
                    max_attempts,
                    retry_delay_seconds,
                    timeout_seconds,
                    spec.resource_class,
                    idempotency_key,
                    now,
                    now,
                ),
            )
            for dep_id in deps:
                conn.execute(
                    "INSERT INTO job_dependencies (job_id, depends_on_job_id) VALUES (?, ?)",
                    (job_id, dep_id),
                )
            if idempotency_key is not None:
                conn.execute(
                    """
                    INSERT INTO idempotency_records (project_id, idempotency_key, request_hash, job_id, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (project_id, idempotency_key, req_hash, job_id, now),
                )
            conn.execute(
                "INSERT INTO job_events (job_id, event_type, status, message, created_at) VALUES (?, 'submitted', 'queued', 'Job queued', ?)",
                (job_id, now),
            )
            audit_event("job_submitted")
            return self._get_job_in_conn(conn, job_id)

    @staticmethod
    def _pin_timeline_render(conn, project_id, payload, idem) -> None:
        revision = payload["timeline_revision"]
        if idem is not None:
            prior = json.loads(idem["payload_json"])
            if (idem["task_type"] != "timeline_render"
                    or prior.get("timeline_id") != payload["timeline_id"]
                    or (revision is not None and revision != prior.get("timeline_revision"))):
                raise WorkerError(WorkerFailure.IDEMPOTENCY_CONFLICT)
            revision = prior.get("timeline_revision")
            if revision is None:
                # Preserve replay of legacy submissions without guessing a revision.
                if payload["spec_sha256"] is not None:
                    raise WorkerError(WorkerFailure.IDEMPOTENCY_CONFLICT)
                del payload["timeline_revision"], payload["spec_sha256"]
                return
        row = conn.execute(
            "SELECT r.revision,r.spec_sha256 FROM timelines t "
            "JOIN timeline_revisions r ON r.timeline_id=t.timeline_id "
            "AND r.revision=COALESCE(?,t.revision) WHERE t.project_id=? AND t.timeline_id=?",
            (revision, project_id, payload["timeline_id"]),
        ).fetchone()
        if row is None:
            raise WorkerError(WorkerFailure.NOT_FOUND)
        if payload["spec_sha256"] not in (None, row["spec_sha256"]):
            raise WorkerError(WorkerFailure.IDEMPOTENCY_CONFLICT if idem else WorkerFailure.REVISION_CONFLICT)
        payload["timeline_revision"] = row["revision"]
        payload["spec_sha256"] = row["spec_sha256"]

    def _get_job_in_conn(self, conn, job_id: str, *, include_events: bool = True) -> dict[str, Any]:
        row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        if row is None:
            raise WorkerError(WorkerFailure.NOT_FOUND)
        deps = [
            r["depends_on_job_id"]
            for r in conn.execute(
                "SELECT depends_on_job_id FROM job_dependencies WHERE job_id = ? ORDER BY depends_on_job_id",
                (job_id,),
            ).fetchall()
        ]
        events = (
            [
                dict(r)
                for r in conn.execute(
                    "SELECT event_type, status, message, created_at FROM job_events WHERE job_id = ? ORDER BY event_id ASC",
                    (job_id,),
                ).fetchall()
            ]
            if include_events
            else []
        )
        return {
            "job_id": row["job_id"],
            "project_id": row["project_id"],
            "task_type": row["task_type"],
            "status": row["status"],
            "priority": int(row["priority"]),
            "progress": float(row["progress"]),
            "attempt_count": int(row["attempt_count"]),
            "max_attempts": int(row["max_attempts"]),
            "resource_class": row["resource_class"],
            "idempotency_key": row["idempotency_key"],
            "error_code": row["error_code"],
            "error_message": row["error_message"],
            "result": json.loads(row["result_json"]) if row["result_json"] else None,
            "depends_on": deps,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "started_at": row["started_at"],
            "completed_at": row["completed_at"],
            "events": events,
        }

    def get_job(self, job_id: str) -> dict[str, Any]:
        with self.db.read_connection() as conn:
            return self._get_job_in_conn(conn, job_id)

    def is_cancellation_requested(self, job_id: str) -> bool:
        with self.db.read_connection() as conn:
            row = conn.execute("SELECT status FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            return row is not None and row["status"] == "cancellation_requested"

    def list_jobs(
        self,
        project_id: str,
        status: str | None = None,
        limit: int = 50,
        *,
        include_events: bool = False,
    ) -> list[dict[str, Any]]:
        if status is not None and status not in JOB_STATES:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        limit = max(1, min(limit, 200))
        with self.db.read_connection() as conn:
            if status is None:
                rows = conn.execute(
                    "SELECT job_id FROM jobs WHERE project_id = ? ORDER BY created_at DESC LIMIT ?",
                    (project_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT job_id FROM jobs WHERE project_id = ? AND status = ? ORDER BY created_at DESC LIMIT ?",
                    (project_id, status, limit),
                ).fetchall()
            return [self._get_job_in_conn(conn, r["job_id"], include_events=include_events) for r in rows]

    def request_cancel(self, job_id: str, *, project_id: str | None = None, auth_check=None, _connection=None) -> dict[str, Any]:
        """Cancel a queued/blocked job immediately or mark a running job cancellation_requested."""
        now = utc_now_iso()
        transaction = self.db.write_transaction() if _connection is None else nullcontext(_connection)
        with transaction as conn:
            if auth_check is not None:
                auth_check(conn)
            row = conn.execute("SELECT status, project_id FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if row is None:
                raise WorkerError(WorkerFailure.NOT_FOUND)
            if project_id is not None and row["project_id"] != project_id:
                raise WorkerError(WorkerFailure.DENIED)
            current = row["status"]
            if current == "cancellation_requested":
                return self._get_job_in_conn(conn, job_id)
            if conn.execute("SELECT 1 FROM export_intents WHERE job_id=? AND state='validated'",
                            (job_id,)).fetchone():
                raise WorkerError(WorkerFailure.INVALID_TRANSITION)
            if current in TERMINAL_STATES:
                raise WorkerError(WorkerFailure.INVALID_TRANSITION)
            if current in ("queued", "blocked", "interrupted"):
                validate_transition(current, "cancelled")
                conn.execute(
                    """
                    UPDATE jobs SET status = 'cancelled', error_code = ?, error_message = ?,
                        completed_at = ?, updated_at = ?
                    WHERE job_id = ?
                    """,
                    (WorkerFailure.CANCELLED.name, WorkerFailure.CANCELLED.value, now, now, job_id),
                )
                conn.execute(
                    "INSERT INTO job_events (job_id, event_type, status, message, created_at) VALUES (?, 'cancelled', 'cancelled', 'Cancelled before execution', ?)",
                    (job_id, now),
                )
            else:
                validate_transition(current, "cancellation_requested")
                conn.execute(
                    "UPDATE jobs SET status = 'cancellation_requested', updated_at = ? WHERE job_id = ?",
                    (now, job_id),
                )
                conn.execute(
                    "INSERT INTO job_events (job_id, event_type, status, message, created_at) VALUES (?, 'cancel_requested', 'cancellation_requested', 'Cancellation requested', ?)",
                    (job_id, now),
                )
            audit_event("job_cancel_requested")
            return self._get_job_in_conn(conn, job_id)

    def recover_on_startup(self) -> list[str]:
        """Mark stale running/cancellation_requested jobs interrupted and re-queue safe retries."""
        now = utc_now_iso()
        recovered_ids: list[str] = []
        with self.db.write_transaction() as conn:
            stale = conn.execute(
                "SELECT job_id, status, attempt_count, max_attempts FROM jobs WHERE status IN ('running', 'cancellation_requested')"
            ).fetchall()
            for row in stale:
                job_id = row["job_id"]
                recovered_ids.append(job_id)
                conn.execute(
                    """
                    UPDATE job_attempts SET status = 'interrupted', error_code = ?, error_message = ?, ended_at = ?
                    WHERE job_id = ? AND status = 'running'
                    """,
                    (WorkerFailure.INTERRUPTED.name, WorkerFailure.INTERRUPTED.value, now, job_id),
                )
                if row["status"] == "cancellation_requested":
                    conn.execute(
                        "UPDATE jobs SET status = 'cancelled', worker_id = NULL, lease_expires_at = NULL, completed_at = ?, updated_at = ? WHERE job_id = ?",
                        (now, now, job_id),
                    )
                    conn.execute(
                        "INSERT INTO job_events (job_id, event_type, status, message, created_at) VALUES (?, 'recovered', 'cancelled', 'Cancelled during recovery', ?)",
                        (job_id, now),
                    )
                elif int(row["attempt_count"]) < int(row["max_attempts"]):
                    conn.execute(
                        "UPDATE jobs SET status = 'interrupted', worker_id = NULL, lease_expires_at = NULL, updated_at = ? WHERE job_id = ?",
                        (now, job_id),
                    )
                    conn.execute(
                        "INSERT INTO job_events (job_id, event_type, status, message, created_at) VALUES (?, 'interrupted', 'interrupted', 'Interrupted by restart; re-queuing', ?)",
                        (job_id, now),
                    )
                    conn.execute(
                        "UPDATE jobs SET status = 'queued', next_run_at = ?, updated_at = ? WHERE job_id = ?",
                        (now, now, job_id),
                    )
                    conn.execute(
                        "INSERT INTO job_events (job_id, event_type, status, message, created_at) VALUES (?, 'requeued', 'queued', 'Re-queued after restart recovery', ?)",
                        (job_id, now),
                    )
                else:
                    conn.execute(
                        "UPDATE jobs SET status = 'interrupted', error_code = ?, error_message = ?, worker_id = NULL, lease_expires_at = NULL, completed_at = ?, updated_at = ? WHERE job_id = ?",
                        (WorkerFailure.INTERRUPTED.name, WorkerFailure.INTERRUPTED.value, now, now, job_id),
                    )
                    conn.execute(
                        "INSERT INTO job_events (job_id, event_type, status, message, created_at) VALUES (?, 'interrupted', 'interrupted', 'Interrupted with no retries remaining', ?)",
                        (job_id, now),
                    )
        if recovered_ids:
            audit_event("worker_recovered_jobs")
        return recovered_ids

    def claim_next_ready_job(
        self, resource_blockers: dict[str, str], *, job_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Select the highest-priority ready job whose dependencies have all succeeded."""
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        lease_exp = (now_dt + timedelta(seconds=self.lease_seconds)).isoformat()
        with self.db.write_transaction() as conn:
            candidates = conn.execute(
                """
                SELECT * FROM jobs
                WHERE status IN ('queued', 'blocked')
                  AND (next_run_at IS NULL OR next_run_at <= ?)
                  AND (? IS NULL OR job_id = ?)
                ORDER BY priority DESC, created_at ASC, rowid ASC
                """,
                (now, job_id, job_id),
            ).fetchall()

            for row in candidates:
                job_id = row["job_id"]
                deps = conn.execute(
                    """
                    SELECT j.status FROM job_dependencies d
                    JOIN jobs j ON j.job_id = d.depends_on_job_id
                    WHERE d.job_id = ?
                    """,
                    (job_id,),
                ).fetchall()
                dep_statuses = [d["status"] for d in deps]
                if any(s in ("failed", "cancelled", "interrupted") for s in dep_statuses):
                    if row["task_type"] == PRODUCTION_TASK:
                        validate_transition(row["status"], "failed")
                        failure = WorkerFailure.DEPENDENCY_FAILED
                        conn.execute(
                            "UPDATE jobs SET status='failed',error_code=?,error_message=?,"
                            "completed_at=?,updated_at=? WHERE job_id=?",
                            (failure.name, failure.value, now, now, job_id),
                        )
                        conn.execute(
                            "INSERT INTO job_events (job_id,event_type,status,message,created_at) "
                            "VALUES (?,'failed','failed','Dependency did not succeed',?)", (job_id, now),
                        )
                        continue
                    if row["status"] != "blocked":
                        conn.execute(
                            "UPDATE jobs SET status = 'blocked', error_code = ?, error_message = ?, updated_at = ? WHERE job_id = ?",
                            (WorkerFailure.DEPENDENCY_FAILED.name, WorkerFailure.DEPENDENCY_FAILED.value, now, job_id),
                        )
                        conn.execute(
                            "INSERT INTO job_events (job_id, event_type, status, message, created_at) VALUES (?, 'blocked', 'blocked', 'Dependency did not succeed', ?)",
                            (job_id, now),
                        )
                    continue
                if any(s != "succeeded" for s in dep_statuses):
                    continue
                if reason := resource_blockers.get(row["resource_class"]):
                    if row["error_code"] != WorkerFailure.RESOURCE_BLOCKED.name:
                        conn.execute(
                            "UPDATE jobs SET status = 'blocked', error_code = ?, error_message = ?, updated_at = ? WHERE job_id = ?",
                            (WorkerFailure.RESOURCE_BLOCKED.name, reason, now, job_id),
                        )
                        conn.execute(
                            "INSERT INTO job_events (job_id, event_type, status, message, created_at) VALUES (?, 'blocked', 'blocked', ?, ?)",
                            (job_id, reason, now),
                        )
                    continue
                if row["status"] == "blocked":
                    # Unblock if dependencies are now satisfied.
                    conn.execute(
                        "UPDATE jobs SET status = 'queued', error_code = NULL, error_message = NULL, updated_at = ? WHERE job_id = ?",
                        (now, job_id),
                    )
                attempt = int(row["attempt_count"]) + 1
                validate_transition("queued", "running")
                conn.execute(
                    """
                    UPDATE jobs SET status = 'running', attempt_count = ?, worker_id = ?,
                        lease_expires_at = ?, heartbeat_at = ?, started_at = COALESCE(started_at, ?),
                        updated_at = ?, error_code = NULL, error_message = NULL
                    WHERE job_id = ?
                    """,
                    (attempt, self.worker_id, lease_exp, now, now, now, job_id),
                )
                conn.execute(
                    """
                    INSERT INTO job_attempts (job_id, attempt_number, worker_id, status, started_at)
                    VALUES (?, ?, ?, 'running', ?)
                    """,
                    (job_id, attempt, self.worker_id, now),
                )
                conn.execute(
                    "INSERT INTO job_events (job_id, event_type, status, message, created_at) VALUES (?, 'started', 'running', ?, ?)",
                    (job_id, f"Attempt {attempt} started", now),
                )
                return {
                    "job_id": job_id,
                    "project_id": row["project_id"],
                    "task_type": row["task_type"],
                    "payload": json.loads(row["payload_json"]),
                    "attempt_number": attempt,
                    "max_attempts": int(row["max_attempts"]),
                    "retry_delay_seconds": float(row["retry_delay_seconds"]),
                    "timeout_seconds": float(row["timeout_seconds"]),
                    "resource_class": row["resource_class"],
                }
        return None

    def update_progress(self, job_id: str, progress: float, message: str) -> bool:
        """Persist job progress and renew lease; returns True if cancellation was requested."""
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        lease_exp = (now_dt + timedelta(seconds=self.lease_seconds)).isoformat()
        clamped = max(0.0, min(1.0, progress))
        with self.db.write_transaction() as conn:
            row = conn.execute("SELECT status FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if row is None:
                return False
            conn.execute(
                "UPDATE jobs SET progress = ?, heartbeat_at = ?, lease_expires_at = ?, updated_at = ? WHERE job_id = ?",
                (clamped, now, lease_exp, now, job_id),
            )
            conn.execute(
                "INSERT INTO job_events (job_id, event_type, status, message, created_at) VALUES (?, 'progress', ?, ?, ?)",
                (job_id, row["status"], message[:120], now),
            )
            return row["status"] == "cancellation_requested"

    def complete_success(self, job_id: str, attempt_number: int, result: dict[str, Any]) -> None:
        with self.db.write_transaction() as conn:
            self.commit_success(conn, job_id, attempt_number, result)
        audit_event("job_succeeded")

    @staticmethod
    def commit_success(conn, job_id, attempt_number, result):
        now = utc_now_iso()
        row = conn.execute("SELECT status, attempt_count FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        if row and row["status"] == "cancellation_requested":
            raise WorkerError(WorkerFailure.CANCELLED)
        if not row or row["status"] != "running" or row["attempt_count"] != attempt_number:
            raise WorkerError(WorkerFailure.INVALID_TRANSITION)
        conn.execute(
            """
            UPDATE jobs SET status = 'succeeded', progress = 1.0, result_json = ?,
                worker_id = NULL, lease_expires_at = NULL, completed_at = ?, updated_at = ?
            WHERE job_id = ?
            """,
            (json.dumps(result), now, now, job_id),
        )
        conn.execute(
            "UPDATE job_attempts SET status = 'succeeded', ended_at = ? WHERE job_id = ? AND attempt_number = ?",
            (now, job_id, attempt_number),
        )
        conn.execute(
            "INSERT INTO job_events (job_id, event_type, status, message, created_at) VALUES (?, 'succeeded', 'succeeded', 'Job completed', ?)",
            (job_id, now),
        )

    def complete_failure(
        self,
        job_id: str,
        attempt_number: int,
        max_attempts: int,
        retry_delay_seconds: float,
        failure: WorkerFailure,
        retryable: bool,
        safe_message: str | None = None,
    ) -> None:
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        with self.db.write_transaction() as conn:
            # Never overwrite an already validated or published export intent on late errors.
            if conn.execute(
                "SELECT 1 FROM export_intents WHERE job_id = ? AND state IN ('validated', 'published')",
                (job_id,),
            ).fetchone():
                return
            row = conn.execute("SELECT status FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if row is not None and row["status"] == "cancellation_requested":
                failure = WorkerFailure.CANCELLED
            if failure == WorkerFailure.CANCELLED:
                conn.execute(
                    """
                    UPDATE jobs SET status = 'cancelled', error_code = ?, error_message = ?,
                        worker_id = NULL, lease_expires_at = NULL, completed_at = ?, updated_at = ?
                    WHERE job_id = ?
                    """,
                    (failure.name, failure.value, now, now, job_id),
                )
                conn.execute(
                    "UPDATE job_attempts SET status = 'cancelled', error_code = ?, error_message = ?, ended_at = ? WHERE job_id = ? AND attempt_number = ?",
                    (failure.name, failure.value, now, job_id, attempt_number),
                )
                conn.execute(
                    "INSERT INTO job_events (job_id, event_type, status, message, created_at) VALUES (?, 'cancelled', 'cancelled', 'Job cancelled during execution', ?)",
                    (job_id, now),
                )
                audit_event("job_cancelled")
                return

            message = safe_message or failure.value
            conn.execute(
                "UPDATE job_attempts SET status = 'failed', error_code = ?, error_message = ?, ended_at = ? WHERE job_id = ? AND attempt_number = ?",
                (failure.name, message, now, job_id, attempt_number),
            )
            if retryable and attempt_number < max_attempts:
                next_run = (now_dt + timedelta(seconds=retry_delay_seconds)).isoformat()
                conn.execute(
                    """
                    UPDATE jobs SET status = 'queued', next_run_at = ?, error_code = ?, error_message = ?,
                        worker_id = NULL, lease_expires_at = NULL, updated_at = ?
                    WHERE job_id = ?
                    """,
                    (next_run, failure.name, message, now, job_id),
                )
                conn.execute(
                    "INSERT INTO job_events (job_id, event_type, status, message, created_at) VALUES (?, 'retry_scheduled', 'queued', ?, ?)",
                    (job_id, f"Retry scheduled after {failure.name}", now),
                )
                audit_event("job_retry_scheduled")
            else:
                conn.execute(
                    """
                    UPDATE jobs SET status = 'failed', error_code = ?, error_message = ?,
                        worker_id = NULL, lease_expires_at = NULL, completed_at = ?, updated_at = ?
                    WHERE job_id = ?
                    """,
                    (failure.name, message, now, now, job_id),
                )
                conn.execute(
                    "INSERT INTO job_events (job_id, event_type, status, message, created_at) VALUES (?, 'failed', 'failed', ?, ?)",
                    (job_id, f"Failed: {failure.name}", now),
                )
                audit_event("job_failed")
