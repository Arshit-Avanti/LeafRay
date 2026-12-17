"""Registered, strictly typed, non-arbitrary task handlers."""

import asyncio
from contextlib import nullcontext
from dataclasses import dataclass
import json
from pathlib import Path
import shutil
from typing import Any, Awaitable, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .analysis_store import AnalysisStore, PreparedAnalysis
from .control_runtime import local_runtime
from .errors import WorkerError, WorkerFailure
from .footage import AnalysisRequest
from .production import PRODUCTION_TASK, ProductionPayload, run_production
from .repository import ProjectRepository
from .media_store import MediaStore
from .security import resolve_within_root, verify_opened_file

MAX_SYNTHETIC_BYTES = 2 * 1024 * 1024


class StrictPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class NoopEchoPayload(StrictPayload):
    message: str = Field(min_length=1, max_length=128)
    steps: int = Field(default=3, ge=1, le=20)
    step_delay_seconds: float = Field(default=0.05, ge=0.0, le=2.0)


class SyntheticProbePayload(StrictPayload):
    relative_media_path: str = Field(min_length=1, max_length=120)


class SyntheticPreviewPayload(StrictPayload):
    relative_media_path: str = Field(min_length=1, max_length=120)
    output_relative_path: str = Field(min_length=1, max_length=120)


class LocalRenderPayload(StrictPayload):
    asset_id: str = Field(pattern=r"^asset-[0-9a-f]{32}$")


class TimelineRenderPayload(StrictPayload):
    timeline_id: str = Field(pattern=r"^tl-[0-9a-f]{16}$")
    mode: Literal["preview", "final"] = "final"
    timeline_revision: int | None = Field(default=None, ge=1)
    spec_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    local_control: bool = Field(default=False, exclude_if=lambda value: not value)


class FailingTaskPayload(StrictPayload):
    reason: str = Field(default="intentional_test_failure", min_length=1, max_length=64)
    retryable: bool = True


@dataclass
class TaskContext:
    job_id: str
    project_id: str
    temp_dir: Path
    repo: ProjectRepository
    cancel_event: asyncio.Event
    report_progress: Callable[[float, str], Awaitable[None]]
    register_process: Callable[[asyncio.subprocess.Process], None]
    media_store: MediaStore
    analysis_store: AnalysisStore
    ffprobe_path: str | None = shutil.which("ffprobe")
    ffmpeg_path: str | None = shutil.which("ffmpeg")
    production_telemetry: Any = None


@dataclass(frozen=True)
class TaskSpec:
    name: str
    resource_class: str
    retryable_by_default: bool
    payload_model: type[BaseModel]
    handler: Callable[[TaskContext, BaseModel], Awaitable[dict[str, Any] | PreparedAnalysis]]


async def _handle_noop_echo(ctx: TaskContext, payload: NoopEchoPayload) -> dict[str, Any]:
    for idx in range(1, payload.steps + 1):
        if ctx.cancel_event.is_set():
            raise WorkerError(WorkerFailure.CANCELLED)
        await asyncio.sleep(payload.step_delay_seconds)
        await ctx.report_progress(idx / payload.steps, f"step_{idx}_of_{payload.steps}")
    return {"echo": payload.message, "steps_completed": payload.steps}


def _read_synthetic_input(root: Path, relative_path: str) -> bytes:
    path = resolve_within_root(root, relative_path)
    if not path.is_file():
        raise WorkerError(WorkerFailure.NOT_FOUND)
    with path.open("rb") as source:
        verify_opened_file(source, path)
        data = source.read(MAX_SYNTHETIC_BYTES + 1)
    if not 0 < len(data) <= MAX_SYNTHETIC_BYTES:
        raise WorkerError(WorkerFailure.INVALID_INPUT)
    return data


async def _handle_synthetic_probe(ctx: TaskContext, payload: SyntheticProbePayload) -> dict[str, Any]:
    if not ctx.ffprobe_path:
        raise WorkerError(WorkerFailure.TASK_FAILED)
    root = ctx.repo.get_workspace_root(ctx.project_id)
    media_bytes = _read_synthetic_input(root, payload.relative_media_path)
    proc = await asyncio.create_subprocess_exec(
        ctx.ffprobe_path, "-v", "error", "-protocol_whitelist", "pipe", "-f", "mov",
        "-enable_drefs", "0", "-use_absolute_path", "0",
        "-show_entries", "format=duration:stream=codec_type,codec_name,width,height",
        "-of", "json", "pipe:0",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        cwd=ctx.temp_dir,
    )
    ctx.register_process(proc)
    stdout, _ = await proc.communicate(media_bytes)
    if proc.returncode != 0:
        raise WorkerError(WorkerFailure.TASK_FAILED)
    parsed = json.loads(stdout.decode("utf-8"))
    await ctx.report_progress(1.0, "probe_complete")
    return {"streams": len(parsed.get("streams", [])), "duration": parsed.get("format", {}).get("duration")}


async def _handle_synthetic_preview(ctx: TaskContext, payload: SyntheticPreviewPayload) -> dict[str, Any]:
    if not ctx.ffmpeg_path:
        raise WorkerError(WorkerFailure.TASK_FAILED)
    root = ctx.repo.get_workspace_root(ctx.project_id)
    media_bytes = _read_synthetic_input(root, payload.relative_media_path)
    dest = resolve_within_root(root, payload.output_relative_path)
    if dest.exists():
        raise WorkerError(WorkerFailure.DENIED)
    dest.parent.mkdir(parents=True, exist_ok=True)
    staged = ctx.temp_dir / "preview.mp4"
    proc = await asyncio.create_subprocess_exec(
        ctx.ffmpeg_path, "-hide_banner", "-nostdin", "-loglevel", "error", "-y",
        "-protocol_whitelist", "pipe", "-f", "mov", "-enable_drefs", "0",
        "-use_absolute_path", "0", "-i", "pipe:0",
        "-vf", "scale=160:90", "-c:v", "libx264", "-threads", "1",
        "-c:a", "aac", "-ac", "1", "-movflags", "+faststart", str(staged),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
        cwd=ctx.temp_dir,
    )
    ctx.register_process(proc)
    await proc.communicate(media_bytes)
    if proc.returncode != 0 or not staged.is_file():
        raise WorkerError(WorkerFailure.TASK_FAILED)
    if ctx.cancel_event.is_set():
        raise WorkerError(WorkerFailure.CANCELLED)
    dest = resolve_within_root(root, payload.output_relative_path)
    try:
        staged.rename(dest)  # Windows rename fails atomically if dest already exists.
    except FileExistsError:
        raise WorkerError(WorkerFailure.DENIED) from None
    artifact = ctx.repo.register_artifact(
        project_id=ctx.project_id,
        job_id=ctx.job_id,
        kind="preview_mp4",
        relative_path=payload.output_relative_path,
    )
    await ctx.report_progress(1.0, "preview_complete")
    return {"artifact_id": artifact["artifact_id"], "sha256": artifact["sha256"]}


async def _handle_failing_task(ctx: TaskContext, payload: FailingTaskPayload) -> dict[str, Any]:
    await ctx.report_progress(0.25, "failing_task_started")
    raise WorkerError(WorkerFailure.TASK_FAILED)


async def _handle_local_render(ctx: TaskContext, payload: LocalRenderPayload) -> dict:
    return await ctx.media_store.render(ctx, payload.asset_id)


async def _handle_footage_analysis(ctx: TaskContext, payload: AnalysisRequest) -> PreparedAnalysis:
    return await ctx.analysis_store.prepare(ctx, payload)


async def _handle_timeline_render(ctx: TaskContext, payload: TimelineRenderPayload) -> dict[str, Any]:
    if payload.timeline_revision is None or payload.spec_sha256 is None:
        # Legacy queued jobs did not record their intended revision.
        raise WorkerError(WorkerFailure.REVISION_CONFLICT)
    with local_runtime() if payload.local_control else nullcontext():
        return await ctx.media_store.render_timeline(
            ctx, payload.timeline_id, revision=payload.timeline_revision,
            spec_sha256=payload.spec_sha256, mode=payload.mode,
        )


class TaskRegistry:
    """Allowlist of registered, typed worker tasks."""

    def __init__(self) -> None:
        self._specs: dict[str, TaskSpec] = {}
        self.register(TaskSpec(PRODUCTION_TASK, "heavy", True, ProductionPayload, run_production))
        self.register(TaskSpec("footage_analysis", "heavy", True, AnalysisRequest, _handle_footage_analysis))
        self.register(TaskSpec("local_render", "heavy", True, LocalRenderPayload, _handle_local_render))
        self.register(TaskSpec("timeline_render", "heavy", True, TimelineRenderPayload, _handle_timeline_render))
        self.register(TaskSpec("noop_echo", "light", True, NoopEchoPayload, _handle_noop_echo))
        self.register(TaskSpec("synthetic_probe", "light", True, SyntheticProbePayload, _handle_synthetic_probe))
        self.register(TaskSpec("synthetic_preview", "heavy", True, SyntheticPreviewPayload, _handle_synthetic_preview))
        self.register(TaskSpec("failing_task", "light", True, FailingTaskPayload, _handle_failing_task))

    def register(self, spec: TaskSpec) -> None:
        self._specs[spec.name] = spec

    def get(self, task_type: str) -> TaskSpec:
        spec = self._specs.get(task_type)
        if spec is None:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        return spec

    def validate_payload(self, task_type: str, payload: dict[str, Any]) -> BaseModel:
        spec = self.get(task_type)
        try:
            return spec.payload_model.model_validate(payload)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None

    def list_task_types(self) -> list[str]:
        return sorted(self._specs.keys())
