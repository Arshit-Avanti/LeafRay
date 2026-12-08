"""Versioned capabilities implemented by the pinned FFmpeg production adapter."""

from dataclasses import asdict, dataclass
from typing import Literal


Exposure = Literal["none", "lift", "reduce"]

EXPOSURE_FILTERS = {"lift": "eq=brightness=0.045", "reduce": "eq=brightness=-0.040"}
AUDIO_FINISH = (
    "highpass=f=65,acompressor=threshold=0.20:ratio=2:attack=15:release=120,"
    "alimiter=limit=0.90:level=0:latency=1"
)


@dataclass(frozen=True)
class Capability:
    capability_id: str
    description: str
    media_kind: Literal["video", "audio"]
    parameter_contract: str
    filters: tuple[str, ...]
    keyframe_support: bool
    validation: str


CAPABILITIES = (
    Capability("video.exposure", "Bounded SDR brightness correction.", "video",
               "none | lift | reduce", ("eq",), False, "Decode and inspect the finished stream."),
    Capability("video.dissolve", "Overlapped adjacent clips and audio fades.", "video",
               "300 ms in the production policy", ("xfade", "afade"), False,
               "Verify original-clock ranges and exact overlap in the timeline."),
    Capability("video.intro_accent", "Animated brand-color accent for a short-form intro.", "video",
               "Six hexadecimal digits and a fixed 1.2-second animation", ("color", "overlay"), False,
               "Compare the accent area inside and outside the animation."),
    Capability("audio.finish", "Rumble filtering, compression, and peak limiting.", "audio",
               "On or off with a fixed filter chain", ("highpass", "acompressor", "alimiter"), False,
               "Verify audio decoding, peak level, and stream synchronization."),
)


def render_capabilities() -> dict:
    return {
        "schema_version": 1,
        "engine": "ffmpeg",
        "execution": "pinned executable, AppContainer and Job Object",
        "inputs": "project-owned checked handles and typed effect parameters",
        "output": "local H.264/AAC MP4",
        "preview_support": True,
        "licensing": "local installed build; redistribution review pending",
        "capabilities": [asdict(capability) for capability in CAPABILITIES],
    }

