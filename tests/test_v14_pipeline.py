import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from leafray_worker.studio_segments import concat_segments, plan_segments, qsv_runtime_error, stream_signature


class SegmentPlanTests(unittest.TestCase):
    def setUp(self):
        self.shots = [
            {"id": str(i), "source_path": str(i), "source_in_s": 0, "source_out_s": 1,
             "timeline_start_s": i, "timeline_end_s": i + 1}
            for i in range(3)
        ]
        self.source_hashes = {str(i): f"hash-{i}" for i in range(3)}

    def keys(self, layers=(), **settings):
        return [
            segment.key for segment in plan_segments(
                self.shots, list(layers), 72, 24, self.source_hashes.__getitem__,
                {"vfx": {}, **settings}, {"palette": {"ink": "#fff"}},
            )
        ]

    def test_trim_effect_overlay_and_global_grade_invalidation(self):
        baseline = self.keys()
        self.shots[1]["audio_offset"] = {"keep_source_audio": True}
        self.assertEqual(self.keys(), baseline)
        self.shots[1]["source_out_s"] = 0.75
        self.shots[1]["vfx_effects"] = {"volumetric_shafts": 0.1}
        self.assertEqual([i for i, key in enumerate(self.keys()) if key != baseline[i]], [1])
        self.shots[1]["source_out_s"] = 1
        self.shots[1].pop("vfx_effects")
        self.shots[1]["grade_override"] = {"exposure": 0.2}
        self.assertEqual([i for i, key in enumerate(self.keys()) if key != baseline[i]], [1])
        self.shots[1].pop("grade_override")
        overlay = {"id": "title", "start_s": 1.1, "end_s": 1.8, "z_layer": "foreground_overlay"}
        self.assertEqual([i for i, key in enumerate(self.keys([overlay])) if key != baseline[i]], [1])
        self.assertTrue(all(a != b for a, b in zip(self.keys(grade={"exposure": 0.25}), baseline)))

    def test_transition_depends_on_previous_camera_but_not_previous_grade(self):
        self.shots[1]["transition_in"] = {"type": "cross_dissolve", "duration_s": 0.2}
        baseline = self.keys()
        self.shots[0]["grade_override"] = {"exposure": 1}
        self.assertEqual(self.keys()[1:], baseline[1:])
        self.source_hashes["0"] = "changed"
        keys = self.keys()
        self.assertNotEqual(keys[1], baseline[1])
        self.assertEqual(keys[2], baseline[2])

    def test_qsv_error_detection_distinguishes_mux_and_device_failure(self):
        self.assertTrue(qsv_runtime_error(b"[h264_qsv @ 0123] Error initializing an MFX session"))
        self.assertFalse(qsv_runtime_error(b"[vost#0:0/h264_qsv @ 123] Error submitting packet to muxer"))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools unavailable")
    def test_concat_copy_preserves_uneven_segments_on_frame_grid(self):
        ffmpeg = shutil.which("ffmpeg")
        ffprobe = shutil.which("ffprobe")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            entries = []
            for count in (5, 17, 9):
                path = root / f"{count}.mp4"
                subprocess.run(
                    [ffmpeg, "-n", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=128x128:r=24",
                     "-frames:v", str(count), "-c:v", "libx264", "-bf", "0", "-profile:v", "high",
                     "-video_track_timescale", "24", str(path)],
                    check=True, timeout=30,
                )
                entries.append((path, stream_signature(path, ffprobe, {})))
            output = root / "stitched.mp4"
            concat_segments(root, entries, output, width=128, height=128, fps=24,
                            ffmpeg=ffmpeg, kwargs={})
            result = subprocess.run(
                [ffprobe, "-v", "error", "-show_packets", "-select_streams", "v:0",
                 "-show_entries", "packet=pts", "-of", "json", str(output)],
                check=True, capture_output=True, timeout=30,
            )
            self.assertEqual([int(packet["pts"]) for packet in json.loads(result.stdout)["packets"]], list(range(31)))


@unittest.skipUnless(importlib.util.find_spec("win32api"), "requires the installed desktop worker runtime")
class ProductionTelemetryTests(unittest.TestCase):
    def test_stage_boundaries_and_windows_memory_sampling(self):
        from leafray_worker.production_telemetry import ProductionTelemetry

        monitor = ProductionTelemetry()
        try:
            for stage in range(1, 5):
                monitor.advance(stage)
            receipt = monitor.snapshot(published=True)
        finally:
            monitor.close()
        self.assertTrue(receipt["includes_local_publication"])
        self.assertEqual(tuple(receipt["stages"]), monitor.STAGES)
        self.assertTrue(all(stage["wall_seconds"] >= 0 for stage in receipt["stages"].values()))
        scouting = receipt["stages"]["scouting_and_asr"]
        self.assertGreater(scouting["peak_rss_bytes"], 0)
        self.assertGreater(scouting["peak_commit_bytes"], 0)


@unittest.skipUnless(importlib.util.find_spec("cv2"), "requires the installed Pro Studio Python runtime")
class CompositionCacheTests(unittest.TestCase):
    def test_revision_renders_only_changed_shot_and_skips_unneeded_matte(self):
        from leafray_stack.pro_studio.composition_engine import render_composition
        from leafray_stack.engines.python import resolve_ffmpeg

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.mp4"
            subprocess.run(
                [resolve_ffmpeg(), "-n", "-v", "error", "-f", "lavfi",
                 "-i", "testsrc2=s=360x360:r=24", "-t", "2", "-c:v", "libx264", str(source)],
                check=True, timeout=30,
            )
            comp = {
                "meta": {"id": "test", "title": "Synthetic", "production_type": "editorial",
                         "version": "initial", "width": 360, "height": 360, "fps": 24,
                         "duration_s": 2, "output_path": str(root / "initial.mp4")},
                "creative_concept": {"theme": "Synthetic", "brand_or_subject": "Fixture",
                                     "hook_strategy": "Cut", "narrative_arc": [], "mood": "Neutral"},
                "design_system": {
                    "palette": {key: "#000000" for key in ("primary", "secondary", "accent", "surface", "ink")},
                    "typography": {"display_font": "Arial", "body_font": "Arial"},
                },
                "timeline": {"shots": [
                    {"id": str(i), "source_path": str(source), "source_in_s": i, "source_out_s": i + 1,
                     "timeline_start_s": i, "timeline_end_s": i + 1}
                    for i in range(2)
                ]},
                "vfx_compositing": {"enabled": True, "segmentation": {"model_path": "unused.tflite"}},
                "color_grading": {"preset": "neutral"},
                "audio_design": {"master_lufs": -14, "music_bed": {"style": "none"}},
            }
            path = root / "composition.json"
            path.write_text(json.dumps(comp), encoding="utf-8")
            initial = render_composition(path, work_root=root / "work")
            self.assertEqual(initial["segment_cache"]["misses"], 2)
            comp["meta"].update(version="final", output_path=str(root / "final.mp4"))
            comp["timeline"]["shots"][1]["source_in_s"] = 1.25
            path.write_text(json.dumps(comp), encoding="utf-8")
            revised = render_composition(path, work_root=root / "work")
            self.assertEqual(revised["encoder"], "libx264")
            self.assertEqual(revised["segment_cache"]["hits"], 1)
            self.assertEqual(revised["active_frames"], {
                "rendered": 24, "matte": 0, "graphics_by_pass": {}, "browser_passes_started": [],
            })
