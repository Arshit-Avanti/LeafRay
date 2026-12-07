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


@dataclass(frozen=True)
class Tool:
    schema: types.Tool
    inputs: type[StrictModel]
    output: type[StrictModel]
    handler: Callable[..., Awaitable[dict]]


def register(service: LeafRayService) -> dict[str, Tool]:
    specs = (
        ("health", "Report LeafRay protocol and dependency readiness.", NoArgs, HealthResult, service.health),
        ("echo", "Return the exact supplied test nonce through structured MCP output.", EchoArgs, EchoResult, service.echo),
        ("capabilities", "List implemented, planned and unavailable capability groups.", NoArgs,
         CapabilitiesResult, service.capabilities),
        ("environment_summary", "Return the audited hardware profile and current dependency availability.", NoArgs,
         EnvironmentResult, service.environment_summary),
        ("project_status", "Read status for the approved stage00c fixture project.", ProjectArgs,
         ProjectResult, service.project_status),
        ("media_probe", "Probe stage00c synthetic-clip metadata using fixed local FFprobe settings.", MediaArgs,
         MediaResult, service.media_probe),
    )
    tools = {}
    for name, description, inputs, output, handler in specs:
        key = f"leafray_{name}"
        schema = types.Tool(
            name=key, description=description, inputSchema=inputs.model_json_schema(),
            outputSchema=output.model_json_schema(),
            annotations=types.ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                                              idempotentHint=True, openWorldHint=False),
        )
        tools[key] = Tool(schema, inputs, output, handler)
    return tools
