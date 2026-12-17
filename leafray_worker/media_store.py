"""Worker-owned multi-format media store, 540p proxies, and crash-safe timeline export."""

from contextlib import ExitStack
from dataclasses import dataclass
import asyncio
import io
import json
import math
import re
import os
from pathlib import Path
import secrets
import shutil
from typing import Any, Literal

import pywintypes

from .color_look import compatible_rec709, stage_hald
from .compiler import CompiledRenderPlan, compile_render_plan
from .control_runtime import runtime_snapshot
from .db import utc_now_iso
from .decoder import RENDER_JOB_MEMORY_BYTES, run_codec, run_codec_multi
from .errors import WorkerError, WorkerFailure, audit_event
from .local_files import (
    DISK_RESERVE,
    check_data_root,
    fingerprint,
    identity,
    locked_directory,
    locked_reader,
)
from .production import AI_AUTONOMOUS_POLICY, EVIDENCE_POLICIES, FRAME_GRID_POLICY, PRODUCTION_TASK, finishing_timeline_id, production_timeline_id
from .publication import discard_owned, owned_file, rename_new
from .security import resolve_within_root
from .timeline import TimelineRepository, TimelineSpec, parse_timeline
from .composition import CompositionSpec
from .production_program import ProductionAcceptance

INPUT = [
    "-protocol_whitelist", "fd", "-f", "mov", "-enable_drefs", "0",
    "-use_absolute_path", "0", "-i", "fd:",
]
ENCODE = [
    "-hide_banner", "-nostdin", "-loglevel", "error", "-xerror", "-threads", "2",
    *INPUT, "-map", "0:v:0", "-map", "0:a:0", "-map_metadata", "-1", "-map_chapters", "-1",
    "-t", "6", "-filter_threads", "2", "-vf", "fps=30,scale=320:180,setsar=1",
    "-g", "60", "-bf", "0", "-b:v", "1M", "-c:a", "aac", "-ar", "48000", "-ac", "1",
    "-b:a", "96k", "-threads:v", "2",
]
MUX = ["-movflags", "+frag_keyframe+delay_moov+default_base_moof", "-f", "mp4", "pipe:1"]
MAX_OUTPUT = 16 * 1024 * 1024

EXTENSION_DEMUXERS: dict[str, str] = {
    ".mp4": "mov",
    ".mov": "mov",
    ".m4v": "mov",
    ".m4a": "mov",
    ".mkv": "matroska",
    ".webm": "matroska",
    ".wav": "wav",
    ".mp3": "mp3",
    ".flac": "flac",
    ".png": "png_pipe",
    ".jpg": "jpeg_pipe",
    ".jpeg": "jpeg_pipe",
}
VIDEO_CODECS = frozenset({"h264", "hevc", "vp9", "av1"})
IMAGE_CODECS = frozenset({"png", "mjpeg"})
AUDIO_CODECS = frozenset({"aac", "pcm_s16le", "pcm_s24le", "pcm_f32le", "mp3", "mp3float", "flac", "opus", "vorbis"})


@dataclass(frozen=True)
class MediaPolicy:
    """Configurable per-asset, per-project, and export resource bounds."""

    max_media_bytes: int = 512 * 1024 * 1024
    max_project_bytes: int = 4 * 1024 ** 3
    max_output_bytes: int = 512 * 1024 * 1024
    disk_reserve_bytes: int = DISK_RESERVE
    max_duration_seconds: float = 1800.0
    max_video_width: int = 3840
    max_video_height: int = 2160
    max_image_width: int = 4096
    max_image_height: int = 4096


def _demux_input_flags(demuxer: str) -> list[str]:
    flags = ["-protocol_whitelist", "fd", "-f", demuxer]
    if demuxer == "mov":
        flags.extend(["-enable_drefs", "0", "-use_absolute_path", "0"])
    flags.extend(["-i", "fd:"])
    return flags


def _parse_rate(raw: str | None) -> float:
    if not raw or raw == "0/0":
        return 0.0
    if "/" in raw:
        num, den = raw.split("/", 1)
        d = float(den)
        return float(num) / d if d else 0.0
    return float(raw)


async def _probe_container(source, demuxer: str, *, count_frames: bool = False, cancel=None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    fields = (
        "codec_type,codec_name,width,height,pix_fmt,sample_rate,channels,"
        "duration,start_time,avg_frame_rate,r_frame_rate,nb_read_frames,"
        "color_space,color_transfer,color_primaries,color_range"
    )
    args = ["-v", "error", "-threads", "2", "-max_streams", "4"]
    if count_frames:
        args.append("-count_frames")
    args.extend([*_demux_input_flags(demuxer), "-show_entries", f"format=duration,start_time:stream={fields}", "-of", "json"])
    buf = io.BytesIO()
    await run_codec("ffprobe", args, source, buf, limit=32768, cancel=cancel, timeout=25)
    try:
        payload = json.loads(buf.getvalue())
        return list(payload.get("streams") or []), dict(payload.get("format") or {})
    except (json.JSONDecodeError, TypeError, ValueError):
        raise WorkerError(WorkerFailure.INVALID_INPUT) from None


async def inspect_media(source, *, output=False, cancel=None):
    """Legacy Stage 00-R H.264 + AAC probe used by local_render."""
    fields = (
        "codec_type,codec_name,width,height,pix_fmt,sample_rate,channels,"
        "duration,start_time,avg_frame_rate,nb_read_frames"
    )
    buf = io.BytesIO()
    args = ["-v", "error", "-threads", "2", "-max_streams", "2"]
    if output:
        args.append("-count_frames")
    await run_codec(
        "ffprobe",
        [*args, *INPUT, "-show_entries", "stream=" + fields, "-of", "json"],
        source,
        buf,
        limit=8192,
        cancel=cancel,
        timeout=20,
    )
    try:
        streams = json.loads(buf.getvalue())["streams"]
        video, audio = sorted(streams, key=lambda s: s["codec_type"], reverse=True)
        if not (
            video["codec_name"] == "h264"
            and audio["codec_name"] == "aac"
            and 0 < video["width"] <= 1920
            and 0 < video["height"] <= 1080
            and all(0 < float(s["duration"]) <= 300 for s in (video, audio))
        ):
            raise ValueError
        if output and not (
            video["width"] == 320
            and video["height"] == 180
            and video["pix_fmt"] == "yuv420p"
            and video["avg_frame_rate"] == "30/1"
            and int(video["nb_read_frames"]) == 180
            and int(audio["nb_read_frames"]) > 0
            and audio["sample_rate"] == "48000"
            and audio["channels"] == 1
            and abs(float(video["duration"]) - 6.0) <= 1 / 30
            and abs(float(audio["duration"]) - 6.0) <= 0.05
            and abs(float(audio["duration"]) - float(video["duration"])) <= 0.05
            and abs(float(video["start_time"]) - float(audio["start_time"])) <= 1 / 30
        ):
            raise ValueError
        return [video, audio]
    except (KeyError, ValueError, TypeError):
        raise WorkerError(WorkerFailure.INVALID_INPUT) from None


async def inspect_imported_asset(
    source,
    extension: str,
    *,
    policy: MediaPolicy | None = None,
    cancel=None,
) -> dict[str, Any]:
    """Validate and classify a multi-format input stream inside the sandboxed decoder."""
    cfg = policy or MediaPolicy()
    demuxer = EXTENSION_DEMUXERS.get(extension.lower())
    if demuxer is None:
        raise WorkerError(WorkerFailure.INVALID_INPUT)
    streams, fmt = await _probe_container(source, demuxer, count_frames=False, cancel=cancel)
    try:
        video = next((s for s in streams if s.get("codec_type") == "video"), None)
        audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
        if video is None and audio is None:
            raise ValueError
        if audio is not None:
            if audio.get("codec_name") not in AUDIO_CODECS:
                raise ValueError
            if int(audio.get("sample_rate") or 0) <= 0 or int(audio.get("channels") or 0) <= 0:
                raise ValueError

        if demuxer in ("png_pipe", "jpeg_pipe") or (
            video is not None and video.get("codec_name") in IMAGE_CODECS and audio is None
        ):
            if video is None or video.get("codec_name") not in IMAGE_CODECS:
                raise ValueError
            w, h = int(video["width"]), int(video["height"])
            if not (0 < w <= cfg.max_image_width and 0 < h <= cfg.max_image_height):
                raise ValueError
            return {
                "asset_kind": "image",
                "container_format": demuxer,
                "has_video": True,
                "has_audio": False,
                "duration_seconds": 0.0,
                "streams": [video],
            }

        if video is not None:
            if video.get("codec_name") not in VIDEO_CODECS:
                raise ValueError
            w, h = int(video["width"]), int(video["height"])
            if not (0 < w <= cfg.max_video_width and 0 < h <= cfg.max_video_height):
                raise ValueError
            dur = float(video.get("duration") or fmt.get("duration") or 0.0)
            if not (0 < dur <= cfg.max_duration_seconds):
                raise ValueError
            selected = [video] + ([audio] if audio is not None else [])
            return {
                "asset_kind": "video",
                "container_format": demuxer,
                "has_video": True,
                "has_audio": audio is not None,
                "duration_seconds": dur,
                "streams": selected,
            }

        # Audio-only asset
        assert audio is not None
        dur = float(audio.get("duration") or fmt.get("duration") or 0.0)
        if not (0 < dur <= cfg.max_duration_seconds):
            raise ValueError
        return {
            "asset_kind": "audio",
            "container_format": demuxer,
            "has_video": False,
            "has_audio": True,
            "duration_seconds": dur,
            "streams": [audio],
        }
    except (KeyError, ValueError, TypeError):
        raise WorkerError(WorkerFailure.INVALID_INPUT) from None


async def inspect_timeline_output(
    source,
    *,
    expected_width: int,
    expected_height: int,
    expected_fps: float,
    expected_duration_ms: int,
    expected_frames: int | None = None,
    frame_grid: bool = False,
    cancel=None,
) -> list[dict[str, Any]]:
    """Validate geometry, FPS, duration, and A/V sync of a rendered timeline MP4."""
    streams, _ = await _probe_container(source, "mov", count_frames=True, cancel=cancel)
    try:
        video = next(s for s in streams if s.get("codec_type") == "video")
        audio = next(s for s in streams if s.get("codec_type") == "audio")
        target_s = expected_duration_ms / 1000.0
        v_dur = float(video["duration"])
        a_dur = float(audio["duration"])
        v_start = float(video.get("start_time") or 0.0)
        a_start = float(audio.get("start_time") or 0.0)
        avg_fps = _parse_rate(video.get("avg_frame_rate"))
        v_tol = max(0.08, 2.5 / max(1, expected_fps))
        end_tol = max(1 / expected_fps, 1024 / 48000) + 0.0001
        sync_tol = end_tol if frame_grid else max(0.05, 1.5 / max(1, expected_fps))
        if not (
            video["codec_name"] == "h264"
            and video["pix_fmt"] == "yuv420p"
            and int(video["width"]) == expected_width
            and int(video["height"]) == expected_height
            and abs(avg_fps - expected_fps) <= 0.5
            and int(video.get("nb_read_frames") or 0) > 0
            and (expected_frames is None or int(video["nb_read_frames"]) == expected_frames)
            and abs(v_dur - target_s) <= v_tol
            and audio["codec_name"] == "aac"
            and int(audio.get("nb_read_frames") or 0) > 0
            and str(audio.get("sample_rate")) == "48000"
            and int(audio.get("channels") or 0) in (1, 2)
            and (not frame_grid or abs((a_start + a_dur) - (v_start + v_dur)) <= end_tol)
            and abs(a_dur - v_dur) <= 0.1
            and abs(v_start - a_start) <= sync_tol
        ):
            raise ValueError
        return [video, audio]
    except (StopIteration, KeyError, ValueError, TypeError):
        raise WorkerError(WorkerFailure.INVALID_INPUT) from None


_QC_NUMBER = rb"(-?[0-9]+(?:\.[0-9]+)?)"
_BLACK_SPAN = re.compile(rb"black_start:" + _QC_NUMBER + rb" black_end:" + _QC_NUMBER)
_VISUAL_CHANGE = re.compile(rb"lavfi\.scd\.score:\s*" + _QC_NUMBER + rb".*lavfi\.scd\.time:\s*" + _QC_NUMBER)
_SILENCE_END = re.compile(rb"silence_end:\s*" + _QC_NUMBER + rb"\s*\| silence_duration:\s*" + _QC_NUMBER)
_PEAK = re.compile(rb"Peak level dB:\s*(-inf|[-+]?\d+(?:\.\d+)?)\s*$")
_INTEGRATED = re.compile(rb"^\s+I:\s*(-inf|[-+]?\d+(?:\.\d+)?)\s+LUFS\s*$")
_TRUE_PEAK = re.compile(rb"^\s+Peak:\s*(-inf|[-+]?\d+(?:\.\d+)?)\s+dBFS\s*$")


async def inspect_export_content(source, *, cancel=None) -> dict[str, Any]:
    """Decode both streams, retaining only bounded metrics from known filter log lines."""
    black = []
    silence = []
    visual_changes = []
    peak = None
    overall = False
    found_peak = False
    loudness = None
    true_peak = None

    def collect(line: bytes) -> None:
        nonlocal peak, overall, found_peak, loudness, true_peak
        if match := _BLACK_SPAN.search(line):
            if len(black) < 64:
                black.append([round(float(value), 3) for value in match.groups()])
        elif match := _VISUAL_CHANGE.search(line):
            if len(visual_changes) < 64:
                score, time_seconds = map(float, match.groups())
                visual_changes.append({"time_seconds": round(time_seconds, 3), "score": round(score, 3)})
        elif match := _SILENCE_END.search(line):
            if len(silence) < 64:
                end, duration = map(float, match.groups())
                silence.append([round(max(0, end - duration), 3), round(end, 3)])
        elif match := _INTEGRATED.fullmatch(line):
            value = float(match[1])
            loudness = round(value, 3) if math.isfinite(value) and value > -70 else None
        elif match := _TRUE_PEAK.fullmatch(line):
            value = float(match[1])
            true_peak = round(value, 3) if math.isfinite(value) else None
        elif b"Parsed_astats" in line:
            if line.endswith(b"Overall"):
                overall = True
            elif overall and (match := _PEAK.search(line)):
                found_peak = True
                value = float(match[1])
                peak = round(value, 3) if math.isfinite(value) else None

    await run_codec_multi(
        "ffmpeg",
        ["-hide_banner", "-nostdin", "-nostats", "-v", "info", "-xerror", "-err_detect", "explode",
         "-threads", "2", *_demux_input_flags("mov"), "-filter_threads", "1",
         "-map", "0:v:0", "-vf", "blackdetect=d=0.25:pix_th=0.10:pic_th=0.98,scale=160:90,scdet=threshold=10",
         "-map", "0:a:0", "-af", "silencedetect=n=-55dB:d=0.6,astats=reset=0,ebur128=peak=true",
         "-f", "null", "pipe:1"],
        [source], io.BytesIO(), limit=8192, cancel=cancel, timeout=65,
        on_stderr_line=collect, use_stdin_for_single=True,
    )
    if not found_peak:
        raise WorkerError(WorkerFailure.TASK_FAILED)
    return {
        "strict_decode": True, "black_intervals_seconds": black, "silence_intervals_seconds": silence,
        "sample_peak_dbfs": peak, "integrated_loudness_lufs": loudness, "true_peak_dbtp": true_peak,
        "possible_clipping": (true_peak is not None and true_peak >= 0) or (peak is not None and peak >= -0.05),
        "intervals_capped": len(black) == 64 or len(silence) == 64,
        "visual_changes": visual_changes, "visual_changes_capped": len(visual_changes) == 64,
    }


class MediaStore:
    def __init__(self, repo, data_root: Path, *, policy: MediaPolicy | None = None):
        self.repo = repo
        self.db = repo.db
        self.root = data_root
        self.policy = policy or MediaPolicy()

    def project(self, project_id: str) -> Path:
        check_data_root(self.root)
        path = self.repo.get_workspace_root(project_id)
        if path != self.root / "projects" / project_id:
            raise WorkerError(WorkerFailure.DENIED)
        return path

    def reserve(self, path: Path, size: int) -> None:
        if shutil.disk_usage(path).free < self.policy.disk_reserve_bytes + size:
            raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)

    @staticmethod
    def _asset_relative_path(asset_row) -> str:
        rel = asset_row["relative_path"] if "relative_path" in asset_row.keys() else ""
        return rel or f"imports/{asset_row['asset_id']}.mp4"

    def _stage_import_copy(self, project: Path, source, stage: Path, size: int, *, lock_dir: str = "imports"):
        """Copy and verify an already-locked source handle outside SQLite's write lock."""
        src_id = identity(source)
        src_digest = fingerprint(source)
        with locked_directory(project / lock_dir, create=True), owned_file(stage, new=True) as dest:
            source.seek(0)
            shutil.copyfileobj(source, dest, 1024 * 1024)
            dest.flush()
            os.fsync(dest.fileno())
            digest = fingerprint(dest)
            if dest.seek(0, 2) != size or digest != src_digest:
                raise WorkerError(WorkerFailure.DENIED)
            return src_id, identity(dest), digest

    async def import_file(
        self,
        project_id: str,
        source_path: Path,
        *,
        expected_sha256: str | None = None,
        internal_stem: bool = False,
    ):
        project = self.project(project_id)
        source_path = Path(source_path)
        ext = source_path.suffix.lower()
        if ext not in EXTENSION_DEMUXERS:
            if source_path.is_relative_to(project):
                raise WorkerError(WorkerFailure.DENIED)
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        sub_dir = "cache" if internal_stem else "imports"
        try:
            with locked_reader(source_path) as source:
                size = os.fstat(source.fileno()).st_size
                if source_path.is_relative_to(project) or not 0 < size <= self.policy.max_media_bytes:
                    raise WorkerError(WorkerFailure.DENIED)
                self.reserve(project, size)
                if expected_sha256 is not None and await asyncio.to_thread(fingerprint, source) != expected_sha256:
                    raise WorkerError(WorkerFailure.DENIED)
                meta = await inspect_imported_asset(source, ext, policy=self.policy)
                asset = "asset-" + secrets.token_hex(16)
                stage = project / sub_dir / (asset + ".part")
                rel_path = f"{sub_dir}/{asset}{ext}"
                src_id, dest_id, digest = await asyncio.to_thread(
                    self._stage_import_copy, project, source, stage, size, lock_dir=sub_dir
                )
            try:
                with (
                    locked_directory(project / sub_dir),
                    owned_file(stage) as dest,
                    self.db.write_transaction() as conn,
                ):
                    used = conn.execute(
                        "SELECT COALESCE(SUM(size_bytes),0) FROM media_assets WHERE project_id=?",
                        (project_id,),
                    ).fetchone()[0]
                    if used + size > self.policy.max_project_bytes:
                        raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
                    self.reserve(project, size)
                    if identity(dest) != dest_id or fingerprint(dest) != digest:
                        raise WorkerError(WorkerFailure.DENIED)
                    conn.execute(
                        """
                        INSERT INTO media_assets (
                            asset_id, project_id, file_identity, sha256, size_bytes,
                            source_identity, streams_json, created_at, asset_kind,
                            container_format, relative_path, has_video, has_audio, duration_seconds
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            asset,
                            project_id,
                            dest_id,
                            digest,
                            size,
                            src_id,
                            json.dumps(meta["streams"]),
                            utc_now_iso(),
                            meta["asset_kind"],
                            meta["container_format"],
                            rel_path,
                            1 if meta["has_video"] else 0,
                            1 if meta["has_audio"] else 0,
                            float(meta["duration_seconds"]),
                        ),
                    )
                    rename_new(dest, project / rel_path)
            except BaseException:
                discard_owned(stage, dest_id)
                raise
            return {
                "asset_id": asset,
                "sha256": digest,
                "size_bytes": size,
                "asset_kind": meta["asset_kind"],
                "container_format": meta["container_format"],
                "relative_path": rel_path,
                "has_video": meta["has_video"],
                "has_audio": meta["has_audio"],
                "duration_seconds": meta["duration_seconds"],
                "streams": meta["streams"],
            }
        except (OSError, pywintypes.error):
            raise WorkerError(WorkerFailure.DENIED) from None

    def get_asset(self, project_id: str, asset_id: str) -> dict[str, Any]:
        with self.db.read_connection() as conn:
            row = conn.execute(
                "SELECT * FROM media_assets WHERE asset_id=? AND project_id=?",
                (asset_id, project_id),
            ).fetchone()
            if row is None:
                raise WorkerError(WorkerFailure.NOT_FOUND)
            proxy = conn.execute(
                "SELECT * FROM media_proxies WHERE asset_id=? AND project_id=?",
                (asset_id, project_id),
            ).fetchone()
        return {
            "asset_id": row["asset_id"],
            "project_id": row["project_id"],
            "asset_kind": row["asset_kind"],
            "container_format": row["container_format"],
            "relative_path": self._asset_relative_path(row),
            "sha256": row["sha256"],
            "size_bytes": int(row["size_bytes"]),
            "has_video": bool(row["has_video"]),
            "has_audio": bool(row["has_audio"]),
            "duration_seconds": float(row["duration_seconds"]),
            "streams": json.loads(row["streams_json"]),
            "created_at": row["created_at"],
            "proxy": (
                {
                    "relative_path": proxy["relative_path"],
                    "width": int(proxy["width"]),
                    "height": int(proxy["height"]),
                    "fps": float(proxy["fps"]),
                    "sha256": proxy["sha256"],
                    "size_bytes": int(proxy["size_bytes"]),
                    "created_at": proxy["created_at"],
                }
                if proxy is not None
                else None
            ),
        }

    def list_assets(self, project_id: str) -> list[dict[str, Any]]:
        self.project(project_id)
        with self.db.read_connection() as conn:
            rows = conn.execute(
                "SELECT asset_id FROM media_assets WHERE project_id=? AND relative_path NOT LIKE 'cache/%' ORDER BY created_at DESC",
                (project_id,),
            ).fetchall()
        return [self.get_asset(project_id, r["asset_id"]) for r in rows]

    async def ensure_proxy(self, project_id: str, asset_id: str, *, cancel=None) -> dict[str, Any]:
        """Generate or return a cached 540p proxy for a video asset without altering originals."""
        project = self.project(project_id)
        with self.db.read_connection() as conn:
            asset = conn.execute(
                "SELECT * FROM media_assets WHERE asset_id=? AND project_id=?",
                (asset_id, project_id),
            ).fetchone()
            if asset is None:
                raise WorkerError(WorkerFailure.NOT_FOUND)
            proxy_row = conn.execute(
                "SELECT * FROM media_proxies WHERE asset_id=? AND project_id=?",
                (asset_id, project_id),
            ).fetchone()

        if asset["asset_kind"] != "video":
            raise WorkerError(WorkerFailure.INVALID_INPUT)

        if proxy_row is not None:
            existing_path = project / proxy_row["relative_path"]
            if os.path.lexists(existing_path):
                with locked_reader(existing_path) as pfh:
                    p_id, p_sha = await asyncio.to_thread(lambda: (identity(pfh), fingerprint(pfh)))
                    if p_id == proxy_row["file_identity"] and p_sha == proxy_row["sha256"]:
                        return {
                            "asset_id": asset_id,
                            "cached": True,
                            "relative_path": proxy_row["relative_path"],
                            "width": int(proxy_row["width"]),
                            "height": int(proxy_row["height"]),
                            "fps": float(proxy_row["fps"]),
                            "sha256": proxy_row["sha256"],
                            "size_bytes": int(proxy_row["size_bytes"]),
                        }

        self.reserve(project, 64 * 1024 * 1024)
        src_path = project / self._asset_relative_path(asset)
        proxy_rel = f"proxies/{asset_id}_540p.mp4"
        proxy_final = project / proxy_rel
        stage = project / f"proxies/{asset_id}_540p.mp4.part"
        has_audio = bool(asset["has_audio"])
        demuxer = asset["container_format"] or "mov"

        with (
            locked_reader(src_path) as source,
            locked_directory(project / "proxies", create=True),
        ):
            src_id, src_sha = await asyncio.to_thread(lambda: (identity(source), fingerprint(source)))
            if src_id != asset["file_identity"] or src_sha != asset["sha256"]:
                raise WorkerError(WorkerFailure.DENIED)

            with owned_file(stage, new=True) as dest:
                file_id = identity(dest)
                try:
                    def _proxy_args(enc: str) -> list[str]:
                        px = "nv12" if enc == "h264_qsv" else "yuv420p"
                        cmd = [
                            "-hide_banner", "-nostdin", "-loglevel", "error", "-xerror", "-threads", "2",
                            *_demux_input_flags(demuxer),
                            "-map", "0:v:0",
                            *(["-map", "0:a:0"] if has_audio else ["-an"]),
                            "-map_metadata", "-1", "-map_chapters", "-1",
                            "-filter_threads", "2",
                            "-vf", "fps=30,scale=-2:540:flags=bicubic,setsar=1",
                            "-c:v", enc, "-pix_fmt", px, "-preset", "veryfast", "-g", "60", "-bf", "0", "-b:v", "1500k",
                        ]
                        if has_audio:
                            cmd.extend(["-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "96k"])
                        cmd.extend(MUX)
                        return cmd

                    try:
                        await run_codec(
                            "ffmpeg",
                            _proxy_args("h264_qsv"),
                            source,
                            dest,
                            limit=self.policy.max_output_bytes,
                            cancel=cancel,
                            timeout=120,
                        )
                    except WorkerError as exc:
                        if exc.failure != WorkerFailure.TASK_FAILED:
                            raise
                        dest.seek(0)
                        dest.truncate()
                        await run_codec(
                            "ffmpeg",
                            _proxy_args("libx264"),
                            source,
                            dest,
                            limit=self.policy.max_output_bytes,
                            cancel=cancel,
                            timeout=120,
                        )
                    dest.flush()
                    os.fsync(dest.fileno())
                    streams, _ = await _probe_container(dest, "mov", count_frames=False, cancel=cancel)
                    v_stream = next(s for s in streams if s.get("codec_type") == "video")
                    p_sha = await asyncio.to_thread(fingerprint, dest)
                    p_size = os.fstat(dest.fileno()).st_size
                    w, h = int(v_stream["width"]), int(v_stream["height"])
                    fps = _parse_rate(v_stream.get("avg_frame_rate")) or 30.0
                    with self.db.write_transaction() as conn:
                        conn.execute(
                            """
                            INSERT INTO media_proxies (
                                asset_id, project_id, relative_path, file_identity, sha256,
                                size_bytes, width, height, fps, created_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            ON CONFLICT(asset_id) DO UPDATE SET
                                relative_path=excluded.relative_path,
                                file_identity=excluded.file_identity,
                                sha256=excluded.sha256,
                                size_bytes=excluded.size_bytes,
                                width=excluded.width,
                                height=excluded.height,
                                fps=excluded.fps,
                                created_at=excluded.created_at
                            """,
                            (asset_id, project_id, proxy_rel, file_id, p_sha, p_size, w, h, fps, utc_now_iso()),
                        )
                        if os.path.lexists(proxy_final) and proxy_row is not None:
                            discard_owned(proxy_final, proxy_row["file_identity"])
                        rename_new(dest, proxy_final)
                    audit_event("proxy_generated")
                    return {
                        "asset_id": asset_id,
                        "cached": False,
                        "relative_path": proxy_rel,
                        "width": w,
                        "height": h,
                        "fps": fps,
                        "sha256": p_sha,
                        "size_bytes": p_size,
                    }
                except BaseException:
                    discard_owned(stage, file_id)
                    raise

    async def ensure_thumbnail(self, project_id: str, asset_id: str, *, cancel=None) -> bytes | None:
        """Generate or return cached JPEG thumbnail bytes inside LeafRay.LocalDecoder."""
        project = self.project(project_id)
        with self.db.read_connection() as conn:
            asset = conn.execute(
                "SELECT * FROM media_assets WHERE asset_id=? AND project_id=?",
                (asset_id, project_id),
            ).fetchone()
        if asset is None:
            raise WorkerError(WorkerFailure.NOT_FOUND)
        if asset["asset_kind"] == "audio" or not bool(asset["has_video"]):
            return None

        thumb_rel = f"cache/thumb_{asset_id}_{asset['sha256'][:12]}.jpg"
        thumb_path = resolve_within_root(project, thumb_rel)
        if os.path.lexists(thumb_path):
            with locked_reader(thumb_path) as tfh:
                data = tfh.read(256 * 1024 + 1)
            if 0 < len(data) <= 256 * 1024:
                return data

        src_path = resolve_within_root(project, self._asset_relative_path(asset))
        demuxer = asset["container_format"] or "mov"
        dur = float(asset["duration_seconds"] or 0.0)
        seek_s = 0.0 if asset["asset_kind"] == "image" or dur <= 0.6 else min(0.5, dur * 0.25)
        stage_rel = f"cache/thumb_{asset_id}_{secrets.token_hex(4)}.jpg.part"
        stage = resolve_within_root(project, stage_rel)

        with (
            locked_reader(src_path) as source,
            locked_directory(project / "cache", create=True),
        ):
            src_id = identity(source)
            if src_id != asset["file_identity"]:
                raise WorkerError(WorkerFailure.DENIED)
            args = [
                "-hide_banner", "-nostdin", "-loglevel", "error", "-xerror", "-threads", "1",
                *(["-ss", f"{seek_s:.3f}"] if seek_s > 0 else []),
                *_demux_input_flags(demuxer),
                "-map", "0:v:0", "-an", "-sn", "-dn", "-frames:v", "1",
                "-vf", "scale=320:180:force_original_aspect_ratio=decrease",
                "-c:v", "mjpeg", "-q:v", "4", "-f", "mjpeg", "pipe:1",
            ]
            with owned_file(stage, new=True) as dest:
                file_id = identity(dest)
                try:
                    await run_codec(
                        "ffmpeg",
                        args,
                        source,
                        dest,
                        limit=256 * 1024,
                        cancel=cancel,
                        timeout=20,
                    )
                    dest.flush()
                    os.fsync(dest.fileno())
                    dest.seek(0)
                    thumb_bytes = dest.read(256 * 1024 + 1)
                    if not 0 < len(thumb_bytes) <= 256 * 1024:
                        raise WorkerError(WorkerFailure.TASK_FAILED)
                    if not os.path.lexists(thumb_path):
                        rename_new(dest, thumb_path)
                    else:
                        discard_owned(stage, file_id)
                    return thumb_bytes
                except BaseException:
                    discard_owned(stage, file_id)
                    raise

    def resolve_preview_media(self, project_id: str, asset_id: str) -> dict[str, Any]:
        """Return verified read-only project-scoped media path (preferring cached 540p proxy)."""
        project = self.project(project_id)
        asset = self.get_asset(project_id, asset_id)
        if asset.get("proxy"):
            proxy_path = resolve_within_root(project, asset["proxy"]["relative_path"])
            if os.path.lexists(proxy_path):
                with locked_reader(proxy_path):
                    pass
                return {"asset_id": asset_id, "source": "proxy", "path": str(proxy_path), "asset": asset}
        orig_path = resolve_within_root(project, asset["relative_path"])
        with locked_reader(orig_path):
            pass
        return {"asset_id": asset_id, "source": "original", "path": str(orig_path), "asset": asset}

    def resolve_artifact_path(self, project_id: str, artifact_id: str) -> dict[str, Any]:
        """Verify and return the project-scoped completed artifact path."""
        project = self.project(project_id)
        art = self.repo.get_artifact(project_id, artifact_id)
        art_path = resolve_within_root(project, art["relative_path"])
        with locked_reader(art_path) as fh:
            if fingerprint(fh) != art["sha256"]:
                raise WorkerError(WorkerFailure.DENIED)
        return {"artifact": art, "path": str(art_path)}

    async def render(self, ctx, asset_id: str):
        project = self.project(ctx.project_id)
        with self.db.read_connection() as conn:
            asset = conn.execute(
                "SELECT * FROM media_assets WHERE asset_id=? AND project_id=?",
                (asset_id, ctx.project_id),
            ).fetchone()
        if not asset:
            raise WorkerError(WorkerFailure.NOT_FOUND)
        self.reserve(project, MAX_OUTPUT)
        with (
            locked_reader(project / self._asset_relative_path(asset)) as source,
            locked_directory(project / "outputs", create=True) as folder,
        ):
            src_id, src_sha = await asyncio.to_thread(lambda: (identity(source), fingerprint(source)))
            if src_id != asset["file_identity"] or src_sha != asset["sha256"]:
                raise WorkerError(WorkerFailure.DENIED)
            stage_id = secrets.token_hex(16)
            stage = folder / (stage_id + ".part")
            with owned_file(stage, new=True) as dest:
                file_id = identity(dest)
                with self.db.write_transaction() as conn:
                    conn.execute(
                        "INSERT INTO export_intents(job_id,stage_id,file_identity,state) VALUES(?,?,?,'rendering')",
                        (ctx.job_id, stage_id, file_id),
                    )
                encoder = "h264_qsv"
                try:
                    await self.encode(source, dest, encoder, ctx.cancel_event)
                except WorkerError as exc:
                    if exc.failure != WorkerFailure.TASK_FAILED:
                        raise
                    await ctx.report_progress(0.4, "hardware_encode_failed_cpu_retry")
                    dest.seek(0)
                    dest.truncate()
                    encoder = "libx264"
                    await self.encode(source, dest, encoder, ctx.cancel_event)
                dest.flush()
                os.fsync(dest.fileno())
                streams = await inspect_media(dest, output=True, cancel=ctx.cancel_event)
                out_sha = await asyncio.to_thread(fingerprint, dest)
                result = {
                    "artifact_id": "art-" + stage_id,
                    "artifact_kind": "local_h264",
                    "sha256": out_sha,
                    "encoder": encoder,
                    "streams": streams,
                }
                with self.db.write_transaction() as conn:
                    status = conn.execute("SELECT status FROM jobs WHERE job_id=?", (ctx.job_id,)).fetchone()[0]
                    if status != "running":
                        raise WorkerError(WorkerFailure.CANCELLED)
                    conn.execute(
                        "UPDATE export_intents SET state='validated',result_json=?,size_bytes=? WHERE job_id=?",
                        (json.dumps(result), os.fstat(dest.fileno()).st_size, ctx.job_id),
                    )
        return result

    async def encode(self, source, dest, encoder: str, cancel):
        pixel = "nv12" if encoder == "h264_qsv" else "yuv420p"
        await run_codec(
            "ffmpeg",
            [*ENCODE, "-c:v", encoder, "-pix_fmt", pixel, *MUX],
            source,
            dest,
            limit=MAX_OUTPUT,
            cancel=cancel,
        )

    async def encode_timeline(
        self,
        input_files: list[Any],
        plan: CompiledRenderPlan,
        dest,
        cancel,
        *,
        on_progress=None,
        stats: dict[str, Any] | None = None,
    ) -> None:
        from .studio_segments import qsv_runtime_error

        def note_qsv_error(line: bytes) -> None:
            if stats is not None and qsv_runtime_error(line):
                stats["qsv_error_reported"] = True

        await run_codec_multi(
            "ffmpeg",
            plan.ffmpeg_args,
            input_files,
            dest,
            limit=self.policy.max_output_bytes,
            cancel=cancel,
            timeout=360,
            memory_limit_bytes=RENDER_JOB_MEMORY_BYTES,
            cpu_limit_seconds=450,
            total_duration_us=plan.total_duration_ms * 1000,
            on_progress=on_progress,
            use_stdin_for_single=False,
            stats=stats,
            on_stderr_line=note_qsv_error if plan.encoder == "h264_qsv" else None,
        )

    async def render_timeline(
        self,
        ctx,
        timeline_id: str,
        *,
        revision: int,
        spec_sha256: str,
        mode: Literal["preview", "final"] = "final",
        publish: bool = True,
        preview_evidence: dict | None = None,
        audio_mastering: dict | None = None,
        refinement_evidence: dict | None = None,
        production_execution: dict | None = None,
        ai_acceptance: dict[str, Any] | None = None,
        ai_creative_evaluation: dict[str, Any] | None = None,
        return_staged_path: bool = False,
    ) -> dict[str, Any]:
        project = self.project(ctx.project_id)
        tl = TimelineRepository(self.db).get_timeline(ctx.project_id, timeline_id, revision)
        if tl["spec_sha256"] != spec_sha256:
            raise WorkerError(WorkerFailure.DENIED)
        spec = parse_timeline(tl["spec"])
        advanced = isinstance(spec, CompositionSpec)

        asset_ids: set[str] = set()
        if advanced:
            for vc in spec.all_visual_clips():
                if vc.asset_id is not None:
                    asset_ids.add(vc.asset_id)
        else:
            for vt in spec.video_tracks:
                for vc in vt.clips:
                    if vc.asset_id is not None:
                        asset_ids.add(vc.asset_id)
        for at in spec.audio_tracks:
            for ac in at.clips:
                asset_ids.add(ac.asset_id)
        if not asset_ids and not advanced:
            raise WorkerError(WorkerFailure.INVALID_INPUT)

        asset_records: dict[str, dict[str, Any]] = {}
        expected_ids: dict[Path, tuple[str, str]] = {}
        with self.db.read_connection() as conn:
            for aid in sorted(asset_ids):
                row = conn.execute(
                    "SELECT * FROM media_assets WHERE asset_id=? AND project_id=?",
                    (aid, ctx.project_id),
                ).fetchone()
                if row is None:
                    raise WorkerError(WorkerFailure.NOT_FOUND)
                imp_path = project / self._asset_relative_path(row)
                proxy_path: Path | None = None
                # v3 proxies carry no source-frame map. V2 evaluates the same
                # original timestamps in both modes, including for VFR inputs.
                if mode == "preview" and not advanced and "production_plan" not in spec.metadata:
                    prow = conn.execute(
                        "SELECT * FROM media_proxies WHERE asset_id=? AND project_id=?",
                        (aid, ctx.project_id),
                    ).fetchone()
                    if prow is not None and os.path.lexists(project / prow["relative_path"]):
                        proxy_path = project / prow["relative_path"]
                        expected_ids[proxy_path] = (prow["file_identity"], prow["sha256"])
                expected_ids[imp_path] = (row["file_identity"], row["sha256"])
                asset_records[aid] = {
                    "asset_kind": row["asset_kind"],
                    "container_format": row["container_format"],
                    "import_path": imp_path,
                    "proxy_path": proxy_path,
                    "has_video": bool(row["has_video"]),
                    "has_audio": bool(row["has_audio"]),
                    "duration_seconds": float(row["duration_seconds"]),
                    "streams": json.loads(row["streams_json"]),
                }

        self.reserve(project, self.policy.max_output_bytes)
        encoder = "h264_qsv" if spec.output.prefer_qsv else "libx264"
        master_gain_db = audio_mastering["applied_gain_db"] if audio_mastering else 0.0
        color_look = spec.output.color_look if isinstance(spec, (TimelineSpec, CompositionSpec)) else None
        if color_look is None and isinstance(spec, CompositionSpec):
            for vc in spec.all_visual_clips():
                for eff in vc.effects:
                    if eff.kind == "lut3d" and isinstance(eff.params.get("look"), str):
                        color_look = eff.params["look"]
                        break
                if color_look:
                    break
        lut_path = None
        if color_look:
            visual_clips_list = spec.all_visual_clips() if advanced else [
                c for track in spec.video_tracks for c in track.clips
            ]
            visual_assets = {c.asset_id for c in visual_clips_list if c.asset_id is not None}
            if visual_assets and not compatible_rec709(asset_records[aid] for aid in visual_assets):
                raise WorkerError(WorkerFailure.INVALID_INPUT)
            lut_path, lut_receipt = await asyncio.to_thread(stage_hald, color_look, ctx.temp_dir)
            expected_ids[lut_path] = lut_receipt
        exact_frame_grid = (
            (isinstance(spec, TimelineSpec) and spec.metadata.get("production_plan", {}).get("policy_version") in (FRAME_GRID_POLICY, AI_AUTONOMOUS_POLICY))
            or (
                isinstance(spec, CompositionSpec)
                and (
                    spec.metadata.get("production_plan", {}).get("policy_version") == AI_AUTONOMOUS_POLICY
                    or (isinstance(production_execution, dict) and production_execution.get("policy_version") == AI_AUTONOMOUS_POLICY)
                )
            )
        )
        plan = compile_render_plan(
            spec, asset_records, mode=mode, encoder=encoder, master_gain_db=master_gain_db,
            lut_path=lut_path, exact_frame_grid=exact_frame_grid,
        )

        with ExitStack() as stack:
            input_files = []
            for ri in plan.inputs:
                fh = stack.enter_context(locked_reader(ri.path))
                exp_fid, exp_sha = expected_ids[ri.path]
                fid, sha = await asyncio.to_thread(lambda f=fh: (identity(f), fingerprint(f)))
                if fid != exp_fid or sha != exp_sha:
                    raise WorkerError(WorkerFailure.DENIED)
                input_files.append(fh)

            target_dir = project / "outputs" if publish else ctx.temp_dir
            folder = stack.enter_context(locked_directory(target_dir, create=True))
            stage_id = secrets.token_hex(16)
            stage = folder / (stage_id + ".part")
            dest = stack.enter_context(owned_file(stage, new=True))
            file_id = identity(dest)
            if publish:
                with self.db.write_transaction() as conn:
                    conn.execute(
                        "INSERT INTO export_intents(job_id,stage_id,file_identity,state) VALUES(?,?,?,'rendering')",
                        (ctx.job_id, stage_id, file_id),
                    )

            run_stats: dict[str, Any] = {}
            hardware_fallback = False
            try:
                await self.encode_timeline(
                    input_files,
                    plan,
                    dest,
                    ctx.cancel_event,
                    on_progress=ctx.report_progress,
                    stats=run_stats,
                )
            except WorkerError as exc:
                if encoder != "h264_qsv" or exc.failure != WorkerFailure.TASK_FAILED:
                    raise
                if ctx.production_telemetry is not None and not run_stats.get("qsv_error_reported"):
                    raise
                hardware_fallback = True
                await ctx.report_progress(0.4, "hardware_encode_failed_cpu_retry")
                dest.seek(0)
                dest.truncate()
                encoder = "libx264"
                plan = compile_render_plan(
                    spec, asset_records, mode=mode, encoder=encoder, master_gain_db=master_gain_db,
                    lut_path=lut_path, exact_frame_grid=exact_frame_grid,
                )
                run_stats = {}
                await self.encode_timeline(
                    input_files,
                    plan,
                    dest,
                    ctx.cancel_event,
                    on_progress=ctx.report_progress,
                    stats=run_stats,
                )

            dest.flush()
            os.fsync(dest.fileno())
            await ctx.report_progress(0.95, "checking_export")
            streams = await inspect_timeline_output(
                dest,
                expected_width=plan.width,
                expected_height=plan.height,
                expected_fps=plan.fps,
                expected_duration_ms=plan.total_duration_ms,
                expected_frames=spec.frame_count if advanced else plan.expected_frames,
                frame_grid=exact_frame_grid,
                cancel=ctx.cancel_event,
            )
            if color_look and (
                any(streams[0].get(key) != "bt709" for key in ("color_space", "color_transfer", "color_primaries"))
                or streams[0].get("color_range") != "tv"
            ):
                raise WorkerError(WorkerFailure.TASK_FAILED)
            out_sha = await asyncio.to_thread(fingerprint, dest)
            out_size = os.fstat(dest.fileno()).st_size
            result = {
                "artifact_id": "art-" + stage_id,
                "artifact_kind": "timeline_preview" if mode == "preview" else "timeline_final",
                "timeline_id": timeline_id,
                "timeline_revision": tl["revision"],
                "timeline_spec_sha256": tl["spec_sha256"],
                "mode": mode,
                "encoder": encoder,
                "width": plan.width,
                "height": plan.height,
                "fps": plan.fps,
                "total_duration_ms": plan.total_duration_ms,
                "used_proxies": [ri.asset_id for ri in plan.inputs if ri.is_proxy],
                "sha256": out_sha,
                "size_bytes": out_size,
                "streams": streams,
                "render_stats": run_stats,
                "hardware_fallback": hardware_fallback,
                "validation": ["h264_aac", "geometry", "frame_rate", "duration", "decoded_frames", "av_sync"],
            }
            runtime_evidence = runtime_snapshot()
            if runtime_evidence is not None:
                result["engine"] = "leafray-v2-ffmpeg" if isinstance(spec, CompositionSpec) else "leafray-v1-ffmpeg"
                result["application_control_runtime"] = runtime_evidence
            if exact_frame_grid:
                result["validation"].append("exact_video_frame_grid")
            if color_look:
                result["color_look"] = color_look
                result["validation"].append("rec709_metadata")
            if isinstance(spec, TimelineSpec) and "production_plan" in spec.metadata:
                result["production_plan"] = spec.metadata["production_plan"]
                if "preview_refinement" in spec.metadata:
                    result["preview_refinement"] = spec.metadata["preview_refinement"]
                result["applied_finishing"] = {
                    "intro_accent": spec.intro_accent,
                    "audio_finish": spec.output.audio_finish,
                }
            elif isinstance(spec, CompositionSpec) and "production_plan" in spec.metadata:
                result["production_plan"] = spec.metadata["production_plan"]
                result["applied_finishing"] = {
                    "color_look": spec.output.color_look,
                    "master_gain_db": spec.output.master_gain_db,
                    "sub_compositions": len(spec.sub_compositions),
                }
            elif isinstance(production_execution, dict) and "production_plan" in production_execution:
                result["production_plan"] = production_execution["production_plan"]
            if "production_plan" in result or production_execution is not None:
                result["content_inspection"] = await inspect_export_content(dest, cancel=ctx.cancel_event)
                result["validation"].append("strict_decode")
                if ai_acceptance is not None:
                    result["acceptance"] = ProductionAcceptance.model_validate(ai_acceptance).model_dump(mode="json")
                else:
                    result["acceptance"] = ProductionAcceptance(
                        technical="valid_production" if mode == "final" else "valid_preview",
                        intelligence="provided_program" if production_execution is not None else "degraded_local",
                    ).model_dump(mode="json")
                if ai_creative_evaluation is not None:
                    result["creative_evaluation"] = ai_creative_evaluation
                else:
                    result["creative_evaluation"] = {
                        "state": "incomplete",
                        "evidence": ["technical_render_inspection", "rendered_visual_change_times"],
                        "missing": ["semantic_reference_analysis", "temporal_creative_review", "audience_and_narrative_review"],
                    }
            if production_execution is not None:
                result["executed_program"] = production_execution
            if ctx.production_telemetry is not None:
                result["encoder_preset"] = plan.ffmpeg_args[plan.ffmpeg_args.index("-preset") + 1]
                result["stage_telemetry"] = ctx.production_telemetry.snapshot()
            from .production_runtime import current_production_audit

            production_audit = current_production_audit()
            if production_audit is not None:
                result["engine"] = "leafray-v2-ffmpeg" if isinstance(spec, CompositionSpec) else "leafray-v1-ffmpeg"
                result["production_runtime"] = production_audit.snapshot()
            if preview_evidence is not None:
                result["preview_validation"] = preview_evidence
            if audio_mastering is not None:
                result["audio_mastering"] = audio_mastering
            if refinement_evidence is not None:
                result["refinement_comparison"] = refinement_evidence
            if plan.estimated_memory_bytes is not None:
                result["estimated_memory_bytes"] = plan.estimated_memory_bytes
            if not publish:
                preview_out = {k: result[k] for k in (
                    "encoder", "width", "height", "fps", "total_duration_ms", "sha256",
                    "validation", "render_stats", "content_inspection",
                ) if k in result}
                if return_staged_path:
                    preview_out["staged_path"] = str(stage)
                return preview_out
            with self.db.write_transaction() as conn:
                status = conn.execute("SELECT status FROM jobs WHERE job_id=?", (ctx.job_id,)).fetchone()[0]
                if status != "running":
                    raise WorkerError(WorkerFailure.CANCELLED)
                conn.execute(
                    "UPDATE export_intents SET state='validated',result_json=?,size_bytes=? WHERE job_id=?",
                    (json.dumps(result), out_size, ctx.job_id),
                )
        return result

    def reconcile(self, scheduler, job_id: str, *, telemetry=None) -> None:
        with self.db.read_connection() as conn:
            row = conn.execute(
            "SELECT e.*,j.project_id,j.attempt_count,j.task_type,j.payload_json FROM export_intents e "
                "JOIN jobs j USING(job_id) WHERE job_id=?",
                (job_id,),
            ).fetchone()
        if not row or row["state"] in ("published", "conflict"):
            return
        folder = self.project(row["project_id"]) / "outputs"
        stage = folder / (row["stage_id"] + ".part")
        final = folder / (job_id + ".mp4")
        with locked_directory(folder, create=True):
            if row["state"] == "rendering":
                if os.path.lexists(stage):
                    discard_owned(stage, row["file_identity"])
                with self.db.write_transaction() as conn:
                    conn.execute("DELETE FROM export_intents WHERE job_id=? AND state='rendering'", (job_id,))
                return
            result = json.loads(row["result_json"])
            artifact_kind = result.get("artifact_kind", "local_h264")
            candidate = stage if os.path.lexists(stage) else final
            try:
                if row["task_type"] == PRODUCTION_TASK:
                    payload = json.loads(row["payload_json"])
                    refinement = result.get("refinement_comparison")
                    if refinement is None:
                        timeline_id = production_timeline_id(job_id, simplified="preview_refinement" in result)
                    else:
                        original_id = production_timeline_id(job_id)
                        alternative_id = finishing_timeline_id(job_id)
                        timeline_id = refinement.get("selected_timeline_id")
                        if (payload.get("policy_version") not in EVIDENCE_POLICIES
                                or refinement.get("original_timeline_id") != original_id
                                or refinement.get("alternative_timeline_id") != alternative_id
                                or timeline_id not in (original_id, alternative_id)):
                            raise WorkerError(WorkerFailure.DENIED)
                    try:
                        timeline = TimelineRepository(self.db).get_timeline(row["project_id"], timeline_id, 1)
                    except WorkerError as exc:
                        if exc.failure == WorkerFailure.NOT_FOUND:
                            raise WorkerError(WorkerFailure.DENIED) from None
                        raise
                    quality = payload["intent"]["render_quality_preset"]
                    if (
                        result.get("timeline_id") != timeline_id
                        or result.get("timeline_revision") != 1
                        or result.get("timeline_spec_sha256") != timeline["spec_sha256"]
                        or result.get("mode") != ("preview" if quality == "preview" else "final")
                    ):
                        raise WorkerError(WorkerFailure.DENIED)
                if row["task_type"] == "timeline_render":
                    pinned = json.loads(row["payload_json"])
                    if pinned.get("timeline_revision") is not None and (
                        result.get("timeline_id") != pinned["timeline_id"]
                        or result.get("timeline_revision") != pinned["timeline_revision"]
                        or result.get("timeline_spec_sha256") != pinned["spec_sha256"]
                        or result.get("mode") != pinned["mode"]
                    ):
                        raise WorkerError(WorkerFailure.DENIED)
                with owned_file(candidate) as file, self.db.write_transaction() as conn:
                    if (
                        identity(file) != row["file_identity"]
                        or fingerprint(file) != result["sha256"]
                        or os.fstat(file.fileno()).st_size != row["size_bytes"]
                    ):
                        raise WorkerError(WorkerFailure.DENIED)
                    conn.execute(
                        "INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?)",
                        (
                            result["artifact_id"],
                            row["project_id"],
                            job_id,
                            artifact_kind,
                            "outputs/" + final.name,
                            result["sha256"],
                            row["size_bytes"],
                            utc_now_iso(),
                        ),
                    )
                    scheduler.commit_success(conn, job_id, row["attempt_count"], result)
                    conn.execute("UPDATE export_intents SET state='published' WHERE job_id=?", (job_id,))
                    if candidate == stage:
                        rename_new(file, final)
                    if telemetry is not None:
                        result["stage_telemetry"] = telemetry.snapshot(published=True)
                        conn.execute("UPDATE jobs SET result_json=? WHERE job_id=?",
                                     (json.dumps(result), job_id))
                        conn.execute("UPDATE export_intents SET result_json=? WHERE job_id=?",
                                     (json.dumps(result), job_id))
                audit_event("job_succeeded")
            except (WorkerError, OSError, pywintypes.error) as exc:
                if isinstance(exc, WorkerError) and exc.failure != WorkerFailure.DENIED:
                    raise
                with self.db.write_transaction() as conn:
                    conn.execute("UPDATE export_intents SET state='conflict' WHERE job_id=?", (job_id,))
                    now = utc_now_iso()
                    conn.execute(
                        "UPDATE jobs SET status='failed',error_code='DENIED',error_message=?,"
                        "worker_id=NULL,lease_expires_at=NULL,completed_at=?,updated_at=? WHERE job_id=?",
                        (WorkerFailure.DENIED.value, now, now, job_id),
                    )
                    conn.execute(
                        "UPDATE job_attempts SET status='failed',error_code='DENIED',ended_at=? "
                        "WHERE job_id=? AND attempt_number=?",
                        (now, job_id, row["attempt_count"]),
                    )
                    conn.execute(
                        "INSERT INTO job_events(job_id,event_type,status,message,created_at) "
                        "VALUES(?,'failed','failed','Publication conflict',?)",
                        (job_id, now),
                    )

    def _sweep_orphaned_part_files(self) -> None:
        with self.db.read_connection() as conn:
            projects = [r["project_id"] for r in conn.execute("SELECT project_id FROM projects").fetchall()]
            protected_stages = {
                r["stage_id"]
                for r in conn.execute("SELECT stage_id FROM export_intents WHERE state='conflict'").fetchall()
            }
        for pid in projects:
            try:
                proj_dir = self.project(pid)
            except WorkerError:
                continue
            for sub in ("imports", "proxies", "outputs", "cache"):
                folder = proj_dir / sub
                if not folder.is_dir():
                    continue
                try:
                    with locked_directory(folder):
                        for entry in os.scandir(folder):
                            if not entry.name.endswith(".part"):
                                continue
                            if sub == "outputs" and entry.name[:-5] in protected_stages:
                                continue
                            target = folder / entry.name
                            try:
                                os.unlink(target)
                            except OSError:
                                pass
                except (WorkerError, OSError, pywintypes.error):
                    pass

    def recover(self, scheduler) -> None:
        with self.db.read_connection() as conn:
            jobs = conn.execute(
                "SELECT job_id FROM export_intents WHERE state IN ('rendering','validated')"
            ).fetchall()
        for row in jobs:
            self.reconcile(scheduler, row["job_id"])
        self._sweep_orphaned_part_files()
