"""Worker-owned analysis, cache publication, and project-scoped retrieval."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import hashlib
import io
import json
import math
import os
import re
import secrets
import time

import pywintypes
from pydantic import TypeAdapter, ValidationError

from .db import utc_now_iso
from .decoder import PINS, run_codec_multi
from .errors import WorkerError, WorkerFailure, audit_event
from .footage import (
    AnalysisId, AnalysisRequest, AudioEvidence, ENGINE, FootageAnalysis, FrameInput,
    MAX_VIDEO_SAMPLES, MAX_WINDOW_US, ModelIdentity, Provenance, SCHEMA, SemanticObservation,
    TimeRange, VisionProvider,
)
from .footage_audio import AUDIO_FILTER, AudioCollector
from .footage_visual import FRAME_BYTES, HEIGHT, WIDTH, assemble, describe
from .local_files import identity, locked_reader
from .media_store import EXTENSION_DEMUXERS, _demux_input_flags, _probe_container
from .security import resolve_within_root

_FRAME_LINE = re.compile(
    rb"^\[showinfo@(extent|sample) @ [\da-fA-F]+\] n:\s*(\d+)\s+pts:\s*(-?\d+)"
    rb"\s+pts_time:\S+\s+duration:\s*(-?\d+|N/A)\s"
)
_ANALYSIS_ID = TypeAdapter(AnalysisId)
_SEMANTICS = TypeAdapter(list[SemanticObservation])


def _failure(failure=WorkerFailure.TASK_FAILED):
    return WorkerError(failure)


def _seconds(us):
    return f"{us // 1_000_000}.{us % 1_000_000:06d}"


def _window(request, duration_us):
    end = min(duration_us, request.start_us + MAX_WINDOW_US) if request.end_us is None else request.end_us
    if not request.start_us < end <= duration_us:
        raise _failure(WorkerFailure.INVALID_INPUT)
    return TimeRange(start_us=request.start_us, end_us=end)


def _pts_us(value):
    try:
        number = float(value)
    except (ValueError, TypeError):
        return None
    return round(number * 1_000_000) if math.isfinite(number) and abs(number) < 86_400 else None


def _duration_us(asset, streams, info, origin_us):
    container = _pts_us(info.get("duration")) or 0
    if asset["container_format"] == "matroska" and origin_us > 0:
        container = max(0, container - origin_us)
    ends = [container]
    for stream in streams:
        if stream.get("codec_type") in ("audio", "video"):
            duration = _pts_us(stream.get("duration"))
            if duration:
                start = _pts_us(stream.get("start_time"))
                ends.append(duration + (start - origin_us if start is not None else 0))
    return max(ends) or round(asset["duration_seconds"] * 1_000_000)


async def _verified_hash(source, asset, cancel):
    digest = hashlib.sha256()
    if identity(source) != asset["file_identity"] or os.fstat(source.fileno()).st_size != asset["size_bytes"]:
        raise _failure(WorkerFailure.DENIED)
    while True:
        if cancel.is_set():
            raise _failure(WorkerFailure.CANCELLED)
        chunk = source.read(2 * 1024 ** 2)
        if not chunk:
            break
        digest.update(chunk)
        await asyncio.sleep(0)
    if not secrets.compare_digest(digest.hexdigest(), asset["sha256"]):
        raise _failure(WorkerFailure.DENIED)
    source.seek(0)


@dataclass
class PreparedAnalysis:
    value: FootageAnalysis
    cache_hit: bool


class FrameClock:
    def __init__(self):
        self.points = []
        self.last_pts = None
        self.duration = 0
        self.step = 0

    def __call__(self, line):
        frame = _FRAME_LINE.match(line)
        if frame:
            name, index, pts, duration = frame.groups()
            pts = int(pts)
            if name == b"extent":
                if self.last_pts is not None and pts > self.last_pts:
                    self.step = pts - self.last_pts
                self.last_pts = pts
                self.duration = int(duration) if duration != b"N/A" else 0
                return
            index = int(index)
            if index != len(self.points):
                raise _failure()
            if index >= MAX_VIDEO_SAMPLES:
                raise _failure(WorkerFailure.RESOURCE_BLOCKED)
            self.points.append(pts)


def _input_args(demuxer, span, loglevel):
    # Seek with original-clock timestamps. Bound read-ahead after the requested interval.
    seek = ["-ss", _seconds(span.start_us)] if span.start_us else []
    stop = ["-t", _seconds(span.end_us - span.start_us + 250_000)]
    return [
        "-hide_banner", "-nostdin", "-loglevel", loglevel, "-nostats", "-xerror",
        "-progress", "pipe:2", "-stats_period", "0.5", "-copyts", "-start_at_zero",
        "-threads", "1", "-filter_threads", "1", "-max_streams", "4",
        *seek, *stop, *_demux_input_flags(demuxer),
    ]


async def _decode_video(ctx, source, demuxer, span, interval_us, stats, still):
    clock = FrameClock()
    raw = io.BytesIO()
    trim = f"trim=start={_seconds(span.start_us)}:end={_seconds(span.end_us)}"
    periodic = f"isnan(prev_selected_t)+gte(t-prev_selected_t,{_seconds(interval_us)})"
    selected = f"select='if(gt(scene,0.15)*gte(t-ld(0),0.100),1+0*st(0,t),{periodic})'"
    filters = (f"settb=AVTB,{trim},showinfo@extent=checksum=0,scale={WIDTH}:{HEIGHT}:flags=area,"
               f"format=rgb24,{selected},showinfo@sample=checksum=0")
    args = [
        *_input_args(demuxer, span, "info"), "-map", "0:v:0", "-an", "-sn", "-dn",
        "-vf", filters, "-fps_mode", "passthrough", "-threads:v", "1",
        "-enc_time_base", "filter", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1",
    ]
    if still:
        args[-3:-3] = ["-frames:v", "1"]

    async def progress(pct, _):
        await ctx.report_progress(0.05 + pct * 0.33, "sampling_video")

    await run_codec_multi(
        "ffmpeg", args, [source], raw, limit=FRAME_BYTES * MAX_VIDEO_SAMPLES,
        cancel=ctx.cancel_event, stats=stats, timeout=70, use_stdin_for_single=True,
        total_duration_us=span.end_us, on_progress=progress, on_stderr_line=clock,
    )
    if raw.tell() != len(clock.points) * FRAME_BYTES:
        raise _failure()
    raw.seek(0)
    frames = []
    last_pts = -1
    for i, pts in enumerate(clock.points):
        pixels = raw.read(FRAME_BYTES)
        if pts < last_pts or not span.start_us <= pts < span.end_us:
            raise _failure()
        if pts > last_pts:
            frames.append(describe(pts, pixels))
        last_pts = pts
        if i % 8 == 0:
            await asyncio.sleep(0)
            if ctx.cancel_event.is_set():
                raise _failure(WorkerFailure.CANCELLED)
        if i % 128 == 0:
            await ctx.report_progress(0.39 + 0.20 * (i / len(clock.points)), "measuring_frames")
    measured_end = min(span.end_us, clock.last_pts + clock.duration) if frames and clock.duration > 0 else None
    if not frames:
        return frames, None, None
    end = measured_end or min(span.end_us, clock.last_pts + max(1, clock.step))
    if end <= frames[-1].pts:
        raise _failure()
    return frames, end, measured_end


async def _decode_audio(ctx, source, demuxer, span, stream, stats, shots):
    rate, channels = int(stream["sample_rate"]), int(stream["channels"])
    if not 1 <= rate <= 384_000 or not 1 <= channels <= 64:
        raise _failure(WorkerFailure.RESOURCE_BLOCKED)
    collector = AudioCollector(span, rate, channels)
    trim = f"atrim=start={_seconds(span.start_us)}:end={_seconds(span.end_us)}"
    args = [
        *_input_args(demuxer, span, "error"), "-map", "0:a:0", "-vn", "-sn", "-dn",
        "-af", f"asettb=AVTB,{trim},{AUDIO_FILTER}", "-f", "null", "-",
    ]

    async def progress(pct, _):
        await ctx.report_progress(0.65 + pct * 0.23, "measuring_audio")

    await run_codec_multi(
        "ffmpeg", args, [source], collector, limit=28 * 1024 ** 2, cancel=ctx.cancel_event,
        stats=stats, timeout=65, use_stdin_for_single=True, total_duration_us=span.end_us,
        on_progress=progress,
    )
    return collector.finish(shots)


class AnalysisStore:
    def __init__(self, media, vision: VisionProvider | None = None):
        self.media = media
        self.db = media.db
        self.vision = vision
        self.model = ModelIdentity.model_validate(vision.identity) if vision is not None else None

    @staticmethod
    def get_in_conn(conn, project_id, analysis_id):
        try:
            _ANALYSIS_ID.validate_python(analysis_id)
        except ValidationError:
            raise _failure(WorkerFailure.INVALID_INPUT) from None
        row = conn.execute(
            """SELECT f.result_json FROM footage_analyses f JOIN media_assets a USING (asset_id, project_id)
               WHERE f.project_id=? AND f.analysis_id=? AND f.source_sha256=a.sha256""",
            (project_id, analysis_id),
        ).fetchone()
        if row is None:
            raise _failure(WorkerFailure.NOT_FOUND)
        return FootageAnalysis.model_validate_json(row["result_json"])

    def get(self, project_id, analysis_id):
        with self.db.read_connection() as conn:
            return self.get_in_conn(conn, project_id, analysis_id)

    @staticmethod
    def list_in_conn(conn, project_id, asset_id, *, limit=20, offset=0):
        if not 1 <= limit <= 50 or not 0 <= offset <= 100_000:
            raise _failure(WorkerFailure.INVALID_INPUT)
        if conn.execute("SELECT 1 FROM media_assets WHERE project_id=? AND asset_id=?", (project_id, asset_id)).fetchone() is None:
            raise _failure(WorkerFailure.NOT_FOUND)
        return [dict(row) for row in conn.execute(
            """SELECT f.analysis_id, f.source_sha256, f.start_us, f.end_us, f.schema_version,
                      f.engine_version, f.created_at, f.reusable
               FROM footage_analyses f JOIN media_assets a USING (asset_id, project_id)
               WHERE f.project_id=? AND f.asset_id=? AND f.source_sha256=a.sha256
               ORDER BY f.created_at DESC, f.analysis_id DESC LIMIT ? OFFSET ?""",
            (project_id, asset_id, limit, offset),
        )]

    def list(self, project_id, asset_id, **options):
        with self.db.read_connection() as conn:
            return self.list_in_conn(conn, project_id, asset_id, **options)

    def list_project(self, project_id: str, *, limit: int = 50) -> list[dict]:
        """List recent footage analysis receipts across all assets of a project."""
        if not 1 <= limit <= 200:
            raise _failure(WorkerFailure.INVALID_INPUT)
        with self.db.read_connection() as conn:
            if conn.execute("SELECT 1 FROM projects WHERE project_id=?", (project_id,)).fetchone() is None:
                raise _failure(WorkerFailure.NOT_FOUND)
            return [dict(row) for row in conn.execute(
                """SELECT f.analysis_id, f.asset_id, f.source_sha256, f.start_us, f.end_us,
                          f.schema_version, f.engine_version, f.created_at, f.reusable,
                          a.asset_kind, a.container_format, a.duration_seconds
                   FROM footage_analyses f JOIN media_assets a USING (asset_id, project_id)
                   WHERE f.project_id=? AND f.source_sha256=a.sha256
                   ORDER BY f.created_at DESC, f.analysis_id DESC LIMIT ?""",
                (project_id, limit),
            )]

    def _cached(self, project_id, asset_id, source_sha, config_sha):
        with self.db.read_connection() as conn:
            row = conn.execute(
                """SELECT result_json FROM footage_analyses WHERE project_id=? AND asset_id=?
                   AND source_sha256=? AND configuration_sha256=? AND reusable=1""",
                (project_id, asset_id, source_sha, config_sha),
            ).fetchone()
        return FootageAnalysis.model_validate_json(row["result_json"]) if row else None

    async def prepare(self, ctx, request: AnalysisRequest):
        with self.db.read_connection() as conn:
            asset = conn.execute("SELECT * FROM media_assets WHERE project_id=? AND asset_id=?",
                                 (ctx.project_id, request.asset_id)).fetchone()
        if asset is None:
            raise _failure(WorkerFailure.NOT_FOUND)
        project = self.media.project(ctx.project_id)
        demuxer = asset["container_format"]
        if demuxer not in EXTENSION_DEMUXERS.values():
            raise _failure(WorkerFailure.DENIED)
        t0 = time.perf_counter()
        await ctx.report_progress(0.02, "verifying_media_integrity")
        try:
            with locked_reader(resolve_within_root(project, self.media._asset_relative_path(asset))) as source:
                await _verified_hash(source, asset, ctx.cancel_event)
                return await self._analyze(ctx, request, asset, source, demuxer, t0)
        except (OSError, pywintypes.error):
            raise _failure(WorkerFailure.DENIED) from None

    async def _analyze(self, ctx, request, asset, source, demuxer, t0):
        interval = 125_000 if request.sampling == "detailed" else 200_000
        configuration = {
            "start_us": request.start_us, "end_us": request.end_us, "interval_us": interval,
            "engine": ENGINE, "schema": SCHEMA, "codecs": PINS,
            "model": self.model.model_dump() if self.model else None,
        }
        config_sha = hashlib.sha256(json.dumps(configuration, sort_keys=True).encode()).hexdigest()
        cached = self._cached(ctx.project_id, request.asset_id, asset["sha256"], config_sha)
        if cached:
            await ctx.report_progress(0.95, "analysis_cache_hit")
            return PreparedAnalysis(cached, True)

        streams, info = await _probe_container(source, demuxer, cancel=ctx.cancel_event)
        origin_us = _pts_us(info.get("start_time")) or 0
        still = asset["asset_kind"] == "image"
        # A still has one observation at t=0. Its placement length belongs to the timeline.
        duration_us = 1 if still else _duration_us(asset, streams, info, origin_us)
        if not 0 < duration_us <= 86_400_000_000:
            raise _failure()
        span = _window(request, duration_us)
        visual = None
        limitations = ["speech_model_unavailable"]
        if not self.vision:
            limitations.append("vision_model_unavailable")
        if span.start_us or span.end_us < duration_us:
            limitations.extend(("windowed_source_analysis", "window_boundary"))
        video_stats, audio_stats = {}, {}
        reps = []
        video = next((s for s in streams if s.get("codec_type") == "video"), None)
        if video is not None:
            frames, video_end, measured_end = await _decode_video(ctx, source, demuxer, span, interval, video_stats, still)
            if frames:
                video_span = TimeRange(start_us=span.start_us, end_us=video_end)
                visual, reps = assemble(frames, video_span, interval,
                                        (int(video["width"]), int(video["height"])), measured_end)
                limitations.append("heuristic_visual_interpretation")
                if measured_end is None:
                    limitations.append("video_end_estimated")
                del frames
            else:
                limitations.append("no_video_samples")

        await ctx.report_progress(0.63, "visual_analysis_complete")
        stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
        audio = AudioEvidence(stream_present=False)
        if stream is not None:
            audio = await _decode_audio(ctx, source, demuxer, span, stream, audio_stats, visual.shots if visual else [])
            limitations.append("heuristic_audio_interpretation")
            if not audio.analyzed_samples_per_channel:
                limitations.append("no_audio_samples")

        semantics = []
        inference_frames = 0
        if visual and self.vision:
            limitations.append("representative_only_semantics")
            try:
                count = min(len(reps), 32)
                indices = [(len(reps) - 1) * i // max(1, count - 1) for i in range(count)]
                expires = time.monotonic() + 8
                for index in indices:
                    if ctx.cancel_event.is_set():
                        raise _failure(WorkerFailure.CANCELLED)
                    shot, rep = visual.shots[index], reps[index]
                    frame = FrameInput(pts_us=rep.pts, width=WIDTH, height=HEIGHT, rgb=rep.rgb)
                    span_for_model = TimeRange(start_us=shot.start_us, end_us=shot.end_us)
                    inference_frames += 1
                    observations = await asyncio.wait_for(self.vision.observe(frame, span_for_model),
                                                          timeout=min(2, expires - time.monotonic()))
                    if len(observations) > 32 or len(semantics) + len(observations) > 4096:
                        raise ValueError("too many semantic observations")
                    checked = _SEMANTICS.validate_python(observations, strict=True)
                    if any(item.model != self.model or item.start_us < shot.start_us or item.end_us > shot.end_us
                           for item in checked):
                        raise ValueError("invalid semantic provenance")
                    semantics.extend(checked)
            except WorkerError as exc:
                if exc.failure == WorkerFailure.CANCELLED:
                    raise
                semantics.clear()
                limitations.append("vision_model_failed")
            except Exception:
                semantics.clear()
                limitations.append("vision_model_failed")

        await ctx.report_progress(0.95, "validating_analysis")
        return PreparedAnalysis(FootageAnalysis(
            analysis_id="fa-" + secrets.token_hex(16), project_id=ctx.project_id, asset_id=request.asset_id,
            source_sha256=asset["sha256"], asset_duration_us=duration_us, coverage=span, visual=visual,
            audio=audio, semantics=semantics, limitations=limitations,
            provenance=Provenance(
                codec_sha256=PINS["ffmpeg"], configuration_sha256=config_sha, vision_model=self.model,
                probe_sha256=PINS["ffprobe"], input_origin_us=origin_us,
                vision_frames_attempted=inference_frames,
                elapsed_seconds=round(time.perf_counter() - t0, 4),
                peak_codec_job_memory_bytes=max(s.get("peak_job_memory_bytes", 0) for s in (video_stats, audio_stats)),
            ),
        ), False)

    def complete(self, scheduler, job, prepared):
        report = prepared.value
        with self.db.write_transaction() as conn:
            if not prepared.cache_hit:
                conn.execute(
                    """INSERT INTO footage_analyses
                       (analysis_id, project_id, asset_id, source_sha256, configuration_sha256,
                        start_us, end_us, schema_version, engine_version, reusable, created_at, result_json)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (report.analysis_id, report.project_id, report.asset_id, report.source_sha256,
                     report.provenance.configuration_sha256, report.coverage.start_us, report.coverage.end_us,
                     report.schema_version, report.engine_version, "vision_model_failed" not in report.limitations,
                     utc_now_iso(), report.model_dump_json()),
                )
            scheduler.commit_success(conn, job["job_id"], job["attempt_number"], {
                "analysis_id": report.analysis_id, "asset_id": report.asset_id,
                "coverage": report.coverage.model_dump(), "cache_hit": prepared.cache_hit,
            })
        audit_event("footage_analysis_succeeded")
