"""CX-01 acceptance for the real desktop, job graph, and provider boundary."""

import asyncio
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import time
import unittest
from unittest.mock import patch

import httpx
from PySide6.QtCore import QCoreApplication, QEvent, QSettings

from leafray_desktop.main_window import MainWindow
from leafray_worker.creative_advice import CreativeSignals, FreeTierGrant, GeminiFreeAdvice, validate_manual_advice
from leafray_worker.errors import WorkerError, WorkerFailure
from leafray_worker.production import (
    PRODUCTION_TASK, ProductionRequest, production_status, submit_production,
)
from leafray_worker.worker import LeafRayWorker
from test_assignment04 import TEMP_BASE, _get_qapp, _make_clip
from tempfile import TemporaryDirectory


def wait_for(predicate, app, seconds=75):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        value = predicate()
        if value:
            return value
        time.sleep(0.04)
    raise AssertionError("Desktop production did not reach its expected state")


class ProductionGraphTests(unittest.TestCase):
    def test_atomic_submission_replay_restart_cancellation_and_project_scope(self):
        with TemporaryDirectory(dir=TEMP_BASE, prefix="cx01-graph-") as temp:
            root = Path(temp)
            worker = LeafRayWorker(data_root=root / "data")
            for project in ("demo", "other"):
                worker.repo.create_project(
                    project_id=project, name=project, workspace_root=worker.data_root / "projects" / project,
                )
            clip = _make_clip(root / "fixture.mp4")
            asset = asyncio.run(worker.media.import_file("demo", clip))
            req = ProductionRequest.model_validate({"asset_ids": [asset["asset_id"]], "intent": {}})
            with self.assertRaises(WorkerError) as context:
                submit_production(worker, "other", req, "test-replay")
            self.assertEqual(context.exception.failure, WorkerFailure.NOT_FOUND)
            self.assertEqual(worker.scheduler.list_jobs("other"), [])

            job = submit_production(worker, "demo", req, "test-replay")
            replay = submit_production(worker, "demo", req, "test-replay")
            self.assertEqual(replay["job_id"], job["job_id"])
            changed = req.model_copy(update={"prefer_qsv": False})
            with self.assertRaises(WorkerError) as context:
                submit_production(worker, "demo", changed, "test-replay")
            self.assertEqual(context.exception.failure, WorkerFailure.IDEMPOTENCY_CONFLICT)
            self.assertEqual(len(worker.scheduler.list_jobs("demo")), 2)

            worker.startup()
            prerequisite = worker.scheduler.claim_next_ready_job({})
            self.assertEqual(prerequisite["job_id"], job["depends_on"][0])
            worker.shutdown_sync()
            reopened = LeafRayWorker(data_root=worker.data_root)
            try:
                self.assertIn(prerequisite["job_id"], reopened.startup())
                self.assertEqual(reopened.scheduler.get_job(prerequisite["job_id"])["status"], "queued")
                with self.assertRaises(WorkerError):
                    reopened.cancel_job(job["job_id"], project_id="other")
                cancelled = reopened.cancel_job(job["job_id"], project_id="demo")
                self.assertEqual(cancelled["status"], "cancelled")
                state = production_status(reopened, "demo", job["job_id"])
                self.assertEqual(state["analysis"][0]["status"], "cancelled")

                another = submit_production(reopened, "demo", req, "test-failure")
                reopened.cancel_job(another["depends_on"][0], project_id="demo")
                self.assertIsNone(reopened.scheduler.claim_next_ready_job({}))
                failed = production_status(reopened, "demo", another["job_id"])["job"]
                self.assertEqual((failed["status"], failed["error_code"]), ("failed", "DEPENDENCY_FAILED"))
                self.assertIsNone(failed["result"])
                self.assertTrue(reopened.db.integrity_check())
            finally:
                reopened.shutdown_sync()


class DesktopProductionTests(unittest.TestCase):
    def test_create_video_in_both_studios_with_live_worker_and_local_export(self):
        app = _get_qapp()
        with TemporaryDirectory(dir=TEMP_BASE, prefix="cx01-studios-") as temp, patch(
            "leafray_desktop.main_window.QSettings",
            side_effect=lambda *args: QSettings(str(Path(temp) / "desktop.ini"), QSettings.Format.IniFormat),
        ):
            root = Path(temp)
            fixtures = (
                _make_clip(root / "one.mp4", freq=440),
                _make_clip(root / "two.mp4", source="smptebars", freq=660),
            )
            win = MainWindow(data_root=root / "data")
            try:
                self.assertTrue(win._bridge.is_connected)
                for aspect, template, geometry, studio in (
                    ("9:16", "commercial-ads", (1080, 1920), win._vertical_view),
                    ("16:9", "podcast", (1920, 1080), win._landscape_view),
                ):
                    win._enter_studio(aspect, "edit")
                    if not win._assets:
                        studio.import_files_requested.emit([str(path) for path in fixtures])
                        wait_for(lambda: len(win._assets) == 2, app)
                    pid = win._active_project_id
                    existing = {job["job_id"] for job in win._jobs}
                    studio.select_template(template)
                    studio._prompt_edit.setPlainText("Fast pacing, no transitions.")
                    studio._prep_btn.click()
                    job = wait_for(lambda: next((
                        j for j in win._jobs
                        if j["project_id"] == pid and j["task_type"] == PRODUCTION_TASK
                        and j["job_id"] not in existing and j["status"] in ("succeeded", "failed", "interrupted")
                    ), None), app)
                    self.assertEqual(job["status"], "succeeded", job)
                    result = job["result"]
                    self.assertEqual((result["width"], result["height"]), geometry)
                    self.assertEqual(result["timeline_revision"], 1)
                    self.assertTrue(result["content_inspection"]["strict_decode"])
                    self.assertTrue(result["preview_validation"]["content_inspection"]["strict_decode"])
                    self.assertEqual(result["production_plan"]["instruction_source"], "brief")
                    self.assertEqual(len(result["production_plan"]["storyboard"]), 2)
                    self.assertTrue(all(s["transition_ms"] == 0 for s in result["production_plan"]["storyboard"]))
                    if aspect == "9:16":
                        self.assertEqual(result["applied_finishing"]["intro_accent"], "2DD4BF")
                    copied = root / f"export-{aspect.replace(':', '-')}.mp4"
                    params = {"project_id": pid, "artifact_id": result["artifact_id"], "dest_path": str(copied)}
                    receipt = win._bridge.call_sync("artifact_export_copy", params)
                    self.assertEqual(receipt["sha256"], result["sha256"])
                    self.assertTrue(copied.is_file())
                    with self.assertRaises(WorkerError):
                        win._bridge.call_sync("artifact_export_copy", params)
            finally:
                win.close()
                win.deleteLater()
                QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
                app.processEvents()


class ProviderBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_zero_cost_scope_bounded_request_and_rate_limit(self):
        sent = []
        async def handler(request):
            sent.append(request)
            if len(sent) == 2:
                return httpx.Response(429)
            return httpx.Response(200, json={
                "candidates": [{"finishReason": "STOP", "content": {
                    "parts": [{"text": '{"pacing":"brisk","transitions":"cuts_only"}'}]
                }}],
                "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 12},
            })

        signals = CreativeSignals(aspect_ratio="9:16", format="montage", clip_count=2,
                                  target_seconds=8, has_source_audio=True)
        grant = FreeTierGrant(datetime.now(timezone.utc) + timedelta(minutes=1), 3, "approved_synthetic")
        provider = GeminiFreeAdvice(grant, transport=httpx.MockTransport(handler))
        with patch("leafray_worker.creative_advice.read_windows_key", return_value="synthetic-key"):
            receipt = await provider.advise(signals)
            self.assertEqual((receipt.advice.pacing, receipt.output_tokens), ("brisk", 12))
            with self.assertRaises(WorkerError) as context:
                await provider.advise(signals)
            self.assertEqual(context.exception.failure, WorkerFailure.RESOURCE_BLOCKED)
            with self.assertRaises(WorkerError) as context:
                await provider.advise(signals)
            self.assertEqual(context.exception.failure, WorkerFailure.DENIED)
        self.assertEqual(len(sent), 2)
        self.assertEqual(sent[0].url.host, "generativelanguage.googleapis.com")
        self.assertNotIn(b"synthetic-key", sent[0].content)
        self.assertNotIn("tools", json.loads(sent[0].content))
        with self.assertRaises(WorkerError):
            validate_manual_advice('{"pacing":"brisk","command":"do anything"}')

