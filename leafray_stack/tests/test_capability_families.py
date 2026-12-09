"""Verification suite for Assignment 02: all 15 capability families, programmable 3D/GSAP, and strict AI policy."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from leafray_stack.autonomous.ai_provider import GEMINI_PERMITTED_MODEL, AIProviderConfig
from leafray_stack.autonomous.composition_engine import (
    CompositionProgram,
    KineticElement,
    render_programmable_element,
    run_gl_transition_clip,
)
from leafray_stack.autonomous.footage_intelligence import analyze_project_footage
from leafray_stack.autonomous.resource_catalog import ResourceCatalog
from leafray_stack.engines.python import resolve_ffmpeg
from leafray_stack.engines.python.capability_families import (
    CATEGORY_DISPATCH,
    dispatch_capability,
    evaluate_easing,
    sample_keyframes,
)


def test_strict_gemini_38_only_policy():
    cfg = AIProviderConfig()
    assert cfg.gemini_model == "gemini-3.8-flash" == GEMINI_PERMITTED_MODEL
    for banned in ("gemini-3.6-flash", "gemini-3.5-flash", "gemini-2.5-flash", "gemini-2.5-flash-lite"):
        with pytest.raises(ValueError):
            AIProviderConfig(gemini_model=banned)


def test_resource_catalog_lut_files_exact_disk_match():
    cat = ResourceCatalog()
    luts = cat.list_luts()
    assert len(luts) == 13
    for lut in luts:
        assert lut.path.is_file()
        assert lut.filename in (
            "automotive_steel_crisp_v1.cube",
            "corporate_clean_studio_v1.cube",
            "documentary_neutral_archive_v1.cube",
            "educational_legible_v1.cube",
            "fashion_soft_film_v1.cube",
            "fitness_kinetic_punch_v1.cube",
            "high_energy_vivid_v1.cube",
            "luxury_warm_editorial_v1.cube",
            "natural_cinematic_v1.cube",
            "personal_brand_warmth_v1.cube",
            "product_true_color_v1.cube",
            "restaurant_appetizing_v1.cube",
            "travel_golden_hour_v1.cube",
        )
    assert len(cat.list_fonts()) >= 8


def test_all_15_capability_families_dispatch_and_easing():
    assert len(CATEGORY_DISPATCH) == 15
    lut_sample = ResourceCatalog().list_luts()[0].path
    sample_ids = [
        ("cap.pcae.j_cut", {}),
        ("cap.at.smoothleft", {"offset_s": 2.0}),
        ("cap.veac.halation", {}),
        ("cap.mgaa.gsap_keyframe", {"easing": "spring_overshoot"}),
        ("cap.ccac.lut3d", {"lut_path": str(lut_sample)}),
        ("cap.apas.loudness_r128", {}),
        ("cap.fuav.scene_detect", {}),
        ("cap.tmas.vidstab", {}),
        ("cap.caat.devanagari", {"text": "LeafRay Typography"}),
        ("cap.vgae.denoise", {}),
        ("cap.ccas.three_act_arc", {}),
        ("cap.ratq.pyav_strict", {}),
        ("cap.ap3g.threejs_orbit", {}),
        ("cap.rcp.niche_playbook", {}),
        ("cap.acec.wgsl_pass", {}),
    ]
    for cap_id, kw in sample_ids:
        res = dispatch_capability(cap_id, **kw)
        assert res.ok, f"Failed dispatching {cap_id}"

    assert evaluate_easing("ease_in_out", 0.5) == pytest.approx(0.5, abs=1e-4)
    val = sample_keyframes([(0, 1.0), (30, 1.2)], 15, easing="linear")
    assert val == pytest.approx(1.1, abs=1e-3)


def test_programmable_threejs_composition_and_gl_transition():
    ffmpeg = resolve_ffmpeg()
    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        prog = CompositionProgram(
            width=640,
            height=360,
            fps=30,
            elements=[
                KineticElement(
                    kind="threejs_orbit_crest",
                    eyebrow="STUDIO TEST",
                    headline="Programmable Motion",
                    subline="Three.js WebGL2 + GSAP",
                    safe_zone="bottom_left",
                    duration_s=1.2,
                )
            ],
        )
        res = render_programmable_element(prog, prog.elements[0], tmp, name="three_test")
        assert res.ok and res.alpha_webm_path and res.alpha_webm_path.is_file()

        fa = tmp / "a.png"
        fb = tmp / "b.png"
        gl_mp4 = tmp / "gl_trans.mp4"
        subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=blue:s=320x180:d=1", "-frames:v", "1", str(fa)], check=True)
        subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=orange:s=320x180:d=1", "-frames:v", "1", str(fb)], check=True)
        assert run_gl_transition_clip(frame_a_png=fa, frame_b_png=fb, transition_name="DirectionalWarp", out_mp4=gl_mp4, width=320, height=180, duration_s=0.35)
        assert gl_mp4.is_file()


def test_spatial_saliency_and_lk_tracking_generalization():
    ffmpeg = resolve_ffmpeg()
    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        clip = tmp / "motion.mp4"
        subprocess.run(
            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:r=24:d=2.5", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)],
            check=True,
        )
        rep = analyze_project_footage(
            assets=[{"asset_id": "asset-00000000000000000000000000000009", "path": str(clip), "asset_kind": "video", "duration_seconds": 2.5, "has_audio": False}],
            scratch_dir=tmp / "intel",
            ai_hub=None,
        )
        ci = rep.clips[0]
        assert ci.cleanest_overlay_zone in ("bottom_left", "bottom_right", "top_left", "top_right")
        assert ci.camera_motion_class in ("static", "smooth_glide", "pan", "handheld")
        assert len(ci.tracked_anchor_norm) >= 1
