"""Assignment 07-C controller policies and real synthetic production verification."""

import asyncio
import json
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from leafray_stack.autonomous.external_editor import CAPCUT_AUTOMATION_BLOCK, ExternalEditProgram
from leafray_worker.application_controller import ApplicationController, ApplicationEditRequest, UnsupportedEdit
from leafray_worker.application_planning import (
    ApplicationCreativeBrief, PlannerUnavailable, plan_application_edit,
)
from leafray_worker.control_runtime import local_runtime
from leafray_worker.decoder import BIN
from leafray_worker.errors import WorkerError
from leafray_worker.worker import LeafRayWorker


class ApplicationControlTest(unittest.TestCase):
    def test_controller_cannot_start_an_unapproved_process_or_use_network(self):
        with local_runtime() as audit:
            with self.assertRaises(PermissionError):
                subprocess.run([sys.executable, "-c", "raise SystemExit(4)"], check=False)
            with self.assertRaises(PermissionError):
                socket.getaddrinfo("localhost", 443)
        self.assertEqual(audit.snapshot(), {
            "policy": "local_application_control_v1", "processes": [], "endpoints": [], "denied": 2,
        })

    def test_capcut_gate_returns_before_touching_projects(self):
        report = ApplicationController().submit(
            None, "unused", "unused", ApplicationEditRequest(engine="capcut", program=ExternalEditProgram()),
        )
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["route"]["blocked_reason"], CAPCUT_AUTOMATION_BLOCK)
        self.assertEqual(report["jobs"], [])

    def test_incompatible_external_program_does_not_mutate_projects(self):
        request = ApplicationEditRequest.model_validate({
            "engine": "capcut", "allow_native_fallback": True,
            "program": {"schema_version": "leafray-external-edit-v1", "text_overlays": [{"text": "Test", "start_ms": 0}]},
        })
        with self.assertRaisesRegex(UnsupportedEdit, "typography"):
            ApplicationController().submit(None, "unused", "fixture-0001", request)

    def test_planner_refuses_unapproved_brief_disabled_credentials_and_nonzero_price(self):
        brief = ApplicationCreativeBrief.model_validate({
            "direction": "Trim the synthetic bars.", "target_ms": 1000,
            "assets": [{"asset_id": "asset-" + "0" * 32, "description": "Color bars", "duration_ms": 2000}],
        })
        with self.assertRaisesRegex(PlannerUnavailable, "approved"):
            plan_application_edit("LeafRay/OpenRouter", brief, approved_fixture=False)
        with self.assertRaisesRegex(PlannerUnavailable, "disabled"):
            plan_application_edit("LeafRay/GeminiFree", brief, approved_fixture=True)
        with patch("leafray_worker.application_planning.read_gemini_credential", return_value="fixture"), patch(
            "leafray_worker.application_planning._json_response",
            side_effect=[
                {"data": {"is_free_tier": True}},
                {"data": {"id": "meta/muse-ember-1.1:free", "pricing": {"prompt": "0", "completion": "0.001"}}},
            ],
        ) as exchange:
            with self.assertRaisesRegex(PlannerUnavailable, "zero_price"):
                plan_application_edit("LeafRay/OpenRouter", brief, approved_fixture=True)
        self.assertEqual(exchange.call_count, 2)

    def test_local_controller_imports_saves_previews_exports_and_replays(self):
        with TemporaryDirectory(prefix="a07c-unittest-", dir=Path(r"D:\LeafRayData\temp")) as td:
            root = Path(td)
            fixture = root / "synthetic.mp4"
            subprocess.run(
                [str(BIN / "ffmpeg.exe"), "-v", "error", "-n",
                 "-f", "lavfi", "-i", "testsrc2=size=480x270:rate=30",
                 "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                 "-t", "4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(fixture)],
                check=True, timeout=30,
            )
            worker = LeafRayWorker(data_root=root)
            project_id = "a07c-fixture"
            workspace = root / "projects" / project_id
            worker.repo.create_project(project_id=project_id, name="Synthetic cut", workspace_root=workspace)
            asset = asyncio.run(worker.media.import_file(project_id, fixture))["asset_id"]
            request = ApplicationEditRequest.model_validate({
                "engine": "capcut", "allow_native_fallback": True,
                "program": {
                    "schema_version": "leafray-external-edit-v1",
                    "canvas_width": 480, "canvas_height": 270,
                    "video_clips": [
                        {"asset_id": asset, "source_in_ms": 500, "source_out_ms": 1500},
                        {"asset_id": asset, "source_in_ms": 2000, "source_out_ms": 3250, "speed": 1.25,
                         "keyframes": [{"property": "alpha", "time_ms": 0, "value": 0.6},
                                       {"property": "alpha", "time_ms": 200, "value": 1.0}]},
                    ],
                },
            })
            unrelated = worker.scheduler.submit_job(
                project_id=project_id, task_type="noop_echo", payload={"message": "unrelated"},
            )
            controller = ApplicationController()
            report = controller.submit(worker, project_id, "fixture-0001", request)
            jobs = asyncio.run(controller.run_jobs(worker, report["jobs"], timeout_s=45))
            self.assertEqual(report["route"]["scheduled_engine"], "leafray-v2-ffmpeg")
            self.assertEqual(len(jobs), 2)
            for job, mode in zip(jobs, ("preview", "final"), strict=True):
                self.assertEqual(job["status"], "succeeded", json.dumps(job))
                result = job["result"]
                self.assertEqual(result["mode"], mode)
                self.assertEqual(result["engine"], "leafray-v2-ffmpeg")
                self.assertEqual(int(result["streams"][0]["nb_read_frames"]), 60)
                self.assertIn("av_sync", result["validation"])
                self.assertEqual(set(result["application_control_runtime"]["processes"]), {"ffmpeg", "ffprobe"})
                self.assertEqual(result["application_control_runtime"]["endpoints"], [])
                self.assertTrue((workspace / "outputs" / (job["job_id"] + ".mp4")).is_file())
            replay = controller.submit(worker, project_id, "fixture-0001", request)
            self.assertEqual([j["job_id"] for j in replay["jobs"]], [j["job_id"] for j in jobs])
            self.assertEqual(worker.scheduler.get_job(unrelated["job_id"])["status"], "queued")
            with self.assertRaises(WorkerError):
                controller.submit(worker, project_id, "fixture-0001", request.model_copy(update={"final_export": False}))
