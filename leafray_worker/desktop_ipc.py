"""Authenticated, parent-scoped Windows Named Pipe IPC for LeafRay Desktop."""

import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
import ctypes as ct
from ctypes import wintypes as w
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import shutil
import threading
import time
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
import pywintypes
import win32api
import win32con
import win32event
import win32file
import win32pipe
import win32security

from .components import component_catalog
from .composition import Canvas, CompositionSpec, FrameRate
from .decoder import BIN, PINS
from .effects import render_capabilities
from .errors import WorkerError, WorkerFailure, audit_event
from .ipc import (
    DEFAULT_IPC_TIMEOUT_MS,
    FILE_FLAG_FIRST_PIPE_INSTANCE,
    _current_user_security_attributes,
    _current_user_sid,
    _overlapped_read,
    _overlapped_write,
    _verify_pipe_server_process,
)
from .local_files import check_data_root, check_local, fingerprint, identity, locked_directory, locked_reader
from .production import ProductionRequest, production_status, submit_production
from .publication import discard_owned, owned_file, rename_new
from .resources import available_memory_bytes
from .security import unlinked_path
from .templates import CreativeIntent, get_template_catalog_payload
from .timeline import ASPECT_PRESETS, ClipTransform, OutputProfile, TRANSITION_KINDS, TransitionSpec
from .worker import LeafRayWorker

MAX_DESKTOP_IPC_BYTES = 2 * 1024 * 1024

_kernel32 = ct.WinDLL("kernel32", use_last_error=True)
_get_pipe_client_pid = _kernel32.GetNamedPipeClientProcessId
_get_pipe_client_pid.argtypes = [w.HANDLE, ct.POINTER(w.DWORD)]
_get_pipe_client_pid.restype = w.BOOL

_cancel_io_ex = _kernel32.CancelIoEx
_cancel_io_ex.argtypes = [w.HANDLE, w.LPVOID]
_cancel_io_ex.restype = w.BOOL

ProjectId = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[a-z][a-z0-9-]*$")]
AssetId = Annotated[str, Field(pattern=r"^asset-[0-9a-f]{32}$")]
AnalysisId = Annotated[str, Field(pattern=r"^fa-[0-9a-f]{32}$")]
TimelineId = Annotated[str, Field(min_length=5, max_length=32, pattern=r"^tl-[a-f0-9]{16}$")]
JobId = Annotated[str, Field(min_length=5, max_length=40, pattern=r"^job-[a-f0-9]+$")]
ArtifactId = Annotated[str, Field(min_length=5, max_length=48, pattern=r"^art-[a-f0-9]+$")]
ClipId = Annotated[str, Field(min_length=4, max_length=48, pattern=r"^clip-[a-zA-Z0-9_-]+$")]


class StrictDesktopModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class DesktopEnvelope(StrictDesktopModel):
    method: str = Field(min_length=1, max_length=48)
    params: dict[str, Any] = Field(default_factory=dict)


class EmptyParams(StrictDesktopModel):
    pass


class ChallengeParams(StrictDesktopModel):
    nonce: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class ProjectListParams(StrictDesktopModel):
    limit: int = Field(default=100, ge=1, le=200)


class ProjectCreateParams(StrictDesktopModel):
    project_id: ProjectId
    name: str = Field(min_length=1, max_length=120)


class ProjectIdParams(StrictDesktopModel):
    project_id: ProjectId


class SaveBriefParams(StrictDesktopModel):
    project_id: ProjectId
    intent: CreativeIntent


class MediaImportParams(StrictDesktopModel):
    project_id: ProjectId
    source_path: str = Field(min_length=3, max_length=1024)


class AssetParams(StrictDesktopModel):
    project_id: ProjectId
    asset_id: AssetId


class AnalysisSubmitParams(StrictDesktopModel):
    project_id: ProjectId
    asset_id: AssetId
    start_us: int = Field(default=0, ge=0, le=86_400_000_000)
    end_us: int | None = Field(default=None, gt=0, le=86_400_000_000)
    sampling: Literal["standard", "detailed"] = "standard"


class AnalysisListParams(StrictDesktopModel):
    project_id: ProjectId
    asset_id: AssetId | None = None
    limit: int = Field(default=50, ge=1, le=200)


class AnalysisGetParams(StrictDesktopModel):
    project_id: ProjectId
    analysis_id: AnalysisId


class TimelineCreateParams(StrictDesktopModel):
    project_id: ProjectId
    name: str = Field(min_length=1, max_length=120)
    aspect_ratio: Literal["16:9", "9:16", "1:1"] = "16:9"
    fps: int = Field(default=30, ge=12, le=60)
    composition: bool = False


class TimelineGetParams(StrictDesktopModel):
    project_id: ProjectId
    timeline_id: TimelineId
    revision: int | None = Field(default=None, ge=1)


class TimelineAddClipParams(StrictDesktopModel):
    project_id: ProjectId
    timeline_id: TimelineId
    expected_revision: int = Field(ge=1)
    asset_id: AssetId
    track_index: int = Field(default=0, ge=0, le=12)
    audio_track: bool = False
    start_ms: int | None = Field(default=None, ge=0)
    in_ms: int = Field(default=0, ge=0)
    out_ms: int | None = Field(default=None, gt=0)
    scale_mode: Literal["fit", "fill", "stretch"] = "fit"
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    transition_kind: Literal[
        "hard_cut", "fade", "fadeblack", "fadewhite",
        "wipeleft", "wiperight", "slideleft", "slideright", "smoothleft", "smoothright",
    ] = "hard_cut"
    transition_ms: int = Field(default=0, ge=0, le=5000)
    volume: float = Field(default=1.0, ge=0.0, le=4.0)
    muted: bool = False


class TimelineTrimClipParams(StrictDesktopModel):
    project_id: ProjectId
    timeline_id: TimelineId
    expected_revision: int = Field(ge=1)
    clip_id: ClipId
    in_ms: int = Field(ge=0)
    out_ms: int = Field(gt=0)
    start_ms: int | None = Field(default=None, ge=0)


class TimelineSplitClipParams(StrictDesktopModel):
    project_id: ProjectId
    timeline_id: TimelineId
    expected_revision: int = Field(ge=1)
    clip_id: ClipId
    split_offset_ms: int = Field(gt=0)


class TimelineReorderParams(StrictDesktopModel):
    project_id: ProjectId
    timeline_id: TimelineId
    expected_revision: int = Field(ge=1)
    track_index: int = Field(default=0, ge=0, le=12)
    clip_ids: list[ClipId] = Field(min_length=1, max_length=200)


class TimelineTransitionParams(StrictDesktopModel):
    project_id: ProjectId
    timeline_id: TimelineId
    expected_revision: int = Field(ge=1)
    clip_id: ClipId
    kind: Literal[
        "hard_cut", "fade", "fadeblack", "fadewhite",
        "wipeleft", "wiperight", "slideleft", "slideright", "smoothleft", "smoothright",
    ]
    duration_ms: int = Field(default=0, ge=0, le=5000)


class TimelineRenderParams(StrictDesktopModel):
    project_id: ProjectId
    timeline_id: TimelineId
    mode: Literal["preview", "final"] = "preview"
    revision: int | None = Field(default=None, ge=1)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=80)


class JobListParams(StrictDesktopModel):
    project_id: ProjectId | None = None
    status: str | None = Field(default=None, max_length=32)
    limit: int = Field(default=80, ge=1, le=200)


class JobIdParams(StrictDesktopModel):
    project_id: ProjectId
    job_id: JobId


class ProductionSubmitParams(ProductionRequest):
    project_id: ProjectId
    request_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{8,80}$")


class ArtifactListParams(StrictDesktopModel):
    project_id: ProjectId | None = None
    limit: int = Field(default=100, ge=1, le=200)


class ArtifactIdParams(StrictDesktopModel):
    project_id: ProjectId
    artifact_id: ArtifactId


class ArtifactExportParams(StrictDesktopModel):
    project_id: ProjectId
    artifact_id: ArtifactId
    dest_path: str = Field(min_length=3, max_length=1024)


class ArtifactNleExportParams(StrictDesktopModel):
    project_id: ProjectId
    artifact_id: ArtifactId
    dest_path: str = Field(min_length=3, max_length=1024)
    fmt: Literal["xml", "edl"] = "xml"


class PublicMemesSyncParams(StrictDesktopModel):
    max_download: int = Field(default=24, ge=1, le=100)
    include_gifs: bool = True


class BollywoodMemesSyncParams(StrictDesktopModel):
    include_visuals: bool = True
    max_visuals: int = Field(default=10, ge=0, le=25)


class BollywoodSoundSearchParams(StrictDesktopModel):
    query: str = Field(min_length=1, max_length=120)
    limit: int = Field(default=12, ge=1, le=30)


class BollywoodSoundDownloadParams(StrictDesktopModel):
    query: str = Field(min_length=1, max_length=120)
    mood_tag: str = Field(default="general", min_length=1, max_length=40)


def _verify_pipe_client_process(pipe_handle: Any, *, allowed_client_pid: int | None) -> int:
    pid = w.DWORD()
    if not _get_pipe_client_pid(int(pipe_handle), ct.byref(pid)) or pid.value == 0:
        raise WorkerError(WorkerFailure.UNAUTHORIZED)
    client_pid = int(pid.value)
    if allowed_client_pid is not None and client_pid != allowed_client_pid:
        raise WorkerError(WorkerFailure.UNAUTHORIZED)
    proc = win32api.OpenProcess(0x1000, False, client_pid)
    try:
        tok = win32security.OpenProcessToken(int(proc), win32security.TOKEN_QUERY)
        try:
            client_sid = win32security.GetTokenInformation(tok, win32security.TokenUser)[0]
        finally:
            win32api.CloseHandle(tok)
        if client_sid != _current_user_sid():
            raise WorkerError(WorkerFailure.UNAUTHORIZED)
    finally:
        win32api.CloseHandle(proc)
    return client_pid


def _run_coro(worker: LeafRayWorker, coro: Any, timeout: float = 120.0) -> Any:
    loop = worker._loop
    if loop is not None and not loop.is_closed():
        fut = asyncio.run_coroutine_threadsafe(coro, loop)
        return fut.result(timeout=timeout)
    return asyncio.run(coro)


def _validate(model: type[BaseModel], raw: dict[str, Any]) -> Any:
    try:
        return model.model_validate(raw)
    except ValidationError:
        raise WorkerError(WorkerFailure.INVALID_INPUT) from None


def _dispatch_desktop_request(
    worker: LeafRayWorker,
    req: dict[str, Any],
    *,
    session_auth_key: bytes,
    authenticated: bool,
) -> tuple[dict[str, Any], bool]:
    envelope = _validate(DesktopEnvelope, req)
    method = envelope.method
    raw = envelope.params

    if method == "ipc_challenge":
        p = _validate(ChallengeParams, raw)
        pid = os.getpid()
        msg = f"{p.nonce}|{pid}|{worker.worker_id}".encode("utf-8")
        proof = hmac.new(session_auth_key, msg, hashlib.sha256).hexdigest()
        return {"worker_id": worker.worker_id, "pid": pid, "proof": proof}, True

    if not authenticated:
        raise WorkerError(WorkerFailure.UNAUTHORIZED)

    if method == "worker_health":
        _validate(EmptyParams, raw)
        base = worker.health()
        ffmpeg_ok = (BIN / "ffmpeg.exe").is_file()
        ffprobe_ok = (BIN / "ffprobe.exe").is_file()
        free_disk = shutil.disk_usage(worker.data_root).free
        avail_ram = available_memory_bytes()
        try:
            from leafray_stack.pro_studio.engine_registry import probe_pro_engines

            pro_engines = probe_pro_engines()
        except Exception:
            pro_engines = {}
        return {
            **base,
            "data_root": str(worker.data_root),
            "ffmpeg_available": ffmpeg_ok,
            "ffprobe_available": ffprobe_ok,
            "pinned_codecs": sorted(PINS.keys()),
            "render_capabilities": render_capabilities(),
            "production_components": component_catalog(),
            "pro_engines": pro_engines,
            "free_disk_bytes": free_disk,
            "available_ram_bytes": avail_ram,
            "resource_policy": {
                "max_heavy_jobs": worker.resources.policy.max_heavy_jobs,
                "max_light_jobs": worker.resources.policy.max_light_jobs,
                "min_free_disk_bytes": worker.resources.policy.min_free_disk_bytes,
                "min_available_ram_bytes": worker.resources.policy.min_available_ram_bytes,
            },
            "media_policy": {
                "max_media_bytes": worker.media.policy.max_media_bytes,
                "max_project_bytes": worker.media.policy.max_project_bytes,
                "max_output_bytes": worker.media.policy.max_output_bytes,
                "max_duration_seconds": worker.media.policy.max_duration_seconds,
            },
            "capabilities": {
                "local_processing_only_default": True,
                "qsv_hardware_encode": ffmpeg_ok,
                "cpu_fallback_encode": ffmpeg_ok,
                "footage_analysis": True,
                "semantic_models_installed": False,
                "autonomous_ai_editing": False,
                "youtube_publishing": False,
            },
        }, True

    if method == "templates_catalog":
        _validate(EmptyParams, raw)
        return get_template_catalog_payload(), True

    if method == "project_list":
        p = _validate(ProjectListParams, raw)
        return {"projects": worker.repo.list_projects(limit=p.limit)}, True

    if method == "project_create":
        p = _validate(ProjectCreateParams, raw)
        check_data_root(worker.data_root)
        workspace = worker.data_root / "projects" / p.project_id
        proj = worker.repo.create_project(project_id=p.project_id, name=p.name, workspace_root=workspace)
        intent = worker.repo.get_creative_intent(p.project_id)
        return {"project": proj, "creative_intent": intent}, True

    if method == "project_get":
        p = _validate(ProjectIdParams, raw)
        proj = worker.repo.get_project(p.project_id)
        intent = worker.repo.get_creative_intent(p.project_id)
        return {"project": proj, "creative_intent": intent}, True

    if method == "project_save_brief":
        p = _validate(SaveBriefParams, raw)
        saved = worker.repo.save_creative_intent(p.project_id, p.intent.model_dump(mode="json"))
        return {"creative_intent": saved}, True

    if method == "media_import":
        p = _validate(MediaImportParams, raw)
        src = unlinked_path(Path(p.source_path))
        if not src.is_file():
            raise WorkerError(WorkerFailure.NOT_FOUND)
        asset = _run_coro(worker, worker.media.import_file(p.project_id, src), timeout=60.0)
        return {"asset": asset}, True

    if method == "media_list":
        p = _validate(ProjectIdParams, raw)
        return {"assets": worker.media.list_assets(p.project_id)}, True

    if method == "media_thumbnail":
        p = _validate(AssetParams, raw)
        thumb = _run_coro(worker, worker.media.ensure_thumbnail(p.project_id, p.asset_id), timeout=30.0)
        encoded = base64.b64encode(thumb).decode("ascii") if thumb else None
        return {"asset_id": p.asset_id, "mime": "image/jpeg" if encoded else None, "data_b64": encoded}, True

    if method == "media_generate_proxy":
        p = _validate(AssetParams, raw)
        proxy = _run_coro(worker, worker.media.ensure_proxy(p.project_id, p.asset_id), timeout=130.0)
        return {"proxy": proxy}, True

    if method == "media_preview_source":
        p = _validate(AssetParams, raw)
        return worker.media.resolve_preview_media(p.project_id, p.asset_id), True

    if method == "analysis_submit":
        p = _validate(AnalysisSubmitParams, raw)
        payload = {"asset_id": p.asset_id, "start_us": p.start_us, "end_us": p.end_us, "sampling": p.sampling}
        job = worker.scheduler.submit_job(
            project_id=p.project_id,
            task_type="footage_analysis",
            payload=payload,
            timeout_seconds=160.0,
            max_attempts=1,
        )
        return {"job": job}, True

    if method == "analysis_list":
        p = _validate(AnalysisListParams, raw)
        if p.asset_id is not None:
            items = worker.footage.list(p.project_id, p.asset_id, limit=min(p.limit, 50), offset=0)
        else:
            items = worker.footage.list_project(p.project_id, limit=p.limit)
        return {"analyses": items}, True

    if method == "analysis_get":
        p = _validate(AnalysisGetParams, raw)
        report = worker.footage.get(p.project_id, p.analysis_id)
        return {"report": report.model_dump(mode="json")}, True

    if method == "timeline_list":
        p = _validate(ProjectIdParams, raw)
        return {"timelines": worker.timelines.list_timelines(p.project_id)}, True

    if method == "timeline_create":
        p = _validate(TimelineCreateParams, raw)
        w_px, h_px = ASPECT_PRESETS[p.aspect_ratio]["final"]
        if p.composition:
            spec_kw = {"composition": CompositionSpec(output=Canvas(width=w_px, height=h_px, frame_rate=FrameRate(numerator=p.fps, denominator=1)))}
        else:
            spec_kw = {"output_profile": OutputProfile(aspect_ratio=p.aspect_ratio, width=w_px, height=h_px, fps=p.fps)}
        tl = worker.timelines.create_timeline(project_id=p.project_id, name=p.name, **spec_kw)
        revs = worker.timelines.list_revisions(p.project_id, tl["timeline_id"])
        return {"timeline": tl, "revisions": revs}, True

    if method == "timeline_get":
        p = _validate(TimelineGetParams, raw)
        tl = worker.timelines.get_timeline(p.project_id, p.timeline_id, p.revision)
        revs = worker.timelines.list_revisions(p.project_id, p.timeline_id)
        return {"timeline": tl, "revisions": revs}, True

    if method == "timeline_add_clip":
        p = _validate(TimelineAddClipParams, raw)
        tl = worker.timelines.add_clip(
            project_id=p.project_id,
            timeline_id=p.timeline_id,
            expected_revision=p.expected_revision,
            asset_id=p.asset_id,
            track_index=p.track_index,
            start_ms=p.start_ms,
            in_ms=p.in_ms,
            out_ms=p.out_ms,
            transform=ClipTransform(scale_mode=p.scale_mode, opacity=p.opacity),
            transition_in=TransitionSpec(kind=p.transition_kind, duration_ms=p.transition_ms),
            volume=p.volume,
            muted=p.muted,
            is_audio_track=p.audio_track,
        )
        revs = worker.timelines.list_revisions(p.project_id, p.timeline_id)
        return {"timeline": tl, "revisions": revs}, True

    if method == "timeline_trim_clip":
        p = _validate(TimelineTrimClipParams, raw)
        tl = worker.timelines.trim_clip(
            project_id=p.project_id,
            timeline_id=p.timeline_id,
            expected_revision=p.expected_revision,
            clip_id=p.clip_id,
            in_ms=p.in_ms,
            out_ms=p.out_ms,
            start_ms=p.start_ms,
        )
        revs = worker.timelines.list_revisions(p.project_id, p.timeline_id)
        return {"timeline": tl, "revisions": revs}, True

    if method == "timeline_split_clip":
        p = _validate(TimelineSplitClipParams, raw)
        tl = worker.timelines.split_clip(
            project_id=p.project_id,
            timeline_id=p.timeline_id,
            expected_revision=p.expected_revision,
            clip_id=p.clip_id,
            split_offset_ms=p.split_offset_ms,
        )
        revs = worker.timelines.list_revisions(p.project_id, p.timeline_id)
        return {"timeline": tl, "revisions": revs}, True

    if method == "timeline_reorder":
        p = _validate(TimelineReorderParams, raw)
        tl = worker.timelines.reorder_clips(
            project_id=p.project_id,
            timeline_id=p.timeline_id,
            expected_revision=p.expected_revision,
            clip_ids=p.clip_ids,
            track_index=p.track_index,
        )
        revs = worker.timelines.list_revisions(p.project_id, p.timeline_id)
        return {"timeline": tl, "revisions": revs}, True

    if method == "timeline_set_transition":
        p = _validate(TimelineTransitionParams, raw)
        tl = worker.timelines.set_transition(
            project_id=p.project_id,
            timeline_id=p.timeline_id,
            expected_revision=p.expected_revision,
            clip_id=p.clip_id,
            kind=p.kind,
            duration_ms=p.duration_ms,
        )
        revs = worker.timelines.list_revisions(p.project_id, p.timeline_id)
        return {"timeline": tl, "revisions": revs}, True

    if method == "timeline_render":
        p = _validate(TimelineRenderParams, raw)
        job = worker.scheduler.submit_job(
            project_id=p.project_id,
            task_type="timeline_render",
            payload={"timeline_id": p.timeline_id, "mode": p.mode, "timeline_revision": p.revision},
            idempotency_key=p.idempotency_key,
            timeout_seconds=300.0,
        )
        return {"job": job}, True

    if method == "production_submit":
        p = _validate(ProductionSubmitParams, raw)
        request = ProductionRequest.model_validate(p.model_dump(exclude={"project_id", "request_id"}))
        return {"job": submit_production(worker, p.project_id, request, p.request_id)}, True

    if method == "production_latest":
        p = _validate(ProjectIdParams, raw)
        return production_status(worker, p.project_id), True

    if method == "production_get":
        p = _validate(JobIdParams, raw)
        return production_status(worker, p.project_id, p.job_id), True

    if method == "job_list":
        p = _validate(JobListParams, raw)
        if p.project_id is not None:
            jobs = worker.scheduler.list_jobs(p.project_id, status=p.status, limit=p.limit, include_events=False)
        else:
            with worker.db.read_connection() as conn:
                if p.status is not None:
                    rows = conn.execute(
                        "SELECT job_id FROM jobs WHERE status=? ORDER BY created_at DESC LIMIT ?",
                        (p.status, p.limit),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT job_id FROM jobs ORDER BY created_at DESC LIMIT ?",
                        (p.limit,),
                    ).fetchall()
                jobs = [worker.scheduler._get_job_in_conn(conn, r["job_id"], include_events=False) for r in rows]
        return {"jobs": jobs}, True

    if method == "job_get":
        p = _validate(JobIdParams, raw)
        job = worker.scheduler.get_job(p.job_id)
        if job["project_id"] != p.project_id:
            raise WorkerError(WorkerFailure.DENIED)
        return {"job": job}, True

    if method == "job_cancel":
        p = _validate(JobIdParams, raw)
        return {"job": worker.cancel_job(p.job_id, project_id=p.project_id)}, True

    if method == "artifact_list":
        p = _validate(ArtifactListParams, raw)
        with worker.db.read_connection() as conn:
            if p.project_id is not None:
                rows = conn.execute(
                    """
                    SELECT a.artifact_id, a.project_id, a.job_id, a.kind, a.relative_path,
                           a.sha256, a.size_bytes, a.created_at, j.result_json
                    FROM artifacts a LEFT JOIN jobs j ON j.job_id = a.job_id
                    WHERE a.project_id=? ORDER BY a.created_at DESC LIMIT ?
                    """,
                    (p.project_id, p.limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT a.artifact_id, a.project_id, a.job_id, a.kind, a.relative_path,
                           a.sha256, a.size_bytes, a.created_at, j.result_json
                    FROM artifacts a LEFT JOIN jobs j ON j.job_id = a.job_id
                    ORDER BY a.created_at DESC LIMIT ?
                    """,
                    (p.limit,),
                ).fetchall()
        items = []
        for r in rows:
            meta = json.loads(r["result_json"]) if r["result_json"] else {}
            items.append({
                "artifact_id": r["artifact_id"],
                "project_id": r["project_id"],
                "job_id": r["job_id"],
                "kind": r["kind"],
                "relative_path": r["relative_path"],
                "sha256": r["sha256"],
                "size_bytes": int(r["size_bytes"]),
                "created_at": r["created_at"],
                "encoder": meta.get("encoder"),
                "width": meta.get("width"),
                "height": meta.get("height"),
                "fps": meta.get("fps"),
                "total_duration_ms": meta.get("total_duration_ms"),
                "timeline_id": meta.get("timeline_id"),
                "timeline_revision": meta.get("timeline_revision"),
                "mode": meta.get("mode"),
            })
        return {"artifacts": items}, True

    if method == "artifact_preview_path":
        p = _validate(ArtifactIdParams, raw)
        return worker.media.resolve_artifact_path(p.project_id, p.artifact_id), True

    if method == "final_delivery_prepare":
        from .final_delivery import prepare_delivery

        p = _validate(ArtifactIdParams, raw)
        return _run_coro(worker, prepare_delivery(worker, p.project_id, p.artifact_id), timeout=60.0), True

    if method == "artifact_export_copy":
        p = _validate(ArtifactExportParams, raw)
        resolved = worker.media.resolve_artifact_path(p.project_id, p.artifact_id)
        src_path = Path(resolved["path"])
        dest = Path(p.dest_path)
        check_local(dest)
        if not dest.parent.exists():
            raise WorkerError(WorkerFailure.NOT_FOUND)
        safe_parent = unlinked_path(dest.parent)
        safe_dest = safe_parent / dest.name
        if os.path.lexists(safe_dest):
            raise WorkerError(WorkerFailure.DENIED)
        stage = safe_parent / f".{p.artifact_id}.{secrets.token_hex(8)}.part"
        staged_identity = None
        try:
            with locked_directory(safe_parent), locked_reader(src_path) as rfh, owned_file(stage, new=True) as wfh:
                staged_identity = identity(wfh)
                shutil.copyfileobj(rfh, wfh, length=1024 * 1024)
                wfh.flush()
                os.fsync(wfh.fileno())
                if fingerprint(wfh) != resolved["artifact"]["sha256"]:
                    raise WorkerError(WorkerFailure.DENIED)
                rename_new(wfh, safe_dest)
        except BaseException:
            if staged_identity is not None:
                try:
                    discard_owned(stage, staged_identity)
                except (OSError, WorkerError, pywintypes.error):
                    audit_event("artifact_export_cleanup_failed")
            raise
        audit_event("artifact_exported")
        return {"exported_path": str(safe_dest), "sha256": resolved["artifact"]["sha256"]}, True

    if method == "artifact_export_nle":
        from leafray_stack.pro_studio.nle_export import export_pro_nle_timeline

        p = _validate(ArtifactNleExportParams, raw)
        resolved = worker.media.resolve_artifact_path(p.project_id, p.artifact_id)
        art = resolved["artifact"]
        dest = Path(p.dest_path)
        check_local(dest)
        if not dest.parent.exists():
            raise WorkerError(WorkerFailure.NOT_FOUND)
        safe_parent = unlinked_path(dest.parent)
        safe_dest = safe_parent / dest.name
        if os.path.lexists(safe_dest):
            raise WorkerError(WorkerFailure.DENIED)

        comp_data: dict[str, Any] | None = None
        job_id = art.get("job_id")
        if job_id:
            try:
                job = worker.scheduler.get_job(job_id)
                res = job.get("result") or {}
                ceval = res.get("creative_evaluation") or {}
                rep_candidates = [
                    ceval.get("pro_studio_report_path"),
                    (ceval.get("preserved_versions") or {}).get("report_json"),
                ]
                for rep_str in rep_candidates:
                    if rep_str and Path(str(rep_str)).is_file():
                        rep_obj = json.loads(Path(str(rep_str)).read_text(encoding="utf-8"))
                        fp = rep_obj.get("final_production") or {}
                        for cpath_str in (fp.get("preserved_composition_json"), fp.get("composition_json")):
                            if cpath_str and Path(str(cpath_str)).is_file():
                                comp_data = json.loads(Path(str(cpath_str)).read_text(encoding="utf-8"))
                                break
                    if comp_data is not None:
                        break
            except Exception:
                comp_data = None

        if comp_data is None:
            comp_data = {
                "meta": {
                    "id": p.artifact_id,
                    "title": f"LeafRay_{p.artifact_id}",
                    "fps": 24.0,
                    "width": 1920,
                    "height": 1080,
                    "duration_s": max(1.0, float(art.get("size_bytes", 0) > 0)),
                },
                "timeline": {
                    "shots": [
                        {
                            "id": "shot_0",
                            "source_path": str(resolved["path"]),
                            "source_in_s": 0.0,
                            "source_out_s": 10.0,
                            "timeline_start_s": 0.0,
                            "timeline_end_s": 10.0,
                            "transition_in": "cut",
                        }
                    ]
                },
            }

        stage = safe_parent / f".{p.artifact_id}.{secrets.token_hex(8)}.{p.fmt}.part"
        nle_src = safe_parent / f".{p.artifact_id}.{secrets.token_hex(8)}.{p.fmt}.src"
        staged_identity = None
        try:
            export_pro_nle_timeline(comp_data, nle_src, fmt=p.fmt)
            data_bytes = nle_src.read_bytes()
            with locked_directory(safe_parent), owned_file(stage, new=True) as wfh:
                staged_identity = identity(wfh)
                wfh.write(data_bytes)
                wfh.flush()
                os.fsync(wfh.fileno())
                rename_new(wfh, safe_dest)
        except BaseException:
            if staged_identity is not None:
                try:
                    discard_owned(stage, staged_identity)
                except (OSError, WorkerError, pywintypes.error):
                    audit_event("nle_export_cleanup_failed")
            raise
        finally:
            try:
                if nle_src.is_file():
                    nle_src.unlink()
            except OSError:
                pass
        audit_event("artifact_nle_exported")
        return {"exported_path": str(safe_dest), "fmt": p.fmt}, True

    if method == "asset_vault_status":
        _validate(EmptyParams, raw)
        from leafray_stack.pro_studio.public_meme_fetcher import ensure_builtin_memes, scan_user_meme_vault
        from leafray_stack.pro_studio.sfx_library import get_vault_counts

        ensure_builtin_memes()
        scan_user_meme_vault()
        return {"vault": get_vault_counts()}, True

    if method == "public_memes_sync":
        p = _validate(PublicMemesSyncParams, raw)
        from leafray_stack.pro_studio.public_meme_fetcher import ensure_builtin_memes, scan_user_meme_vault, sync_public_memes
        from leafray_stack.pro_studio.sfx_library import get_vault_counts

        ensure_builtin_memes()
        scan_user_meme_vault()
        sync_res = sync_public_memes(max_download=p.max_download, include_gifs=p.include_gifs)
        return {"sync": sync_res, "vault": get_vault_counts()}, True

    if method == "bollywood_memes_sync":
        p = _validate(BollywoodMemesSyncParams, raw)
        from leafray_stack.pro_studio.public_meme_fetcher import sync_bollywood_meme_pack
        from leafray_stack.pro_studio.sfx_library import get_vault_counts

        sync_res = sync_bollywood_meme_pack(include_visuals=p.include_visuals, max_visuals=p.max_visuals)
        return {"sync": sync_res, "vault": get_vault_counts()}, True

    if method == "bollywood_sound_search":
        p = _validate(BollywoodSoundSearchParams, raw)
        from leafray_stack.pro_studio.public_meme_fetcher import search_myinstants_sounds

        results = search_myinstants_sounds(p.query, limit=p.limit)
        return {"query": p.query, "results": results}, True

    if method == "bollywood_sound_download":
        p = _validate(BollywoodSoundDownloadParams, raw)
        from leafray_stack.pro_studio.public_meme_fetcher import download_bollywood_sound_by_query
        from leafray_stack.pro_studio.sfx_library import get_vault_counts

        entry = download_bollywood_sound_by_query(p.query, mood_tag=p.mood_tag)
        return {"downloaded": entry is not None, "sound": entry, "vault": get_vault_counts()}, True

    if method == "desktop_shutdown":
        _validate(EmptyParams, raw)
        worker.stop()
        return {"stopping": True}, True

    raise WorkerError(WorkerFailure.INVALID_INPUT)


class DesktopOperatorServer:
    """Same-user, parent-PID-pinned Named Pipe server for LeafRay Desktop."""

    def __init__(
        self,
        worker: LeafRayWorker,
        pipe_name: str,
        *,
        session_auth_key: bytes,
        allowed_client_pid: int | None = None,
        timeout_ms: int = 15_000,
        max_workers: int = 6,
    ):
        if os.name != "nt" or not pipe_name.startswith(r"\\.\pipe\leafray_desktop_") or len(session_auth_key) != 32:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        self.worker = worker
        self.pipe_name = pipe_name
        self.session_auth_key = session_auth_key
        self.allowed_client_pid = allowed_client_pid
        self.timeout_ms = timeout_ms
        self.max_workers = max_workers
        self._stop_event = threading.Event()
        self._stop_win_event = win32event.CreateEvent(None, True, False, None)
        self._thread: threading.Thread | None = None
        self._pool: ThreadPoolExecutor | None = None
        self._sa = _current_user_security_attributes()
        self._first_pipe: Any = None

    def _create_instance(self, *, first: bool) -> Any:
        open_mode = win32pipe.PIPE_ACCESS_DUPLEX | win32file.FILE_FLAG_OVERLAPPED
        if first:
            open_mode |= FILE_FLAG_FIRST_PIPE_INSTANCE
        pipe_mode = win32pipe.PIPE_TYPE_MESSAGE | win32pipe.PIPE_READMODE_MESSAGE | win32pipe.PIPE_WAIT
        if hasattr(win32pipe, "PIPE_REJECT_REMOTE_CLIENTS"):
            pipe_mode |= win32pipe.PIPE_REJECT_REMOTE_CLIENTS
        return win32pipe.CreateNamedPipe(
            self.pipe_name,
            open_mode,
            pipe_mode,
            win32pipe.PIPE_UNLIMITED_INSTANCES,
            MAX_DESKTOP_IPC_BYTES,
            MAX_DESKTOP_IPC_BYTES,
            self.timeout_ms,
            self._sa,
        )

    def start(self) -> None:
        if self._thread is not None:
            return
        try:
            self._first_pipe = self._create_instance(first=True)
        except pywintypes.error:
            raise WorkerError(WorkerFailure.WORKER_BUSY) from None
        self._pool = ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="leafray-desktop-ipc")
        self._thread = threading.Thread(target=self._serve_loop, daemon=True)
        self._thread.start()
        audit_event("desktop_ipc_started")

    def stop(self) -> None:
        self._stop_event.set()
        if self._stop_win_event is not None:
            win32event.SetEvent(self._stop_win_event)
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None
        if self._pool is not None:
            self._pool.shutdown(wait=True, cancel_futures=False)
            self._pool = None
        if self._first_pipe is not None:
            try:
                win32file.CloseHandle(self._first_pipe)
            except pywintypes.error:
                pass
            self._first_pipe = None
        if self._stop_win_event is not None:
            try:
                win32api.CloseHandle(self._stop_win_event)
            except pywintypes.error:
                pass
            self._stop_win_event = None
        audit_event("desktop_ipc_stopped")

    def _handle_client(self, pipe: Any) -> None:
        authenticated = False
        try:
            _verify_pipe_client_process(pipe, allowed_client_pid=self.allowed_client_pid)
            for _ in range(2):
                try:
                    raw = _overlapped_read(pipe, MAX_DESKTOP_IPC_BYTES, self.timeout_ms)
                except (pywintypes.error, WorkerError):
                    break
                if not raw:
                    break
                try:
                    req = json.loads(raw.decode("utf-8"))
                    result, authenticated = _dispatch_desktop_request(
                        self.worker,
                        req,
                        session_auth_key=self.session_auth_key,
                        authenticated=authenticated,
                    )
                    resp = {"ok": True, "result": result}
                    method = req.get("method")
                except WorkerError as exc:
                    resp = {"ok": False, "code": exc.failure.name, "message": exc.failure.value}
                    method = None
                except Exception:
                    resp = {"ok": False, "code": WorkerFailure.INTERNAL.name, "message": WorkerFailure.INTERNAL.value}
                    method = None
                encoded = json.dumps(resp).encode("utf-8")
                if len(encoded) > MAX_DESKTOP_IPC_BYTES:
                    encoded = json.dumps(
                        {"ok": False, "code": WorkerFailure.RESOURCE_BLOCKED.name, "message": WorkerFailure.RESOURCE_BLOCKED.value}
                    ).encode("utf-8")
                _overlapped_write(pipe, encoded, self.timeout_ms)
                if method != "ipc_challenge":
                    break
        except (pywintypes.error, WorkerError):
            pass
        finally:
            try:
                win32file.CloseHandle(pipe)
            except pywintypes.error:
                pass

    def _serve_loop(self) -> None:
        next_pipe = self._first_pipe
        self._first_pipe = None
        try:
            while not self._stop_event.is_set():
                pipe = next_pipe if next_pipe is not None else self._create_instance(first=False)
                next_pipe = None
                connect_ev = win32event.CreateEvent(None, True, False, None)
                try:
                    ov = pywintypes.OVERLAPPED()
                    ov.hEvent = connect_ev
                    try:
                        rc = win32pipe.ConnectNamedPipe(pipe, ov)
                    except pywintypes.error as exc:
                        if exc.winerror == 535:
                            rc = 0
                        else:
                            raise
                    if rc == 997:
                        wait = win32event.WaitForMultipleObjects(
                            (self._stop_win_event, connect_ev), False, win32event.INFINITE
                        )
                        if wait == win32event.WAIT_OBJECT_0:
                            _cancel_io_ex(int(pipe), None)
                            win32event.WaitForSingleObject(connect_ev, 50)
                            win32file.CloseHandle(pipe)
                            break
                    if self._stop_event.is_set():
                        win32file.CloseHandle(pipe)
                        break
                    try:
                        next_pipe = self._create_instance(first=False)
                    except pywintypes.error:
                        next_pipe = None
                    assert self._pool is not None
                    self._pool.submit(self._handle_client, pipe)
                except pywintypes.error:
                    try:
                        win32file.CloseHandle(pipe)
                    except pywintypes.error:
                        pass
                finally:
                    win32api.CloseHandle(connect_ev)
        finally:
            if next_pipe is not None:
                try:
                    win32file.CloseHandle(next_pipe)
                except pywintypes.error:
                    pass


class DesktopPipeClient:
    """Authenticated Named Pipe client for LeafRay Desktop UI."""

    def __init__(
        self,
        pipe_name: str,
        *,
        expected_server_pid: int,
        expected_server_image: str | None = None,
        session_auth_key: bytes,
        timeout_ms: int = DEFAULT_IPC_TIMEOUT_MS * 6,
    ):
        if os.name != "nt" or not pipe_name.startswith(r"\\.\pipe\leafray_desktop_") or len(session_auth_key) != 32:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        self.pipe_name = pipe_name
        self.expected_server_pid = expected_server_pid
        self.expected_server_image = expected_server_image
        self.session_auth_key = session_auth_key
        self.timeout_ms = timeout_ms

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = json.dumps({"method": method, "params": params or {}}).encode("utf-8")
        if len(payload) > MAX_DESKTOP_IPC_BYTES:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        connect_deadline = time.monotonic() + min(self.timeout_ms, 4000) / 1000.0
        not_found_deadline = time.monotonic() + 0.3
        handle = None
        while True:
            try:
                handle = win32file.CreateFile(
                    self.pipe_name,
                    win32file.GENERIC_READ | win32file.GENERIC_WRITE,
                    0,
                    None,
                    win32file.OPEN_EXISTING,
                    win32file.FILE_FLAG_OVERLAPPED,
                    None,
                )
                break
            except pywintypes.error as exc:
                now = time.monotonic()
                if exc.winerror == 231 and now < connect_deadline:
                    try:
                        win32pipe.WaitNamedPipe(self.pipe_name, 150)
                    except pywintypes.error:
                        time.sleep(0.01)
                    continue
                if exc.winerror == 2 and now < not_found_deadline:
                    time.sleep(0.02)
                    continue
                raise WorkerError(WorkerFailure.DATABASE_ERROR) from None

        try:
            win32pipe.SetNamedPipeHandleState(handle, win32pipe.PIPE_READMODE_MESSAGE, None, None)
            server_pid = _verify_pipe_server_process(
                handle,
                expected_pid=self.expected_server_pid,
                expected_image=self.expected_server_image,
            )
            nonce = secrets.token_urlsafe(18)
            c_req = json.dumps({"method": "ipc_challenge", "params": {"nonce": nonce}}).encode("utf-8")
            _overlapped_write(handle, c_req, self.timeout_ms)
            c_raw = _overlapped_read(handle, MAX_DESKTOP_IPC_BYTES, self.timeout_ms)
            c_resp = json.loads(c_raw.decode("utf-8"))
            if not c_resp.get("ok"):
                raise WorkerError(WorkerFailure.UNAUTHORIZED)
            c_res = c_resp["result"]
            expected_msg = f"{nonce}|{server_pid}|{c_res.get('worker_id', '')}".encode("utf-8")
            expected_proof = hmac.new(self.session_auth_key, expected_msg, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(str(c_res.get("proof", "")), expected_proof):
                raise WorkerError(WorkerFailure.UNAUTHORIZED)

            _overlapped_write(handle, payload, self.timeout_ms)
            raw = _overlapped_read(handle, MAX_DESKTOP_IPC_BYTES, self.timeout_ms)
        except pywintypes.error:
            raise WorkerError(WorkerFailure.DATABASE_ERROR) from None
        finally:
            win32file.CloseHandle(handle)

        resp = json.loads(raw.decode("utf-8"))
        if not resp.get("ok"):
            code = resp.get("code", "INTERNAL")
            failure = WorkerFailure.__members__.get(code, WorkerFailure.INTERNAL)
            raise WorkerError(failure)
        return resp["result"]
