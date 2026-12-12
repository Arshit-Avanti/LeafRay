"""Operation-specific acceptance for the production program and CFR timeline path."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from leafray_worker.errors import WorkerError, WorkerFailure
from leafray_worker.production import ProductionRequest, submit_production
from leafray_worker.worker import LeafRayWorker
from test_assignment01 import _run_ffmpeg, _sample_rgb_pixel
from test_assignment04 import TEMP_BASE


class ProgramRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_program_compiles_keyframed_graphics_and_audio_from_project_assets(self):
        with TemporaryDirectory(dir=TEMP_BASE, prefix="cx01-program-") as directory:
            root = Path(directory)
            source = root / "source.mp4"
            _run_ffmpeg(
                "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=30:d=3",
                "-f", "lavfi", "-i", "sine=f=432:r=48000:d=3",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(source),
            )
            worker = LeafRayWorker(data_root=root / "data")
            for pid in ("demo", "other"):
                worker.repo.create_project(
                    project_id=pid, name=pid, workspace_root=worker.data_root / "projects" / pid,
                )
            asset = (await worker.media.import_file("demo", source))["asset_id"]
            operations = [
                {"clip_id": "plate", "asset_id": asset, "start_frame": 0, "source_frame": 15, "frame_count": 60},
                {"clip_id": "move", "start_frame": 0, "frame_count": 60,
                 "graphic": {"shape": "ellipse", "fill": "f01010"},
                 "transform": {"box_width": 0.25, "box_height": 0.4},
                 "animation": {"position": [{"frame": 0, "x": 0.25, "y": 0.5},
                                            {"frame": 59, "x": 0.75, "y": 0.5}]}},
                {"clip_id": "line", "start_frame": 30, "frame_count": 30,
                 "graphic": {"shape": "rectangle", "fill": "00e010"},
                 "transform": {"x": 0.5, "y": 0.85, "box_width": 0.5, "box_height": 0.10}},
            ]
            sound = {"clip_id": "sound", "asset_id": asset, "start_sample": 48000,
                     "source_sample": 0, "sample_count": 48000, "volume": 0.6}
            composition = {
                "output": {"width": 320, "height": 180, "prefer_qsv": False},
                "video_tracks": [{"track_id": "background", "clips": operations[:1]},
                                 {"track_id": "graphics", "clips": operations[1:]}],
                "audio_tracks": [{"track_id": "sound", "clips": [sound]}],
            }
            decisions = [{"clip_id": item["clip_id"], "purpose": purpose} for item, purpose in zip(
                [*operations, sound], ("Anchor the composition", "Move focus across the frame",
                                      "Introduce a second accent", "Bring in tone on the second beat"), strict=True,
            )]
            program = {"composition": composition, "decisions": decisions}
            fields = {"asset_ids": [asset], "intent": {}, "prefer_qsv": False}
            with self.assertRaises(ValidationError):
                ProductionRequest.model_validate(fields | {"program": program | {"decisions": decisions[:-1]}})
            with self.assertRaises(ValidationError):
                ProductionRequest.model_validate(fields | {"program": program, "asset_ids": []})
            with self.assertRaises(ValidationError):
                ProductionRequest.model_validate(fields | {"program": program, "filter": "untrusted"})
            bad = dict(operations[2], graphic={"shape": "rectangle", "fill": "red;movie=anything"})
            bad_spec = dict(composition, video_tracks=[{"track_id": "bad", "clips": [bad]}])
            with self.assertRaises(ValidationError):
                ProductionRequest.model_validate(fields | {"program": {"composition": bad_spec, "decisions": decisions}})

            request = ProductionRequest.model_validate(fields | {"program": program})
            with self.assertRaises(WorkerError) as deny:
                submit_production(worker, "other", request, "scope")
            self.assertEqual(deny.exception.failure, WorkerFailure.NOT_FOUND)
            job = submit_production(worker, "demo", request, "typed-program")
            self.assertEqual(submit_production(worker, "demo", request, "typed-program")["job_id"], job["job_id"])
            worker.startup()
            try:
                await worker.drain_until_idle(timeout_seconds=90)
                finished = worker.scheduler.get_job(job["job_id"])
                self.assertEqual(finished["status"], "succeeded", finished)
                result = finished["result"]
                self.assertEqual(result["acceptance"]["intelligence"], "provided_program")
                self.assertEqual(result["acceptance"]["creative"], "pending")
                self.assertEqual(result["creative_evaluation"]["state"], "incomplete")
                self.assertEqual(int(result["streams"][0]["nb_read_frames"]), 60)
                self.assertEqual([x["operation"] for x in result["executed_program"]["operations"]],
                                 ["visual_excerpt", "ellipse", "rectangle", "mix_audio"])
                self.assertEqual(result["executed_program"]["operations"][1]["keyframes"], 2)
                movie = Path(worker.media.resolve_artifact_path("demo", result["artifact_id"])["path"])
                for t, x, y, channel in (
                    (0.0, 80, 90, 0), (0.0, 47, 60, 2), (1.8, 224, 90, 0),
                    (1.8, 80, 90, 2), (0.8, 160, 153, 2), (1.5, 160, 153, 1),
                ):
                    rgb = _sample_rgb_pixel(movie, t, 320, 180, x, y)
                    self.assertGreater(rgb[channel], 140, (t, x, y, rgb))
                    self.assertLess(max(value for i, value in enumerate(rgb) if i != channel), 110)
            finally:
                worker.shutdown_sync()

    async def test_autonomous_fractional_and_variable_rate_sources_meet_frame_and_audio_end_gate(self):
        with TemporaryDirectory(dir=TEMP_BASE, prefix="cx01-vfr-grid-") as directory:
            root = Path(directory)
            first, second = root / "one.mp4", root / "two.mp4"
            _run_ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=24000/1001:d=6.2",
                        "-vf", "select='not(eq(mod(n,5),1))'", "-fps_mode", "vfr", "-c:v", "libx264", str(first))
            _run_ffmpeg("-f", "lavfi", "-i", "smptehdbars=s=320x180:r=24:d=5.8",
                        "-vf", "drawbox=x=30:y=20:w=32:h=25:c=purple:t=fill",
                        "-c:v", "libx264", str(second))
            worker = LeafRayWorker(data_root=root / "data")
            worker.repo.create_project(
                project_id="demo", name="VFR grid", workspace_root=worker.data_root / "projects" / "demo",
            )
            assets = [(await worker.media.import_file("demo", x))["asset_id"] for x in (first, second)]
            with patch("leafray_worker.production.POLICY_VERSION", "local-director-4"):
                job = submit_production(worker, "demo", ProductionRequest.model_validate({
                    "asset_ids": assets, "prefer_qsv": False,
                    "intent": {"render_quality_preset": "preview", "target_duration_seconds": 9},
                }), "vfr")
            worker.startup()
            try:
                await worker.drain_until_idle(timeout_seconds=90)
                done = worker.scheduler.get_job(job["job_id"])
                self.assertEqual(done["status"], "succeeded", done)
                result = done["result"]
                self.assertEqual(result["acceptance"]["intelligence"], "degraded_local")
                self.assertEqual(len(result["production_plan"]["storyboard"]), 2)
                video, audio = result["streams"]
                self.assertEqual(result["total_duration_ms"], 9000)
                self.assertEqual(int(video["nb_read_frames"]), 270)
                changes = result["content_inspection"]["visual_changes"]
                self.assertTrue(any(abs(change["time_seconds"] - 4.5) <= 1 / 30 for change in changes), changes)
                self.assertLessEqual(abs(float(video["duration"]) - float(audio["duration"])), 1 / 30)
            finally:
                worker.shutdown_sync()
