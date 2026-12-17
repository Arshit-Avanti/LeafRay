"""Autonomous Research Intelligence & Hierarchical Temporal AI Choreography Director.

Prefers Antigravity (`agy.exe`) for complex creative direction, research, and
multi-track audiovisual choreography; strictly permits ONLY `gemini-3.8-flash`
for Gemini fallback/routine duties; never disguises offline fallback as AI reasoning.
"""

from __future__ import annotations

import re
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .ai_provider import AIProviderHub
from .footage_intelligence import ClipIntelligence, FootageIntelligenceReport
from .resource_catalog import ResourceCatalog


class StrictPlanModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ShotPlan(StrictPlanModel):
    asset_id: str
    role: Literal["hook", "establish", "detail", "hero", "resolve"]
    narrative_act: Literal["opening", "development", "climax", "resolution"] = "development"
    in_ms: int = Field(ge=0)
    out_ms: int = Field(gt=0)
    scale_mode: Literal["fit", "fill"] = "fill"
    speed_factor: float = Field(default=1.0, ge=0.5, le=2.0)
    push_in_zoom: float = Field(default=1.04, ge=0.92, le=1.35)
    zoom_start: float = Field(default=1.0, ge=0.92, le=1.35)
    zoom_end: float = Field(default=1.04, ge=0.92, le=1.35)
    reframe_target: Literal["center", "subject_follow", "upper_body", "wide_preserve"] = "subject_follow"
    subject_matte_style: Literal["none", "background_dim_focus", "subtle_rim_glow", "subject_behind_text"] = "none"
    beat_synced: bool = False
    motion_curve: Literal["linear", "ease_in_out", "spring_overshoot", "cubic_bezier"] = "cubic_bezier"
    stabilize: bool = False
    exposure_gain: float = Field(default=0.0, ge=-0.25, le=0.25)
    transition_in: Literal[
        "hard_cut",
        "fade",
        "fadeblack",
        "smoothleft",
        "smoothright",
        "wipeleft",
        "wiperight",
        "whip_pan_left",
        "whip_pan_right",
        "circlecrop",
        "CrossZoom",
        "DirectionalWarp",
        "custom_glsl",
    ] = "hard_cut"
    transition_ms: int = Field(default=0, ge=0, le=900)
    apply_lk_focus_nudge: bool = False
    effects: list[str] = Field(default_factory=list, max_length=6)
    audio_bridge: Literal["none", "j_cut", "l_cut"] = "none"
    sfx_cue: Literal["none", "whoosh", "sub_impact", "riser", "pop", "chime"] = "none"
    pip_mode: Literal["none", "pip_top_right", "pip_bottom_right", "split_left", "split_right"] = "none"
    rationale: str = Field(default="", max_length=260)


class ColorDirection(StrictPlanModel):
    lut_filename: str = "natural_cinematic_v1.cube"
    lut_intensity: float = Field(default=0.45, ge=0.0, le=0.85)
    warmth_shift: float = Field(default=0.0, ge=-0.25, le=0.25)
    contrast_boost: float = Field(default=1.04, ge=0.90, le=1.18)
    saturation_boost: float = Field(default=1.04, ge=0.80, le=1.25)
    shadow_lift: float = Field(default=0.0, ge=-0.12, le=0.12)
    halation_strength: float = Field(default=0.14, ge=0.0, le=0.45)
    grain_strength: float = Field(default=3.5, ge=0.0, le=12.0)
    vignette_strength: float = Field(default=0.14, ge=0.0, le=0.40)


class AudioDirection(StrictPlanModel):
    use_licensed_music: bool = True
    use_contextual_foley: bool = True
    music_bed_id: str = ""
    music_gain_db: float = Field(default=-13.0, ge=-28.0, le=-6.0)
    mood_tags: list[str] = Field(default_factory=lambda: ["warm", "editorial"])
    preserve_original_audio: bool = True
    ambient_mix_gain: float = Field(default=0.35, ge=0.0, le=1.0)
    target_lufs: float = Field(default=-14.0, ge=-18.0, le=-12.0)
    beat_sync_cuts: bool = True
    duck_music_under_dialogue_db: float = Field(default=-8.0, ge=-16.0, le=0.0)


class MotionGraphicDecision(StrictPlanModel):
    cue_ms: int | None = Field(default=None, ge=0, le=120000)
    registry_id: str = ""
    enabled: bool = False
    style: Literal[
        "none",
        "editorial_callout",
        "threejs_accent",
        "svg_kinetic",
        "kinetic_typography",
        "custom_authored",
    ] = "none"
    safe_zone: Literal["bottom_left", "bottom_right", "top_left", "top_right", "center_lower"] = "bottom_left"
    eyebrow: str = Field(default="", max_length=48)
    headline: str = Field(default="", max_length=64)
    subline: str = Field(default="", max_length=96)
    accent_hex: str = Field(default="#D4A359", pattern=r"^#[0-9a-fA-F]{6}$")
    placement: Literal["opening_beat", "mid_callout", "climax_accent", "closing_beat"] = "opening_beat"
    shot_index: int | None = Field(default=None, ge=0, le=24)
    duration_ms: int = Field(default=3000, ge=1000, le=6000)
    custom_brief: str = Field(default="", max_length=320)
    rationale: str = Field(default="", max_length=220)


class CustomOpticalSpecDecision(StrictPlanModel):
    enabled: bool = True
    pass_name: str = Field(default="filmic_optical_finisher", max_length=48)
    chromatic_aberration: float = Field(default=0.0012, ge=0.0, le=0.004)
    halation: float = Field(default=0.14, ge=0.0, le=0.4)
    grain: float = Field(default=0.024, ge=0.0, le=0.08)
    vignette: float = Field(default=0.16, ge=0.0, le=0.45)
    wgsl_custom_brief: str = Field(default="", max_length=320)
    glsl_custom_brief: str = Field(default="", max_length=320)


class AutonomousProductionPlan(StrictPlanModel):
    timed_dialogue: bool = False
    niche: str
    sub_niche: str
    research_reference_principle: str = ""
    target_audience_insight: str = ""
    creative_concept: str
    narrative_arc: str
    macro_narrative_acts: list[str] = Field(default_factory=lambda: ["opening_hook", "process_development", "hero_climax", "clean_resolve"])
    target_duration_s: float = Field(ge=0.5, le=120.0)
    aspect_ratio: Literal["16:9", "9:16", "1:1"]
    pacing_style: Literal["measured", "balanced", "brisk"] = "balanced"
    director_provider: str = "ai_unavailable"
    director_model: str = "offline_deterministic"
    ai_reasoning_active: bool = False
    shots: list[ShotPlan] = Field(min_length=1, max_length=24)
    color: ColorDirection = Field(default_factory=ColorDirection)
    audio: AudioDirection = Field(default_factory=AudioDirection)
    motion_graphics: MotionGraphicDecision = Field(default_factory=MotionGraphicDecision)
    motion_layers: list[MotionGraphicDecision] = Field(default_factory=list, max_length=4)
    custom_optical: CustomOpticalSpecDecision = Field(default_factory=CustomOpticalSpecDecision)
    planning_notes: list[str] = Field(default_factory=list)


def _director_schema_local(
    *,
    clip_aliases: list[str],
    valid_luts: list[str],
    valid_audio_ids: list[str],
    min_shots: int = 1,
) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "niche": {"type": "string", "maxLength": 36},
            "sub_niche": {"type": "string", "maxLength": 36},
            "creative_concept": {"type": "string", "maxLength": 140},
            "narrative_arc": {"type": "string", "maxLength": 140},
            "pacing_style": {"type": "string", "enum": ["measured", "balanced", "brisk"]},
            "ordered_shots": {
                "type": "array",
                "minItems": max(1, min_shots),
                "maxItems": 4,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "clip": {"type": "string", "enum": list(clip_aliases)},
                        "role": {"type": "string", "enum": ["hook", "establish", "detail", "hero", "resolve"]},
                        "narrative_act": {"type": "string", "enum": ["opening", "development", "climax", "resolution"]},
                        "dur_s": {"type": "number", "enum": [2.5, 3.5, 4.5, 5.5, 6.5]},
                        "bias": {"type": "string", "enum": ["early", "middle", "peak_action", "late"]},
                        "zoom": {"type": "string", "enum": ["1.0->1.08", "1.04->1.14", "1.08->1.18", "1.14->1.0", "1.0->1.0"]},
                        "speed": {"type": "number", "enum": [0.75, 1.0, 1.2]},
                        "reframe": {"type": "string", "enum": ["subject_follow", "upper_body", "wide_preserve"]},
                        "matte": {"type": "string", "enum": ["none", "background_dim_focus", "subtle_rim_glow", "subject_behind_text"]},
                        "trans": {"type": "string", "enum": ["hard_cut", "fade", "smoothleft", "CrossZoom"]},
                        "sfx": {"type": "string", "enum": ["none", "whoosh", "sub_impact", "riser", "chime"]},
                    },
                    "required": ["clip", "role", "narrative_act", "dur_s", "bias", "zoom", "speed", "reframe", "matte", "trans", "sfx"],
                },
            },
            "lut_filename": {"type": "string", "enum": list(valid_luts) or ["natural_cinematic_v1.cube"]},
            "music_bed_id": {"type": "string", "enum": list(valid_audio_ids) or ["score_b_sports"]},
            "gfx_style": {"type": "string", "enum": ["kinetic_typography", "editorial_callout", "svg_kinetic", "metallic_3d", "none"]},
            "headline": {"type": "string", "maxLength": 32},
            "eyebrow": {"type": "string", "maxLength": 28},
            "accent_hex": {"type": "string", "enum": ["#FFB054", "#F59E0B", "#38BDF8", "#E63946", "#FAF8F4"]},
            "safe_zone": {"type": "string", "enum": ["top_right", "top_left", "bottom_left", "bottom_right"]},
        },
        "required": [
            "niche", "sub_niche", "creative_concept", "narrative_arc", "pacing_style",
            "ordered_shots", "lut_filename", "music_bed_id", "gfx_style",
            "headline", "eyebrow", "accent_hex", "safe_zone",
        ],
    }


def _director_schema(
    *,
    valid_asset_ids: list[str] | None = None,
    valid_luts: list[str] | None = None,
    valid_audio_ids: list[str] | None = None,
    min_shots: int = 1,
    compact_local: bool = False,
) -> dict[str, Any]:
    asset_schema: dict[str, Any] = {"type": "string"}
    if valid_asset_ids:
        asset_schema["enum"] = list(valid_asset_ids)
    lut_schema: dict[str, Any] = {"type": "string"}
    if valid_luts:
        lut_schema["enum"] = list(valid_luts)
    music_schema: dict[str, Any] = {"type": "string"}
    if valid_audio_ids:
        music_schema["enum"] = list(valid_audio_ids)

    shot_props: dict[str, Any] = {
        "asset_id": asset_schema,
        "role": {"type": "string", "enum": ["hook", "establish", "detail", "hero", "resolve"]},
        "narrative_act": {"type": "string", "enum": ["opening", "development", "climax", "resolution"]},
        "duration_s": {"type": "number", "minimum": 1.4, "maximum": 9.0},
        "start_bias": {"type": "string", "enum": ["recommended_window", "early", "middle", "late", "peak_action", "detail"]},
        "explicit_in_ms": {"type": "integer", "minimum": 0},
        "explicit_out_ms": {"type": "integer", "minimum": 800},
        "transition_in": {
            "type": "string",
            "enum": [
                "hard_cut", "fade", "fadeblack", "smoothleft", "smoothright",
                "wipeleft", "wiperight", "whip_pan_left", "whip_pan_right",
                "circlecrop", "CrossZoom", "DirectionalWarp",
            ],
        },
        "transition_ms": {"type": "integer", "minimum": 0, "maximum": 650},
        "speed_factor": {"type": "number", "minimum": 0.65, "maximum": 1.6},
        "zoom_start": {"type": "number", "minimum": 0.95, "maximum": 1.25},
        "zoom_end": {"type": "number", "minimum": 0.95, "maximum": 1.28},
        "reframe_target": {"type": "string", "enum": ["center", "subject_follow", "upper_body", "wide_preserve"]},
        "subject_matte_style": {"type": "string", "enum": ["none", "background_dim_focus", "subtle_rim_glow", "subject_behind_text"]},
        "sfx_cue": {"type": "string", "enum": ["none", "whoosh", "sub_impact", "riser", "pop", "chime"]},
        "audio_bridge": {"type": "string", "enum": ["none", "j_cut", "l_cut"]},
        "rationale": {"type": "string", "maxLength": 72},
    }
    if not compact_local:
        shot_props.update({
            "push_in_zoom": {"type": "number"},
            "beat_synced": {"type": "boolean"},
            "motion_curve": {"type": "string", "enum": ["linear", "ease_in_out", "spring_overshoot", "cubic_bezier"]},
            "effects": {"type": "array", "maxItems": 3, "items": {"type": "string"}},
            "pip_mode": {"type": "string", "enum": ["none", "pip_top_right", "pip_bottom_right", "split_left", "split_right"]},
        })
    shot_req = (
        ["asset_id", "role", "narrative_act", "duration_s", "start_bias", "zoom_start", "zoom_end",
         "reframe_target", "subject_matte_style", "transition_in", "transition_ms", "sfx_cue", "rationale"]
        if compact_local
        else ["asset_id", "role", "duration_s", "transition_in", "transition_ms", "rationale"]
    )
    props: dict[str, Any] = {
        "niche": {"type": "string", "maxLength": 36},
        "sub_niche": {"type": "string", "maxLength": 36},
        "research_reference_principle": {"type": "string", "maxLength": 96},
        "target_audience_insight": {"type": "string", "maxLength": 96},
        "creative_concept": {"type": "string", "maxLength": 110},
        "narrative_arc": {"type": "string", "maxLength": 96},
        "pacing_style": {"type": "string", "enum": ["measured", "balanced", "brisk"]},
        "target_duration_s": {"type": "number", "minimum": 3.0, "maximum": 120.0},
        "ordered_shots": {
            "type": "array",
            "minItems": max(1, min_shots),
            "maxItems": 4 if compact_local else 6,
            "items": {"type": "object", "properties": shot_props, "required": shot_req},
        },
        "lut_filename": lut_schema,
        "lut_intensity": {"type": "number", "minimum": 0.25, "maximum": 0.75},
        "warmth_shift": {"type": "number", "minimum": -0.18, "maximum": 0.18},
        "contrast_boost": {"type": "number", "minimum": 0.95, "maximum": 1.15},
        "saturation_boost": {"type": "number", "minimum": 0.85, "maximum": 1.22},
        "halation_strength": {"type": "number", "minimum": 0.0, "maximum": 0.35},
        "use_licensed_music": {"type": "boolean"},
        "music_bed_id": music_schema,
        "use_contextual_foley": {"type": "boolean"},
        "audio_mood_tags": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 20}},
        "enable_motion_graphic": {"type": "boolean"},
        "motion_style": {"type": "string", "enum": ["none", "editorial_callout", "threejs_accent", "svg_kinetic", "kinetic_typography"]},
        "motion_layers": {
            "type": "array",
            "maxItems": 2,
            "items": {
                "type": "object",
                "properties": {
                    "style": {"type": "string", "enum": ["editorial_callout", "threejs_accent", "svg_kinetic", "kinetic_typography"]},
                    "safe_zone": {"type": "string", "enum": ["bottom_left", "bottom_right", "top_left", "top_right"]},
                    "eyebrow": {"type": "string", "maxLength": 28},
                    "headline": {"type": "string", "maxLength": 36},
                    "subline": {"type": "string", "maxLength": 56},
                    "accent_hex": {"type": "string", "pattern": "^#[0-9a-fA-F]{6}$"},
                    "placement": {"type": "string", "enum": ["opening_beat", "mid_callout", "climax_accent", "closing_beat"]},
                    "shot_index": {"type": "integer", "minimum": 0, "maximum": 4},
                },
                "required": ["style", "safe_zone", "headline", "accent_hex", "placement", "shot_index"],
            },
        },
    }
    if not compact_local:
        props.update({
            "music_gain_db": {"type": "number"},
            "motion_safe_zone": {"type": "string", "enum": ["bottom_left", "bottom_right", "top_left", "top_right", "center_lower"]},
            "motion_eyebrow": {"type": "string", "maxLength": 36},
            "motion_headline": {"type": "string", "maxLength": 48},
            "motion_subline": {"type": "string", "maxLength": 72},
            "motion_accent_hex": {"type": "string"},
            "motion_placement": {"type": "string", "enum": ["opening_beat", "mid_callout", "climax_accent", "closing_beat"]},
            "motion_rationale": {"type": "string", "maxLength": 80},
            "wgsl_custom_brief": {"type": "string"},
            "glsl_custom_brief": {"type": "string"},
        })
    return {
        "type": "object",
        "properties": props,
        "required": [
            "niche", "sub_niche", "research_reference_principle", "creative_concept", "narrative_arc",
            "pacing_style", "target_duration_s", "ordered_shots", "lut_filename", "lut_intensity",
            "use_licensed_music", "music_bed_id", "audio_mood_tags", "enable_motion_graphic", "motion_style", "motion_layers",
        ],
    }


def _clamp_window(
    clip: ClipIntelligence,
    desired_ms: int,
    start_bias: str = "recommended_window",
    explicit_in_ms: int | None = None,
    explicit_out_ms: int | None = None,
) -> tuple[int, int]:
    dur = max(600, clip.duration_ms)
    if (
        explicit_in_ms is not None
        and explicit_out_ms is not None
        and 0 <= explicit_in_ms < explicit_out_ms <= dur
        and explicit_out_ms - explicit_in_ms >= 900
    ):
        return int(explicit_in_ms), int(explicit_out_ms)
    span = max(min(dur, 900), min(dur - 150 if dur > 2200 else dur, desired_ms))
    if explicit_in_ms is not None and 0 <= explicit_in_ms <= max(0, dur - span):
        return explicit_in_ms, min(dur, explicit_in_ms + span)

    if start_bias == "recommended_window" and clip.cuts_ms:
        for window in sorted(clip.best_windows, key=lambda w: -w.quality_score):
            if window.is_usable and window.duration_ms >= 1300:
                return window.start_ms, min(window.end_ms, window.start_ms + span)
    if start_bias == "peak_action" and clip.peak_action_ms > 0:
        in_ms = max(0, min(dur - span, clip.peak_action_ms - span // 2))
        return in_ms, min(dur, in_ms + span)
    if start_bias == "detail" and len(clip.best_windows) >= 2:
        win = clip.best_windows[min(1, len(clip.best_windows) - 1)]
        center = (win.start_ms + win.end_ms) // 2
        in_ms = max(0, min(dur - span, center - span // 2))
        return in_ms, min(dur, in_ms + span)
    if start_bias == "recommended_window":
        rec_span = clip.recommended_out_ms - clip.recommended_in_ms
        if rec_span >= 1400:
            center = (clip.recommended_in_ms + clip.recommended_out_ms) // 2
            in_ms = max(0, min(dur - span, center - span // 2))
            return in_ms, min(dur, in_ms + span)
    if start_bias == "early":
        in_ms = min(220, max(0, dur - span))
    elif start_bias == "late":
        in_ms = max(0, dur - span - min(220, dur // 12))
    else:
        in_ms = max(0, (dur - span) // 2)
    return in_ms, min(dur, in_ms + span)


def _requested_title(prompt, report):
    match = re.search(r'(?im)^\s*(?:opening title|title)\s*:\s*"([^"\n]{1,64})"\s*$', prompt)
    if match and match[1].strip():
        return MotionGraphicDecision(enabled=True, style="kinetic_typography", headline=match[1].strip(),
                                     safe_zone=report.recommended_global_safe_zone,
                                     rationale="Operator supplied the exact opening title.")


def _offline_deterministic_plan(
    report: FootageIntelligenceReport,
    catalog: ResourceCatalog,
    aspect_ratio: str,
    template_id: str,
    user_prompt: str,
    target_duration_s: float | None,
    ai_error: str = "",
) -> AutonomousProductionPlan:
    visuals = [c for c in report.clips if c.asset_kind in ("video", "image")]
    if not visuals:
        raise ValueError("Cannot construct a visual production plan without video or image assets.")

    ranked = sorted(visuals, key=lambda c: c.usable_quality_score, reverse=True)
    contextual = any(word in template_id for word in ("podcast", "documentary", "educat", "tutorial", "interview"))
    hook = visuals[0] if contextual else ranked[0]
    others = [c for c in visuals if c.asset_id != hook.asset_id]
    ordered = [hook, *others]

    title = _requested_title(user_prompt, report)
    # When multiple multi-window beats exist, slice secondary detail re-cuts cleanly across clips
    sequence_entries: list[tuple[ClipIntelligence, str, int, str]] = []
    desired_total = float(target_duration_s or max(14.0, min(22.0, len(ordered) * 3.8)))
    for i, clip in enumerate(ordered):
        in_ms, out_ms = _clamp_window(clip, int(round((desired_total * 1000.0) / max(1, len(ordered)))), "recommended_window")
        sequence_entries.append((clip, "recommended_window", out_ms - in_ms, "hard_cut"))

    shots: list[ShotPlan] = []
    roles = ["hook", "establish", "detail", "hero", "resolve"]
    acts = ["opening", "development", "development", "climax", "resolution"]
    n = len(sequence_entries)
    for i, (clip, bias, span_ms, trans) in enumerate(sequence_entries):
        in_ms, out_ms = _clamp_window(clip, span_ms, bias)
        t_kind = trans if (i > 0 and (out_ms - in_ms) >= 2200) else "hard_cut"
        t_ms = 320 if t_kind != "hard_cut" else 0
        shots.append(
            ShotPlan(
                asset_id=clip.asset_id,
                role=roles[min(i, len(roles) - 1)] if i < n - 1 else "resolve",  # type: ignore[arg-type]
                narrative_act=acts[min(i, len(acts) - 1)] if i < n - 1 else "resolution",  # type: ignore[arg-type]
                in_ms=in_ms,
                out_ms=out_ms,
                scale_mode="fill",
                speed_factor=1.0,
                push_in_zoom=1.05 if clip.camera_motion_class == "static" else 1.0,
                motion_curve="ease_in_out",
                stabilize=clip.camera_shake_index > 0.35,
                transition_in=t_kind,  # type: ignore[arg-type]
                transition_ms=t_ms,
                effects=[],
                audio_bridge="j_cut" if i > 0 and clip.has_audio else "none",
                sfx_cue="none",
                rationale="Deterministic classical fallback: sharpest temporal windows & continuity cuts.",
            )
        )

    lut = catalog.select_lut([report.detected_subject_domain, template_id, "natural", "warm"])
    note = "AI Creative Director unavailable; used classical deterministic planner"
    if ai_error:
        note += f" ({ai_error[:140]})"
    return AutonomousProductionPlan(
        niche=report.detected_subject_domain or "General Visual Production",
        sub_niche=f"{template_id} (offline fallback)",
        research_reference_principle="Classical continuity & sharpness-ordered pacing (AI research unavailable).",
        creative_concept="Deterministic editorial assembly ordered around sharpest camera windows.",
        narrative_arc="Highest-clarity visual hook -> measured middle cuts -> clean resolution.",
        target_duration_s=max(0.5, min(120.0, round(sum((s.out_ms - s.in_ms - s.transition_ms) / 1000.0 for s in shots), 2))),
        aspect_ratio=aspect_ratio if aspect_ratio in ("16:9", "9:16", "1:1") else report.dominant_aspect_ratio,  # type: ignore[arg-type]
        pacing_style="brisk" if template_id in ("viral-shorts", "high-energy-motion") else "balanced",
        director_provider="ai_unavailable",
        director_model="offline_deterministic",
        ai_reasoning_active=False,
        shots=shots,
        color=ColorDirection(lut_filename=lut.filename if lut else "natural_cinematic_v1.cube", lut_intensity=0.45),
        audio=AudioDirection(use_licensed_music=not contextual, use_contextual_foley=False, mood_tags=["warm", "editorial"], beat_sync_cuts=True),
        motion_graphics=title or MotionGraphicDecision(
            enabled=False,
            style="none",
            safe_zone=report.recommended_global_safe_zone,  # type: ignore[arg-type]
            rationale="Motion overlays omitted during offline fallback to avoid generic placeholders.",
        ),
        motion_layers=[title] if title else [],
        planning_notes=[note, f"Prompt hint recorded: {user_prompt[:80]}"],
    )


def plan_creative_production(
    *,
    report: FootageIntelligenceReport,
    catalog: ResourceCatalog,
    ai_hub: AIProviderHub | None,
    aspect_ratio: str | None = None,
    template_id: str = "ai-auto-director",
    user_prompt: str = "",
    target_duration_s: int | None = None,
    editorial_guidance: dict | None = None,
) -> AutonomousProductionPlan:
    """Request an evidence-based edit through the supplied intelligence provider."""
    chosen_aspect = aspect_ratio if aspect_ratio in ("16:9", "9:16", "1:1") else report.dominant_aspect_ratio
    visuals = [c for c in report.clips if c.asset_kind in ("video", "image")]
    by_id = {c.asset_id: c for c in visuals}

    if ai_hub is None:
        return _offline_deterministic_plan(report, catalog, chosen_aspect, template_id, user_prompt, target_duration_s, "ai_hub=None")

    is_local_qwen = bool(getattr(ai_hub.config, "allow_local_qwen", False))
    compact_report = report.to_compact_dict()
    alias_to_id = {f"c{i}": v.asset_id for i, v in enumerate(visuals)}
    id_to_alias = {v.asset_id: f"c{i}" for i, v in enumerate(visuals)}
    by_id_meta = {v.asset_id: v for v in visuals}
    if is_local_qwen:
        compact_clips = []
        for c in compact_report.get("clips", []):
            cid = c["asset_id"]
            if cid not in id_to_alias:
                continue
            vc = by_id_meta.get(cid)
            traj_raw = list(getattr(vc, "subject_trajectory", []) or c.get("subject_trajectory", []))
            traj_spread = (
                [traj_raw[0], traj_raw[len(traj_raw) // 2], traj_raw[-1]]
                if len(traj_raw) >= 3
                else traj_raw
            )
            compact_clips.append({
                "clip": id_to_alias[cid],
                "dur_ms": c["duration_ms"],
                "motion": c["camera_motion_class"],
                "peak_ms": c["peak_action_ms"],
                "free_zones": c.get("free_safe_zones", [])[:2],
                "human": c.get("human_presence_fraction", 0.0),
                "traj": [{"ms": t.get("ms"), "cx": t.get("cx"), "cy": t.get("cy")} for t in traj_spread],
                "summary": c.get("semantic_summary", ""),
                "prog": c.get("temporal_progression", ""),
                "mood": c.get("lighting_mood", ""),
                "audio": c.get("audio_character", ""),
            })
        compact_report = {
            "aspect": compact_report["dominant_aspect_ratio"],
            "raw_ms": compact_report["total_raw_video_ms"],
            "domain": compact_report["detected_subject_domain"],
            "overview": compact_report["semantic_overview"],
            "safe_zone": compact_report["recommended_global_safe_zone"],
            "order_hint": [id_to_alias[x] for x in compact_report.get("story_order_hint", []) if x in id_to_alias],
            "clips": compact_clips,
        }
        catalog_info = {
            "luts": [l.filename for l in catalog.list_luts()],
            "music": [f"{a.resource_id}({a.kind}:{','.join(a.mood_tags[:2])})" for a in catalog.list_audio_beds()],
        }
    else:
        catalog_info = catalog.summary_for_director()
    transcript_hint = ""
    if any(getattr(v, "transcript_words", None) for v in visuals):
        lines = []
        for v in visuals:
            if v.transcript_words:
                seg_preview = " ".join(f"[{w['start']:.1f}s:{w['text']}]" for w in v.transcript_words[:28])
                lines.append(f"  * {id_to_alias.get(v.asset_id, v.asset_id)} ({v.transcript_language}): {seg_preview}")
        if lines:
            transcript_hint = "Speech Transcripts:\n" + "\n".join(lines) + "\n"

    raw_dur_s = round(max(4.0, report.total_raw_video_ms / 1000.0), 1)
    effective_target_s = (
        round(min(float(target_duration_s), raw_dur_s), 1)
        if target_duration_s and len(visuals) == 1
        else (target_duration_s or raw_dur_s)
    )
    has_speech = any(getattr(v, "transcript_words", None) for v in visuals)
    min_shots_req = (
        3 if (is_local_qwen and report.total_raw_video_ms >= 8000 and not has_speech)
        else (2 if (is_local_qwen and report.total_raw_video_ms >= 4500 and not has_speech) else 1)
    )

    prompt = (
        "You are LeafRay's Chief AI Creative Director, Audience Researcher, and Audiovisual Choreographer.\n"
        "Using ONLY verified project telemetry, Vision insights, MediaPipe subject trajectories, Whisper speech transcripts, and editorial craft:\n"
        "1. Write original niche, sub_niche, creative_concept, and narrative_arc grounded in the actual footage & user prompt.\n"
        "2. Build 3-4 distinct progressing story beats (`ordered_shots`, summed durations approaching Target s; progress `narrative_act` `opening`->`climax`->`resolution` and `bias` `early`->`peak_action`->`late`). Vary `zoom` (avoid static `1.0->1.0` on all shots—use `subject_follow` gentle `1.0->1.08`/`1.04->1.14`/`1.14->1.0` push/pull that keeps subjects framed), `matte` (`subtle_rim_glow`/`background_dim_focus`/`subject_behind_text` only where humans benefit), `trans`, and `sfx` intentionally per beat.\n"
        "3. Pick matching `lut_filename`, `music_bed_id` (match sport/cafe/documentary mood!), `gfx_style` (`metallic_3d` for metallic title reveals, `kinetic_typography`/`editorial_callout`/`svg_kinetic` otherwise), and crisp `headline`/`eyebrow`/`accent_hex`/`safe_zone` in `free_zones`.\n"
        "Zero tools. Output strictly concise single-line JSON matching schema.\n"
        f"Aspect: {chosen_aspect} | Template: {template_id} | Target s: {effective_target_s}\n"
        f"User Prompt: {user_prompt!r}\n"
        f"{transcript_hint}"
        f"Footage Intelligence:\n{json.dumps(compact_report, separators=(',', ':'))}\n"
        f"Catalog:\n{json.dumps(catalog_info, separators=(',', ':'))}\n"
    )
    effort_lvl = "medium"
    dir_schema = _director_schema_local(
        clip_aliases=list(alias_to_id.keys()),
        valid_luts=[l.filename for l in catalog.list_luts()],
        valid_audio_ids=[a.resource_id for a in catalog.list_audio_beds()],
        min_shots=min_shots_req,
    ) if is_local_qwen else _director_schema()
    res = ai_hub.request_structured(
        task_kind="ai_creative_direction_and_research",
        prompt=prompt,
        schema=dir_schema,
        prefer_antigravity=True,
        effort=effort_lvl,
        escalation_effort="medium",
        max_output_tokens=640 if is_local_qwen else 3000,
        temperature=0.32,
    )
    if not res.ok or not res.is_real_ai or not res.payload:
        return _offline_deterministic_plan(
            report, catalog, chosen_aspect, template_id, user_prompt, target_duration_s, res.error_detail
        )

    data = res.payload
    raw_shots = data.get("ordered_shots") or []
    shots: list[ShotPlan] = []
    valid_transitions = (
        "hard_cut", "fade", "fadeblack", "smoothleft", "smoothright", "wipeleft", "wiperight",
        "whip_pan_left", "whip_pan_right", "circlecrop", "CrossZoom", "DirectionalWarp", "custom_glsl",
    )

    clip_cursors: dict[str, int] = {}
    for idx, rs in enumerate(raw_shots[:24]):
        raw_aid = str(rs.get("asset_id") or rs.get("clip") or "")
        aid = alias_to_id.get(raw_aid, raw_aid)
        clip = by_id.get(aid)
        if clip is None:
            continue
        dur_ms = int(round(max(1.2, min(12.0, float(rs.get("dur_s") or rs.get("duration_s") or 3.0))) * 1000))
        exp_in = rs.get("explicit_in_ms")
        exp_out = rs.get("explicit_out_ms")
        bias = str(rs.get("bias") or rs.get("start_bias") or "recommended_window")
        if exp_in is None and aid in clip_cursors and len(raw_shots) > len({str(x.get("asset_id") or x.get("clip")) for x in raw_shots}):
            prev_end = clip_cursors[aid]
            rem_shots = max(1, sum(1 for x in raw_shots[idx:] if alias_to_id.get(str(x.get("asset_id") or x.get("clip") or ""), str(x.get("asset_id") or x.get("clip") or "")) == aid))
            avail = max(1200, clip.duration_ms - prev_end)
            use_span = min(avail, dur_ms) if rem_shots > 1 else min(avail, max(dur_ms, 9500) if avail <= 12000 else dur_ms)
            if prev_end < clip.duration_ms - 900:
                in_ms = prev_end
                out_ms = min(clip.duration_ms, in_ms + max(1200, use_span))
            else:
                in_ms, out_ms = _clamp_window(clip, dur_ms, bias, None, None)
        else:
            in_ms, out_ms = _clamp_window(
                clip,
                dur_ms,
                bias,
                int(exp_in) if isinstance(exp_in, int) else None,
                int(exp_out) if isinstance(exp_out, int) else None,
            )
            if idx == 0 and aid not in clip_cursors and in_ms < 450 and len(visuals) == 1:
                in_ms = 0
                out_ms = min(clip.duration_ms, max(in_ms + 1200, dur_ms))
        clip_cursors[aid] = out_ms
        t_in = str(rs.get("trans") or rs.get("transition_in") or "hard_cut")
        if t_in not in valid_transitions:
            t_in = "hard_cut"
        t_ms = int(rs.get("transition_ms") or (280 if t_in != "hard_cut" else 0))
        if idx == 0 or t_in == "hard_cut" or (out_ms - in_ms) < 1600:
            t_in, t_ms = "hard_cut", 0
        else:
            t_ms = max(180, min(650, t_ms or 280))
        speed = max(0.55, min(1.75, float(rs.get("speed") or rs.get("speed_factor") or 1.0)))
        if clip.transcript_words and not report.has_external_audio_assets:
            speed = 1.0
        zoom_pair = str(rs.get("zoom") or "")
        if "->" in zoom_pair:
            zp = zoom_pair.split("->", 1)
            z_start = max(0.95, min(1.30, float(zp[0])))
            z_end = max(0.95, min(1.30, float(zp[1])))
            zoom = max(z_start, z_end)
        else:
            zoom = max(0.95, min(1.28, float(rs.get("push_in_zoom") or (1.05 if clip.camera_motion_class == "static" else 1.0))))
            z_start = max(0.95, min(1.30, float(rs.get("zoom_start") if rs.get("zoom_start") is not None else 1.0)))
            z_end = max(0.95, min(1.30, float(rs.get("zoom_end") if rs.get("zoom_end") is not None else zoom)))
        reframe = str(rs.get("reframe") or rs.get("reframe_target") or ("subject_follow" if clip.human_presence_fraction >= 0.15 else "center"))
        if reframe not in ("center", "subject_follow", "upper_body", "wide_preserve"):
            reframe = "subject_follow"
        matte_style = str(rs.get("matte") or rs.get("subject_matte_style") or "none")
        if matte_style not in ("none", "background_dim_focus", "subtle_rim_glow", "subject_behind_text"):
            matte_style = "none"
        if clip.human_presence_fraction < 0.08:
            matte_style = "none"
        beat_synced = bool(rs.get("beat_synced", False))
        curve_kind = str(rs.get("motion_curve") or "cubic_bezier")
        if curve_kind not in ("linear", "ease_in_out", "spring_overshoot", "cubic_bezier"):
            curve_kind = "cubic_bezier"
        role = str(rs.get("role") or "establish")
        if role not in ("hook", "establish", "detail", "hero", "resolve"):
            role = "establish"
        act = str(rs.get("narrative_act") or "development")
        if act not in ("opening", "development", "climax", "resolution"):
            act = "development"
        bridge = str(rs.get("audio_bridge") or "none")
        if bridge not in ("none", "j_cut", "l_cut"):
            bridge = "none"
        sfx = str(rs.get("sfx") or rs.get("sfx_cue") or "none")
        if sfx not in ("none", "whoosh", "sub_impact", "riser", "pop", "chime"):
            sfx = "none"
        pip = str(rs.get("pip_mode") or "none")
        if pip not in ("none", "pip_top_right", "pip_bottom_right", "split_left", "split_right"):
            pip = "none"
        effs = [str(e) for e in (rs.get("effects") or [])[:6]]
        shots.append(
            ShotPlan(
                asset_id=aid,
                role=role,  # type: ignore[arg-type]
                narrative_act=act,  # type: ignore[arg-type]
                in_ms=in_ms,
                out_ms=out_ms,
                scale_mode="fill",
                speed_factor=speed,
                push_in_zoom=max(z_start, z_end),
                zoom_start=z_start,
                zoom_end=z_end,
                reframe_target=reframe,  # type: ignore[arg-type]
                subject_matte_style=matte_style,  # type: ignore[arg-type]
                beat_synced=beat_synced,
                motion_curve=curve_kind,  # type: ignore[arg-type]
                stabilize=clip.camera_shake_index > 0.32,
                transition_in=t_in,  # type: ignore[arg-type]
                transition_ms=t_ms,
                apply_lk_focus_nudge=bool(clip.tracked_anchor_norm) and role in ("detail", "hero", "establish"),
                effects=effs,
                audio_bridge=bridge,  # type: ignore[arg-type]
                sfx_cue=sfx,  # type: ignore[arg-type]
                pip_mode=pip,  # type: ignore[arg-type]
                rationale=str(rs.get("rationale") or "")[:260],
            )
        )

    if not shots:
        return _offline_deterministic_plan(
            report, catalog, chosen_aspect, template_id, user_prompt, target_duration_s, "empty_ordered_shots"
        )

    valid_luts = {l.filename for l in catalog.list_luts()}
    lut_name = str(data.get("lut_filename") or "")
    if lut_name not in valid_luts:
        chosen_lut = catalog.select_lut([str(data.get("niche") or ""), report.detected_subject_domain, template_id])
        lut_name = chosen_lut.filename if chosen_lut else "natural_cinematic_v1.cube"

    def _clean_hex(raw_hex: Any) -> str:
        val = str(raw_hex or "#D4A359").strip()
        if len(val) == 7 and val.startswith("#") and all(ch in "0123456789abcdefABCDEF" for ch in val[1:]):
            return val
        return "#D4A359"

    def _parse_motion_dict(raw_m: dict[str, Any], *, force_enabled: bool = True) -> MotionGraphicDecision:
        raw_style = str(raw_m.get("style") or raw_m.get("motion_style") or raw_m.get("gfx_style") or ("editorial_callout" if force_enabled else "none"))
        reg_id = str(raw_m.get("registry_id") or "")
        if raw_style == "metallic_3d":
            m_style = "custom_authored"
            reg_id = reg_id or "fx-forge"
        else:
            m_style = raw_style
        if m_style not in ("none", "editorial_callout", "threejs_accent", "svg_kinetic", "kinetic_typography", "custom_authored"):
            m_style = "editorial_callout" if force_enabled else "none"
        sz = str(raw_m.get("safe_zone") or raw_m.get("motion_safe_zone") or report.recommended_global_safe_zone)
        if sz not in ("bottom_left", "bottom_right", "top_left", "top_right", "center_lower"):
            sz = report.recommended_global_safe_zone
        s_idx = raw_m.get("shot_index")
        target_clip = (
            by_id.get(shots[s_idx].asset_id)
            if isinstance(s_idx, int) and 0 <= s_idx < len(shots)
            else (visuals[0] if visuals else None)
        )
        if target_clip is not None and target_clip.human_presence_fraction >= 0.2 and sz in ("bottom_left", "bottom_right", "top_left", "top_right"):
            safe_order = list(getattr(target_clip, "free_safe_zones", []) or [])
            if safe_order and sz not in safe_order[:2]:
                sz = safe_order[0]
        place = str(raw_m.get("placement") or raw_m.get("motion_placement") or "opening_beat")
        if place not in ("opening_beat", "mid_callout", "climax_accent", "closing_beat"):
            place = "opening_beat"
        dur_m = int(raw_m.get("duration_ms") or 2800)
        head_str = str(raw_m.get("headline") or raw_m.get("motion_headline") or "")[:64]
        return MotionGraphicDecision(
            enabled=force_enabled and m_style != "none" and bool(head_str.strip()),
            registry_id=reg_id,
            style=m_style if force_enabled else "none",  # type: ignore[arg-type]
            safe_zone=sz,  # type: ignore[arg-type]
            eyebrow=str(raw_m.get("eyebrow") or raw_m.get("motion_eyebrow") or "")[:48],
            headline=head_str,
            subline=str(raw_m.get("subline") or raw_m.get("motion_subline") or "")[:96],
            accent_hex=_clean_hex(raw_m.get("accent_hex") or raw_m.get("motion_accent_hex")),
            placement=place,  # type: ignore[arg-type]
            shot_index=int(s_idx) if isinstance(s_idx, int) and 0 <= s_idx < len(shots) else 0,
            duration_ms=max(1000, min(6000, dur_m)),
            custom_brief=str(raw_m.get("custom_brief") or "")[:320],
            rationale=str(raw_m.get("rationale") or raw_m.get("motion_rationale") or "")[:220],
        )

    parsed_layers: list[MotionGraphicDecision] = []
    for ml in (data.get("motion_layers") or [])[:4]:
        if isinstance(ml, dict):
            parsed = _parse_motion_dict(ml, force_enabled=True)
            if parsed.enabled:
                parsed_layers.append(parsed)

    mg_top_enabled = bool(data.get("enable_motion_graphic", data.get("gfx_style", "none") != "none" or bool(parsed_layers)))
    if not parsed_layers and mg_top_enabled:
        single = _parse_motion_dict(data, force_enabled=True)
        if single.enabled:
            parsed_layers.append(single)

    title = _requested_title(user_prompt, report)
    if title:
        parsed_layers = [title] + [layer for layer in parsed_layers if layer.placement != "opening_beat"
                                   and layer.headline != title.headline][:2]
    primary_mg = (
        parsed_layers[0]
        if parsed_layers
        else MotionGraphicDecision(
            enabled=False,
            style="none",
            safe_zone=report.recommended_global_safe_zone,  # type: ignore[arg-type]
        )
    )

    return AutonomousProductionPlan(
        niche=str(data.get("niche") or report.detected_subject_domain or "Creative Production"),
        sub_niche=str(data.get("sub_niche") or template_id),
        research_reference_principle=str(data.get("research_reference_principle") or "")[:260],
        target_audience_insight=str(data.get("target_audience_insight") or "")[:260],
        creative_concept=str(data.get("creative_concept") or "Editorial sequence driven by audiovisual choreography."),
        narrative_arc=str(data.get("narrative_arc") or "Hook -> Development -> Climax -> Resolution."),
        target_duration_s=max(0.5, min(120.0, round(sum(((s.out_ms - s.in_ms) / s.speed_factor - s.transition_ms) / 1000.0 for s in shots), 2))),
        aspect_ratio=chosen_aspect,  # type: ignore[arg-type]
        pacing_style=data.get("pacing_style") if data.get("pacing_style") in ("measured", "balanced", "brisk") else "balanced",
        director_provider=res.provider,
        director_model=res.model,
        ai_reasoning_active=True,
        shots=shots,
        color=ColorDirection(
            lut_filename=lut_name,
            lut_intensity=max(0.25, min(0.75, float(data.get("lut_intensity", 0.48)))),
            warmth_shift=max(-0.18, min(0.18, float(data.get("warmth_shift", 0.0)))),
            contrast_boost=max(0.95, min(1.15, float(data.get("contrast_boost", 1.05)))),
            saturation_boost=max(0.85, min(1.22, float(data.get("saturation_boost", 1.06)))),
            halation_strength=max(0.0, min(0.32, float(data.get("halation_strength", 0.14)))),
        ),
        audio=AudioDirection(
            use_licensed_music=bool(data.get("use_licensed_music", True)),
            use_contextual_foley=bool(data.get("use_contextual_foley", True)),
            music_bed_id=str(data.get("music_bed_id") or "")[:64],
            music_gain_db=max(-26.0, min(-7.0, float(data.get("music_gain_db", -13.0)))),
            mood_tags=[str(t) for t in (data.get("audio_mood_tags") or ["warm", "editorial"])][:6],
            preserve_original_audio=True,
            ambient_mix_gain=0.35,
            target_lufs=-14.0,
            beat_sync_cuts=True,
        ),
        motion_graphics=primary_mg,
        motion_layers=parsed_layers,
        custom_optical=CustomOpticalSpecDecision(
            enabled=True,
            wgsl_custom_brief=str(data.get("wgsl_custom_brief") or "")[:320],
            glsl_custom_brief=str(data.get("glsl_custom_brief") or "")[:320],
        ),
        planning_notes=[f"Planned by {res.provider} ({res.model}, effort={res.effort}) in {res.latency_ms}ms."],
    )
