"""Comprehensive Assignment 01/33 validation: multi-format media, proxies, timeline engine, QSV/CPU, CLI, IPC, and MCP."""

import asyncio
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import unittest

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from leafray_worker import SCHEMA_VERSION, cli as worker_cli
from leafray_worker.decoder import BIN
from leafray_worker.errors import WorkerError, WorkerFailure
from leafray_worker.ipc import WorkerPipeClient, WorkerPipeServer, write_endpoint_descriptor
from leafray_worker.local_files import DATA_ROOT, identity, locked_reader
from leafray_worker.timeline import ClipTransform, OutputProfile, TransitionSpec
from leafray_worker.worker import LeafRayWorker

try:
    from tests.test_mcp import generate_fixture
except ImportError:
    from test_mcp import generate_fixture

FFMPEG = str(BIN / "ffmpeg.exe")
FFPROBE = str(BIN / "ffprobe.exe")


def _run_ffmpeg(*args: str) -> None:
    res = subprocess.run(
        [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg setup failed: {res.stderr}")


def _probe_json(path: Path) -> dict:
    res = subprocess.run(
        [
            FFPROBE,
            "-v",
            "error",
            "-count_frames",
            "-show_entries",
            "format=duration,format_name:stream=index,codec_type,codec_name,width,height,pix_fmt,sample_rate,channels,duration,start_time,avg_frame_rate,r_frame_rate,nb_read_frames",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(res.stdout)


def _sample_rgb_pixel(path: Path, timestamp_s: float, width: int, height: int, x: int, y: int) -> tuple[int, int, int]:
    res = subprocess.run(
        [
            FFMPEG,
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{timestamp_s:.3f}",
            "-i",
            str(path),
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "pipe:1",
        ],
        capture_output=True,
        check=True,
    )
    expected = width * height * 3
    if len(res.stdout) < expected:
        raise AssertionError(f"Short frame at {timestamp_s}s: got {len(res.stdout)} < {expected}")
    offset = (y * width + x) * 3
    return res.stdout[offset], res.stdout[offset + 1], res.stdout[offset + 2]


class Assignment01Tests(unittest.IsolatedAsyncioTestCase):
    temp_ctx: tempfile.TemporaryDirectory[str]
    src_dir: Path
    clip_red_mp4: Path
    clip_green_mp4: Path
    clip_blue_silent_mp4: Path
    clip_yellow_mkv: Path
    clip_magenta_vfr_mp4: Path
    clip_1080p_a: Path
    clip_1080p_b: Path
    audio_wav: Path
    badge_png: Path

    @classmethod
    def setUpClass(cls) -> None:
        base_tmp = DATA_ROOT / "temp" / "stage01_tests"
        base_tmp.mkdir(parents=True, exist_ok=True)
        cls.temp_ctx = tempfile.TemporaryDirectory(dir=base_tmp)
        cls.src_dir = Path(cls.temp_ctx.name) / "sources"
        cls.src_dir.mkdir(parents=True, exist_ok=True)

        cls.clip_red_mp4 = cls.src_dir / "red_640x360.mp4"
        _run_ffmpeg(
            "-f", "lavfi", "-i", "color=c=red:s=640x360:r=30:d=2.5",
            "-f", "lavfi", "-i", "sine=f=440:r=48000:d=2.5",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
            "-c:a", "aac", "-ac", "2", "-ar", "48000", str(cls.clip_red_mp4),
        )

        cls.clip_green_mp4 = cls.src_dir / "green_640x360.mp4"
        _run_ffmpeg(
            "-f", "lavfi", "-i", "color=c=green:s=640x360:r=30:d=2.5",
            "-f", "lavfi", "-i", "sine=f=880:r=48000:d=2.5",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
            "-c:a", "aac", "-ac", "2", "-ar", "48000", str(cls.clip_green_mp4),
        )

        cls.clip_blue_silent_mp4 = cls.src_dir / "blue_silent_854x480.mp4"
        _run_ffmpeg(
            "-f", "lavfi", "-i", "color=c=blue:s=854x480:r=30:d=2.0",
            "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
            str(cls.clip_blue_silent_mp4),
        )

        cls.clip_yellow_mkv = cls.src_dir / "yellow_1280x720.mkv"
        _run_ffmpeg(
            "-f", "lavfi", "-i", "color=c=yellow:s=1280x720:r=30:d=2.0",
            "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
            str(cls.clip_yellow_mkv),
        )

        cls.clip_magenta_vfr_mp4 = cls.src_dir / "magenta_vfr_1280x720.mp4"
        _run_ffmpeg(
            "-f", "lavfi", "-i", "color=c=magenta:s=1280x720:r=24:d=2.4",
            "-f", "lavfi", "-i", "sine=f=660:r=48000:d=2.4",
            "-vf", "setpts='(N*0.041667+0.012*sin(N))/TB'",
            "-fps_mode", "vfr",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
            "-c:a", "aac", "-ac", "2", "-ar", "48000", str(cls.clip_magenta_vfr_mp4),
        )

        cls.clip_1080p_a = cls.src_dir / "hd1080_a.mp4"
        _run_ffmpeg(
            "-f", "lavfi", "-i", "color=c=navy:s=1920x1080:r=30:d=2.5",
            "-f", "lavfi", "-i", "sine=f=523:r=48000:d=2.5",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
            "-c:a", "aac", "-ac", "2", "-ar", "48000", str(cls.clip_1080p_a),
        )

        cls.clip_1080p_b = cls.src_dir / "hd1080_b.mp4"
        _run_ffmpeg(
            "-f", "lavfi", "-i", "color=c=teal:s=1920x1080:r=30:d=2.5",
            "-f", "lavfi", "-i", "sine=f=659:r=48000:d=2.5",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
            "-c:a", "aac", "-ac", "2", "-ar", "48000", str(cls.clip_1080p_b),
        )

        cls.audio_wav = cls.src_dir / "music.wav"
        _run_ffmpeg(
            "-f", "lavfi", "-i", "sine=f=330:r=48000:d=4.0",
            "-c:a", "pcm_s16le", "-ac", "2", "-ar", "48000", str(cls.audio_wav),
        )

        cls.badge_png = cls.src_dir / "badge.png"
        _run_ffmpeg(
            "-f", "lavfi", "-i", "color=c=cyan:s=240x120:r=1:d=1",
            "-frames:v", "1", str(cls.badge_png),
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temp_ctx.cleanup()

    def _new_worker(self, name: str) -> tuple[Path, LeafRayWorker]:
        root = Path(self.temp_ctx.name) / f"root_{name}_{secrets.token_hex(3)}"
        root.mkdir(parents=True, exist_ok=True)
        w = LeafRayWorker(data_root=root)
        return root, w

    async def test_01_multi_format_imports_interrupted_part_cleanup_and_proxies(self) -> None:
        data_root, w = self._new_worker("imports")
        proj_dir = data_root / "projects" / "mf"
        w.repo.create_project(project_id="mf", name="MultiFormat", workspace_root=proj_dir)

        # Seed orphaned .part files simulating interrupted import and interrupted proxy generation.
        (proj_dir / "imports").mkdir(parents=True, exist_ok=True)
        (proj_dir / "proxies").mkdir(parents=True, exist_ok=True)
        orphan_imp = proj_dir / "imports" / "asset-abandoned.part"
        orphan_prx = proj_dir / "proxies" / "asset-abandoned_540p.mp4.part"
        orphan_imp.write_bytes(b"partial-import")
        orphan_prx.write_bytes(b"partial-proxy")

        w.startup()
        try:
            self.assertEqual(w.db.current_version(), SCHEMA_VERSION)
            self.assertFalse(orphan_imp.exists())
            self.assertFalse(orphan_prx.exists())

            orig_hash = hashlib.sha256(self.clip_red_mp4.read_bytes()).hexdigest()
            orig_mtime = self.clip_red_mp4.stat().st_mtime_ns

            a_vid = await w.media.import_file("mf", self.clip_red_mp4)
            a_silent = await w.media.import_file("mf", self.clip_blue_silent_mp4)
            a_mkv = await w.media.import_file("mf", self.clip_yellow_mkv)
            a_vfr = await w.media.import_file("mf", self.clip_magenta_vfr_mp4)
            a_wav = await w.media.import_file("mf", self.audio_wav)
            a_png = await w.media.import_file("mf", self.badge_png)

            self.assertEqual(a_vid["asset_kind"], "video")
            self.assertTrue(a_vid["has_audio"])
            self.assertFalse(a_silent["has_audio"])
            self.assertEqual(a_mkv["container_format"], "matroska")
            self.assertEqual(a_vfr["asset_kind"], "video")
            self.assertEqual(a_wav["asset_kind"], "audio")
            self.assertFalse(a_wav["has_video"])
            self.assertEqual(a_png["asset_kind"], "image")

            listed = w.media.list_assets("mf")
            self.assertEqual(len(listed), 6)

            # Unsupported extension fails cleanly.
            bad_file = self.src_dir / "not_media.txt"
            bad_file.write_text("hello", encoding="utf-8")
            with self.assertRaises(WorkerError) as err:
                await w.media.import_file("mf", bad_file)
            self.assertEqual(err.exception.failure, WorkerFailure.INVALID_INPUT)

            # Generate 540p proxy, verify cache hit on second call, verify original unaltered.
            p1 = await w.media.ensure_proxy("mf", a_vfr["asset_id"])
            self.assertFalse(p1["cached"])
            self.assertEqual(p1["height"], 540)
            p2 = await w.media.ensure_proxy("mf", a_vfr["asset_id"])
            self.assertTrue(p2["cached"])
            self.assertEqual(p1["sha256"], p2["sha256"])

            # Audio-only proxy rejected cleanly.
            with self.assertRaises(WorkerError) as p_err:
                await w.media.ensure_proxy("mf", a_wav["asset_id"])
            self.assertEqual(p_err.exception.failure, WorkerFailure.INVALID_INPUT)

            self.assertEqual(hashlib.sha256(self.clip_red_mp4.read_bytes()).hexdigest(), orig_hash)
            self.assertEqual(self.clip_red_mp4.stat().st_mtime_ns, orig_mtime)
        finally:
            w.shutdown_sync()

    async def test_02_timeline_crud_revisions_and_conflict(self) -> None:
        data_root, w = self._new_worker("tl_crud")
        w.repo.create_project(project_id="tlp", name="TL", workspace_root=data_root / "projects" / "tlp")
        a_r = await w.media.import_file("tlp", self.clip_red_mp4)
        a_g = await w.media.import_file("tlp", self.clip_green_mp4)

        tl = w.timelines.create_timeline(project_id="tlp", name="Main Edit")
        tid = tl["timeline_id"]
        self.assertEqual(tl["revision"], 1)

        tl = w.timelines.add_clip(
            project_id="tlp", timeline_id=tid, expected_revision=1,
            asset_id=a_r["asset_id"], in_ms=0, out_ms=2000,
        )
        tl = w.timelines.add_clip(
            project_id="tlp", timeline_id=tid, expected_revision=2,
            asset_id=a_g["asset_id"], in_ms=0, out_ms=2000,
        )
        c1_id = tl["spec"]["video_tracks"][0]["clips"][0]["clip_id"]
        c2_id = tl["spec"]["video_tracks"][0]["clips"][1]["clip_id"]

        # Stale revision must be rejected cleanly.
        with self.assertRaises(WorkerError) as rev_err:
            w.timelines.trim_clip(
                project_id="tlp", timeline_id=tid, expected_revision=1,
                clip_id=c1_id, in_ms=200, out_ms=1700,
            )
        self.assertEqual(rev_err.exception.failure, WorkerFailure.REVISION_CONFLICT)

        # Trim c1 -> 1500ms
        tl = w.timelines.trim_clip(
            project_id="tlp", timeline_id=tid, expected_revision=3,
            clip_id=c1_id, in_ms=200, out_ms=1700,
        )
        self.assertEqual(tl["total_duration_ms"], 3500)

        # Split c2 at 800ms -> [c1, c2a, c2b]
        tl = w.timelines.split_clip(
            project_id="tlp", timeline_id=tid, expected_revision=4,
            clip_id=c2_id, split_offset_ms=800,
        )
        clips = tl["spec"]["video_tracks"][0]["clips"]
        self.assertEqual(len(clips), 3)

        # Reorder & set crossfade on second clip
        tl = w.timelines.reorder_clips(
            project_id="tlp", timeline_id=tid, expected_revision=5,
            clip_ids=[clips[1]["clip_id"], clips[0]["clip_id"], clips[2]["clip_id"]],
        )
        clips2 = tl["spec"]["video_tracks"][0]["clips"]
        tl = w.timelines.set_transition(
            project_id="tlp", timeline_id=tid, expected_revision=6,
            clip_id=clips2[1]["clip_id"], kind="fade", duration_ms=500,
        )
        self.assertEqual(tl["revision"], 7)
        self.assertEqual(tl["total_duration_ms"], 3000)

    async def test_03_multi_clip_landscape_trim_split_reorder_crossfade_overlay_wav_qsv(self) -> None:
        data_root, w = self._new_worker("edit_qsv")
        proj_dir = data_root / "projects" / "edit"
        w.repo.create_project(project_id="edit", name="MultiEdit", workspace_root=proj_dir)

        a_red = await w.media.import_file("edit", self.clip_red_mp4)
        a_green = await w.media.import_file("edit", self.clip_green_mp4)
        a_blue_silent = await w.media.import_file("edit", self.clip_blue_silent_mp4)
        a_wav = await w.media.import_file("edit", self.audio_wav)
        a_png = await w.media.import_file("edit", self.badge_png)

        tl = w.timelines.create_timeline(
            project_id="edit",
            name="Sequence A",
            output_profile=OutputProfile(aspect_ratio="16:9", width=640, height=360, fps=30),
        )
        tid = tl["timeline_id"]
        # Clip 1: Red trimmed [0..2000ms]
        tl = w.timelines.add_clip(
            project_id="edit", timeline_id=tid, expected_revision=1,
            asset_id=a_red["asset_id"], in_ms=0, out_ms=2000,
        )
        # Clip 2: Green trimmed [0..2000ms]
        tl = w.timelines.add_clip(
            project_id="edit", timeline_id=tid, expected_revision=2,
            asset_id=a_green["asset_id"], in_ms=0, out_ms=2000,
        )
        # Clip 3: Audio-less Blue [0..1500ms]
        tl = w.timelines.add_clip(
            project_id="edit", timeline_id=tid, expected_revision=3,
            asset_id=a_blue_silent["asset_id"], in_ms=0, out_ms=1500,
        )
        c_red, c_green, c_blue = [c["clip_id"] for c in tl["spec"]["video_tracks"][0]["clips"]]

        # Split Green at 1000ms -> reorder [Green_a (1000ms), Red (2000ms, fade 400ms), Blue (1500ms), Green_b (1000ms)]
        tl = w.timelines.split_clip(
            project_id="edit", timeline_id=tid, expected_revision=4,
            clip_id=c_green, split_offset_ms=1000,
        )
        v_clips = tl["spec"]["video_tracks"][0]["clips"]
        green_a_id = v_clips[1]["clip_id"]
        green_b_id = v_clips[2]["clip_id"]
        tl = w.timelines.reorder_clips(
            project_id="edit", timeline_id=tid, expected_revision=5,
            clip_ids=[green_a_id, c_red, c_blue, green_b_id],
        )
        tl = w.timelines.set_transition(
            project_id="edit", timeline_id=tid, expected_revision=6,
            clip_id=c_red, kind="fade", duration_ms=400,
        )
        # Overlay cyan badge PNG at (x=10, y=10, 120x60) during [300ms..1300ms] + WAV audio under silent segment [2600ms..4100ms]
        tl = w.timelines.add_clip(
            project_id="edit", timeline_id=tid, expected_revision=7,
            asset_id=a_png["asset_id"], track_index=1, start_ms=300, in_ms=0, out_ms=1000,
            transform=ClipTransform(scale_mode="stretch", x=10, y=10, width=120, height=60, opacity=0.9),
        )
        tl = w.timelines.add_clip(
            project_id="edit", timeline_id=tid, expected_revision=8,
            asset_id=a_wav["asset_id"], track_index=0, start_ms=2600, in_ms=0, out_ms=1500,
            is_audio_track=True, volume=0.75, fade_in_ms=150, fade_out_ms=150,
        )
        # Total expected: Green_a (0..1000) + Red (600..2600 via 400ms xfade) + Blue (2600..4100) + Green_b (4100..5100) = 5100ms
        self.assertEqual(tl["total_duration_ms"], 5100)

        w.startup()
        try:
            job = w.scheduler.submit_job(
                project_id="edit",
                task_type="timeline_render",
                payload={"timeline_id": tid, "mode": "final"},
                timeout_seconds=120.0,
            )
            await w.drain_until_idle(timeout_seconds=90.0)
            done = w.scheduler.get_job(job["job_id"])
            self.assertEqual(done["status"], "succeeded", done)
            res = done["result"]
            self.assertEqual(res["encoder"], "h264_qsv")
            self.assertEqual(res["width"], 640)
            self.assertEqual(res["height"], 360)
            self.assertEqual(res["total_duration_ms"], 5100)
            self.assertGreater(res["render_stats"].get("peak_job_memory_bytes", 0), 0)

            out_path = proj_dir / "outputs" / f"{job['job_id']}.mp4"
            self.assertTrue(out_path.is_file())
            probe = _probe_json(out_path)
            v_s = next(s for s in probe["streams"] if s["codec_type"] == "video")
            a_s = next(s for s in probe["streams"] if s["codec_type"] == "audio")
            self.assertEqual(v_s["width"], 640)
            self.assertEqual(v_s["height"], 360)
            self.assertAlmostEqual(float(v_s["duration"]), 5.1, delta=0.08)
            self.assertAlmostEqual(float(a_s["duration"]), float(v_s["duration"]), delta=0.1)

            # Frame pixel proofs:
            # t=0.2s -> Green (#008000) background, no overlay yet
            r, g, b = _sample_rgb_pixel(out_path, 0.2, 640, 360, 400, 200)
            self.assertTrue(g > 100 and r < 50 and b < 50, (r, g, b))
            # t=0.45s -> Cyan badge visible at (50, 30) while Green visible at (400, 200)
            cr, cg, cb = _sample_rgb_pixel(out_path, 0.45, 640, 360, 50, 30)
            self.assertTrue(cg > 150 and cb > 150 and cr < 80, (cr, cg, cb))
            # t=0.8s -> Crossfade midpoint between Green (0..1.0) and Red (0.6..2.6): both R and G significant
            mr, mg, mb = _sample_rgb_pixel(out_path, 0.8, 640, 360, 400, 200)
            self.assertTrue(mr > 60 and mg > 40 and mb < 50, (mr, mg, mb))
            # t=1.8s -> Pure Red clip
            rr, rg, rb = _sample_rgb_pixel(out_path, 1.8, 640, 360, 400, 200)
            self.assertTrue(rr > 150 and rg < 50 and rb < 50, (rr, rg, rb))
            # t=3.3s -> Pure Blue silent clip (with WAV music mixed in audio stream)
            br, bg, bb = _sample_rgb_pixel(out_path, 3.3, 640, 360, 400, 200)
            self.assertTrue(bb > 150 and br < 50 and bg < 50, (br, bg, bb))
            # t=4.6s -> Second split Green half (#008000)
            gr, gg, gb = _sample_rgb_pixel(out_path, 4.6, 640, 360, 400, 200)
            self.assertTrue(gg > 100 and gr < 50 and gb < 50, (gr, gg, gb))
            # Verify WAV track is audible during the silent Blue segment (2.7s..4.0s).
            vol_proc = subprocess.run(
                [FFMPEG, "-hide_banner", "-ss", "2.8", "-t", "1.0", "-i", str(out_path), "-af", "volumedetect", "-f", "null", "NUL"],
                capture_output=True, text=True, check=True,
            )
            self.assertIn("mean_volume:", vol_proc.stderr)
            mean_db = float(vol_proc.stderr.split("mean_volume:")[1].split("dB")[0].strip())
            self.assertGreater(mean_db, -30.0)
        finally:
            w.shutdown_sync()

    async def test_04_vertical_9x16_mixed_res_vfr_and_proxy_preview(self) -> None:
        data_root, w = self._new_worker("vert_vfr")
        proj_dir = data_root / "projects" / "vert"
        w.repo.create_project(project_id="vert", name="Vertical", workspace_root=proj_dir)

        a_vfr = await w.media.import_file("vert", self.clip_magenta_vfr_mp4)
        a_mkv = await w.media.import_file("vert", self.clip_yellow_mkv)
        await w.media.ensure_proxy("vert", a_vfr["asset_id"])

        tl = w.timelines.create_timeline(
            project_id="vert",
            name="Short 9x16",
            output_profile=OutputProfile(aspect_ratio="9:16", width=1080, height=1920, fps=30),
        )
        tid = tl["timeline_id"]
        tl = w.timelines.add_clip(
            project_id="vert", timeline_id=tid, expected_revision=1,
            asset_id=a_vfr["asset_id"], in_ms=0, out_ms=1500,
            transform=ClipTransform(scale_mode="fit"),
        )
        tl = w.timelines.add_clip(
            project_id="vert", timeline_id=tid, expected_revision=2,
            asset_id=a_mkv["asset_id"], in_ms=0, out_ms=1500,
            transform=ClipTransform(scale_mode="fill"),
            transition_in=TransitionSpec(kind="fade", duration_ms=300),
        )

        w.startup()
        try:
            prev_job = w.scheduler.submit_job(
                project_id="vert",
                task_type="timeline_render",
                payload={"timeline_id": tid, "mode": "preview"},
                timeout_seconds=120.0,
            )
            final_job = w.scheduler.submit_job(
                project_id="vert",
                task_type="timeline_render",
                payload={"timeline_id": tid, "mode": "final"},
                timeout_seconds=120.0,
            )
            await w.drain_until_idle(timeout_seconds=120.0)

            p_done = w.scheduler.get_job(prev_job["job_id"])
            f_done = w.scheduler.get_job(final_job["job_id"])
            self.assertEqual(p_done["status"], "succeeded", p_done)
            self.assertEqual(f_done["status"], "succeeded", f_done)

            self.assertEqual(p_done["result"]["width"], 540)
            self.assertEqual(p_done["result"]["height"], 960)
            self.assertEqual(p_done["result"]["used_proxies"], [a_vfr["asset_id"]])

            self.assertEqual(f_done["result"]["width"], 1080)
            self.assertEqual(f_done["result"]["height"], 1920)
            self.assertEqual(f_done["result"]["used_proxies"], [])

            f_out = proj_dir / "outputs" / f"{final_job['job_id']}.mp4"
            probe = _probe_json(f_out)
            v_s = next(s for s in probe["streams"] if s["codec_type"] == "video")
            self.assertEqual(v_s["width"], 1080)
            self.assertEqual(v_s["height"], 1920)
            self.assertEqual(v_s["avg_frame_rate"], "30/1")
            # At t=0.4s ("fit" mode): center is Magenta, top bar (y=40) is Black pad.
            cr, cg, cb = _sample_rgb_pixel(f_out, 0.4, 1080, 1920, 540, 960)
            self.assertTrue(cr > 150 and cb > 150 and cg < 60, (cr, cg, cb))
            tr, tg, tb = _sample_rgb_pixel(f_out, 0.4, 1080, 1920, 540, 40)
            self.assertTrue(tr < 25 and tg < 25 and tb < 25, (tr, tg, tb))
            # At t=2.0s ("fill" mode): top area is filled with Yellow!
            yr, yg, yb = _sample_rgb_pixel(f_out, 2.0, 1080, 1920, 540, 40)
            self.assertTrue(yr > 150 and yg > 150 and yb < 60, (yr, yg, yb))
        finally:
            w.shutdown_sync()

    async def test_05_1080p_qsv_and_controlled_cpu_fallback(self) -> None:
        data_root, w = self._new_worker("hd1080")
        w.repo.create_project(project_id="hd", name="FullHD", workspace_root=data_root / "projects" / "hd")
        a1 = await w.media.import_file("hd", self.clip_1080p_a)
        a2 = await w.media.import_file("hd", self.clip_1080p_b)

        tl = w.timelines.create_timeline(
            project_id="hd",
            name="1080p Master",
            output_profile=OutputProfile(aspect_ratio="16:9", width=1920, height=1080, fps=30),
        )
        tid = tl["timeline_id"]
        tl = w.timelines.add_clip(
            project_id="hd", timeline_id=tid, expected_revision=1,
            asset_id=a1["asset_id"], in_ms=0, out_ms=2000,
        )
        tl = w.timelines.add_clip(
            project_id="hd", timeline_id=tid, expected_revision=2,
            asset_id=a2["asset_id"], in_ms=0, out_ms=2000,
            transition_in=TransitionSpec(kind="fade", duration_ms=500),
        )

        w.startup()
        try:
            qsv_job = w.scheduler.submit_job(
                project_id="hd",
                task_type="timeline_render",
                payload={"timeline_id": tid, "mode": "final"},
                timeout_seconds=180.0,
            )
            await w.drain_until_idle(timeout_seconds=150.0)
            qsv_done = w.scheduler.get_job(qsv_job["job_id"])
            self.assertEqual(qsv_done["status"], "succeeded", qsv_done)
            self.assertEqual(qsv_done["result"]["encoder"], "h264_qsv")
            self.assertEqual(qsv_done["result"]["width"], 1920)
            self.assertEqual(qsv_done["result"]["height"], 1080)

            # Verify controlled libx264 fallback on QSV TASK_FAILED.
            orig_encode_tl = w.media.encode_timeline
            encoders_attempted: list[str] = []

            async def _fail_qsv(input_files, plan, dest, cancel, *, on_progress=None, stats=None):
                encoders_attempted.append(plan.encoder)
                if plan.encoder == "h264_qsv":
                    raise WorkerError(WorkerFailure.TASK_FAILED)
                await orig_encode_tl(input_files, plan, dest, cancel, on_progress=on_progress, stats=stats)

            w.media.encode_timeline = _fail_qsv
            cpu_job = w.scheduler.submit_job(
                project_id="hd",
                task_type="timeline_render",
                payload={"timeline_id": tid, "mode": "final"},
                timeout_seconds=180.0,
            )
            await w.drain_until_idle(timeout_seconds=150.0)
            cpu_done = w.scheduler.get_job(cpu_job["job_id"])
            self.assertEqual(cpu_done["status"], "succeeded", cpu_done)
            self.assertEqual(encoders_attempted, ["h264_qsv", "libx264"])
            self.assertEqual(cpu_done["result"]["encoder"], "libx264")
            self.assertTrue(
                any(e["message"] == "hardware_encode_failed_cpu_retry" for e in cpu_done["events"])
            )
        finally:
            w.shutdown_sync()

    async def test_06_timeline_crash_recovery_and_cancellation(self) -> None:
        data_root, w = self._new_worker("tl_recover")
        proj_dir = data_root / "projects" / "rec"
        w.repo.create_project(project_id="rec", name="Recover", workspace_root=proj_dir)
        a_r = await w.media.import_file("rec", self.clip_red_mp4)
        tl = w.timelines.create_timeline(project_id="rec", name="RecTL")
        tl = w.timelines.add_clip(
            project_id="rec", timeline_id=tl["timeline_id"], expected_revision=1,
            asset_id=a_r["asset_id"], in_ms=0, out_ms=1500,
        )

        # 1) Validated timeline export_intent commits atomically on worker restart without re-rendering.
        job = w.scheduler.submit_job(
            project_id="rec",
            task_type="timeline_render",
            payload={"timeline_id": tl["timeline_id"], "mode": "final"},
        )
        job_id = job["job_id"]
        stage_id = secrets.token_hex(16)
        outputs_dir = proj_dir / "outputs"
        outputs_dir.mkdir(parents=True, exist_ok=True)
        stage_path = outputs_dir / f"{stage_id}.part"
        shutil.copy2(self.clip_red_mp4, stage_path)
        stage_bytes = stage_path.read_bytes()
        stage_sha = hashlib.sha256(stage_bytes).hexdigest()
        with locked_reader(stage_path) as fh:
            stage_fid = identity(fh)
        res_payload = {
            "artifact_id": f"art-{stage_id}",
            "artifact_kind": "timeline_final",
            "timeline_id": tl["timeline_id"],
            "timeline_revision": tl["revision"],
            "timeline_spec_sha256": tl["spec_sha256"],
            "mode": "final",
            "encoder": "h264_qsv",
            "sha256": stage_sha,
            "streams": [],
        }
        with w.db.write_transaction() as conn:
            conn.execute("UPDATE jobs SET status='running', attempt_count=1 WHERE job_id=?", (job_id,))
            conn.execute(
                "INSERT INTO job_attempts (job_id, attempt_number, worker_id, status, started_at) VALUES (?, 1, 'dead', 'running', '2026-12-07T00:00:00+00:00')",
                (job_id,),
            )
            conn.execute(
                "INSERT INTO export_intents (job_id, stage_id, file_identity, state, result_json, size_bytes) VALUES (?, ?, ?, 'validated', ?, ?)",
                (job_id, stage_id, stage_fid, json.dumps(res_payload), len(stage_bytes)),
            )
        w.shutdown_sync()

        w_rec = LeafRayWorker(data_root=data_root, db_path=w.db_path)
        w_rec.startup()
        try:
            recovered_job = w_rec.scheduler.get_job(job_id)
            self.assertEqual(recovered_job["status"], "succeeded")
            final_file = outputs_dir / f"{job_id}.mp4"
            self.assertTrue(final_file.is_file())
            self.assertFalse(stage_path.exists())
            proj = w_rec.repo.get_project("rec")
            self.assertEqual(proj["artifacts"][0]["kind"], "timeline_final")

            # 2) Pre-queued/in-flight cancellation during render deletes .part & cleans intent.
            grant = w_rec.permissions.issue_grant(
                client_id="cancel-cli", project_id="rec", scopes=["job:cancel"], ttl_seconds=60
            )
            slow_job = w_rec.scheduler.submit_job(
                project_id="rec",
                task_type="timeline_render",
                payload={"timeline_id": tl["timeline_id"], "mode": "final"},
                timeout_seconds=120.0,
            )

            async def _cancel_mid_render():
                for _ in range(80):
                    st = w_rec.scheduler.get_job(slow_job["job_id"])
                    if st["status"] == "running" and list(outputs_dir.glob("*.part")):
                        w_rec.client_cancel_job(
                            grant_id=grant["grant_id"], token=grant["token"],
                            project_id="rec", job_id=slow_job["job_id"],
                        )
                        return
                    await asyncio.sleep(0.05)
                raise AssertionError("timeline_render did not enter running state in time")

            await asyncio.gather(
                w_rec.drain_until_idle(timeout_seconds=60.0),
                _cancel_mid_render(),
            )
            cancelled = w_rec.scheduler.get_job(slow_job["job_id"])
            self.assertEqual(cancelled["status"], "cancelled")
            self.assertEqual(list(outputs_dir.glob("*.part")), [])
        finally:
            w_rec.shutdown_sync()

    async def test_07_cli_ipc_endpoint_defaults_and_mcp_timeline_visibility(self) -> None:
        data_root = Path(self.temp_ctx.name) / "cli_ipc_mcp"
        data_root.mkdir(parents=True, exist_ok=True)

        def _cli_sync(*argv: str) -> dict:
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = worker_cli.main(["--data-root", str(data_root), *argv])
            self.assertEqual(rc, 0)
            return json.loads(buf.getvalue())

        async def _cli(*argv: str) -> dict:
            return await anyio.to_thread.run_sync(_cli_sync, *argv)

        await _cli("create-project", "--project-id", "ops", "--name", "Ops")
        imp = await _cli("import-media", "--project-id", "ops", "--source", str(self.clip_red_mp4))
        self.assertEqual(len((await _cli("list-media", "--project-id", "ops"))["assets"]), 1)
        prx = await _cli("generate-proxy", "--project-id", "ops", "--asset-id", imp["asset_id"])
        self.assertEqual(prx["height"], 540)

        tl = await _cli("timeline-create", "--project-id", "ops", "--name", "CLI Edit", "--aspect-ratio", "16:9")
        tl = await _cli(
            "timeline-add-clip",
            "--project-id", "ops",
            "--timeline-id", tl["timeline_id"],
            "--expected-revision", "1",
            "--asset-id", imp["asset_id"],
            "--in-ms", "0",
            "--out-ms", "1500",
        )
        ren = await _cli(
            "render-timeline",
            "--project-id", "ops",
            "--timeline-id", tl["timeline_id"],
            "--mode", "preview",
            "--wait",
        )
        self.assertEqual(ren["status"], "succeeded")
        self.assertEqual(ren["result"]["mode"], "preview")
        self.assertEqual(ren["result"]["used_proxies"], [imp["asset_id"]])
        self.assertEqual((await _cli("job-status", "--job-id", ren["job_id"]))["status"], "succeeded")

        # Start IPC pipe + write endpoint descriptor -> verify default challenge auth & MCP read-only timeline tools.
        w = LeafRayWorker(data_root=data_root)
        pipe_name = rf"\\.\pipe\leafray_stage01_{secrets.token_hex(4)}"
        ep_file = data_root / "projects" / "worker_endpoint.json"
        grant_file = data_root / "projects" / "mcp_grant.json"
        grant = w.permissions.issue_grant(
            client_id="mcp-ro", project_id="ops", scopes=["project:read", "job:read"], ttl_seconds=600
        )
        grant_file.write_text(
            json.dumps({"grant_id": grant["grant_id"], "token": grant["token"]}), encoding="utf-8"
        )

        w.startup()
        srv = WorkerPipeServer(w, pipe_name)
        srv.start()
        write_endpoint_descriptor(
            ep_file, pipe_name=pipe_name, pid=os.getpid(), server_auth_key=srv.server_auth_key
        )
        try:
            cli_ep = await anyio.to_thread.run_sync(WorkerPipeClient.from_endpoint_file, ep_file)
            tl_res = await anyio.to_thread.run_sync(
                cli_ep.call,
                "timeline_list",
                {"grant_id": grant["grant_id"], "token": grant["token"], "project_id": "ops"},
            )
            self.assertEqual(len(tl_res["timelines"]), 1)
            self.assertEqual(tl_res["timelines"][0]["total_duration_ms"], 1500)

            # Raw IPC cannot trigger timeline_render directly.
            with self.assertRaises(WorkerError) as denied_err:
                await anyio.to_thread.run_sync(
                    cli_ep.call,
                    "job_submit",
                    {
                        "grant_id": grant["grant_id"],
                        "token": grant["token"],
                        "project_id": "ops",
                        "task_type": "timeline_render",
                        "payload": {"timeline_id": tl["timeline_id"], "mode": "final"},
                    },
                )
            self.assertEqual(denied_err.exception.failure, WorkerFailure.DENIED)

            # Wrong challenge key fails cleanly.
            bad_cli = WorkerPipeClient(pipe_name, expected_server_pid=os.getpid(), server_auth_key=b"\x01" * 32)
            with self.assertRaises(WorkerError) as auth_err:
                await anyio.to_thread.run_sync(bad_cli.call, "worker_health", {})
            self.assertEqual(auth_err.exception.failure, WorkerFailure.UNAUTHORIZED)

            # Read-only MCP connects using --worker-endpoint-file defaults cleanly.
            repo_root = Path(__file__).resolve().parent.parent
            fixture_root = data_root / "mcp_fixture"
            fixture_root.mkdir(parents=True, exist_ok=True)
            fixture_file = generate_fixture(fixture_root)
            fixture_sha = hashlib.sha256(fixture_file.read_bytes()).hexdigest()
            params = StdioServerParameters(
                command=sys.executable,
                args=[
                    "-E", "-s", "-B",
                    str(repo_root / "leafray_mcp_server.py"),
                    "--project-root", str(fixture_root),
                    "--fixture-sha256", fixture_sha,
                    "--ffprobe", FFPROBE,
                    "--worker-pipe", pipe_name,
                    "--worker-grant-file", str(grant_file),
                    "--worker-endpoint-file", str(ep_file),
                ],
                cwd=str(repo_root),
            )
            async with stdio_client(params) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    listed_tools = {t.name for t in (await session.list_tools()).tools}
                    self.assertIn("leafray_timeline_list", listed_tools)
                    self.assertIn("leafray_timeline_status", listed_tools)
                    mcp_tl = await session.call_tool("leafray_timeline_status", {"project_id": "ops", "timeline_id": tl["timeline_id"]})
                    sc = mcp_tl.structuredContent
                    self.assertIsNotNone(sc)
                    self.assertEqual(sc["timeline_id"], tl["timeline_id"])
                    self.assertEqual(sc["clip_count"], 1)
        finally:
            srv.stop()
            w.shutdown_sync()
