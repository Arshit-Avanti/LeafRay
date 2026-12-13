import unittest
from unittest.mock import patch

from leafray_stack.autonomous import local_inference as local
from leafray_worker import production_runtime as runtime
from tests import qualify_v13_qwen as bench


class QwenQualification(unittest.TestCase):
    def test_b13171_cli_profiles(self):
        for vision in (False, True):
            models = ["model", "projector"] if vision else ["model"]
            args = local._qwen_args(models, {}, "color?")
            self.assertIn("--offline", args)
            self.assertEqual("--reasoning" in args, not vision)
            self.assertEqual("--image" in args, vision)
            self.assertEqual(args[args.index("-ngl")+1], "0")

    def test_limited_memory_prevents_verification_and_process_launch(self):
        with patch.object(local, "available_memory_bytes", return_value=8192*2**20), \
                patch.object(local, "_verified") as verify, patch.object(local, "_run") as run:
            rows = list(bench.qualify(full=True))
            self.assertEqual([x["blocked"] for x in rows], ["MemoryError"])
            verify.assert_not_called()
            run.assert_not_called()

    def test_failed_vision_blocks_escalation(self):
        with patch.object(bench, "probe", side_effect=[{"passed": v} for v in [True]*3+[False]]) as probe:
            rows = list(bench.qualify(full=True))
            self.assertEqual([x["layers"] for x in rows], [0, 0, 4, 4])
            self.assertEqual(probe.call_count, 4)

    def test_observation_cache_lifetime_and_shape(self):
        image = (bytes(64*32*3), 64, 32)
        with patch.object(local, "observe", return_value=dict(
                zone="top_left", subject="object", framing="wide", seconds=1.1)) as call:
            rows = local.observe_batch([image, image, (image[0], 32, 64), (b"x"*len(image[0]), 64, 32)])
            self.assertEqual([x["cache_hit"] for x in rows], [False, True, False, False])
            self.assertEqual(rows[1]["seconds"], 0.)
            self.assertFalse(local.observe_batch([image])[0]["cache_hit"])
            self.assertEqual(call.call_count, 4)

    def test_no_production_vulkan_or_unpinned_path(self):
        with self.assertRaises(PermissionError):
            runtime.record_inference_launch(local.ROOT/"llama-vulkan/llama-server.exe")
        audit = runtime.ProductionAudit({})
        token = runtime._active.set(audit)
        try:
            with self.assertRaises(PermissionError):
                runtime.record_inference_launch(local.ROOT/"llama-vulkan/llama-mtmd-cli.exe")
            self.assertEqual(audit.denied, 1)
        finally:
            runtime._active.reset(token)

    def test_numeric_timings_only(self):
        log = (b"offloaded 4/33 layers to GPU\nprivate\nload time = 302.42 ms\n"
               b"prompt eval time = 241.45 ms / 4 tokens (60.36 ms per token, 16.57 tokens per second)\n"
               b"eval time = 456.20 ms / 2 runs (228.10 ms per token, 4.38 tokens per second)")
        self.assertEqual(local._timings(log), dict(load_ms=302.42, prompt_ms=241.45, prompt_tps=16.57,
                         generation_ms=456.20, generation_tps=4.38, offloaded=4, total_layers=33))
