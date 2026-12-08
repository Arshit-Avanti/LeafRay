"""Assignment 03 synthetic ground-truth and worker integration gates."""

import asyncio
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

import win32api
import win32process

from leafray_worker import analysis_store
from leafray_worker.composition import CompositionSpec
from leafray_worker.decoder import BIN, run_codec
from leafray_worker.errors import WorkerError, WorkerFailure
from leafray_worker.editing import CreativeBrief
from leafray_worker.footage import FootageAnalysis, ModelIdentity, SemanticObservation
from leafray_worker.footage_audio import AudioCollector
from leafray_worker.footage_visual import assemble, describe, HEIGHT, WIDTH
from leafray_worker.footage import TimeRange
from leafray_worker.ipc import WorkerPipeClient, WorkerPipeServer
from leafray_worker.local_files import locked_reader
from leafray_worker.media_store import _demux_input_flags
from leafray_worker.worker import LeafRayWorker

ROOT = Path("D:/LeafRayData/temp/assignment03")


def generate(*args):
    output = subprocess.run([str(BIN / "ffmpeg.exe"), "-v", "error", "-n", *args],
                            capture_output=True, timeout=45)
    if output.returncode:
        raise AssertionError(output.stderr.decode("utf-8", "replace"))


def _pattern(width, height, frame):
    if frame >= 130:
        color = (252, 252, 252)
    elif frame >= 110:
        color = (0, 0, 0)
    else:
        color = None
    if color:
        return bytes(color) * width * height
    pixels = bytearray()
    for y in range(height):
        for x in range(width):
            if frame < 30 or frame >= 80:
                stripe = ((x // 12) + (y // 12)) % 2
                rgb = (235, 48, 15) if stripe else (139, 20, 8)
            else:
                rgb = (16, 42, 206)
                if 12 + (frame - 30) % 20 * 3 <= x < 48 + (frame - 30) % 20 * 3 and 12 <= y < height // 2:
                    rgb = (231, 208, 11)
                if frame >= 60:
                    mix = (frame - 60) / 20
                    rgb = tuple(round(a * (1 - mix) + b * mix) for a, b in zip(rgb, (29, 158, 35)))
            pixels.extend(rgb)
    return pixels


def fixture(path, *, width=192, height=108, vfr=True):
    # PTS are on the 20 Hz source lattice with independently computed missing frame indices.
    audio = ("aevalsrc=if(lt(t\\,1)\\,0.4*sin(2*PI*350*t)\\,if(lt(t\\,2)\\,0\\,"
             "if(lt(t\\,4.5)\\,if(lt(mod(t\\,0.5)\\,0.1)\\,0.7*sin(2*PI*150*t)\\,0)\\,"
             "if(lt(t\\,5)\\,if(gt(sin(2*PI*140*t)\\,0)\\,1\\,-1)\\,0.1*sin(2*PI*260*t))))):"
             "s=48000:d=7.5")
    command = [
        str(BIN / "ffmpeg.exe"), "-v", "error", "-n", "-threads", "1", "-filter_threads", "1",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", "20", "-i", "pipe:0",
        "-f", "lavfi", "-i", audio, "-vf",
        "select='not(eq(mod(n,5),2))'" if vfr else "null",
        "-fps_mode", "passthrough", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-bf", "0",
        "-threads:v", "1", "-c:a", "pcm_s16le", str(path),
    ]
    output = subprocess.run(command, input=b"".join(_pattern(width, height, i) for i in range(150)),
                            capture_output=True, timeout=30)
    if output.returncode:
        raise AssertionError(output.stderr.decode("utf-8", "replace"))


class FailingVision:
    identity = ModelIdentity(name="synthetic-test-provider", version="1", artifact_sha256="0" * 64, license="test")

    async def observe(self, frame, span):
        raise RuntimeError("fixture provider unavailable")


class FixtureVision:
    identity = ModelIdentity(name="test-only-adapter", version="1", artifact_sha256="1" * 64, license="test")

    async def observe(self, frame, span):
        if frame.pts_us != 0 or len(frame.rgb) != WIDTH * HEIGHT * 3:
            raise ValueError("unexpected fixture frame")
        return [SemanticObservation(kind="niche_observation", label="Synthetic adapter marker", confidence=0.8,
                                    model=self.identity, **span.model_dump())]


class AnalysisTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        ROOT.mkdir(parents=True, exist_ok=True)
        cls.inputs = TemporaryDirectory(dir=ROOT)
        cls.addClassCleanup(cls.inputs.cleanup)
        cls.landscape = Path(cls.inputs.name) / "landscape.mkv"
        cls.portrait = Path(cls.inputs.name) / "portrait.mkv"
        fixture(cls.landscape)
        fixture(cls.portrait, width=96, height=160, vfr=False)

    async def asyncSetUp(self):
        self.storage = TemporaryDirectory(dir=ROOT)
        self.addCleanup(self.storage.cleanup)
        self.root = Path(self.storage.name)
        self.worker = LeafRayWorker(data_root=self.root)
        self.worker.startup()
        self.addCleanup(self.worker.shutdown_sync)
        for name in ("demo", "other"):
            self.worker.repo.create_project(project_id=name, name=name, workspace_root=self.root / "projects" / name)

    async def _submit(self, asset_id, **options):
        request = self.worker.scheduler.submit_job(
            project_id="demo", task_type="footage_analysis", payload={"asset_id": asset_id, **options},
            timeout_seconds=90, max_attempts=1,
        )
        await self.worker.drain_until_idle(timeout_seconds=95)
        return self.worker.scheduler.get_job(request["job_id"])

    def _report(self, job):
        self.assertEqual(job["status"], "succeeded", job)
        return self.worker.footage.get("demo", job["result"]["analysis_id"])

    async def test_vfr_transitions_duplicates_audio_cache_and_scopes(self):
        asset = await self.worker.media.import_file("demo", self.landscape)
        asset_id = asset["asset_id"]
        t0 = time.perf_counter()
        job = await self._submit(asset_id, sampling="detailed")
        report = self._report(job)
        wall = time.perf_counter() - t0
        self.assertEqual(report.source_sha256, asset["sha256"])
        self.assertIn("vision_model_unavailable", report.limitations)
        self.assertFalse(report.semantics)
        self.assertEqual(report, FootageAnalysis.model_validate_json(report.model_dump_json()))
        v = report.visual
        self.assertEqual((192, 108), (v.source_width, v.source_height))
        original = io.BytesIO()
        with locked_reader(self.landscape) as source:
            await run_codec("ffprobe", [
                "-v", "error", *_demux_input_flags("matroska"), "-select_streams", "v:0",
                "-show_entries", "frame=best_effort_timestamp_time", "-of", "json",
            ], source, original, limit=64 * 1024)
        source_pts = {round(float(frame["best_effort_timestamp_time"]) * 1e6)
                      for frame in json.loads(original.getvalue())["frames"]}
        self.assertGreater(len({b - a for a, b in zip(sorted(source_pts), sorted(source_pts)[1:])}), 1)
        pts_error = max(min(abs(pts - source) for source in source_pts) for pts in v.sample_pts_us)
        self.assertLessEqual(pts_error, 1)
        print("A03 transitions", [(e.kind, e.boundary_us, e.start_us, e.end_us) for e in v.transitions])
        print("A03 shots", [(s.start_us, s.end_us, round(s.motion.normalized_pixel_change, 3),
                            round(s.quality.sharpness_laplacian, 1)) for s in v.shots])
        hard = [e.boundary_us for e in v.transitions if e.kind == "hard_cut"]
        expected_hard = [1_500_000, 4_000_000, 5_500_000, 6_500_000]
        self.assertEqual(len(hard), len(expected_hard))
        self.assertLessEqual(max(abs(a - b) for a, b in zip(hard, expected_hard)), 50_000)
        gradual = [e for e in v.transitions if e.kind == "gradual"]
        self.assertEqual(len(gradual), 1)
        self.assertLessEqual(abs(gradual[0].boundary_us - 3_500_000), 200_000)
        self.assertGreater(len(v.scenes), 1)
        self.assertTrue(any(x.kind == "near_duplicate" and x.earlier_shot == 0 for x in v.similarities))
        self.assertIn("static", [s.motion.classification for s in v.shots])
        self.assertIn("dynamic", [s.motion.classification for s in v.shots])
        self.assertTrue(any(s.representative.saliency for s in v.shots))
        self.assertTrue(any(f.kind == "possible_freeze" for f in v.findings))
        self.assertTrue(any(f.kind == "black" and f.start_us >= 5_400_000 for f in v.findings))
        self.assertTrue(any(f.kind == "bright_tone" for f in v.findings))
        audio = report.audio
        self.assertTrue(audio.stream_present and audio.rms_dbfs < 0)
        self.assertTrue(any(r.kind == "silence" and r.start_us <= 1_080_000 and r.end_us >= 1_930_000 for r in audio.regions))
        self.assertTrue(any(r.kind == "near_full_scale" for r in audio.regions))
        self.assertEqual(len(audio.shot_alignment), len(v.shots))
        self.assertAlmostEqual(audio.estimated_bpm, 120, delta=7)
        t0 = time.perf_counter()
        cache = await self._submit(asset_id, sampling="detailed")
        self.assertTrue(cache["result"]["cache_hit"])
        self.assertEqual(cache["result"]["analysis_id"], report.analysis_id)
        cached_wall = time.perf_counter() - t0
        print("A03 landscape", report.provenance.model_dump(), "wall", round(wall, 3),
              "cached_wall", round(cached_wall, 3), "VFR max PTS error us", pts_error,
              "audio", audio.rms_dbfs, audio.peak_dbfs, audio.estimated_bpm,
              "python_peak_working_set", win32process.GetProcessMemoryInfo(win32api.GetCurrentProcess())["PeakWorkingSetSize"])
        grant = self.worker.permissions.issue_grant(project_id="demo", client_id="planner",
                                                    scopes=["project:read"], ttl_seconds=60)
        auth = {key: grant[key] for key in ("grant_id", "token")}
        self.assertEqual(self.worker.client_footage_get(project_id="demo", analysis_id=report.analysis_id, **auth), report)
        rows = self.worker.client_footage_list(project_id="demo", asset_id=asset_id, **auth)
        self.assertEqual(len(rows), 1)
        self.assertNotIn("path", report.model_dump_json())
        with self.assertRaises(WorkerError):
            self.worker.client_footage_get(project_id="other", analysis_id=report.analysis_id, **auth)
        self.worker.permissions.revoke_grant(grant["grant_id"])
        with self.assertRaises(WorkerError):
            self.worker.client_footage_get(project_id="demo", analysis_id=report.analysis_id, **auth)

    async def test_planning_and_named_pipe_use_worker_owned_evidence(self):
        asset = await self.worker.media.import_file("demo", self.portrait)
        asset_id = asset["asset_id"]
        report = self._report(await self._submit(asset_id))
        receipt = report.analysis_id
        grant = self.worker.permissions.issue_grant(project_id="demo", client_id="planner",
                                                    scopes=["project:read", "timeline:edit"])
        auth = {key: grant[key] for key in ("grant_id", "token")}
        pipe_name = rf"\\.\pipe\leafray_footage_{secrets.token_hex(6)}"
        server = WorkerPipeServer(self.worker, pipe_name)
        server.start()
        try:
            client = WorkerPipeClient(pipe_name, expected_server_pid=os.getpid(), server_auth_key=server.server_auth_key)
            params = {"project_id": "demo", **auth}
            listed = await asyncio.to_thread(client.call, "footage_list", params | {"asset_id": asset_id})
            self.assertEqual(listed["analyses"][0]["analysis_id"], receipt)
            page = await asyncio.to_thread(client.call, "footage_read", params | {
                "analysis_id": receipt, "section": "shots", "limit": 1,
            })
            self.assertEqual(page["next_offset"], 1)
            self.assertEqual(page["items"][0], report.visual.shots[0].model_dump(mode="json"))
            header = await asyncio.to_thread(client.call, "footage_read", params | {"analysis_id": receipt})
            self.assertEqual(header["source_sha256"], asset["sha256"])
            self.assertNotIn("shots", header["visual"])
            with self.assertRaises(WorkerError):
                await asyncio.to_thread(client.call, "footage_read", params | {
                    "project_id": "other", "analysis_id": receipt,
                })
            with self.assertRaises(WorkerError):
                await asyncio.to_thread(client.call, "job_submit", params | {
                    "task_type": "footage_analysis", "payload": {"asset_id": asset_id},
                })
        finally:
            server.stop()

        tl = self.worker.timelines.create_timeline(project_id="demo", name="Fixture", composition=CompositionSpec())
        base = {key: tl[key] for key in ("project_id", "timeline_id", "revision", "spec_sha256")}
        brief = CreativeBrief(prompt="Show the motion", niche="Optics demonstrations", sub_niche="Color transitions",
                              template_id="explain", audience="Students", objective="Explain", platform="Offline")
        context = self.worker.editing.context(base, brief, analysis_ids=[receipt], **auth)
        self.assertEqual(context.brief.niche, "Optics demonstrations")
        self.assertEqual(context.brief.template_id, "explain")
        self.assertEqual(context.footage_analyses[0].analysis_id, receipt)
        evidence = context.evidence[0]
        self.assertEqual(evidence.asset_id, asset_id)
        proposal = {
            "proposal_id": "footage-cited", "base": base, "rationale": "Use an observed shot",
            "evidence_ids": [evidence.evidence_id],
            "provenance": {"source": "deterministic_local", "producer_id": "fixture", "producer_version": "v1"},
            "operations": [{"op": "set_layer", "track_id": "v1", "index": 0}, {
                "op": "put_visual", "track_id": "v1", "clip": {
                    "clip_id": "observed", "asset_id": asset_id, "start_frame": 0, "source_frame": 0, "frame_count": 24,
                },
            }],
        }
        self.assertEqual(self.worker.editing.validate(proposal, **auth).diagnostics[0].code, "INVALID_INPUT")
        self.assertFalse(self.worker.editing.validate(proposal, analysis_ids=[receipt], **auth).diagnostics)
        applied = self.worker.editing.apply(proposal, analysis_ids=[receipt], **auth)
        self.assertEqual(applied["revision"], 2)
        self.assertEqual(self.worker.editing.apply(proposal, analysis_ids=[receipt], **auth), applied)

    async def test_stills_and_audio_only_through_codec(self):
        sharp, soft, sound = (self.root / filename for filename in ("sharp.png", "soft.png", "sound.wav"))
        for path, filters in ((sharp, "null"), (soft, "gblur=sigma=7")):
            generate("-f", "lavfi", "-i", "testsrc2=s=192x108", "-vf", filters, "-frames:v", "1",
                     "-threads", "1", str(path))
        generate("-f", "lavfi", "-i", "sine=f=440:r=44100:d=1", "-c:a", "pcm_s16le", str(sound))
        reports = []
        for path in (sharp, soft, sound):
            asset = await self.worker.media.import_file("demo", path)
            reports.append(self._report(await self._submit(asset["asset_id"])))
        self.assertEqual(reports[0].visual.sample_pts_us, [0])
        self.assertFalse(reports[0].audio.stream_present)
        self.assertGreater(reports[0].visual.shots[0].quality.sharpness_laplacian,
                           reports[1].visual.shots[0].quality.sharpness_laplacian + 10)
        self.assertIsNone(reports[2].visual)
        self.assertEqual(reports[2].audio.analyzed_samples_per_channel, 44_100)
        self.worker.footage = analysis_store.AnalysisStore(self.worker.media, FixtureVision())
        enriched = self._report(await self._submit(reports[0].asset_id))
        self.assertEqual(enriched.semantics[0].model, FixtureVision.identity)
        self.assertNotEqual(enriched.provenance.configuration_sha256, reports[0].provenance.configuration_sha256)
        print("A03 sharp/soft decoded Laplacian", [r.visual.shots[0].quality.sharpness_laplacian for r in reports[:2]])

    async def test_nonzero_container_origin_and_delayed_audio(self):
        for suffix in ("mkv", "mov"):
            path = self.root / f"offset.{suffix}"
            generate("-f", "lavfi", "-i", "testsrc2=s=96x64:r=20:d=1", "-itsoffset", "0.25", "-f", "lavfi",
                     "-i", "sine=r=48000:d=0.8", "-c:v", "libx264", "-bf", "0", "-c:a", "pcm_s16le",
                     "-output_ts_offset", "2.25", str(path))
            asset = await self.worker.media.import_file("demo", path)
            report = self._report(await self._submit(asset["asset_id"]))
            self.assertEqual(report.provenance.input_origin_us, 2_250_000)
            self.assertEqual(report.visual.sample_pts_us[0], 0)
            self.assertEqual(report.visual.decoded_end_us, 1_000_000)
            self.assertEqual(report.asset_duration_us, 1_050_000)
            first = next(r for r in report.audio.regions if r.kind == "activity")
            self.assertLessEqual(abs(first.start_us - 250_000), 1_000)
            selected = self._report(await self._submit(asset["asset_id"], start_us=400_000, end_us=820_000))
            self.assertEqual(selected.visual.sample_pts_us[0], 400_000)
            self.assertLessEqual(abs(selected.audio.regions[0].start_us - 400_000), 1_000)

    async def test_portrait_incremental_provider_failure_and_retry(self):
        asset = await self.worker.media.import_file("demo", self.portrait)
        data = dict(start_us=1_000_000, end_us=4_000_000)
        self.worker.footage = analysis_store.AnalysisStore(self.worker.media, FailingVision())
        report = self._report(await self._submit(asset["asset_id"], **data))
        self.assertIn("vision_model_failed", report.limitations)
        self.assertFalse(report.semantics)
        self.assertEqual((96, 160), (report.visual.source_width, report.visual.source_height))
        self.assertTrue(report.visual.sample_pts_us[0] >= 1_000_000)
        self.assertLess(report.visual.sample_pts_us[0], 1_100_000)
        self.assertLess(report.visual.sample_pts_us[-1], 4_000_000)
        self.assertLessEqual(abs(report.visual.transitions[0].boundary_us - 1_500_000), 100_000)
        self.assertEqual(report.coverage.model_dump(), data)
        clean = self._report(await self._submit(asset["asset_id"], **data))
        self.assertNotEqual(report.analysis_id, clean.analysis_id)
        self.assertEqual(report.visual, clean.visual)
        print("A03 portrait", report.provenance.model_dump(), "start/end PTS",
              report.visual.sample_pts_us[0], report.visual.sample_pts_us[-1])

    async def test_cancellation_and_failure_leave_no_cache(self):
        asset = await self.worker.media.import_file("demo", self.landscape)
        asset_id = asset["asset_id"]
        real_codec = analysis_store.run_codec_multi
        reached = asyncio.Event()

        async def cancel_on_video_progress(*args, **kwargs):
            real_progress = kwargs["on_progress"]

            async def progress(value, message):
                await real_progress(value, message)
                if not reached.is_set():
                    reached.set()
                    job_id = next(iter(self.worker._active_tasks))
                    self.worker.scheduler.request_cancel(job_id)
                    self.worker._signal_cancel(job_id)

            kwargs["on_progress"] = progress
            return await real_codec(*args, **kwargs)

        with patch.object(analysis_store, "run_codec_multi", side_effect=cancel_on_video_progress):
            cancelled = await self._submit(asset_id)
        self.assertTrue(reached.is_set())
        self.assertEqual(cancelled["status"], "cancelled", cancelled)
        self.assertFalse(self.worker.footage.list("demo", asset_id))
        with patch.object(analysis_store, "run_codec_multi", side_effect=WorkerError(WorkerFailure.TASK_FAILED)):
            failed = await self._submit(asset_id)
        self.assertEqual(failed["status"], "failed")
        self.assertFalse(self.worker.footage.list("demo", asset_id))
        self._report(await self._submit(asset_id))
        self.assertEqual(len(self.worker.footage.list("demo", asset_id)), 1)

    async def test_changed_import_rejects_cached_receipt(self):
        asset = await self.worker.media.import_file("demo", self.landscape)
        self._report(await self._submit(asset["asset_id"]))
        source = self.root / "projects/demo" / asset["relative_path"]
        with source.open("r+b") as file:
            file.write(b"changed!")
        job = await self._submit(asset["asset_id"])
        self.assertEqual(job["status"], "failed")
        self.assertIsNone(job["result"])

    async def test_interrupted_job_recovers_once_and_receipt_survives_restart(self):
        asset = await self.worker.media.import_file("demo", self.landscape)
        request = self.worker.scheduler.submit_job(
            project_id="demo", task_type="footage_analysis", payload={"asset_id": asset["asset_id"]},
            timeout_seconds=90, max_attempts=2,
        )
        job_id = request["job_id"]
        self.assertEqual(self.worker.scheduler.claim_next_ready_job({})["job_id"], job_id)
        self.worker.shutdown_sync()
        self.worker = LeafRayWorker(data_root=self.root)
        self.addCleanup(self.worker.shutdown_sync)
        self.assertIn(job_id, self.worker.startup())
        await self.worker.drain_until_idle(timeout_seconds=30)
        complete = self.worker.scheduler.get_job(job_id)
        self.assertEqual(complete["attempt_count"], 2)
        report = self._report(complete)
        self.worker.shutdown_sync()
        self.worker = LeafRayWorker(data_root=self.root)
        self.addCleanup(self.worker.shutdown_sync)
        self.worker.startup()
        cached = await self._submit(asset["asset_id"])
        self.assertTrue(cached["result"]["cache_hit"])
        self.assertEqual(cached["result"]["analysis_id"], report.analysis_id)

    def test_rgb_sharpness_and_dark_or_bright_measurements(self):
        sharp = bytes(v for y in range(HEIGHT) for x in range(WIDTH) for v in
                      (255 if (x // 4 + y // 4) % 2 else 8,) * 3)
        soft = bytes(v for y in range(HEIGHT) for x in range(WIDTH) for v in (32 + x * 2,) * 3)
        a, b = describe(0, sharp), describe(0, soft)
        self.assertGreater(a.sharpness, b.sharpness + 10)
        self.assertGreater(a.bright, 0.4)
        self.assertGreater(a.dark, 0.4)

    def test_global_translation_reversal_and_edge_band_candidates(self):
        import random

        generator = random.Random(3)
        grid = [[generator.randrange(52, 174) for _ in range(16)] for _ in range(8)]

        def pixels(shift, edge=False):
            return bytes(v for y in range(HEIGHT) for x in range(WIDTH)
                         for v in ((0 if edge and x < 18 else grid[y // 8][(x // 6 - shift) % 16]),) * 3)

        frames = [describe(i * 200_000, pixels(i % 2)) for i in range(8)]
        span = TimeRange(start_us=0, end_us=1_600_000)
        visual, _ = assemble(frames, span, 200_000, (WIDTH, HEIGHT), 1_600_000)
        self.assertEqual(len(visual.shots), 1)
        self.assertGreaterEqual(visual.shots[0].motion.translation_samples, 3)
        self.assertTrue(any(f.kind == "possible_camera_shake" for f in visual.findings))
        edge = [describe(i * 200_000, pixels(0, edge=True)) for i in range(8)]
        visual, _ = assemble(edge, span, 200_000, (WIDTH, HEIGHT), 1_600_000)
        self.assertTrue(any(f.kind == "possible_edge_obstruction" for f in visual.findings))

    def test_audio_timestamp_gap_is_separate_from_silence(self):
        collector = AudioCollector(TimeRange(start_us=0, end_us=300_000), 48_000, 1)
        text = "".join(
            f"frame:{i} pts:{pts} pts_time:0\n"
            "lavfi.astats.Overall.Number_of_samples=4800.0\n"
            "lavfi.astats.Overall.Peak_level=-20\n"
            "lavfi.astats.Overall.RMS_level=-26\n"
            "lavfi.astats.Overall.RMS_difference=0.02\n"
            for i, pts in enumerate((0, 200_000))
        )
        collector.write(text.encode("ascii"))
        result = collector.finish([])
        self.assertEqual([(100_000, 200_000)],
                         [(r.start_us, r.end_us) for r in result.regions if r.kind == "timestamp_gap"])
        self.assertFalse(any(r.kind == "silence" for r in result.regions))
