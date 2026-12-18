"""LEAFRAY Pro Studio — Unified Creative Knowledge & 20-Repository Capability Registry.

Extracts and structures real editorial craft, animation physics, visual styles,
cinematography vocabulary, and restraint rules from all 20 audited repositories,
exposing them to LEAFRAY's central AI Creative Director on demand without
forcing any fixed template or predetermined technology combination.
"""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
from typing import Any

MANIFEST_PATH = Path(__file__).resolve().parents[1] / "manifests" / "creative_repos_integration.json"
CREATIVE_RULES_DIR = Path(__file__).resolve().with_name("creative_rules")

# 1. Leonxlnx/cinetic — 16 Narrative Film Concepts & Grammar
CINETIC_CONCEPTS: dict[str, str] = {
    "one_task_start_to_finish": "Follow one real action from initial setup through progressive steps to finished payoff.",
    "shape_that_becomes_everything": "Transform one brand/subject geometric motif through continuous carried transitions.",
    "built_from_a_point": "Evolve a minimal point or line into full visual complexity across accelerating beats.",
    "one_object_many_worlds": "Anchor one hero subject in frame while environments, lighting, and context transform around it.",
    "one_unbroken_camera": "Continuous camera travel along or around one space with timed information arrivals.",
    "one_sentence": "Build a visual thesis phrase by phrase where key nouns trigger visual proof.",
    "the_case": "Overturn viewer assumptions in 3-5 proof-backed beats ending in clear resolution.",
    "before_and_after": "Two contrasting worlds showing problem/raw tension turning into refined clarity.",
    "the_number": "Anchor the arc around one verified metric revealed with physical scale and restraint.",
    "a_day": "Progress chronologically through distinct time/light moods toward a quiet closing mark.",
    "one_artefact_many_verbs": "Showcase multiple transformations applied sequentially to one central subject.",
    "montage_on_the_beat": "Beat-locked micro-scenes escalating toward a decisive musical drop and hero reveal.",
}

# 2. Tejashmakwana/motionmaxxing — 12 Empirically Measured Ease Curves (fitted to 53 human films)
MEASURED_EASES: dict[str, dict[str, Any]] = {
    "crashIn": {"frames": 10, "use": "Immediate impact entry with slight overshoot (peak 1.18 at t=0.27)"},
    "popOver": {"frames": 15, "use": "Late spring overshoot (1.08 at t=0.72) for badges and callouts"},
    "bounceHard": {"frames": 22, "use": "Energetic playful overshoot (1.48) — use sparingly"},
    "snapSettle": {"frames": 11, "use": "Default hero entry: 54% of travel in first 10% of time"},
    "softLand": {"frames": 12, "use": "Workhorse firm decelerate for editorial typography and panels"},
    "whip": {"frames": 7, "use": "Fast power-out deceleration for whip camera/title moves"},
    "glide": {"frames": 10, "use": "Gentle ease-out for medium ambient moves"},
    "cruise": {"frames": 9, "use": "Linear drift, counters, and continuous fades"},
    "softInOut": {"frames": 9, "use": "Symmetric S-curve for opacity and blur transitions"},
    "gentleIn": {"frames": 9, "use": "Mild acceleration into motion"},
    "accelExit": {"frames": 13, "use": "Clean accelerating exit"},
    "crashOut": {"frames": 17, "use": "Hard acceleration directly into a cut"},
}

# 3. LottieFiles/motion-design-skill — Timing, Stagger & Overshoot Discipline
MOTION_DESIGN_LAWS: dict[str, Any] = {
    "enter_exit_ratio": 0.70,  # Exit duration = 65-75% of entrance
    "max_total_stagger_ms": 500,
    "element_durations_ms": {
        "micro_feedback": [80, 120],
        "card_enter_exit": [200, 350],
        "page_transition": [400, 600],
        "dramatic_reveal": [600, 1200],
    },
    "overshoot_budget": {"premium": 0.0, "feedback": 0.0, "success": 0.0, "celebration": 0.0},
    "restraint_rules": [
        "One lit focal element per frame — never scatter competing headlines.",
        "At most 25% of beats carry climax emphasis; endings grow quieter or cleaner.",
        "Hold stillness before important turns so motion carries meaning.",
        "Zero Canva bounce/overshoot, zero radial gradients, zero rounded frosted pills.",
    ],
}

# 4. Studio Archetypes (design_tokens.json) + Visual & Art Styles
ART_MOTION_STYLES: dict[str, dict[str, str]] = {
    "quiet_editorial_a24": {"look": "Cormorant Garamond + IBM Plex Mono, bare bottom-left chapter, 84% negative space, A24 cadence", "source": "design_tokens.json"},
    "swiss_minimalist_editorial": {"look": "Inter Medium + Space Mono, 12-col Swiss grid, 1px hairline rule, warm paper & matte charcoal", "source": "design_tokens.json"},
    "high_contrast_luxury_aesop": {"look": "Marcellus + Work Sans Light, 86% negative space, apothecary umber & warm parchment", "source": "design_tokens.json"},
    "punchy_kinetic_reels": {"look": "Archivo ExtraBold + Inter Medium, tight baseline clip-mask snap, matte carbon & vermilion", "source": "design_tokens.json"},
    "cinematic_editorial": {"look": "Filmic S-curve, clean serif/sans contrast, subtle halation, restrained typography", "source": "pro_studio + cinetic"},
    "kinetic_hud": {"look": "Crisp telemetry reticles, monospace readouts, velocity/pose callouts (sports/action only)", "source": "mg-styles-15 (22-hud) + teardown"},
    "cel_boil": {"look": "Hand-drawn SVG/ink turbulence jitter on twos/fours with warm paper grain", "source": "mg-styles-15 (05-cel-boil) + anidoodle"},
    "collage_editorial": {"look": "Cut-paper layering, tactile grain, halftone dot accents", "source": "mg-styles-15 (06-collage) + huashu-art-motion"},
    "bauhaus_geometric": {"look": "Bold primary geometric planes, rhythmic grid wipes, crisp sans", "source": "mg-styles-15 (09-bauhaus)"},
    "liquid_fluid": {"look": "Navier-Stokes WebGL fluid swirls and liquid distortion wipes", "source": "WebGL-Fluid-Simulation + mg-styles-15 (07-liquid)"},
    "isometric_anatomy": {"look": "4-tone directional isometric cutaway parts with exploded assembly", "source": "anatomy-reveal-skill + teardown"},
    "math_3b1b": {"look": "Dark slate geometric grid, glowing parametric curves & GSAP stroke draw-on", "source": "manim + huashu-art-motion + motion-canvas"},
    "ink_wash": {"look": "Sumi-e/wash bleed, organic paper grain, poetic negative space", "source": "huashu-art-motion + anidoodle"},
}

# 5. JuneYaooo/rea-video — Cinematography Breakdown Vocabulary
REA_VIDEO_VOCAB: dict[str, list[str]] = {
    "shot_sizes": ["extreme_close_up", "close_up", "medium_close_up", "medium_shot", "full_shot", "wide_shot"],
    "camera_angles": ["eye_level", "slightly_high", "high_angle", "top_down", "slightly_low", "low_angle"],
    "camera_moves": ["push_in", "pull_out", "pan", "track", "orbit", "handheld", "static"],
    "lighting_moods": ["soft_key", "high_contrast_chiaroscuro", "backlit_rim", "natural_daylight", "warm_practical", "cool_studio"],
}

# 6. Complete Capability Registry Available On-Demand to the Central AI Creative Director
CAPABILITY_CATALOG: dict[str, dict[str, Any]] = {
    "webgl_fluid_navier_stokes": {"repo": "WebGL-Fluid-Simulation", "layer_or_hook": "webgl_fluid", "status": "ready", "when": "Dynamic fluid energy backdrops, liquid ink reveals, stylized sports/commercial atmosphere"},
    "spark_gaussian_splatting": {"repo": "sparkjsdev/spark", "layer_or_hook": "spark_splat", "status": "ready", "when": "3D Gaussian splat point-clouds, volumetric depth fields, local .ply/.splat/.spz scenes"},
    "three_quarks_particle_vfx": {"repo": "three.quarks", "layer_or_hook": "quarks_vfx", "status": "ready", "when": "3D GPU particle embers, celebratory bursts, energy trails, atmospheric motes"},
    "isometric_anatomy_reveal": {"repo": "anatomy-reveal-skill", "layer_or_hook": "anatomy_reveal", "status": "ready", "when": "Exploded isometric product/object structural reveals and feature breakdowns"},
    "teardown_cutaway_3d": {"repo": "elvarofficial/teardown", "layer_or_hook": "teardown_cutaway", "status": "ready", "when": "Mechanical cutaway schematics with synchronized live gauge readouts"},
    "teardown_svf_foley_sfx": {"repo": "elvarofficial/teardown", "layer_or_hook": "sfx_cues", "status": "ready", "when": "Procedural thud, motor, airy, bang, puff, rumble, beep, rattle, hiss & e-piano beds"},
    "threejs_procedural_sculpt": {"repo": "img2threejs", "layer_or_hook": "threejs_3d_object", "status": "ready", "when": "Studio 3-point lit articulated PBR Three.js 3D props (no Blender, no paid API)"},
    "motion_canvas_vector_signals": {"repo": "motion-canvas", "layer_or_hook": "vector_math_diagram", "status": "ready", "when": "Animated SVG stroke diagrams, spline callouts, spring-physics nodes"},
    "manim_parametric_math": {"repo": "ManimCommunity/manim", "layer_or_hook": "vector_math_diagram", "status": "ready", "when": "Mathematical curves, coordinate axes, vector fields, data geometry"},
    "lottie_vector_playback": {"repo": "LottieFiles/motion-design-skill", "layer_or_hook": "lottie_animation", "status": "ready", "when": "Vector micro-animations, kinetic icons, badge loops via lottie-web"},
    "gsap_seek_safe_timeline": {"repo": "greensock/gsap-skills", "layer_or_hook": "motion_graphics.engine", "status": "ready", "when": "Frame-exact GSAP 3 timelines, split-text staggers, SVG stroke draw-on"},
    "motionmaxxing_measured_eases": {"repo": "motionmaxxing", "layer_or_hook": "design_system.motion_ease", "status": "ready", "when": "Measured curves (snapSettle, softLand, crashIn, popOver, whip) & cadence typing"},
    "cinetic_film_grammar": {"repo": "Leonxlnx/cinetic", "layer_or_hook": "creative_concept", "status": "ready", "when": "Narrative beats, 25% turn rule, carried transitions, type-as-event"},
    "mg_styles_15_grammars": {"repo": "mg-styles-15", "layer_or_hook": "art_style_overlay", "status": "ready", "when": "15 visual styles: cel_boil, collage, bauhaus, synthwave, aurora_glass, hud"},
    "huashu_art_styles": {"repo": "huashu-art-motion", "layer_or_hook": "art_style_overlay", "status": "ready", "when": "Ink-wash, paper-cutout, 3b1b math, storyboard lint"},
    "anidoodle_32_art_grammars": {"repo": "alexgreensh/anidoodle", "layer_or_hook": "art_style_overlay", "status": "ready", "when": "Procedural brush/stroke aesthetic layers & musical form rules"},
    "rea_video_cinematography": {"repo": "JuneYaooo/rea-video", "layer_or_hook": "source_analyses", "status": "ready", "when": "Shot size, camera angle, camera move, lighting & burned-in text detection"},
    "rhubarb_viseme_lip_sync": {"repo": "DanielSWolf/rhubarb-lip-sync", "layer_or_hook": "lip_sync_overlay", "status": "ready_local_pending_binary", "when": "A-H/X mouth-shape lip-sync timeline from dialogue audio (Whisper phoneme built-in; rhubarb.exe optional)"},
    "realesrgan_upscale_adapter": {"repo": "xinntao/Real-ESRGAN", "layer_or_hook": "upscale", "status": "pending_model_authorization", "when": "Detail restoration/upscaling (RealESRGAN weights require operator auth; Lanczos+CAS local active)"},
    "huashu_superflux_beat_tracker": {"repo": "huashu-motion", "layer_or_hook": "audio_design.beat_grid", "status": "ready", "when": "SuperFlux beat/drop tracking & timestamp-targeted user revision"},
    "openfilm_aces_filmic_tone": {"repo": "openfilm", "layer_or_hook": "color_grading", "status": "ready", "when": "ACES-inspired filmic highlight rolloff, skin protection & short-tempo alignment"},
    "mediapipe_depth_compositing": {"repo": "LeafRay V1/V2", "layer_or_hook": "vfx_compositing", "status": "ready", "when": "640px subject matte, pose tracking, behind-subject text, directional rim wrap"},
    "opencv_lk_tracking": {"repo": "LeafRay V1/V2", "layer_or_hook": "vfx_compositing.object_tracking", "status": "ready", "when": "Lucas-Kanade optical flow point/camera tracking"},
    "ffmpeg_qsv_audio_master": {"repo": "LeafRay Core", "layer_or_hook": "ffmpeg_9.1", "status": "ready", "when": "Intel h264_qsv / libx264 encoding & EBU R128 -14 LUFS mastering"},
}


def load_integration_manifest() -> dict[str, Any]:
    if MANIFEST_PATH.is_file():
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return {"repositories": []}


@lru_cache(maxsize=4)
def load_curated_creative_rules(template_id: str = "") -> dict[str, Any]:
    """Load curated shotcraft palettes, OpenMotion directives, and motion-design rules."""
    rules: dict[str, Any] = {
        "sources": [],
        "palettes": {},
        "guidelines": [],
    }
    if not CREATIVE_RULES_DIR.is_dir():
        return rules
    pal_file = CREATIVE_RULES_DIR / "video-shotcraft" / "palettes.json"
    if pal_file.is_file():
        try:
            rules["palettes"] = json.loads(pal_file.read_text(encoding="utf-8"))
            rules["sources"].append("video-shotcraft")
        except Exception:
            pass
    doc_candidates = [
        ("video-shotcraft", CREATIVE_RULES_DIR / "video-shotcraft" / "THEMES.md"),
        ("openmotion", CREATIVE_RULES_DIR / "openmotion" / "motion-director.md"),
        ("openmotion", CREATIVE_RULES_DIR / "openmotion" / "motion-md.md"),
        ("motion-design-skills", CREATIVE_RULES_DIR / "motion-design-skills" / "motion-art-direction.md"),
        ("motion-design-skills", CREATIVE_RULES_DIR / "motion-design-skills" / "shot-composition.md"),
        ("motion-design-skills", CREATIVE_RULES_DIR / "motion-design-skills" / "beat-sync-editing.md"),
    ]
    for source_name, path in doc_candidates:
        if path.is_file():
            if source_name not in rules["sources"]:
                rules["sources"].append(source_name)
            lines = [
                ln.strip() for ln in path.read_text(encoding="utf-8", errors="ignore").splitlines()
                if ln.strip().startswith(("#", "-", "*")) and 10 <= len(ln.strip()) <= 140
            ]
            if lines:
                rules["guidelines"].extend(lines[:4])
    if template_id:
        rules["template_id"] = template_id
    rules["guidelines"] = rules["guidelines"][:18]
    return rules


def summarize_capabilities_for_director(*, compact: bool = False) -> str:
    """Prompt summary so Qwen Creative Director knows available capabilities without bloating context."""
    curated = load_curated_creative_rules()
    if compact:
        base = ", ".join(CAPABILITY_CATALOG.keys())
        return f"{base}; curated_rules={','.join(curated.get('sources') or [])}"
    lines = []
    for cid, meta in CAPABILITY_CATALOG.items():
        lines.append(f"- {cid} ({meta['repo']}): {meta['when']}")
    if curated.get("guidelines"):
        lines.append("Curated Motion Craft Rules: " + " | ".join(curated["guidelines"][:6]))
    return "\n".join(lines)


def lint_composition_craft(comp: dict[str, Any]) -> list[dict[str, Any]]:
    """Apply motionmaxxing / huashu-art-motion / mg-styles-15 restraint & overlap rules."""
    findings: list[dict[str, Any]] = []
    layers = comp.get("motion_graphics", {}).get("layers", [])
    shots = comp.get("timeline", {}).get("shots", [])
    dur = float(comp.get("meta", {}).get("duration_s", 10.0))

    # 1. Check placeholder or weak copy (motionmaxxing / mg-styles-15 anti-slop rule)
    bad_tokens = ("briefly explain", "placeholder", "todo", "lorem ipsum", "power", "daily roised")
    for lyr in layers:
        txt = json.dumps(lyr.get("content", {})).lower()
        for tok in bad_tokens:
            if tok in txt:
                findings.append({
                    "rule": "anti_placeholder_copy",
                    "layer_id": lyr.get("id"),
                    "severity": "fail",
                    "detail": f"Weak/typo token '{tok}' detected in layer '{lyr.get('id')}'.",
                })

    # 2. Check end_card vs final reveal shot occlusion
    end_cards = [l for l in layers if l.get("type") == "end_card"]
    if end_cards and shots:
        ec = end_cards[0]
        last_shot = shots[-1]
        ec_s = float(ec.get("start_s", dur))
        ls_s = float(last_shot.get("timeline_start_s", 0.0))
        if ls_s >= ec_s - 0.5 and (dur - ls_s) > 1.8:
            findings.append({
                "rule": "end_card_occludes_hero_reveal",
                "layer_id": ec.get("id"),
                "severity": "warning",
                "detail": f"end_card starts at {ec_s:.2f}s while final hero shot begins at {ls_s:.2f}s; leave >=1.2s un-occluded reveal.",
            })

    # 3. Check too many simultaneous foreground emphasis layers ("one lit thing per frame")
    fg = [
        l for l in layers
        if l.get("z_layer") == "foreground_overlay"
        and l.get("type") not in ("caption_track", "threejs_shader", "webgl_fluid", "three_quarks", "art_style_overlay", "spark_splat")
    ]
    for i in range(len(fg)):
        for j in range(i + 1, len(fg)):
            ov = min(float(fg[i]["end_s"]), float(fg[j]["end_s"])) - max(float(fg[i]["start_s"]), float(fg[j]["start_s"]))
            if ov > 0.35:
                findings.append({
                    "rule": "restraint_one_lit_thing",
                    "layer_id": f"{fg[i]['id']}+{fg[j]['id']}",
                    "severity": "warning",
                    "detail": f"Foreground layers '{fg[i]['id']}' and '{fg[j]['id']}' overlap by {ov:.2f}s.",
                })
    return findings
