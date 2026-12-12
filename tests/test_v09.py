from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from leafray_stack.autonomous.evaluator import EvaluationReport, apply_bounded_refinement, compare_candidates_editorial
from leafray_stack.autonomous.research_director import AutonomousProductionPlan, ShotPlan
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from leafray_worker.application_planning import PlannerUnavailable
from leafray_worker.production_creative import ProductionCreativeRouter


class CreativeUpgradeTests(unittest.TestCase):
    def test_rate_limit_isolation_review_reserve_and_cache(self):
        with TemporaryDirectory(dir=r"D:\LeafRayData\temp") as root:
            path = Path(root) / "test.jpg"
            path.write_bytes(bytes.fromhex("ffd8ff00"))
            router = ProductionCreativeRouter(path.parent, source_hashes={"a": "1" * 64})
            first, second = router._clients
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
            return compare_candidates_editorial(eval_a=first, eval_b=second, original_timeline_id="a",
                alternative_timeline_id="b", original_sha="a", alternative_sha="b", trigger="replace_weak_window")[0]
        self.assertFalse(selected(a, replace(a, overall_score=97, evaluator_provider="reviewer B")))
        self.assertTrue(selected(a, replace(a, overall_score=80)))
        local = replace(a, ai_artistic_critique_active=False)
        self.assertFalse(selected(local, replace(local, overall_score=98)))
        self.assertFalse(selected(a, replace(a, overall_score=90, technical_passed=False)))
