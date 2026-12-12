"""V08 production policy, per-job API authorization and provider budget tests."""

from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from leafray_stack.autonomous.evaluator import _eval_schema
from leafray_worker.autonomous_bridge import build_ai_hub
from leafray_worker.production import FRAME_GRID_POLICY, ProductionRequest, _new_production_policy
from leafray_worker.production_creative import ProductionCreativeRouter
from leafray_worker.production_runtime import production_runtime
from leafray_worker.templates import CreativeIntent


class V08RuntimeTests(unittest.TestCase):
    def test_agent_launch_and_unapproved_dns_fail_under_production_policy(self):
        with production_runtime() as audit:
            with self.assertRaises(PermissionError):
                subprocess.run([sys.executable, "-B", "-c", "raise SystemExit(99)"])
            with self.assertRaises(PermissionError):
                socket.getaddrinfo("localhost", 443)
        self.assertEqual(audit.snapshot()["denied"], 2)
        self.assertEqual(audit.snapshot()["processes"], {})
        self.assertEqual(audit.snapshot()["endpoints"], {})

    def test_production_ignores_legacy_agent_and_gemini_environment(self):
        with patch.dict("os.environ", {"LEAFRAY_GEMINI_BILLING_DISABLED_TARGET": "LeafRay/GeminiFree"}):
            hub = build_ai_hub(for_production=True)
        self.assertFalse(hub.config.allow_agy_subprocess)
        self.assertFalse(hub.config.prefer_antigravity_for_complex)
        self.assertFalse(hub.config.allow_gemini_api)
        self.assertFalse(hub.config.allow_multimodal_attachments)

    def test_job_authorization_defaults_to_local_and_is_serialized_when_set(self):
        request = ProductionRequest(asset_ids=["asset-" + "0" * 32], intent=CreativeIntent())
        self.assertNotIn("approved_external_review", request.model_dump())
        approved = request.model_copy(update={"approved_external_review": True})
        self.assertTrue(approved.model_dump()["approved_external_review"])

    def test_fresh_install_without_ag02_chooses_native_frame_grid(self):
        request = ProductionRequest(asset_ids=["asset-" + "0" * 32], intent=CreativeIntent())
        with patch("leafray_stack.engines.python.PY_ENV_PYTHON", Path("missing-ag02-python.exe")):
            self.assertEqual(_new_production_policy(request), FRAME_GRID_POLICY)

    def test_router_rejects_unscoped_attachment_and_invalid_schema(self):
        with TemporaryDirectory(dir=r"D:\LeafRayData\temp") as root:
            router = ProductionCreativeRouter(Path(root))
            schema = {"type": "object", "required": ["description"]}
            with patch.object(router._client, "complete", return_value={"unexpected": 1}) as client:
                out = router.request_structured(
                    task_kind="multimodal_creative_evaluation", prompt="Describe the fixture.",
                    schema=schema, image_paths=[Path(root).parent / "unapproved.jpg"],
                )
                self.assertFalse(out.ok)
                client.assert_not_called()
                out = router.request_structured(
                    task_kind="ai_creative_direction_and_research", prompt="Describe the fixture.", schema=schema,
                )
                self.assertEqual(out.error_detail, "production_api_schema_mismatch")
                client.assert_called_once()
                self.assertFalse(router.request_structured(
                    task_kind="ai_creative_direction_and_research", prompt="Try again.", schema=schema,
                ).ok)
                client.assert_called_once()

    def test_time_coded_review_has_reserved_response_budget_and_duration_limit(self):
        with TemporaryDirectory(dir=r"D:\LeafRayData\temp") as root:
            path = Path(root) / "fixture.png"
            path.write_bytes(b"\x89PNG\r\n\x1a\nfixture")
            router = ProductionCreativeRouter(Path(root))
            reply = {
                "overall_score": 65, "critique_summary": "The second card is readable.",
                "weaknesses": [], "recommended_refinement": "none",
                "observations": [{"timestamp_s": 1.0, "area": "readability", "finding": "The second card is readable."}],
            }
            with patch.object(router._client, "complete", return_value=reply) as client:
                valid = router.request_structured(
                    task_kind="multimodal_creative_evaluation", prompt="Review the rendered output.",
                    schema=_eval_schema(2.0), image_paths=[path], max_output_tokens=1600,
                )
                self.assertTrue(valid.ok)
                self.assertEqual(client.call_args.kwargs["max_tokens"], 3800)
                reply["observations"][0]["timestamp_s"] = 3.0
                invalid = router.request_structured(
                    task_kind="multimodal_creative_evaluation", prompt="Review the rendered output.",
                    schema=_eval_schema(2.0), image_paths=[path], max_output_tokens=1600,
                )
                self.assertEqual(invalid.error_detail, "production_api_schema_mismatch")
