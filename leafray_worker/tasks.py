"""Registered, strictly typed, non-arbitrary task handlers."""

import asyncio
from dataclasses import dataclass
import json
from pathlib import Path
import shutil
from typing import Any, Awaitable, Callable

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .errors import WorkerError, WorkerFailure
from .repository import ProjectRepository
from .security import resolve_within_root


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
    ffprobe_path: str | None = shutil.which("ffprobe")
    ffmpeg_path: str | None = shutil.which("ffmpeg")


@dataclass(frozen=True)
class TaskSpec:
    name: str
    resource_class: str
    retryable_by_default: bool
    payload_model: type[StrictPayload]
    handler: Callable[[TaskContext, StrictPayload], Awaitable[dict[str, Any]]]


async def _handle_noop_echo(ctx: TaskContext, payload: NoopEchoPayload) -> dict[str, Any]:
    for idx in range(1, payload.steps + 1):
        if ctx.cancel_event.is_set():
            raise WorkerError(WorkerFailure.CANCELLED)
        await asyncio.sleep(payload.step_delay_seconds)
        await ctx.report_progress(idx / payload.steps, f"step_{idx}_of_{payload.steps}")
    return {"echo": payload.message, "steps_completed": payload.steps}


async def _handle_synthetic_probe(ctx: TaskContext, payload: SyntheticProbePayload) -> dict[str, Any]:
    if not ctx.ffprobe_path:
        raise WorkerError(WorkerFailure.TASK_FAILED)
    root = ctx.repo.get_workspace_root(ctx.project_id)
    media_path = resolve_within_root(root, payload.relative_media_path)
    if not media_path.is_file():
        raise WorkerError(WorkerFailure.NOT_FOUND)
    media_bytes = media_path.read_bytes()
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
    src = resolve_within_root(root, payload.relative_media_path)
    if not src.is_file():
        raise WorkerError(WorkerFailure.NOT_FOUND)
    dest = resolve_within_root(root, payload.output_relative_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    staged = ctx.temp_dir / "preview.mp4"
    proc = await asyncio.create_subprocess_exec(
        ctx.ffmpeg_path, "-hide_banner", "-nostdin", "-loglevel", "error", "-y",
        "-i", str(src), "-vf", "scale=160:90", "-c:v", "libx264", "-threads", "1",
        "-c:a", "aac", "-ac", "1", "-movflags", "+faststart", str(staged),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
        cwd=ctx.temp_dir,
    )
    ctx.register_process(proc)
    await proc.communicate()
    if proc.returncode != 0 or not staged.is_file():
        raise WorkerError(WorkerFailure.TASK_FAILED)
    staged.replace(dest)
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


class TaskRegistry:
    """Allowlist of registered, typed worker tasks."""

    def __init__(self) -> None:
        self._specs: dict[str, TaskSpec] = {}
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

    def validate_payload(self, task_type: str, payload: dict[str, Any]) -> StrictPayload:
        spec = self.get(task_type)
        try:
            return spec.payload_model.model_validate(payload)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None

    def list_task_types(self) -> list[str]:
        return sorted(self._specs.keys())
