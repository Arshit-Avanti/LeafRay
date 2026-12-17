"""Phase 3 unit & integration tests: Body VFX, cinema grading, 4K ROI, clutter caps, and decoupled cache."""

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
from leafray_stack.pro_studio.body_vfx import (
    GhostMotionTrailBuffer,
    apply_contour_outline_bgr,
    apply_key_light_rim_wrap_bgr,
    apply_subject_spotlight_bgr,
    enforce_body_fx_cap,
    evaluate_matte_stability,
    impact_decay_envelope,
    score_matte_frame,
    select_peak_action_window,
)
from leafray_stack.pro_studio.composition_engine import (
    VideoSourceCache,
    apply_camera_transform,
    render_composition,
)
from leafray_stack.pro_studio.editorial_graphics import design_tokens
from leafray_stack.pro_studio.grader import (
    CinematicGrader,
    compute_shot_lab_correction,
    measure_neutral_lab,
    select_sequence_wb_anchor,
)
from leafray_stack.pro_studio.pro_critic import check_overlay_clutter_caps
from leafray_stack.pro_studio.vfx_effects import OnnxMatteProvider
from leafray_worker.studio_segments import plan_segments


class PhaseThreeBodyVfxTests(unittest.TestCase):
    def test_pose_velocity_peak_selector_picks_drive_over_trailing(self):
        # 4.0s clip: strong drive burst at 1.0..2.2s, mild trailing noise at 3.6..3.9s
        curve = []
        for i in range(20):
            t = i * 0.2
            if 1.0 <= t <= 2.2:
                v = 0.88
            elif t >= 3.4:
                v = 0.82  # Late trailing frame slightly below genuine burst
            else:
                v = 0.15
            curve.append({"t": round(t, 2), "v": v})
        win = select_peak_action_window(curve, 4.0)
        self.assertGreaterEqual(win["start_s"], 0.8)
        self.assertLessEqual(win["end_s"], 2.8)
        self.assertTrue(0.8 <= (win["end_s"] - win["start_s"]) <= 3.5)
        self.assertTrue(win["penalized_trailing"])

    def test_body_fx_restraint_cap_and_six_effects(self):
        pri, atm = enforce_body_fx_cap(
            ["key_light_rim_wrap", "ghost_motion_trail", "contour_outline"],
            ["atmospheric_particles", "volumetric_shafts"],
        )
        self.assertEqual(pri, "key_light_rim_wrap")
        self.assertEqual(atm, "atmospheric_particles")

        bgr = np.full((120, 160, 3), 90, dtype=np.uint8)
        bgr[:, -20:] = 230  # Bright right key edge
        mask = np.zeros((120, 160), dtype=np.float32)
        mask[30:90, 55:105] = 1.0

        rim = apply_key_light_rim_wrap_bgr(bgr, mask, strength=0.4)
        self.assertEqual(rim.shape, bgr.shape)
        # Right silhouette edge received key rim boost while far left background stayed untouched
        self.assertGreater(float(rim[60, 104].mean()), float(bgr[60, 104].mean()))
        self.assertEqual(tuple(rim[60, 10]), tuple(bgr[60, 10]))

        spot = apply_subject_spotlight_bgr(bgr, mask, dip_ev=-0.45, desat=0.18)
        self.assertEqual(tuple(spot[60, 80]), tuple(bgr[60, 80]))
        self.assertLess(float(spot[10, 10].mean()), float(bgr[10, 10].mean()))

        contour = apply_contour_outline_bgr(bgr, mask, thickness_px=2.0)
        self.assertEqual(contour.shape, bgr.shape)

        gbuf = GhostMotionTrailBuffer()
        g1 = gbuf.apply(bgr, mask, in_burst=True)
        g2 = gbuf.apply(bgr, np.roll(mask, 8, axis=1), in_burst=True)
        self.assertEqual(g1.shape, bgr.shape)
        self.assertEqual(g2.shape, bgr.shape)

    def test_matte_instability_fallback_to_foreground_and_onnx_guard(self):
        # Empty ONNX model path falls back cleanly without downloading weights
        onnx_prov = OnnxMatteProvider(Path("Z:/nonexistent_birefnet.onnx"))
        self.assertFalse(onnx_prov.is_available)
        self.assertEqual(onnx_prov.provider_name, "mediapipe_guided_filter")

        # Unstable jumping masks fail temporal IoU < 0.78 -> fallback to foreground text
        frame = np.full((120, 160, 3), 40, dtype=np.uint8)
        m1 = np.zeros((120, 160), dtype=np.float32)
        m1[20:60, 20:60] = 1.0
        m2 = np.zeros((120, 160), dtype=np.float32)
        m2[60:100, 90:130] = 1.0  # Disjoint jump -> IoU == 0.0
        s1 = score_matte_frame(m1, frame, None)
        s2 = score_matte_frame(m2, frame, m1)
        stab = evaluate_matte_stability([s1, s2], min_confidence=0.62, min_temporal_iou=0.78)
        self.assertFalse(stab["stable"])
        self.assertEqual(stab["matte_fallback_reason"], "low_temporal_iou")

        # End-to-end preflight fallback in render_composition when matte is unavailable/unstable
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "dark_prop.mp4"
            subprocess.run(
                [resolve_ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "color=c=0x1e1e22:s=360x360:r=24",
                 "-t", "3", "-c:v", "libx264", str(video)],
                check=True, timeout=20,
            )
            pal = {"primary": "#111318", "ink": "#f7f2ea", "accent": "#e0a964", "surface": "#111318", "secondary": "#444444"}
            tokens = design_tokens(pal, "fitness", "Barlow Condensed", "snapSettle")
            comp = {
                "meta": {"id": "matte_fb", "title": "Matte Fallback", "production_type": "vfx_cinematic",
                         "version": "v1", "width": 360, "height": 360, "fps": 24,
                         "duration_s": 3, "output_path": str(root / "out.mp4")},
                "creative_concept": {"theme": "Lift", "brand_or_subject": "Iron", "narrative_arc": [],
                                     "hook_strategy": "Peak", "mood": "Intense"},
                "design_system": {"palette": pal, "tokens": tokens, "typography": {
                    "display_font": tokens["display_font"], "body_font": tokens["body_font"]}},
                "copy_glossary": [],
                "timeline": {"shots": [{"id": "s0", "source_path": str(video), "source_in_s": 0, "source_out_s": 3,
                                        "timeline_start_s": 0, "timeline_end_s": 3}]},
                "motion_graphics": {"layers": [
                    {"id": "hero", "type": "monumental_behind", "z_layer": "behind_subject",
                     "start_s": 0.2, "end_s": 2.6, "content": {"text": "LOCKED", "subtext": "PEAK DRIVE"}},
                ]},
                "vfx_compositing": {"enabled": True, "segmentation": {"model_path": "missing_matte.tflite"}},
                "color_grading": {"preset": "neutral"},
                "audio_design": {"master_lufs": -14, "music_bed": {"style": "none"}},
            }
            cpath = root / "comp.json"
            cpath.write_text(json.dumps(comp), encoding="utf-8")
            with patch("leafray_stack.pro_studio.composition_engine._resolve_node_exe", side_effect=RuntimeError("browser boundary")):
                with self.assertRaisesRegex(RuntimeError, "browser boundary"):
                    render_composition(cpath, work_root=root / "work")
            ov_rep = json.loads((root / "work" / "matte_fb_v1" / "editorial_overlay_report.json").read_text(encoding="utf-8"))
            self.assertTrue(ov_rep[0].get("fallback_to_foreground"))
            self.assertEqual(ov_rep[0].get("matte_fallback_reason"), "no_matte_samples")


class PhaseThreeGradingAndRoiTests(unittest.TestCase):
    def test_pre_lut_wb_clamping_and_grain_last_post_composite(self):
        anchor = select_sequence_wb_anchor([
            {"shot_id": "s0", "role": "prep", "l_med": 20.0, "a_med": 14.0, "b_med": -18.0, "sharp_med": 90.0, "clipped_mean": 0.01},
            {"shot_id": "s1", "role": "climax", "l_med": 50.0, "a_med": 1.0, "b_med": 2.0, "sharp_med": 210.0, "clipped_mean": 0.01},
        ])
        self.assertEqual(anchor["anchor_shot_id"], "s1")

        corr = compute_shot_lab_correction({"l_med": 15.0, "a_med": 20.0, "b_med": -25.0}, anchor, is_moody=True)
        self.assertTrue(0.85 <= corr["exposure_gain"] <= 1.18)
        self.assertTrue(-8.0 <= corr["wb_delta_ab"][0] <= 8.0)
        self.assertTrue(-8.0 <= corr["wb_delta_ab"][1] <= 8.0)

        # Grain-last ordering: base grade has zero grain; finish_frame adds grain AFTER overlay blend
        grader = CinematicGrader({"contrast": 1.1, "film_grain": 0.35, "vignette_strength": 0.0, "halation_strength": 0.0})
        flat = np.full((64, 64, 3), 120, dtype=np.uint8)
        base_f0 = grader.grade_frame(flat, frame_idx=0, defer_finishing_pass=True)
        base_f1 = grader.grade_frame(flat, frame_idx=1, defer_finishing_pass=True)
        self.assertTrue(np.array_equal(base_f0, base_f1))  # Deterministic base grade with zero grain yet

        # Overlay box blended on base frame gets unified grain in finish_frame
        base_f0[10:30, 10:30] = (200, 180, 150)
        fin_0 = grader.finish_frame(base_f0, frame_idx=0)
        fin_1 = grader.finish_frame(base_f0, frame_idx=1)
        self.assertGreater(float(np.std(fin_0[12:28, 12:28].astype(np.float32))), 0.5)
        self.assertFalse(np.array_equal(fin_0, fin_1))

        # Neutral LAB excludes saturated pixels
        img = np.full((64, 64, 3), 128, dtype=np.uint8)
        img[:20, :] = (20, 40, 240)  # Saturated red outlier
        lab_s = measure_neutral_lab(img)
        self.assertLess(abs(lab_s["a_med"]), 5.0)

    def test_impact_decay_envelope_zero_outside_window(self):
        self.assertEqual(impact_decay_envelope(0.99, 1.0, duration_s=0.30), 0.0)
        self.assertGreater(impact_decay_envelope(1.02, 1.0, duration_s=0.30), 0.5)
        self.assertEqual(impact_decay_envelope(1.31, 1.0, duration_s=0.30), 0.0)

    def test_native_4k_roi_preserves_detail_when_zoom_exceeds_1_15(self):
        # Construct 4K-like source (720x1280) targeting 360x640 with 1px fine checkerboard in center ROI
        src_h, src_w = 720, 1280
        out_h, out_w = 360, 640
        src = np.full((src_h, src_w, 3), 60, dtype=np.uint8)
        for y in range(280, 440, 2):
            src[y, 500:780] = 220

        cam = {
            "move_type": "snap_punch_in",
            "start_scale": 1.0,
            "end_scale": 1.45,
            "source_width": src_w,
            "source_height": src_h,
            "target_width": out_w,
            "target_height": out_h,
            "fps": 24.0,
            "duration_s": 2.0,
        }
        native_out = apply_camera_transform(src, cam, 1.0, 2.0, local_t=2.0, out_size=(out_w, out_h))
        downscaled_first = cv2.resize(src, (out_w, out_h), interpolation=cv2.INTER_AREA)
        legacy_out = apply_camera_transform(downscaled_first, cam, 1.0, 2.0, local_t=2.0)

        self.assertEqual(native_out.shape, (out_h, out_w, 3))
        self.assertGreater(int(native_out.min()), 0)  # Zero black-edge leak
        # Native 4K ROI preserves higher high-frequency Laplacian detail than downscale-then-zoom
        sharp_native = float(cv2.Laplacian(cv2.cvtColor(native_out, cv2.COLOR_BGR2GRAY), cv2.CV_32F).var())
        sharp_legacy = float(cv2.Laplacian(cv2.cvtColor(legacy_out, cv2.COLOR_BGR2GRAY), cv2.CV_32F).var())
        self.assertGreater(sharp_native, sharp_legacy * 1.15)


class PhaseThreeGraphicsAndCacheTests(unittest.TestCase):
    def test_clutter_caps_area_budget_and_short_shot_widgets(self):
        # > 25% area fails
        big_comp = {
            "meta": {"width": 1920, "height": 1080},
            "timeline": {"shots": [{"id": "s0", "timeline_start_s": 0.0, "timeline_end_s": 4.0}]},
            "motion_graphics": {"layers": [
                {"id": "a", "type": "glass_card", "start_s": 0.2, "end_s": 3.0, "content": {"editorial_box": [0.05, 0.05, 0.60, 0.60]}},
            ]},
        }
        issues_area = check_overlay_clutter_caps(big_comp)
        self.assertTrue(any(i["check"] == "overlay_area_budget_exceeded" for i in issues_area))

        # > 1 widget on < 3.0s shot fails
        short_comp = {
            "meta": {"width": 1920, "height": 1080},
            "timeline": {"shots": [{"id": "s0", "timeline_start_s": 0.0, "timeline_end_s": 2.4}]},
            "motion_graphics": {"layers": [
                {"id": "w1", "type": "kinetic_title", "start_s": 0.2, "end_s": 2.2, "content": {"editorial_box": [0.06, 0.10, 0.30, 0.25]}},
                {"id": "w2", "type": "chapter_badge", "start_s": 0.3, "end_s": 2.1, "content": {"editorial_box": [0.70, 0.10, 0.92, 0.20]}},
            ]},
        }
        issues_short = check_overlay_clutter_caps(short_comp)
        self.assertTrue(any(i["check"] == "short_shot_widget_cap" for i in issues_short))

    def test_decoupled_base_stem_cache_skips_mediapipe_and_writes_vfx_report(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "src.mp4"
            subprocess.run(
                [resolve_ffmpeg(), "-n", "-v", "error", "-f", "lavfi",
                 "-i", "testsrc2=s=360x360:r=24", "-t", "2.2", "-c:v", "libx264", str(source)],
                check=True, timeout=30,
            )
            pal = {"primary": "#111318", "ink": "#f7f2ea", "accent": "#e0a964", "surface": "#111318", "secondary": "#241914"}
            tokens = design_tokens(pal, "fitness", "Barlow Condensed", "snapSettle")
            comp = {
                "meta": {"id": "decoupled", "title": "Decoupled", "production_type": "vfx_cinematic",
                         "version": "v1", "width": 360, "height": 360, "fps": 24,
                         "duration_s": 2.0, "output_path": str(root / "v1.mp4")},
                "creative_concept": {"theme": "Action", "brand_or_subject": "Iron",
                                     "hook_strategy": "Peak", "narrative_arc": [], "mood": "Bold"},
                "design_system": {"palette": pal, "tokens": tokens, "typography": {
                    "display_font": tokens["display_font"], "body_font": tokens["body_font"]}},
                "copy_glossary": [],
                "timeline": {"shots": [{
                    "id": "s0", "role": "climax", "source_path": str(source),
                    "source_in_s": 0.0, "source_out_s": 2.0, "timeline_start_s": 0.0, "timeline_end_s": 2.0,
                    "body_fx": {"primary": "key_light_rim_wrap", "atmospheric": "none", "pose_peak_window_s": [0.2, 1.4]},
                    "grade_override": {"wb_anchor_shot_id": "s0", "exposure_gain": 1.04, "wb_delta_ab": [1.5, -1.0]},
                }]},
                "motion_graphics": {"engine": "chromium_gsap_three", "layers": [
                    {"id": "cap0", "type": "chapter_badge", "start_s": 0.2, "end_s": 1.5, "z_layer": "foreground_overlay",
                     "content": {"code": "01", "label": "DRIVE"}},
                ]},
                "vfx_compositing": {"enabled": True, "segmentation": {"model_path": r"D:\LeafRayData\models\selfie_segmenter.tflite"}},
                "color_grading": {"preset": "neutral", "film_grain": 0.12},
                "audio_design": {"master_lufs": -14, "music_bed": {"style": "none"}},
            }
            cpath = root / "comp.json"
            cpath.write_text(json.dumps(comp), encoding="utf-8")

            # Initial render runs base pass + writes vfx_body_report.json
            with patch("leafray_stack.pro_studio.composition_engine.create_matte_segmenter") as mk_seg:
                class _FakeSeg:
                    def reset_temporal(self): pass
                    def get_mask(self, frame):
                        m = np.zeros(frame.shape[:2], dtype=np.float32)
                        m[60:300, 80:280] = 1.0
                        return m
                    def close(self): pass
                mk_seg.return_value = (_FakeSeg(), "mediapipe_guided_filter")
                res1 = render_composition(cpath, work_root=root / "work", prefer_qsv=False)
                self.assertEqual(mk_seg.call_count, 1)

            rep1 = json.loads(Path(res1["vfx_body_report"]).read_text(encoding="utf-8"))
            self.assertEqual(len(rep1["shots"]), 1)
            row1 = rep1["shots"][0]
            self.assertFalse(row1["base_stem_cache_hit"])
            self.assertEqual(row1["body_fx_primary"], "key_light_rim_wrap")
            self.assertEqual(row1["wb_anchor_shot_id"], "s0")
            self.assertTrue(row1["grain_last_applied"])

            # Mutate ONLY overlay copy & token color -> base_stem_key MUST hit and skip MediaPipe!
            comp["meta"]["version"] = "v2"
            comp["meta"]["output_path"] = str(root / "v2.mp4")
            comp["design_system"]["tokens"]["accent"] = "#48c9b0"
            comp["motion_graphics"]["layers"][0]["content"]["label"] = "LOCKED"
            cpath.write_text(json.dumps(comp), encoding="utf-8")

            with patch("leafray_stack.pro_studio.composition_engine.create_matte_segmenter") as mk_seg2:
                res2 = render_composition(cpath, work_root=root / "work", prefer_qsv=False)
                self.assertEqual(mk_seg2.call_count, 0)  # MediaPipe skipped completely!

            rep2 = json.loads(Path(res2["vfx_body_report"]).read_text(encoding="utf-8"))
            row2 = rep2["shots"][0]
            self.assertTrue(row2["base_stem_cache_hit"])
            self.assertFalse(row2["final_segment_cache_hit"])


if __name__ == "__main__":
    unittest.main()
