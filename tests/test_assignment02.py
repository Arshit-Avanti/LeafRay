"""Assignment 02 contracts and synthetic sandbox render verification."""

from contextlib import nullcontext
from array import array
from pathlib import Path
import os
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from leafray_worker.composition import Animation, Canvas, CompositionSpec, FrameRate, PositionKey
from leafray_worker.compiler import compile_render_plan
from leafray_worker.composition_render import curve
from leafray_worker.editing import CreativeBrief
from leafray_worker.errors import WorkerError, WorkerFailure
from leafray_worker.local_files import DATA_ROOT
from leafray_worker.worker import LeafRayWorker
from test_assignment01 import FFMPEG, _probe_json, _run_ffmpeg, _sample_rgb_pixel


class CompositionTests(unittest.TestCase):
    def test_rational_grid_and_ordered_typed_keys(self):
        spec = CompositionSpec.model_validate({
            "output": {"frame_rate": {"numerator": 30000, "denominator": 1001}},
            "video_tracks": [{"track_id": "top", "clips": [{
                "clip_id": "still", "asset_id": "asset-" + "a" * 32, "start_frame": 0, "frame_count": 30,
            }]}],
        })
        self.assertEqual(spec.sample_count, 48048)
        self.assertEqual(spec.total_duration_ms(), 1001)
        key = PositionKey(frame=6, x=0.5, y=0.4, interpolation="hold")
        self.assertEqual(curve([key], "x", 0, "n"), "0.5")
        with self.assertRaises(ValidationError):
            Animation(position=[key, key])
        with self.assertRaises(ValidationError):
            PositionKey(frame=0, x=float("nan"), y=0)
        with self.assertRaises(ValidationError):
            FrameRate(numerator=60, denominator=2)

    def test_preflight_rejects_excess_simultaneous_layers(self):
        source = "asset-" + "a" * 32
        spec = CompositionSpec.model_validate({
            "video_tracks": [{"track_id": f"v{i}", "clips": [{
                "clip_id": f"item{i}", "asset_id": source, "start_frame": 0, "frame_count": 30,
            }]} for i in range(9)],
        })
        with self.assertRaises(WorkerError) as error:
            compile_render_plan(spec, {source: {
                "import_path": "unused", "asset_kind": "video", "container_format": "mov",
            }}, mode="final", encoder="libx264")
        self.assertEqual(error.exception.failure, WorkerFailure.RESOURCE_BLOCKED)


class RenderTests(unittest.IsolatedAsyncioTestCase):
    async def test_vp9_alpha_survives_v2_worker_render(self):
        with tempfile.TemporaryDirectory(dir=DATA_ROOT / "temp", prefix="v2-vp9-alpha-") as directory:
            root = Path(directory)
            overlay = root / "overlay.webm"
            _run_ffmpeg(
                "-f", "lavfi", "-i", "nullsrc=s=160x96:r=30,format=yuva420p,"
                "geq=lum=235:cb=128:cr=128:a='if(lt(X,80),255,0)'", "-t", "1",
                "-c:v", "libvpx-vp9", "-threads", "1", "-pix_fmt", "yuva420p", str(overlay),
            )
            worker = LeafRayWorker(data_root=root)
            project = root / "projects" / "demo"
            worker.repo.create_project(project_id="demo", name="Alpha fixture", workspace_root=project)
            project.mkdir(exist_ok=True)
            asset = await worker.media.import_file("demo", overlay)
            spec = CompositionSpec.model_validate({
                "output": {"width": 160, "height": 96, "background": "1040ee", "prefer_qsv": False},
                "video_tracks": [{"track_id": "graphics", "clips": [{
                    "clip_id": "overlay", "asset_id": asset["asset_id"], "start_frame": 0, "frame_count": 30,
                }]}],
            })
            timeline = worker.timelines.create_timeline(project_id="demo", name="Alpha", composition=spec)
            job = worker.scheduler.submit_job(
                project_id="demo", task_type="timeline_render", timeout_seconds=60,
                payload={"timeline_id": timeline["timeline_id"], "mode": "final"},
            )
            worker.startup()
            try:
                await worker.drain_until_idle(timeout_seconds=60)
                done = worker.scheduler.get_job(job["job_id"])
                self.assertEqual(done["status"], "succeeded", done)
                movie = project / "outputs" / (job["job_id"] + ".mp4")
                visible = _sample_rgb_pixel(movie, 0.5, 160, 96, 32, 48)
                transparent = _sample_rgb_pixel(movie, 0.5, 160, 96, 128, 48)
                self.assertGreater(min(visible), 215)
                self.assertLess(transparent[0], 40)
                self.assertGreater(transparent[2], 200)
            finally:
                worker.shutdown_sync()

    async def test_dense_composition(self):
        parent = DATA_ROOT / "temp" / "assignment02"
        parent.mkdir(parents=True, exist_ok=True)
        keep = os.environ.get("LEAFRAY_KEEP_ASSIGNMENT02_OUTPUTS") == "1"
        if keep:
            from tempfile import mkdtemp
            folder = nullcontext(mkdtemp(prefix="demo-", dir=parent))
        else:
            folder = tempfile.TemporaryDirectory(dir=parent)
        with folder as directory:
            await self._exercise(Path(directory))

    async def _exercise(self, root):
        source, badge, audio = (root / name for name in ("source.mp4", "badge.png", "sound.wav"))
        _run_ffmpeg(
            "-f", "lavfi", "-i", "color=c=blue:s=640x360:r=60:d=2",
            "-vf", "drawbox=x=480:y=0:w=160:h=360:c=purple:t=fill,"
                   "drawbox=x=0:y=260:w=96:h=100:c=lime:t=fill:enable='gte(t,0.08)',select='not(eq(mod(n,3),1))'",
            "-fps_mode", "vfr", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(source),
        )
        _run_ffmpeg(
            "-f", "lavfi", "-i",
            "nullsrc=s=96x48,format=rgba,geq=r=255:g=32:b=0:a='if(lt(X,72),255,0)'",
            "-frames:v", "1", "-threads", "1", str(badge),
        )
        _run_ffmpeg("-f", "lavfi", "-i", "sine=f=440:r=48000:d=2", "-c:a", "pcm_s16le", str(audio))
        worker = LeafRayWorker(data_root=root)
        project = root / "projects" / "demo"
        worker.repo.create_project(project_id="demo", name="Composition demo", workspace_root=project)
        project.mkdir(exist_ok=True)
        asset, overlay, sound = [
            (await worker.media.import_file("demo", path))["asset_id"] for path in (source, badge, audio)
        ]
        proxy = await worker.media.ensure_proxy("demo", asset)
        self.assertEqual(proxy["height"], 540)
        grant = worker.permissions.issue_grant(
            client_id="fixture", project_id="demo", scopes=["project:read", "timeline:edit"],
        )
        auth = {k: grant[k] for k in ("grant_id", "token")}
        read_grant = worker.permissions.issue_grant(client_id="reader", project_id="demo", scopes=["project:read"])
        readonly = {k: read_grant[k] for k in ("grant_id", "token")}
        evidence = [{
            "evidence_id": "vfr-shot", "asset_id": asset, "start_us": 0, "end_us": 1_000_000,
            "summary": "Blue synthetic background",
        }]
        composition = CompositionSpec(output=Canvas(frame_rate=FrameRate(numerator=30000, denominator=1001)))
        tl = worker.timelines.create_timeline(project_id="demo", name="Landscape", composition=composition)
        base = {k: tl[k] for k in ("project_id", "timeline_id", "revision", "spec_sha256")}
        brief = CreativeBrief(prompt="Animate a graphic", niche="Food", sub_niche="Baking",
                              template_id="documentary", audience="Home cooks", objective="Introduce subject",
                              platform="Synthetic", brand_constraints=["Keep the original colors"])
        planning = worker.editing.context(base, brief, evidence, **readonly)
        self.assertEqual(planning.brief.template_id, "documentary")
        self.assertEqual(len(planning.assets), 3)
        ops = [
            {"op": "set_layer", "track_id": "base", "index": 0},
            {"op": "set_layer", "track_id": "overlay", "index": 1},
            {"op": "set_layer", "track_id": "front", "index": 2},
            {"op": "set_sound_track", "track_id": "dialogue", "index": 0},
            {"op": "set_sound_track", "track_id": "music", "index": 1},
            {"op": "put_visual", "track_id": "base", "clip": {
                "clip_id": "source", "asset_id": asset, "start_frame": 0, "source_frame": 2, "frame_count": 42,
                "transform": {"crop": {"width": 0.75}, "fit": "stretch"},
            }},
            {"op": "put_visual", "track_id": "overlay", "clip": {
                "clip_id": "motion", "asset_id": overlay, "start_frame": 3, "frame_count": 33,
                "transform": {"box_width": 0.24, "box_height": 0.24, "anchor_x": 0.25},
                "animation": {
                    "position": [{"frame": 0, "x": 0.25, "y": 0.5, "interpolation": "ease_in_out"},
                                 {"frame": 30, "x": 0.75, "y": 0.5}],
                    "scale": [{"frame": 0, "value": 0.6, "interpolation": "ease_out"},
                              {"frame": 30, "value": 1.1}],
                    "rotation": [{"frame": 0, "value": 0}, {"frame": 15, "value": 90},
                                 {"frame": 30, "value": 180}],
                    "opacity": [{"frame": 0, "value": 1}, {"frame": 10, "value": 1, "interpolation": "ease_in"},
                                {"frame": 30, "value": 0}],
                },
            }},
            {"op": "put_visual", "track_id": "front", "clip": {
                "clip_id": "inset", "asset_id": asset, "start_frame": 12, "frame_count": 18,
                "transform": {"x": 0.1, "y": 0.15, "box_width": 0.2, "box_height": 0.2, "fit": "stretch",
                              "crop": {"x": 0.75, "width": 0.25}},
            }},
            {"op": "put_sound", "track_id": "dialogue", "clip": {
                "clip_id": "tone", "asset_id": sound, "start_sample": 0, "sample_count": 64_000, "volume": 0.7,
            }},
            {"op": "put_sound", "track_id": "music", "clip": {
                "clip_id": "mix", "asset_id": sound, "start_sample": 12_000, "sample_count": 33_000, "volume": 0.4,
            }},
            {"op": "trim_visual", "clip_id": "source", "source_frame": 3, "frame_count": 42},
            {"op": "split_clip", "clip_id": "motion", "new_clip_id": "motion-b", "offset": 16},
        ]
        proposal = {
            "proposal_id": "dense", "base": base, "rationale": "Compose an evidence-backed fixture",
            "evidence_ids": ["vfr-shot"],
            "provenance": {"source": "deterministic_local", "producer_id": "fixture", "producer_version": "v1"},
            "operations": ops,
        }
        validation = worker.editing.validate(proposal, evidence=evidence, **readonly)
        self.assertEqual(validation.diagnostics, [])
        self.assertIsNotNone(validation.candidate)
        self.assertEqual(worker.timelines.get_timeline("demo", tl["timeline_id"])["revision"], 1)
        with self.assertRaises(WorkerError) as error:
            worker.editing.apply(proposal, evidence=evidence, **readonly)
        self.assertEqual(error.exception.failure, WorkerFailure.DENIED)
        malformed = proposal | {"operations": [ops[5] | {"ffmpeg": "expr"}]}
        self.assertEqual(worker.editing.validate(malformed, **readonly).diagnostics[0].code, "INVALID_INPUT")
        applied = worker.editing.apply(proposal, evidence=evidence, **auth)
        self.assertEqual(applied["revision"], 2)
        self.assertEqual(applied["spec"]["video_tracks"][1]["clips"][1]["animation_offset"], 16)
        self.assertEqual(worker.editing.apply(proposal, evidence=evidence, **auth), applied)
        self.assertEqual(worker.editing.validate(proposal, evidence=evidence, **auth).diagnostics[0].code,
                         "REVISION_CONFLICT")

        def submit(mode, key, revision=None, timeline=tl["timeline_id"]):
            return worker.scheduler.submit_job(
                project_id="demo", task_type="timeline_render", timeout_seconds=180,
                max_attempts=2, idempotency_key=key,
                payload={"timeline_id": timeline, "mode": mode, "timeline_revision": revision},
            )

        preview = submit("preview", "preview")
        worker.startup()
        try:
            claim = worker.scheduler.claim_next_ready_job({})
            self.assertEqual(claim["job_id"], preview["job_id"])
        finally:
            worker.shutdown_sync()
        final = submit("final", "final", 2)
        current = {k: applied[k] for k in base}
        mute = proposal | {"proposal_id": "mute", "base": current, "evidence_ids": [],
                           "operations": [{"op": "set_layer", "track_id": "overlay", "index": 1, "visible": False},
                                          {"op": "set_sound_track", "track_id": "music", "index": 1, "muted": True}]}
        self.assertEqual(worker.editing.apply(mute, **auth)["revision"], 3)
        self.assertEqual(submit("preview", "preview")["job_id"], preview["job_id"])
        with self.assertRaises(WorkerError) as error:
            submit("preview", "preview", 3)
        self.assertEqual(error.exception.failure, WorkerFailure.IDEMPOTENCY_CONFLICT)
        with self.assertRaises(WorkerError) as error:
            worker.editing.apply(proposal | {"rationale": "Modified proposal"}, evidence=evidence, **auth)
        self.assertEqual(error.exception.failure, WorkerFailure.IDEMPOTENCY_CONFLICT)

        portrait = worker.timelines.create_timeline(
            project_id="demo", name="Portrait",
            composition=CompositionSpec(output=Canvas(
                width=1080, height=1920, frame_rate=composition.output.frame_rate,
            )),
        )
        portrait_base = {k: portrait[k] for k in base}
        portrait_revision = worker.editing.apply(proposal | {"base": portrait_base}, evidence=evidence, **auth)
        portrait_preview = submit("preview", "portrait-preview", 2, portrait["timeline_id"])
        portrait_final = submit("final", "portrait-final", 2, portrait["timeline_id"])

        worker = LeafRayWorker(data_root=root)
        self.assertIn(preview["job_id"], worker.startup())
        try:
            await worker.drain_until_idle(timeout_seconds=180)
            self.assertEqual(worker.scheduler.get_job(preview["job_id"])["attempt_count"], 2)
            measured = []
            for job, expected, revision in (
                (preview, (960, 540), applied), (final, (1920, 1080), applied),
                (portrait_preview, (540, 960), portrait_revision), (portrait_final, (1080, 1920), portrait_revision),
            ):
                completed = worker.scheduler.get_job(job["job_id"])
                self.assertEqual(completed["status"], "succeeded", completed)
                result = completed["result"]
                self.assertEqual((result["timeline_revision"], result["timeline_spec_sha256"]), (2, revision["spec_sha256"]))
                self.assertEqual((result["width"], result["height"]), expected)
                self.assertEqual(result["used_proxies"], [])
                movie = project / "outputs" / (job["job_id"] + ".mp4")
                measured.append(self._inspect(movie, *expected))
                print(f"DEMO {movie} {result['encoder']} {result['render_stats']}")
                self.assertEqual(result["encoder"], "h264_qsv")
            for preview_boxes, final_boxes in ((measured[0], measured[1]), (measured[2], measured[3])):
                for small, full in zip(preview_boxes, final_boxes):
                    self.assertEqual(bool(small), bool(full))
                    for a, b in zip(small, full):
                        self.assertAlmostEqual(a, b, delta=6)
            cpu = submit("final", "cpu", 2)
            encode = worker.media.encode_timeline

            async def force_fallback(inputs, plan, *args, **kwargs):
                if plan.encoder == "h264_qsv":
                    raise WorkerError(WorkerFailure.TASK_FAILED)
                await encode(inputs, plan, *args, **kwargs)

            start = time.perf_counter()
            with patch.object(worker.media, "encode_timeline", side_effect=force_fallback):
                await worker.drain_until_idle(timeout_seconds=180)
            rendered = worker.scheduler.get_job(cpu["job_id"])
            self.assertEqual(rendered["status"], "succeeded", rendered)
            self.assertEqual(rendered["result"]["encoder"], "libx264")
            cpu_movie = project / "outputs" / (cpu["job_id"] + ".mp4")
            self._inspect(cpu_movie, 1920, 1080)
            print(f"DEMO {cpu_movie} cpu_fallback wall={time.perf_counter()-start:.3f} {rendered['result']['render_stats']}")

            stress_spec = CompositionSpec.model_validate({
                "video_tracks": [{"track_id": f"stress{i}", "clips": [{
                    "clip_id": f"plate{i}", "asset_id": asset, "start_frame": 0, "frame_count": 54,
                    "transform": {"x": 0.5 + i / 50, "opacity": 1.0 if i == 0 else 0.18},
                }]} for i in range(6)],
            })
            stress = worker.timelines.create_timeline(project_id="demo", name="Six 1080p layers", composition=stress_spec)
            stress_job = submit("final", "stress", timeline=stress["timeline_id"])
            with patch.object(worker.media, "encode_timeline", side_effect=force_fallback):
                await worker.drain_until_idle(timeout_seconds=180)
            stress_result = worker.scheduler.get_job(stress_job["job_id"])
            self.assertEqual(stress_result["status"], "succeeded", stress_result)
            stats = stress_result["result"]
            self.assertEqual(stats["encoder"], "libx264")
            stress_path = project / "outputs" / (stress_job["job_id"] + ".mp4")
            self.assertEqual(int(_probe_json(stress_path)["streams"][0]["nb_read_frames"]), 54)
            print(f"DEMO {stress_path} six_layer_cpu estimated_bytes={stats['estimated_memory_bytes']} {stats['render_stats']}")

            head = worker.timelines.get_timeline("demo", tl["timeline_id"])
            restored = worker.editing.apply(proposal | {
                "proposal_id": "undo", "base": {k: head[k] for k in base}, "evidence_ids": [],
                "operations": [{"op": "restore_revision", "revision": 2}],
            }, **auth)
            self.assertEqual(restored["spec_sha256"], applied["spec_sha256"])
            self.assertEqual(restored["revision"], 4)
            worker.permissions.revoke_grant(auth["grant_id"])
            with self.assertRaises(WorkerError) as error:
                worker.editing.apply(proposal, evidence=evidence, **auth)
            self.assertEqual(error.exception.failure, WorkerFailure.UNAUTHORIZED)
        finally:
            worker.shutdown_sync()

    def _inspect(self, path, w, h):
        video, audio = _probe_json(path)["streams"]
        self.assertEqual(int(video["nb_read_frames"]), 42)
        self.assertEqual(video["avg_frame_rate"], "30000/1001")
        self.assertAlmostEqual(float(video["start_time"]), float(audio["start_time"]), delta=1001 / 30000)
        source = _sample_rgb_pixel(path, 0, w, h, round(w * 0.1), round(h * 0.85))
        self.assertGreater(source[1], 150, source)
        inset = _sample_rgb_pixel(path, 0.51, w, h, round(w * 0.1), round(h * 0.15))
        self.assertGreater(min(inset[0], inset[2]), 90, inset)
        alpha = _sample_rgb_pixel(path, 0.106, w, h, round(w * 0.347), h // 2)
        self.assertGreater(alpha[2], 160, alpha)
        last = _sample_rgb_pixel(path, 1.22, w, h, round(w * 0.75), h // 2)
        self.assertGreater(last[2], 145, last)
        boxes = self._motion_bounds(path, w, h)
        self.assertFalse(boxes[0])
        self.assertFalse(boxes[-1])
        self.assertGreater(boxes[1][2]-boxes[1][0], boxes[1][3]-boxes[1][1])
        self.assertLess(boxes[3][2]-boxes[3][0], boxes[3][3]-boxes[3][1])
        self.assertGreater(boxes[4][0], boxes[2][0])
        self.assertLess(abs(boxes[4][0] - boxes[3][0]), min(w, 960) * 0.03)
        self.assertGreater(boxes[5][2]-boxes[5][0], boxes[1][2]-boxes[1][0])
        sound = array("f")
        sound.frombytes(subprocess.check_output([
            FFMPEG, "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-f", "f32le", "pipe:1",
        ]))
        solo = sum(s*s for s in sound[3000:9000])
        mixed = sum(s*s for s in sound[15000:21000])
        self.assertGreater(mixed, solo * 1.5)
        return boxes

    @staticmethod
    def _motion_bounds(path, width, height):
        frames = [2, 3, 12, 18, 19, 24, 33]
        raw = subprocess.check_output([
            FFMPEG, "-v", "error", "-i", str(path), "-vf",
            "select=" + "+".join(f"eq(n\\,{frame})" for frame in frames), "-fps_mode", "passthrough",
            "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1",
        ])
        size = width * height * 3
        factor = max(width, height) // 960
        results = []
        for index in range(len(frames)):
            frame = memoryview(raw)[index*size:(index+1)*size]
            xs, ys = [], []
            for y in range(height // 4, height * 3 // 4, 3 * factor):
                for x in range(0, width, 3 * factor):
                    p = 3 * (y * width + x)
                    if frame[p] > 75 and frame[p] > frame[p + 1] * 2 and frame[p + 2] < 235:
                        xs.append(x / factor)
                        ys.append(y / factor)
            results.append((min(xs), min(ys), max(xs), max(ys)) if xs else ())
        return results
