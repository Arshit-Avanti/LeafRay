import sys

import anyio
from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server
from pydantic import ValidationError

from . import SERVER_VERSION
from .config import Config
from .errors import Failure, ToolFailure, audit, configure_logging
from .service import LeafRayService
from .tools import register

MAX_LINE_BYTES = 16 * 1024


class BoundedInput:
    """Keep malformed and oversized records out of the SDK transport."""

    async def __aiter__(self):
        while raw := await anyio.to_thread.run_sync(sys.stdin.buffer.readline, MAX_LINE_BYTES + 1):
            if len(raw) > MAX_LINE_BYTES:
                audit("input_limit")
                return
            try:
                types.JSONRPCMessage.model_validate_json(raw)
            except ValidationError:
                audit("malformed_record")
                continue
            yield raw.decode("utf-8")


def result_error(failure: Failure) -> types.CallToolResult:
    audit(failure.name)
    return types.CallToolResult(
        isError=True, content=[types.TextContent(type="text", text=failure.value)],
        structuredContent={"code": failure.name, "message": failure.value},
    )


def make_server(config: Config) -> Server:
    server = Server("leafray", version=SERVER_VERSION)
    registry = register(LeafRayService(config))
    probe_slot = anyio.CapacityLimiter(1)

    @server.list_tools()
    async def list_tools() -> list[types.Tool]:
        audit("tools_list")
        return [tool.schema for tool in registry.values()]

    @server.call_tool(validate_input=False)
    async def call_tool(name: str, arguments: dict) -> types.CallToolResult | dict:
        tool = registry.get(name)
        if tool is None:
            return result_error(Failure.UNKNOWN_TOOL)
        try:
            params = tool.inputs.model_validate(arguments)
        except ValidationError:
            return result_error(Failure.INVALID_INPUT)

        try:
            if name == "leafray_media_probe":
                probe_slot.acquire_nowait()
                try:
                    output = await tool.handler(**params.model_dump())
                finally:
                    probe_slot.release()
            else:
                output = await tool.handler(**params.model_dump())
            result = tool.output.model_validate(output).model_dump(mode="json")
            audit(name)
            return result
        except anyio.WouldBlock:
            return result_error(Failure.BUSY)
        except ToolFailure as exc:
            return result_error(exc.failure)
        except Exception:
            return result_error(Failure.INTERNAL)

    return server


async def serve(config: Config) -> None:
    server = make_server(config)
    audit("start")
    async with stdio_server(stdin=BoundedInput()) as (incoming, outgoing):
        await server.run(incoming, outgoing, server.create_initialization_options())
    audit("stop")


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    if sys.version_info[:2] != (3, 12):
        audit("python_312_required")
        return 2
    try:
        config = Config.from_args(argv)
    except (OSError, ToolFailure):
        audit("startup_config_invalid")
        return 2
    try:
        anyio.run(serve, config)
    except Exception:
        audit("transport_failure")
        return 1
    return 0
