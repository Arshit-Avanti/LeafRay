from dataclasses import replace
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from leafray_stack.autonomous.evaluator import EvaluationReport, apply_bounded_refinement, compare_candidates_editorial
from leafray_stack.autonomous.footage_intelligence import analyze_project_footage, PY_ENV_PYTHON
from leafray_stack.autonomous.research_director import AutonomousProductionPlan, ShotPlan
from leafray_worker.application_planning import PlannerUnavailable
from leafray_worker.decoder import BIN
from leafray_worker.production_creative import ProductionCreativeRouter


class CreativeUpgradeTests(unittest.TestCase):
    def test_rate_limit_isolation_review_reserve_and_cache(self):
        with TemporaryDirectory(dir=r"D:\LeafRayData\temp") as root:
            path = Path(root) / "test.jpg"
            path.write_bytes(bytes.fromhex("ffd8ff00"))
            router = ProductionCreativeRouter(path.parent, source_hashes={"a": "1" * 64})
            second, first = router._clients
            with patch.object(first, "complete", side_effect=PlannerUnavailable("planner_http_429")), \
                 patch.object(second, "complete", return_value={"ok": True}) as client:
                def ask(task):
                    return router.request_structured(task_kind=task, prompt=root,
                        schema={"type": "object", "required": ["ok"]}, image_paths=[path])
                self.assertTrue(ask("multimodal_footage_understanding").ok)
                self.assertEqual([e["status"] for e in router.event_log], ["planner_http_429", "validated"])
                router._counts.clear()
                self.assertTrue(ask("multimodal_footage_understanding").ok)
                self.assertEqual(router.event_log[-1]["status"], "cache_hit")
                self.assertEqual(client.call_count, 1)
                for i in range(6):
                    ask(f"autonomous_program_{i}")
                self.assertEqual(router.requests_remaining, 2)
                for _ in range(2):
                    self.assertTrue(ask("multimodal_creative_evaluation").ok)
                self.assertEqual(router.requests_remaining, 0)

    def test_timestamped_replacement_and_comparable_critic(self):
        plan = AutonomousProductionPlan(
            niche="education", sub_niche="lab", narrative_arc="show then explain", creative_concept="lab",
            aspect_ratio="16:9", target_duration_s=4,
            shots=[ShotPlan(asset_id=x, role="detail", in_ms=0, out_ms=2000) for x in ("a", "b")])
        window = SimpleNamespace(start_ms=4000, end_ms=6200, duration_ms=2200, quality_score=.8, is_usable=True)
        report = SimpleNamespace(clips=[SimpleNamespace(asset_id="b", best_windows=[window])])
        a = EvaluationReport(True, True, 4, -14, -2, 0, 0, 70, True, "Replace the second interval.",
                             observations=[{"timestamp_s": 3}], recommended_refinement="replace_weak_window",
                             evaluator_provider="reviewer A")
        revised, changed = apply_bounded_refinement(plan, a, footage_report=report)
        self.assertTrue(changed)
        self.assertEqual([s.in_ms for s in revised.shots], [0, 4000])
        self.assertEqual(plan.shots[1].in_ms, 0)
        def selected(first, second):
            chosen, evidence = compare_candidates_editorial(eval_a=first, eval_b=second, original_timeline_id="a",
                alternative_timeline_id="b", original_sha="a", alternative_sha="b", trigger="replace_weak_window")
            self.assertEqual(evidence["review_evidence"]["refined"]["reviewer"], second.evaluator_provider)
            return chosen
        self.assertFalse(selected(a, replace(a, overall_score=97, evaluator_provider="reviewer B")))
        self.assertTrue(selected(a, replace(a, overall_score=80)))
        local = replace(a, ai_artistic_critique_active=False)
        self.assertFalse(selected(local, replace(local, overall_score=98)))
        self.assertFalse(selected(a, replace(a, overall_score=90, technical_passed=False)))

    @unittest.skipUnless(PY_ENV_PYTHON.is_file(), "Needs AG-02")
    def test_scene_boundary_and_late_audio(self):
        with TemporaryDirectory(dir=r"D:\LeafRayData\temp") as td:
            root = Path(td)
            video = root / "scenes.mp4"
            subprocess.run([
                str(BIN / "ffmpeg.exe"), "-v", "error", "-f", "lavfi", "-i",
                "color=red:s=320x180:r=30:d=6[a];color=blue:s=320x180:r=30:d=8[b];[a][b]concat=n=2:v=1:a=0",
                "-f", "lavfi", "-i", "sine=frequency=600:duration=1,adelay=13000",
                "-c:v", "libx264", "-c:a", "aac", str(video),
            ], check=True, timeout=30)
            report = analyze_project_footage(assets=[{
                "asset_id": "asset-" + "1"*32, "path": str(video), "asset_kind": "video",
                "duration_seconds": 14, "has_audio": True,
            }], scratch_dir=root / "scratch", ai_hub=None)
            evidence = report.evidence()[0]["observed"]
            self.assertTrue(any(abs(t-6000) < 200 for t in evidence["scene_changes_ms"]))
            self.assertGreater(evidence["audio_ms"], 13000)
            self.assertGreater(evidence["levels"][-1]["rms_dbfs"], -45)
            self.assertGreater(len(evidence["sampled_frames"]), 24)
            self.assertTrue(all(not (w.start_ms < 6000 < w.end_ms) for w in report.clips[0].best_windows))

    def test_forward_replay_is_joined_only_on_requested_recut(self):
        plan = AutonomousProductionPlan(niche="film", sub_niche="sports", narrative_arc="action",
            creative_concept="motion", aspect_ratio="16:9", target_duration_s=5,
            shots=[ShotPlan(asset_id="a", role="detail", in_ms=i, out_ms=i+1800)
                   for i in (0, 900, 1400)])
        evaluation = EvaluationReport(True, True, 5, -14, -2, 0, 0, 42, True, "Repeated source.")
        self.assertFalse(apply_bounded_refinement(plan, evaluation)[1])
        revised, changed = apply_bounded_refinement(plan, replace(evaluation,
            recommended_refinement="tighten_pacing_and_recut"))
        self.assertTrue(changed)
        self.assertEqual(len(revised.shots), 1)
        self.assertEqual(revised.target_duration_s, 3.2)
        self.assertEqual(len(plan.shots), 3)
