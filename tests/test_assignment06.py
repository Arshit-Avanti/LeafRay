"""Assignment 06 provider budget and production regression cases."""
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from leafray_stack.autonomous.ai_provider import AIProviderConfig, AIProviderHub, GEMINI_CREDENTIAL_TARGETS
from leafray_worker.autonomous_bridge import build_ai_hub


class ProviderBudgetTests(unittest.TestCase):
    def test_operator_selects_one_billing_disabled_credential(self):
        with patch.dict("os.environ", {"LEAFRAY_GEMINI_BILLING_DISABLED_TARGET": GEMINI_CREDENTIAL_TARGETS[1]}, clear=True):
            hub = build_ai_hub()
            self.assertTrue(hub.config.allow_gemini_api)
            self.assertEqual(hub.config.gemini_credential_target, GEMINI_CREDENTIAL_TARGETS[1])
            self.assertFalse(hub.config.allow_multimodal_attachments)
        with patch.dict("os.environ", {}, clear=True):
            self.assertFalse(build_ai_hub().config.allow_gemini_api)
        with self.assertRaises(ValueError):
            AIProviderConfig(gemini_credential_target="arbitrary-target")

    def test_quota_rejection_spends_attempt_and_holds_the_selected_account(self):
        hub = AIProviderHub(AIProviderConfig(
            allow_agy_subprocess=False, gemini_credential_target=GEMINI_CREDENTIAL_TARGETS[1],
            max_requests_per_run=2,
        ))
        with patch("leafray_stack.autonomous.ai_provider.read_gemini_credential", return_value="fixture-key") as cred, patch(
            "leafray_stack.autonomous.ai_provider.urllib.request.urlopen",
            side_effect=HTTPError("https://fixture.invalid", 429, "", {}, None),
        ) as infer:
            for _ in range(2):
                result = hub.request_structured(task_kind="test", prompt="Synthetic only", schema={})
                self.assertFalse(result.ok)
                self.assertIn("HTTP 429", result.error_detail)
            infer.assert_called_once()
            cred.assert_called_once_with(GEMINI_CREDENTIAL_TARGETS[1])
            self.assertEqual(hub.requests_remaining, 1)
            request = infer.call_args.args[0]
            self.assertTrue(request.full_url.endswith("/gemini-3.8-flash:generateContent"))
            self.assertNotIn("temperature", json.loads(request.data)["generationConfig"])

    def test_expired_budget_does_not_read_credential_or_call_inference(self):
        hub = AIProviderHub(AIProviderConfig(allow_agy_subprocess=False))
        with patch.object(hub, "_remaining_seconds", return_value=0), patch(
            "leafray_stack.autonomous.ai_provider.read_gemini_credential",
        ) as cred:
            result = hub.request_structured(task_kind="test", prompt="Synthetic only", schema={})
            self.assertFalse(result.ok)
            self.assertIn("budget", result.error_detail)
            cred.assert_not_called()

    def test_dual_gemini_independent_verification_refuses_unconfirmed_live(self):
        from leafray_stack.autonomous.ai_provider import verify_dual_gemini_configurations

        with patch("leafray_stack.autonomous.ai_provider.read_gemini_credential", return_value="fixture-key"):
            class _Resp:
                def __init__(self, body: dict):
                    self._b = json.dumps(body).encode("utf-8")

                def read(self, _limit: int = -1):
                    return self._b

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

            with patch(
                "leafray_stack.autonomous.ai_provider.urllib.request.urlopen",
                return_value=_Resp({"name": "models/gemini-3.8-flash"}),
            ):
                rep = verify_dual_gemini_configurations(
                    confirmed_billing_disabled_targets=(GEMINI_CREDENTIAL_TARGETS[0],),
                    live_test=True,
                )
        self.assertTrue(rep["all_credentials_present"])
        self.assertTrue(rep["all_metadata_ok"])
        self.assertEqual(rep["targets"][GEMINI_CREDENTIAL_TARGETS[1]]["live_status"], "blocked_billing_unconfirmed")
        self.assertFalse(rep["targets"][GEMINI_CREDENTIAL_TARGETS[1]]["live_generation_ok"])
        with patch.dict(
            "os.environ",
            {"LEAFRAY_GEMINI_BILLING_DISABLED_TARGET": GEMINI_CREDENTIAL_TARGETS[1], "LEAFRAY_MEDIA_TRANSFER_AUTHORIZED": "1"},
            clear=True,
        ):
            hub = build_ai_hub()
            self.assertTrue(hub.config.billing_disabled_confirmed)
            self.assertTrue(hub.config.allow_multimodal_attachments)
            self.assertGreaterEqual(hub.config.wall_budget_seconds, 400)


class CameraMotionTests(unittest.TestCase):
    def test_rendered_push_and_pull_change_subject_scale(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from leafray_stack.autonomous.multi_engine_executor import _camera_motion_filter
        from leafray_worker.local_files import DATA_ROOT
        from test_assignment01 import _probe_json, _run_ffmpeg, _sample_rgb_pixel

        with TemporaryDirectory(dir=DATA_ROOT / "temp", prefix="a06-camera-") as directory:
            for factor, early_visible in ((1.20, False), (0.83, True)):
                path = Path(directory) / f"camera-{factor}.mp4"
                motion = _camera_motion_filter(320, 180, 60, factor, "ease_in_out", 0.5, 0.5)
                _run_ffmpeg(
                    "-f", "lavfi", "-i", "color=blue:s=320x180:r=30:d=2",
                    "-vf", f"drawbox=x=100:y=40:w=120:h=100:color=red:t=fill,{motion}",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path),
                )
                self.assertEqual(int(_probe_json(path)["streams"][0]["nb_read_frames"]), 60)
                for time, red in ((0.1, early_visible), (1.85, not early_visible)):
                    rgb = _sample_rgb_pixel(path, time, 320, 180, 92, 90)
                    self.assertEqual(rgb[0] > rgb[2], red, (factor, time, rgb))
