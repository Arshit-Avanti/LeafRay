"""Fast offline unit tests for LEAFRAY V14 Creative Intelligence Remediation."""
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from leafray_stack.autonomous.ai_provider import AIProviderConfig, AIProviderHub
from leafray_stack.autonomous.evaluator import (
    EvaluationReport,
    _calibrate_editorial_score,
    apply_bounded_refinement,
)
from leafray_stack.autonomous.local_inference import _parse_qwen_json, _slot
from leafray_stack.autonomous.multi_engine_executor import _camera_motion_filter, _interpolate_subject_focus
from leafray_stack.autonomous.research_director import AutonomousProductionPlan, ShotPlan
from leafray_stack.autonomous.resource_catalog import ResourceCatalog


class V14UnitTests(unittest.TestCase):
    def test_qwen_4b_slot_checks_commit_and_physical_floor(self):
        with patch("leafray_stack.autonomous.local_inference.available_commit_bytes", return_value=2048 * 2**20), \
             patch("leafray_stack.autonomous.local_inference.available_memory_bytes", return_value=2048 * 2**20):
            with self.assertRaises(MemoryError):
                with _slot("llama_4b"):
                    pass
        with patch("leafray_stack.autonomous.local_inference.available_commit_bytes", return_value=6000 * 2**20), \
             patch("leafray_stack.autonomous.local_inference.available_memory_bytes", return_value=512 * 2**20):
            with self.assertRaises(MemoryError):
                with _slot("llama_4b"):
                    pass

    def test_parse_qwen_json_strips_fences_and_think(self):
        raw = b'<think>plan</think>\n```json\n{"ok": true, "niche": "Athletic"}\n```'
        self.assertEqual(_parse_qwen_json(raw), {"ok": True, "niche": "Athletic"})

    def test_ai_provider_routes_local_qwen_without_cloud(self):
        hub = AIProviderHub(AIProviderConfig(allow_agy_subprocess=False, allow_gemini_api=False, allow_local_qwen=True))
        with patch(
            "leafray_stack.autonomous.local_inference.run_qwen_text_json",
            return_value=({"ok": True}, {"model": "Qwen3.5-4B-Q4_K-U.gguf", "device": "cpu", "seconds": 4.2}),
        ) as mocked:
            res = hub.request_structured(
                task_kind="ai_creative_direction_and_research",
                prompt="Plan athletic edit.",
                schema={"type": "object"},
            )
            mocked.assert_called_once()
        self.assertTrue(res.ok)
        self.assertTrue(res.is_real_ai)
        self.assertEqual(res.provider, "local_qwen_4b")
        self.assertEqual(hub.event_log[-1]["telemetry"]["device"], "cpu")

    def test_resource_catalog_indexes_sports_score_and_audio_beds(self):
        cat = ResourceCatalog()
        ids = {b.resource_id for b in cat.list_audio_beds()}
        if Path(r"D:\LeafRayData\ag02\renders\scores\score_b_sports.wav").is_file():
            self.assertIn("score_b_sports", ids)
            picked = cat.match_audio_bed(mood_tags=["calm"], preferred_id="score_b_sports")
            self.assertIsNotNone(picked)
            self.assertEqual(picked.resource_id, "score_b_sports")

    def test_subject_focus_interpolation_and_zoom_range(self):
        clip = NS(
            tracked_anchor_norm=[(0.4, 0.5)],
            subject_trajectory=[
                {"ms": 0.0, "cx": 0.35, "cy": 0.45, "bw": 0.2, "bh": 0.5},
                {"ms": 4000.0, "cx": 0.65, "cy": 0.40, "bw": 0.2, "bh": 0.5},
            ],
        )
        shot = ShotPlan(asset_id="a", role="hero", in_ms=0, out_ms=4000, reframe_target="subject_follow", zoom_start=1.02, zoom_end=1.18)
        sx, sy, ex, ey = _interpolate_subject_focus(clip, shot)
        self.assertAlmostEqual(sx, 0.35, places=2)
        self.assertAlmostEqual(ex, 0.65, places=2)
        filt = _camera_motion_filter(1920, 1080, 120, 1.18, "cubic_bezier", sx, sy, end_x=ex, end_y=ey, zoom_start=1.02, zoom_end=1.18)
        self.assertIn("1.020000+(0.160000)", filt)

    def test_weak_static_long_take_is_rejected_and_split_by_refinement(self):
        plan = AutonomousProductionPlan(
            niche="Fitness", sub_niche="Kettlebell", creative_concept="Power reveal", narrative_arc="Arc",
            target_duration_s=15.0, aspect_ratio="16:9",
            shots=[ShotPlan(asset_id="a", role="hero", in_ms=0, out_ms=15000, push_in_zoom=1.0, speed_factor=1.0)],
        )
        contrib = {
            "unique_visual_sources": 1, "edit_shot_count": 1, "avg_shot_duration_s": 15.0,
            "non_hard_transitions": 0, "dynamic_zoom_or_speed_shots": 0,
            "motion_plates_active": 0, "sfx_cues_scheduled": 0, "timed_dialogue": False,
        }
        tech = {"duration_s": 15.0, "strict_decode_ok": True, "black_frames_fraction": 0.0, "integrated_lufs": -40.0}
        score, weak, fix, _ = _calibrate_editorial_score(
            raw_score=85, dim_scores={}, observations=[{"timestamp_s": 4.0, "area": "pacing", "finding": "Static"}],
            weaknesses=[], rec_fix="none", contrib=contrib, tech=tech,
        )
        self.assertLessEqual(score, 58)
        self.assertIn(fix, ("tighten_pacing_and_recut", "enhance_sfx_and_jl_bridges"))
        self.assertTrue(len(weak) >= 2)
        rep = EvaluationReport(
            True, True, 15.0, -14.0, -1.5, 0.0, 0, 56, True, "Static long take",
            recommended_refinement="tighten_pacing_and_recut", creative_passed=False,
        )
        refined, changed = apply_bounded_refinement(plan, rep)
        self.assertTrue(changed)
        self.assertEqual(len(refined.shots), 3)
        self.assertGreater(refined.shots[1].zoom_end, 1.1)


if __name__ == "__main__":
    unittest.main()
