"""Assignment 05 verification tests: expanded V2 composition, creative programming, evaluation, and security."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pydantic import ValidationError

from leafray_worker.composition import (
    Animation,
    Canvas,
    CompositionSpec,
    EffectSpec,
    Layer,
    PositionKey,
    ScaleKey,
    SignedKey,
    SoundClip,
    SoundTrack,
    SubComposition,
    TransitionInSpec,
    VisualClip,
)
from leafray_worker.composition_render import curve
from leafray_worker.local_files import DATA_ROOT
from leafray_worker.production import ProductionRequest, submit_production
from leafray_worker.worker import LeafRayWorker
from test_assignment01 import _probe_json, _run_ffmpeg, _sample_rgb_pixel


TEMP_BASE = DATA_ROOT / "temp"


class ExpandedV2CompositionTests(unittest.IsolatedAsyncioTestCase):
    def test_nested_subcomp_cycle_rejection_and_bezier_curves(self):
        with self.assertRaises(ValidationError):
            CompositionSpec.model_validate({
                "video_tracks": [{"track_id": "v1", "clips": [
                    {"clip_id": "nested", "sub_composition_id": "loop_a", "start_frame": 0, "frame_count": 30},
                ]}],
                "sub_compositions": {
                    "loop_a": {
                        "comp_id": "loop_a",
                        "clips": [{"clip_id": "selfref", "sub_composition_id": "loop_a", "start_frame": 0, "frame_count": 30}],
                    }
                },
            })

        expr_bez = curve(
            [
                PositionKey(frame=0, x=0.1, y=0.5, interpolation="cubic_bezier", bezier=(0.22, 1.0, 0.36, 1.0)),
                PositionKey(frame=30, x=0.9, y=0.5),
            ],
            "x",
            0.5,
            "n",
        )
        self.assertIn("pow(", expr_bez)
        expr_spr = curve(
            [
                ScaleKey(frame=0, value=0.5, interpolation="spring_overshoot"),
                ScaleKey(frame=20, value=1.0),
            ],
            "value",
            1.0,
            "n",
        )
        self.assertIn("exp(-5", expr_spr)

    async def test_v2_nested_subcomp_blend_effects_xfade_lut_and_sidechain_audio(self):
        TEMP_BASE.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=TEMP_BASE, prefix="ag05-v2-") as directory:
            root = Path(directory)
            src_a = root / "src_a.mp4"
            src_b = root / "src_b.mp4"
            music = root / "music.wav"
            _run_ffmpeg(
                "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=3",
                "-f", "lavfi", "-i", "sine=f=440:r=48000:d=3",
                "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                "-c:v", "libx264", "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709",
                "-pix_fmt", "yuv420p", "-c:a", "aac", str(src_a),
            )
            _run_ffmpeg(
                "-f", "lavfi", "-i", "smptebars=s=640x360:r=30:d=3",
                "-f", "lavfi", "-i", "sine=f=660:r=48000:d=3",
                "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                "-c:v", "libx264", "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709",
                "-pix_fmt", "yuv420p", "-c:a", "aac", str(src_b),
            )
            _run_ffmpeg(
                "-f", "lavfi", "-i", "sine=f=220:r=48000:d=4",
                "-c:a", "pcm_s16le", str(music),
            )

            worker = LeafRayWorker(data_root=root / "data")
            worker.repo.create_project(
                project_id="v2proj", name="V2 Expressive", workspace_root=worker.data_root / "projects" / "v2proj",
            )
            a_id = (await worker.media.import_file("v2proj", src_a))["asset_id"]
            b_id = (await worker.media.import_file("v2proj", src_b))["asset_id"]
            m_id = (await worker.media.import_file("v2proj", music))["asset_id"]

            spec = CompositionSpec.model_validate({
                "output": {"width": 640, "height": 360, "prefer_qsv": False, "color_look": "ag02.luxury-warm-editorial.v1"},
                "sub_compositions": {
                    "badge_comp": {
                        "comp_id": "badge_comp",
                        "width": 320,
                        "height": 180,
                        "clips": [
                            {
                                "clip_id": "badge_bg",
                                "start_frame": 0,
                                "frame_count": 45,
                                "graphic": {"shape": "rounded_rect", "fill": "14284b", "corner_radius": 0.2},
                                "transform": {"x": 0.5, "y": 0.5, "box_width": 0.85, "box_height": 0.7, "opacity": 0.88},
                            },
                            {
                                "clip_id": "badge_ring",
                                "start_frame": 5,
                                "frame_count": 40,
                                "graphic": {"shape": "ring", "fill": "ff8800", "thickness": 0.18},
                                "transform": {"x": 0.25, "y": 0.5, "box_width": 0.35, "box_height": 0.55},
                                "animation": {
                                    "scale": [
                                        {"frame": 0, "value": 0.4, "interpolation": "spring_overshoot"},
                                        {"frame": 18, "value": 1.0},
                                    ],
                                },
                            },
                        ],
                    }
                },
                "video_tracks": [
                    {
                        "track_id": "base",
                        "clips": [
                            {
                                "clip_id": "shot_a",
                                "asset_id": a_id,
                                "start_frame": 0,
                                "source_frame": 0,
                                "frame_count": 60,
                                "effects": [
                                    {"kind": "grain", "intensity": 0.25},
                                    {"kind": "color_balance", "intensity": 0.4, "params": {"rs": 0.04, "bs": -0.03}},
                                ],
                                "animation": {
                                    "exposure": [
                                        {"frame": 0, "value": -0.05, "interpolation": "ease_out"},
                                        {"frame": 30, "value": 0.02},
                                    ]
                                },
                            },
                            {
                                "clip_id": "shot_b",
                                "asset_id": b_id,
                                "start_frame": 48,
                                "source_frame": 0,
                                "frame_count": 42,
                                "transition_in": {"kind": "smoothleft", "duration_frames": 12},
                                "effects": [{"kind": "sharpen", "intensity": 0.25}],
                            },
                        ],
                    },
                    {
                        "track_id": "gfx",
                        "clips": [
                            {
                                "clip_id": "nested_badge",
                                "sub_composition_id": "badge_comp",
                                "start_frame": 10,
                                "frame_count": 50,
                                "transform": {"x": 0.24, "y": 0.78, "box_width": 0.36, "box_height": 0.22},
                            },
                            {
                                "clip_id": "glow_scrim",
                                "start_frame": 20,
                                "frame_count": 36,
                                "graphic": {"shape": "gradient_scrim", "fill": "335599", "fill2": "000000", "opacity2": 0.0},
                                "blend_mode": "screen",
                                "transform": {"x": 0.5, "y": 0.85, "box_width": 0.9, "box_height": 0.24, "opacity": 0.45},
                                "animation": {
                                    "position": [
                                        {"frame": 0, "x": 0.3, "y": 0.85, "interpolation": "cubic_bezier", "bezier": (0.22, 1.0, 0.36, 1.0)},
                                        {"frame": 24, "x": 0.5, "y": 0.85},
                                    ]
                                },
                            },
                        ],
                    },
                ],
                "audio_tracks": [
                    {
                        "track_id": "dial",
                        "clips": [
                            {
                                "clip_id": "voice_a",
                                "asset_id": a_id,
                                "start_sample": 0,
                                "source_sample": 0,
                                "sample_count": 72_000,
                                "volume": 0.9,
                                "bus_role": "dialogue",
                                "highpass_hz": 85,
                                "fade_in_ms": 60,
                            }
                        ],
                    },
                    {
                        "track_id": "bed",
                        "clips": [
                            {
                                "clip_id": "music_bed",
                                "asset_id": m_id,
                                "start_sample": 0,
                                "source_sample": 0,
                                "sample_count": 144_000,
                                "volume": 0.35,
                                "bus_role": "music",
                                "duck_under_dialogue_db": -6.0,
                                "fade_out_ms": 200,
                            }
                        ],
                    },
                ],
            })
            decisions = [
                {"clip_id": "shot_a", "purpose": "Open with pattern scene"},
                {"clip_id": "shot_b", "purpose": "Smooth wipe transition to color bars"},
                {"clip_id": "nested_badge", "purpose": "Nested rounded badge + spring ring"},
                {"clip_id": "glow_scrim", "purpose": "Screen-blended bezier gradient scrim"},
                {"clip_id": "voice_a", "purpose": "Dialogue stem driving sidechain"},
                {"clip_id": "music_bed", "purpose": "Ducked music underscore"},
            ]
            req = ProductionRequest.model_validate({
                "asset_ids": [a_id, b_id, m_id],
                "prefer_qsv": False,
                "intent": {"render_quality_preset": "preview", "aspect_ratio": "16:9"},
                "program": {
                    "schema_version": "2.0",
                    "creative_concept": "Expanded V2 compositing & multibus test",
                    "composition": spec.model_dump(mode="json"),
                    "decisions": decisions,
                },
            })
            job = submit_production(worker, "v2proj", req, "v2-expanded-render")
            worker.startup()
            try:
                await worker.drain_until_idle(timeout_seconds=120)
            finally:
                worker.shutdown_sync()

            done = worker.scheduler.get_job(job["job_id"])
            self.assertEqual(done["status"], "succeeded", done)
            res = done["result"]
            self.assertEqual(int(res["streams"][0]["nb_read_frames"]), 90)
            self.assertIn("sub_compositions", res["executed_program"])
            self.assertTrue(res["acceptance"]["operator_authority_retained"])
            self.assertEqual(res["acceptance"]["operator_acceptance"], "pending_operator_review")
            movie = Path(worker.media.resolve_artifact_path("v2proj", res["artifact_id"])["path"])
            self.assertTrue(movie.is_file() and movie.stat().st_size > 15_000)
            # Sample badge region while badge_comp is active
            rgb_badge = _sample_rgb_pixel(movie, 0.7, 640, 360, round(640 * 0.24), round(360 * 0.78))
            self.assertGreater(max(rgb_badge), 30)


if __name__ == "__main__":
    unittest.main()
