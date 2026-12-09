"""Tests for LeafRay Autonomous Production Engine modules."""

from __future__ import annotations

import pathlib
import subprocess
import sys
import tempfile

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from leafray_stack.autonomous.ai_provider import AIProviderConfig, AIProviderHub, read_gemini_credential
from leafray_stack.autonomous.custom_capability import CustomKineticSpec, CustomOpticalSpec, execute_custom_optical
from leafray_stack.autonomous.evaluator import EvaluationReport, apply_bounded_refinement
from leafray_stack.autonomous.footage_intelligence import analyze_project_footage
from leafray_stack.autonomous.research_director import AutonomousProductionPlan, plan_creative_production
from leafray_stack.autonomous.resource_catalog import ResourceCatalog
from leafray_stack.engines.python import resolve_ffmpeg


def test_resource_catalog_finds_cc0_luts_and_audio():
    cat = ResourceCatalog()
    luts = cat.list_luts()
    assert len(luts) >= 13
    chosen = cat.select_lut(["warm", "editorial"])
    assert chosen is not None and chosen.path.is_file()
    audio = cat.list_audio_beds()
    assert len(audio) >= 1
    assert cat.match_audio_bed(mood_tags=["warm", "calm"]) is not None


def test_ai_provider_probe_safe_zero_leak():
    hub = AIProviderHub(AIProviderConfig(allow_agy_subprocess=False))
    diag = hub.probe_capabilities()
    assert diag["zero_cost_only"] is True
    assert diag["gemini_permitted_model"] == "gemini-3.8-flash"
    assert diag["gemini_fallback_models_prohibited"] is True
    # Never place key string inside diagnostics
    assert "AQ." not in str(diag)
    assert isinstance(read_gemini_credential(), (str, type(None)))


def test_custom_specs_strict_validation_and_wgpu_pass():
    with pytest.raises(Exception):
        CustomKineticSpec(headline="Hello", duration_s=99.0)  # exceeds 6.0s bound
    with pytest.raises(Exception):
        CustomOpticalSpec(grain_amp=0.9)  # exceeds 0.08 bound

    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        p_in = tmp / "in.png"
        p_out = tmp / "out.png"
        subprocess.run(
            [resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=128x72:d=1", "-frames:v", "1", str(p_in)],
            check=True,
        )
        res = execute_custom_optical(CustomOpticalSpec(), p_in, p_out)
        assert res.ok and p_out.is_file()


def test_footage_intelligence_and_deterministic_director_on_synthetic_clips():
    ffmpeg = resolve_ffmpeg()
    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        c1 = tmp / "clip1.mp4"
        c2 = tmp / "clip2.mp4"
        subprocess.run(
            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:r=24:d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(c1)],
            check=True,
        )
        subprocess.run(
            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "smptebars=s=640x360:r=24:d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(c2)],
            check=True,
        )
        assets = [
            {"asset_id": "asset-00000000000000000000000000000001", "path": str(c1), "asset_kind": "video", "duration_seconds": 3.0, "has_audio": False},
            {"asset_id": "asset-00000000000000000000000000000002", "path": str(c2), "asset_kind": "video", "duration_seconds": 3.0, "has_audio": False},
        ]
        rep = analyze_project_footage(assets=assets, scratch_dir=tmp / "intel", ai_hub=None)
        assert rep.dominant_aspect_ratio == "16:9"
        assert len(rep.clips) == 2
        assert rep.clips[0].recommended_out_ms > rep.clips[0].recommended_in_ms

        plan = plan_creative_production(report=rep, catalog=ResourceCatalog(), ai_hub=None, aspect_ratio="16:9")
        assert isinstance(plan, AutonomousProductionPlan)
        assert len(plan.shots) == 2
        assert plan.shots[0].role == "hook"

        ev = EvaluationReport(
            technical_passed=True,
            strict_decode_ok=True,
            duration_s=5.0,
            integrated_lufs=-14.0,
            true_peak_dbtp=-1.5,
            black_frames_fraction=0.0,
            frozen_gaps_count=0,
            overall_score=65,
            ai_artistic_critique_active=False,
            critique_summary="Needs exposure lift",
            recommended_refinement="lift_exposure_and_lut",
        )
        refined, changed = apply_bounded_refinement(plan, ev)
        assert changed is True
        assert refined.shots[0].exposure_gain > plan.shots[0].exposure_gain
