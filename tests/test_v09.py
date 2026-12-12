from pathlib import Path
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
