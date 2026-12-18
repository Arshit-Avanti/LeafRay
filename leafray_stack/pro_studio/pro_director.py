"""LEAFRAY Pro Studio — Central AI Creative Director & 9-Step Autonomous Production Workflow.

Implements the complete intelligent production workflow:
1. Understand raw footage, speech (Whisper), movement (OpenCV + MediaPipe), and visual
   moments (Qwen3.5-4B Vision).
2. Identify niche, sub-niche, target audience, and intended emotional impact.
3. Research relevant professional editing principles from authorized local manifests.
4. Develop an original creative concept & palette/typography/audio/VFX direction.
5. Generate a structured, executable Pro Composition JSON (no template substitution).
6. Execute the production using Edge D3D11 WebGL2/Three.js/GSAP + MediaPipe + V1/V2 VFX +
   CinematicGrader + SoundEngine + FFmpeg QSV/x264.
7. Review the rendered video via objective checks + Qwen3.5-4B Vision Critic.
8. Make targeted AI-directed creative improvements.
9. Deliver initial and final 1080p MP4s with full provenance & decision logs.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import Any, Optional

from leafray_stack.autonomous.local_inference import (
    QwenInvalidJSON,
    _parse_qwen_json,
    run_qwen_text_json,
    run_qwen_vision_json,
)
from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS, studio_python_command
from leafray_stack.runtime_paths import browser_subprocess_env, configure_runtime_paths

from .body_vfx import (
    enforce_body_fx_cap,
    select_peak_action_window,
)
from .camera_rig import (
    build_camera_transition_report,
    configure_camera_rig,
    plan_motivated_transitions,
)
from .creative_knowledge import (
    ART_MOTION_STYLES,
    CAPABILITY_CATALOG,
    MEASURED_EASES,
    summarize_capabilities_for_director,
)
from .creative_contracts import CreativeChoices
from .editorial_graphics import template_allows_overlay, ensure_closing_card, copy_glossary, design_tokens, enforce_copy, ground_chapter_copy, lint_scene, schedule_kinetic_layers, validate_copy, sanitize_overlay_text
from .grader import compute_shot_lab_correction, select_sequence_wb_anchor
from .math_motion import build_parametric_svg_spec
from .narrative_editor import (
    build_timeline_captions,
    compute_music_bed_onsets,
    enforce_causal_shot_order,
    classify_causal_stage,
    is_cold_open_requested,
    rank_clip_windows,
    snap_cuts_to_transients,
    trim_blurry_shot_edges,
)
from .moment_selection import ROLE_DURATION_S, cuts_words, resolve_word_edges, score_windows, word_spans
from .pro_critic import (
    GLOBAL_NON_SHOT_BOUND_TYPES,
    PRIMARY_TITLE_TYPES,
    CriticReport,
    evaluate_pro_production,
    select_better_candidate,
    should_early_exit_v1,
    validate_revision_candidate,
    wcag_contrast_ratio,
)
from .scout_worker import SourceAnalysis

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFESTS_DIR = REPO_ROOT / "leafray_stack" / "manifests"
MODELS_DIR = Path(r"D:\LeafRayData\models")
LOCAL_SCORES_DIR = Path(r"D:\LeafRayData\ag02\renders\scores")
LOCAL_LUTS_DIR = Path(r"D:\LeafRayData\ag02\acquired_resources\luts")
VISION_CACHE_DIR = Path(r"D:\LeafRayData\temp\pro_studio_cache\vision")
VISION_CACHE_VERSION = "v2_compact"


def _run_py_env_module(module: str, args: list[str], *, timeout: int = 900) -> None:
    """Execute a heavy CV/MediaPipe/Render module in an isolated PY_ENV_PYTHON subprocess."""
    proc = subprocess.run(
        studio_python_command(module, *args),
        cwd=str(REPO_ROOT),
        env=browser_subprocess_env(),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        **SAFE_SUBPROCESS_KWARGS,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()[-1200:]
        raise RuntimeError(f"Subprocess {module} failed (exit {proc.returncode}): {err}")


def _scout_sources_isolated(
    sources: list[Path],
    work_dir: Path,
    *,
    cache_dir: Optional[Path] = None,
    asr_backend: str = "auto",
) -> tuple[list[SourceAnalysis], Optional[Path], dict[str, Any]]:
    work_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = work_dir / "scout_cfg.json"
    out_json = work_dir / "scout_out.json"
    cfg_payload: dict[str, Any] = {
        "source_paths": [str(s) for s in sources],
        "work_dir": str(work_dir),
        "out_json": str(out_json),
        "asr_backend": str(asr_backend or "auto"),
    }
    if cache_dir is not None:
        cfg_payload["cache_dir"] = str(cache_dir)
    cfg_path.write_text(json.dumps(cfg_payload), encoding="utf-8")
    _run_py_env_module("leafray_stack.pro_studio.scout_worker", [str(cfg_path)], timeout=300)
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    analyses: list[SourceAnalysis] = []
    for row in payload.get("analyses", []):
        if row.get("face_center") is not None:
            row["face_center"] = tuple(row["face_center"])
        analyses.append(SourceAnalysis(**row))
    ms = payload.get("master_sheet_path") or ""
    return analyses, (Path(ms) if ms and Path(ms).is_file() else None), dict(payload.get("scout_stats") or {})


def _render_isolated(comp_path: Path, work_dir: Path, *, prefer_qsv: bool = True) -> dict[str, Any]:
    metrics_out = work_dir / f"{comp_path.stem}_render_metrics.json"
    args = [
        str(comp_path),
        "--work-root", str(work_dir),
        "--metrics-out", str(metrics_out),
    ]
    if not prefer_qsv:
        args.append("--no-qsv")
    _run_py_env_module("leafray_stack.pro_studio.composition_engine", args, timeout=1800)
    return json.loads(metrics_out.read_text(encoding="utf-8"))


def _critic_metrics_isolated(
    mp4_path: Path,
    comp_path: Path,
    sheet_path: Path,
    work_dir: Path,
    *,
    expected_min_dialogue_s: float = 0.0,
) -> dict[str, Any]:
    cfg_path = work_dir / f"{sheet_path.stem}_critic_cfg.json"
    out_json = work_dir / f"{sheet_path.stem}_critic_metrics.json"
    cfg_path.write_text(
        json.dumps({
            "mp4_path": str(mp4_path),
            "comp_path": str(comp_path),
            "sheet_path": str(sheet_path),
            "expected_min_dialogue_s": float(expected_min_dialogue_s),
            "out_json": str(out_json),
        }),
        encoding="utf-8",
    )
    _run_py_env_module("leafray_stack.pro_studio.pro_critic", [str(cfg_path)], timeout=180)
    return json.loads(out_json.read_text(encoding="utf-8"))


def _vision_cache_key(video_clips: list[SourceAnalysis]) -> str:
    items = []
    for c in video_clips:
        p = Path(c.path)
        if p.is_file():
            with p.open("rb") as fh:
                items.append(hashlib.file_digest(fh, "sha256").hexdigest())
        else:
            items.append(c.path)
    return hashlib.sha256(
        json.dumps({"clips": items, "v": VISION_CACHE_VERSION}, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _analyze_sources_with_vision(
    sources: list[Path],
    work_dir: Path,
    user_prompt: str,
    *,
    use_qwen: bool = True,
    vision_cache_dir: Optional[Path] = None,
    asr_backend: str = "auto",
) -> tuple[list[SourceAnalysis], dict[str, Any]]:
    analyses, master_sheet_path, scout_stats = _scout_sources_isolated(
        sources, work_dir, asr_backend=asr_backend,
    )

    video_clips = [a for a in analyses if a.kind == "video"]
    vision_telemetry: dict[str, Any] = {
        "provider": "cv_only",
        "calls": [],
        "vision_cache_hit": False,
        "scout_stats": scout_stats,
    }
    if not use_qwen or not video_clips or master_sheet_path is None:
        return analyses, vision_telemetry

    vdir = Path(vision_cache_dir or os.environ.get("LEAFRAY_VISION_CACHE_DIR") or VISION_CACHE_DIR)
    vdir.mkdir(parents=True, exist_ok=True)
    vkey = _vision_cache_key(video_clips)
    vcache_file = vdir / f"{vkey}.json"
    parsed: Optional[dict[str, Any]] = None
    if vcache_file.is_file():
        try:
            cached_v = json.loads(vcache_file.read_text(encoding="utf-8"))
            if isinstance(cached_v, dict) and cached_v.get("clips"):
                parsed = cached_v
                vision_telemetry["provider"] = str(cached_v.get("provider") or "Qwen3.5-4B-Vision (cached)")
                vision_telemetry["vision_cache_hit"] = True
        except Exception:
            parsed = None

    if parsed is None:
        schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "clips": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": len(video_clips),
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "alias": {"type": "string", "enum": [c.alias for c in video_clips]},
                            "summary": {"type": "string", "maxLength": 90},
                            "story_stage": {"type": "string", "enum": ["prep", "process", "climax", "final_reveal"]},
                            "key_moment_s": {"type": "number", "minimum": 0, "maximum": 180},
                            "lighting_mood": {"type": "string", "maxLength": 36},
                            "clear_zones": {
                                "type": "array",
                                "minItems": 1,
                                "maxItems": 2,
                                "items": {"type": "string", "enum": ["top_left", "top_right", "bottom_left", "bottom_right"]},
                            },
                            "has_burned_in_text": {"type": "boolean"},
                        },
                        "required": ["alias", "summary", "story_stage", "key_moment_s", "lighting_mood", "clear_zones", "has_burned_in_text"],
                    },
                }
            },
            "required": ["clips"],
        }

        clip_hint = [{"row": i, "alias": c.alias, "dur_s": c.duration_s, "speech": c.transcript_text[:140]} for i, c in enumerate(video_clips)]
        prompt = (
            "Inspect composite contact sheet (each row is a separate clip labeled top-left).\n"
            "Give EACH alias its OWN accurate 4-9 word visual summary, story_stage ('prep','process','climax','final_reveal'), "
            "key_moment_s, lighting_mood, 1-2 clear_zones, and has_burned_in_text.\n"
            f"Brief: {user_prompt[:220]}\n"
            f"Clips: {json.dumps(clip_hint, separators=(',', ':'))}"
        )
        parsed, stats = run_qwen_vision_json(
            master_sheet_path.read_bytes(),
            prompt,
            schema,
            max_tokens=360,
            context=2048,
            image_max_tokens=256,
            timeout=210,
        )
        vision_telemetry["provider"] = stats.get("model", "Qwen3.5-4B-Vision")
        vision_telemetry["calls"].append(stats)
        try:
            tmp_v = vcache_file.with_suffix(".tmp")
            tmp_v.write_text(json.dumps({**parsed, "provider": vision_telemetry["provider"]}), encoding="utf-8")
            tmp_v.replace(vcache_file)
        except Exception:
            pass

    by_alias = {c.alias: c for c in video_clips}
    for item in parsed.get("clips", []):
        c = by_alias.get(item.get("alias"))
        if c:
            if item.get("summary"):
                stage = item.get("story_stage", "")
                c.vision_summary = f"[{stage}] {item['summary']}" if stage else str(item["summary"])
            c.vision_lighting = str(item.get("lighting_mood") or "")
            c.vision_clear_zones = list(item.get("clear_zones") or [c.cleanest_zone])
            if item.get("has_burned_in_text"):
                c.cinematography["has_burned_in_text"] = True
            if item.get("key_moment_s") is not None:
                c.pose_peak_s = min(c.duration_s, max(0.0, float(item["key_moment_s"])))
    try:
        (work_dir / "vision_analyses.json").write_text(
            json.dumps([
                {
                    "alias": c.alias,
                    "vision_summary": c.vision_summary,
                    "vision_lighting": c.vision_lighting,
                    "vision_clear_zones": c.vision_clear_zones,
                    "pose_peak_s": c.pose_peak_s,
                }
                for c in video_clips
            ], indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass
    return analyses, vision_telemetry


def _research_niche_guidance(user_prompt: str, analyses: list[SourceAnalysis]) -> dict[str, Any]:
    """Query local authorized niche knowledge & playbooks for verified editorial craft principles."""
    niche_file = MANIFESTS_DIR / "niche_creative_knowledge.json"
    if not niche_file.is_file():
        return {}
    data = json.loads(niche_file.read_text(encoding="utf-8"))
    hay = (user_prompt + " " + " ".join(a.vision_summary + " " + a.transcript_text for a in analyses)).lower()
    domain_hints = {
        "food & culinary": ("food", "drink", "beverage", "roast", "cafe", "recipe", "pastry", "culinary"),
        "restaurants": ("restaurant", "dining", "kitchen", "chef", "cafe", "bistro"),
        "fitness": ("kettlebell", "squat", "workout", "gym", "lift", "barbell", "training"),
        "sports": ("athlete", "sports", "sprint", "match", "vfx", "lockout"),
        "documentary": ("story", "narrative", "dialogue", "interview", "spoken", "race", "test"),
        "real estate": ("villa", "apartment", "bedroom", "property", "realtor", "real estate", "house tour"),
    }
    matched = []
    for n in data.get("niches", []):
        name = str(n.get("niche", "")).lower()
        subs = " ".join(n.get("sub_niches", [])).lower()
        score = sum(1 for tok in (name + " " + subs).split() if len(tok) > 3 and tok in hay)
        for k_niche, kws in domain_hints.items():
            if k_niche in name:
                hits = sum(2 for kw in kws if kw in hay)
                if k_niche == "real estate" and hits == 0:
                    score = max(0, score - 2)
                else:
                    score += hits
        if score > 0:
            matched.append((score, n))
    matched.sort(key=lambda x: x[0], reverse=True)
    picked = matched[0][1] if matched else {}
    return {
        "niche": picked.get("niche"),
        "sub_niches": picked.get("sub_niches", []),
        "audience_expectations": picked.get("audience_expectations", ""),
        "opening_hooks": picked.get("opening_hook_strategies", []),
        "typography_principles": picked.get("typography_principles", []),
        "mistakes_to_avoid": picked.get("editing_mistakes_to_avoid", []),
        "available_luts": [p.name for p in sorted(LOCAL_LUTS_DIR.glob("*.cube"))] if LOCAL_LUTS_DIR.is_dir() else [],
        "available_scores": [p.name for p in sorted(LOCAL_SCORES_DIR.glob("*.wav"))] if LOCAL_SCORES_DIR.is_dir() else [],
    }


def _blueprint_schema(
    video_aliases: list[str],
    available_luts: list[str],
    *,
    max_shots: int = 5,
    is_coffee: bool = False,
    include_vfx: bool = True,
    compact: bool = True,
) -> dict[str, Any]:
    lut_enum = available_luts + ["none"] if available_luts else ["none"]
    sfx_enum = ["none", "sub_impact", "riser", "whoosh", "punch_snap", "soft_chime", "ui_tick",
                "thud", "motor", "airy", "bang", "puff", "rumble", "beep", "rattle", "hiss", "steam", "liquid_pour"]

    grade_props: dict[str, Any] = {
        "preset": {"type": "string", "maxLength": 28},
        "exposure_ev": {"type": "number", "minimum": -0.6, "maximum": 0.6},
        "contrast": {"type": "number", "minimum": 0.95, "maximum": 1.35},
        "saturation": {"type": "number", "minimum": 0.70, "maximum": 1.25},
        "temperature": {"type": "number", "minimum": -0.35, "maximum": 0.35},
        "halation_strength": {"type": "number", "minimum": 0.0, "maximum": 0.45},
    }
    grade_req = ["preset", "exposure_ev", "contrast", "saturation", "temperature", "halation_strength"]
    if not compact or available_luts:
        grade_props["lut_filename"] = {"type": "string", "enum": lut_enum}
        grade_req.append("lut_filename")

    palette_props: dict[str, Any] = {
        "primary": {"type": "string", "pattern": r"^#[0-9a-fA-F]{6}$"},
        "secondary": {"type": "string", "pattern": r"^#[0-9a-fA-F]{6}$"},
        "accent": {"type": "string", "pattern": r"^#[0-9a-fA-F]{6}$"},
    }
    palette_req = ["primary", "secondary", "accent"]
    if not compact:
        palette_props["ink"] = {"type": "string", "pattern": r"^#[0-9a-fA-F]{6}$"}
        palette_req.append("ink")

    audio_props: dict[str, Any] = {
        "music_style": {"type": "string", "enum": ["luxury_pulse", "cinematic_percussion", "warm_documentary", "minimal_ambient", "epiano_lofi"]},
        "bpm": {"type": "number", "minimum": 70, "maximum": 150},
        "music_gain_db": {"type": "number", "minimum": -20, "maximum": -6},
    }
    audio_req = ["music_style", "bpm", "music_gain_db"]
    if not compact:
        audio_props["use_room_tone"] = {"type": "boolean"}
        audio_req.append("use_room_tone")

    props: dict[str, Any] = {
        "production_type": {"type": "string", "enum": ["commercial", "vfx_cinematic", "dialogue_short", "editorial"]},
        "brand_or_subject": {"type": "string", "maxLength": 28},
        "theme": {"type": "string", "maxLength": 44},
        "tagline": {"type": "string", "maxLength": 36},
        "monogram": {"type": "string", "maxLength": 4},
        "art_style": {"type": "string", "enum": list(ART_MOTION_STYLES.keys())},
        "motion_ease": {"type": "string", "enum": list(MEASURED_EASES.keys())},
        "selected_capabilities": {
            "type": "array",
            "minItems": 2,
            "maxItems": 6 if compact else 10,
            "items": {"type": "string", "enum": list(CAPABILITY_CATALOG.keys())},
        },
        "palette": {
            "type": "object",
            "additionalProperties": False,
            "properties": palette_props,
            "required": palette_req,
        },
        "color_grade": {
            "type": "object",
            "additionalProperties": False,
            "properties": grade_props,
            "required": grade_req,
        },
        "audio": {
            "type": "object",
            "additionalProperties": False,
            "properties": audio_props,
            "required": audio_req,
        },
        "shots": {
            "type": "array",
            "minItems": 2,
            "maxItems": max_shots,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "clip": {"type": "string", "enum": video_aliases},
                    "role": {"type": "string", "maxLength": 18},
                    "source_in_s": {"type": "number", "minimum": 0},
                    "source_out_s": {"type": "number", "minimum": 0.5},
                    "speed_mode": {"type": "string", "enum": ["constant", "ramp_slow_center", "ramp_punch_in", "ease_decel"]},
                    "zoom_end": {"type": "number", "minimum": 1.0, "maximum": 1.25},
                    "track_mode": {"type": "string", "enum": ["none", "face", "object", "shake", "impact"]},
                    "transition_in": {"type": "string", "enum": ["cut", "fade_from_black", "cross_dissolve", "whip_blur", "whip_pan_blur", "light_sweep", "directional_luma_wipe", "film_halation_glow", "angled_mask_wipe", "liquid_glsl", "beat_flash_zoom"]},
                    "audio_mode": {"type": "string", "enum": ["bed_only", "keep_dialogue", "j_cut", "l_cut"]},
                    "sfx_at_start": {"type": "string", "enum": sfx_enum},
                },
                "required": ["clip", "role", "source_in_s", "source_out_s", "speed_mode", "zoom_end", "track_mode", "transition_in", "audio_mode", "sfx_at_start"],
            },
        },
        "graphics": {
            "type": "array",
            "minItems": 2,
            "maxItems": 4 if compact else 5,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {
                        "type": "string",
                        "enum": [
                            "kinetic_title", "glass_card", "monumental_behind",
                            "subject_callout", "chapter_badge", "emphasis_card",
                            "infographic_panel", "threejs_shader", "threejs_3d_object",
                            "webgl_fluid", "quarks_vfx", "spark_splat",
                            "anatomy_reveal", "teardown_cutaway", "vector_math_diagram",
                            "lottie_animation", "lip_sync_overlay", "art_style_overlay", "end_card"
                        ],
                    },
                    "start_s": {"type": "number", "minimum": 0},
                    "end_s": {"type": "number", "minimum": 0.5},
                    "zone": {"type": "string", "enum": ["left", "right", "center", "top_left", "top_right", "bottom_left", "bottom_right"]},
                    "kicker": {"type": "string", "maxLength": 24},
                    "headline": {"type": "string", "maxLength": 32},
                    "subtext": {"type": "string", "maxLength": 44},
                    "metric": {"type": "string", "maxLength": 14},
                },
                "required": ["type", "start_s", "end_s", "zone", "kicker", "headline", "subtext", "metric"],
            },
        },
    }
    required = [
        "production_type", "brand_or_subject", "theme", "tagline", "monogram",
        "art_style", "motion_ease", "selected_capabilities", "palette",
        "color_grade", "audio", "shots", "graphics",
    ]
    if include_vfx or not compact:
        props["vfx"] = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "enable_segmentation": {"type": "boolean"},
                "enable_pose_tracking": {"type": "boolean"},
                "enable_object_tracking": {"type": "boolean"},
                "enable_ground_plane": {"type": "boolean"},
                "ground_label": {"type": "string", "maxLength": 24},
                "rim_light_boost": {"type": "number", "minimum": 0.0, "maximum": 0.85},
                "volumetric_shafts": {"type": "number", "minimum": 0.0, "maximum": 0.45},
                "atmospheric_particles": {"type": "number", "minimum": 0.0, "maximum": 0.75},
            },
            "required": ["enable_segmentation", "enable_pose_tracking", "enable_object_tracking", "enable_ground_plane", "ground_label", "rim_light_boost", "volumetric_shafts", "atmospheric_particles"],
        }
        required.append("vfx")
    if not compact:
        props.update({
            "niche": {"type": "string", "maxLength": 28},
            "sub_niche": {"type": "string", "maxLength": 28},
            "target_audience": {"type": "string", "maxLength": 48},
            "emotional_intent": {"type": "string", "maxLength": 48},
            "hook_strategy": {"type": "string", "maxLength": 56},
            "fps": {"type": "number", "enum": [24, 25, 30]},
            "letterbox_ratio": {"type": "number", "enum": [1.78, 1.85, 2.15, 2.35]},
            "display_font": {"type": "string", "enum": ["Cormorant Garamond", "Instrument Serif", "Barlow Condensed", "Syne", "Inter"]},
            "body_font": {"type": "string", "enum": ["Inter", "DM Sans", "JetBrains Mono"]},
            "dialogue_captions_enabled": {"type": "boolean"},
        })
        required.extend(["niche", "sub_niche", "target_audience", "emotional_intent", "hook_strategy", "fps", "letterbox_ratio", "display_font", "body_font", "dialogue_captions_enabled"])
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": props,
        "required": required,
    }


# Legacy row order is retained for reading older responses only.
BEAT_SHEET_ROWS = {
    "shots": ("clip", "role", "source_in_s", "source_out_s", "speed_mode", "zoom_end",
              "track_mode", "transition_in", "audio_mode", "sfx_at_start"),
    "graphics": ("type", "start_s", "end_s", "zone", "kicker", "headline", "subtext", "metric"),
}


def _compact_beat_sheet_schema(schema: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
    aliases: dict[str, str] = {}
    named = {"type": "t", "start_s": "s", "end_s": "e", "zone": "pos", "headline": "txt",
             "clip": "clip", "role": "role", "source_in_s": "in", "source_out_s": "out"}
    pool = iter(char for char in alphabet if char not in named.values())

    def compact(node):
        result = dict(node)
        if "properties" in node:
            properties = {}
            for key, value in node["properties"].items():
                if key not in aliases:
                    aliases[key] = named[key] if key in named else next(pool, "x" + str(len(aliases)))
                compressed_value = compact(value)
                properties[aliases[key]] = compressed_value
            result["properties"] = properties
            result["required"] = [aliases[key] for key in node.get("required", [])]
        if isinstance(node.get("items"), dict):
            result["items"] = compact(node["items"])
        return result

    return compact(schema), aliases


def _decode_beat_sheet(value: Any, aliases: dict[str, str]) -> Any:
    reverse = {short: full for full, short in aliases.items()}

    def expand(item):
        if isinstance(item, dict):
            result = {}
            for key, val in item.items():
                field = reverse.get(key, key)
                if field in BEAT_SHEET_ROWS and isinstance(val, list):
                    decoded = []
                    for row in val:
                        if isinstance(row, list):
                            names = BEAT_SHEET_ROWS[field]
                            if len(row) != len(names):
                                raise ValueError(f"Invalid creative beat row length for {field}")
                            decoded.append(dict(zip(names, row)))
                        else:
                            decoded.append(expand(row))
                    result[field] = decoded
                else:
                    result[field] = expand(val)
            return result
        if isinstance(item, list):
            return [expand(val) for val in item]
        return item

    return expand(value)


def _recover_beat_sheet_json(raw: bytes) -> dict[str, Any]:
    """Repair syntax conservatively; schema validation decides whether it is usable."""
    try:
        return _parse_qwen_json(raw)
    except QwenInvalidJSON:
        pass
    text = raw.decode("utf-8", errors="replace")
    start = text.find("{")
    if start < 0:
        raise ValueError("Beat Sheet contains no JSON object")
    text = text[start:]
    try:
        from json_repair import repair_json
    except ImportError:
        repair_json = None
    if repair_json is not None:
        repaired = repair_json(text, return_objects=True)
        if isinstance(repaired, dict):
            return repaired

    # A quote followed by prose inside a string is recoverable; a quote
    # followed by structural punctuation or another value ends the string.
    chars = []
    in_string = False
    escaped = False
    for index, char in enumerate(text):
        if escaped:
            escaped = False
        elif in_string and char == "\\":
            escaped = True
        elif char == '"':
            if in_string:
                following = text[index + 1:].lstrip()
                if following and following[0].isalpha() and not re.match(r"(?:true|false|null)\b", following):
                    chars.append("\\")
                else:
                    in_string = False
            else:
                in_string = True
        chars.append(char)
    text = "".join(chars)
    # Tokenize strings as indivisible units so punctuation in copy stays intact.
    token_pattern = re.compile(r'"(?:\\.|[^"\\])*"|[{}\[\]:,]|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null')
    tokens = []
    stack = []
    pos = 0
    previous = ""
    for match in token_pattern.finditer(text):
        if text[pos:match.start()].strip():
            raise ValueError("Unrepairable Beat Sheet text or quote")
        token = match.group()
        pos = match.end()
        if token in ("}", "]") and tokens and tokens[-1] == ",":
            tokens.pop()
        if previous and previous not in ("{", "[", ":", ",") and token not in ("}", "]", ":", ","):
            tokens.append(",")
        if token in ("{", "["):
            stack.append("}" if token == "{" else "]")
        elif token in ("}", "]"):
            if not stack or stack.pop() != token:
                raise ValueError("Unbalanced Beat Sheet delimiters")
        tokens.append(token)
        previous = token
        if not stack:
            break
    if stack:
        if text[pos:].strip() or previous in ("{", "[", ":", ","):
            raise ValueError("Truncated Beat Sheet value")
        tokens.extend(reversed(stack))
    result = json.loads("".join(tokens))
    if not isinstance(result, dict):
        raise ValueError("Beat Sheet must be a JSON object")
    return result


def _request_valid_beat_sheet(prompt, beat_schema, aliases, schema, *, fallback, max_tokens):
    """Parse, repair, validate, retry once, then use the scout plan."""
    from jsonschema import Draft202012Validator, ValidationError

    validator = Draft202012Validator(schema)
    error = ""
    for attempt in range(2):
        parse_error = ""
        current_prompt = prompt if not attempt else (
            prompt + "\nPrevious response failed JSON validation: " + error[:400]
            + "\nReturn a complete valid object with all required keys."
        )
        try:
            try:
                parsed, stats = run_qwen_text_json(
                    current_prompt, beat_schema, max_tokens=max_tokens, context=4096, timeout=540,
                )
            except QwenInvalidJSON as exc:
                parse_error = str(exc)
                try:
                    parsed = _recover_beat_sheet_json(exc.raw)
                except (ValueError, QwenInvalidJSON) as repair_error:
                    raise ValueError(f"{exc}; repair failed: {repair_error}") from repair_error
                stats = {**getattr(exc, "stats", {}), "json_repaired": True}
            decoded = _decode_beat_sheet(parsed, aliases)
            validator.validate(decoded)
            if any(shot["source_out_s"] <= shot["source_in_s"] for shot in decoded["shots"]):
                raise ValueError("Shot out point must follow its in point")
            return decoded, {**stats, "beat_sheet_retry_count": attempt}
        except (ValueError, ValidationError) as exc:
            error = f"{parse_error}; {exc}" if parse_error else str(exc)
            logging.getLogger(__name__).warning("Director Beat Sheet attempt %s failed: %s", attempt + 1, error[:400])
    logging.getLogger(__name__).warning("Director using deterministic scout Beat Sheet after two invalid responses")
    return fallback(), {"beat_sheet_fallback": True, "beat_sheet_retry_count": 1, "beat_sheet_error": error[:400]}


def _scout_beat_sheet(clips, ranked, guidance, *, has_dialogue, has_human, is_coffee=False):
    """Build the same compiler contract from ranked, bounded source windows."""
    shots = []
    for clip in clips[:5]:
        windows = ranked.get(clip.alias, [])
        best = windows[0] if windows else {}
        start = float(best.get("in", 0))
        stop = float(best.get("out", min(clip.duration_s, 3.0)))
        if stop > start:
            shots.append({"clip": clip.alias, "role": "process", "source_in_s": start, "source_out_s": stop,
                          "speed_mode": "constant", "zoom_end": 1.05, "track_mode": "none",
                          "transition_in": "cut", "audio_mode": "keep_dialogue" if has_dialogue else "bed_only",
                          "sfx_at_start": "none"})
    if len(shots) == 1:
        shot = shots[0]
        midpoint = (shot["source_in_s"] + shot["source_out_s"]) / 2
        shots = [{**shot, "source_out_s": midpoint}, {**shot, "source_in_s": midpoint}]
    if not shots:
        raise ValueError("Director requires usable video footage")
    shots[0]["role"], shots[-1]["role"] = "prep", "reveal"
    duration = sum(max(1.2, shot["source_out_s"] - shot["source_in_s"]) for shot in shots)
    title = str(guidance.get("project_title") or "").strip()
    label = sanitize_overlay_text(title) or ""
    graphics = [
        {"type": "kinetic_title", "start_s": 0.0, "end_s": min(2.2, duration / 2),
         "zone": "top_left", "kicker": "", "headline": label[:32], "subtext": "", "metric": ""},
        {"type": "end_card", "start_s": max(0, duration - 1.5), "end_s": duration,
         "zone": "center", "kicker": "", "headline": title, "subtext": "", "metric": ""},
    ]
    bpm = next((c.beat_grid.get("bpm") for c in clips if c.beat_grid and c.beat_grid.get("bpm")), 100)
    return {"production_type": "dialogue_short" if has_dialogue else "vfx_cinematic" if has_human else "commercial",
            "brand_or_subject": title, "theme": str(guidance.get("niche") or "Editorial sequence")[:44],
            "tagline": "", "monogram": title[:2], "art_style": "cinematic_editorial",
            "motion_ease": "softLand", "selected_capabilities": ["gsap_seek_safe_timeline", "cinetic_film_grammar"],
            "palette": {"primary": "#0c0a09", "secondary": "#241914", "accent": "#e0a964"},
            "color_grade": {"preset": "cinematic", "exposure_ev": 0.0, "contrast": 1.1, "saturation": 1.02,
                            "temperature": 0, "halation_strength": 0.08, "lut_filename": "none"},
            "audio": {"music_style": "minimal_ambient", "bpm": max(70, min(150, float(bpm))), "music_gain_db": -14},
            "shots": shots, "graphics": graphics}


def _expand_compact_blueprint(
    raw_bp: dict[str, Any],
    guidance: dict[str, Any],
    analyses: list[SourceAnalysis],
    *,
    has_dialogue: bool = False,
    has_human: bool = False,
    width: int = 1920,
    height: int = 1080,
) -> dict[str, Any]:
    """Deterministically fill redundant/derivable blueprint fields omitted from Qwen output."""
    bp = json.loads(json.dumps(raw_bp))
    ptype = str(bp.get("production_type") or ("dialogue_short" if has_dialogue else ("vfx_cinematic" if has_human else "commercial")))
    bp["production_type"] = ptype
    subs = guidance.get("sub_niches") or []
    bp.setdefault("niche", str(guidance.get("niche") or "General Creator")[:28])
    bp.setdefault("sub_niche", str(subs[0] if subs else bp["niche"])[:28])
    bp.setdefault("target_audience", str(guidance.get("audience_expectations") or "Discerning viewers")[:48])
    bp.setdefault("emotional_intent", str(bp.get("theme") or "Craft & momentum")[:48])
    hooks = guidance.get("opening_hooks") or []
    bp.setdefault("hook_strategy", str(hooks[0] if hooks else "Immediate hero visual hook")[:56])

    if "fps" not in bp:
        bp["fps"] = 30 if ptype == "dialogue_short" else 24
    if "letterbox_ratio" not in bp:
        bp["letterbox_ratio"] = 2.15 if (width >= height and ptype in ("commercial", "vfx_cinematic")) else 1.78

    pal = bp.setdefault("palette", {})
    pal.setdefault("primary", "#0c0a09")
    pal.setdefault("secondary", "#241914")
    pal.setdefault("accent", "#e0a964")
    pal.setdefault("ink", "#f7f2ea")

    bp.setdefault("display_font", "Barlow Condensed" if ptype == "vfx_cinematic" else "Cormorant Garamond")
    bp.setdefault("body_font", "Inter")

    cg = bp.setdefault("color_grade", {})
    cg.setdefault("lut_filename", "none")

    has_audio_asset = any(a.kind == "audio" for a in analyses)
    au = bp.setdefault("audio", {})
    au.setdefault("use_room_tone", bool(has_audio_asset))

    graphics = bp.get("graphics") or []
    has_behind = any(g.get("type") == "monumental_behind" for g in graphics)
    has_callout = any(g.get("type") == "subject_callout" for g in graphics)
    has_obj_shot = any(s.get("track_mode") == "object" for s in (bp.get("shots") or []))
    if "vfx" not in bp:
        bp["vfx"] = {
            "enable_segmentation": bool(has_human or ptype == "vfx_cinematic" or has_behind),
            "enable_pose_tracking": bool(has_human or has_callout),
            "enable_object_tracking": bool(has_obj_shot),
            "enable_ground_plane": bool(has_human or ptype == "vfx_cinematic"),
            "ground_label": "KINETIC TRACK" if (has_human or ptype == "vfx_cinematic") else "",
            "rim_light_boost": 0.22 if (has_human or ptype == "vfx_cinematic") else 0.0,
            "volumetric_shafts": 0.14 if ptype in ("commercial", "vfx_cinematic") else 0.0,
            "atmospheric_particles": 0.18 if (has_human or ptype == "vfx_cinematic") else 0.0,
        }
    bp.setdefault("dialogue_captions_enabled", bool(has_dialogue or ptype == "dialogue_short"))
    return bp


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def _hex_luma(h: str) -> float:
    s = str(h or "").strip().lstrip("#")
    if len(s) != 6:
        return 0.0
    try:
        r, g, b = int(s[0:2], 16) / 255.0, int(s[2:4], 16) / 255.0, int(s[4:6], 16) / 255.0
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    except ValueError:
        return 0.0


def _clean_metric(val: str, fallback: str) -> str:
    import re as _re
    s = str(val or "").strip().replace("_", " ")
    if (
        s.lower() in ("", "none", "n/a", "na", "null", "-")
        or _re.match(r"^\d+(\.\d+)?\s*(s|sec|ms)?$", s.lower())
        or any(t in s.lower() for t in ("contrast", "overlay", "reposition", "readable", "brightness", "obscur", "matte", "typography", "opacity"))
    ):
        return fallback
    return s


def _clean_copy(val: str) -> str:
    return sanitize_overlay_text(str(val or "").strip().replace("_", " ")) or ""


_FITNESS_ACTION_RE = re.compile(
    r"\b(?:fitness|workout|gym|kettlebell|squat|lift|barbell|athlete|sprint|run|jump|action|training|sports|lockout)\b",
    re.IGNORECASE,
)


def _recompute_shot_timeline(shots: list[dict[str, Any]]) -> float:
    """Recompute contiguous timeline_start_s / timeline_end_s after ordering or edge trimming."""
    cursor = 0.0
    for idx, sh in enumerate(shots):
        span = max(0.75, float(sh["source_out_s"]) - float(sh["source_in_s"]))
        tr = sh.get("transition_in") or {}
        if idx == 0 and tr.get("type") not in ("cut", "fade_from_black"):
            tr["type"] = "fade_from_black" if tr.get("type") else "cut"
            tr["duration_s"] = 0.35 if tr["type"] == "fade_from_black" else 0.0
            sh["transition_in"] = tr
        tr_t = str(tr.get("type", "cut"))
        tr_d = float(tr.get("duration_s", 0.0))
        ov = (
            tr_d * 0.5
            if (idx > 0 and tr_t in ("cross_dissolve", "light_sweep", "angled_mask_wipe", "liquid_glsl", "directional_luma_wipe", "film_halation_glow", "luma_wipe") and span > tr_d + 0.8)
            else 0.0
        )
        tl_start = max(0.0, cursor - ov)
        tl_end = tl_start + span
        sh["timeline_start_s"] = round(tl_start, 3)
        sh["timeline_end_s"] = round(tl_end, 3)
        cursor = tl_end
    return round(max(2.5, cursor), 3)


def _find_best_owning_shot(start_s: float, end_s: float, shots: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not shots:
        return None
    best_sh = None
    best_ov = -1.0
    for sh in shots:
        ov = min(end_s, float(sh["timeline_end_s"])) - max(start_s, float(sh["timeline_start_s"]))
        if ov > best_ov:
            best_ov = ov
            best_sh = sh
    if best_ov > 0.0:
        return best_sh
    mid = 0.5 * (start_s + end_s)
    return min(shots, key=lambda sh: abs(0.5 * (float(sh["timeline_start_s"]) + float(sh["timeline_end_s"])) - mid))


def _enforce_graphics_discipline(
    layers_out: list[dict[str, Any]],
    shots_out: list[dict[str, Any]],
    total_dur: float,
    analyses: list[SourceAnalysis],
) -> list[dict[str, Any]]:
    """Enforce:
    1. Behind-subject hero typography limited to 2.0-4.0s peak-action windows.
    2. End-card limited to 1.0-1.5s at the end of the final hero shot.
    3. Every non-bridge overlay/card strictly clamped to [shot_in + 0.15s, shot_out - 0.15s].
    4. Single primary title slot per timestamp window (suppress competing hero titles
       when monumental_behind is active; allow only small callout/lower-third tags in opposite zones).
    """
    if not shots_out:
        return layers_out

    last_sh = shots_out[-1]
    last_in = float(last_sh["timeline_start_s"])
    last_out = float(last_sh["timeline_end_s"])
    peak_src_s = max((float(a.pose_peak_s) for a in analyses if a.kind == "video"), default=0.0)

    # 1. Position end_card (1.0-1.5s over living final hero shot) and monumental_behind (2.0-4.0s peak window)
    for lyr in layers_out:
        ltype = str(lyr.get("type") or "")
        if ltype == "end_card":
            orig_len = float(lyr["end_s"]) - float(lyr["start_s"])
            ec_len = _clamp(orig_len if orig_len > 0 else 1.5, 1.2, 1.5)
            min_start = min(last_out - 1.2, last_in + 0.15)
            lyr["start_s"] = round(max(min_start, last_out - ec_len), 3)
            lyr["end_s"] = round(last_out, 3)
        elif ltype == "monumental_behind":
            # Prefer a shot with >= 2.0s usable margin around peak action
            usable_shots = [
                sh for sh in shots_out
                if (float(sh["timeline_end_s"]) - float(sh["timeline_start_s"]) - 0.30) >= 2.0
            ]
            owner = _find_best_owning_shot(float(lyr["start_s"]), float(lyr["end_s"]), usable_shots or shots_out)
            if owner is not None:
                lo = float(owner["timeline_start_s"]) + 0.15
                hi = float(owner["timeline_end_s"]) - 0.15
                usable = max(0.5, hi - lo)
                target_len = min(usable, _clamp(float(lyr["end_s"]) - float(lyr["start_s"]), 2.0, 4.0))
                if usable >= 2.0:
                    target_len = max(2.0, min(4.0, target_len))
                center = 0.5 * (lo + hi)
                if peak_src_s > 0.2 and float(owner["source_in_s"]) <= peak_src_s <= float(owner["source_out_s"]):
                    center = float(owner["timeline_start_s"]) + (peak_src_s - float(owner["source_in_s"]))
                s_t = max(lo, min(hi - target_len, center - 0.5 * target_len))
                lyr["start_s"] = round(s_t, 3)
                lyr["end_s"] = round(min(hi, s_t + target_len), 3)

    # 2. Clamp all non-bridge, non-global overlays to [shot_in + 0.15s, shot_out - 0.15s]
    clamped_layers: list[dict[str, Any]] = []
    for lyr in layers_out:
        ltype = str(lyr.get("type") or "")
        content = lyr.get("content") or {}
        if (
            ltype in GLOBAL_NON_SHOT_BOUND_TYPES
            or lyr.get("is_transition_bridge")
            or content.get("transition_bridge")
            or ltype == "end_card"
        ):
            clamped_layers.append(lyr)
            continue

        owner = _find_best_owning_shot(float(lyr["start_s"]), float(lyr["end_s"]), shots_out)
        if owner is None:
            continue
        lo = float(owner["timeline_start_s"]) + 0.15
        hi = float(owner["timeline_end_s"]) - 0.15
        if hi - lo < 0.45:
            # Find nearest shot with sufficient room
            candidates = [sh for sh in shots_out if (float(sh["timeline_end_s"]) - float(sh["timeline_start_s"])) >= 0.85]
            if not candidates:
                continue
            owner = min(candidates, key=lambda sh: abs(float(sh["timeline_start_s"]) - float(lyr["start_s"])))
            lo = float(owner["timeline_start_s"]) + 0.15
            hi = float(owner["timeline_end_s"]) - 0.15

        orig_dur = max(0.6, float(lyr["end_s"]) - float(lyr["start_s"]))
        if ltype == "monumental_behind":
            orig_dur = _clamp(orig_dur, 2.0, 4.0)
        new_s = max(lo, min(hi - min(orig_dur, hi - lo), float(lyr["start_s"])))
        new_e = min(hi, max(new_s + min(0.55, hi - lo), min(hi, float(lyr["end_s"]))))
        if new_e <= new_s + 0.35:
            new_e = min(hi, new_s + min(orig_dur, hi - lo))
        lyr["start_s"] = round(new_s, 3)
        lyr["end_s"] = round(new_e, 3)
        clamped_layers.append(lyr)

    # 3. Single primary title slot per timestamp window + behind-subject restraint
    mb_windows = [
        (float(l["start_s"]), float(l["end_s"]))
        for l in clamped_layers
        if l.get("type") == "monumental_behind"
    ]
    small_callout_types = {"subject_callout", "lower_third", "chapter_badge"}
    competing_hero_types = {"kinetic_title", "emphasis_card", "glass_card", "infographic_panel"}

    filtered: list[dict[str, Any]] = []
    for lyr in clamped_layers:
        ltype = str(lyr.get("type") or "")
        ls, le = float(lyr["start_s"]), float(lyr["end_s"])

        # Keep small callout/lower-third tags in opposite safe zones when monumental_behind is active
        if ltype in small_callout_types and mb_windows:
            c = lyr.setdefault("content", {})
            if ltype == "chapter_badge" and c.get("align") == "center":
                c["align"] = "top_right"
            filtered.append(lyr)
            continue

        # When monumental_behind is active, shift or suppress competing hero titles
        if ltype in competing_hero_types and mb_windows:
            owner = _find_best_owning_shot(ls, le, shots_out)
            lo = (float(owner["timeline_start_s"]) + 0.15) if owner else 0.0
            hi = (float(owner["timeline_end_s"]) - 0.15) if owner else total_dur
            overlaps_mb = any(min(le, me) - max(ls, ms) > 0.05 for ms, me in mb_windows)
            if overlaps_mb:
                # Try moving earlier before the monumental_behind window within the same shot
                dur_l = min(2.4, max(0.8, le - ls))
                first_ms = min(ms for ms, _ in mb_windows)
                if first_ms - 0.15 - lo >= 0.8:
                    lyr["start_s"] = round(lo, 3)
                    lyr["end_s"] = round(min(first_ms - 0.15, lo + dur_l), 3)
                else:
                    # Suppress competing hero title during behind-subject hero window
                    continue
        filtered.append(lyr)

    # 4. Enforce zero overlap across all primary titles (kinetic_title, monumental_behind, end_card)
    # Priority: end_card > monumental_behind > kinetic_title
    priority = {"end_card": 3, "monumental_behind": 2, "kinetic_title": 1}
    primaries = [l for l in filtered if l.get("type") in PRIMARY_TITLE_TYPES]
    primaries.sort(key=lambda l: (-priority.get(str(l.get("type")), 0), float(l["start_s"])))
    accepted_primaries: list[dict[str, Any]] = []
    drop_ids: set[str] = set()
    for p in primaries:
        ps, pe = float(p["start_s"]), float(p["end_s"])
        collision = next((q for q in accepted_primaries if min(pe, float(q["end_s"])) - max(ps, float(q["start_s"])) > 0.04), None)
        if collision is not None:
            cs, ce = float(collision["start_s"]), float(collision["end_s"])
            owner = _find_best_owning_shot(ps, pe, shots_out)
            lo = (float(owner["timeline_start_s"]) + 0.15) if owner else 0.0
            if ps < cs < pe and cs - 0.12 - lo >= 0.75:
                p["end_s"] = round(cs - 0.12, 3)
                accepted_primaries.append(p)
            else:
                drop_ids.add(str(p.get("id")))
        else:
            accepted_primaries.append(p)

    filtered = [l for l in filtered if str(l.get("id")) not in drop_ids]

    # 5. Stagger non-end-card foreground cards cleanly within their owning shot bounds
    end_cards = [l for l in filtered if l.get("type") == "end_card"]
    ec_start = min((float(ec["start_s"]) for ec in end_cards), default=total_dur + 1.0)
    fg_cards = sorted(
        [l for l in filtered if l.get("z_layer") == "foreground_overlay" and l.get("type") in ("kinetic_title", "glass_card", "emphasis_card", "infographic_panel")],
        key=lambda x: float(x["start_s"]),
    )
    prev_end = -0.25
    drop_fg: set[str] = set()
    for c_lyr in fg_cards:
        owner = _find_best_owning_shot(float(c_lyr["start_s"]), float(c_lyr["end_s"]), shots_out)
        if owner is None:
            drop_fg.add(str(c_lyr.get("id")))
            continue
        lo = float(owner["timeline_start_s"]) + 0.15
        hi = min(float(owner["timeline_end_s"]) - 0.15, ec_start - 0.15)
        dur_c = max(0.8, min(2.8, float(c_lyr["end_s"]) - float(c_lyr["start_s"])))
        s_t = max(lo, float(c_lyr["start_s"]), prev_end + 0.25)
        e_t = min(hi, s_t + dur_c)
        if e_t - s_t < 0.65:
            drop_fg.add(str(c_lyr.get("id")))
            continue
        c_lyr["start_s"] = round(s_t, 3)
        c_lyr["end_s"] = round(e_t, 3)
        prev_end = e_t

    return [l for l in filtered if str(l.get("id")) not in drop_fg]


def _enforce_short_shot_widget_cap(
    layers_out: list[dict[str, Any]],
    shots_out: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Enforce max 1 graphic widget on shots < 3.0s."""
    from .pro_critic import WIDGET_OVERLAY_TYPES

    keep = list(layers_out)
    for sh in shots_out:
        sdur = float(sh["timeline_end_s"]) - float(sh["timeline_start_s"])
        if sdur >= 3.0 or sdur <= 0.1:
            continue
        s0 = float(sh["timeline_start_s"]) + 0.05
        s1 = float(sh["timeline_end_s"]) - 0.05
        active_w = [
            l for l in keep
            if str(l.get("type") or "") in WIDGET_OVERLAY_TYPES
            and str(l.get("type") or "") != "end_card"
            and min(float(l.get("end_s", 0.0)), s1) - max(float(l.get("start_s", 0.0)), s0) > 0.10
        ]
        if len(active_w) > 1:
            prio = {"monumental_behind": 4, "kinetic_title": 3, "subject_callout": 2, "glass_card": 1}
            active_w.sort(key=lambda l: (-prio.get(str(l.get("type")), 0), float(l.get("start_s", 0.0))))
            drop_ids = {str(l.get("id")) for l in active_w[1:]}
            keep = [l for l in keep if str(l.get("id")) not in drop_ids]
    return keep


def _write_vfx_body_report(path: Path, comp: dict[str, Any], render_metrics: Optional[dict[str, Any]] = None) -> None:
    src_report = (render_metrics or {}).get("vfx_body_report")
    if src_report and Path(src_report).is_file():
        data = json.loads(Path(src_report).read_text(encoding="utf-8"))
    else:
        shots = (comp.get("timeline") or {}).get("shots", [])
        data = {
            "version": str((comp.get("meta") or {}).get("version") or ""),
            "shots": [
                {
                    "shot_id": str(sh.get("id") or ""),
                    "pose_peak_window_s": (sh.get("body_fx") or {}).get("pose_peak_window_s"),
                    "body_fx_primary": (sh.get("body_fx") or {}).get("primary", "none"),
                    "body_fx_atmospheric": (sh.get("body_fx") or {}).get("atmospheric", "none"),
                    "matte_provider": "pending_render",
                    "matte_confidence": None,
                    "matte_temporal_iou": None,
                    "matte_fallback_reason": None,
                    "wb_anchor_shot_id": (sh.get("grade_override") or {}).get("wb_anchor_shot_id"),
                    "exposure_gain": (sh.get("grade_override") or {}).get("exposure_gain", 1.0),
                    "wb_delta_ab": (sh.get("grade_override") or {}).get("wb_delta_ab", [0.0, 0.0]),
                    "native_4k_roi_used": bool((sh.get("camera") or {}).get("source_width", 0) > (comp.get("meta") or {}).get("width", 1920) and (sh.get("camera") or {}).get("effective_max_zoom", 1.0) > 1.15),
                    "grain_last_applied": float((comp.get("color_grading") or {}).get("film_grain", 0.0)) > 0.001,
                    "base_stem_cache_hit": False,
                    "final_segment_cache_hit": False,
                }
                for sh in shots
            ],
        }
    staging = path.with_suffix(".tmp")
    staging.write_text(json.dumps(data, indent=2), encoding="utf-8")
    staging.replace(path)


def _shortlist_moments(analyses, brief, width, height, template_id=""):
    atmospheric = template_id in {"cinematic", "documentary", "atmospheric"} or bool(
        re.search(r"\b(ambient|atmospheric|meditative)\b", brief, re.I)
    )
    return rank_clip_windows({
        src.alias: score_windows(src.moment_samples, src.duration_s, src.transcript_words,
                                 src.audio_levels, src.width / max(1, src.height), width / height,
                                 atmospheric=atmospheric, face=src.face_center)
        for src in analyses if src.kind == "video"
    })


def _apply_moment_selection(shots, sources, ranked, brief, is_dialogue):
    by_path = {source.path: source for source in sources}
    used = {}
    report = []
    for idx, shot in enumerate(shots):
        source = by_path[shot["source_path"]]
        original = (shot["source_in_s"], shot["source_out_s"])
        start, end = original
        options = ranked.get(source.alias, [])
        stage = classify_causal_stage(source.vision_summary, shot["role"], prefer_role=True)
        role = tuple(ROLE_DURATION_S)[stage]
        prior = used.setdefault(source.alias, [])
        rejected = []
        available = []
        explicit_hook = idx == 0 and is_cold_open_requested(brief) and stage >= 2
        for w in options:
            interval = (w["in"], w["out"])
            reasons = list(w["penalties"])
            if role not in w["roles"]:
                reasons.append("outside_role_duration_target")
            if any(min(end_, w["out"]) - max(start_, w["in"]) > 0.25 for start_, end_ in prior):
                reasons.append("overlaps_previous_shot")
            elif explicit_hook and w["out"] - w["in"] > 1.2:
                reasons.append("cold_open_duration")
            else:
                available.append(w)
            rejected.append({"in": interval[0], "out": interval[1], "score": w["score"], "reasons": reasons})
        available.sort(key=lambda w: (role not in w["roles"],
                                      abs(w["in"]-start) + abs(w["out"]-end), -w["score"]))
        preserve_dialogue = is_dialogue and bool(source.clean_dialogue_windows) and shot["role"].startswith("beat_")
        chosen = available[0] if available and not preserve_dialogue else None
        if chosen:
            start, end = chosen["in"], chosen["out"]
        spans = word_spans(source.transcript_words)
        if cuts_words(start, end, spans):
            # Favor preserving the spoken word over meeting a duration target.
            start, end = resolve_word_edges(start, end, spans)
        start, end = round(max(0, start), 3), round(min(source.duration_s, end), 3)
        shot["source_in_s"], shot["source_out_s"] = start, end
        prior.append((start, end))
        alternatives = [w for w in options if w is not chosen]
        runner = alternatives[0] if alternatives else None
        report.append({
            "shot_id": shot["id"], "clip": source.alias, "role": role, "chosen": [start, end],
            "adjusted": (start, end) != original, "score": chosen["score"] if chosen else None,
            "signals": chosen["signals"] if chosen else {},
            "penalties": chosen["penalties"] if chosen else {},
            "runner_up": {k: runner[k] for k in ("in", "out", "score", "signals", "penalties")} if runner else None,
            "reject_reasons": [
                {**item, "reasons": [*item["reasons"],
                    "preserve_dialogue" if preserve_dialogue else "lower_editorial_fit"]}
                for item in rejected if (item["in"], item["out"]) != (start, end)
            ],
            "selection_basis": "scored_window" if chosen else (
                "preserved_dialogue" if preserve_dialogue else "no_eligible_scored_window"),
        })
    return report


def _write_clip_selection_report(path, initial, final):
    report = {"role_duration_s": ROLE_DURATION_S, "initial": initial["clip_selection"],
              "final": final["clip_selection"], "final_version": final["meta"]["version"]}
    staging = path.with_suffix(".tmp")
    staging.write_text(json.dumps(report, indent=2), encoding="utf-8")
    staging.replace(path)


def _write_camera_transition_report(path: Path, comp: dict[str, Any]) -> None:
    report = comp.get("camera_transition_plan") or build_camera_transition_report(
        (comp.get("timeline") or {}).get("shots", []),
        version=str((comp.get("meta") or {}).get("version") or ""),
    )
    staging = path.with_suffix(".tmp")
    staging.write_text(json.dumps(report, indent=2), encoding="utf-8")
    staging.replace(path)


def _ground_chapter_copy(
    label: str,
    owner_shot: dict[str, Any] | None,
    by_path: dict[str, Any],
    shot_idx: int = 0,
    brief: str = "",
) -> str:
    """Ground in-shot chapter labels in the actual visual action of the owning shot."""
    if owner_shot is None:
        return str(label or "").strip()
    src = by_path.get(owner_shot.get("source_path", ""))
    vis = str(getattr(src, "vision_summary", "") or "")
    role = str(owner_shot.get("role") or "")
    return ground_chapter_copy(label, vision_summary=vis, role=role, shot_idx=shot_idx, brief=brief)


def _car_pacing_shots(blueprint, sources, beat_grid=None):
    """Lay five narrative beats across continuous source footage without repeating windows."""
    if not sources:
        return blueprint["shots"]
    by_alias = {source.alias: source for source in sources}
    order = list(dict.fromkeys([shot["clip"] for shot in blueprint["shots"] if shot["clip"] in by_alias] + list(by_alias)))
    available = sum(by_alias[alias].duration_s for alias in order)
    total = min(15.0, available)
    # Keep the selected clips in narrative order and share the duration budget
    # proportionally, so a long hero take does not crowd out all detail shots.
    limits = {alias: by_alias[alias].duration_s * total / max(available, 0.01) for alias in order}
    if total < 8.0:
        return blueprint["shots"]
    blueprint_roles = ("hook", "reveal", "beat_drop", "dynamic_pass", "outro")
    fractions = (0.15, 0.30, 0.10, 0.35, 0.10)
    grid = beat_grid or next((source.beat_grid for source in sources if source.beat_grid), {})
    downbeats = list(grid.get("downbeats") or (grid.get("beats") or [])[::4])
    target_drop = total * 0.45
    nearest = min(downbeats, key=lambda beat: abs(float(beat) - target_drop), default=target_drop)
    shift = (float(nearest) - target_drop) / total
    if abs(shift) <= 0.08:
        fractions = (0.15, 0.30 + shift, 0.10, 0.35 - shift, 0.10)
    shot_rows = []
    clip_idx = 0
    source_cursor = 0.0
    for role, fraction in zip(blueprint_roles, fractions):
        remaining = total * fraction
        while remaining > 0.01 and clip_idx < len(order):
            source = by_alias[order[clip_idx]]
            limit = limits[source.alias]
            span = min(remaining, limit - source_cursor)
            if span >= 0.8:
                shot_rows.append({"clip": source.alias, "role": role, "source_in_s": source_cursor,
                                  "source_out_s": source_cursor + span, "speed_mode": "constant",
                                  "zoom_end": 1.0, "track_mode": "none", "transition_in": "cut",
                                  "audio_mode": "bed_only", "sfx_at_start": "none"})
            remaining -= span
            source_cursor += span
            if source_cursor >= limit - 0.01:
                source_cursor = 0.0
                clip_idx += 1
    return shot_rows or blueprint["shots"]


def _compile_blueprint_to_composition(
    bp: dict[str, Any],
    analyses: list[SourceAnalysis],
    *,
    comp_id: str,
    version: str,
    output_mp4: Path,
    width: int = 1920,
    height: int = 1080,
    user_prompt: str = "",
    template_id: str = "",
    voiceover_text: str = "",
    denoise_dialogue: bool = False,
    enable_depth_parallax: bool = False,
    creative_choices: dict[str, Any] | CreativeChoices | None = None,
    visual_archetype: str = "auto",
) -> dict[str, Any]:
    visual_context = " ".join(str(source.vision_summary or "") + " " + " ".join(map(str, source.vision_subjects or []))
                              for source in analyses if source.kind == "video")
    if user_prompt.strip() and visual_context.strip():
        bp = json.loads(json.dumps(bp))
        for key in ("brand_or_subject", "tagline"):
            bp[key] = ground_chapter_copy(bp.get(key, ""), vision_summary=visual_context, brief=user_prompt)
        for graphic in bp["graphics"]:
            if graphic.get("type") in ("kinetic_title", "monumental_behind", "chapter_badge", "subject_callout", "end_card"):
                for key in ("headline", "kicker", "subtext"):
                    graphic[key] = ground_chapter_copy(graphic.get(key, ""), vision_summary=visual_context, brief=user_prompt)
    car_mode = visual_archetype == "car_spatial_vfx"
    choices_for_audio = creative_choices if isinstance(creative_choices, CreativeChoices) else CreativeChoices(**(creative_choices or {}))
    if car_mode:
        bp = json.loads(json.dumps(bp))
        bp["vfx"].update(enable_segmentation=True, enable_ground_plane=False, enable_pose_tracking=False,
                         volumetric_shafts=0.0, atmospheric_particles=0.0)
        bp["letterbox_ratio"] = 1.78
        bp["color_grade"].update(preset="cinematic", temperature=-0.10, contrast=1.15,
                                 saturation=0.98, halation_strength=0.0, film_grain=0.03)
        # The raw action preset ends on footage unless a brand or call to action is explicitly requested.
        card_requested = choices_for_audio.end_card_mode == "on" or (
            choices_for_audio.end_card_mode == "auto" and bool(re.search(r"\b(?:brand|CTA|end card|call to action)\b", user_prompt, re.I)))
        if not card_requested:
            bp["graphics"] = [g for g in bp["graphics"] if g.get("type") != "end_card"]
        elif not any(g.get("type") == "end_card" for g in bp["graphics"]):
            bp["graphics"].append({"type": "end_card", "start_s": 0, "end_s": 2, "zone": "center", "kicker": "", "headline": "", "subtext": "", "metric": ""})
        title = sanitize_overlay_text(bp.get("brand_or_subject"))
        if title and not any(g.get("type") == "monumental_behind" for g in bp["graphics"]):
            duration = sum(float(sh["source_out_s"]) - float(sh["source_in_s"]) for sh in bp["shots"])
            bp["graphics"].append({"type": "monumental_behind", "start_s": duration * 0.15,
                                   "end_s": duration * 0.45, "zone": "center", "kicker": "",
                                   "headline": title, "subtext": "", "metric": ""})
    by_alias = {a.alias: a for a in analyses if a.kind == "video"}
    video_clips = list(by_alias.values())
    by_path = {a.path: a for a in video_clips}
    audio_assets = [a for a in analyses if a.kind == "audio"]
    if car_mode:
        bp["shots"] = _car_pacing_shots(bp, video_clips, next((asset.beat_grid for asset in audio_assets if asset.beat_grid), None))
        anchor_source = next((src for src in video_clips if src.pivot_source == "object" and len(src.pivot_track) >= 3), None)
        bp["vfx"]["enable_object_tracking"] = bool(anchor_source and any(g.get("type") == "subject_callout" for g in bp["graphics"]))
        if bp["vfx"]["enable_object_tracking"]:
            anchor = anchor_source.pivot_track[0]
            bp["vfx"].update(obj_init_x=float(anchor.get("x", .5)), obj_init_y=float(anchor.get("y", .5)))
        else:
            bp["graphics"] = [g for g in bp["graphics"] if g.get("type") != "subject_callout"]
    if choices_for_audio.end_card_mode == "off":
        bp = {**bp, "graphics": [g for g in bp["graphics"] if g.get("type") != "end_card"]}
    ranked = _shortlist_moments(analyses, user_prompt, width, height, template_id)
    is_dialogue = bp["production_type"] == "dialogue_short"

    # Build timeline shots cleanly
    shots_out: list[dict[str, Any]] = []
    sfx_cues: list[dict[str, Any]] = []
    timestamped_decisions: list[dict[str, Any]] = []
    cursor_s = 0.0
    for idx, sh in enumerate(bp["shots"]):
        src = by_alias.get(sh["clip"]) or next(iter(by_alias.values()))
        s_in = max(0.0, min(src.duration_s - 0.8, float(sh["source_in_s"])))
        s_out = max(s_in + 0.8, min(src.duration_s, float(sh["source_out_s"])))
        span = s_out - s_in
        audio_mode = str(sh.get("audio_mode", "bed_only"))
        keep_src_audio = bool(sh["keep_source_audio"]) if "keep_source_audio" in sh else (audio_mode != "bed_only")
        if is_dialogue and keep_src_audio:
            # Keep natural 1.0x speed for dialogue intelligibility
            tl_dur = span
            speed_mode = "constant"
        else:
            tl_dur = max(1.2, span)
            speed_mode = sh["speed_mode"]

        tr_type = sh["transition_in"] if idx > 0 else ("fade_from_black" if sh["transition_in"] == "fade_from_black" else "cut")
        tr_dur = float(sh.get("transition_dur_s", 0.32)) if tr_type != "cut" else 0.0
        if idx > 0 and tr_type != "cut" and tr_dur < 0.15:
            tr_dur = 0.28

        # Overlap on cross-transitions slightly (except fade_from_black / cut / beat_flash_zoom)
        overlap = tr_dur * 0.5 if (idx > 0 and tr_type in ("cross_dissolve", "light_sweep", "angled_mask_wipe", "liquid_glsl", "directional_luma_wipe", "film_halation_glow", "luma_wipe") and tl_dur > tr_dur + 0.8) else 0.0
        tl_start = max(0.0, cursor_s - overlap)
        tl_end = tl_start + tl_dur

        track_mode = str(sh.get("track_mode", "none"))
        face_tr = bool(sh.get("face_track")) or (track_mode == "face")
        obj_tr = bool(sh.get("object_track")) or (track_mode == "object")
        shake_val = float(sh.get("shake_intensity", 0.14 if track_mode in ("shake", "impact") else 0.0))
        impact_t = float(sh.get("shockwave_at_local_s", tl_dur * 0.48 if track_mode == "impact" else -1.0))

        raw_ze = float(sh["zoom_end"])
        default_ze = 1.12 if idx % 2 == 0 else 1.03
        z_end = _clamp(default_ze if raw_ze < 0.96 else raw_ze, 0.98, 1.25)
        raw_zs = sh.get("zoom_start")
        if raw_zs is None or float(raw_zs) < 0.96:
            z_start = 1.02 if idx % 2 == 0 else _clamp(z_end + 0.07, 1.04, 1.18)
        else:
            z_start = _clamp(float(raw_zs), 0.98, 1.25)
        cam: dict[str, Any] = {
            "start_scale": round(z_start, 3),
            "end_scale": round(z_end, 3),
            "start_x": float(sh.get("pan_x_start", -0.015 if idx % 2 == 0 else 0.015)),
            "end_x": float(sh.get("pan_x_end", 0.015 if idx % 2 == 0 else -0.015)),
            "easing": "in_out_cubic",
            "handheld_amp": 0.0014 if bp["production_type"] in ("commercial", "vfx_cinematic") else 0.0,
            "face_track": face_tr,
            "object_track": obj_tr,
        }
        if src.face_center is not None:
            cam["subject_anchor_xy"] = [round(float(src.face_center[0]), 3), round(float(src.face_center[1]), 3)]
        if shake_val > 0.01:
            cam["shake_intensity"] = shake_val
        if impact_t >= 0.0:
            cam["impact_times_local_s"] = [round(impact_t, 3)]

        j_cut_s = float(sh["j_cut_s"]) if "j_cut_s" in sh else (0.32 if audio_mode == "j_cut" else 0.0)
        l_cut_s = float(sh["l_cut_s"]) if "l_cut_s" in sh else (0.38 if audio_mode == "l_cut" else 0.0)
        shot_dict: dict[str, Any] = {
            "id": f"shot_{idx:02d}_{sh['clip']}",
            "role": sh["role"],
            "source_path": src.path,
            "source_in_s": round(s_in, 3),
            "source_out_s": round(s_out, 3),
            "timeline_start_s": round(tl_start, 3),
            "timeline_end_s": round(tl_end, 3),
            "speed_profile": {"mode": speed_mode},
            "camera": cam,
            "transition_in": {"type": tr_type, "duration_s": round(tr_dur, 3)},
            "audio_offset": {
                "keep_source_audio": keep_src_audio,
                "j_cut_lead_s": j_cut_s,
                "l_cut_trail_s": l_cut_s,
                "source_audio_gain_db": 1.5 if keep_src_audio else 0.0,
            },
        }
        if impact_t >= 0.0:
            shot_dict["vfx_effects"] = {"shockwave_at_local_s": round(impact_t, 3)}

        # Automatic shot-to-shot warmth/exposure match if sources differ noticeably
        if abs(src.mean_luma - 0.45) > 0.14 or abs(src.warmth_rb) > 0.08:
            shot_dict["grade_override"] = {
                "exposure_ev": round(max(-0.22, min(0.22, (0.44 - src.mean_luma) * 0.55)), 3),
                "temperature": round(max(-0.18, min(0.18, -src.warmth_rb * 0.45)), 3),
            }

        shot_dict["_sfx_at_start"] = str(sh.get("sfx_at_start") or "none")
        shots_out.append(shot_dict)
        timestamped_decisions.append({
            "time_s": round(tl_start, 2),
            "decision": f"Shot {idx + 1} ({sh['clip']} -> {sh['role']}, {tr_type}, track={track_mode})",
            "why": sh.get("why") or f"Story beat '{sh['role']}' with {speed_mode} curve",
        })
        cursor_s = tl_end

    # Upgrade 1a: Enforce deterministic causal story ordering across all non-dialogue timelines
    if not car_mode and not is_dialogue and len(shots_out) >= 2:
        clip_stage_lookup = {a.path: a.vision_summary for a in video_clips}
        shots_out, causal_reordered = enforce_causal_shot_order(
            shots_out, clip_stage_lookup, user_prompt=user_prompt, max_cold_open_s=1.2
        )
        if causal_reordered:
            cursor_s = _recompute_shot_timeline(shots_out)

    # Commercial craft pacing & clip-coverage guard (3+ clips): prevent sluggish 12s uncut dumps or skipped macro clips
    if not car_mode and not is_dialogue and bp["production_type"] == "commercial" and len(video_clips) >= 3:
        used_paths = {s["source_path"] for s in shots_out}
        missing_clips = [a for a in video_clips if a.path not in used_paths]
        for miss in missing_clips:
            if len(shots_out) >= 6:
                break
            m_mid = _clamp(miss.pose_peak_s if miss.pose_peak_s > 0.5 else miss.duration_s * 0.5, 1.8, max(1.8, miss.duration_s - 1.8))
            m_in = round(max(0.0, m_mid - 1.7), 3)
            m_out = round(min(miss.duration_s, m_in + 3.4), 3)
            ins_pos = max(0, len(shots_out) - 1)
            shots_out.insert(ins_pos, {
                "id": f"shot_add_{miss.alias}",
                "role": "craft_detail",
                "source_path": miss.path,
                "source_in_s": m_in,
                "source_out_s": m_out,
                "timeline_start_s": 0.0,
                "timeline_end_s": m_out - m_in,
                "speed_profile": {"mode": "constant"},
                "camera": {"start_scale": 1.0, "end_scale": 1.05, "start_x": -0.01, "end_x": 0.01, "easing": "glide", "handheld_amp": 0.0, "face_track": False, "object_track": True},
                "transition_in": {"type": "cut", "duration_s": 0.0},
                "audio_offset": {"keep_source_audio": False, "j_cut_lead_s": 0.0, "l_cut_trail_s": 0.0, "source_audio_gain_db": 0.0},
            })
        if missing_clips:
            clip_stage_lookup = {a.path: a.vision_summary for a in video_clips}
            shots_out, _ = enforce_causal_shot_order(
                shots_out, clip_stage_lookup, user_prompt=user_prompt, max_cold_open_s=1.2
            )

        raw_sum = sum(s["timeline_end_s"] - s["timeline_start_s"] for s in shots_out)
        has_short_shot = any((s["source_out_s"] - s["source_in_s"]) < 2.6 for s in shots_out) or ((shots_out[-1]["source_out_s"] - shots_out[-1]["source_in_s"]) < 3.8 if shots_out else False)
        if missing_clips or raw_sum > 20.5 or any((s["source_out_s"] - s["source_in_s"]) > 5.4 for s in shots_out) or has_short_shot:
            c_cur = 0.0
            for s_idx, sh in enumerate(shots_out):
                s_src = by_path.get(sh["source_path"])
                span = sh["source_out_s"] - sh["source_in_s"]
                is_last = (s_idx == len(shots_out) - 1)
                min_span = 3.8 if is_last else 2.7
                max_span = 4.4 if is_last else 3.8
                if s_src is not None and (span > max_span or span < min_span):
                    target_span = min(s_src.duration_s, max(min_span, min(max_span, span)))
                    mid_hint = sh["source_in_s"] + span * 0.55 if span >= 1.5 else (s_src.pose_peak_s if s_src.pose_peak_s > 0.8 else s_src.duration_s * 0.55)
                    center = min(s_src.duration_s - target_span * 0.5, max(target_span * 0.5, mid_hint))
                    sh["source_in_s"] = round(max(0.0, center - target_span * 0.5), 3)
                    sh["source_out_s"] = round(min(s_src.duration_s, sh["source_in_s"] + target_span), 3)
                    span = sh["source_out_s"] - sh["source_in_s"]
                tr_t = sh["transition_in"]["type"]
                tr_d = float(sh["transition_in"].get("duration_s", 0.0))
                ov = tr_d * 0.5 if (s_idx > 0 and tr_t in ("cross_dissolve", "light_sweep", "angled_mask_wipe", "liquid_glsl") and span > tr_d + 0.8) else 0.0
                st_t = max(0.0, c_cur - ov)
                sh["timeline_start_s"] = round(st_t, 3)
                sh["timeline_end_s"] = round(st_t + span, 3)
                c_cur = sh["timeline_end_s"]
            cursor_s = c_cur

    total_dur = round(max(2.5, cursor_s), 3)

    # Dialogue narrative integrity check: preserve all clean spoken beats without chopping (8s) or duplicating (92s)
    dlg_sources = [a for a in analyses if a.kind == "video" and len(a.clean_dialogue_windows) >= 2]
    expected_dlg_dur = sum((w["source_out_s"] - w["source_in_s"]) for a in dlg_sources for w in a.clean_dialogue_windows)
    has_dup_overlap = False
    if len(shots_out) >= 2:
        for i_s in range(len(shots_out)):
            for j_s in range(i_s + 1, len(shots_out)):
                if shots_out[i_s]["source_path"] == shots_out[j_s]["source_path"]:
                    ov_s = min(shots_out[i_s]["source_out_s"], shots_out[j_s]["source_out_s"]) - max(shots_out[i_s]["source_in_s"], shots_out[j_s]["source_in_s"])
                    if ov_s > 2.5:
                        has_dup_overlap = True
                        break
    if is_dialogue and dlg_sources and (any(ranked.values()) or (expected_dlg_dur >= 20.0 and (
        total_dur < expected_dlg_dur * 0.78 or total_dur > expected_dlg_dur * 1.30 or has_dup_overlap
    ))):
        shots_out = []
        sfx_cues = []
        timestamped_decisions = []
        cursor_s = 0.0
        ordered_windows = [(src, window) for src in dlg_sources for window in src.clean_dialogue_windows]
        for w_idx, (dsrc, w_win) in enumerate(ordered_windows):
            win_in = max(0.0, float(w_win["source_in_s"]))
            win_out = min(dsrc.duration_s, float(w_win["source_out_s"]))
            win_dur = max(1.0, win_out - win_in)
            z_a = 1.01 if w_idx % 2 == 0 else 1.10
            z_b = 1.11 if w_idx % 2 == 0 else 1.02
            shots_out.append({
                "id": f"shot_{w_idx:02d}_{dsrc.alias}",
                "role": f"beat_{w_idx + 1:02d}",
                "source_path": dsrc.path,
                "source_in_s": round(win_in, 3),
                "source_out_s": round(win_out, 3),
                "timeline_start_s": round(cursor_s, 3),
                "timeline_end_s": round(cursor_s + win_dur, 3),
                "speed_profile": {"mode": "constant"},
                "camera": {
                    "start_scale": z_a,
                    "end_scale": z_b,
                    "start_x": -0.01 if w_idx % 2 == 0 else 0.01,
                    "end_x": 0.01 if w_idx % 2 == 0 else -0.01,
                    "easing": "in_out_cubic",
                    "handheld_amp": 0.0,
                    "face_track": dsrc.human_fraction > 0.2,
                    "object_track": False,
                },
                "transition_in": {"type": "fade_from_black" if w_idx == 0 else "cut", "duration_s": 0.35 if w_idx == 0 else 0.0},
                "audio_offset": {
                    "keep_source_audio": True,
                    "j_cut_lead_s": 0.25 if w_idx > 0 else 0.0,
                    "l_cut_trail_s": 0.35 if w_idx < len(ordered_windows) - 1 else 0.0,
                    "source_audio_gain_db": 1.5,
                },
            })
            if w_idx in (0, 2, len(ordered_windows) - 1):
                sfx_cues.append({
                    "type": "ui_tick" if w_idx > 0 else "soft_chime",
                    "time_s": round(cursor_s + 0.05, 3),
                    "duration_s": 0.65,
                    "gain_db": -12.0,
                })
            timestamped_decisions.append({
                "time_s": round(cursor_s, 2),
                "decision": f"Dialogue Beat {w_idx + 1} (preserved {win_in:.1f}-{win_out:.1f}s)",
                "why": f"Preserve full narrative meaning: {str(w_win.get('text') or '')[:42]}",
            })
            cursor_s += win_dur
        total_dur = round(max(2.5, cursor_s), 3)

    # Upgrade 1a: Enforce deterministic causal story ordering across all non-dialogue timelines
    if not car_mode and not is_dialogue and len(shots_out) >= 2:
        clip_stage_lookup = {a.path: a.vision_summary for a in video_clips}
        shots_out, causal_reordered = enforce_causal_shot_order(
            shots_out, clip_stage_lookup, user_prompt=user_prompt, max_cold_open_s=1.2
        )
        if causal_reordered:
            total_dur = _recompute_shot_timeline(shots_out)

    # Upgrade 1b: Laplacian variance edge blur trimming (first & last 12-15 frames)
    edge_trimmed = False
    for sh in shots_out:
        s_src = by_path.get(sh["source_path"])
        if car_mode or (s_src and (ranked.get(s_src.alias) or s_src.transcript_words)):
            continue
        new_in, new_out, trim_meta = trim_blurry_shot_edges(
            sh["source_path"],
            sh["source_in_s"],
            sh["source_out_s"],
            edge_frames=14,
            sharpness_drop_ratio=0.40,
            min_duration_s=1.0 if not is_dialogue else 0.85,
            fps_hint=float(s_src.fps if s_src else bp.get("fps", 24.0)),
        )
        if trim_meta.get("trimmed"):
            sh["source_in_s"] = new_in
            sh["source_out_s"] = new_out
            edge_trimmed = True
    if edge_trimmed:
        total_dur = _recompute_shot_timeline(shots_out)

    # Apply scored windows after legacy rough-cut pacing and before overlays/captions.
    selection = [] if car_mode else _apply_moment_selection(shots_out, video_clips, ranked, user_prompt, is_dialogue)
    if any(row.get("adjusted") for row in selection):
        total_dur = _recompute_shot_timeline(shots_out)

    if not car_mode and not is_dialogue and bp["production_type"] == "commercial" and len(shots_out) >= 3:
        first = shots_out[0]
        if not first.get("audio_offset", {}).get("keep_source_audio"):
            first["source_out_s"] = min(first["source_out_s"], first["source_in_s"] + 1.75)
            total_dur = _recompute_shot_timeline(shots_out)

    # Upgrade 2: Dynamic camera motion & J/L audio overlap discipline for shots > 3.5s
    prompt_and_vis = " ".join([user_prompt, str(bp.get("niche") or ""), *(a.vision_summary for a in video_clips)])
    is_fitness_action = not car_mode and ((bp["production_type"] == "vfx_cinematic") or bool(_FITNESS_ACTION_RE.search(prompt_and_vis)))
    emph_tokens = {str(w).strip(".,!?").lower() for w in (bp.get("caption_emphasis_words") or []) if str(w).strip()}
    for idx, sh in enumerate(shots_out):
        tl_dur = float(sh["timeline_end_s"]) - float(sh["timeline_start_s"])
        s_src = by_path.get(sh["source_path"])
        cam = sh.setdefault("camera", {})
        if s_src and s_src.face_center is not None and "subject_anchor_xy" not in cam:
            cam["subject_anchor_xy"] = [round(float(s_src.face_center[0]), 3), round(float(s_src.face_center[1]), 3)]
        if tl_dur <= 3.5:
            continue
        if is_dialogue or (sh.get("audio_offset") or {}).get("keep_source_audio"):
            # Dialogue/interview: 4-8% punch-in on emphasis beats + 0.25-0.5s J/L audio overlaps
            local_beats: list[float] = []
            if s_src and s_src.transcript_words:
                s_in = float(sh["source_in_s"])
                s_out = float(sh["source_out_s"])
                for w in s_src.transcript_words:
                    wt = float(w.get("start", -1.0))
                    txt = str(w.get("word") or w.get("text") or "").strip(".,!?;:")
                    if s_in + 0.35 <= wt <= s_out - 0.35 and (
                        txt.lower() in emph_tokens or any(ch.isdigit() for ch in txt) or (len(txt) >= 7)
                    ):
                        lt = round(wt - s_in, 3)
                        if not local_beats or (lt - local_beats[-1]) >= 2.2:
                            local_beats.append(lt)
            if not local_beats:
                local_beats = [round(tl_dur * 0.45, 3)]
            cam["emphasis_punch_scale"] = float(cam.get("emphasis_punch_scale") or 0.06)
            cam["emphasis_times_local_s"] = local_beats[:4]
            ao = sh.setdefault("audio_offset", {})
            if idx > 0 and float(ao.get("j_cut_lead_s", 0.0)) < 0.25:
                ao["j_cut_lead_s"] = 0.28
            if idx < len(shots_out) - 1 and float(ao.get("l_cut_trail_s", 0.0)) < 0.25:
                ao["l_cut_trail_s"] = 0.36
        elif is_fitness_action:
            # Fitness/action: 12-18% punch-in on peak LK optical flow velocity + selective effort speed ramp
            cam["punch_in_on_flow"] = True
            cam["peak_punch_scale"] = float(_clamp(cam.get("peak_punch_scale") or 0.15, 0.12, 0.18))
            peak_p = 0.50
            if s_src and s_src.pose_peak_s > 0.0:
                span = max(0.2, float(sh["source_out_s"]) - float(sh["source_in_s"]))
                if float(sh["source_in_s"]) <= s_src.pose_peak_s <= float(sh["source_out_s"]):
                    peak_p = _clamp((s_src.pose_peak_s - float(sh["source_in_s"])) / span, 0.18, 0.82)
            cam.setdefault("peak_punch_progress", round(peak_p, 3))
            sp = sh.setdefault("speed_profile", {})
            if sp.get("mode", "constant") == "constant":
                sp["mode"] = "ramp_action_effort"
        else:
            # Commercial/editorial: 3-6% smooth ease-in-out push-in or lateral drift anchored to subject bounds
            z_delta = abs(float(cam.get("end_scale", 1.0)) - float(cam.get("start_scale", 1.0)))
            pan_delta = abs(float(cam.get("end_x", 0.0)) - float(cam.get("start_x", 0.0)))
            if z_delta < 0.03 and pan_delta < 0.008:
                cam["start_scale"] = 1.0
                cam["end_scale"] = 1.05 if idx % 2 == 0 else 1.045
                cam["start_x"] = -0.015 if idx % 2 == 0 else 0.015
                cam["end_x"] = 0.015 if idx % 2 == 0 else -0.015
                cam["easing"] = "in_out_cubic"
                cam.setdefault("subject_anchor_xy", [0.5, 0.45])

    # Phase 2: Subject-anchored virtual camera rig + motivated transitions
    merged_beat_grid = next((a.beat_grid for a in audio_assets if a.beat_grid), None) or next(
        (v.beat_grid for v in video_clips if v.beat_grid), None
    )
    beat_timestamps = sorted({round(float(beat) * float(bp["fps"])) / float(bp["fps"])
                              for beat in (merged_beat_grid or {}).get("beats", [])})
    configure_camera_rig(
        shots_out,
        by_path,
        target_w=width,
        target_h=height,
        fps=float(bp["fps"]),
        template_id=template_id,
        production_type=bp["production_type"],
        beat_grid=merged_beat_grid,
    )
    transition_sfx = plan_motivated_transitions(
        shots_out,
        by_path,
        fps=float(bp["fps"]),
        template_id=template_id,
        production_type=bp["production_type"],
        beat_grid=merged_beat_grid,
    )
    if car_mode:
        for shot in shots_out:
            shot["transition_in"] = {"type": "cut", "duration_s": 0.0}
    for idx_s in range(1, len(shots_out)):
        if (shots_out[idx_s].get("camera") or {}).get("move_type") == "scale_through_cut":
            shots_out[idx_s - 1].setdefault("camera", {})["scale_through_exit"] = True
            shots_out[idx_s].setdefault("camera", {})["scale_through_enter"] = True
    total_dur = _recompute_shot_timeline(shots_out)
    if beat_timestamps and not is_dialogue and not car_mode:
        shots_out, _ = snap_cuts_to_transients(
            shots_out, beat_timestamps, max_snap_s=0.18, min_shot_dur_s=0.8,
            clip_durations={a.path: a.duration_s for a in video_clips},
        )

    for shot in shots_out:
        cam = shot.get("camera") or {}
        if beat_timestamps and cam.get("move_type") == "snap_punch_in":
            shot_start = float(shot["timeline_start_s"])
            local = [beat - shot_start for beat in beat_timestamps if 0 <= beat - shot_start <= 0.32]
            if local:
                cam["punch_frames"] = max(3, round(min(local, key=lambda t: abs(t - 0.2)) * float(bp["fps"])))

    # Phase 3a: Shot-to-shot CIE LAB WB/exposure anchor + Peak Action Window + Restrained Body FX + Climax Slowmo
    shot_lab_rows: list[dict[str, Any]] = []
    for sh in shots_out:
        s_src = by_path.get(sh["source_path"])
        ls = dict(getattr(s_src, "lab_stats", None) or {})
        l_med = float(ls.get("l_med", (getattr(s_src, "mean_luma", 0.45) if s_src else 0.45) * 100.0))
        warmth = float(getattr(s_src, "warmth_rb", 0.0) if s_src else 0.0)
        shot_lab_rows.append({
            "shot_id": sh["id"],
            "role": sh.get("role", ""),
            "l_med": l_med,
            "a_med": float(ls.get("a_med", warmth * 6.0)),
            "b_med": float(ls.get("b_med", warmth * 12.0)),
            "sharp_med": float(ls.get("sharp_med", 100.0)),
            "clipped_mean": float(ls.get("clipped_mean", 0.0)),
        })
    wb_anchor = select_sequence_wb_anchor(shot_lab_rows)

    vfx_cfg = bp["vfx"]
    atmo_pref = (
        "atmospheric_particles" if float(vfx_cfg.get("atmospheric_particles", 0.0)) > 0.01
        else ("volumetric_shafts" if float(vfx_cfg.get("volumetric_shafts", 0.0)) > 0.01
              else ("anamorphic_streak" if float(vfx_cfg.get("anamorphic_streak", 0.0)) > 0.01 else "none"))
    )
    peak_windows_by_shot: dict[str, dict[str, Any]] = {}
    for idx_s, sh in enumerate(shots_out):
        s_src = by_path.get(sh["source_path"])
        s_in = float(sh["source_in_s"])
        s_out = float(sh["source_out_s"])
        tl_dur = max(0.5, float(sh["timeline_end_s"]) - float(sh["timeline_start_s"]))
        # Apply bounded pre-LUT WB/exposure matching while preserving moody dark shots
        is_moody = bool(s_src and s_src.mean_luma < 0.30)
        lab_corr = compute_shot_lab_correction(shot_lab_rows[idx_s], wb_anchor, is_moody=is_moody)
        g_ov = dict(sh.get("grade_override") or {})
        g_ov.update(lab_corr)
        sh["grade_override"] = g_ov

        # Peak action window from pose velocity curve (avoiding late trailing frames)
        vel_curve = list(getattr(s_src, "pose_velocity_curve", None) or [])
        sub_curve = [
            {**pt, "t": round(float(pt["t"]) - s_in, 3)}
            for pt in vel_curve
            if s_in <= float(pt.get("t", -1.0)) <= s_out
        ]
        peak_win = select_peak_action_window(sub_curve, s_out - s_in) if sub_curve else (
            {
                "start_s": round(max(0.0, float((s_src.pose_peak_window or {}).get("start_s", s_in + tl_dur * 0.2)) - s_in), 3),
                "end_s": round(min(tl_dur, max(0.8, float((s_src.pose_peak_window or {}).get("end_s", s_in + tl_dur * 0.7)) - s_in)), 3),
                "peak_t_s": round(max(0.1, min(tl_dur - 0.1, float((s_src.pose_peak_window or {}).get("peak_t_s", s_in + tl_dur * 0.45)) - s_in)), 3),
                "peak_velocity": float((s_src.pose_peak_window or {}).get("peak_velocity", 0.0)),
            }
            if (s_src and getattr(s_src, "pose_peak_window", None))
            else select_peak_action_window([], tl_dur)
        )
        peak_windows_by_shot[sh["id"]] = peak_win

        # Lock shockwaves / impact beats onto the peak action timestamp
        peak_t_local = float(peak_win.get("peak_t_s", tl_dur * 0.45))
        if (sh.get("vfx_effects") or {}).get("shockwave_at_local_s") is not None:
            sh["vfx_effects"]["shockwave_at_local_s"] = round(peak_t_local, 3)
        if (sh.get("camera") or {}).get("impact_times_local_s"):
            sh["camera"]["impact_times_local_s"] = [round(peak_t_local, 3)]
        if (sh.get("camera") or {}).get("punch_in_on_flow"):
            sh["camera"]["peak_punch_progress"] = round(max(0.15, min(0.85, peak_t_local / max(0.2, tl_dur))), 3)

        # Climax 1.0x -> 0.45x -> 1.0x slowmo ramp gated on FPS >= 24 and low motion blur
        role_l = str(sh.get("role") or "").lower()
        src_fps = float(getattr(s_src, "fps", 24.0) or 24.0)
        flow_handheld = bool((getattr(s_src, "optical_flow_summary", None) or {}).get("handheld_strong"))
        sharp_ok = float(shot_lab_rows[idx_s]["sharp_med"]) >= 35.0
        if (any(k in role_l for k in ("climax", "lockout", "peak")) and not is_dialogue
                and src_fps >= 24.0 and sharp_ok and not flow_handheld):
            sh["speed_profile"] = {"mode": "ramp_climax_slowmo", "min_speed": 0.45, "max_speed": 1.0}

        # Restrained body FX (max 1 primary + 1 atmospheric per shot)
        has_human = bool(s_src and s_src.human_fraction >= 0.25) or bool(vfx_cfg.get("enable_segmentation")) or bool(vfx_cfg.get("enable_pose_tracking"))
        if not car_mode and has_human and (bp["production_type"] == "vfx_cinematic" or is_fitness_action):
            if any(k in role_l for k in ("climax", "lockout", "peak")):
                cand_primary = "ghost_motion_trail" if float(peak_win.get("peak_velocity", 0.0)) > 0.45 else "key_light_rim_wrap"
            elif any(k in role_l for k in ("drive", "process", "squat")):
                cand_primary = "subject_spotlight"
            elif any(k in role_l for k in ("reveal", "hero", "finish")):
                cand_primary = "contour_outline"
            else:
                cand_primary = "key_light_rim_wrap" if idx_s % 2 == 0 else "none"
            pri_fx, atm_fx = enforce_body_fx_cap(cand_primary, atmo_pref)
            act_joint = str((sub_curve[0].get("active_joint") if sub_curve else "right_wrist") or "right_wrist")
            sh["body_fx"] = {
                "primary": pri_fx,
                "atmospheric": atm_fx,
                "pose_peak_window_s": [
                    round(float(sh["timeline_start_s"]) + float(peak_win["start_s"]), 3),
                    round(float(sh["timeline_start_s"]) + float(peak_win["end_s"]), 3),
                ],
                "peak_t_local_s": round(peak_t_local, 3),
                "callout_joint": act_joint,
                "stat_text": f"{round(float(peak_win.get('peak_velocity', 0.0)) * 100, 1)} U/S",
                "label": role_l.upper()[:16] or "PEAK VELOCITY",
            }
        else:
            pri_fx, atm_fx = enforce_body_fx_cap("none", atmo_pref if float(vfx_cfg.get("volumetric_shafts", 0.0)) > 0.01 else "none")
            sh["body_fx"] = {
                "primary": pri_fx,
                "atmospheric": atm_fx,
                "pose_peak_window_s": [round(float(sh["timeline_start_s"]), 3), round(float(sh["timeline_end_s"]), 3)],
                "peak_t_local_s": round(peak_t_local, 3),
            }

    pal = dict(bp["palette"])
    primary_bg = pal.get("primary", "#0c0a09")
    if _hex_luma(pal.get("ink", "")) < 0.70 or wcag_contrast_ratio(pal.get("ink", "#000000"), primary_bg) < 4.5:
        pal["ink"] = "#f7f2ea"
    if _hex_luma(pal.get("accent", "")) < 0.35 or wcag_contrast_ratio(pal.get("accent", "#000000"), primary_bg) < 3.0:
        pal["accent"] = "#e0a964"
    if (wcag_contrast_ratio(pal["ink"], primary_bg) < 4.5
            or wcag_contrast_ratio(pal["accent"], primary_bg) < 3.0):
        pal["surface"] = "#111318"
    else:
        pal["surface"] = primary_bg
    family = " ".join(str(bp.get(key, "")) for key in ("production_type", "niche", "art_style"))
    eff_archetype = str(visual_archetype or os.environ.get("LEAFRAY_VISUAL_ARCHETYPE", "auto") or "auto")
    tokens = design_tokens(
        pal, family, bp["display_font"], bp.get("motion_ease", "softLand"),
        template_id=template_id, visual_archetype=eff_archetype, prompt=user_prompt,
    )
    pal["primary"] = tokens["primary"]
    pal["accent"] = tokens["accent"]
    pal["surface"] = tokens["surface_dark"]
    pal["ink"] = tokens["surface_light"]

    # Build graphics layers
    layers_out: list[dict[str, Any]] = []
    vfx_cfg = bp["vfx"]
    for idx, g in enumerate(bp["graphics"]):
        g_start = max(0.0, min(total_dur - 0.6, float(g["start_s"])))
        g_end = max(g_start + 0.6, min(total_dur, float(g["end_s"])))
        gtype = g["type"]
        z_layer = "behind_subject" if gtype == "monumental_behind" else "foreground_overlay"
        zone = g["zone"]
        content: dict[str, Any] = {}

        if gtype == "kinetic_title":
            hl = _clean_copy(g["headline"])
            words = hl.split()
            mid = max(1, len(words) // 2)
            lines = [" ".join(words[:mid]), " ".join(words[mid:])] if len(words) >= 2 else [hl]
            align = "right" if "right" in zone else ("center" if zone == "center" else "left")
            content = {
                "align": align,
                "eyebrow": _clean_copy(g["kicker"]),
                "lines": [ln.upper() for ln in lines if ln],
                "accent_line": len(lines) - 1,
                "font_size": 116 if width >= height else 74,
                "subtitle": _clean_copy(g["subtext"]),
            }
        elif gtype == "glass_card":
            is_right = "right" in zone
            is_top = "top" in zone
            metric_fallback = (_clean_copy(g["headline"]) or _clean_copy(g["kicker"]) or "DETAIL").split()[0]
            clean_met = _clean_metric(g.get("metric", ""), metric_fallback.upper()[:12])
            raw_pct = g.get("bar_pct")
            if raw_pct is None:
                import re as _re
                m_pct = _re.search(r"(\d{1,3})\s*%", clean_met)
                raw_pct = min(100, max(20, int(m_pct.group(1)))) if m_pct else 88
            content = {
                "width_px": 465 if width >= height else 420,
                "kicker": _clean_copy(g["kicker"]),
                "metric": clean_met,
                "desc": _clean_copy(g["subtext"]),
                "bar_pct": int(raw_pct) if int(raw_pct) > 0 else 86,
            }
            if is_right:
                content["right_px"] = 95
            else:
                content["x_px"] = 105
            if is_top:
                content["y_px"] = 110
            else:
                content["bottom_px"] = 120
        elif gtype == "monumental_behind":
            txt = _clean_copy(g["headline"]).upper()
            content = {
                "text": txt,
                "subtext": _clean_copy(g["subtext"] or g["kicker"]),
                "font_size": min(280, max(48, int(width * (768/1080 if height > width else 0.86) / max(1, len(txt) * 0.74)))),
                "bottom_pad_px": round(height * 672/1920) if height > width else 250,
            }
        elif gtype == "subject_callout":
            owner = _find_best_owning_shot(g_start, g_end, shots_out)
            if owner is not None:
                pw = peak_windows_by_shot.get(owner["id"])
                if pw:
                    sh_s = float(owner["timeline_start_s"])
                    sh_e = float(owner["timeline_end_s"])
                    g_start = max(sh_s + 0.15, min(sh_e - 0.85, sh_s + float(pw["start_s"])))
                    g_end = min(sh_e - 0.15, max(g_start + 0.65, sh_s + float(pw["end_s"])))
            content = {
                "track_mode": "object" if vfx_cfg["enable_object_tracking"] and not vfx_cfg["enable_pose_tracking"] else "pose",
                "joint": (owner.get("body_fx") or {}).get("callout_joint", "right_wrist") if owner else "right_wrist",
                "label": _clean_copy(g["kicker"] or g["headline"]),
                "static_value": _clean_metric(g.get("metric", ""), "LOCKED"),
                "tokens": tokens,
            }
        elif gtype == "chapter_badge":
            owner = _find_best_owning_shot(g_start, g_end, shots_out)
            owner_idx = shots_out.index(owner) if owner in shots_out else 0
            ch_tok = tokens.get("inShotChapter") or {}
            anchor = ch_tok.get("anchor", "bottom-left")
            zone = "bottom_left" if "bottom" in anchor else ("top_left" if "left" in zone else "top_right")
            grounded_label = _ground_chapter_copy(
                _clean_copy(g["headline"] or g["kicker"]), owner, by_path, owner_idx, user_prompt,
            )
            content = {
                "align": anchor,
                "code": _clean_metric(g.get("metric", ""), f"{idx + 1:02d}"),
                "label": grounded_label,
                "containerStyle": ch_tok.get("containerStyle", "none"),
                "tokens": tokens,
            }
        elif gtype == "emphasis_card":
            content = {
                "kicker": _clean_copy(g["kicker"]),
                "headline": _clean_copy(g["headline"]),
                "detail": _clean_copy(g["subtext"]),
                "width_px": 460,
                "top_px": 105 if "top" in zone else None,
                "bottom_px": 165 if "bottom" in zone else None,
                "left_px": 84 if "left" in zone else None,
                "right_px": 84 if "left" not in zone else None,
            }
            content = {k: v for k, v in content.items() if v is not None}
        elif gtype == "infographic_panel":
            raw_pct = g.get("bar_pct")
            if raw_pct is None:
                import re as _re
                m_pct = _re.search(r"(\d{1,3})", str(g.get("metric") or ""))
                raw_pct = min(100, max(15, int(m_pct.group(1)))) if m_pct else 78
            content = {
                "kicker": g["kicker"] or "TELEMETRY",
                "title": g["headline"],
                "bars": [
                    {"label": g["subtext"][:28] or "PERFORMANCE", "value_text": g["metric"] or "100%", "value_pct": max(15, int(raw_pct) or 78)},
                ],
                "right_px": 84,
                "top_px": 110,
                "width_px": 465,
                "tokens": tokens,
            }
        elif gtype == "threejs_shader":
            content = {"intensity": 0.42, "show_rings": False, "style": "kinetic_grid" if bp["production_type"] == "vfx_cinematic" else "warm_sweep"}
        elif gtype == "threejs_3d_object":
            content = {"geometry": "sculpt_pedestal" if bp["production_type"] == "commercial" else "orbital_rings", "x_norm": 0.85, "y_norm": 0.24, "scale": 0.65}
        elif gtype == "webgl_fluid":
            content = {"intensity": 0.28, "secondary_color": bp["palette"].get("secondary", "#1e3a5f")}
        elif gtype == "quarks_vfx":
            content = {"emitter": "cone" if bp["production_type"] == "vfx_cinematic" else "sphere", "rate": 36, "x_norm": 0.5, "y_norm": 0.62, "color": tokens["accent"], "tokens": tokens}
        elif gtype == "spark_splat":
            content = {"color": bp["palette"].get("accent", "#e0a964")}
        elif gtype in ("anatomy_reveal", "teardown_cutaway"):
            content = {
                "kicker": _clean_copy(g["kicker"]) or ("SUBSYSTEM CUTAWAY" if gtype == "teardown_cutaway" else "ANATOMY"),
                "headline": _clean_copy(g["headline"]) or "PRECISION BUILD",
                "subtext": _clean_copy(g["subtext"]),
                "right_px": 84 if "right" in zone else None,
                "left_px": 84 if "left" in zone else None,
                "top_px": 110 if "top" in zone else None,
                "bottom_px": 140 if "bottom" in zone else None,
            }
            content = {k: v for k, v in content.items() if v is not None}
        elif gtype == "vector_math_diagram":
            pts = None
            content = build_parametric_svg_spec(
                kind="damped_spring" if bp["production_type"] == "vfx_cinematic" else "velocity_curve",
                title=_clean_copy(g["headline"]) or "MOTION TRAJECTORY",
                kicker=_clean_copy(g["kicker"]) or "VECTOR ANALYSIS",
                caption=_clean_copy(g["subtext"]),
                points=pts,
                tokens=tokens,
            )
            content["right_px" if "left" not in zone else "left_px"] = 84
            content["top_px" if "bottom" not in zone else "bottom_px"] = 115
        elif gtype == "lottie_animation":
            content = {"size_px": 148, "right_px": 72 if "left" not in zone else None, "left_px": 72 if "left" in zone else None, "top_px": 92 if "bottom" not in zone else None, "bottom_px": 120 if "bottom" in zone else None}
            content = {k: v for k, v in content.items() if v is not None}
        elif gtype == "lip_sync_overlay":
            all_visemes = [c for src in analyses for c in (src.lip_sync_cues or [])]
            content = {"label": _clean_copy(g["kicker"]) or "VOICE SYNC", "cues": all_visemes[:120], "left_px": 76, "top_px": 96}
        elif gtype == "art_style_overlay":
            content = {"style": bp.get("art_style", "kinetic_hud")}
        elif gtype == "end_card":
            g_end = total_dur
            # Preserve >=1.85s of un-occluded hero reveal shot before end_card enters, and cap end_card <=2.35s
            last_shot_start = float(shots_out[-1]["timeline_start_s"]) if shots_out else 0.0
            last_dur = max(0.0, total_dur - last_shot_start)
            ec_len = min(2.35, max(1.75, g_end - g_start))
            min_hero_end = (last_shot_start + min(1.85, max(1.15, last_dur * 0.48))) if last_dur >= 2.2 else max(0.0, total_dur - 1.8)
            g_start = max(min_hero_end, min(total_dur - 1.65, total_dur - ec_len))
            content = {
                "brand": _clean_copy(bp["brand_or_subject"]),
                "tagline": _clean_copy(bp["tagline"]),
                "intensity": 0.78,
                "show_rings": False,
            }

        layers_out.append({
            "id": f"lyr_{idx:02d}_{gtype}",
            "type": gtype,
            "start_s": round(g_start, 3),
            "end_s": round(g_end, 3),
            "z_layer": z_layer,
            "content": {**content, "preferred_zone": zone},
        })
        graphic_copy = _clean_copy(g.get("headline") or g.get("kicker"))
        if graphic_copy:
            timestamped_decisions.append({
                "time_s": round(g_start, 2),
                "decision": f"Graphic '{gtype}' ({graphic_copy})",
                "why": _clean_copy(g.get("why")) or f"{zone} emphasis for '{graphic_copy}'",
            })

    if re.search(r"\bchapter[ _-]+badge\b", user_prompt, re.IGNORECASE) and not any(
        layer["type"] == "chapter_badge" for layer in layers_out
    ):
        opening = next((layer for layer in layers_out if layer["type"] == "kinetic_title"), None)
        if opening is not None:
            content = opening["content"]
            raw_lbl = " ".join(content.get("lines") or []) or bp["brand_or_subject"]
            owner = _find_best_owning_shot(opening["start_s"], opening["end_s"], shots_out)
            owner_idx = shots_out.index(owner) if owner in shots_out else 0
            ch_tok = tokens.get("inShotChapter") or {}
            opening.update(type="chapter_badge", content={
                "label": _ground_chapter_copy(raw_lbl, owner, by_path, owner_idx, user_prompt),
                "code": "01",
                "preferred_zone": "bottom_left" if "bottom" in str(ch_tok.get("anchor", "bottom-left")) else content.get("preferred_zone", "bottom_left"),
                "align": ch_tok.get("anchor", "bottom-left"),
                "containerStyle": ch_tok.get("containerStyle", "none"),
            })

    # Add perspective ground telemetry ONLY when explicitly allowed by niche/template
    _sports_disallowed_tpl = {"commercial-ads", "restaurant-food", "cinematic", "documentary", "podcast"}
    _sports_prompt_hit = bool(re.search(
        r"\b(sport|sports|fitness|workout|athlete|basketball|soccer|running|sprint|hud|telemetry|joint_callout)\b",
        str(user_prompt or ""),
        re.IGNORECASE,
    ))
    sports_hud_allowed = (
        template_id == "high-energy-motion"
        or (_sports_prompt_hit and template_id not in _sports_disallowed_tpl)
        or (bp["production_type"] == "vfx_cinematic" and template_id not in _sports_disallowed_tpl and _sports_prompt_hit)
    )
    if vfx_cfg["enable_ground_plane"] and sports_hud_allowed:
        layers_out.append({
            "id": "ground_telemetry_plane",
            "type": "ground_telemetry",
            "start_s": 0.25,
            "end_s": max(0.8, total_dur - 0.3),
            "z_layer": "ground_plane",
            "content": {"label": _clean_copy(vfx_cfg["ground_label"]) or "KINETIC TRACK", "tokens": tokens},
        })

    # Ensure commercial / brand edits always land with a crisp closing end_card
    if not car_mode and choices_for_audio.end_card_mode != "off" and not any(l.get("type") == "end_card" for l in layers_out) and (
        bp["production_type"] == "commercial" or template_id in ("commercial-ads", "restaurant-food", "personal-branding")
    ):
        ec_len = 1.50
        ec_start = round(max(0.0, total_dur - ec_len), 3)
        layers_out.append({
            "id": f"lyr_{len(layers_out):02d}_end_card",
            "type": "end_card",
            "start_s": ec_start,
            "end_s": round(total_dur, 3),
            "z_layer": "foreground_overlay",
            "content": {
                "brand": _clean_copy(bp.get("brand_or_subject") or ""),
                "tagline": _clean_copy(bp.get("tagline") or ""),
                "intensity": 0.85,
                "show_rings": False,
                "preferred_zone": "center",
            },
        })

    # Map synchronized Whisper word-level captions ONLY when real spoken words exist (>= 2 clean words)
    all_words = [word for src in video_clips for word in src.transcript_words]
    clean_spoken_words = [
        w for w in all_words
        if len(re.sub(r"[^A-Za-z0-9\u0900-\u097F]", "", str(w.get("text") or w.get("word") or ""))) >= 1
    ]
    if bp.get("dialogue_captions_enabled") and len(clean_spoken_words) >= 2:
        cues = build_timeline_captions(clean_spoken_words, shots_out, words_by_path={a.path: a.transcript_words for a in video_clips})
        if cues:
            emp_words = list(bp.get("caption_emphasis_words") or [])
            if not emp_words:
                emp_words = [
                    str(w.get("word") or w.get("text") or "").strip(".,!?")
                    for w in clean_spoken_words
                    if any(ch.isdigit() for ch in str(w.get("word") or w.get("text") or ""))
                ][:6]
            cap_start = max(0.0, min(float(c.get("start_s", 0.0)) for c in cues) - 0.05)
            cap_end = min(total_dur, max(float(c.get("end_s", total_dur)) for c in cues) + 0.10)
            if cap_end - cap_start >= 0.35:
                layers_out.append({
                    "id": "broadcast_captions",
                    "type": "caption_track",
                    "start_s": round(cap_start, 3),
                    "end_s": round(cap_end, 3),
                    "z_layer": "foreground_overlay",
                    "content": {
                        "cues": cues,
                        "emphasis_words": emp_words,
                    },
                })

    # Build color grading config (clamping out-of-range AI floats defensively)
    cg = bp["color_grade"]
    lut_file = "" if cg["lut_filename"] == "none" else str(LOCAL_LUTS_DIR / cg["lut_filename"])
    raw_con = float(cg["contrast"])
    raw_sat = float(cg["saturation"])
    con_val = (1.0 + max(0.05, raw_con)) if raw_con < 0.75 else raw_con
    sat_val = (1.0 + max(0.02, raw_sat)) if raw_sat < 0.55 else raw_sat
    color_cfg = {
        "preset": cg["preset"],
        "auto_exposure_wb": 0.25,
        "exposure_ev": round(_clamp(cg["exposure_ev"], -0.38, 0.42), 3),
        "contrast": round(_clamp(con_val, 0.95, 1.32), 3),
        "saturation": round(_clamp(sat_val, 0.82, 1.22), 3),
        "temperature": round(_clamp(cg["temperature"], -0.25, 0.25), 3),
        "highlight_rolloff": float(cg.get("highlight_rolloff", 0.48)),
        "skin_tone_protection": float(cg.get("skin_tone_protection", 0.72)),
        "halation_strength": round(_clamp(cg["halation_strength"], 0.0, 0.40), 3),
        "vignette_strength": float(cg.get("vignette_strength", 0.26)),
        "film_grain": float(cg.get("film_grain", 0.08)),
        "lut_path": lut_file,
        "lut_intensity": float(cg.get("lut_intensity", 0.42)) if lut_file else 0.0,
    }

    pct = choices_for_audio.original_audio_pct
    if pct is not None:
        for shot in shots_out:
            src = by_path.get(shot["source_path"])
            shot["audio_offset"]["keep_source_audio"] = bool(pct and src and src.has_audio)
            shot["audio_offset"]["source_audio_gain_db"] = 40.0 * math.log10(pct / 100.0) if pct else -120.0
    # Build audio config
    au = bp["audio"]
    raw_bpm = float(au["bpm"])
    bpm_val = _clamp(96.0 if raw_bpm < 70.0 else raw_bpm, 76.0, 145.0)
    room_tone_path = str(audio_assets[0].path) if (au.get("use_room_tone") and audio_assets) else ""
    music_style = str(au["music_style"])
    root_hz = float(au.get("root_hz", 110.0))

    # Upgrade 1c: 22 kHz mono spectral-flux onset envelope on music bed + +/-180 ms cut snapping
    if (not car_mode and len(shots_out) >= 2 and music_style != "none"
            and not any(ranked.values()) and not any(a.transcript_words for a in video_clips)):
        try:
            from .sound_engine import SR as SOUND_SR, synth_music_bed

            bed_samples = synth_music_bed(min(total_dur + 0.5, 90.0), music_style, bpm=round(bpm_val, 1), root_hz=root_hz)
            onset_info = compute_music_bed_onsets(bed_samples, sr=SOUND_SR, target_sr=22050)
            transients = onset_info.get("transients_s") or []
            if transients:
                clip_durs = {a.path: a.duration_s for a in video_clips}
                shots_out, _snaps = snap_cuts_to_transients(
                    shots_out, transients, max_snap_s=0.180, min_shot_dur_s=0.80, clip_durations=clip_durs
                )
                total_dur = round(max(2.5, float(shots_out[-1]["timeline_end_s"])), 3)
        except Exception:
            pass

    for previous, current in zip(shots_out, shots_out[1:]):
        if ((previous.get("audio_offset") or {}).get("keep_source_audio")
                and (current.get("audio_offset") or {}).get("keep_source_audio")
                and current.get("transition_in", {}).get("type", "cut") != "cut"):
            previous["audio_offset"]["l_cut_trail_s"] = max(0.15, previous["audio_offset"].get("l_cut_trail_s", 0))
            current["audio_offset"]["j_cut_lead_s"] = max(0.15, current["audio_offset"].get("j_cut_lead_s", 0))
    for shot in shots_out:
        source = by_path[shot["source_path"]]
        offsets = shot["audio_offset"]
        if offsets.get("keep_source_audio"):
            start, end = shot["source_in_s"], shot["source_out_s"]
            audio_in, audio_out = resolve_word_edges(
                max(0, start - offsets["j_cut_lead_s"]), min(source.duration_s, end + offsets["l_cut_trail_s"]),
                word_spans(source.transcript_words),
            )
            offsets["j_cut_lead_s"] = round(max(0, start - audio_in), 3)
            offsets["l_cut_trail_s"] = round(max(0, audio_out - end), 3)

    # Rebuild SFX cues aligned to final snapped shot start timestamps
    if not sfx_cues:
        for idx_s, sh in enumerate(shots_out):
            sfx_type = str(sh.pop("_sfx_at_start", "none") or "none")
            if sfx_type != "none":
                sfx_cues.append({
                    "type": sfx_type,
                    "time_s": round(max(0.0, float(sh["timeline_start_s"]) + (0.05 if idx_s == 0 else -0.06)), 3),
                    "duration_s": 0.9 if sfx_type != "riser" else 1.4,
                    "gain_db": -6.5,
                })
    else:
        for sh in shots_out:
            sh.pop("_sfx_at_start", None)
    for tsfx in transition_sfx:
        if not any(abs(float(c.get("time_s", -99.0)) - float(tsfx["time_s"])) < 0.12 for c in sfx_cues):
            sfx_cues.append(tsfx)

    audio_cfg = {
        "master_lufs": -14.0,
        "music_bed": {
            "style": music_style,
            "bpm": round(bpm_val, 1),
            "root_hz": root_hz,
            "gain_db": round(_clamp(au["music_gain_db"], -17.5, -7.5), 2),
            "room_tone_path": room_tone_path,
            "room_tone_gain_db": -14.5 if room_tone_path else -40.0,
        },
        "dialogue_processing": {
            "enabled": any(sh["audio_offset"]["keep_source_audio"] for sh in shots_out),
            "ducking_db": float(au.get("ducking_db", -10.5)),
            "hpf_hz": 85.0,
            "presence_db": 2.5,
        },
        "denoise_dialogue": bool(denoise_dialogue),
        "voiceover_text": str(voiceover_text or "").strip(),
        "sfx_cues": sfx_cues,
    }

    needs_seg = bool(vfx_cfg["enable_segmentation"]) and (
        bp["production_type"] == "vfx_cinematic" or any(l["type"] == "monumental_behind" for l in layers_out)
    )
    has_flow_punch = any(bool((sh.get("camera") or {}).get("punch_in_on_flow")) for sh in shots_out)
    vfx_out = {
        "enabled": bool(enable_depth_parallax or needs_seg or vfx_cfg["enable_pose_tracking"] or vfx_cfg["enable_object_tracking"] or has_flow_punch or vfx_cfg["enable_ground_plane"] or float(vfx_cfg["volumetric_shafts"]) > 0.01 or float(vfx_cfg["atmospheric_particles"]) > 0.01),
        "enable_depth_parallax": bool(enable_depth_parallax),
        "segmentation": {
            "model_path": str(MODELS_DIR / "selfie_segmenter.tflite"),
            "threshold": float(vfx_cfg.get("seg_threshold", 0.52)),
            "temporal_alpha": 0.75,
            "edge_feather_px": 7,
        } if needs_seg else None,
        "pose_tracking": {
            "enabled": bool(vfx_cfg["enable_pose_tracking"]),
            "model_path": str(MODELS_DIR / "pose_landmarker_lite.task"),
            "callout_joints": ["right_wrist", "left_wrist"],
        },
        "object_tracking": {
            "enabled": bool(vfx_cfg["enable_object_tracking"]),
            "init_xy_norm": [float(vfx_cfg.get("obj_init_x", 0.5)), float(vfx_cfg.get("obj_init_y", 0.5))],
            "start_s": 0.0,
            "end_s": total_dur,
            "smoothing_alpha": 0.28,
        },
        "perspective_plane": {
            "enabled": bool(vfx_cfg["enable_ground_plane"] and sports_hud_allowed),
            "dst_quad_norm": [[0.0, 0.72], [1.0, 0.78], [1.0, 1.00], [0.0, 0.94]],
            "opacity": 0.76,
            "blend_mode": "screen",
        },
        "lighting_integration": {
            "ambient_tint_strength": 0.35,
            "contact_shadow_strength": 0.60,
            "rim_light_boost": round(_clamp(vfx_cfg["rim_light_boost"], 0.0, 0.85), 3),
            "volumetric_shafts": round(_clamp(vfx_cfg["volumetric_shafts"], 0.0, 0.45), 3),
            "anamorphic_streak": round(_clamp(vfx_cfg.get("anamorphic_streak", float(vfx_cfg["volumetric_shafts"]) * 0.6), 0.0, 0.35), 3),
            "atmospheric_particles": round(_clamp(vfx_cfg["atmospheric_particles"], 0.0, 0.75), 3),
        },
    }
    if vfx_out["segmentation"] is None:
        del vfx_out["segmentation"]

    timestamped_decisions.sort(key=lambda d: d["time_s"])
    glossary = copy_glossary(user_prompt)
    copy_issues = validate_copy(layers_out, glossary)
    enforce_copy(layers_out, glossary)
    layers_out = [layer for layer in layers_out
                  if template_allows_overlay(template_id, layer["type"], bp["production_type"])
                  or (car_mode and layer["type"] == "subject_callout" and vfx_cfg["enable_object_tracking"])]
    if not template_allows_overlay(template_id, "ground_telemetry", bp["production_type"]):
        for shot in shots_out:
            if (shot.get("body_fx") or {}).get("primary") == "joint_callout_leader":
                shot["body_fx"]["primary"] = "none"
    layers_out = _enforce_graphics_discipline(layers_out, shots_out, total_dur, analyses)
    layers_out = _enforce_short_shot_widget_cap(layers_out, shots_out)
    from .editorial_graphics import sanitize_overlay_layers
    layers_out = sanitize_overlay_layers(layers_out)
    if beat_timestamps:
        for layer in layers_out:
            if layer["type"] in ("kinetic_title", "chapter_badge", "emphasis_card"):
                start = layer["start_s"]
                beat = min(beat_timestamps, key=lambda t: abs(t - start))
                owner = _find_best_owning_shot(start, layer["end_s"], shots_out)
                if owner and abs(beat - start) <= 0.15 and owner["timeline_start_s"] <= beat < layer["end_s"]:
                    layer["start_s"] = beat
    layers_out, timing_rejects = schedule_kinetic_layers(layers_out, shots_out, float(bp["fps"]))
    if not car_mode and choices_for_audio.end_card_mode != "off" and (bp["production_type"] == "commercial" or template_id in ("commercial-ads", "restaurant-food", "personal-branding")):
        layers_out = ensure_closing_card(layers_out, bp, total_dur, float(bp["fps"]))
        if layers_out and layers_out[-1]["type"] == "end_card":
            closing = layers_out[-1]
            for layer in layers_out[:-1]:
                if layer["end_s"] > closing["start_s"] and layer["start_s"] < closing["start_s"]:
                    layer["end_s"] = closing["start_s"]
            layers_out = [layer for layer in layers_out if layer is closing or layer["start_s"] < closing["start_s"]]
    if os.environ.get("LEAFRAY_BOLLYWOOD_SOUNDS") == "1":
        audio_cfg["bollywood_sounds"] = True
    audio_cfg["user_prompt"] = user_prompt
    creative_fields = {}
    if creative_choices is not None:
        choices = creative_choices if isinstance(creative_choices, CreativeChoices) else CreativeChoices(**creative_choices)
        creative_fields["creative_choices"] = choices.to_dict()
        creative_fields["meme_inserts"] = []
        creative_fields["audio_events"] = []
        if choices.meme_mode != "off":
            from importlib.util import find_spec

            if find_spec("leafray_stack.pro_studio.meme_engine") is not None:
                from .meme_engine import plan_memes_with_report

                bollywood_requested = os.environ.get("LEAFRAY_BOLLYWOOD_SOUNDS") == "1"
                plan = plan_memes_with_report(
                    choices, timeline_duration_s=total_dur, shots=shots_out, analyses=analyses,
                    user_prompt=user_prompt, bollywood_sounds=True if bollywood_requested else None,
                    transcript_words=[word for analysis in video_clips for word in analysis.transcript_words],
                    audio_peaks_s=beat_timestamps, template_id=template_id, production_type=bp["production_type"],
                )
                creative_fields["meme_inserts"] = [insert.to_dict() for insert in plan.inserts]
                creative_fields["audio_events"] = [event.to_dict() for event in plan.audio_events]
            else:
                creative_fields["meme_planning_status"] = "optional_planner_unavailable"

    compiled_comp = {
        **creative_fields,
        "meta": {
            "id": comp_id,
            "title": f"{bp['brand_or_subject']} — {bp['theme'][:60]}",
            "production_type": bp["production_type"],
            "template_id": template_id,
            "visual_archetype": tokens.get("archetype_id", "swiss_minimalist_editorial"),
            "version": version,
            "width": width,
            "height": height,
            "fps": float(bp["fps"]),
            "duration_s": total_dur,
            "output_path": str(output_mp4),
        },
        "beat_timestamps": beat_timestamps,
        "creative_concept": {
            "theme": bp["theme"],
            "niche": bp["niche"],
            "sub_niche": bp["sub_niche"],
            "target_audience": bp["target_audience"],
            "emotional_intent": bp["emotional_intent"],
            "reference_style_notes": bp.get("reference_style_notes", f"{bp['fps']}fps {bp['niche']} aesthetic"),
            "brand_or_subject": bp["brand_or_subject"],
            "tagline": bp["tagline"],
            "hook_strategy": bp["hook_strategy"],
            "art_style": bp.get("art_style", "cinematic_editorial"),
            "selected_capabilities": [
                cap for cap in dict.fromkeys(bp.get("selected_capabilities") or [])
                if not (cap == "rhubarb_viseme_lip_sync" and not is_dialogue and not any(a.transcript_words for a in analyses))
                and not (cap == "realesrgan_upscale_adapter" and all(a.width >= width for a in video_clips))
                and not (cap == "mediapipe_depth_compositing" and not vfx_cfg.get("enable_segmentation"))
            ],
            "narrative_arc": [d["decision"] + ": " + d["why"] for d in timestamped_decisions[:8]],
            "mood": bp.get("mood", bp["emotional_intent"]),
            "timestamped_decisions": timestamped_decisions,
        },
        "design_system": {
            "tokens": tokens,
            "palette": {**pal, "muted": tokens.get("palette", {}).get("mutedInkSecondary", "#9aa4b2")},
            "typography": {
                "display_font": tokens["display_font"],
                "body_font": tokens["body_font"],
                "mono_font": tokens["mono_font"],
                "display_tracking_em": float(tokens.get("brandMark", {}).get("letterSpacingEm", 0.04)),
                "uppercase_headers": bp["production_type"] != "dialogue_short",
            },
            "materials": {
                "glass_blur_px": 0,
                "glass_opacity": 0.85,
                "specular_intensity": 0.0,
                "letterbox_ratio": float(bp["letterbox_ratio"]) if width >= height and not car_mode else 0.0,
                "motion_ease": tokens.get("easing", bp.get("motion_ease", "softLand")),
                "art_style": bp.get("art_style", "cinematic_editorial"),
            },
        },
        "timeline": {"shots": shots_out},
        "camera_transition_plan": build_camera_transition_report(shots_out, version=version),
        "clip_selection": selection,
        "copy_glossary": glossary,
        "editorial_decisions": {"copy_issues": copy_issues, "timing_rejects": timing_rejects},
        "motion_graphics": {"engine": "chromium_gsap_three", "layers": layers_out},
        "vfx_compositing": vfx_out,
        "color_grading": color_cfg,
        "audio_design": audio_cfg,
    }
    if car_mode:
        color_cfg["preset"] = "car_night_cinema"
        downbeats = list((merged_beat_grid or {}).get("downbeats") or beat_timestamps[::4])
        if not downbeats:
            beat_step = 240.0 / max(70.0, bpm_val)
            downbeats = [i * beat_step for i in range(int(total_dur / beat_step) + 1)]
        for shot in shots_out:
            start, end = shot["timeline_start_s"], shot["timeline_end_s"]
            src = by_path.get(shot["source_path"])
            if src and shot["role"] in ("hook", "beat_drop", "dynamic_pass") and end - start >= 2.0 and shot["source_out_s"] - shot["source_in_s"] >= 2.0:
                shot["speed_profile"] = {"mode": "car_piecewise", "source_fps": float(src.fps or 30.0)}
            cam = shot["camera"]
            cam.update(move_type="breathing_push", start_scale=1.0, end_scale=1.0, peak_punch_scale=0.0, emphasis_punch_scale=0.0,
                       punch_in_on_flow=False, scale_through_enter=False, scale_through_exit=False, radial_blur_strength=0.0,
                       start_x=0.0, end_x=0.0, handheld_amp=0.0, shake_intensity=0.0,
                       max_zoom_cap=max(1.07, float(cam.get("max_zoom_cap") or 1.07)),
                       spatial_impact=True, impact_times_local_s=[round(t-start, 3) for t in downbeats if start <= t < end])
    lint_scene(compiled_comp, compiled_comp["design_system"]["tokens"], mutate=True)
    return compiled_comp


def _generate_ai_blueprint(
    analyses: list[SourceAnalysis],
    guidance: dict[str, Any],
    user_prompt: str,
    *, width: int = 1920, height: int = 1080, template_id: str = "", visual_archetype: str = "auto",
) -> tuple[dict[str, Any], dict[str, Any]]:
    video_clips = [a for a in analyses if a.kind == "video"]
    aliases = [c.alias for c in video_clips]
    ranked = _shortlist_moments(analyses, user_prompt, width, height, template_id)
    clip_summaries = []
    for c in video_clips:
        clip_summaries.append({
            "alias": c.alias,
            "dur_s": c.duration_s,
            "luma": c.mean_luma,
            "motion": c.motion_score,
            "human": c.human_fraction,
            "peak_s": c.pose_peak_s,
            "clear_zones": c.vision_clear_zones or [c.cleanest_zone],
            "visual": c.vision_summary,
            "lighting": c.vision_lighting,
            "cinematography": c.cinematography,
            "bpm_detected": c.beat_grid.get("bpm") if c.beat_grid else None,
            "candidate_windows": [
                {key: w[key] for key in ("in", "out", "score", "roles")}
                for w in ranked.get(c.alias, [])
            ],
        })

    has_dialogue = any(len(c.transcript_words) >= 8 for c in video_clips)
    has_human = any(c.human_fraction >= 0.45 for c in video_clips) and ("vfx" in user_prompt.lower() or "athlete" in user_prompt.lower() or "mask" in user_prompt.lower())
    dialogue_rule = (
        "CRITICAL DIALOGUE RULE: This footage has spoken narration! Set production_type='dialogue_short', dialogue_captions_enabled=true, "
        "use audio_mode='keep_dialogue' (or 'j_cut'/'l_cut'), and choose representative `candidate_windows` in chronological order. The compiler preserves the full clean dialogue narrative. "
        "Use punch-in reframes (`zoom_end` 1.05..1.16), `chapter_badge`, `emphasis_card`, and `infographic_panel` for numeric/key facts."
        if has_dialogue
        else
        (
            "CINEMATIC VFX CHOREOGRAPHY: Split into 3-4 punchy beats (`approach`, `drive`, `overhead_lockout`, `squat_control`) with `speed_mode='ramp_slow_center'` on peak lift and `transition_in` ('fade_from_black', 'light_sweep', 'angled_mask_wipe'). "
            "Set `enable_segmentation=true`, `enable_pose_tracking=true`, `enable_ground_plane=true`, subtle `rim_light_boost` (<=0.25, no white sticker outline), `volumetric_shafts` (<=0.20). "
            "Use `kinetic_title` early in clear corner, `monumental_behind` behind the athlete at lockout (one bold verb like 'IRON', 'ASCEND', 'LOCKED' — NEVER 'POWER'!), `subject_callout` for pose-tracked wrist telemetry, and `end_card` last 2.3s."
            if has_human
            else
            "PACING & CRAFT RULES (COMMERCIAL): NEVER dump raw full-length 8-12s clips back-to-back with all 'cut' edits! "
            "Trim tight 2.7-4.4s crisp hero windows (`source_in_s`..`source_out_s`) so total edit runs ~13-17s in natural craft story order: start with sharp tactile setup or process, peak on the strongest visual action, and save the sharpest in-focus reveal (`source_in_s >= 2.2` if a reveal clip opens out-of-focus) for the finale before `end_card`! "
            "Use mostly clean hard cuts (70-80% backbone) and reserve motivated transitions (`fade_from_black`, `whip_pan_blur`, `directional_luma_wipe`, `film_halation_glow`, `cross_dissolve`) strictly for act changes, mood shifts, or beat drops, with motivated `sfx_at_start`, and spread 3-4 varied graphics cleanly (`kinetic_title`, `glass_card`, `end_card` last 2.2s). Keep enable_segmentation=false for products."
        )
    )

    if visual_archetype == "car_spatial_vfx":
        dialogue_rule = ("CAR / ACTION SPATIAL VFX: Use continuous hero footage across hook (15%), build and reveal (30%), "
                         "beat drop (10%), dynamic passes (35%), and clean outro (10%). Keep the strongest take continuous. "
                         "Choose one short subject-specific headline for monumental_behind, grounded in the brief and scout. "
                         "Avoid repeated titles, grids and default end cards. Include clean tracked callouts only for reliable anchors.")

    schema = _blueprint_schema(
        aliases,
        guidance.get("available_luts", []),
        max_shots=7 if has_dialogue else 5,
        include_vfx=has_human,
        compact=True,
    )
    niche_brief = {
        "niche": guidance.get("niche"),
        "hooks": (guidance.get("opening_hooks") or [])[:2],
        "typography": (guidance.get("typography_principles") or [])[:2],
        "avoid": (guidance.get("mistakes_to_avoid") or [])[:2],
        **({"luts": guidance.get("available_luts", [])} if guidance.get("available_luts") else {}),
    }
    cap_summary = summarize_capabilities_for_director(compact=True)
    prompt = (
        "LEAFRAY Creative Director, Editor, Colorist & Sound Designer.\n"
        "Pick ONLY capabilities, art_style, motion_ease, transitions, and graphics fitting THIS footage.\n"
        f"Capabilities: {cap_summary}\n"
        f"{dialogue_rule}\n"
        f"Use candidate_windows in/out. Role targets: {json.dumps(ROLE_DURATION_S, separators=(',', ':'))}.\n"
        "Scales: contrast 1.08..1.24, saturation 1.00..1.16, zoom_end 1.06..1.16, temperature -0.22..+0.22, bpm 88..136, music_gain_db -14..-8.\n"
        "Concise natural copy (2-5 words, <=4 graphics). Never use 'POWER', 'none', 'Daily Roised', or underscores.\n"
        "CHAPTER COPY GROUNDING: Match every chapter/title strictly to its owning shot and the brief. Omit uncertain copy.\n"
        f"Brief: {user_prompt}\n"
        f"Niche: {json.dumps(niche_brief, separators=(',', ':'))}\n"
        f"Clips: {json.dumps(clip_summaries, separators=(',', ':'))}\n"
    )
    beat_schema, aliases = _compact_beat_sheet_schema(schema)
    prompt += "\nReturn the exact compact JSON keys in this glossary: " + json.dumps(
        {short: full for full, short in aliases.items()}, separators=(",", ":")
    )
    prompt += "\nShots and graphics must be arrays of JSON objects with the named keys above; never positional arrays."
    decoded, stats = _request_valid_beat_sheet(
        prompt, beat_schema, aliases, schema,
        max_tokens=1024 if has_dialogue else 896,
        fallback=lambda: _scout_beat_sheet(video_clips, ranked, guidance, has_dialogue=has_dialogue,
                                           has_human=has_human),
    )
    expanded = _expand_compact_blueprint(
        decoded,
        guidance,
        analyses,
        has_dialogue=has_dialogue,
        has_human=has_human,
        width=width,
        height=height,
    )
    return expanded, stats


def _apply_revision_patch(bp: dict[str, Any], patch: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Apply a compact JSON patch/delta to an existing blueprint, preserving untouched items verbatim."""
    updated = json.loads(json.dumps(bp))
    gp = patch.get("grade_patch") or {}
    if "exposure_ev" in gp:
        updated["color_grade"]["exposure_ev"] = round(_clamp(gp["exposure_ev"], -0.38, 0.42), 3)
    if "contrast" in gp:
        raw_rc = float(gp["contrast"])
        updated["color_grade"]["contrast"] = round(_clamp((1.0 + max(0.05, raw_rc)) if raw_rc < 0.75 else raw_rc, 0.95, 1.32), 3)
    if "temperature" in gp:
        updated["color_grade"]["temperature"] = round(_clamp(gp["temperature"], -0.25, 0.25), 3)
    if "halation_strength" in gp:
        updated["color_grade"]["halation_strength"] = round(_clamp(gp["halation_strength"], 0.0, 0.40), 3)

    vp = patch.get("vfx_patch") or {}
    if "seg_threshold" in vp:
        updated["vfx"]["seg_threshold"] = round(_clamp(vp["seg_threshold"], 0.38, 0.65), 3)
    if "rim_light_boost" in vp:
        updated["vfx"]["rim_light_boost"] = round(_clamp(vp["rim_light_boost"], 0.0, 0.85), 3)

    ap = patch.get("audio_patch") or {}
    if "music_gain_db" in ap:
        updated["audio"]["music_gain_db"] = round(_clamp(ap["music_gain_db"], -17.5, -7.5), 2)

    for sp in (patch.get("shot_patches") or []):
        idx = int(sp.get("index", -1))
        if 0 <= idx < len(updated.get("shots", [])):
            if "zoom_end" in sp:
                updated["shots"][idx]["zoom_end"] = round(_clamp(sp["zoom_end"], 1.0, 1.25), 3)
            if "transition_in" in sp:
                updated["shots"][idx]["transition_in"] = str(sp["transition_in"])

    _meta_leak = (
        "contrast", "overlay", "reposition", "readable", "readability", "brightness",
        "obscur", "matte", "typography", "drop shadow", "opacity", "negative space",
        "briefly explain", "roised", "clean space",
    )
    for adj in (patch.get("graphic_patches") or patch.get("graphic_adjustments") or []):
        i = int(adj.get("index", -1))
        if 0 <= i < len(updated.get("graphics", [])):
            if adj.get("new_zone"):
                updated["graphics"][i]["zone"] = adj["new_zone"]
            nh = str(adj.get("new_headline") or "").strip()
            ns = str(adj.get("new_subtext") or "").strip()
            if nh and not any(tok in nh.lower() for tok in _meta_leak):
                updated["graphics"][i]["headline"] = nh
            if ns and not any(tok in ns.lower() for tok in _meta_leak):
                updated["graphics"][i]["subtext"] = ns

    rationale = str(patch.get("revision_rationale") or "").strip()
    if not rationale or "briefly explain" in rationale.lower():
        rationale = "Targeted patch applied to critic-flagged grade, placement, and audio parameters."
    return updated, rationale


def _revise_blueprint_with_ai(
    bp: dict[str, Any],
    critic: CriticReport,
    user_prompt: str,
    *,
    user_feedback: str = "",
) -> tuple[dict[str, Any], dict[str, Any]]:
    schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "revision_rationale": {"type": "string", "maxLength": 140},
            "grade_patch": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "exposure_ev": {"type": "number", "minimum": -0.6, "maximum": 0.6},
                    "contrast": {"type": "number", "minimum": 0.95, "maximum": 1.38},
                    "temperature": {"type": "number", "minimum": -0.35, "maximum": 0.35},
                    "halation_strength": {"type": "number", "minimum": 0.0, "maximum": 0.48},
                },
            },
            "vfx_patch": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "seg_threshold": {"type": "number", "minimum": 0.38, "maximum": 0.65},
                    "rim_light_boost": {"type": "number", "minimum": 0.0, "maximum": 0.85},
                },
            },
            "audio_patch": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "music_gain_db": {"type": "number", "minimum": -20, "maximum": -6},
                },
            },
            "shot_patches": {
                "type": "array",
                "maxItems": 4,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "index": {"type": "integer", "minimum": 0, "maximum": 6},
                        "zoom_end": {"type": "number", "minimum": 1.0, "maximum": 1.25},
                        "transition_in": {"type": "string", "enum": ["cut", "fade_from_black", "cross_dissolve", "whip_pan_blur", "directional_luma_wipe", "film_halation_glow"]},
                    },
                    "required": ["index"],
                },
            },
            "graphic_patches": {
                "type": "array",
                "maxItems": 4,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "index": {"type": "integer", "minimum": 0, "maximum": 7},
                        "new_zone": {"type": "string", "enum": ["left", "right", "center", "top_left", "top_right", "bottom_left", "bottom_right"]},
                        "new_headline": {"type": "string", "maxLength": 36},
                        "new_subtext": {"type": "string", "maxLength": 56},
                    },
                    "required": ["index"],
                },
            },
        },
        "required": ["revision_rationale", "graphic_patches"],
    }
    compact_g = [
        {"idx": i, "type": g["type"], "zone": g["zone"], "t": [g["start_s"], g["end_s"]], "headline": g["headline"]}
        for i, g in enumerate(bp.get("graphics", []))
    ]
    fb_line = f"Operator Feedback: {user_feedback.strip()}\n" if user_feedback.strip() else ""
    prompt = (
        "Emit ONLY a minimal JSON patch fixing the reported Critic defects (leave clean shots/graphics untouched).\n"
        "NEVER put editing instructions ('contrast', 'reposition', 'readable', 'dark overlay') into headline/subtext.\n"
        f"Brief: {user_prompt[:180]}\n"
        f"{fb_line}"
        f"Grade: {json.dumps(bp['color_grade'], separators=(',', ':'))}\n"
        f"Graphics: {json.dumps(compact_g, separators=(',', ':'))}\n"
        f"Findings: {json.dumps(critic.revision_instructions, separators=(',', ':'))}"
    )
    from jsonschema import Draft202012Validator, ValidationError

    try:
        try:
            patch, stats = run_qwen_text_json(prompt, schema, max_tokens=320, context=2048, timeout=240)
        except QwenInvalidJSON as exc:
            patch = _recover_beat_sheet_json(exc.raw)
            stats = {**getattr(exc, "stats", {}), "json_repaired": True}
        Draft202012Validator(schema).validate(patch)
    except (ValueError, ValidationError) as exc:
        logging.getLogger(__name__).warning("Invalid Director revision; retaining initial Beat Sheet: %s", str(exc)[:400])
        return bp, {"revision_rationale": "Retained initial Beat Sheet after invalid revision JSON",
                    "revision_json_fallback": True, "patch": {}}
    updated, rationale = _apply_revision_patch(bp, patch)
    return updated, {**stats, "revision_rationale": rationale, "patch": patch}


def run_pro_studio_workflow(
    *,
    benchmark_id: str,
    source_paths: list[Path],
    user_prompt: str,
    out_dir: Path,
    width: int = 1920,
    height: int = 1080,
    prefer_qsv: bool = True,
    user_feedback: str = "",
    template_id: str = "",
    voiceover_text: str = "",
    denoise_dialogue: bool = False,
    enable_depth_parallax: bool = False,
    asr_backend: str = "auto",
    llm_backend: str = "llama_cpp",
    creative_choices: dict[str, Any] | CreativeChoices | None = None,
    visual_archetype: str = "auto",
) -> dict[str, Any]:
    """Execute the full 9-step autonomous Pro Studio workflow and deliver initial + revised final 1080p MP4s."""
    configure_runtime_paths()
    t_start = time.monotonic()
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir = out_dir / "work"
    work_dir.mkdir(parents=True, exist_ok=True)

    # Steps 1-3: Footage understanding (cached CV + MediaPipe + Whisper + Qwen Vision) & Research
    print(f"[ProStudio] {benchmark_id}: Steps 1-3 scouting & Qwen Vision intake...", flush=True)
    t_s1 = time.monotonic()
    analyses, vision_tel = _analyze_sources_with_vision(
        source_paths, work_dir, user_prompt, use_qwen=True, asr_backend=asr_backend,
    )
    guidance = _research_niche_guidance(user_prompt, analyses)
    expected_dlg_s = sum(
        (w["source_out_s"] - w["source_in_s"])
        for a in analyses for w in a.clean_dialogue_windows
    )
    scouting_vision_s = round(time.monotonic() - t_s1, 2)

    # Steps 4-5: AI Director generates lean creative blueprint -> expanded v1 JSON
    print(f"[ProStudio] {benchmark_id}: Steps 4-5 authoring AI v1 blueprint...", flush=True)
    t_s2 = time.monotonic()
    if str(llm_backend or "").strip().lower() == "openvino_genai":
        os.environ["LEAFRAY_LLM_BACKEND"] = "openvino_genai"
    bp_v1, dir_stats = _generate_ai_blueprint(analyses, guidance, user_prompt, width=width, height=height, template_id=template_id, visual_archetype=visual_archetype)
    director_v1_s = round(time.monotonic() - t_s2, 2)
    bp_v1_path = out_dir / f"{benchmark_id}_blueprint_v1.json"
    bp_v1_path.write_text(json.dumps(bp_v1, indent=2), encoding="utf-8")
    v1_mp4 = out_dir / f"{benchmark_id}_initial.mp4"
    t_c1 = time.monotonic()
    comp_v1 = _compile_blueprint_to_composition(
        bp_v1, analyses, comp_id=benchmark_id, version="v1_initial",
        output_mp4=v1_mp4, width=width, height=height, user_prompt=user_prompt, template_id=template_id,
        voiceover_text=voiceover_text, denoise_dialogue=denoise_dialogue, enable_depth_parallax=enable_depth_parallax,
        creative_choices=creative_choices, visual_archetype=visual_archetype,
    )
    selection_path = work_dir / "clip_selection_report.json"
    _write_clip_selection_report(selection_path, comp_v1, comp_v1)
    cam_report_path = work_dir / "camera_transition_report.json"
    _write_camera_transition_report(cam_report_path, comp_v1)
    vfx_report_path = work_dir / "vfx_body_report.json"
    _write_vfx_body_report(vfx_report_path, comp_v1)
    comp_v1_path = out_dir / f"{benchmark_id}_composition_v1.json"
    comp_v1_path.write_text(json.dumps(comp_v1, indent=2), encoding="utf-8")
    compile_v1_s = round(time.monotonic() - t_c1, 2)

    # Step 6: Render Initial Production (isolated PY_ENV_PYTHON subprocess)
    print(f"[ProStudio] {benchmark_id}: Step 6 rendering initial 1080p MP4 ({comp_v1['meta']['duration_s']}s)...", flush=True)
    t_r1 = time.monotonic()
    render_v1_metrics = _render_isolated(comp_v1_path, work_dir, prefer_qsv=prefer_qsv)
    render_v1_s = round(time.monotonic() - t_r1, 2)

    # Step 7: Review Initial Production via Objective Checks (isolated) + Qwen Vision Critic
    print(f"[ProStudio] {benchmark_id}: Step 7 Qwen Vision Critic reviewing initial render...", flush=True)
    t_cr1 = time.monotonic()
    sheet_v1 = out_dir / f"{benchmark_id}_sheet_v1.jpg"
    metrics_v1 = _critic_metrics_isolated(
        v1_mp4, comp_v1_path, sheet_v1, work_dir, expected_min_dialogue_s=expected_dlg_s,
    )
    critic_v1 = evaluate_pro_production(
        v1_mp4, comp_v1, sheet_v1,
        expected_min_dialogue_s=expected_dlg_s, use_qwen_vision=True,
        precomputed_metrics=metrics_v1,
    )
    critic_v1_s = round(time.monotonic() - t_cr1, 2)

    bp_v2_path = out_dir / f"{benchmark_id}_blueprint_v2.json"
    v2_mp4 = out_dir / f"{benchmark_id}_final.mp4"
    comp_v2_path = out_dir / f"{benchmark_id}_composition_v2.json"
    sheet_v2 = out_dir / f"{benchmark_id}_sheet_v2.jpg"
    revision_v2_s = 0.0
    render_v2_s = 0.0
    critic_v2_s = 0.0

    # Clean-v1 Early-Exit Gate: promote v1 directly when technical/WCAG/copy pass & zero blocking defects
    if should_early_exit_v1(critic_v1, user_feedback=user_feedback, render_metrics=render_v1_metrics,
                            composition=comp_v1):
        print(f"[ProStudio] {benchmark_id}: Clean v1 early-exit passed; promoting v1 directly to final.", flush=True)
        bp_v2 = bp_v1
        comp_v2 = json.loads(json.dumps(comp_v1))
        comp_v2["meta"]["version"] = "v2_promoted_v1"
        comp_v2["meta"]["output_path"] = str(v2_mp4)
        bp_v2_path.write_text(json.dumps(bp_v2, indent=2), encoding="utf-8")
        comp_v2_path.write_text(json.dumps(comp_v2, indent=2), encoding="utf-8")
        if v1_mp4.is_file():
            shutil.copy2(v1_mp4, v2_mp4)
        if sheet_v1.is_file():
            shutil.copy2(sheet_v1, sheet_v2)
        render_v2_metrics = dict(render_v1_metrics)
        critic_v2 = critic_v1
        rev_stats = {
            "early_exit_clean_v1": True,
            "revision_vetoed": False,
            "veto_reasons": [],
            "revision_rationale": "Clean v1 promoted directly (all objective checks passed and zero blocking critic defects).",
        }
        v2_status = "early_exit_clean_v1"
    else:
        # Step 8: Targeted AI-Directed JSON Patch Revision -> v2 JSON & Deterministic Critic Veto
        print(f"[ProStudio] {benchmark_id}: Step 8 AI revising composition -> v2 final...", flush=True)
        t_rev = time.monotonic()
        bp_v2, rev_stats = _revise_blueprint_with_ai(bp_v1, critic_v1, user_prompt, user_feedback=user_feedback)
        revision_v2_s = round(time.monotonic() - t_rev, 2)
        if bp_v2.get("palette") == bp_v1.get("palette") and isinstance(comp_v1.get("design_system", {}).get("palette"), dict):
            bp_v2["palette"] = {k: v for k, v in comp_v1["design_system"]["palette"].items() if k in ("primary", "secondary", "accent", "ink")}
        comp_v2 = _compile_blueprint_to_composition(
            bp_v2, analyses, comp_id=benchmark_id, version="v2_final",
            output_mp4=v2_mp4, width=width, height=height, user_prompt=user_prompt, template_id=template_id,
            voiceover_text=voiceover_text, denoise_dialogue=denoise_dialogue, enable_depth_parallax=enable_depth_parallax,
            creative_choices=creative_choices, visual_archetype=visual_archetype,
        )

        pre_veto = validate_revision_candidate(
            comp_v1, comp_v2,
            initial_bp=bp_v1, revised_bp=bp_v2,
            analyses=analyses, user_prompt=user_prompt,
        )
        if pre_veto["rejected"]:
            print(f"[ProStudio] {benchmark_id}: Critic vetoed v2 revision ({pre_veto['reasons']}); retaining v1.", flush=True)
            bp_v2 = bp_v1
            comp_v2 = json.loads(json.dumps(comp_v1))
            comp_v2["meta"]["version"] = "v2_retained_v1"
            comp_v2["meta"]["output_path"] = str(v2_mp4)
            bp_v2_path.write_text(json.dumps(bp_v2, indent=2), encoding="utf-8")
            comp_v2_path.write_text(json.dumps(comp_v2, indent=2), encoding="utf-8")
            if v1_mp4.is_file():
                shutil.copy2(v1_mp4, v2_mp4)
            if sheet_v1.is_file():
                shutil.copy2(sheet_v1, sheet_v2)
            render_v2_metrics = dict(render_v1_metrics)
            critic_v2 = critic_v1
            rev_stats = {**rev_stats, "early_exit_clean_v1": False, "revision_vetoed": True, "veto_reasons": pre_veto["reasons"]}
            v2_status = "patched_vetoed_pre"
        else:
            bp_v2_path.write_text(json.dumps(bp_v2, indent=2), encoding="utf-8")
            comp_v2_path.write_text(json.dumps(comp_v2, indent=2), encoding="utf-8")
            print(f"[ProStudio] {benchmark_id}: Step 8b rendering final 1080p MP4 & verifying...", flush=True)
            t_r2 = time.monotonic()
            render_v2_metrics = _render_isolated(comp_v2_path, work_dir, prefer_qsv=prefer_qsv)
            render_v2_s = round(time.monotonic() - t_r2, 2)
            t_cr2 = time.monotonic()
            metrics_v2 = _critic_metrics_isolated(
                v2_mp4, comp_v2_path, sheet_v2, work_dir, expected_min_dialogue_s=expected_dlg_s,
            )
            critic_v2 = evaluate_pro_production(
                v2_mp4, comp_v2, sheet_v2,
                expected_min_dialogue_s=expected_dlg_s, use_qwen_vision=True,
                precomputed_metrics=metrics_v2,
            )
            critic_v2_s = round(time.monotonic() - t_cr2, 2)
            winner, post_veto = select_better_candidate(
                comp_v1, comp_v2,
                critic_v1=critic_v1, critic_v2=critic_v2,
                initial_bp=bp_v1, revised_bp=bp_v2,
                analyses=analyses, user_prompt=user_prompt,
            )
            if winner == "initial":
                print(f"[ProStudio] {benchmark_id}: Post-render Critic retained v1 ({post_veto['reasons']}).", flush=True)
                bp_v2 = bp_v1
                comp_v2 = json.loads(json.dumps(comp_v1))
                comp_v2["meta"]["version"] = "v2_retained_v1"
                comp_v2["meta"]["output_path"] = str(v2_mp4)
                bp_v2_path.write_text(json.dumps(bp_v2, indent=2), encoding="utf-8")
                comp_v2_path.write_text(json.dumps(comp_v2, indent=2), encoding="utf-8")
                if v1_mp4.is_file():
                    shutil.copy2(v1_mp4, v2_mp4)
                if sheet_v1.is_file():
                    shutil.copy2(sheet_v1, sheet_v2)
                render_v2_metrics = dict(render_v1_metrics)
                critic_v2 = critic_v1
                rev_stats = {**rev_stats, "early_exit_clean_v1": False, "revision_vetoed": True, "veto_reasons": post_veto["reasons"]}
                v2_status = "patched_vetoed_post"
            else:
                rev_stats = {**rev_stats, "early_exit_clean_v1": False, "revision_vetoed": False, "veto_reasons": []}
                v2_status = "patched_accepted"

    _write_clip_selection_report(selection_path, comp_v1, comp_v2)
    _write_camera_transition_report(cam_report_path, comp_v2)
    _write_vfx_body_report(vfx_report_path, comp_v2, render_v2_metrics)
    total_wall_s = round(time.monotonic() - t_start, 2)

    perf_profile = {
        "benchmark_id": benchmark_id,
        "total_wall_seconds": total_wall_s,
        "stages": {
            "scouting_and_vision_s": scouting_vision_s,
            "director_v1_s": director_v1_s,
            "compile_v1_s": compile_v1_s,
            "render_v1_s": render_v1_s,
            "critic_v1_s": critic_v1_s,
            "revision_v2_s": revision_v2_s,
            "render_v2_s": render_v2_s,
            "critic_v2_s": critic_v2_s,
        },
        "qwen_tokens": {
            "vision_intake": [
                {k: c.get(k) for k in ("prompt_tokens", "generation_tokens", "prompt_tps", "generation_tps", "seconds") if k in c}
                for c in vision_tel.get("calls", [])
            ],
            "director_v1": {k: dir_stats.get(k) for k in ("prompt_tokens", "generation_tokens", "prompt_tps", "generation_tps", "seconds") if k in dir_stats},
            "critic_v1": {k: critic_v1.critic_stats.get(k) for k in ("prompt_tokens", "generation_tokens", "prompt_tps", "generation_tps", "seconds") if k in critic_v1.critic_stats},
            "revision_v2": {k: rev_stats.get(k) for k in ("prompt_tokens", "generation_tokens", "prompt_tps", "generation_tps", "seconds") if k in rev_stats},
        },
        "scout_cache": vision_tel.get("scout_stats", {}),
        "vision_cache_hit": bool(vision_tel.get("vision_cache_hit")),
        "render_v1": {
            "browser_launches": render_v1_metrics.get("browser_launches", len((render_v1_metrics.get("active_frames") or {}).get("browser_passes_started") or [])),
            "matte_frames": (render_v1_metrics.get("active_frames") or {}).get("matte", 0),
            "matte_frames_skipped": render_v1_metrics.get("matte_frames_skipped", 0),
            "segment_cache": render_v1_metrics.get("segment_cache", {}),
        },
        "render_v2": {
            "reused_v1": v2_status in ("early_exit_clean_v1", "patched_vetoed_pre", "patched_vetoed_post"),
            "browser_launches": 0 if v2_status == "early_exit_clean_v1" else render_v2_metrics.get("browser_launches", 0),
            "matte_frames": (render_v2_metrics.get("active_frames") or {}).get("matte", 0),
            "matte_frames_skipped": render_v2_metrics.get("matte_frames_skipped", 0),
            "segment_cache": render_v2_metrics.get("segment_cache", {}),
        },
        "v2_status": v2_status,
    }
    perf_profile_path = work_dir / "performance_profile.json"
    perf_profile_path.write_text(json.dumps(perf_profile, indent=2), encoding="utf-8")

    report = {
        "benchmark_id": benchmark_id,
        "user_prompt": user_prompt,
        "user_feedback": user_feedback,
        "total_wall_seconds": total_wall_s,
        "performance_profile_path": str(perf_profile_path),
        "performance_profile": perf_profile,
        "clip_selection_report": str(selection_path),
        "camera_transition_report": str(cam_report_path),
        "vfx_body_report": str(vfx_report_path),
        "source_analyses": [
            {
                "alias": a.alias, "path": a.path, "duration_s": a.duration_s,
                "vision_summary": a.vision_summary, "cleanest_zone": a.cleanest_zone,
                "cinematography": a.cinematography,
                "beat_bpm": a.beat_grid.get("bpm") if a.beat_grid else None,
                "transcript_words_count": len(a.transcript_words),
            }
            for a in analyses
        ],
        "ai_telemetry": {
            "vision_intake": vision_tel,
            "director_v1": dir_stats,
            "director_v2_revision": rev_stats,
        },
        "initial_production": {
            "blueprint_json": str(bp_v1_path),
            "composition_json": str(comp_v1_path),
            "render_metrics": render_v1_metrics,
            "critic": critic_v1.to_dict(),
        },
        "final_production": {
            "blueprint_json": str(bp_v2_path),
            "composition_json": str(comp_v2_path),
            "render_metrics": render_v2_metrics,
            "critic": critic_v2.to_dict(),
        },
    }
    (out_dir / f"{benchmark_id}_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
