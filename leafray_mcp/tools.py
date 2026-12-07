from dataclasses import dataclass
from typing import Annotated, Awaitable, Callable, Literal

from mcp import types
from pydantic import BaseModel, ConfigDict, Field

from .service import LeafRayService

Identifier = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[a-z][a-z0-9-]*$")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class NoArgs(StrictModel):
    pass


class EchoArgs(StrictModel):
    nonce: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class ProjectArgs(StrictModel):
    project_id: Identifier


class MediaArgs(ProjectArgs):
    media_id: Identifier


class Dependencies(StrictModel):
    python: str
    mcp_sdk: str
    ffprobe_available: bool


class HealthResult(StrictModel):
    server_version: str
    protocol_ready: bool
    dependencies: Dependencies
    capability_groups: list[str]


class EchoResult(EchoArgs):
    status: Literal["ok"]
    api_version: Literal["1"]
    fixture: Literal[True]


class CapabilitiesResult(StrictModel):
    api_version: Literal["1"]
    implemented: list[str]
    planned: list[str]
    unavailable: list[str]


class EnvironmentResult(StrictModel):
    profile: str
    cpu_model: str
    memory_gib: int
    gpu: str
    npu: str
    os: str
    dependencies: Dependencies


class ProjectResult(StrictModel):
    project_id: Identifier
    revision: int
    state: Literal["read_only_fixture"]
    media_ids: list[Identifier]


class MediaResult(StrictModel):
    duration_seconds: float = Field(gt=0, le=120, allow_inf_nan=False)
    width: int = Field(ge=1, le=8192)
    height: int = Field(ge=1, le=8192)
    frame_rate: float = Field(gt=0, le=240, allow_inf_nan=False)
    video_codec: str = Field(pattern=r"^[a-z0-9_]{1,24}$")
    audio_codec: str = Field(pattern=r"^[a-z0-9_]{1,24}$")
    audio_channels: int = Field(ge=1, le=32)
    size_bytes: int = Field(gt=0, le=2 * 1024 * 1024)


class WorkerHealthResult(StrictModel):
    worker_version: str
    schema_version: int
    integrity_ok: bool
    active_counts: dict[str, int]
    registered_tasks: list[str]


class WorkerProjectResult(StrictModel):
    project_id: Identifier
    status: str
    revision: int
    artifact_count: int
    job_counts: dict[str, int]


class JobLookupArgs(StrictModel):
    project_id: Identifier
    job_id: str = Field(min_length=5, max_length=40, pattern=r"^job-[a-f0-9]+$")


class JobListArgs(StrictModel):
    project_id: Identifier
    status: str | None = Field(default=None, max_length=32)
    limit: int = Field(default=20, ge=1, le=100)


class JobSubmitArgs(StrictModel):
    project_id: Identifier
    task_type: Literal["noop_echo"]
    payload: dict[str, object]
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=80)
    expected_revision: int | None = Field(default=None, ge=1)


class JobSummaryResult(StrictModel):
    job_id: str
    project_id: Identifier
    task_type: str
    status: str
    progress: float
    attempt_count: int
    error_code: str | None


class JobListResult(StrictModel):
    jobs: list[JobSummaryResult]


class TimelineLookupArgs(StrictModel):
    project_id: Identifier
    timeline_id: str = Field(min_length=5, max_length=32, pattern=r"^tl-[a-f0-9]{16}$")


class TimelineSummaryResult(StrictModel):
    timeline_id: str
    project_id: Identifier
    name: str
    revision: int
    spec_sha256: str
    total_duration_ms: int
    output: dict[str, object]
    video_track_count: int
    audio_track_count: int
    clip_count: int
    updated_at: str


class TimelineListResult(StrictModel):
    timelines: list[TimelineSummaryResult]


@dataclass(frozen=True)
class Tool:
    schema: types.Tool
    inputs: type[StrictModel]
    output: type[StrictModel]
    handler: Callable[..., Awaitable[dict]]


def register(service: LeafRayService) -> dict[str, Tool]:
    specs = [
        ("health", "Report LeafRay protocol and dependency readiness.", NoArgs, HealthResult, service.health, True),
        ("echo", "Return the exact supplied test nonce through structured MCP output.", EchoArgs, EchoResult, service.echo, True),
        ("capabilities", "List implemented, planned and unavailable capability groups.", NoArgs,
         CapabilitiesResult, service.capabilities, True),
        ("environment_summary", "Return the audited hardware profile and current dependency availability.", NoArgs,
         EnvironmentResult, service.environment_summary, True),
        ("project_status", "Read status for the approved stage00c fixture project.", ProjectArgs,
         ProjectResult, service.project_status, True),
        ("media_probe", "Probe stage00c synthetic-clip metadata using fixed local FFprobe settings.", MediaArgs,
         MediaResult, service.media_probe, True),
    ]
    if service.config.worker is not None:
        specs.extend([
            ("worker_health", "Report LeafRay Stage 00-D worker health and schema status.", NoArgs,
             WorkerHealthResult, service.worker_health, True),
            ("worker_project_status", "Read shared project revision and job counts from the worker.", ProjectArgs,
             WorkerProjectResult, service.worker_project_status, True),
            ("job_status", "Read job status from the shared LeafRay worker.", JobLookupArgs,
             JobSummaryResult, service.job_status, True),
            ("job_list", "List jobs for an authorized project from the shared worker.", JobListArgs,
             JobListResult, service.job_list, True),
            ("timeline_list", "List project timelines from the shared worker (read-only).", ProjectArgs,
             TimelineListResult, service.timeline_list, True),
            ("timeline_status", "Read timeline summary and output profile from the shared worker.", TimelineLookupArgs,
             TimelineSummaryResult, service.timeline_status, True),
        ])
        if service.config.worker.enable_write_tools:
            specs.extend([
                ("job_submit", "Submit a registered, scoped job to the shared LeafRay worker.", JobSubmitArgs,
                 JobSummaryResult, service.job_submit, False),
                ("job_cancel", "Cancel a queued or running job on the shared LeafRay worker.", JobLookupArgs,
                 JobSummaryResult, service.job_cancel, False),
            ])
    tools = {}
    for name, description, inputs, output, handler, read_only in specs:
        key = f"leafray_{name}"
        schema = types.Tool(
            name=key, description=description, inputSchema=inputs.model_json_schema(),
            outputSchema=output.model_json_schema(),
            annotations=types.ToolAnnotations(readOnlyHint=read_only, destructiveHint=False,
                                              idempotentHint=read_only, openWorldHint=False),
        )
        tools[key] = Tool(schema, inputs, output, handler)
    return tools
