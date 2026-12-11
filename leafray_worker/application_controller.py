"""Compile pre-authored edit instructions and dispatch the authorized production engine."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import re
from typing import Literal

from pydantic import Field

from leafray_stack.autonomous.external_editor import (
    CAPCUT_AUTOMATION_BLOCK,
    ExternalEditProgram,
    discover_capcut_installation,
)
from leafray_stack.autonomous.proton_vpn import discover_proton_vpn

from .composition import (
    SAMPLE_RATE, Animation, Canvas, CompositionModel, CompositionSpec, FrameRate, Layer,
    OpacityKey, RotationKey, ScaleKey, SoundClip, SoundTrack, Transform, TransitionInSpec,
    VisualClip,
)
from .errors import WorkerError, WorkerFailure


class ApplicationEditRequest(CompositionModel):
    schema_version: Literal["leafray-app-control-v1"] = "leafray-app-control-v1"
    engine: Literal["capcut", "native"]
    allow_native_fallback: bool = False
    project_name: str = Field(default="Application edit", min_length=1, max_length=120)
    program: ExternalEditProgram | CompositionSpec
    final_export: bool = True


@dataclass(frozen=True)
class ApplicationRoute:
    requested_engine: str
    scheduled_engine: str | None
    blocked_reason: str | None = None

    def receipt(self) -> dict:
        return {
            "requested_engine": self.requested_engine,
            "scheduled_engine": self.scheduled_engine,
            "blocked_reason": self.blocked_reason,
        }


class UnsupportedEdit(ValueError):
    """Fixed diagnostic for an edit that the selected engine cannot preserve."""


class ApplicationController:
    """Discover installed applications and persist local edit sessions on the worker queue."""

    @staticmethod
    def discover() -> dict:
        capcut = discover_capcut_installation()
        proton = discover_proton_vpn()
        return {
            "capcut": {
                "installed": capcut.installed, "version": capcut.version,
                "executable": str(capcut.exe_path) if capcut.exe_path else None,
                "draft_directory": str(capcut.drafts_dir) if capcut.drafts_dir else None,
                "offline_operations": list(capcut.supported_operations),
                "launch_status": "operator_authorization_eligibility_and_proton_preflight_required",
                "live_status": CAPCUT_AUTOMATION_BLOCK,
            },
            "proton_vpn": {
                "installed": proton.installed, "version": proton.version,
                "launcher": str(proton.launcher_path) if proton.launcher_path else None,
            },
        }

    @staticmethod
    def launch_capcut(*, authorized: bool, eligible: bool, connect_vpn: bool = False) -> dict:
        from .capcut_launcher import open_capcut
        from leafray_stack.autonomous.proton_vpn import ProtonVpnController

        if not authorized:
            return {"status": "blocked", "reason": "capcut_operator_authorization_required"}
        if not eligible:
            return {"status": "blocked", "reason": "capcut_actual_location_eligibility_unconfirmed"}
        vpn = ProtonVpnController(authorized=True)
        status = vpn.ensure_connected() if connect_vpn else vpn.observe()
        preflight = {"verified": status.connected, "status": status.note}
        if not status.connected:
            return {"status": "blocked", "reason": "proton_preflight_failed", "vpn": preflight}
        return {**open_capcut(), "vpn": preflight, "editing_status": CAPCUT_AUTOMATION_BLOCK}

    @staticmethod
    def route(request: ApplicationEditRequest) -> ApplicationRoute:
        if request.engine == "native":
            return ApplicationRoute("native", "leafray-v2-ffmpeg")
        return ApplicationRoute(
            "capcut", "leafray-v2-ffmpeg" if request.allow_native_fallback else None,
            CAPCUT_AUTOMATION_BLOCK,
        )

    def submit(self, worker, project_id: str, request_id: str, request: ApplicationEditRequest) -> dict:
        route = self.route(request)
        if route.scheduled_engine is None:
            return {"status": "blocked", "route": route.receipt(), "jobs": []}
        if not re.fullmatch(r"[a-zA-Z0-9_-]{8,80}", request_id):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        program = request.program
        if isinstance(program, ExternalEditProgram):
            program = _compile_external(worker, project_id, program, request.final_export)
        if not any(track.visible and track.clips for track in program.video_tracks):
            raise UnsupportedEdit("visible_video_required")
        # Receipt fields are assigned by the controller. Plan metadata cannot assert engine provenance.
        program = program.model_copy(update={"metadata": {
            "application_route": route.receipt(), "application_session_name": request.project_name,
            "application_final_export": request.final_export,
        }})
        serial = sha256(f"{project_id}\0{request_id}".encode()).hexdigest()
        timeline = worker.timelines.create_timeline(
            project_id=project_id, name=request.project_name, composition=program,
            timeline_id=f"tl-{serial[:16]}", actor="application_control",
        )
        with worker.db.write_transaction() as conn:
            jobs = []
            for mode in ("preview", "final") if request.final_export else ("preview",):
                job = worker.scheduler.submit_job(
                    project_id=project_id, task_type="timeline_render",
                    payload={
                        "timeline_id": timeline["timeline_id"], "timeline_revision": 1,
                        "mode": mode, "local_control": True,
                    },
                    timeout_seconds=300, max_attempts=2, idempotency_key=f"app:{serial}:{mode}",
                    depends_on=[jobs[0]["job_id"]] if jobs else None, _connection=conn,
                )
                jobs.append(job)
        return {
            "status": "submitted", "route": route.receipt(), "jobs": jobs,
            "timeline_id": timeline["timeline_id"], "timeline_revision": 1,
            "timeline_sha256": timeline["spec_sha256"],
        }

    @staticmethod
    async def run_jobs(worker, jobs: list[dict], *, timeout_s: float = 660) -> list[dict]:
        """Run this session's queued jobs under the normal worker ownership and resource limits."""
        if not jobs:
            return []
        worker.startup()
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout_s
        try:
            for job in jobs:
                job_id = job["job_id"]
                while loop.time() < deadline:
                    current = worker.scheduler.get_job(job_id)
                    if current["status"] in {"succeeded", "failed", "cancelled"}:
                        break
                    if current["error_code"] == WorkerFailure.DEPENDENCY_FAILED.name:
                        break
                    await worker.step(job_id=job_id)
                    await asyncio.sleep(0.1)
        except asyncio.CancelledError:
            for job in jobs:
                current = worker.scheduler.get_job(job["job_id"])
                if current["status"] in {"queued", "running", "blocked"}:
                    worker.cancel_job(job["job_id"], project_id=job["project_id"])
            raise
        finally:
            active = list(worker._active_tasks.values())
            for task in active:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*active, return_exceptions=True)
            worker.shutdown_sync()
        return [worker.scheduler.get_job(job["job_id"]) for job in jobs]


def _compile_external(worker, project_id: str, program: ExternalEditProgram, final: bool) -> CompositionSpec:
    """Lower the compatible v1 subset. Unsupported features block the entire fallback."""
    if program.text_overlays or program.effects:
        raise UnsupportedEdit("external_typography_or_effect_requires_native_composition")
    if program.export_request.output_path or any(c.path for c in (*program.video_clips, *program.audio_clips)):
        raise UnsupportedEdit("external_program_requires_worker_asset_ids_and_managed_output")
    export = program.export_request
    geometry = (program.canvas_width, program.canvas_height, program.fps)
    if final and export.requested and geometry != (export.width, export.height, export.fps):
        raise UnsupportedEdit("external_export_geometry_differs_from_canvas")
    rate = Fraction(str(program.fps)).limit_denominator(1001)
    if abs(float(rate) - program.fps) > 0.0001:
        raise UnsupportedEdit("unsupported_frame_rate")
    width, height, _ = geometry
    if width > 1920 or height > 1920 or width * height > 1920 * 1080 or width % 2 or height % 2:
        raise UnsupportedEdit("external_canvas_exceeds_native_limit")
    canvas = Canvas(
        width=width, height=height,
        frame_rate=FrameRate(numerator=rate.numerator, denominator=rate.denominator),
    )

    def frame(ms: int) -> int:
        return round(ms * rate / 1000)

    pictures = []
    audio = []
    cursor = 0
    transitions = {"none": "none", "fade": "fade", "black fade": "fadeblack", "white fade": "fadewhite"}
    for index, clip in enumerate(program.video_clips):
        cid = f"picture-{index}"
        transition = transitions.get(clip.transition_in.casefold())
        if transition is None or bool(clip.transition_ms) != (transition != "none"):
            raise UnsupportedEdit("unsupported_external_transition")
        if not 0.25 <= clip.speed <= 4 or clip.scale_x != clip.scale_y:
            raise UnsupportedEdit("unsupported_external_speed_or_anamorphic_scale")
        source_end = frame(clip.source_out_ms)
        source = frame(clip.source_in_ms)
        count = (source_end - source) // Fraction(str(clip.speed))
        if count <= 0:
            raise UnsupportedEdit("external_media_range_below_frame_grid")
        overlap = frame(clip.transition_ms)
        start = frame(clip.target_start_ms) if clip.target_start_ms is not None else cursor - overlap
        if start < 0 or (overlap and (not pictures or start != cursor - overlap or overlap >= count
                                      or overlap >= pictures[-1].frame_count)):
            raise UnsupportedEdit("external_transition_overlap_mismatch")
        if not overlap and (transition != "none" or start < cursor):
            raise UnsupportedEdit("external_timeline_overlap")
        animation = _compile_keys(clip.keyframes, frame, count)
        pictures.append(VisualClip(
            clip_id=cid, asset_id=clip.asset_id, source_frame=source, start_frame=start, frame_count=count,
            speed=clip.speed, transform=Transform(scale=clip.scale_x), animation=animation,
            transition_in=TransitionInSpec(kind=transition, duration_frames=overlap) if overlap else None,
        ))
        asset = worker.media.get_asset(project_id, clip.asset_id)
        if clip.volume and asset["has_audio"]:
            if not 0.5 <= clip.speed <= 2:
                raise UnsupportedEdit("unsupported_external_audio_tempo")
            audio.append(SoundClip(
                clip_id=f"source-audio-{index}", asset_id=clip.asset_id,
                start_sample=round(start * SAMPLE_RATE / rate),
                source_sample=round(source * SAMPLE_RATE / rate),
                sample_count=round(count * SAMPLE_RATE / rate),
                volume=clip.volume, tempo=clip.speed,
            ))
        cursor = start + count
    for index, clip in enumerate(program.audio_clips):
        audio.append(SoundClip(
            clip_id=f"audio-{index}", asset_id=clip.asset_id,
            start_sample=clip.target_start_ms * (SAMPLE_RATE // 1000),
            source_sample=clip.source_in_ms * (SAMPLE_RATE // 1000),
            sample_count=(clip.source_out_ms - clip.source_in_ms) * (SAMPLE_RATE // 1000),
            volume=clip.volume,
        ))
    return CompositionSpec(
        output=canvas, video_tracks=[Layer(track_id="picture", clips=pictures)],
        audio_tracks=[SoundTrack(track_id="sound", clips=audio)] if audio else [],
    )


def _compile_keys(keys, frame, count: int) -> Animation:
    streams: dict[str, dict[int, float]] = {}
    for key in keys:
        per_property = streams.setdefault(key.property, {})
        offset = frame(key.time_ms)
        if offset > count or offset in per_property or key.property.startswith("position"):
            raise UnsupportedEdit("unsupported_external_keyframe")
        per_property[offset] = key.value
    if streams.get("scale_x") != streams.get("scale_y"):
        raise UnsupportedEdit("unsupported_external_anamorphic_keyframe")
    return Animation(
        scale=[ScaleKey(frame=f, value=v) for f, v in sorted(streams.get("scale_x", {}).items())],
        opacity=[OpacityKey(frame=f, value=v) for f, v in sorted(streams.get("alpha", {}).items())],
        rotation=[RotationKey(frame=f, value=v) for f, v in sorted(streams.get("rotation", {}).items())],
    )
