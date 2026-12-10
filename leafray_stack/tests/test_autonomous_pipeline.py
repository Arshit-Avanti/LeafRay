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


def test_ai_provider_effort_thinking_level_and_multimodal_auth(monkeypatch):
    import io
    import json
    from unittest import mock

    from leafray_stack.autonomous import ai_provider

    captured_requests: list[dict] = []

    class _FakeResp:
        def __init__(self, body: dict):
            self._raw = json.dumps(body).encode("utf-8")

        def read(self, limit: int = -1) -> bytes:
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, timeout=0):
        payload = json.loads(req.data.decode("utf-8"))
        captured_requests.append({"payload": payload, "timeout": timeout, "url": req.full_url})
        return _FakeResp(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "internal thought trace", "thought": True},
                                {"text": json.dumps({"decision": "cut_on_beat", "ok": True})},
                            ]
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr(ai_provider, "read_gemini_credential", lambda target: "AIzaFakeKeyForUnitTest12345")
    monkeypatch.setattr(ai_provider.urllib.request, "urlopen", _fake_urlopen)

    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        img = tmp / "strip.png"
        aud = tmp / "clip.wav"
        img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
        aud.write_bytes(b"RIFF" + b"\x00" * 40)

        hub = AIProviderHub(AIProviderConfig(allow_agy_subprocess=False))
        # Unauthorized transfer must fail closed without issuing HTTP calls
        blocked = hub.request_structured(
            task_kind="multimodal_test",
            prompt="Analyze",
            schema={"type": "object", "properties": {"ok": {"type": "boolean"}}},
            image_paths=[img],
            audio_paths=[aud],
            effort="high",
            multimodal_authorized=False,
        )
        assert not blocked.ok
        assert "blocked" in blocked.error_detail.lower()
        assert len(captured_requests) == 0

        res = hub.request_structured(
            task_kind="multimodal_test",
            prompt="Analyze clip",
            schema={"type": "object", "properties": {"decision": {"type": "string"}, "ok": {"type": "boolean"}}},
            image_paths=[img],
            audio_paths=[aud],
            effort="high",
            multimodal_authorized=True,
        )
        assert res.ok and res.is_real_ai
        assert res.payload == {"decision": "cut_on_beat", "ok": True}
        assert "audio" in res.multimodal_kinds and "image" in res.multimodal_kinds
        req_sent = captured_requests[0]
        assert "gemini-3.8-flash:generateContent" in req_sent["url"]
        assert req_sent["payload"]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "high"}
        mimes = [p["inlineData"]["mimeType"] for p in req_sent["payload"]["contents"][0]["parts"] if "inlineData" in p]
        assert mimes == ["image/png", "audio/wav"]

    # Quota conservation keeps high tasks below xhigh model when weekly quota is low
    q_hub = AIProviderHub(AIProviderConfig(agy_quota_preserve_threshold=0.08))
    m_low, e_low = q_hub._select_agy_model_and_effort("xhigh", {"min_remaining_fraction": 0.05})
    assert m_low == "gemini-4-hydrogen-medium" and e_low == "high"
    m_full, e_full = q_hub._select_agy_model_and_effort("xhigh", {"min_remaining_fraction": 0.50})
    assert m_full == "gemini-4-hydrogen-xhigh" and e_full == "xhigh"


def test_creative_programmer_security_wgsl_glsl_and_self_repair():
    from leafray_stack.autonomous.ai_provider import AIProviderResult
    from leafray_stack.autonomous.creative_programmer import (
        CreativeAuthorSpec,
        author_and_verify_component,
        validate_generated_glsl,
        validate_generated_html_js,
        validate_generated_wgsl,
    )

    ok_bad_url, issues_url = validate_generated_html_js(
        '<html><body><div id="root" data-composition-id="root"></div><script src="https://evil.test/x.js"></script><script>fetch("http://x"); eval("1"); window.__timelines={};</script></body></html>'
    )
    assert not ok_bad_url
    assert any("external_url" in i for i in issues_url)
    assert any("eval_call" in i for i in issues_url)
    assert any("network_client" in i for i in issues_url)

    ok_bad_shader, issues_gl = validate_generated_glsl("void main(){ while(true){} }", mode="transition")
    assert not ok_bad_shader and "missing_transition_entrypoint" in issues_gl
    ok_bad_wgsl, issues_wg = validate_generated_wgsl("fn bad() { while(true){} }")
    assert not ok_bad_wgsl and any("infinite_while" in i for i in issues_wg)

    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)

        # 1. Custom WGSL compute shader authoring (AI attempt #1 returns broken WGSL -> self-repair attempt #2 succeeds)
        calls = {"n": 0}

        class _MockHub:
            requests_remaining = 4

            def request_structured(self, *, task_kind, prompt, schema, **kwargs):
                calls["n"] += 1
                if calls["n"] == 1:
                    return AIProviderResult(
                        ok=True, provider="antigravity", model="mock", task_kind=task_kind, is_real_ai=True,
                        payload={"source_code": "@compute @workgroup_size(16,16) fn main() { broken syntax! src_buf dst_buf }", "technique_summary": "broken"},
                    )
                return AIProviderResult(
                    ok=True, provider="antigravity", model="mock", task_kind=task_kind, is_real_ai=True,
                    payload={
                        "source_code": """struct Params { width: u32, height: u32, p0: f32, p1: f32, p2: f32, p3: f32, time_s: f32, _pad: f32 };
@group(0) @binding(0) var<uniform> params: Params;
@group(0) @binding(1) var<storage, read> src_buf: array<u32>;
@group(0) @binding(2) var<storage, read_write> dst_buf: array<u32>;
@compute @workgroup_size(16, 16)
fn main(@builtin(global_invocation_id) gid: vec3<u32>) {
  if (gid.x >= params.width || gid.y >= params.height) { return; }
  let i = gid.y * params.width + gid.x;
  dst_buf[i] = src_buf[i];
}""",
                        "technique_summary": "repaired wgsl pass",
                    },
                )

        wgsl_spec = CreativeAuthorSpec(
            component_id="test_wgsl_grade",
            kind="wgsl_compute",
            creative_brief="Warm editorial vignette shader",
        )
        res_wgsl = author_and_verify_component(wgsl_spec, tmp / "wgsl", ai_hub=_MockHub(), render_final=False)
        assert res_wgsl.ok and res_wgsl.ai_authored and res_wgsl.self_repaired and calls["n"] == 2
        assert res_wgsl.inspection.get("std_rgb", 0.0) > 0.0

        # 2. Custom SVG + GSAP Chromium CDP visual probe + VP9 render
        svg_spec = CreativeAuthorSpec(
            component_id="test_svg_badge",
            kind="svg_motion",
            creative_brief="Editorial chapter callout with animated accent stroke",
            width=640,
            height=360,
            fps=24,
            duration_s=1.0,
            eyebrow="ACT 01",
            headline="Custom SVG Motion",
            subline="Verified headless Chromium CDP",
        )
        res_svg = author_and_verify_component(svg_spec, tmp / "svg", ai_hub=None, render_final=True)
        assert res_svg.ok and res_svg.artifact_path is not None and res_svg.artifact_path.is_file()
        assert res_svg.inspection["probe"]["midAlphaFraction"] > 0.005

        # 3. Custom GLSL transition compiled via WebGL2 Chromium
        glsl_spec = CreativeAuthorSpec(
            component_id="test_glsl_wipe",
            kind="glsl_transition",
            creative_brief="Radial wave dissolve transition",
            width=320,
            height=180,
            fps=24,
            duration_s=0.5,
        )
        res_gl = author_and_verify_component(glsl_spec, tmp / "glsl", ai_hub=None, render_final=True)
        assert res_gl.ok and res_gl.artifact_path is not None and res_gl.artifact_path.is_file()


def test_honest_editorial_calibration_structural_refinement_and_12panel_sheet():
    from leafray_stack.autonomous.evaluator import (
        _calibrate_editorial_score,
        _compute_editorial_contribution,
        compare_candidates_editorial,
        evaluate_rendered_video,
    )
    from leafray_stack.autonomous.research_director import AutonomousProductionPlan, ColorDirection, ShotPlan

    # Build a flat 1:1 unedited slideshow plan (no transitions, no zoom, no SFX, no graphics)
    flat_plan = AutonomousProductionPlan(
        niche="General",
        sub_niche="Slideshow",
        creative_concept="Minimal 1:1 playback",
        narrative_arc="Linear",
        target_duration_s=8.0,
        aspect_ratio="16:9",
        shots=[
            ShotPlan(asset_id="asset-1", role="hook", in_ms=0, out_ms=4000, push_in_zoom=1.0, transition_in="hard_cut"),
            ShotPlan(asset_id="asset-2", role="resolve", in_ms=0, out_ms=4000, push_in_zoom=1.0, transition_in="hard_cut"),
        ],
        color=ColorDirection(lut_intensity=0.10),
    )
    contrib_flat = _compute_editorial_contribution(flat_plan, {"avg_cut_beat_delta_ms": None})
    cal_score, cal_weak, cal_fix, cal_notes = _calibrate_editorial_score(
        raw_score=95,
        dim_scores={"narrative_and_hook_craft": 94, "pacing_and_rhythm_contribution": 65, "audiovisual_and_sfx_sync": 60},
        observations=[],
        weaknesses=[],
        rec_fix="none",
        contrib=contrib_flat,
        tech={"strict_decode_ok": True, "black_frames_fraction": 0.0, "frozen_gaps_count": 0},
    )
    assert cal_score <= 72, f"Expected anti-rubber-stamp cap <=72, got {cal_score}"
    assert cal_fix == "tighten_pacing_and_recut"
    assert cal_weak and cal_notes

    # Apply structural pacing refinement -> splits >=3.4s static clips & adds zoom/SFX/transitions
    stub_eval_a = EvaluationReport(
        technical_passed=True,
        strict_decode_ok=True,
        duration_s=8.0,
        integrated_lufs=-14.0,
        true_peak_dbtp=-1.5,
        black_frames_fraction=0.0,
        frozen_gaps_count=1,
        overall_score=cal_score,
        ai_artistic_critique_active=True,
        critique_summary="Needs rhythmic cuts",
        weaknesses=cal_weak,
        recommended_refinement=cal_fix,
        editorial_contribution=contrib_flat,
    )
    refined_plan, changed = apply_bounded_refinement(flat_plan, stub_eval_a)
    assert changed and len(refined_plan.shots) >= 4
    assert any(s.push_in_zoom > 1.04 for s in refined_plan.shots)
    assert any(s.sfx_cue != "none" for s in refined_plan.shots)

    contrib_b = _compute_editorial_contribution(refined_plan, {"avg_cut_beat_delta_ms": 110.0})
    stub_eval_b = EvaluationReport(
        technical_passed=True,
        strict_decode_ok=True,
        duration_s=7.6,
        integrated_lufs=-14.0,
        true_peak_dbtp=-1.5,
        black_frames_fraction=0.0,
        frozen_gaps_count=0,
        overall_score=84,
        ai_artistic_critique_active=True,
        critique_summary="Improved rhythmic montage",
        weaknesses=["Slight shadow density"],
        recommended_refinement="none",
        editorial_contribution=contrib_b,
    )
    sel_b, comp = compare_candidates_editorial(
        eval_a=stub_eval_a,
        eval_b=stub_eval_b,
        original_timeline_id="tl-a",
        alternative_timeline_id="tl-b",
        original_sha="a" * 64,
        alternative_sha="b" * 64,
        trigger=cal_fix,
    )
    assert sel_b and comp["decision"] == "selected_refined_reedit" and comp["operator_authority_retained"] is True

    # Real FFmpeg synthetic video -> inspect 12-panel chronological contact sheet + waveform bar output
    ffmpeg = resolve_ffmpeg()
    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        vid = tmp / "sample_edit.mp4"
        subprocess.run(
            [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "testsrc2=s=640x360:r=24:d=3",
                "-f", "lavfi", "-i", "sine=f=440:r=48000:d=3",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(vid),
            ],
            check=True,
        )
        rep = evaluate_rendered_video(video_path=vid, plan=refined_plan, work_dir=tmp / "qc", ai_hub=None, beats_s=[0.5, 1.5, 2.5])
        assert rep.strict_decode_ok and pathlib.Path(rep.contact_sheet_path).is_file()
        assert rep.operator_authority_retained is True
        assert rep.mediainfo_tracks >= 2


def test_skin_delta_e_and_strict_capability_audit_manifests():
    import json
    import numpy as np
    from leafray_stack.autonomous.multi_engine_executor import _build_wgpu_ocio_hald_and_proof
    from leafray_stack.engines.python.color_science import skin_delta_e_itp_ok

    base = np.array([[0.65, 0.48, 0.38]], dtype=np.float32)
    near = np.array([[0.66, 0.49, 0.39]], dtype=np.float32)
    far = np.array([[0.12, 0.85, 0.15]], dtype=np.float32)
    rep_near = skin_delta_e_itp_ok(base, near)
    rep_far = skin_delta_e_itp_ok(base, far)
    assert rep_near["skin_safe"] and rep_near["mean_delta_e2000"] < 5.0
    assert (not rep_far["skin_safe"]) and rep_far["mean_delta_e2000"] > 20.0

    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        hald_p, _proof_p, rep = _build_wgpu_ocio_hald_and_proof(
            work_dir=tmp,
            exposure_stops=0.05,
            warmth=0.04,
        )
        assert hald_p is not None and hald_p.is_file()
        assert rep.get("ok") is True and "skin_de" in rep and rep.get("skin_safe") is True

    caps_doc = json.loads((pathlib.Path(__file__).resolve().parents[1] / "manifests" / "production_capabilities.json").read_text(encoding="utf-8"))
    tech_doc = json.loads((pathlib.Path(__file__).resolve().parents[1] / "manifests" / "production_technologies.json").read_text(encoding="utf-8"))
    assert caps_doc["schema_version"] == "3.0-audited"
    assert len(caps_doc["capabilities"]) == 1100
    assert tech_doc["schema_version"] == "3.0-audited"
    integrated_techs = [t for t in tech_doc["technologies"] if t["status"] == "Integrated into LeafRay"]
    assert len(integrated_techs) == 28
    # Confirm zero legacy catch-all paths remain in active statuses
    for cap in caps_doc["capabilities"]:
        if cap["current_status"] in ("Validated in autonomous production", "Integrated into LeafRay", "Ready for Codex integration (Tested)"):
            assert "capability_families.py:execute_" not in cap["implementation_file"]
            assert cap["implementation_file"] not in (
                "leafray_stack/autonomous/composition_engine.py",
                "leafray_stack/autonomous/research_director.py",
                "leafray_stack/autonomous/custom_capability.py",
            )
