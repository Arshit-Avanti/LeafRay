"""Autonomous Research Intelligence & Hierarchical Temporal AI Creative Director.

Prefers Antigravity (`agy.exe`) for complex creative direction, research, and
hierarchical timeline planning; strictly allows ONLY `gemini-3.8-flash` for Gemini
fallback/routine duties; never disguises offline fallback as AI reasoning.
"""

from __future__ import annotations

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
    speed_factor: float = Field(default=1.0, ge=0.75, le=1.45)
    push_in_zoom: float = Field(default=1.04, ge=1.0, le=1.18)
    stabilize: bool = False
    exposure_gain: float = Field(default=0.0, ge=-0.25, le=0.25)
    transition_in: Literal["hard_cut", "fade", "fadeblack", "smoothleft", "wipeleft", "CrossZoom", "DirectionalWarp"] = "hard_cut"
    transition_ms: int = Field(default=0, ge=0, le=900)
    apply_lk_focus_nudge: bool = False
    rationale: str = Field(default="", max_length=240)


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
    use_contextual_foley: bool = False
    mood_tags: list[str] = Field(default_factory=lambda: ["warm", "editorial"])
    preserve_original_audio: bool = True
    ambient_mix_gain: float = Field(default=0.35, ge=0.0, le=1.0)
    target_lufs: float = Field(default=-14.0, ge=-18.0, le=-12.0)
    beat_sync_cuts: bool = True


class MotionGraphicDecision(StrictPlanModel):
    enabled: bool = False
    style: Literal["none", "editorial_callout", "threejs_accent"] = "none"
    safe_zone: Literal["bottom_left", "bottom_right", "top_left", "top_right", "center_lower"] = "bottom_left"
    eyebrow: str = Field(default="", max_length=48)
    headline: str = Field(default="", max_length=64)
    subline: str = Field(default="", max_length=96)
    accent_hex: str = Field(default="#D4A359", pattern=r"^#[0-9a-fA-F]{6}$")
    placement: Literal["opening_beat", "closing_beat"] = "opening_beat"
    duration_ms: int = Field(default=3200, ge=1500, le=5000)
    rationale: str = Field(default="", max_length=200)


class CustomOpticalSpecDecision(StrictPlanModel):
    enabled: bool = True
    pass_name: str = Field(default="filmic_optical_finisher", max_length=48)
    chromatic_aberration: float = Field(default=0.0012, ge=0.0, le=0.004)
    halation: float = Field(default=0.14, ge=0.0, le=0.4)
    grain: float = Field(default=0.024, ge=0.0, le=0.08)
    vignette: float = Field(default=0.16, ge=0.0, le=0.45)


class AutonomousProductionPlan(StrictPlanModel):
    niche: str
    sub_niche: str
    research_reference_principle: str = ""
    creative_concept: str
    narrative_arc: str
    macro_narrative_acts: list[str] = Field(default_factory=lambda: ["opening_hook", "process_development", "hero_climax", "clean_resolve"])
    target_duration_s: float = Field(ge=2.0, le=90.0)
    aspect_ratio: Literal["16:9", "9:16", "1:1"]
    pacing_style: Literal["measured", "balanced", "brisk"] = "balanced"
    director_provider: str = "ai_unavailable"
    director_model: str = "offline_deterministic"
    ai_reasoning_active: bool = False
    shots: list[ShotPlan] = Field(min_length=1, max_length=16)
    color: ColorDirection = Field(default_factory=ColorDirection)
    audio: AudioDirection = Field(default_factory=AudioDirection)
    motion_graphics: MotionGraphicDecision = Field(default_factory=MotionGraphicDecision)
    custom_optical: CustomOpticalSpecDecision = Field(default_factory=CustomOpticalSpecDecision)
    planning_notes: list[str] = Field(default_factory=list)


def _director_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "niche": {"type": "string"},
            "sub_niche": {"type": "string"},
            "research_reference_principle": {"type": "string"},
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
                        "start_bias": {"type": "string", "enum": ["recommended_window", "early", "middle", "late"]},
                        "transition_in": {"type": "string", "enum": ["hard_cut", "fade", "fadeblack", "smoothleft", "wipeleft", "CrossZoom", "DirectionalWarp"]},
                        "transition_ms": {"type": "integer"},
                        "speed_factor": {"type": "number"},
                        "push_in_zoom": {"type": "number"},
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
            "motion_style": {"type": "string", "enum": ["none", "editorial_callout", "threejs_accent"]},
            "motion_safe_zone": {"type": "string", "enum": ["bottom_left", "bottom_right", "top_left", "top_right", "center_lower"]},
            "motion_eyebrow": {"type": "string"},
            "motion_headline": {"type": "string"},
            "motion_subline": {"type": "string"},
            "motion_accent_hex": {"type": "string"},
            "motion_placement": {"type": "string", "enum": ["opening_beat", "closing_beat"]},
            "motion_rationale": {"type": "string"},
        },
        "required": [
            "niche", "sub_niche", "research_reference_principle", "creative_concept", "narrative_arc",
            "pacing_style", "target_duration_s", "ordered_shots", "lut_filename", "lut_intensity",
            "use_licensed_music", "audio_mood_tags", "enable_motion_graphic", "motion_style",
        ],
    }


def _clamp_window(clip: ClipIntelligence, desired_ms: int, start_bias: str = "recommended_window") -> tuple[int, int]:
    dur = max(1200, clip.duration_ms)
    span = max(1600, min(dur - 200 if dur > 2000 else dur, desired_ms))
    if start_bias == "recommended_window":
        rec_span = clip.recommended_out_ms - clip.recommended_in_ms
        if rec_span >= 1500:
            center = (clip.recommended_in_ms + clip.recommended_out_ms) // 2
            in_ms = max(0, min(dur - span, center - span // 2))
            return in_ms, in_ms + span
    if start_bias == "early":
        in_ms = min(250, max(0, dur - span))
    elif start_bias == "late":
        in_ms = max(0, dur - span - min(250, dur // 10))
    else:
        in_ms = max(0, (dur - span) // 2)
    return in_ms, min(dur, in_ms + span)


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
    hook = ranked[0]
    others = [c for c in visuals if c.asset_id != hook.asset_id]
    ordered = [hook, *others]
    desired_total = float(target_duration_s or max(14.0, min(24.0, len(ordered) * 4.0)))

    shots: list[ShotPlan] = []
    roles = ["hook", "establish", "detail", "hero", "resolve"]
    acts = ["opening", "development", "development", "climax", "resolution"]
    n = len(ordered)
    per_ms = int(round((desired_total * 1000.0) / n))

    for i, clip in enumerate(ordered):
        in_ms, out_ms = _clamp_window(clip, per_ms, "recommended_window")
        t_kind = "fade" if (i > 0 and i % 2 == 1 and (out_ms - in_ms) >= 2400) else "hard_cut"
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
                push_in_zoom=1.04 if clip.camera_motion_class == "static" else 1.0,
                stabilize=clip.camera_shake_index > 0.35,
                transition_in=t_kind,  # type: ignore[arg-type]
                transition_ms=t_ms,
                rationale="Deterministic classical fallback: sharpest motion/exposure window.",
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
        target_duration_s=round(sum((s.out_ms - s.in_ms - s.transition_ms) / 1000.0 for s in shots), 2),
        aspect_ratio=aspect_ratio if aspect_ratio in ("16:9", "9:16", "1:1") else report.dominant_aspect_ratio,  # type: ignore[arg-type]
        pacing_style="brisk" if template_id in ("viral-shorts", "high-energy-motion") else "balanced",
        director_provider="ai_unavailable",
        director_model="offline_deterministic",
        ai_reasoning_active=False,
        shots=shots,
        color=ColorDirection(lut_filename=lut.filename if lut else "natural_cinematic_v1.cube", lut_intensity=0.45),
        audio=AudioDirection(use_licensed_music=True, mood_tags=["warm", "editorial"], beat_sync_cuts=True),
        motion_graphics=MotionGraphicDecision(
            enabled=False,
            style="none",
            safe_zone=report.recommended_global_safe_zone,  # type: ignore[arg-type]
            rationale="Motion overlays omitted during offline fallback to avoid generic placeholders.",
        ),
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
) -> AutonomousProductionPlan:
    """Invoke Antigravity (preferred) or Gemini 3.8 Flash to author an executable hierarchical plan."""
    chosen_aspect = aspect_ratio if aspect_ratio in ("16:9", "9:16", "1:1") else report.dominant_aspect_ratio
    visuals = [c for c in report.clips if c.asset_kind in ("video", "image")]
    by_id = {c.asset_id: c for c in visuals}

    if ai_hub is None:
        return _offline_deterministic_plan(report, catalog, chosen_aspect, template_id, user_prompt, target_duration_s, "ai_hub=None")

    prompt = (
        "You are LeafRay's Chief AI Creative Director, Researcher & Film Architect.\n"
        "Using ONLY verified project telemetry and creative principles:\n"
        "1. Infer the true niche/sub-niche and cite a real editorial/commercial production principle.\n"
        "2. Build a hierarchical 4-act temporal edit sequence (opening -> development -> climax -> resolution) "
        "selecting strong shot windows (2.2s–4.8s per shot, coherent 14s–26s runtime unless specified). Do NOT keep static or repetitive tails.\n"
        "3. Pick lut_filename STRICTLY from the available LUT catalog (matching subject warmth/mood & skin safety).\n"
        "4. Select push_in_zoom (1.0 to 1.12) cleanly when camera_motion_class is static, or 1.0 when dynamic.\n"
        "5. Enable restrained editorial typography/Three.js accent (enable_motion_graphic=true) ONLY when genuinely additive, "
        "placing it into the measured cleanest safe_zone (or closing_beat) using poetic, non-generic subject-accurate words (zero fake claims, zero SaaS cards!).\n"
        "6. Choose transition_in (hard_cut, fade, smoothleft, wipeleft, CrossZoom, DirectionalWarp) only where motivated by narrative shift or matching lighting.\n"
        "Zero tools allowed. Output strictly valid JSON matching the provided schema.\n"
        f"Requested Aspect Ratio: {chosen_aspect}\n"
        f"Template Context: {template_id}\n"
        f"User Prompt: {user_prompt!r}\n"
        f"Target Duration Override: {target_duration_s}\n"
        f"Footage Intelligence Report:\n{report.to_compact_dict()}\n"
        f"Verified Resource Catalog:\n{catalog.summary_for_director()}\n"
    )
    res = ai_hub.request_structured(
        task_kind="ai_creative_direction_and_research",
        prompt=prompt,
        schema=_director_schema(),
        prefer_antigravity=True,
        max_output_tokens=2400,
        temperature=0.32,
    )
    if not res.ok or not res.is_real_ai or not res.payload:
        return _offline_deterministic_plan(
            report, catalog, chosen_aspect, template_id, user_prompt, target_duration_s, res.error_detail
        )

    data = res.payload
    raw_shots = data.get("ordered_shots") or []
    shots: list[ShotPlan] = []
    valid_transitions = ("hard_cut", "fade", "fadeblack", "smoothleft", "wipeleft", "CrossZoom", "DirectionalWarp")

    for idx, rs in enumerate(raw_shots):
        aid = str(rs.get("asset_id") or "")
        clip = by_id.get(aid)
        if clip is None:
            continue
        dur_ms = int(round(max(1.8, min(7.0, float(rs.get("duration_s", 3.5)))) * 1000))
        in_ms, out_ms = _clamp_window(clip, dur_ms, str(rs.get("start_bias") or "recommended_window"))
        t_in = str(rs.get("transition_in") or "hard_cut")
        if t_in not in valid_transitions:
            t_in = "hard_cut"
        t_ms = int(rs.get("transition_ms") or 0)
        if idx == 0 or t_in == "hard_cut" or (out_ms - in_ms) < 2200:
            t_in, t_ms = "hard_cut", 0
        else:
            t_ms = max(220, min(650, t_ms or 340))
        speed = max(0.82, min(1.30, float(rs.get("speed_factor") or 1.0)))
        zoom = max(1.0, min(1.14, float(rs.get("push_in_zoom") or (1.05 if clip.camera_motion_class == "static" else 1.0))))
        role = str(rs.get("role") or "establish")
        if role not in ("hook", "establish", "detail", "hero", "resolve"):
            role = "establish"
        act = str(rs.get("narrative_act") or "development")
        if act not in ("opening", "development", "climax", "resolution"):
            act = "development"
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
                stabilize=clip.camera_shake_index > 0.32,
                transition_in=t_in,  # type: ignore[arg-type]
                transition_ms=t_ms,
                apply_lk_focus_nudge=bool(clip.tracked_anchor_norm) and role == "detail",
                rationale=str(rs.get("rationale") or "")[:240],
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

    accent_raw = str(data.get("motion_accent_hex") or "#D4A359").strip()
    if len(accent_raw) != 7 or not accent_raw.startswith("#"):
        accent_raw = "#D4A359"

    mg_enabled = bool(data.get("enable_motion_graphic", False))
    mg_style = str(data.get("motion_style") or ("editorial_callout" if mg_enabled else "none"))
    if mg_style not in ("none", "editorial_callout", "threejs_accent"):
        mg_style = "editorial_callout" if mg_enabled else "none"
    sz = str(data.get("motion_safe_zone") or report.recommended_global_safe_zone)
    if sz not in ("bottom_left", "bottom_right", "top_left", "top_right", "center_lower"):
        sz = report.recommended_global_safe_zone

    mg = MotionGraphicDecision(
        enabled=mg_enabled and mg_style != "none",
        style=mg_style if mg_enabled else "none",  # type: ignore[arg-type]
        safe_zone=sz,  # type: ignore[arg-type]
        eyebrow=str(data.get("motion_eyebrow") or "")[:48],
        headline=str(data.get("motion_headline") or "")[:64],
        subline=str(data.get("motion_subline") or "")[:96],
        accent_hex=accent_raw,
        placement="closing_beat" if data.get("motion_placement") == "closing_beat" else "opening_beat",
        rationale=str(data.get("motion_rationale") or "")[:200],
    )

    return AutonomousProductionPlan(
        niche=str(data.get("niche") or report.detected_subject_domain or "Creative Production"),
        sub_niche=str(data.get("sub_niche") or template_id),
        research_reference_principle=str(data.get("research_reference_principle") or "")[:260],
        creative_concept=str(data.get("creative_concept") or "Editorial sequence driven by visual rhythm."),
        narrative_arc=str(data.get("narrative_arc") or "Hook -> Development -> Climax -> Resolution."),
        target_duration_s=round(sum(((s.out_ms - s.in_ms) / s.speed_factor - s.transition_ms) / 1000.0 for s in shots), 2),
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
            use_contextual_foley=bool(data.get("use_contextual_foley", False)),
            mood_tags=[str(t) for t in (data.get("audio_mood_tags") or ["warm", "editorial"])][:6],
            preserve_original_audio=True,
            ambient_mix_gain=0.35,
            target_lufs=-14.0,
            beat_sync_cuts=True,
        ),
        motion_graphics=mg,
        planning_notes=[f"Planned by {res.provider} ({res.model}) in {res.latency_ms}ms."],
    )
