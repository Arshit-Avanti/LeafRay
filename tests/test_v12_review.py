"""Offline review and comparison gates. No credential or external calls."""

from dataclasses import replace
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from leafray_stack.autonomous.evaluator import (
    PY_ENV_PYTHON, _TECH_AND_FILMSTRIP_SCRIPT, EvaluationReport,
    apply_bounded_refinement, compare_candidates_editorial,
)
from leafray_stack.autonomous.research_director import AutonomousProductionPlan, ShotPlan
from leafray_worker.application_planning import _parse_model_object
from leafray_worker.decoder import BIN
from leafray_worker.production_creative import ProductionCreativeRouter


class ReviewTests(unittest.TestCase):
    a = EvaluationReport(True, True, 6, -14, -2, 0, 0, 70, True, "Camera snaps back at 3 s",
                         observations=[{"timestamp_s": 3.02}], recommended_refinement="smooth_camera_reset",
                         evaluator_provider="reviewer")

    def test_json_envelope(self):
        self.assertEqual(_parse_model_object('```json\n{"x":1}\n```'), {"x": 1})
        for invalid in ('{"x":1,"x":2}', '{"x":NaN}', '{"x":1e500}', '{}{}', '[]', 'notes {}'):
            with self.assertRaises(ValueError):
                _parse_model_object(invalid)

    def test_localized_reframe(self):
        plan = AutonomousProductionPlan(niche="sport", sub_niche="race", creative_concept="finish",
            narrative_arc="run", target_duration_s=6, aspect_ratio="16:9", timed_dialogue=True,
            shots=[ShotPlan(asset_id="a", role="hook", in_ms=0, out_ms=3000, push_in_zoom=1.12),
                   ShotPlan(asset_id="a", role="resolve", in_ms=3000, out_ms=6000)])
        result, changed = apply_bounded_refinement(plan, self.a)
        self.assertTrue(changed)
        self.assertEqual(result.shots[0].push_in_zoom, 1)
        self.assertEqual(result.shots[0].model_copy(update={"push_in_zoom":1.12}), plan.shots[0])
        self.assertEqual(plan.shots[1], result.shots[1])
        self.assertFalse(apply_bounded_refinement(result, self.a)[1])

    def test_comparison(self):
        def check(**changes):
            return compare_candidates_editorial(eval_a=self.a, eval_b=replace(self.a, overall_score=90, **changes),
                original_timeline_id="a", alternative_timeline_id="b", original_sha="1", alternative_sha="2",
                trigger="smooth_camera_reset")
        self.assertTrue(check()[0])
        self.assertFalse(check(temporal={"flash_count":1})[0])
        self.assertFalse(check(rubric="other")[0])
        selected, evidence = check(ai_artistic_critique_active=False)
        self.assertFalse(selected)
        self.assertEqual(evidence["scores"], {})

    def test_reserve(self):
        router = ProductionCreativeRouter(Path.cwd(), timed_dialogue=True)
        router._reviewer = router._client
        router._counts["multimodal_creative_evaluation"] = 1
        with patch.object(router, "_remaining_seconds", return_value=120):
            self.assertTrue(router.can_review_alternative(70))
            self.assertFalse(router.can_review_alternative(80))
            router._blocked.add(router._reviewer)
            self.assertFalse(router.can_review_alternative(70))

    def test_interstitial_flash(self):
        with TemporaryDirectory(dir=r"D:\LeafRayData\temp", prefix="review12-") as folder:
            root = Path(folder)
            video = root / "sample.mp4"
            subprocess.run([str(BIN / "ffmpeg.exe"), "-v", "error", "-f", "lavfi", "-i",
                "color=black:s=320x180:r=30:d=2", "-f", "lavfi", "-i", "sine=d=2",
                "-vf", "drawbox=color=white:t=fill:enable='eq(n,17)'", "-c:v", "libx264", str(video)],
                check=True, timeout=30)
            cfg = root / "cfg.json"
            cfg.write_text(json.dumps({"video_path": str(video), "sheet_path": str(root/"sheet.jpg"),
                "audio_preview_wav": str(root/"audio.wav"), "cut_times_s":[0,1]}), encoding="utf8")
            proc = subprocess.run([str(PY_ENV_PYTHON), "-B", "-c", _TECH_AND_FILMSTRIP_SCRIPT,
                str(cfg), str(Path(__file__).resolve().parents[1])], capture_output=True, check=True, timeout=90)
            report = json.loads(proc.stdout)
            self.assertEqual(report["temporal"]["flash_candidates_s"], [.567])
            self.assertEqual(report["temporal"]["frames"], 60)
            self.assertGreater(report["true_peak_dbtp"], -30)
