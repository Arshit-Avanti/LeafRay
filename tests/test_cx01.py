"""CX-01 acceptance for the real desktop, job graph, and provider boundary."""

from array import array
import asyncio
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpx
from PySide6.QtCore import QCoreApplication, QEvent, QSettings

from leafray_desktop.main_window import MainWindow
from leafray_worker.color_look import RESTAURANT_LOOK
from leafray_worker.creative_advice import CreativeSignals, FreeTierGrant, GeminiFreeAdvice, validate_manual_advice
from leafray_worker.errors import WorkerError, WorkerFailure
from leafray_worker.media_store import inspect_export_content
from leafray_worker.production import (
    PRODUCTION_TASK, ProductionRequest, compare_preview_finishing, finishing_timeline_id,
    production_status, production_timeline_id, submit_production,
)
from leafray_worker.worker import LeafRayWorker
from test_assignment01 import FFMPEG, _run_ffmpeg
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
                with patch("leafray_worker.production.POLICY_VERSION", "local-director-1"):
                    legacy = submit_production(reopened, "demo", req, "test-version-replay")
                latest = submit_production(reopened, "demo", req, "test-version-replay")
                self.assertEqual(legacy["job_id"], latest["job_id"])
                self.assertTrue(reopened.db.integrity_check())
            finally:
                reopened.shutdown_sync()


class EditorialRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_audio_leads_tails_and_rhythm_render_in_the_production_worker(self):
        with TemporaryDirectory(dir=TEMP_BASE, prefix="cx01-editorial-") as folder:
            root = Path(folder)
            lead, speaker, tail, bed = (root / name for name in ("lead.mp4", "speaker.mp4", "tail.mp4", "bed.wav"))
            for path, source in ((lead, "smptebars"), (tail, "smptehdbars")):
                _run_ffmpeg("-f", "lavfi", "-i", f"{source}=s=320x180:r=30", "-t", "7",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path))
            _run_ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=30",
                        "-f", "lavfi", "-i", "sine=f=450:r=48000",
                        "-t", "10", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(speaker))
            _run_ffmpeg("-f", "lavfi", "-i",
                        r"aevalsrc=if(lt(mod(t+0.07\,0.42)\,0.09)\,0.4*sin(2*PI*660*t)\,0):s=48000",
                        "-t", "12", "-c:a", "pcm_s16le", str(bed))

            worker = LeafRayWorker(data_root=root / "data")
            project = worker.data_root / "projects" / "demo"
            worker.repo.create_project(project_id="demo", name="Sound and picture", workspace_root=project)
            first, voice, last, beats = [
                (await worker.media.import_file("demo", path))["asset_id"] for path in (lead, speaker, tail, bed)
            ]
            with patch("leafray_worker.production.POLICY_VERSION", "local-director-4"):
                bridge_job, beat_job = (
                    submit_production(worker, "demo", ProductionRequest.model_validate({
                        "asset_ids": assets, "prefer_qsv": False,
                        "intent": {"template_id": template, "render_quality_preset": "preview"},
                    }), template)
                    for assets, template in (([first, voice, last], "cinematic"), ([first, last, beats], "ai-auto-director"))
                )
            self.assertEqual(len(beat_job["depends_on"]), 3)
            worker.startup()
            try:
                await worker.drain_until_idle(timeout_seconds=150)
                jobs = [worker.scheduler.get_job(job["job_id"]) for job in (bridge_job, beat_job)]
                for job in jobs:
                    self.assertEqual(job["status"], "succeeded", job)
                    self.assertIn("av_sync", job["result"]["validation"])
                bridged, rhythmic = [job["result"] for job in jobs]
                storyboard = bridged["production_plan"]["storyboard"]
                self.assertEqual([shot["audio_bridge_in"]["kind"] for shot in storyboard[1:]], ["j_cut", "l_cut"])
                spec = worker.timelines.get_timeline("demo", bridged["timeline_id"], 1)["spec"]
                video = spec["video_tracks"][0]["clips"]
                split = spec["audio_tracks"][1]["clips"]
                self.assertTrue(video[1]["muted"])
                self.assertEqual(len(split), 1)
                picture_start = video[1]["start_ms"]
                picture_end = picture_start + video[1]["out_ms"] - video[1]["in_ms"]
                self.assertLess(split[0]["start_ms"], picture_start)
                self.assertGreater(split[0]["start_ms"] + split[0]["out_ms"] - split[0]["in_ms"], picture_end)
                movie = Path(worker.media.resolve_artifact_path("demo", bridged["artifact_id"])["path"])
                for time_ms, audible in ((picture_start - 125, True), (picture_end + 125, True),
                                         (picture_start - 400, False), (picture_end + 400, False)):
                    pcm = subprocess.check_output([
                        FFMPEG, "-v", "error", "-ss", f"{time_ms / 1000:.3f}", "-i", str(movie),
                        "-t", "0.04", "-vn", "-ac", "1", "-f", "s16le", "pipe:1",
                    ])
                    samples = array("h", pcm)
                    self.assertTrue(samples)
                    self.assertEqual(max(map(abs, samples)) > 300, audible, time_ms)
                rhythmic_plan = rhythmic["production_plan"]
                self.assertIsNotNone(rhythmic_plan["audio_bed_analysis_id"])
                onset = rhythmic_plan["storyboard"][0]["beat_out_us"]
                beat_spec = worker.timelines.get_timeline("demo", rhythmic["timeline_id"], 1)["spec"]
                actual_cut_ms = beat_spec["video_tracks"][0]["clips"][1]["start_ms"]
                self.assertAlmostEqual(actual_cut_ms, onset / 1000, delta=17)
            finally:
                worker.shutdown_sync()


class PreviewRefinementTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_finishing_comparison_selects_only_a_measurably_better_preview(self):
        plan = {
            "timeline_id": "tl-original", "name": "Fixture",
            "spec": {"output": {"color_look": RESTAURANT_LOOK}, "metadata": {"production_plan": {"storyboard": []}}},
        }
        alternative = {"timeline_id": "tl-alternative", "spec_sha256": "alternative-spec"}
        timelines = Mock()
        timelines.get_timeline.side_effect = WorkerError(WorkerFailure.NOT_FOUND)
        def create_timeline(**kwargs):
            alternative["timeline_id"] = kwargs["timeline_id"]
            return alternative

        timelines.create_timeline.side_effect = create_timeline
        renderer = AsyncMock()
        ctx = Mock(job_id="job-fixture", project_id="demo")
        ctx.media_store.render_timeline = renderer

        def preview(digest, spans, *, clipped=False):
            return {"sha256": digest, "content_inspection": {
                "black_intervals_seconds": spans, "intervals_capped": False, "possible_clipping": clipped,
            }}

        baseline = preview("original", [[0.3, 0.9]])
        cases = (
            (preview("equal", [[0.2, 0.8]]), plan),
            (preview("clipped", [], clipped=True), plan),
            (preview("improved", []), alternative),
            (WorkerError(WorkerFailure.TASK_FAILED), plan),
        )
        for result, expected in cases:
            with self.subTest(result=result):
                renderer.reset_mock()
                renderer.side_effect = [result]
                timeline, selected, receipt = await compare_preview_finishing(
                    ctx, timelines, plan, baseline, "local-director-3",
                )
                self.assertIs(timeline, expected)
                self.assertIs(selected, baseline if expected is plan else result)
                self.assertEqual(receipt["selected_timeline_id"], expected["timeline_id"])
                renderer.assert_awaited_once()
                self.assertFalse(renderer.call_args.kwargs["publish"])
                self.assertEqual(renderer.call_args.kwargs["revision"], 1)

        renderer.side_effect = [preview("better-metric", [])]
        timeline, selected, receipt = await compare_preview_finishing(
            ctx, timelines, plan, baseline, "local-director-4",
        )
        self.assertIs(timeline, plan)
        self.assertIs(selected, baseline)
        self.assertEqual(receipt["decision"], "preserve_valid_original_creative_evidence_incomplete")

    async def test_preferred_preview_revision_survives_worker_publication(self):
        with TemporaryDirectory(dir=TEMP_BASE, prefix="cx01-selected-preview-") as folder:
            root = Path(folder)
            source = _make_clip(root / "source.mp4")
            worker = LeafRayWorker(data_root=root / "data")
            project = worker.data_root / "projects" / "demo"
            worker.repo.create_project(project_id="demo", name="Finishing comparison", workspace_root=project)
            asset = await worker.media.import_file("demo", source)
            request = ProductionRequest.model_validate({
                "asset_ids": [asset["asset_id"]], "prefer_qsv": False,
                "intent": {"template_id": "commercial-ads", "target_duration_seconds": 3, "brand_name": "Fixture Brand"},
            })
            with patch("leafray_worker.production.POLICY_VERSION", "local-director-3"):
                job = submit_production(worker, "demo", request, "compare-finishing")
            count = 0

            async def inject_baseline_observation(source, *, cancel=None):
                nonlocal count
                inspection = await inspect_export_content(source, cancel=cancel)
                count += 1
                if count == 1:
                    inspection["black_intervals_seconds"] = [[0.0, 0.6]]
                return inspection

            worker.startup()
            try:
                with patch("leafray_worker.media_store.inspect_export_content", side_effect=inject_baseline_observation):
                    await worker.drain_until_idle(timeout_seconds=90)
                completed = worker.scheduler.get_job(job["job_id"])
                self.assertEqual(completed["status"], "succeeded", completed)
                self.assertEqual(count, 3)
                result = completed["result"]
                self.assertEqual(result["timeline_id"], finishing_timeline_id(job["job_id"]))
                comparison = result["refinement_comparison"]
                self.assertEqual(comparison["selected_timeline_id"], result["timeline_id"])
                self.assertNotEqual(comparison["alternative_preview_sha256"], comparison["original_preview_sha256"])
                original = worker.timelines.get_timeline("demo", comparison["original_timeline_id"], 1)
                self.assertEqual(original["spec"]["intro_accent"], "2DD4BF")
                self.assertIsNone(result["applied_finishing"]["intro_accent"])
                self.assertTrue(Path(worker.media.resolve_artifact_path("demo", result["artifact_id"])["path"]).is_file())
            finally:
                worker.shutdown_sync()

    async def test_one_technical_preview_retry_retains_original_edit(self):
        with TemporaryDirectory(dir=TEMP_BASE, prefix="cx01-refine-") as temp:
            root = Path(temp)
            worker = LeafRayWorker(data_root=root / "data")
            worker.repo.create_project(
                project_id="demo", name="Refinement", workspace_root=worker.data_root / "projects" / "demo",
            )
            asset = await worker.media.import_file("demo", _make_clip(root / "fixture.mp4"))
            req = ProductionRequest.model_validate({
                "asset_ids": [asset["asset_id"]], "prefer_qsv": False,
                "intent": {"template_id": "commercial-ads", "target_duration_seconds": 3, "brand_name": "Fixture Brand"},
            })
            with patch("leafray_worker.production.POLICY_VERSION", "local-director-4"):
                job = submit_production(worker, "demo", req, "test-preview-refinement")
            encode = worker.media.encode_timeline
            fault_injected = False

            async def fail_first_preview(input_files, plan, dest, cancel, **options):
                nonlocal fault_injected
                if plan.mode == "preview" and not fault_injected:
                    fault_injected = True
                    raise WorkerError(WorkerFailure.TASK_FAILED)
                await encode(input_files, plan, dest, cancel, **options)

            worker.startup()
            try:
                with patch.object(worker.media, "encode_timeline", side_effect=fail_first_preview):
                    await worker.drain_until_idle(timeout_seconds=75)
                state = production_status(worker, "demo", job["job_id"])["job"]
                self.assertTrue(fault_injected)
                self.assertEqual(state["status"], "succeeded", state)
                result = state["result"]
                self.assertEqual(result["preview_refinement"]["strategy"], "hard_cuts_without_intro_accent")
                self.assertIsNone(result["applied_finishing"]["intro_accent"])
                self.assertEqual(result["timeline_id"], production_timeline_id(job["job_id"], simplified=True))
                original = worker.timelines.get_timeline("demo", production_timeline_id(job["job_id"]), 1)
                self.assertEqual(original["spec"]["intro_accent"], "2DD4BF")
                self.assertTrue(result["content_inspection"]["strict_decode"])
            finally:
                worker.shutdown_sync()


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
            with patch.dict(os.environ, {"LEAFRAY_TEST_OFFLINE_AI": "1"}):
                win = MainWindow(data_root=root / "data")
                try:
                    self.assertTrue(win._bridge.is_connected)
                    studio = win._studio_view
                    for aspect, template, geometry in (
                        ("9:16", "commercial-ads", (1080, 1920)),
                        ("16:9", "podcast", (1920, 1080)),
                    ):
                        win._coordinator.reset_to_idle()
                        win._enter_studio(aspect, "edit")
                        if not win._assets:
                            studio.import_files_requested.emit([str(path) for path in fixtures])
                            wait_for(lambda: len(win._assets) == 2, app)
                        pid = win._active_project_id
                        studio.select_template(template)
                        if aspect == "9:16":
                            brand = {"brand_id": "fixture-brand", "name": "Fixture Brand", "accent_hex": "#2463EB"}
                            studio.set_brands([brand])
                            studio.apply_brand_profile(brand)
                        studio._prompt_edit.setPlainText("Fast pacing, no transitions.")
                        studio._create_btn.click()

                        def terminal_state():
                            run = win._coordinator.snapshot()
                            return run if run["status"] in ("succeeded", "failed", "cancelled") else None

                        run = wait_for(terminal_state, app, seconds=160)
                        self.assertEqual(run["status"], "succeeded", run)
                        latest = win._bridge.call_sync("production_latest", {"project_id": pid})
                        self.assertEqual(latest["job"]["task_type"], PRODUCTION_TASK)
                        self.assertEqual(latest["job"]["job_id"], run["active_job_id"])
                        result = latest["job"]["result"]
                        self.assertEqual((result["width"], result["height"]), geometry)
                        self.assertEqual(result["timeline_revision"], 1)
                        self.assertEqual(run["decisions"], ["Local editing mode", "Creative review pending"])
                        self.assertEqual(result["acceptance"]["creative"], "pending")
                        self.assertTrue(result["content_inspection"]["strict_decode"])
                        self.assertTrue(result["preview_validation"]["content_inspection"]["strict_decode"])
                        self.assertIsNotNone(result["content_inspection"]["integrated_loudness_lufs"])
                        self.assertEqual(result["audio_mastering"]["strategy"], "pyloudnorm_r128_librosa_beats")
                        self.assertEqual(result["production_plan"]["instruction_source"], "brief")
                        self.assertEqual(result["production_plan"]["policy_version"], "ai-autonomous-5")
                        self.assertIn("exact_video_frame_grid", result["validation"])
                        self.assertEqual(len(result["production_plan"]["storyboard"]), 2)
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

    def test_legacy_local_director_4_policy_finishing_contract(self):
        async def _check():
            with TemporaryDirectory(dir=TEMP_BASE, prefix="cx01-ld4-") as temp:
                root = Path(temp)
                worker = LeafRayWorker(data_root=root / "data")
                worker.repo.create_project(
                    project_id="ld4", name="LD4", workspace_root=worker.data_root / "projects" / "ld4",
                )
                asset = (await worker.media.import_file("ld4", _make_clip(root / "clip.mp4")))["asset_id"]
                req = ProductionRequest.model_validate({
                    "asset_ids": [asset], "prefer_qsv": False,
                    "intent": {
                        "aspect_ratio": "9:16", "template_id": "commercial-ads",
                        "target_duration_seconds": 3, "brand_name": "Fixture Brand", "brand_accent_hex": "#2463EB",
                    },
                })
                with patch("leafray_worker.production.POLICY_VERSION", "local-director-4"):
                    job = submit_production(worker, "ld4", req, "ld4-check")
                worker.startup()
                try:
                    await worker.drain_until_idle(timeout_seconds=75)
                finally:
                    worker.shutdown_sync()
                res = worker.scheduler.get_job(job["job_id"])["result"]
                self.assertEqual(res["production_plan"]["policy_version"], "local-director-4")
                self.assertEqual(res["applied_finishing"]["intro_accent"], "2463EB")
                self.assertEqual(res["audio_mastering"]["strategy"], "preview_measured_bounded_gain")

        asyncio.run(_check())


class ProviderBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_zero_cost_scope_bounded_request_and_rate_limit(self):
        sent = []
        async def handler(request):
            sent.append(request)
            if len(sent) == 2:
                return httpx.Response(429)
            return httpx.Response(200, json={
                "candidates": [{"finishReason": "STOP", "content": {
                    "parts": [
                        {"thought": True, "text": "internal reasoning"},
                        {"text": '{"pacing":"brisk",'},
                        {"text": '"transitions":"cuts_only"}'},
                    ]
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
        self.assertEqual(sent[0].url.path, "/v1beta/models/gemini-3.8-flash:generateContent")
        body = json.loads(sent[0].content)
        self.assertNotIn("tools", body)
        self.assertEqual(body["generationConfig"]["thinkingConfig"], {"thinkingLevel": "low"})

        async def rejected_request(request):
            return httpx.Response(400, json={"error": {"message": "untrusted provider payload"}})

        rejected = GeminiFreeAdvice(grant, transport=httpx.MockTransport(rejected_request))
        with patch("leafray_worker.creative_advice.read_windows_key", return_value="synthetic-key"):
            with self.assertRaises(WorkerError) as context:
                await rejected.advise(signals)
        self.assertEqual(context.exception.failure, WorkerFailure.INVALID_INPUT)
        self.assertEqual(rejected.diagnostic, "http_400")
        with self.assertRaises(WorkerError):
            validate_manual_advice('{"pacing":"brisk","command":"do anything"}')

