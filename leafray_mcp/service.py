from dataclasses import dataclass
from importlib.metadata import version
import sys

import anyio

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
