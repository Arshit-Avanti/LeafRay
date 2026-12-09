"""Generalized validation tests for Assignment 04 Recovery (AI autonomous pipeline & security)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from leafray_stack.autonomous.ai_provider import (
    AGY_EXE_DEFAULT,
    AGY_PINNED_SHA256,
    AIProviderConfig,
    AIProviderHub,
    AIProviderResult,
    GEMINI_PERMITTED_MODEL,
)
from leafray_stack.autonomous.resource_catalog import ResourceCatalog
from leafray_worker.color_look import LUT_CATALOG, look_id_for_cube, stage_hald
import leafray_worker.autonomous_bridge  # noqa: F401
from leafray_worker.components import component_catalog
from leafray_worker.errors import WorkerError, WorkerFailure
from leafray_worker.production import AI_AUTONOMOUS_POLICY, ProductionRequest, submit_production
from leafray_worker.worker import LeafRayWorker
from test_assignment01 import _run_ffmpeg, _sample_rgb_pixel
from test_assignment04 import TEMP_BASE


class RecoveryComponentsAndSecurityTests(unittest.TestCase):
    def test_all_13_cc0_luts_hash_verified_and_hald_staged(self):
        self.assertEqual(len(LUT_CATALOG), 13)
        self.assertEqual(look_id_for_cube("luxury_warm_editorial_v1.cube"), "ag02.luxury-warm-editorial.v1")
        catalog = component_catalog()
        self.assertEqual(len(catalog["color_looks"]), 13)
        self.assertIn("letterbox", catalog["composition_program"]["operations"])
        self.assertIn("vignette", catalog["composition_program"]["operations"])

        with TemporaryDirectory(dir=TEMP_BASE, prefix="rec04-hald-") as td:
            out_dir = Path(td)
            for look_id in (
                "ag02.restaurant-rec709.v1",
                "ag02.luxury-warm-editorial.v1",
                "ag02.travel-golden-hour.v1",
            ):
                hald_path, (fid, sha) = stage_hald(look_id, out_dir)
                self.assertTrue(hald_path.is_file())
                self.assertTrue(hald_path.read_bytes().startswith(b"P6\n125 125\n65535\n"))
                self.assertTrue(fid)
                self.assertEqual(len(sha), 64)

    def test_composition_vignette_letterbox_and_eq_render_in_worker(self):
        async def _run():
            with TemporaryDirectory(dir=TEMP_BASE, prefix="rec04-comp-") as td:
                root = Path(td)
                src = root / "src.mp4"
                _run_ffmpeg(
                    "-f", "lavfi", "-i", "color=c=0x8090a0:s=320x180:r=30:d=2",
                    "-f", "lavfi", "-i", "sine=f=440:r=48000:d=2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(src),
                )
                worker = LeafRayWorker(data_root=root / "data")
                worker.repo.create_project(
                    project_id="comp", name="Composition", workspace_root=worker.data_root / "projects" / "comp",
                )
                asset = (await worker.media.import_file("comp", src))["asset_id"]
                ops = [
                    {
                        "clip_id": "base",
                        "asset_id": asset,
                        "start_frame": 0,
                        "frame_count": 45,
                        "transform": {"fit": "fill", "brightness": 0.04, "contrast": 1.05, "saturation": 1.1, "sharpen": 0.2},
                    },
                    {
                        "clip_id": "vig",
                        "start_frame": 0,
                        "frame_count": 45,
                        "graphic": {"shape": "vignette", "fill": "000000"},
                        "transform": {"box_width": 1.0, "box_height": 1.0, "opacity": 0.5},
                    },
                    {
                        "clip_id": "bars",
                        "start_frame": 0,
                        "frame_count": 45,
                        "graphic": {"shape": "letterbox", "fill": "050508"},
                        "transform": {"box_width": 1.0, "box_height": 1.0, "opacity": 1.0},
                    },
                ]
                snd = {"clip_id": "snd", "asset_id": asset, "start_sample": 0, "sample_count": 72000, "volume": 0.7}
                req = ProductionRequest.model_validate({
                    "asset_ids": [asset],
                    "prefer_qsv": False,
                    "intent": {"aspect_ratio": "16:9", "render_quality_preset": "preview"},
                    "program": {
                        "composition": {
                            "output": {"width": 320, "height": 180, "prefer_qsv": False},
                            "video_tracks": [
                                {"track_id": "bg", "clips": ops[:1]},
                                {"track_id": "fx", "clips": ops[1:]},
                            ],
                            "audio_tracks": [{"track_id": "a", "clips": [snd]}],
                        },
                        "decisions": [
                            {"clip_id": "base", "purpose": "Primary footage plate"},
                            {"clip_id": "vig", "purpose": "Subtle optical corner falloff"},
                            {"clip_id": "bars", "purpose": "2.39 letterbox framing guide"},
                            {"clip_id": "snd", "purpose": "Audio bed"},
                        ],
                    },
                })
                job = submit_production(worker, "comp", req, "comp-new-shapes")
                worker.startup()
                try:
                    await worker.drain_until_idle(timeout_seconds=90)
                    done = worker.scheduler.get_job(job["job_id"])
                    self.assertEqual(done["status"], "succeeded", done)
                    res = done["result"]
                    self.assertEqual([o["operation"] for o in res["executed_program"]["operations"]],
                                     ["visual_excerpt", "vignette", "letterbox", "mix_audio"])
                    mp4 = Path(worker.media.resolve_artifact_path("comp", res["artifact_id"])["path"])
                    top_bar = _sample_rgb_pixel(mp4, 0.5, 320, 180, 160, 6)
                    center = _sample_rgb_pixel(mp4, 0.5, 320, 180, 160, 90)
                    self.assertLess(max(top_bar), 28)
                    self.assertGreater(center[2], 120)
                finally:
                    worker.shutdown_sync()

        asyncio.run(_run())

    def test_ai_policy_strict_gemini_38_flash_and_scoped_agy_settings(self):
        with self.assertRaises(ValueError):
            AIProviderConfig(gemini_model="gemini-2.5-flash")
        self.assertEqual(AIProviderConfig().gemini_model, GEMINI_PERMITTED_MODEL)

        hub = AIProviderHub(AIProviderConfig(agy_timeout_seconds=60))
        with TemporaryDirectory(dir=TEMP_BASE, prefix="rec04-agy-") as td:
            img = Path(td) / "sheet.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
            captured: list[tuple[list[str], dict]] = []

            def fake_run(cmd, **kwargs):
                settings_idx = cmd.index("--settings") + 1
                settings_json = json.loads(Path(cmd[settings_idx]).read_text(encoding="utf-8"))
                captured.append((cmd, settings_json))

                class _Proc:
                    returncode = 0
                    stderr = ""
                    stdout = json.dumps({"structured_output": {"overall_score": 88}})

                return _Proc()

            with patch.object(hub, "_probe_agy_usage", return_value={"has_quota": True, "detail": "quota_available"}), \
                 patch("leafray_stack.autonomous.ai_provider.hashlib.sha256") as mock_sha, \
                 patch.object(Path, "is_file", return_value=True), \
                 patch("leafray_stack.autonomous.ai_provider.subprocess.run", side_effect=fake_run):
                mock_sha.return_value.hexdigest.return_value = AGY_PINNED_SHA256
                res = hub._call_antigravity_cli(
                    task_kind="multimodal_creative_evaluation",
                    prompt="Inspect visual frame.",
                    schema={"type": "object"},
                    image_paths=[img],
                )
            self.assertIsNotNone(res)
            self.assertTrue(res.ok)
            cmd, settings_json = captured[0]
            self.assertIn("--add-dir", cmd)
            perms = settings_json["permissions"]
            self.assertEqual(len(perms["allow"]), 1)
            self.assertTrue(perms["allow"][0].startswith("read_file("))
            self.assertTrue(perms["allow"][0].endswith("/frames/*)"))
            for forbidden in ("write_file(*)", "read_url(*)", "command(*)", "mcp(*)"):
                self.assertIn(forbidden, perms["deny"])
            self.assertNotIn("read_file(*)", perms["deny"])
            self.assertEqual(AGY_EXE_DEFAULT.name.lower(), "agy.exe")

    def test_resource_catalog_security_rejects_untrusted_sources(self):
        with TemporaryDirectory(dir=TEMP_BASE, prefix="rec04-cat-") as td:
            cat = ResourceCatalog(cache_dir=Path(td))
            with self.assertRaises(ValueError):
                cat.acquire_verified_resource(
                    url="https://untrusted.example.com/lut.cube",
                    filename="lut.cube",
                    expected_license="CC0-1.0",
                )
            with self.assertRaises(ValueError):
                cat.acquire_verified_resource(
                    url="https://raw.githubusercontent.com/org/repo/main/payload.exe",
                    filename="payload.exe",
                    expected_license="MIT",
                )
            with self.assertRaises(ValueError):
                cat.acquire_verified_resource(
                    url="https://raw.githubusercontent.com/org/repo/main/tool.cube",
                    filename="tool.cube",
                    expected_license="AGPLv3",
                )


class RecoveryAutonomousPipelineTests(unittest.IsolatedAsyncioTestCase):
    def _make_source_pair(self, root: Path):
        c1, c2 = root / "scene_a.mp4", root / "scene_b.mp4"
        _run_ffmpeg(
            "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=3.0",
            "-f", "lavfi", "-i", "sine=f=330:r=48000:d=3.0",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(c1),
        )
        _run_ffmpeg(
            "-f", "lavfi", "-i", "smptehdbars=s=640x360:r=30:d=3.0",
            "-f", "lavfi", "-i", "sine=f=495:r=48000:d=3.0",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(c2),
        )
        return c1, c2

    async def test_honest_degraded_local_when_ai_providers_unavailable(self):
        with TemporaryDirectory(dir=TEMP_BASE, prefix="rec04-noai-") as td:
            root = Path(td)
            c1, c2 = self._make_source_pair(root)
            worker = LeafRayWorker(data_root=root / "data")
            worker.repo.create_project(
                project_id="noai", name="No AI", workspace_root=worker.data_root / "projects" / "noai",
            )
            a1 = (await worker.media.import_file("noai", c1))["asset_id"]
            a2 = (await worker.media.import_file("noai", c2))["asset_id"]
            req = ProductionRequest.model_validate({
                "asset_ids": [a1, a2],
                "prefer_qsv": False,
                "intent": {"render_quality_preset": "preview", "target_duration_seconds": 5},
            })
            job = submit_production(worker, "noai", req, "offline-check")
            offline_hub = AIProviderHub(AIProviderConfig(allow_agy_subprocess=False, gemini_max_retries=0))

            with patch("leafray_worker.autonomous_bridge.build_ai_hub", return_value=offline_hub), \
                 patch("leafray_stack.autonomous.ai_provider.read_gemini_credential", return_value=None):
                worker.startup()
                try:
                    await worker.drain_until_idle(timeout_seconds=120)
                finally:
                    worker.shutdown_sync()

            done = worker.scheduler.get_job(job["job_id"])
            self.assertEqual(done["status"], "succeeded", done)
            res = done["result"]
            self.assertEqual(res["production_plan"]["policy_version"], AI_AUTONOMOUS_POLICY)
            self.assertEqual(res["acceptance"]["intelligence"], "degraded_local")
            self.assertEqual(res["acceptance"]["creative"], "pending")
            self.assertEqual(res["creative_evaluation"]["state"], "incomplete")
            self.assertIn("exact_video_frame_grid", res["validation"])
            self.assertTrue(res["content_inspection"]["strict_decode"])
            # Internal prepared stems stay out of user-facing media library listing.
            self.assertEqual({a["asset_id"] for a in worker.media.list_assets("noai")}, {a1, a2})

    async def test_ai_driven_autonomous_production_and_reedit_selection(self):
        with TemporaryDirectory(dir=TEMP_BASE, prefix="rec04-reedit-") as td:
            root = Path(td)
            c1, c2 = self._make_source_pair(root)
            worker = LeafRayWorker(data_root=root / "data")
            worker.repo.create_project(
                project_id="aidev", name="AI Edit", workspace_root=worker.data_root / "projects" / "aidev",
            )
            a1 = (await worker.media.import_file("aidev", c1))["asset_id"]
            a2 = (await worker.media.import_file("aidev", c2))["asset_id"]
            req = ProductionRequest.model_validate({
                "asset_ids": [a1, a2],
                "prefer_qsv": False,
                "intent": {"render_quality_preset": "preview", "target_duration_seconds": 5},
            })
            job = submit_production(worker, "aidev", req, "ai-reedit-check")

            eval_calls = 0

            def fake_structured(self_hub, *, task_kind, prompt, schema, image_paths=None, **kwargs):
                nonlocal eval_calls
                if task_kind == "multimodal_footage_understanding":
                    return AIProviderResult(
                        ok=True,
                        provider="gemini_3_8_flash",
                        model=GEMINI_PERMITTED_MODEL,
                        task_kind=task_kind,
                        is_real_ai=True,
                        payload={
                            "detected_subject_domain": "Geometric Studio Motion Test",
                            "semantic_overview": "Two distinct studio calibration plates suitable for tight editorial montage.",
                            "clips": [
                                {"asset_id": a1, "semantic_summary": "Animated reference chart", "detected_subjects": ["chart"], "lighting_mood": "neutral", "shot_scale": "medium"},
                                {"asset_id": a2, "semantic_summary": "HD studio color bars", "detected_subjects": ["bars"], "lighting_mood": "crisp", "shot_scale": "wide"},
                            ],
                        },
                    )
                if task_kind == "ai_creative_direction_and_research":
                    return AIProviderResult(
                        ok=True,
                        provider="antigravity",
                        model="gemini-4-hydrogen-low",
                        task_kind=task_kind,
                        is_real_ai=True,
                        payload={
                            "niche": "Motion Design",
                            "sub_niche": "Editorial Calibration",
                            "research_reference_principle": "Rhythmic hard-cut escalation with balanced neutral grade",
                            "creative_concept": "Clean crisp editorial pairing with subtle push-in depth",
                            "narrative_arc": "Establish motion -> resolve frame",
                            "pacing_style": "balanced",
                            "target_duration_s": 4.4,
                            "ordered_shots": [
                                {"asset_id": a1, "role": "hook", "narrative_act": "opening", "duration_s": 2.2, "start_bias": "early", "transition_in": "hard_cut", "transition_ms": 0, "speed_factor": 1.0, "push_in_zoom": 1.05, "rationale": "Strong opening visual"},
                                {"asset_id": a2, "role": "resolve", "narrative_act": "resolution", "duration_s": 2.2, "start_bias": "recommended_window", "transition_in": "fade", "transition_ms": 300, "speed_factor": 1.0, "push_in_zoom": 1.0, "rationale": "Clean visual close"},
                            ],
                            "lut_filename": "natural_cinematic_v1.cube",
                            "lut_intensity": 0.42,
                            "use_licensed_music": False,
                            "use_contextual_foley": False,
                            "audio_mood_tags": ["neutral"],
                            "enable_motion_graphic": False,
                            "motion_style": "none",
                        },
                    )
                eval_calls += 1
                if eval_calls == 1:
                    return AIProviderResult(
                        ok=True,
                        provider="antigravity",
                        model="gemini-4-hydrogen-low",
                        task_kind=task_kind,
                        is_real_ai=True,
                        payload={
                            "overall_score": 68,
                            "critique_summary": "Initial grade slightly dim; lifting exposure improves highlight separation.",
                            "weaknesses": ["Midtone exposure slightly conservative"],
                            "recommended_refinement": "lift_exposure_and_lut",
                        },
                    )
                return AIProviderResult(
                    ok=True,
                    provider="antigravity",
                    model="gemini-4-hydrogen-low",
                    task_kind=task_kind,
                    is_real_ai=True,
                    payload={
                        "overall_score": 86,
                        "critique_summary": "Refined pass resolves exposure cleanly with cohesive contrast and timing.",
                        "weaknesses": [],
                        "recommended_refinement": "none",
                    },
                )

            with patch.object(AIProviderHub, "request_structured", new=fake_structured):
                worker.startup()
                try:
                    await worker.drain_until_idle(timeout_seconds=150)
                finally:
                    worker.shutdown_sync()

            done = worker.scheduler.get_job(job["job_id"])
            self.assertEqual(done["status"], "succeeded", done)
            res = done["result"]
            self.assertEqual(res["acceptance"]["intelligence"], "ai_driven")
            self.assertEqual(res["acceptance"]["creative"], "passed")
            self.assertEqual(res["creative_evaluation"]["state"], "evaluated")
            self.assertEqual(res["creative_evaluation"]["overall_score"], 86)
            self.assertTrue(res["creative_evaluation"]["refinement_attempted"])
            self.assertTrue(res["creative_evaluation"]["refinement_selected"])
            self.assertEqual(res["refinement_comparison"]["decision"], "selected_refined_reedit")
            self.assertEqual(res["refinement_comparison"]["selected_timeline_id"], res["timeline_id"])
            self.assertIn("exact_video_frame_grid", res["validation"])
            self.assertTrue(res["content_inspection"]["strict_decode"])


if __name__ == "__main__":
    unittest.main()
