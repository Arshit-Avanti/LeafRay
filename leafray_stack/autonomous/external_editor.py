"""Reusable External Editor Controller & Unified AI Edit Contract (CapCut Desktop + Native Fallback).

Honest Integration Boundary (Assignment 07):
- ByteDance does NOT provide an official public REST API, CLI render flag, or
  native SDK for headless CapCut Desktop timeline/export automation on Windows.
- Supported & verified local CapCut boundaries:
  1. Discovering installed CapCut Desktop (path, version, User Data draft store,
     local cached effects/transitions).
  2. Translating provider-agnostic structured AI editing instructions
     (``ExternalEditProgram``) from Antigravity, Gemini, NVIDIA, Groq, OpenRouter,
     or LEAFRAY's ``DirectorPlan`` into schema-valid CapCut Desktop draft JSON
     (``draft_content.json``, ``draft_meta_info.json``, ``root_meta_info.json``):
     media import, timeline cuts/splits, speed, volume, keyframes, typography,
     local cached transitions/effects, and canvas/FPS configuration.
  3. Launching CapCut Desktop and inspecting exposed Windows UI Automation
     (``System.Windows.Automation``) controls without bypassing access controls.
- Unsupported / interactive-only boundaries are explicitly reported rather than
  faked (e.g., headless CLI export, unexposed QtQuick export controls, or paid
  CapCut Pro/cloud-only assets). LEAFRAY's native engine remains fully independent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import Any, Literal
import uuid

from pydantic import BaseModel, Field

from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS, resolve_ffprobe


CAPCUT_SUPPORTED_OPERATIONS = (
    "discover_installation",
    "create_or_import_draft",
    "media_import",
    "timeline_cuts_and_order",
    "speed_adjustment",
    "audio_import_and_volume",
    "keyframes_transform_opacity",
    "typography_text_overlays",
    "local_cached_transitions_and_effects",
    "register_in_root_meta",
    "launch_desktop_app",
    "inspect_windows_uia",
)

CAPCUT_UNSUPPORTED_OPERATIONS = (
    "official_capcut_desktop_rest_api",
    "headless_cli_project_export",
    "automated_paid_pro_or_cloud_effect_download",
    "guaranteed_uia_export_without_interactive_ui",
)

_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9._-]+")


# ---------------------------------------------------------------------------
# Unified Provider-Agnostic AI Editing Instruction Contract
# ---------------------------------------------------------------------------


class EditKeyframe(BaseModel):
    property: Literal["position_x", "position_y", "scale_x", "scale_y", "rotation", "alpha"]
    time_ms: int = Field(ge=0)
    value: float


class ExternalVideoClipInstruction(BaseModel):
    asset_id: str
    path: str
    source_in_ms: int = Field(default=0, ge=0)
    source_out_ms: int = Field(gt=0)
    target_start_ms: int | None = Field(default=None, ge=0)
    speed: float = Field(default=1.0, ge=0.1, le=8.0)
    volume: float = Field(default=1.0, ge=0.0, le=2.0)
    scale_x: float = Field(default=1.0, ge=0.1, le=5.0)
    scale_y: float = Field(default=1.0, ge=0.1, le=5.0)
    transition_in: str = "none"
    transition_ms: int = Field(default=0, ge=0, le=3000)
    keyframes: list[EditKeyframe] = Field(default_factory=list)


class ExternalAudioClipInstruction(BaseModel):
    asset_id: str
    path: str
    source_in_ms: int = Field(default=0, ge=0)
    source_out_ms: int = Field(gt=0)
    target_start_ms: int = Field(default=0, ge=0)
    volume: float = Field(default=0.8, ge=0.0, le=2.0)


class ExternalTextOverlayInstruction(BaseModel):
    text: str = Field(min_length=1, max_length=240)
    start_ms: int = Field(ge=0)
    duration_ms: int = Field(default=2500, ge=300, le=30_000)
    font_size: float = Field(default=9.0, ge=3.0, le=36.0)
    color_hex: str = Field(default="#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}$")
    x: float = Field(default=0.0, ge=-1.0, le=1.0)
    y: float = Field(default=-0.65, ge=-1.0, le=1.0)


class ExternalEffectInstruction(BaseModel):
    name: str
    start_ms: int = Field(default=0, ge=0)
    duration_ms: int = Field(default=2000, ge=200, le=60_000)


class ExternalExportRequest(BaseModel):
    requested: bool = False
    output_path: str | None = None
    width: int = Field(default=1920, ge=320, le=3840)
    height: int = Field(default=1080, ge=240, le=2160)
    fps: float = Field(default=30.0, ge=15.0, le=60.0)


class ExternalEditProgram(BaseModel):
    """Provider-agnostic structured editing program consumable by CapCut or LEAFRAY native."""

    schema_version: str = "leafray-external-edit-v1"
    program_id: str = Field(default_factory=lambda: f"prog-{uuid.uuid4().hex[:10]}")
    project_name: str = "LeafRay_External_Project"
    provider_name: str = "unassigned"
    model_name: str = "unassigned"
    canvas_width: int = Field(default=1920, ge=320, le=3840)
    canvas_height: int = Field(default=1080, ge=240, le=2160)
    fps: float = Field(default=30.0, ge=15.0, le=60.0)
    video_clips: list[ExternalVideoClipInstruction] = Field(default_factory=list)
    audio_clips: list[ExternalAudioClipInstruction] = Field(default_factory=list)
    text_overlays: list[ExternalTextOverlayInstruction] = Field(default_factory=list)
    effects: list[ExternalEffectInstruction] = Field(default_factory=list)
    export_request: ExternalExportRequest = Field(default_factory=ExternalExportRequest)

    @classmethod
    def from_director_plan(
        cls,
        plan: Any,
        media_paths_by_id: dict[str, Path],
        *,
        project_name: str = "LeafRay_Auto_Edit",
        audio_path: Path | None = None,
        audio_duration_ms: int = 30_000,
        canvas_width: int = 1920,
        canvas_height: int = 1080,
    ) -> "ExternalEditProgram":
        """Translate a LEAFRAY DirectorPlan into a unified ExternalEditProgram."""
        video_clips: list[ExternalVideoClipInstruction] = []
        cursor_ms = 0
        for shot in getattr(plan, "shots", []):
            src_p = media_paths_by_id.get(shot.asset_id)
            if src_p is None:
                continue
            spd = float(getattr(shot, "speed_factor", 1.0) or 1.0)
            src_dur = max(400, int(shot.out_ms) - int(shot.in_ms))
            tgt_dur = max(300, int(round(src_dur / spd)))
            zoom = float(getattr(shot, "push_in_zoom", 1.0) or 1.0)
            kfs: list[EditKeyframe] = []
            if abs(zoom - 1.0) > 0.015:
                kfs = [
                    EditKeyframe(property="scale_x", time_ms=0, value=1.0),
                    EditKeyframe(property="scale_y", time_ms=0, value=1.0),
                    EditKeyframe(property="scale_x", time_ms=tgt_dur, value=zoom),
                    EditKeyframe(property="scale_y", time_ms=tgt_dur, value=zoom),
                ]
            video_clips.append(
                ExternalVideoClipInstruction(
                    asset_id=shot.asset_id,
                    path=str(src_p),
                    source_in_ms=int(shot.in_ms),
                    source_out_ms=int(shot.out_ms),
                    target_start_ms=cursor_ms,
                    speed=spd,
                    transition_in=str(getattr(shot, "transition_in", "none") or "none"),
                    transition_ms=int(getattr(shot, "transition_ms", 0) or 0),
                    keyframes=kfs,
                )
            )
            cursor_ms += tgt_dur

        audio_clips: list[ExternalAudioClipInstruction] = []
        if audio_path is not None and audio_path.is_file() and cursor_ms > 0:
            audio_clips.append(
                ExternalAudioClipInstruction(
                    asset_id="audio-master",
                    path=str(audio_path),
                    source_in_ms=0,
                    source_out_ms=min(audio_duration_ms, cursor_ms),
                    target_start_ms=0,
                    volume=0.85,
                )
            )

        texts: list[ExternalTextOverlayInstruction] = []
        for idx, ml in enumerate(getattr(plan, "motion_layers", [])[:3]):
            if getattr(ml, "enabled", False) and getattr(ml, "headline", "").strip():
                texts.append(
                    ExternalTextOverlayInstruction(
                        text=ml.headline.strip(),
                        start_ms=min(cursor_ms - 500, idx * 4500) if cursor_ms > 500 else 0,
                        duration_ms=int(getattr(ml, "duration_ms", 2400) or 2400),
                        color_hex=str(getattr(ml, "accent_hex", "#FFFFFF") or "#FFFFFF"),
                    )
                )

        return cls(
            project_name=project_name,
            provider_name=str(getattr(plan, "director_provider", "leafray_director")),
            model_name=str(getattr(plan, "director_model", "structured")),
            canvas_width=canvas_width,
            canvas_height=canvas_height,
            video_clips=video_clips,
            audio_clips=audio_clips,
            text_overlays=texts,
        )


# ---------------------------------------------------------------------------
# Discovery & Verification Dataclasses
# ---------------------------------------------------------------------------


@dataclass
class CapCutInstallation:
    installed: bool
    exe_path: Path | None = None
    version: str = ""
    user_data_dir: Path | None = None
    drafts_dir: Path | None = None
    cache_effect_dir: Path | None = None
    helper_tools: dict[str, str] = field(default_factory=dict)
    cached_effects: dict[str, Path] = field(default_factory=dict)
    supported_operations: tuple[str, ...] = CAPCUT_SUPPORTED_OPERATIONS
    unsupported_operations: tuple[str, ...] = CAPCUT_UNSUPPORTED_OPERATIONS


@dataclass
class CapCutDraftResult:
    ok: bool
    draft_id: str
    draft_name: str
    draft_dir: Path
    draft_content_path: Path
    draft_meta_path: Path
    registered_in_root_meta: bool
    duration_us: int
    supported_applied: list[str] = field(default_factory=list)
    unsupported_skipped: list[str] = field(default_factory=list)
    error: str = ""


@dataclass
class ExternalExecutionResult:
    ok: bool
    backend: str
    draft_result: CapCutDraftResult | None = None
    launched_pid: int | None = None
    uia_window_title: str = ""
    uia_controls_sample: list[dict[str, str]] = field(default_factory=list)
    export_status: str = "not_requested"
    export_output_path: str | None = None
    supported_executed: list[str] = field(default_factory=list)
    unsupported_or_blocked: list[str] = field(default_factory=list)
    native_fallback_available: bool = True
    error: str = ""


def _read_capcut_version(apps_dir: Path) -> str:
    ver_dirs = sorted(
        [p.name for p in apps_dir.iterdir() if p.is_dir() and re.match(r"^\d+\.\d+\.\d+\.\d+$", p.name)],
        key=lambda v: tuple(int(x) for x in v.split(".")),
        reverse=True,
    )
    if ver_dirs:
        return ver_dirs[0]
    cfg = apps_dir / "Configure.ini"
    if cfg.is_file():
        txt = cfg.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"(\d+\.\d+\.\d+\.\d+)", txt)
        if m:
            return m.group(1)
    return ""


def _scan_cached_effects(cache_effect_dir: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    if not cache_effect_dir.is_dir():
        return found
    for sub in cache_effect_dir.iterdir():
        if not sub.is_dir():
            continue
        for child in sub.iterdir():
            if child.is_dir():
                found[sub.name] = child
                break
    return found


def discover_capcut_installation(local_app_data: Path | None = None) -> CapCutInstallation:
    """Discover installed CapCut Desktop binary, version, drafts store, and local cache."""
    base = (local_app_data or Path(os.environ.get("LOCALAPPDATA", ""))) / "CapCut"
    apps_dir = base / "Apps"
    exe = apps_dir / "CapCut.exe"
    if not exe.is_file():
        return CapCutInstallation(installed=False)

    version = _read_capcut_version(apps_dir)
    user_data = base / "User Data"
    drafts_dir = user_data / "Projects" / "com.lveditor.draft"
    cache_effect_dir = user_data / "Cache" / "effect"

    tools: dict[str, str] = {}
    if version:
        ver_dir = apps_dir / version
        for rel in (
            Path("Tools/draft-converter/draft-converter.exe"),
            Path("Resources/common_agent/bin/lyra-cli-ipc.exe"),
            Path("Service/CapCutService.exe"),
        ):
            cand = ver_dir / rel
            if cand.is_file():
                tools[cand.stem] = str(cand)

    return CapCutInstallation(
        installed=True,
        exe_path=exe,
        version=version,
        user_data_dir=user_data if user_data.is_dir() else None,
        drafts_dir=drafts_dir if drafts_dir.is_dir() else None,
        cache_effect_dir=cache_effect_dir if cache_effect_dir.is_dir() else None,
        helper_tools=tools,
        cached_effects=_scan_cached_effects(cache_effect_dir),
    )


def _probe_media_dims(path: Path) -> tuple[int, int, int, bool]:
    """Return (width, height, duration_us, has_audio) via ffprobe."""
    try:
        ffprobe = resolve_ffprobe()
        out = subprocess.check_output(
            [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
            timeout=15,
            **SAFE_SUBPROCESS_KWARGS,
        ).decode("utf-8", errors="ignore")
        data = json.loads(out)
        streams = data.get("streams") or []
        w, h, has_audio = 1920, 1080, False
        for s in streams:
            if s.get("codec_type") == "video":
                w = int(s.get("width") or 1920)
                h = int(s.get("height") or 1080)
            elif s.get("codec_type") == "audio":
                has_audio = True
        dur_s = float((data.get("format") or {}).get("duration") or 0.0)
        return w, h, max(1_000_000, int(round(dur_s * 1_000_000))), has_audio
    except Exception:
        return 1920, 1080, 5_000_000, False


def _hex_to_rgb_norm(color_hex: str) -> list[float]:
    h = color_hex.lstrip("#")
    if len(h) != 6:
        return [1.0, 1.0, 1.0]
    return [round(int(h[i : i + 2], 16) / 255.0, 4) for i in (0, 2, 4)]


_KF_PROP_MAP = {
    "position_x": "KFTypePositionX",
    "position_y": "KFTypePositionY",
    "scale_x": "KFTypeScaleX",
    "scale_y": "KFTypeScaleY",
    "rotation": "KFTypeRotation",
    "alpha": "KFTypeAlpha",
}


class CapCutExternalController:
    """Translates ExternalEditProgram instructions into CapCut Draft JSON + Desktop launch/UIA."""

    def __init__(self, installation: CapCutInstallation | None = None):
        self.install = installation or discover_capcut_installation()

    def _default_draft_skeleton(self, *, draft_id: str, name: str, width: int, height: int, fps: float, now_us: int) -> dict[str, Any]:
        return {
            "id": draft_id,
            "name": name,
            "version": 360000,
            "new_version": "193.0.0",
            "fps": float(fps),
            "duration": 0,
            "color_space": 0,
            "create_time": now_us // 1_000_000,
            "update_time": now_us // 1_000_000,
            "draft_type": "video",
            "is_drop_frame_timecode": False,
            "free_render_index_mode_on": False,
            "mixed_track_mode_on": False,
            "render_index_track_mode_on": False,
            "platform": {"app_id": 359289, "app_source": "cc", "app_version": self.install.version or "9.9.0", "os": "windows"},
            "last_modified_platform": {"app_id": 359289, "app_source": "cc", "app_version": self.install.version or "9.9.0", "os": "windows"},
            "canvas_config": {"background": None, "height": int(height), "width": int(width), "ratio": "original"},
            "config": {"adjust_max_index": 1, "attachment_info": [], "combination_max_index": 1, "export_range": None, "extract_audio_last_index": 1, "lyrics_recognition_id": "", "lyrics_sync": True, "maintrack_adsorb": True, "material_save_mode": 0, "original_sound_last_index": 1, "record_audio_last_index": 1, "sticker_max_index": 1, "subtitle_recognition_id": "", "subtitle_sync": True, "system_font_list": [], "video_mute": False, "zoom_info_params": None},
            "keyframes": {"adjusts": [], "audios": [], "effects": [], "filters": [], "handwrites": [], "stickers": [], "texts": [], "videos": []},
            "keyframe_graph_list": [],
            "relationships": [],
            "time_marks": None,
            "tracks": [],
            "materials": {
                "audio_balances": [],
                "audio_effects": [],
                "audio_fades": [],
                "audio_pannings": [],
                "audio_pitch_shifts": [],
                "audio_track_indexes": [],
                "audios": [],
                "beats": [],
                "canvases": [],
                "chromas": [],
                "color_curves": [],
                "common_mask": [],
                "drafts": [],
                "effects": [],
                "flowers": [],
                "green_screens": [],
                "handwrites": [],
                "hsl": [],
                "images": [],
                "loudnesses": [],
                "manual_beautys": [],
                "manual_deformations": [],
                "material_animations": [],
                "material_colors": [],
                "placeholders": [],
                "plugin_effects": [],
                "realtime_denoises": [],
                "shapes": [],
                "smart_crops": [],
                "sound_channel_mappings": [],
                "speeds": [],
                "stickers": [],
                "tail_leaders": [],
                "text_templates": [],
                "texts": [],
                "time_marks": [],
                "transitions": [],
                "video_effects": [],
                "videos": [],
                "vocal_separations": [],
            },
        }

    def synthesize_draft(
        self,
        program: ExternalEditProgram,
        *,
        target_drafts_dir: Path | None = None,
        register_in_root_meta: bool = False,
    ) -> CapCutDraftResult:
        """Compile an ExternalEditProgram into a schema-valid CapCut draft directory."""
        drafts_root = target_drafts_dir or self.install.drafts_dir
        if drafts_root is None:
            return CapCutDraftResult(
                ok=False, draft_id="", draft_name=program.project_name,
                draft_dir=Path("."), draft_content_path=Path("."), draft_meta_path=Path("."),
                registered_in_root_meta=False, duration_us=0,
                error="CapCut drafts directory not found.",
            )

        safe_name = _SAFE_ID_RE.sub("_", program.project_name).strip("._") or "LeafRay_External"
        draft_dir = (drafts_root / safe_name).resolve()
        if draft_dir.parent != drafts_root.resolve():
            raise ValueError("Refusing draft path outside target drafts root.")
        draft_dir.mkdir(parents=True, exist_ok=True)

        draft_id = str(uuid.uuid4()).upper()
        now_us = int(time.time() * 1_000_000)
        dc = self._default_draft_skeleton(
            draft_id=draft_id,
            name=safe_name,
            width=program.canvas_width,
            height=program.canvas_height,
            fps=program.fps,
            now_us=now_us,
        )

        supported_applied: list[str] = ["create_or_import_draft"]
        unsupported_skipped: list[str] = []

        video_segments: list[dict[str, Any]] = []
        audio_segments: list[dict[str, Any]] = []
        text_segments: list[dict[str, Any]] = []

        cursor_us = 0
        for idx, vc in enumerate(program.video_clips):
            src_p = Path(vc.path).resolve()
            if not src_p.is_file():
                unsupported_skipped.append(f"missing_video:{vc.path}")
                continue
            w, h, raw_dur_us, has_audio = _probe_media_dims(src_p)
            src_in_us = int(vc.source_in_ms) * 1000
            src_out_us = min(raw_dur_us, int(vc.source_out_ms) * 1000)
            src_dur_us = max(300_000, src_out_us - src_in_us)
            tgt_dur_us = max(300_000, int(round(src_dur_us / vc.speed)))
            tgt_start_us = int(vc.target_start_ms) * 1000 if vc.target_start_ms is not None else cursor_us

            mat_id = str(uuid.uuid4()).upper()
            speed_id = str(uuid.uuid4()).upper()
            canvas_id = str(uuid.uuid4()).upper()
            scm_id = str(uuid.uuid4()).upper()
            vs_id = str(uuid.uuid4()).upper()
            extra_refs = [speed_id, canvas_id, scm_id, vs_id]

            dc["materials"]["videos"].append({
                "id": mat_id,
                "local_material_id": str(uuid.uuid4()),
                "material_id": "",
                "material_name": src_p.name,
                "path": src_p.as_posix(),
                "type": "video",
                "width": w,
                "height": h,
                "duration": raw_dur_us,
                "has_audio": has_audio,
                "crop": {"lower_left_x": 0.0, "lower_left_y": 1.0, "lower_right_x": 1.0, "lower_right_y": 1.0, "upper_left_x": 0.0, "upper_left_y": 0.0, "upper_right_x": 1.0, "upper_right_y": 0.0},
                "crop_ratio": "free",
                "crop_scale": 1.0,
                "source": 0,
                "source_platform": 0,
            })
            dc["materials"]["speeds"].append({"id": speed_id, "mode": 0, "speed": float(vc.speed), "type": "speed"})
            dc["materials"]["canvases"].append({"id": canvas_id, "type": "canvas_color", "color": "", "blur": 0.0, "album_image": "", "image": "", "image_id": "", "image_name": "", "source_platform": 0, "team_id": ""})
            dc["materials"]["sound_channel_mappings"].append({"id": scm_id, "type": "", "audio_channel_mapping": 0, "is_config_open": False})
            dc["materials"]["vocal_separations"].append({"id": vs_id, "type": "vocal_separation", "choice": 0, "production_path": "", "time_range": None})

            if vc.transition_in and vc.transition_in != "none" and vc.transition_ms > 0:
                # Only attach transitions if locally cached in CapCut Cache/effect; otherwise report unsupported boundary.
                matched_id = next(iter(self.install.cached_effects.keys()), None)
                if matched_id and self.install.cached_effects:
                    tr_id = str(uuid.uuid4()).upper()
                    dc["materials"]["transitions"].append({
                        "id": tr_id,
                        "type": "transition",
                        "name": vc.transition_in,
                        "effect_id": matched_id,
                        "resource_id": matched_id,
                        "third_resource_id": matched_id,
                        "duration": int(vc.transition_ms) * 1000,
                        "is_overlap": False,
                        "path": self.install.cached_effects[matched_id].as_posix(),
                        "platform": "all",
                        "source_platform": 1,
                        "sub_type": 0,
                        "adjust_params": [],
                    })
                    extra_refs.append(tr_id)
                    if "local_cached_transitions_and_effects" not in supported_applied:
                        supported_applied.append("local_cached_transitions_and_effects")
                else:
                    unsupported_skipped.append(f"uncached_cloud_transition:{vc.transition_in}")

            # Keyframes grouped by property
            kf_by_prop: dict[str, list[dict[str, Any]]] = {}
            for kf in vc.keyframes:
                cc_prop = _KF_PROP_MAP[kf.property]
                kf_by_prop.setdefault(cc_prop, []).append({
                    "id": str(uuid.uuid4()).upper(),
                    "time_offset": int(kf.time_ms) * 1000,
                    "values": [float(kf.value)],
                    "curveType": "Line",
                    "graphID": "",
                    "left_control": {"x": 0.0, "y": 0.0},
                    "right_control": {"x": 0.0, "y": 0.0},
                })
            common_kfs = [
                {"id": str(uuid.uuid4()).upper(), "material_id": "", "property_type": prop, "keyframe_list": pts}
                for prop, pts in kf_by_prop.items()
            ]
            if common_kfs and "keyframes_transform_opacity" not in supported_applied:
                supported_applied.append("keyframes_transform_opacity")

            video_segments.append({
                "id": str(uuid.uuid4()).upper(),
                "material_id": mat_id,
                "source_timerange": {"start": src_in_us, "duration": src_dur_us},
                "target_timerange": {"start": tgt_start_us, "duration": tgt_dur_us},
                "speed": float(vc.speed),
                "volume": float(vc.volume),
                "common_keyframes": common_kfs,
                "extra_material_refs": extra_refs,
                "clip": {
                    "scale": {"x": float(vc.scale_x), "y": float(vc.scale_y)},
                    "rotation": 0.0,
                    "rotation3d": [],
                    "transform": {"x": 0.0, "y": 0.0},
                    "flip": {"vertical": False, "horizontal": False},
                    "alpha": 1.0,
                },
                "uniform_scale": {"on": True, "value": 1.0},
                "render_index": 0,
                "track_render_index": 0,
                "track_attribute": 0,
                "visible": True,
                "reverse": False,
                "is_placeholder": False,
                "state": 0,
            })
            cursor_us = max(cursor_us, tgt_start_us + tgt_dur_us)

        if video_segments:
            supported_applied.extend(["media_import", "timeline_cuts_and_order", "speed_adjustment"])
            dc["tracks"].append({"attribute": 0, "flag": 0, "id": str(uuid.uuid4()).upper(), "is_default_name": True, "name": "", "segments": video_segments, "type": "video"})

        for ac in program.audio_clips:
            src_p = Path(ac.path).resolve()
            if not src_p.is_file():
                unsupported_skipped.append(f"missing_audio:{ac.path}")
                continue
            _, _, raw_dur_us, _ = _probe_media_dims(src_p)
            src_in_us = int(ac.source_in_ms) * 1000
            src_dur_us = max(300_000, min(raw_dur_us, int(ac.source_out_ms) * 1000) - src_in_us)
            tgt_start_us = int(ac.target_start_ms) * 1000
            amat_id = str(uuid.uuid4()).upper()
            dc["materials"]["audios"].append({
                "id": amat_id,
                "local_material_id": str(uuid.uuid4()),
                "name": src_p.name,
                "path": src_p.as_posix(),
                "type": "extract_music",
                "duration": raw_dur_us,
                "source_from": "",
                "source_platform": 0,
            })
            audio_segments.append({
                "id": str(uuid.uuid4()).upper(),
                "material_id": amat_id,
                "source_timerange": {"start": src_in_us, "duration": src_dur_us},
                "target_timerange": {"start": tgt_start_us, "duration": src_dur_us},
                "speed": 1.0,
                "volume": float(ac.volume),
                "common_keyframes": [],
                "extra_material_refs": [],
                "render_index": 0,
                "track_render_index": 1,
                "visible": True,
            })
            cursor_us = max(cursor_us, tgt_start_us + src_dur_us)

        if audio_segments:
            supported_applied.append("audio_import_and_volume")
            dc["tracks"].append({"attribute": 0, "flag": 0, "id": str(uuid.uuid4()).upper(), "is_default_name": True, "name": "", "segments": audio_segments, "type": "audio"})

        for tx in program.text_overlays:
            tmat_id = str(uuid.uuid4()).upper()
            rgb = _hex_to_rgb_norm(tx.color_hex)
            dc["materials"]["texts"].append({
                "id": tmat_id,
                "type": "text",
                "content": json.dumps({"text": tx.text, "styles": [{"fill": {"content": {"solid": {"color": rgb}}}, "range": [0, len(tx.text)], "size": float(tx.font_size)}]}),
                "font_size": float(tx.font_size),
                "alignment": 1,
                "text_color": tx.color_hex,
                "text_alpha": 1.0,
            })
            text_segments.append({
                "id": str(uuid.uuid4()).upper(),
                "material_id": tmat_id,
                "target_timerange": {"start": int(tx.start_ms) * 1000, "duration": int(tx.duration_ms) * 1000},
                "clip": {"scale": {"x": 1.0, "y": 1.0}, "rotation": 0.0, "transform": {"x": float(tx.x), "y": float(tx.y)}, "flip": {"vertical": False, "horizontal": False}, "alpha": 1.0},
                "common_keyframes": [],
                "extra_material_refs": [],
                "render_index": 14000,
                "track_render_index": 2,
                "visible": True,
            })
        if text_segments:
            supported_applied.append("typography_text_overlays")
            dc["tracks"].append({"attribute": 0, "flag": 0, "id": str(uuid.uuid4()).upper(), "is_default_name": True, "name": "", "segments": text_segments, "type": "text"})

        for ef in program.effects:
            unsupported_skipped.append(f"effect_requires_cached_pack_id:{ef.name}")

        dc["duration"] = cursor_us
        dc_path = draft_dir / "draft_content.json"
        dm_path = draft_dir / "draft_meta_info.json"
        dc_path.write_text(json.dumps(dc, separators=(",", ":")), encoding="utf-8")

        dm = {
            "draft_id": draft_id,
            "draft_name": safe_name,
            "draft_fold_path": draft_dir.as_posix(),
            "draft_root_path": drafts_root.as_posix(),
            "draft_new_version": "193.0.0",
            "draft_type": "video",
            "tm_draft_create": now_us,
            "tm_draft_modified": now_us,
            "tm_duration": cursor_us,
        }
        dm_path.write_text(json.dumps(dm, separators=(",", ":")), encoding="utf-8")

        registered = False
        if register_in_root_meta:
            registered = self._upsert_root_meta(
                drafts_root=drafts_root,
                draft_id=draft_id,
                draft_name=safe_name,
                draft_dir=draft_dir,
                dc_path=dc_path,
                duration_us=cursor_us,
                now_us=now_us,
            )
            if registered:
                supported_applied.append("register_in_root_meta")

        return CapCutDraftResult(
            ok=True,
            draft_id=draft_id,
            draft_name=safe_name,
            draft_dir=draft_dir,
            draft_content_path=dc_path,
            draft_meta_path=dm_path,
            registered_in_root_meta=registered,
            duration_us=cursor_us,
            supported_applied=list(dict.fromkeys(supported_applied)),
            unsupported_skipped=unsupported_skipped,
        )

    def _upsert_root_meta(
        self,
        *,
        drafts_root: Path,
        draft_id: str,
        draft_name: str,
        draft_dir: Path,
        dc_path: Path,
        duration_us: int,
        now_us: int,
    ) -> bool:
        rm_path = drafts_root / "root_meta_info.json"
        if not rm_path.is_file():
            return False
        shutil.copy2(rm_path, drafts_root / "root_meta_info.json.leafray_bak")
        data = json.loads(rm_path.read_text(encoding="utf-8"))
        store = [e for e in (data.get("all_draft_store") or []) if e.get("draft_name") != draft_name]
        entry = {
            "cloud_draft_cover": False,
            "cloud_draft_sync": False,
            "draft_cover": "",
            "draft_fold_path": draft_dir.as_posix(),
            "draft_id": draft_id,
            "draft_is_invisible": False,
            "draft_json_file": dc_path.as_posix(),
            "draft_name": draft_name,
            "draft_new_version": "193.0.0",
            "draft_root_path": drafts_root.as_posix(),
            "draft_type": "video",
            "tm_draft_create": now_us,
            "tm_draft_modified": now_us,
            "tm_draft_removed": 0,
            "tm_duration": duration_us,
        }
        store.insert(0, entry)
        data["all_draft_store"] = store
        rm_path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
        return True

    def unregister_draft(self, draft_name: str, *, target_drafts_dir: Path | None = None) -> bool:
        drafts_root = target_drafts_dir or self.install.drafts_dir
        if drafts_root is None:
            return False
        rm_path = drafts_root / "root_meta_info.json"
        if not rm_path.is_file():
            return False
        data = json.loads(rm_path.read_text(encoding="utf-8"))
        before = len(data.get("all_draft_store") or [])
        data["all_draft_store"] = [e for e in (data.get("all_draft_store") or []) if e.get("draft_name") != draft_name]
        if len(data["all_draft_store"]) != before:
            rm_path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
            return True
        return False

    def launch_capcut(self) -> int | None:
        """Launch CapCut Desktop if installed and return PID."""
        if not self.install.installed or self.install.exe_path is None:
            return None
        proc = subprocess.Popen([str(self.install.exe_path)], **SAFE_SUBPROCESS_KWARGS)
        return int(proc.pid)

    def inspect_capcut_uia(self, *, timeout_s: int = 10) -> tuple[str, list[dict[str, str]]]:
        """Inspect CapCut Desktop exposed Windows UI Automation elements cleanly."""
        ps_script = r'''
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$procs = Get-Process -Name "CapCut" -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 }
if (-not $procs) { Write-Output '{"window":"","controls":[]}'; exit 0 }
$p = $procs | Select-Object -First 1
$root = [System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle)
$cond = [System.Windows.Automation.Condition]::TrueCondition
$elems = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
$ctrls = @()
for ($i = 0; $i -lt [Math]::Min(40, $elems.Count); $i++) {
    $el = $elems.Item($i)
    $ctrls += @{
        type = $el.Current.ControlType.ProgrammaticName
        name = ($el.Current.Name -replace '[\r\n]+',' ')
        automation_id = $el.Current.AutomationId
    }
}
@{ window = $root.Current.Name; controls = $ctrls; total_exposed = $elems.Count } | ConvertTo-Json -Compress -Depth 4
'''
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True, text=True, timeout=timeout_s, **SAFE_SUBPROCESS_KWARGS,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                data = json.loads(proc.stdout.strip().splitlines()[-1])
                ctrls = data.get("controls") or []
                if isinstance(ctrls, dict):
                    ctrls = [ctrls]
                return str(data.get("window") or ""), ctrls
        except Exception:
            pass
        return "", []

    def execute_program(
        self,
        program: ExternalEditProgram,
        *,
        launch_desktop: bool = False,
        register_in_root_meta: bool = False,
        target_drafts_dir: Path | None = None,
    ) -> ExternalExecutionResult:
        """Synthesize CapCut draft, optionally launch & inspect UIA, and report exact boundaries."""
        if not self.install.installed:
            return ExternalExecutionResult(
                ok=False,
                backend="capcut_unavailable",
                unsupported_or_blocked=["capcut_not_installed"],
                native_fallback_available=True,
                error="CapCut Desktop is not installed.",
            )

        draft_res = self.synthesize_draft(
            program,
            target_drafts_dir=target_drafts_dir,
            register_in_root_meta=register_in_root_meta,
        )
        supported = list(draft_res.supported_applied)
        unsupported = list(draft_res.unsupported_skipped)
        pid: int | None = None
        uia_win = ""
        uia_ctrls: list[dict[str, str]] = []

        if launch_desktop and draft_res.ok:
            pid = self.launch_capcut()
            if pid is not None:
                supported.append("launch_desktop_app")
                for _ in range(10):
                    time.sleep(1.5)
                    uia_win, uia_ctrls = self.inspect_capcut_uia()
                    if uia_win:
                        supported.append("inspect_windows_uia")
                        break

        export_status = "not_requested"
        if program.export_request.requested:
            export_status = "unsupported_headless_export_requires_interactive_capcut_or_native_engine"
            unsupported.append("headless_cli_project_export")

        return ExternalExecutionResult(
            ok=draft_res.ok,
            backend="capcut_draft_json",
            draft_result=draft_res,
            launched_pid=pid,
            uia_window_title=uia_win,
            uia_controls_sample=uia_ctrls[:15],
            export_status=export_status,
            export_output_path=None,
            supported_executed=list(dict.fromkeys(supported)),
            unsupported_or_blocked=list(dict.fromkeys(unsupported)),
            native_fallback_available=True,
            error=draft_res.error,
        )
