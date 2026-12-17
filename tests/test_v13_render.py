"""Pure local V13 guards. Runtime reuse is checked from Studio receipts separately."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest

from leafray_stack.autonomous.evaluator import (
    EvaluationReport, apply_bounded_refinement, compare_candidates_editorial,
)
from leafray_stack.autonomous.multi_engine_executor import _segment_key, _prior_segment, _file_digest
from leafray_stack.autonomous.research_director import AutonomousProductionPlan, ShotPlan
from leafray_stack.autonomous.semantic_direction import brief, apply_direction
from leafray_worker.autonomous_bridge import _continuous_dialogue


class Correction(unittest.TestCase):
    def setUp(self):
        self.plan = AutonomousProductionPlan(
            niche="race", sub_niche="final", creative_concept="race", narrative_arc="finish",
            target_duration_s=6, aspect_ratio="16:9", timed_dialogue=True,
            shots=[ShotPlan(asset_id="a", role="detail", in_ms=a, out_ms=b)
                   for a, b in [(0, 2033), (2033, 4067), (4067, 6000)]])
        self.report = EvaluationReport(
            True, True, 6, -14, -2, 0, 0, 70, False, "local",
            recommended_refinement="lift_exposure_and_lut",
            temporal=dict(frames=180, fps=30, sample_frames=[0, 179], audio_samples=288000,
                          shot_luma=[dict(start=start, samples=15, median=m, bright=m+.02)
                                     for start,m in [(0,.24),(61,.18),(122,.02)]]))

    def test_local_effect_only(self):
        result, changed = apply_bounded_refinement(self.plan, self.report)
        self.assertTrue(changed)
        self.assertEqual(result.color, self.plan.color)
        self.assertEqual([s.exposure_gain for s in result.shots], [0, .06, 0])
        result.shots[1].exposure_gain = 0
        self.assertEqual(result.shots, self.plan.shots)
        self.report.temporal["shot_luma"][1]["start"] += 1
        self.assertFalse(apply_bounded_refinement(self.plan, self.report)[1])

    def test_samples_follow_one_master_clock(self):
        clips = [NS(start_frame=a, frame_count=b-a) for a,b in [(0,61),(61,122),(122,180)]]
        self.assertTrue(_continuous_dialogue(self.plan, clips))
        clips[1].frame_count -= 1
        self.assertFalse(_continuous_dialogue(self.plan, clips))
        clips[1].frame_count += 1
        self.plan.shots[1].audio_bridge = "j_cut"
        self.assertFalse(_continuous_dialogue(self.plan, clips))

    def test_no_mixed_evidence_even_on_failed_original(self):
        for key, value in (("frames",179), ("audio_samples",0), ("sample_frames",[0,1]), ("fps",15)):
            selected, audit = compare_candidates_editorial(
                eval_a=replace(self.report, technical_passed=False),
                eval_b=replace(self.report, temporal={**self.report.temporal, key:value}),
                original_timeline_id="a", alternative_timeline_id="b", original_sha="1",
                alternative_sha="2", trigger="lift_exposure_and_lut")
            self.assertFalse(selected)
            self.assertEqual(audit["scores"], {})

    def test_dependencies_and_same_length_tamper(self):
        with TemporaryDirectory() as folder:
            src, out = (Path(folder)/name for name in ("src", "out"))
            src.write_bytes(b"1111")
            out.write_bytes(b"2222")
            cmd = ["encoder", "-i", src, "-an", out]
            def key(engine="a", bridge="none"):
                return _segment_key(cmd, engine_digest=engine, dependencies={"bridge":bridge})
            original = key()
            prior = [NS(render_key=original, rendered_path=out, render_digest=_file_digest(out))]
            self.assertNotEqual(original, key(engine="b"))
            self.assertNotEqual(original, key(bridge="l_cut"))
            src.write_bytes(b"3333")
            self.assertNotEqual(original, key())
            out.write_bytes(b"4444")
            self.assertIsNone(_prior_segment(prior, original))

    def test_late_payoff_survives_repeated_setup(self):
        words = [dict(text="first", start=i*3) for i in range(10)] + [dict(text="$499", start=32)]
        style = dict(lengths=[3], clear_zone="bottom_left", palette=["#aaaaaa"])
        intent = brief(words, style, "Local dialogue Metallic price")
        clip = NS(asset_id="a", asset_kind="video", duration_ms=36000, cuts_ms=[],
                  camera_motion_class="handheld", samples=[])
        self.assertTrue(apply_direction(self.plan, NS(clips=[clip]), intent, None))
        self.assertIn("$499", [m.headline for m in self.plan.motion_layers])
        self.assertTrue(all(s.push_in_zoom == 1 for s in self.plan.shots))
        self.assertEqual(self.plan.shots[-1].out_ms, 36000)

    def test_public_subject_scope(self):
        import os
        from unittest.mock import patch
        from leafray_worker.autonomous_bridge import _public_subject
        from leafray_worker.subject_light import PUBLIC_SHA, choose_window, MatteRejected
        payload = NS(intent=NS(prompt="Subject reveal POWER.", aspect_ratio="16:9"),
                     approved_external_review=False, source_hashes={"a": PUBLIC_SHA})
        with patch.dict(os.environ, LEAFRAY_PUBLIC_MATTE="1"):
            self.assertTrue(_public_subject(payload))
            payload.approved_external_review = True
            self.assertFalse(_public_subject(payload))
            payload.approved_external_review = False
            payload.source_hashes["a"] = "0"*64
            self.assertFalse(_public_subject(payload))
        clip = NS(peak_action_ms=5000, cuts_ms=[4900], samples=[{"ms":6500,"motion":2}])
        self.assertEqual(choose_window(clip, 480), 180)
        clip.cuts_ms.append(6500)
        with self.assertRaises(MatteRejected):
            choose_window(clip, 480)

    def test_public_audio_tail_keeps_last_sample(self):
        self.plan.shots = [ShotPlan(asset_id="a", role="hook", in_ms=0, out_ms=16067)]
        clip = NS(start_frame=0, frame_count=483)
        self.assertTrue(_continuous_dialogue(self.plan, [clip], cover_tail=True))
        self.assertFalse(_continuous_dialogue(self.plan, [clip]))
        clip.frame_count = 482
        self.assertFalse(_continuous_dialogue(self.plan, [clip], cover_tail=True))

    def test_quiet_mix_requires_headroom_and_comparable_evidence(self):
        from leafray_worker.autonomous_bridge import _quiet_mix_gain
        a = replace(self.report, technical_passed=False, integrated_lufs=-31.2,
                    true_peak_dbtp=-17.2, temporal={"flash_count":0})
        self.assertEqual(_quiet_mix_gain(a, self.plan), 12)
        for invalid in (dict(true_peak_dbtp=-3), dict(ai_artistic_critique_active=True),
                        dict(integrated_lufs=-70), dict(strict_decode_ok=False),
                        dict(temporal={"flash_count":1})):
            self.assertEqual(_quiet_mix_gain(replace(a, **invalid), self.plan), 0)
        b = replace(a, technical_passed=True, integrated_lufs=-19.2, true_peak_dbtp=-5.2)
        selected, _ = compare_candidates_editorial(
            eval_a=a, eval_b=b, original_timeline_id="a", alternative_timeline_id="b",
            original_sha="a", alternative_sha="b", trigger="measured_mix_gain")
        self.assertTrue(selected)
