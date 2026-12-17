"""Job-local render keys and lossless H.264 segment stitching for Pro Studio."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import subprocess
from typing import Callable


def digest(value) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def file_digest(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def qsv_runtime_error(stderr: bytes) -> bool:
    return any(marker in stderr.lower() for marker in (
        b"[h264_qsv @", b"mfx session", b"qsv device", b"unknown encoder 'h264_qsv'",
    ))


def active(layer: dict, frame: int, fps: float) -> bool:
    time_s = frame / fps
    return layer["start_s"] <= time_s <= layer["end_s"]


@dataclass(frozen=True)
class Segment:
    start: int
    stop: int
    shot: dict
    key: str
    base_key: str = ""


def plan_segments(
    shots: list[dict], layers: list[dict], frames: int, fps: float,
    source_hash: Callable[[str], str], settings: dict, design: dict,
) -> list[Segment]:
    visual_shots = [
        {**{k: v for k, v in shot.items() if k not in ("id", "source_path", "audio_offset")},
         "source_hash": source_hash(shot["source_path"])}
        for shot in shots
    ]
    # Tracking can depend on earlier frames, including across shot boundaries.
    vfx = settings["vfx"]
    tracking = any(vfx.get(kind, {}).get("enabled") for kind in ("pose_tracking", "object_tracking"))
    tracks = digest(visual_shots) if vfx.get("enabled") and tracking else None
    face_tracked = any((shot.get("camera") or {}).get("face_track") for shot in shots)
    face_inputs = digest(visual_shots) if face_tracked else None

    indices = [
        next((i for i, shot in enumerate(shots)
              if shot["timeline_start_s"] <= frame / fps < shot["timeline_end_s"]), len(shots) - 1)
        for frame in range(frames)
    ]
    segments = []
    start = 0
    previous_camera = None
    grain_choices: dict[float, float] = {}
    while start < frames:
        index = indices[start]
        stop = start + 1
        while stop < frames and indices[stop] == index:
            stop += 1
        shot = visual_shots[index]
        grade_global = dict(settings.get("grade") or {})
        grade_shot = dict(shot.get("grade_override") or {})
        grade = {**grade_global, **grade_shot}
        finishing_keys = ("film_grain", "halation_strength", "vignette_strength")
        base_grade_global = {k: v for k, v in grade_global.items() if k not in finishing_keys}
        base_grade_shot = {k: v for k, v in grade_shot.items() if k not in finishing_keys}
        finishing_grade = {k: grade.get(k, 0.0) for k in finishing_keys}
        grain = float(grade.get("film_grain", 0.0))
        if grain > 0.001:
            # Grain tiles are seeded in order of first use by the existing grader.
            grain_choices.setdefault(round(grain, 3), grain)
        overlays = [
            layer for layer in layers
            if any(active(layer, frame, fps) for frame in range(start, stop))
        ]
        # Particle/fluid and similar browser effects can carry state between frames.
        stateful = {"webgl_fluid", "quarks_vfx", "spark_splat", "custom_html_overlay"}
        stateful_passes = {layer["z_layer"] for layer in layers if layer.get("type") in stateful}
        overlay_dependencies = [
            layer for layer in layers if layer in overlays or layer["z_layer"] in stateful_passes
        ]
        transition = shot.get("transition_in") or {}
        cam_cfg = shot.get("camera") or {}
        next_shot = visual_shots[index + 1] if index + 1 < len(visual_shots) else None
        next_cam = (next_shot.get("camera") or {}) if next_shot else {}
        uses_previous = (
            (
                transition.get("duration_s", 0) > 0
                and transition.get("type") in {
                    "cross_dissolve", "whip_blur", "whip_pan_blur", "light_sweep",
                    "angled_mask_wipe", "liquid_glsl", "luma_wipe",
                    "directional_luma_wipe", "film_halation_glow", "beat_flash_zoom",
                }
            )
            or bool(cam_cfg.get("scale_through_enter"))
        )
        outgoing_carryover = (
            shot.get("transition_out")
            or bool(cam_cfg.get("scale_through_exit"))
            or bool(next_cam.get("scale_through_enter"))
        )
        camera = digest({
            "frame_range": [start, stop], "tracks": tracks, "face_inputs": face_inputs,
            "shot": {k: v for k, v in shot.items() if k not in ("grade_override", "vfx_effects")},
            "camera_rig": cam_cfg or None,
            "incoming_transition": transition or None,
            "outgoing_carryover": outgoing_carryover or None,
            "previous_camera": previous_camera if uses_previous else None,
        })
        base_shot = {**shot, "grade_override": base_grade_shot} if base_grade_shot else {k: v for k, v in shot.items() if k != "grade_override"}
        base_settings = {
            **{k: v for k, v in settings.items() if k not in ("grade", "bar_height")},
            "grade": base_grade_global,
        }
        base_key = digest({
            "camera": camera,
            "shot": base_shot,
            "settings": base_settings,
            "wb_anchor": shot.get("grade_override", {}).get("wb_anchor_shot_id"),
        })
        key = digest({
            "base_key": base_key,
            "overlays": overlay_dependencies,
            "design": design if overlay_dependencies else None,
            "finishing_grade": finishing_grade,
            "bar_height": settings.get("bar_height", 0),
            "grain_history": list(grain_choices.values()) if grain > 0.001 else [],
        })
        segments.append(Segment(start, stop, shots[index], key, base_key))
        previous_camera = camera
        start = stop
    return segments


def stream_signature(path: Path, ffprobe: str, kwargs: dict) -> dict:
    proc = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_data_hash", "sha256",
         "-show_entries", "stream=codec_name,width,height,pix_fmt,avg_frame_rate,time_base,"
         "extradata_hash,nb_frames", "-of", "json", str(path)],
        capture_output=True, check=True, timeout=30, **kwargs,
    )
    stream, = json.loads(proc.stdout)["streams"]
    return stream


def concat_segments(
    root: Path, entries: list[tuple[Path, dict]], output: Path,
    *, width: int, height: int, fps: float, ffmpeg: str, kwargs: dict,
) -> None:
    # The demuxer uses microseconds. Round cumulative positions to avoid drift.
    rate = Fraction(str(fps))
    manifest = root / "concat.ffconcat"
    elapsed = 0
    frames = 0
    expected = None
    lines = ["ffconcat version 1.0"]
    for path, stream in entries:
        if (
            stream["codec_name"] != "h264" or stream["width"] != width or stream["height"] != height
            or Fraction(stream["avg_frame_rate"]) != rate
        ):
            raise RuntimeError("Invalid H.264 segment format")
        signature = {k: v for k, v in stream.items() if k != "nb_frames"}
        if expected is not None and signature != expected:
            raise RuntimeError("H.264 segments have incompatible stream parameters")
        expected = signature
        frames += int(stream["nb_frames"])
        boundary = round(frames * 1_000_000 / rate)
        # The caller supplies only generated hexadecimal names in the job directory.
        lines.extend((f"file {path.name}", f"duration {(boundary - elapsed) / 1_000_000:.6f}"))
        elapsed = boundary
    manifest.write_text("\n".join(lines) + "\n", encoding="ascii")
    subprocess.run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "1",
         "-protocol_whitelist", "file", "-i", str(manifest), "-map", "0:v:0", "-c", "copy",
         "-video_track_timescale", str(rate.numerator), str(output)],
        check=True, timeout=120, **kwargs,
    )
