"""Authoritative central LeafRay worker service and async execution loop."""

import asyncio
import msvcrt
from pathlib import Path
import os
import secrets
from typing import Any, BinaryIO

from . import SCHEMA_VERSION, WORKER_VERSION
from .analysis_store import AnalysisStore, PreparedAnalysis
from .db import Database, utc_now_iso
from .errors import WorkerError, WorkerFailure, audit_event
from .editing import EditService
from .footage import VisionProvider
from .orchestration import OrchestrationRouter
from .media_store import MediaStore
from .production import PRODUCTION_TASK
from .repository import ProjectRepository
from .resources import ResourceManager, ResourcePolicy
from .scheduler import JobScheduler
from .security import PermissionManager
from .tasks import TaskContext, TaskRegistry
from .timeline import TimelineRepository


class LeafRayWorker:
    """Single authoritative owner of mutable project and job state."""

    def __init__(
        self,
        *,
        data_root: Path,
        db_path: Path | None = None,
        policy: ResourcePolicy | None = None,
        lease_seconds: float = 10.0,
        vision_provider: VisionProvider | None = None,
    ):
        from leafray_stack.runtime_paths import configure_runtime_paths

        self.data_root = configure_runtime_paths(data_root)
        self.db_path = db_path or (self.data_root / "projects" / "leafray.sqlite3")
        self.db = Database(self.db_path)
        self.worker_id = f"worker-{secrets.token_hex(6)}"
        self.permissions = PermissionManager(self.db)
        self.resources = ResourceManager(self.data_root / "temp" / "jobs", policy=policy)
        self.repo = ProjectRepository(self.db)
        self.timelines = TimelineRepository(self.db)
        self.editing = EditService(self.timelines, self.permissions)
        self.media = MediaStore(self.repo, self.data_root)
        self.footage = AnalysisStore(self.media, vision_provider)
        self.registry = TaskRegistry()
        self.scheduler = JobScheduler(self.db, self.registry, self.worker_id, lease_seconds=lease_seconds)
        self.orchestration = OrchestrationRouter()

        self._running = False
        self._loop: asyncio.AbstractEventLoop | None = None
        self._owner_lock: BinaryIO | None = None
        self._active_tasks: dict[str, asyncio.Task] = {}
        self._cancel_events: dict[str, asyncio.Event] = {}
        self._active_procs: dict[str, list[asyncio.subprocess.Process]] = {}

    def startup(self) -> list[str]:
        """Record worker startup and recover any interrupted jobs from prior runs."""
        if self._owner_lock is not None:
            return []
        db_path = self.db_path.resolve(strict=True)
        lock = db_path.with_name(db_path.name + ".worker.lock").open("a+b")
        try:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            lock.close()
            raise WorkerError(WorkerFailure.WORKER_BUSY) from None
        try:
            recovered = self._startup_owned()
        except BaseException:
            lock.close()
            raise
        self._owner_lock = lock
        return recovered

    def _startup_owned(self) -> list[str]:
        now = utc_now_iso()
        with self.db.write_transaction() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO worker_state
                    (worker_id, status, pid, started_at, heartbeat_at, active_heavy_job_id, active_light_count)
                VALUES (?, 'running', ?, ?, ?, NULL, 0)
                """,
                (self.worker_id, os.getpid(), now, now),
            )
        self.media.recover(self.scheduler)
        recovered = self.scheduler.recover_on_startup()
        audit_event("worker_started")
        return recovered

    def shutdown_sync(self) -> None:
        """Mark worker stopped in SQLite."""
        if self._owner_lock is None:
            return
        try:
            self._mark_stopped()
        finally:
            self._owner_lock.close()
            self._owner_lock = None

    def _mark_stopped(self) -> None:
        now = utc_now_iso()
        with self.db.write_transaction() as conn:
            conn.execute(
                "UPDATE worker_state SET status = 'stopped', heartbeat_at = ? WHERE worker_id = ?",
                (now, self.worker_id),
            )
        audit_event("worker_stopped")

    def health(self) -> dict[str, Any]:
        """Return sanitized worker health and resource snapshot."""
        return {
            "worker_id": self.worker_id,
            "worker_version": WORKER_VERSION,
            "schema_version": self.db.current_version(),
            "expected_schema_version": SCHEMA_VERSION,
            "integrity_ok": self.db.integrity_check(),
            "active_counts": self.resources.active_counts(),
            "registered_tasks": self.registry.list_task_types(),
            "providers": self.orchestration.list_providers(),
        }

    # --- Authorized client-facing methods (enforce scoped permissions at execution time) ---

    def client_project_status(self, *, grant_id: str, token: str, project_id: str) -> dict[str, Any]:
        self.permissions.authorize(
            grant_id=grant_id, token=token, project_id=project_id, required_scope="project:read"
        )
        return self.repo.get_project(project_id)

    @staticmethod
    def _summarize_timeline(tl: dict[str, Any]) -> dict[str, Any]:
        spec = tl["spec"]
        clip_count = sum(len(vt["clips"]) for vt in spec["video_tracks"]) + sum(
            len(at["clips"]) for at in spec["audio_tracks"]
        )
        return {
            "timeline_id": tl["timeline_id"],
            "project_id": tl["project_id"],
            "name": tl["name"],
            "revision": tl["revision"],
            "spec_sha256": tl["spec_sha256"],
            "total_duration_ms": tl["total_duration_ms"],
            "output": spec["output"],
            "video_track_count": len(spec["video_tracks"]),
            "audio_track_count": len(spec["audio_tracks"]),
            "clip_count": clip_count,
            "updated_at": tl["updated_at"],
        }

    def client_timeline_list(self, *, grant_id: str, token: str, project_id: str) -> list[dict[str, Any]]:
        self.permissions.authorize(
            grant_id=grant_id, token=token, project_id=project_id, required_scope="project:read"
        )
        return [self._summarize_timeline(tl) for tl in self.timelines.list_timelines(project_id)]

    def client_timeline_get(
        self, *, grant_id: str, token: str, project_id: str, timeline_id: str
    ) -> dict[str, Any]:
        self.permissions.authorize(
            grant_id=grant_id, token=token, project_id=project_id, required_scope="project:read"
        )
        return self._summarize_timeline(self.timelines.get_timeline(project_id, timeline_id))

    def client_footage_get(self, *, grant_id: str, token: str, project_id: str, analysis_id: str):
        with self.db.read_connection() as conn:
            self.permissions.authorize_in_conn(
                conn, grant_id=grant_id, token=token, project_id=project_id, required_scope="project:read"
            )
            return self.footage.get_in_conn(conn, project_id, analysis_id)

    def client_footage_list(self, *, grant_id: str, token: str, project_id: str, asset_id: str, limit=20, offset=0):
        with self.db.read_connection() as conn:
            self.permissions.authorize_in_conn(
                conn, grant_id=grant_id, token=token, project_id=project_id, required_scope="project:read"
            )
            return self.footage.list_in_conn(conn, project_id, asset_id, limit=limit, offset=offset)

    def client_advance_revision(
        self, *, grant_id: str, token: str, project_id: str, expected_revision: int, summary: str
    ) -> dict[str, Any]:
        return self.repo.advance_revision(
            project_id=project_id,
            expected_revision=expected_revision,
            summary=summary,
            auth_check=lambda conn: self.permissions.authorize_in_conn(
                conn, grant_id=grant_id, token=token, project_id=project_id, required_scope="project:write"
            ),
        )

    def client_submit_job(
        self,
        *,
        grant_id: str,
        token: str,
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
    ) -> dict[str, Any]:
        if task_type == PRODUCTION_TASK:
            raise WorkerError(WorkerFailure.DENIED)
        return self.scheduler.submit_job(
            project_id=project_id,
            task_type=task_type,
            payload=payload,
            priority=priority,
            max_attempts=max_attempts,
            retry_delay_seconds=retry_delay_seconds,
            timeout_seconds=timeout_seconds,
            idempotency_key=idempotency_key,
            depends_on=depends_on,
            expected_revision=expected_revision,
            auth_check=lambda conn: self.permissions.authorize_in_conn(
                conn, grant_id=grant_id, token=token, project_id=project_id, required_scope="job:submit"
            ),
        )

    def client_job_status(self, *, grant_id: str, token: str, project_id: str, job_id: str) -> dict[str, Any]:
        self.permissions.authorize(
            grant_id=grant_id, token=token, project_id=project_id, required_scope="job:read"
        )
        job = self.scheduler.get_job(job_id)
        if job["project_id"] != project_id:
            raise WorkerError(WorkerFailure.DENIED)
        return job

    def client_job_list(
        self, *, grant_id: str, token: str, project_id: str, status: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        self.permissions.authorize(
            grant_id=grant_id, token=token, project_id=project_id, required_scope="job:read"
        )
        return self.scheduler.list_jobs(project_id, status=status, limit=limit, include_events=False)

    def client_cancel_job(self, *, grant_id: str, token: str, project_id: str, job_id: str) -> dict[str, Any]:
        return self.cancel_job(
            job_id, project_id=project_id,
            auth_check=lambda conn: self.permissions.authorize_in_conn(
                conn, grant_id=grant_id, token=token, project_id=project_id, required_scope="job:cancel"
            ),
        )

    def cancel_job(self, job_id: str, *, project_id: str | None, auth_check=None) -> dict[str, Any]:
        """Cancel the job and its owned production prerequisites in one transaction."""
        active = [job_id]
        with self.db.write_transaction() as conn:
            updated = self.scheduler.request_cancel(
                job_id, project_id=project_id, auth_check=auth_check, _connection=conn,
            )
            if updated["task_type"] == PRODUCTION_TASK:
                for dep_id in updated["depends_on"]:
                    child = self.scheduler._get_job_in_conn(conn, dep_id, include_events=False)
                    if child["status"] not in ("succeeded", "failed", "cancelled"):
                        self.scheduler.request_cancel(dep_id, project_id=project_id, _connection=conn)
                        active.append(dep_id)
        if self._loop is not None and not self._loop.is_closed():
            for active_id in active:
                self._loop.call_soon_threadsafe(self._signal_cancel, active_id)
        return updated

    def _signal_cancel(self, job_id: str) -> None:
        ev = self._cancel_events.get(job_id)
        if ev is not None:
            ev.set()
        self._terminate_job_procs(job_id)

    # --- Execution engine ---

    async def _execute_claimed_job(self, job: dict[str, Any]) -> None:
        job_id = job["job_id"]
        resource_class = job["resource_class"]
        cancel_ev = asyncio.Event()
        self._cancel_events[job_id] = cancel_ev
        self._active_procs[job_id] = []

        spec = self.registry.get(job["task_type"])
        async def report_progress(progress: float, message: str) -> None:
            if self.scheduler.update_progress(job_id, progress, message):
                cancel_ev.set()

        def register_process(proc: asyncio.subprocess.Process) -> None:
            self._active_procs[job_id].append(proc)

        temp_dir = None
        ctx = None
        reconciled = False
        try:
            if self.scheduler.is_cancellation_requested(job_id):
                raise WorkerError(WorkerFailure.CANCELLED)
            validated_payload = self.registry.validate_payload(job["task_type"], job["payload"])
            temp_dir = self.resources.job_temp_dir(job_id)
            ctx = TaskContext(
                job_id=job_id,
                project_id=job["project_id"],
                temp_dir=temp_dir,
                repo=self.repo,
                media_store=self.media,
                analysis_store=self.footage,
                cancel_event=cancel_ev,
                report_progress=report_progress,
                register_process=register_process,
            )
            result = await asyncio.wait_for(
                spec.handler(ctx, validated_payload),
                timeout=job["timeout_seconds"],
            )
            if job["task_type"] in ("local_render", "timeline_render", PRODUCTION_TASK):
                if ctx.production_telemetry is None:
                    self.media.reconcile(self.scheduler, job_id)
                else:
                    self.media.reconcile(self.scheduler, job_id, telemetry=ctx.production_telemetry)
                reconciled = True
                return
            if cancel_ev.is_set():
                raise WorkerError(WorkerFailure.CANCELLED)
            if isinstance(result, PreparedAnalysis):
                self.footage.complete(self.scheduler, job, result)
            else:
                self.scheduler.complete_success(job_id, job["attempt_number"], result)
        except TimeoutError:
            self._terminate_job_procs(job_id)
            self.scheduler.complete_failure(
                job_id,
                job["attempt_number"],
                job["max_attempts"],
                job["retry_delay_seconds"],
                WorkerFailure.TASK_TIMEOUT,
                retryable=True,
            )
        except WorkerError as exc:
            self._terminate_job_procs(job_id)
            retryable = exc.failure not in (
                WorkerFailure.CANCELLED,
                WorkerFailure.DENIED,
                WorkerFailure.INVALID_INPUT,
                WorkerFailure.UNAUTHORIZED,
                WorkerFailure.STUDIO_DEPENDENCY,
            ) and spec.retryable_by_default
            self.scheduler.complete_failure(
                job_id,
                job["attempt_number"],
                job["max_attempts"],
                job["retry_delay_seconds"],
                exc.failure,
                retryable=retryable,
                safe_message=exc.safe_message,
            )
        except Exception:
            self._terminate_job_procs(job_id)
            self.scheduler.complete_failure(
                job_id,
                job["attempt_number"],
                job["max_attempts"],
                job["retry_delay_seconds"],
                WorkerFailure.INTERNAL,
                retryable=False,
            )
        finally:
            if ctx is not None and ctx.production_telemetry is not None:
                ctx.production_telemetry.close()
            self._terminate_job_procs(job_id)
            for proc in self._active_procs[job_id]:
                await proc.wait()
            self._cancel_events.pop(job_id, None)
            self._active_procs.pop(job_id, None)
            if job["task_type"] in ("local_render", "timeline_render", PRODUCTION_TASK) and not reconciled:
                self.media.reconcile(self.scheduler, job_id)
            self.resources.release(resource_class)
            if temp_dir is not None:
                self.resources.cleanup_job_temp(job_id)

    def _terminate_job_procs(self, job_id: str) -> None:
        for proc in self._active_procs.get(job_id, []):
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass

    async def step(self, *, job_id: str | None = None) -> bool:
        """Attempt to claim and start one ready job if resources allow. Returns True if a job was started."""
        if self._owner_lock is None:
            raise WorkerError(WorkerFailure.WORKER_BUSY)
        self._loop = asyncio.get_running_loop()
        # Clean up finished tasks
        done_ids = [jid for jid, t in self._active_tasks.items() if t.done()]
        for jid in done_ids:
            self._active_tasks.pop(jid, None)

        resource_blockers = {}
        for resource_class in ("light", "heavy"):
            _, reason = self.resources.check_capacity(resource_class)
            if reason is not None:
                resource_blockers[resource_class] = reason
        job = self.scheduler.claim_next_ready_job(resource_blockers, job_id=job_id)
        if job is None:
            return False

        self.resources.acquire(job["resource_class"])
        task = asyncio.create_task(self._execute_claimed_job(job))
        self._active_tasks[job["job_id"]] = task
        return True

    async def drain_until_idle(self, timeout_seconds: float = 15.0) -> None:
        """Run scheduler steps until all queued/running jobs settle or timeout."""
        deadline = asyncio.get_running_loop().time() + timeout_seconds
        while asyncio.get_running_loop().time() < deadline:
            started = await self.step()
            active = [t for t in self._active_tasks.values() if not t.done()]
            if not started and not active:
                # Keep draining while any queued job or transiently resource-blocked job remains
                with self.db.read_connection() as conn:
                    pending = conn.execute(
                        """
                        SELECT COUNT(*) AS cnt FROM jobs
                        WHERE status = 'queued'
                           OR (status = 'blocked' AND error_code = ?)
                        """,
                        (WorkerFailure.RESOURCE_BLOCKED.name,),
                    ).fetchone()["cnt"]
                if pending == 0:
                    return
            await asyncio.sleep(0.05)

    async def run_loop(self, poll_interval: float = 0.1) -> None:
        """Continuous worker execution loop until stop() is called."""
        self.startup()
        self._running = True
        try:
            while self._running:
                await self.step()
                await asyncio.sleep(poll_interval)
        finally:
            for t in list(self._active_tasks.values()):
                if not t.done():
                    t.cancel()
            if self._active_tasks:
                await asyncio.gather(*self._active_tasks.values(), return_exceptions=True)
            self.shutdown_sync()

    def stop(self) -> None:
        self._running = False
