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
    push_in_zoom: float = Field(default=1.04, ge=0.92, le=1.22)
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
    halation_strength: float = Field(default=0.14, ge=0.0, le=0.45)
    grain_strength: float = Field(default=3.5, ge=0.0, le=12.0)
    vignette_strength: float = Field(default=0.14, ge=0.0, le=0.40)


class AudioDirection(StrictPlanModel):
    use_licensed_music: bool = True
    use_contextual_foley: bool = True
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


def _director_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "niche": {"type": "string"},
            "sub_niche": {"type": "string"},
            "research_reference_principle": {"type": "string"},
            "target_audience_insight": {"type": "string"},
            "creative_concept": {"type": "string"},
            "narrative_arc": {"type": "string"},
            "pacing_style": {"type": "string", "enum": ["measured", "balanced", "brisk"]},
            "target_duration_s": {"type": "number"},
            "ordered_shots": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "asset_id": {"type": "string"},
                        "role": {"type": "string", "enum": ["hook", "establish", "detail", "hero", "resolve"]},
                        "narrative_act": {"type": "string", "enum": ["opening", "development", "climax", "resolution"]},
                        "duration_s": {"type": "number"},
                        "start_bias": {"type": "string", "enum": ["recommended_window", "early", "middle", "late", "peak_action", "detail"]},
                        "explicit_in_ms": {"type": "integer"},
                        "transition_in": {
                            "type": "string",
                            "enum": [
                                "hard_cut", "fade", "fadeblack", "smoothleft", "smoothright",
                                "wipeleft", "wiperight", "whip_pan_left", "whip_pan_right",
                                "circlecrop", "CrossZoom", "DirectionalWarp", "custom_glsl",
                            ],
                        },
                        "transition_ms": {"type": "integer"},
                        "speed_factor": {"type": "number"},
                        "push_in_zoom": {"type": "number"},
                        "motion_curve": {"type": "string", "enum": ["linear", "ease_in_out", "spring_overshoot", "cubic_bezier"]},
                        "effects": {"type": "array", "items": {"type": "string"}},
                        "audio_bridge": {"type": "string", "enum": ["none", "j_cut", "l_cut"]},
                        "sfx_cue": {"type": "string", "enum": ["none", "whoosh", "sub_impact", "riser", "pop", "chime"]},
                        "pip_mode": {"type": "string", "enum": ["none", "pip_top_right", "pip_bottom_right", "split_left", "split_right"]},
                        "rationale": {"type": "string"},
                    },
                    "required": ["asset_id", "role", "duration_s", "transition_in", "transition_ms", "rationale"],
                },
            },
            "lut_filename": {"type": "string"},
            "lut_intensity": {"type": "number"},
            "warmth_shift": {"type": "number"},
            "contrast_boost": {"type": "number"},
            "halation_strength": {"type": "number"},
            "use_licensed_music": {"type": "boolean"},
            "use_contextual_foley": {"type": "boolean"},
            "audio_mood_tags": {"type": "array", "items": {"type": "string"}},
            "enable_motion_graphic": {"type": "boolean"},
            "motion_style": {"type": "string", "enum": ["none", "editorial_callout", "threejs_accent", "svg_kinetic", "kinetic_typography", "custom_authored"]},
            "motion_safe_zone": {"type": "string", "enum": ["bottom_left", "bottom_right", "top_left", "top_right", "center_lower"]},
            "motion_eyebrow": {"type": "string"},
            "motion_headline": {"type": "string"},
            "motion_subline": {"type": "string"},
            "motion_accent_hex": {"type": "string"},
            "motion_placement": {"type": "string", "enum": ["opening_beat", "mid_callout", "climax_accent", "closing_beat"]},
            "motion_rationale": {"type": "string"},
            "motion_layers": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "style": {"type": "string", "enum": ["editorial_callout", "threejs_accent", "svg_kinetic", "kinetic_typography", "custom_authored"]},
                        "safe_zone": {"type": "string", "enum": ["bottom_left", "bottom_right", "top_left", "top_right", "center_lower"]},
                        "eyebrow": {"type": "string"},
                        "headline": {"type": "string"},
                        "subline": {"type": "string"},
                        "accent_hex": {"type": "string"},
                        "placement": {"type": "string", "enum": ["opening_beat", "mid_callout", "climax_accent", "closing_beat"]},
                        "shot_index": {"type": "integer"},
                        "duration_ms": {"type": "integer"},
                        "custom_brief": {"type": "string"},
                        "rationale": {"type": "string"},
                    },
                    "required": ["style", "headline", "placement"],
                },
            },
            "wgsl_custom_brief": {"type": "string"},
            "glsl_custom_brief": {"type": "string"},
        },
        "required": [
            "niche", "sub_niche", "research_reference_principle", "creative_concept", "narrative_arc",
            "pacing_style", "target_duration_s", "ordered_shots", "lut_filename", "lut_intensity",
            "use_licensed_music", "audio_mood_tags", "enable_motion_graphic", "motion_style",
        ],
    }


def _clamp_window(
    clip: ClipIntelligence,
    desired_ms: int,
    start_bias: str = "recommended_window",
    explicit_in_ms: int | None = None,
) -> tuple[int, int]:
    dur = max(600, clip.duration_ms)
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

    prompt = (
        "You are LeafRay's Chief AI Creative Director, Audience Researcher, and Audiovisual Choreographer.\n"
        "Using ONLY verified project telemetry, multimodal Vision insights, and editorial craft principles:\n"
        "1. Articulate a niche/sub-niche, audience insight, original editorial reference principle, and creative concept rooted in what the footage actually depicts.\n"
        "2. Use story_order_hint and temporal_progression when supported by the actual footage. "
        "Choose enough distinct shots to establish the subject, develop the action and land the payoff. "
        "Preserve the original chronology and speech when context depends on it.\n"
        "3. Pick cut points for action, change of information, breath or a measured beat. "
        "Use speed adjustments, focus shifts, slow holds, split screens or picture-in-picture only where they serve a named beat.\n"
        "4. Use restrained optical effects, motivated transitions, and unobtrusive audio bridges. "
        "Favor stable skin tones and intelligible dialogue. Preserve safe margins and any key in-frame details.\n"
        "5. Place original readable graphics when they clarify the story. Ground any headline in verified content. "
        "Supply a custom composition brief when the project benefits from an original animation.\n"
        "Zero tools allowed. Output strictly valid JSON matching schema.\n"
        f"Requested Aspect Ratio: {chosen_aspect}\n"
        f"Template Context: {template_id}\n"
        f"Editorial guidance (adapt to the available evidence): {editorial_guidance or {}}\n"
        f"User Prompt: {user_prompt!r}\n"
        f"Target Duration Override: {target_duration_s}\n"
        f"Footage Intelligence Report:\n{json.dumps(report.to_compact_dict(), separators=(',', ':'))}\n"
        f"Verified Resource Catalog:\n{catalog.summary_for_director()}\n"
    )
    effort_lvl = "medium"
    res = ai_hub.request_structured(
        task_kind="ai_creative_direction_and_research",
        prompt=prompt,
        schema=_director_schema(),
        prefer_antigravity=True,
        effort=effort_lvl,
        escalation_effort="medium",
        max_output_tokens=3000,
        temperature=0.35,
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

    for idx, rs in enumerate(raw_shots[:24]):
        aid = str(rs.get("asset_id") or "")
        clip = by_id.get(aid)
        if clip is None:
            continue
        dur_ms = int(round(max(1.3, min(7.0, float(rs.get("duration_s", 3.0)))) * 1000))
        exp_in = rs.get("explicit_in_ms")
        in_ms, out_ms = _clamp_window(
            clip,
            dur_ms,
            str(rs.get("start_bias") or "recommended_window"),
            int(exp_in) if isinstance(exp_in, int) else None,
        )
        t_in = str(rs.get("transition_in") or "hard_cut")
        if t_in not in valid_transitions:
            t_in = "hard_cut"
        t_ms = int(rs.get("transition_ms") or 0)
        if idx == 0 or t_in == "hard_cut" or (out_ms - in_ms) < 1800:
            t_in, t_ms = "hard_cut", 0
        else:
            t_ms = max(200, min(650, t_ms or 340))
        speed = max(0.65, min(1.65, float(rs.get("speed_factor") or 1.0)))
        zoom = max(0.95, min(1.18, float(rs.get("push_in_zoom") or (1.05 if clip.camera_motion_class == "static" else 1.0))))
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
        sfx = str(rs.get("sfx_cue") or "none")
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
                push_in_zoom=zoom,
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
        m_style = str(raw_m.get("style") or raw_m.get("motion_style") or ("editorial_callout" if force_enabled else "none"))
        if m_style not in ("none", "editorial_callout", "threejs_accent", "svg_kinetic", "kinetic_typography", "custom_authored"):
            m_style = "editorial_callout" if force_enabled else "none"
        sz = str(raw_m.get("safe_zone") or raw_m.get("motion_safe_zone") or report.recommended_global_safe_zone)
        if sz not in ("bottom_left", "bottom_right", "top_left", "top_right", "center_lower"):
            sz = report.recommended_global_safe_zone
        place = str(raw_m.get("placement") or raw_m.get("motion_placement") or "opening_beat")
        if place not in ("opening_beat", "mid_callout", "climax_accent", "closing_beat"):
            place = "opening_beat"
        s_idx = raw_m.get("shot_index")
        dur_m = int(raw_m.get("duration_ms") or 2800)
        return MotionGraphicDecision(
            enabled=force_enabled and m_style != "none" and bool(str(raw_m.get("headline") or raw_m.get("motion_headline") or "").strip()),
            style=m_style if force_enabled else "none",  # type: ignore[arg-type]
            safe_zone=sz,  # type: ignore[arg-type]
            eyebrow=str(raw_m.get("eyebrow") or raw_m.get("motion_eyebrow") or "")[:48],
            headline=str(raw_m.get("headline") or raw_m.get("motion_headline") or "")[:64],
            subline=str(raw_m.get("subline") or raw_m.get("motion_subline") or "")[:96],
            accent_hex=_clean_hex(raw_m.get("accent_hex") or raw_m.get("motion_accent_hex")),
            placement=place,  # type: ignore[arg-type]
            shot_index=int(s_idx) if isinstance(s_idx, int) and 0 <= s_idx < len(shots) else None,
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

    mg_top_enabled = bool(data.get("enable_motion_graphic", bool(parsed_layers)))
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
            lut_intensity=max(0.25, min(0.70, float(data.get("lut_intensity", 0.48)))),
            warmth_shift=max(-0.15, min(0.15, float(data.get("warmth_shift", 0.0)))),
            contrast_boost=max(0.95, min(1.12, float(data.get("contrast_boost", 1.04)))),
            halation_strength=max(0.0, min(0.32, float(data.get("halation_strength", 0.14)))),
        ),
        audio=AudioDirection(
            use_licensed_music=bool(data.get("use_licensed_music", True)),
            use_contextual_foley=bool(data.get("use_contextual_foley", True)),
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
