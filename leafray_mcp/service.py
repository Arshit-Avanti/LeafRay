from dataclasses import dataclass
from importlib.metadata import version
import sys
from typing import Any

import anyio

from leafray_worker.errors import WorkerError, WorkerFailure
from leafray_worker.ipc import WorkerPipeClient

from . import SERVER_VERSION
from .config import Config
from .errors import Failure, ToolFailure
from .media import probe_media
from .workspace import MEDIA_ID, PROJECT_ID

IMPLEMENTED = ("health", "echo", "environment", "fixture_project", "media_probe")
PLANNED = ("timeline", "rendering", "effects", "motion_graphics", "audio_production", "transcription",
           "thumbnail_generation", "seo", "publishing", "agent_orchestration", "resource_management",
           "quality_assurance")
UNAVAILABLE = ("arbitrary_file_access", "shell_execution", "network_tools")


@dataclass(frozen=True)
class LeafRayService:
    config: Config

    async def health(self) -> dict:
        return dict(server_version=SERVER_VERSION, protocol_ready=True,
                    dependencies=self._dependencies(), capability_groups=list(IMPLEMENTED))

    async def echo(self, nonce: str) -> dict:
        return dict(nonce=nonce, status="ok", api_version="1", fixture=True)

    async def capabilities(self) -> dict:
        return dict(api_version="1", implemented=list(IMPLEMENTED), planned=list(PLANNED),
                    unavailable=list(UNAVAILABLE))

    def _dependencies(self) -> dict:
        return dict(python=".".join(map(str, sys.version_info[:3])), mcp_sdk=version("mcp"),
                    ffprobe_available=self.config.ffprobe.is_file())

    async def environment_summary(self) -> dict:
        return dict(profile="stage00a_verified_host_snapshot", cpu_model="Intel Core Ultra 5 125H",
                    memory_gib=16, gpu="Intel integrated graphics", npu="Intel AI Boost",
                    os="Windows 11", dependencies=self._dependencies())

    async def project_status(self, project_id: str) -> dict:
        self.config.workspace.check_project(project_id)
        return dict(project_id=PROJECT_ID, revision=1, state="read_only_fixture",
                    media_ids=[MEDIA_ID])

    async def media_probe(self, project_id: str, media_id: str) -> dict:
        payload = await anyio.to_thread.run_sync(self.config.workspace.read_fixture, project_id, media_id)
        return await probe_media(self.config.ffprobe, self.config.workspace.root, payload)

    def _worker_client(self) -> WorkerPipeClient:
        if self.config.worker is None:
            raise ToolFailure(Failure.WORKER_UNAVAILABLE)
        return WorkerPipeClient(
            self.config.worker.pipe_name,
            expected_server_pid=self.config.worker.expected_server_pid,
            server_auth_key=self.config.worker.server_auth_key,
        )

    async def _call_worker(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        client = self._worker_client()
        assert self.config.worker is not None
        full_params = {
            **params,
            "grant_id": self.config.worker.grant_id,
            "token": self.config.worker.token,
        }
        try:
            return await anyio.to_thread.run_sync(client.call, method, full_params)
        except WorkerError as exc:
            if exc.failure in (WorkerFailure.UNAUTHORIZED, WorkerFailure.DENIED):
                raise ToolFailure(Failure.DENIED) from None
            if exc.failure == WorkerFailure.DATABASE_ERROR:
                raise ToolFailure(Failure.WORKER_UNAVAILABLE) from None
            raise ToolFailure(Failure.WORKER_REJECTED) from None

    async def worker_health(self) -> dict:
        client = self._worker_client()
        try:
            data = await anyio.to_thread.run_sync(client.call, "worker_health", {})
        except WorkerError:
            raise ToolFailure(Failure.WORKER_UNAVAILABLE) from None
        return {
            "worker_version": data["worker_version"],
            "schema_version": data["schema_version"],
            "integrity_ok": data["integrity_ok"],
            "active_counts": data["active_counts"],
            "registered_tasks": data["registered_tasks"],
        }

    async def worker_project_status(self, project_id: str) -> dict:
        data = await self._call_worker("project_status", {"project_id": project_id})
        return {
            "project_id": data["project_id"],
            "status": data["status"],
            "revision": data["revision"],
            "artifact_count": data["artifact_count"],
            "job_counts": data["job_counts"],
        }

    async def job_status(self, project_id: str, job_id: str) -> dict:
        data = await self._call_worker("job_status", {"project_id": project_id, "job_id": job_id})
        return {
            "job_id": data["job_id"],
            "project_id": data["project_id"],
            "task_type": data["task_type"],
            "status": data["status"],
            "progress": data["progress"],
            "attempt_count": data["attempt_count"],
            "error_code": data["error_code"],
        }

    async def job_list(self, project_id: str, status: str | None = None, limit: int = 20) -> dict:
        data = await self._call_worker("job_list", {"project_id": project_id, "status": status, "limit": limit})
        return {
            "jobs": [
                {
                    "job_id": j["job_id"],
                    "project_id": j["project_id"],
                    "task_type": j["task_type"],
                    "status": j["status"],
                    "progress": j["progress"],
                    "attempt_count": j["attempt_count"],
                    "error_code": j["error_code"],
                }
                for j in data["jobs"]
            ]
        }

    async def job_submit(
        self,
        project_id: str,
        task_type: str,
        payload: dict[str, Any],
        idempotency_key: str | None = None,
        expected_revision: int | None = None,
    ) -> dict:
        if not self.config.worker or not self.config.worker.enable_write_tools:
            raise ToolFailure(Failure.DENIED)
        data = await self._call_worker(
            "job_submit",
            {
                "project_id": project_id,
                "task_type": task_type,
                "payload": payload,
                "idempotency_key": idempotency_key,
                "expected_revision": expected_revision,
            },
        )
        return {
            "job_id": data["job_id"],
            "project_id": data["project_id"],
            "task_type": data["task_type"],
            "status": data["status"],
            "progress": data["progress"],
            "attempt_count": data["attempt_count"],
            "error_code": data["error_code"],
        }

    async def job_cancel(self, project_id: str, job_id: str) -> dict:
        if not self.config.worker or not self.config.worker.enable_write_tools:
            raise ToolFailure(Failure.DENIED)
        data = await self._call_worker("job_cancel", {"project_id": project_id, "job_id": job_id})
        return {
            "job_id": data["job_id"],
            "project_id": data["project_id"],
            "task_type": data["task_type"],
            "status": data["status"],
            "progress": data["progress"],
            "attempt_count": data["attempt_count"],
            "error_code": data["error_code"],
        }

    async def timeline_list(self, project_id: str) -> dict:
        return await self._call_worker("timeline_list", {"project_id": project_id})

    async def timeline_status(self, project_id: str, timeline_id: str) -> dict:
        return await self._call_worker(
            "timeline_status", {"project_id": project_id, "timeline_id": timeline_id}
        )
