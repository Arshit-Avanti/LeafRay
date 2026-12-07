from fractions import Fraction
import json
import math
import os
from pathlib import Path
import re
import subprocess

import anyio

from .errors import Failure, ToolFailure

PROBE_TIMEOUT_SECONDS = 5
PROBE_MAX_OUTPUT = 16 * 1024


async def bounded_probe(
    command: list[str], payload: bytes, *, cwd: Path,
    timeout: float = PROBE_TIMEOUT_SECONDS, output_limit: int = PROBE_MAX_OUTPUT,
) -> bytes:
    # Use an absolute executable path and only OS values required by native processes.
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
    try:
        process = await anyio.open_process(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            cwd=cwd, env=env,
        )
    except OSError:
        raise ToolFailure(Failure.PROBE_UNAVAILABLE) from None

    assert process.stdin is not None and process.stdout is not None
    output = bytearray()
    exceeded = False

    async def send_input() -> None:
        try:
            await process.stdin.send(payload)
        except (anyio.BrokenResourceError, anyio.ClosedResourceError):
            pass  # A probe may close its input as soon as it detects invalid media.
        finally:
            await process.stdin.aclose()

    try:
        with anyio.fail_after(timeout):
            async with anyio.create_task_group() as group:
                group.start_soon(send_input)
                async for chunk in process.stdout:
                    if len(output) + len(chunk) > output_limit:
                        exceeded = True
                        group.cancel_scope.cancel()
                        break
                    output.extend(chunk)
            if exceeded:
                raise ToolFailure(Failure.RESOURCE_LIMIT)
            if await process.wait() != 0:
                raise ToolFailure(Failure.PROBE_FAILED)
    except TimeoutError:
        raise ToolFailure(Failure.PROBE_TIMEOUT) from None
    except (OSError, anyio.BrokenResourceError, anyio.ClosedResourceError, ExceptionGroup):
        raise ToolFailure(Failure.PROBE_FAILED) from None
    finally:
        with anyio.CancelScope(shield=True):
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
            await process.aclose()
    return bytes(output)


def parse_metadata(output: bytes, size: int) -> dict:
    try:
        data = json.loads(output)
        video = next(stream for stream in data["streams"] if stream["codec_type"] == "video")
        audio = next(stream for stream in data["streams"] if stream["codec_type"] == "audio")
        rate_text = video["avg_frame_rate"]
        duration_text = data["format"]["duration"]
        if not isinstance(rate_text, str) or not re.fullmatch(r"[0-9]{1,7}/[0-9]{1,7}", rate_text):
            raise ValueError
        if not isinstance(duration_text, str) or len(duration_text) > 20:
            raise ValueError
        rate = float(Fraction(rate_text))
        duration = float(duration_text)
        width, height, channels = video["width"], video["height"], audio["channels"]
        codecs = (video["codec_name"], audio["codec_name"])
        if not all(isinstance(codec, str) and re.fullmatch(r"[a-z0-9_]{1,24}", codec) for codec in codecs):
            raise ValueError
        if not all(type(n) is int for n in (width, height, channels)):
            raise ValueError
        if not (1 <= width <= 8192 and 1 <= height <= 8192 and 1 <= channels <= 32
                and 0 < rate <= 240 and math.isfinite(duration) and 0 < duration <= 120):
            raise ValueError
    except (KeyError, TypeError, ValueError, OverflowError, ZeroDivisionError, StopIteration, RecursionError):
        raise ToolFailure(Failure.MEDIA_INVALID) from None
    return dict(duration_seconds=duration, width=width, height=height, frame_rate=rate,
                video_codec=codecs[0], audio_codec=codecs[1], audio_channels=channels, size_bytes=size)


async def probe_media(executable: Path, cwd: Path, payload: bytes) -> dict:
    command = [
        str(executable), "-v", "error", "-protocol_whitelist", "pipe", "-f", "mov",
        "-enable_drefs", "0", "-use_absolute_path", "0",
        "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate,channels",
        "-of", "json", "pipe:0",
    ]
    output = await bounded_probe(command, payload, cwd=cwd)
    return parse_metadata(output, len(payload))
