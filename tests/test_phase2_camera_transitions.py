"""Phase 2 unit tests: Subject-anchored camera rig, motivated transitions, and segment caching."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from leafray_stack.engines.python import resolve_ffmpeg
from leafray_stack.pro_studio.camera_rig import (
    OneEuroFilter2D,
    apply_directional_luma_wipe_bgr,
    apply_film_halation_glow_bgr,
    build_camera_transition_report,
    clamp_affine_inside_bounds,
    compute_camera_state,
    configure_camera_rig,
    optical_flow_vectors_match,
    plan_motivated_transitions,
    resolve_zoom_cap,
    smooth_pivot_track,
)
from leafray_stack.pro_studio.composition_engine import (
    apply_camera_transform,
    render_composition,
)
from leafray_stack.pro_studio.pro_director import SourceAnalysis, _compile_blueprint_to_composition
from leafray_worker.studio_segments import plan_segments


class PhaseTwoCameraRigTests(unittest.TestCase):
    def test_one_euro_pivot_smoothing_reduces_jitter_and_tracks_step(self):
        rng = np.random.default_rng(42)
        raw_points = []
        for i in range(40):
            t_s = i * 0.04
            true_x = 0.35 if i < 20 else 0.65
            true_y = 0.42 if i < 20 else 0.56
            raw_points.append({
                "t": t_s,
                "x": true_x + float(rng.normal(0.0, 0.035)),
                "y": true_y + float(rng.normal(0.0, 0.035)),
                "source": "face",
            })
        smoothed = smooth_pivot_track(raw_points, min_cutoff=1.0, beta=0.02)
        self.assertEqual(len(smoothed), len(raw_points))
        raw_diffs = [abs(raw_points[i]["x"] - raw_points[i - 1]["x"]) for i in range(1, 20)]
        smooth_diffs = [abs(smoothed[i]["x"] - smoothed[i - 1]["x"]) for i in range(1, 20)]
        self.assertLess(np.mean(smooth_diffs), np.mean(raw_diffs) * 0.55)
        self.assertGreater(smoothed[-1]["x"], 0.58)
        self.assertGreater(smoothed[-1]["y"], 0.50)

        filt = OneEuroFilter2D(min_cutoff=1.0, beta=0.02)
        p0 = filt.filter(0.5, 0.5, 0.0)
        p1 = filt.filter(0.55, 0.45, 0.04)
        self.assertEqual(p0, (0.5, 0.5))
        self.assertLess(abs(p1[0] - 0.5), 0.05)

    def test_1080p_zoom_cap_cas_trigger_and_black_edge_clamp(self):
        cap_1080 = resolve_zoom_cap(1920, 1080, 1920, 1080)
        self.assertGreaterEqual(cap_1080, 1.12)
        self.assertLessEqual(cap_1080, 1.18)
        cap_4k = resolve_zoom_cap(3840, 2160, 1920, 1080)
        self.assertGreater(cap_4k, 1.30)

        # Verify 1080p zoom cap + CAS sharpening trigger when zoom > 1.10x
        frame = np.full((180, 320, 3), 80, dtype=np.uint8)
        cv2.rectangle(frame, (80, 40), (240, 140), (210, 180, 140), -1)
        cam = {
            "move_type": "snap_punch_in",
            "start_scale": 1.0,
            "end_scale": 1.40,  # Exceeds 1080p cap; must clamp
            "source_width": 1920,
            "source_height": 1080,
            "subject_anchor_xy": [0.05, 0.05],  # Extreme corner to test black-edge clamp
            "rotation_deg_start": 2.5,
            "rotation_deg_end": 2.5,
            "fps": 24.0,
            "duration_s": 2.0,
        }
        state = compute_camera_state(cam, 0.8, 1.6, 1.6, frame_w=320, frame_h=180)
        self.assertLessEqual(state["scale"], 1.18)
        self.assertGreater(state["scale"], 1.10)

        # Verify clamp_affine_inside_bounds never projects output pixels outside source frame
        mat, clamped_s, cx, cy = clamp_affine_inside_bounds(320, 180, state["scale"], 140.0, -120.0, 2.5)
        black_check = cv2.warpAffine(frame, mat, (320, 180), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
        self.assertGreater(int(black_check.min()), 0)

        with patch("leafray_stack.pro_studio.super_res.apply_cas_sharpen", side_effect=lambda img, cas_strength=0.24: img) as cas_mock:
            out = apply_camera_transform(frame, cam, 0.8, 1.6, local_t=1.6)
            self.assertEqual(out.shape, frame.shape)
            cas_mock.assert_called_once()

    def test_handheld_flow_suppression_dolly_guard_and_alternation(self):
        sources = {
            "handheld.mp4": SourceAnalysis(
                "c0", "handheld.mp4", "video", 4.0, 1920, 1080, 24.0, False,
                optical_flow_summary={"handheld_strong": True, "dolly_direction": "none", "dominant_pan_vec": [0.0, 0.0]},
            ),
            "dolly_out.mp4": SourceAnalysis(
                "c1", "dolly_out.mp4", "video", 4.0, 1920, 1080, 24.0, False,
                optical_flow_summary={"handheld_strong": False, "dolly_direction": "pull_out", "dominant_pan_vec": [0.0, 0.0]},
            ),
            "steady_a.mp4": SourceAnalysis(
                "c2", "steady_a.mp4", "video", 4.0, 1920, 1080, 24.0, False,
                optical_flow_summary={"handheld_strong": False, "dolly_direction": "none", "dominant_pan_vec": [0.0, 0.0]},
            ),
            "steady_b.mp4": SourceAnalysis(
                "c3", "steady_b.mp4", "video", 4.0, 1920, 1080, 24.0, False,
                optical_flow_summary={"handheld_strong": False, "dolly_direction": "none", "dominant_pan_vec": [0.0, 0.0]},
            ),
        }
        shots = [
            {"id": "s0", "role": "hook", "source_path": "handheld.mp4", "source_in_s": 0.0, "source_out_s": 2.5, "timeline_start_s": 0.0, "timeline_end_s": 2.5, "camera": {"handheld_amp": 0.002, "shake_intensity": 0.2}},
            {"id": "s1", "role": "climax", "source_path": "dolly_out.mp4", "source_in_s": 0.0, "source_out_s": 2.5, "timeline_start_s": 2.5, "timeline_end_s": 5.0, "camera": {"move_type": "snap_punch_in"}},
            {"id": "s2", "role": "process", "source_path": "steady_a.mp4", "source_in_s": 0.0, "source_out_s": 2.5, "timeline_start_s": 5.0, "timeline_end_s": 7.5},
            {"id": "s3", "role": "craft", "source_path": "steady_b.mp4", "source_in_s": 0.0, "source_out_s": 2.5, "timeline_start_s": 7.5, "timeline_end_s": 10.0},
        ]
        configure_camera_rig(shots, sources, target_w=1920, target_h=1080, fps=24.0)
        # Handheld shot locked off with zero synthetic shake
        self.assertEqual(shots[0]["camera"]["move_type"], "locked_off")
        self.assertEqual(shots[0]["camera"]["suppression_reason"], "handheld_optical_flow")
        self.assertEqual(shots[0]["camera"]["shake_intensity"], 0.0)
        self.assertEqual(shots[0]["camera"]["handheld_amp"], 0.0)
        # Pull-out footage must not receive synthetic push-in
        self.assertEqual(shots[1]["camera"]["move_type"], "context_pull_out")
        self.assertTrue(shots[1]["camera"]["dolly_guard_applied"])
        # Moving/locked-off alternation ensures pacing breathes across consecutive steady shots
        self.assertIn("locked_off", [s["camera"]["move_type"] for s in shots[2:]])


class PhaseTwoMotivatedTransitionTests(unittest.TestCase):
    def test_optical_flow_matched_whip_pan_blur_gating(self):
        matched, angle = optical_flow_vectors_match([6.5, 0.4], [5.8, -0.3])
        self.assertTrue(matched)
        self.assertAlmostEqual(angle, 0.0, delta=6.0)
        mismatched, _ = optical_flow_vectors_match([6.5, 0.0], [-5.2, 0.0])
        self.assertFalse(mismatched)

        sources = {
            "a.mp4": SourceAnalysis("c0", "a.mp4", "video", 4.0, 1920, 1080, 24.0, False,
                                    optical_flow_summary={"tail_vec": [8.0, 0.5], "head_vec": [0.0, 0.0]}),
            "b.mp4": SourceAnalysis("c1", "b.mp4", "video", 4.0, 1920, 1080, 24.0, False,
                                    optical_flow_summary={"head_vec": [7.5, -0.2], "tail_vec": [0.0, 0.0]}),
            "c.mp4": SourceAnalysis("c2", "c.mp4", "video", 4.0, 1920, 1080, 24.0, False,
                                    optical_flow_summary={"head_vec": [-7.0, 0.0], "tail_vec": [0.0, 0.0]}),
            "d.mp4": SourceAnalysis("c3", "d.mp4", "video", 4.0, 1920, 1080, 24.0, False),
        }
        shots = [
            {"id": "s0", "role": "prep", "source_path": "a.mp4", "timeline_start_s": 0.0, "timeline_end_s": 2.0, "transition_in": {"type": "cut", "duration_s": 0.0}},
            {"id": "s1", "role": "process", "source_path": "b.mp4", "timeline_start_s": 2.0, "timeline_end_s": 4.0, "transition_in": {"type": "whip_pan_blur", "duration_s": 0.25}},
            {"id": "s2", "role": "climax", "source_path": "c.mp4", "timeline_start_s": 4.0, "timeline_end_s": 6.0, "transition_in": {"type": "whip_pan_blur", "duration_s": 0.25}},
            {"id": "s3", "role": "reveal", "source_path": "d.mp4", "timeline_start_s": 6.0, "timeline_end_s": 8.0, "transition_in": {"type": "cut", "duration_s": 0.0}},
        ]
        sfx = plan_motivated_transitions(shots, sources, fps=24.0)
        self.assertEqual(shots[1]["transition_in"]["type"], "whip_pan_blur")
        self.assertGreaterEqual(shots[1]["transition_in"]["duration_s"], 0.18)
        self.assertLessEqual(shots[1]["transition_in"]["duration_s"], 0.32)
        self.assertEqual(shots[2]["transition_in"]["type"], "cut")
        self.assertEqual(shots[2]["transition_in"]["motivation"], "unmotivated_whip_flow_mismatch")
        # Cut-peaking whoosh cue generated for whip_pan_blur at t=2.0s
        self.assertTrue(any(c["type"] == "whoosh" and c.get("peak_time_s") == 2.0 for c in sfx))

    def test_glsl_cooldown_hard_cut_ratio_and_flare_gating(self):
        sources = {}
        shots = []
        for i in range(7):
            p = f"clip_{i}.mp4"
            sources[p] = SourceAnalysis(
                f"c{i}", p, "video", 4.0, 1920, 1080, 24.0, True,
                mean_luma=0.35 if i % 2 == 0 else 0.72,
                highlight_energy={"tail_flare": 0.12 if i in (1, 2) else 0.0, "head_flare": 0.0, "peak_flare": 0.12},
                optical_flow_summary={"tail_vec": [0.0, 0.0], "head_vec": [0.0, 0.0]},
            )
            shots.append({
                "id": f"s{i}",
                "role": "climax" if i in (2, 4) else "process",
                "source_path": p,
                "timeline_start_s": i * 2.0,
                "timeline_end_s": (i + 1) * 2.0,
                "transition_in": {"type": "liquid_glsl" if i > 0 else "cut", "duration_s": 0.30},
                "audio_offset": {"keep_source_audio": True},
            })
        plan_motivated_transitions(shots, sources, fps=24.0, min_hard_cut_ratio=0.70)
        internal = [s["transition_in"]["type"] for s in shots[1:]]
        hard_cuts = sum(1 for t in internal if t == "cut")
        self.assertGreaterEqual(hard_cuts / len(internal), 0.70)
        # No back-to-back repeats of any non-cut stylized transition
        for a, b in zip(internal[:-1], internal[1:]):
            if a != "cut":
                self.assertNotEqual(a, b)
        # J/L audio bridges constrained to +0.20..+0.35s
        self.assertTrue(0.20 <= shots[1]["audio_offset"]["j_cut_lead_s"] <= 0.35)
        self.assertTrue(0.20 <= shots[1]["audio_offset"]["l_cut_trail_s"] <= 0.35)

        # Flare/halation transitions never hard-clip highlights to 255
        bright_a = np.full((64, 64, 3), 240, dtype=np.uint8)
        bright_b = np.full((64, 64, 3), 235, dtype=np.uint8)
        wipe_out = apply_directional_luma_wipe_bgr(bright_a, bright_b, 0.5)
        halo_out = apply_film_halation_glow_bgr(bright_a, bright_b, 0.5)
        self.assertLessEqual(int(wipe_out.max()), 252)
        self.assertLessEqual(int(halo_out.max()), 250)

    def test_beat_flash_zoom_scale_through_cut_and_audio_peak(self):
        from leafray_stack.pro_studio.sound_engine import SR, render_master_audio

        sources = {
            f"s{i}.mp4": SourceAnalysis(f"c{i}", f"s{i}.mp4", "video", 4.0, 3840, 2160, 24.0, False)
            for i in range(4)
        }
        shots = [
            {"id": "s0", "role": "hook", "source_path": "s0.mp4", "source_in_s": 0.0, "source_out_s": 2.0, "timeline_start_s": 0.0, "timeline_end_s": 2.0, "camera": {"move_type": "scale_through_cut", "scale_through_exit": True}},
            {"id": "s1", "role": "drive", "source_path": "s1.mp4", "source_in_s": 0.0, "source_out_s": 2.0, "timeline_start_s": 2.0, "timeline_end_s": 4.0, "camera": {"move_type": "scale_through_cut", "scale_through_enter": True}, "transition_in": {"type": "beat_flash_zoom", "duration_s": 0.125}},
            {"id": "s2", "role": "climax", "source_path": "s2.mp4", "source_in_s": 0.0, "source_out_s": 2.0, "timeline_start_s": 4.0, "timeline_end_s": 6.0, "camera": {"move_type": "impact_micro_dolly"}},
            {"id": "s3", "role": "reveal", "source_path": "s3.mp4", "source_in_s": 0.0, "source_out_s": 2.0, "timeline_start_s": 6.0, "timeline_end_s": 8.0, "camera": {"move_type": "context_pull_out"}},
        ]
        beat_grid = {"bpm": 120.0, "downbeats": [2.0, 4.0, 6.0], "drops": [{"t": 4.8, "score": 0.9}]}
        configure_camera_rig(shots, sources, target_w=1920, target_h=1080, fps=24.0, template_id="high-energy-motion", production_type="vfx_cinematic", beat_grid=beat_grid)
        # 4K source allows scale_through_cut > 1.18x exit/enter
        st_exit = compute_camera_state(shots[0]["camera"], 0.985, 1.97, 1.97, frame_w=1920, frame_h=1080)
        self.assertGreater(st_exit["scale"], 1.18)
        self.assertGreater(st_exit["radial_blur"], 0.0)

        sfx = plan_motivated_transitions(shots, sources, fps=24.0, template_id="high-energy-motion", production_type="vfx_cinematic", beat_grid=beat_grid)
        self.assertEqual(shots[1]["transition_in"]["type"], "beat_flash_zoom")
        self.assertLessEqual(shots[1]["transition_in"]["duration_s"], 4.0 / 24.0 + 1e-3)
        self.assertTrue(any(c.get("align_peak") and c.get("peak_time_s") == 2.0 for c in sfx))

        with TemporaryDirectory() as tmp:
            wav_p = Path(tmp) / "master.wav"
            render_master_audio({"master_lufs": -14.0, "music_bed": {"style": "none"}, "sfx_cues": sfx}, 4.0, [], str(wav_p))
            self.assertTrue(wav_p.is_file() and wav_p.stat().st_size > SR)


class PhaseTwoCacheAndReportTests(unittest.TestCase):
    def test_segment_cache_reuses_unchanged_and_invalidates_camera_or_transition(self):
        shots = [
            {
                "id": f"s{i}", "source_path": str(i), "source_in_s": 0, "source_out_s": 1,
                "timeline_start_s": i, "timeline_end_s": i + 1,
                "camera": {"move_type": "breathing_push", "start_scale": 1.0, "end_scale": 1.05},
                "transition_in": {"type": "cut", "duration_s": 0.0},
            }
            for i in range(3)
        ]
        hashes = {str(i): f"hash-{i}" for i in range(3)}
        settings = {"vfx": {}}
        design = {"palette": {"ink": "#fff"}}

        base = [s.key for s in plan_segments(shots, [], 72, 24, hashes.__getitem__, settings, design)]
        # Changing shot 1 camera move invalidates ONLY shot 1
        shots[1]["camera"]["move_type"] = "snap_punch_in"
        shots[1]["camera"]["end_scale"] = 1.12
        after_cam = [s.key for s in plan_segments(shots, [], 72, 24, hashes.__getitem__, settings, design)]
        self.assertEqual([i for i, (a, b) in enumerate(zip(base, after_cam)) if a != b], [1])

        # Adding whip_pan_blur on shot 2 makes shot 2 depend on shot 1 carry-over while shot 0 stays cached
        shots[2]["transition_in"] = {"type": "whip_pan_blur", "duration_s": 0.24}
        after_tr = [s.key for s in plan_segments(shots, [], 72, 24, hashes.__getitem__, settings, design)]
        self.assertEqual(after_tr[0], base[0])
        self.assertNotEqual(after_tr[2], after_cam[2])

        # With hard cut on shot 2, scale-through carry-over from shot 0 into shot 1 invalidates shots 0 and 1, leaving shot 2 cached
        shots[2]["transition_in"] = {"type": "cut", "duration_s": 0.0}
        base_cut2 = [s.key for s in plan_segments(shots, [], 72, 24, hashes.__getitem__, settings, design)]
        shots[0]["camera"]["scale_through_exit"] = True
        shots[1]["camera"]["scale_through_enter"] = True
        after_st = [s.key for s in plan_segments(shots, [], 72, 24, hashes.__getitem__, settings, design)]
        self.assertNotEqual(after_st[0], base_cut2[0])
        self.assertNotEqual(after_st[1], base_cut2[1])
        self.assertEqual(after_st[2], base_cut2[2])

    def test_camera_transition_report_generated_for_four_clip_sequence(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src_paths = []
            for idx in range(4):
                p = root / f"clip_{idx}.mp4"
                subprocess.run(
                    [resolve_ffmpeg(), "-n", "-v", "error", "-f", "lavfi",
                     "-i", f"testsrc2=s=360x360:r=24", "-t", "2.5", "-c:v", "libx264", str(p)],
                    check=True, timeout=30,
                )
                src_paths.append(p)

            analyses = [
                SourceAnalysis("c0", str(src_paths[0]), "video", 2.5, 360, 360, 24.0, False,
                               vision_summary="[prep] barista tamps grounds",
                               optical_flow_summary={"handheld_strong": False, "dolly_direction": "none", "tail_vec": [7.5, 0.2], "head_vec": [0.0, 0.0]}),
                SourceAnalysis("c1", str(src_paths[1]), "video", 2.5, 360, 360, 24.0, False,
                               vision_summary="[process] espresso pour",
                               optical_flow_summary={"handheld_strong": False, "dolly_direction": "none", "head_vec": [7.2, -0.1], "tail_vec": [0.0, 0.0]},
                               highlight_energy={"head_flare": 0.02, "tail_flare": 0.09, "peak_flare": 0.1}),
                SourceAnalysis("c2", str(src_paths[2]), "video", 2.5, 360, 360, 24.0, False,
                               vision_summary="[climax] crema extraction",
                               optical_flow_summary={"handheld_strong": True, "dolly_direction": "none", "head_vec": [0.0, 0.0], "tail_vec": [0.0, 0.0]}),
                SourceAnalysis("c3", str(src_paths[3]), "video", 2.5, 360, 360, 24.0, False,
                               vision_summary="[final_reveal] finished latte art cup"),
            ]
            bp = {
                "production_type": "commercial", "niche": "Specialty Coffee", "sub_niche": "Cafe",
                "target_audience": "Coffee lovers", "emotional_intent": "Warm craft",
                "brand_or_subject": "SOLARIS", "theme": "Precision brew", "tagline": "Nine bar craft",
                "monogram": "SR", "hook_strategy": "Tactile prep hook", "fps": 24, "letterbox_ratio": 1.78,
                "palette": {"primary": "#111318", "secondary": "#241914", "accent": "#e0a964", "ink": "#f7f2ea"},
                "display_font": "Cormorant Garamond", "body_font": "Inter",
                "color_grade": {"preset": "warm", "lut_filename": "none", "exposure_ev": 0.0, "contrast": 1.1, "saturation": 1.05, "temperature": 0.05, "halation_strength": 0.1},
                "audio": {"music_style": "luxury_pulse", "bpm": 108, "music_gain_db": -12.0, "use_room_tone": False},
                "vfx": {"enable_segmentation": False, "enable_pose_tracking": False, "enable_object_tracking": False, "enable_ground_plane": False, "ground_label": "", "rim_light_boost": 0.0, "volumetric_shafts": 0.0, "atmospheric_particles": 0.0},
                "shots": [
                    {"clip": "c0", "role": "prep", "source_in_s": 0.0, "source_out_s": 2.0, "speed_mode": "constant", "zoom_end": 1.10, "track_mode": "none", "transition_in": "cut", "audio_mode": "bed_only", "sfx_at_start": "none"},
                    {"clip": "c1", "role": "process", "source_in_s": 0.0, "source_out_s": 2.0, "speed_mode": "constant", "zoom_end": 1.06, "track_mode": "none", "transition_in": "whip_pan_blur", "audio_mode": "bed_only", "sfx_at_start": "none"},
                    {"clip": "c2", "role": "climax", "source_in_s": 0.0, "source_out_s": 2.0, "speed_mode": "constant", "zoom_end": 1.12, "track_mode": "none", "transition_in": "cut", "audio_mode": "bed_only", "sfx_at_start": "none"},
                    {"clip": "c3", "role": "reveal", "source_in_s": 0.0, "source_out_s": 2.0, "speed_mode": "constant", "zoom_end": 1.08, "track_mode": "none", "transition_in": "cut", "audio_mode": "bed_only", "sfx_at_start": "none"},
                ],
                "graphics": [
                    {"type": "kinetic_title", "start_s": 0.2, "end_s": 1.8, "zone": "top_left", "kicker": "SOLARIS", "headline": "NINE BAR", "subtext": "Precision roast", "metric": ""},
                    {"type": "end_card", "start_s": 6.2, "end_s": 7.8, "zone": "center", "kicker": "", "headline": "SOLARIS", "subtext": "Nine bar craft", "metric": "SR"},
                ],
                "dialogue_captions_enabled": False,
            }
            out_mp4 = root / "out.mp4"
            comp = _compile_blueprint_to_composition(bp, analyses, comp_id="four_clip", version="v1", output_mp4=out_mp4, width=360, height=360)
            comp["motion_graphics"]["engine"] = "none"
            comp_path = root / "comp.json"
            comp_path.write_text(json.dumps(comp), encoding="utf-8")

            res = render_composition(comp_path, work_root=root / "work", prefer_qsv=False)
            report_path = Path(res["camera_transition_report"])
            self.assertTrue(report_path.is_file())
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["total_shots"], 4)
            self.assertEqual(report["shots"][0]["camera_move"], "snap_punch_in")
            self.assertEqual(report["shots"][1]["transition_in"], "whip_pan_blur")
            self.assertEqual(report["shots"][2]["camera_move"], "locked_off")
            self.assertEqual(report["shots"][2]["suppression_reason"], "handheld_optical_flow")
            self.assertEqual(report["shots"][3]["camera_move"], "context_pull_out")


if __name__ == "__main__":
    unittest.main()
