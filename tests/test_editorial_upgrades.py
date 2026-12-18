import unittest

import numpy as np

from leafray_stack.pro_studio.narrative_editor import (
    count_causal_stage_regressions,
    enforce_causal_shot_order,
)
from leafray_stack.pro_studio.pro_critic import check_primary_title_overlaps
from leafray_stack.pro_studio.pro_director import _enforce_graphics_discipline
from leafray_stack.pro_studio.vfx_effects import erode_text_occlusion_mask


class EditorialUpgradeTests(unittest.TestCase):
    def test_cafe_shots_follow_causal_order(self):
        stages = {"cup": "reveal", "tamp": "prep", "pour": "process"}
        shots = [{"clip": clip} for clip in stages]
        self.assertGreater(count_causal_stage_regressions(shots, stages), 0)
        ordered, changed = enforce_causal_shot_order(shots, stages)
        self.assertTrue(changed)
        self.assertEqual([shot["clip"] for shot in ordered], ["tamp", "pour", "cup"])
        self.assertEqual(count_causal_stage_regressions(ordered, stages), 0)

    def test_closing_card_keeps_final_shot_and_blocks_competing_title(self):
        layers = [
            {"id": "card", "type": "end_card", "start_s": 0, "end_s": 6, "content": {}},
            {"id": "title", "type": "kinetic_title", "start_s": 4.7, "end_s": 6, "content": {}},
        ]
        shots = [{"timeline_start_s": 0, "timeline_end_s": 6, "source_in_s": 0, "source_out_s": 6}]
        filtered = _enforce_graphics_discipline(layers, shots, 6, [])
        card = next(layer for layer in filtered if layer["id"] == "card")
        self.assertEqual((card["start_s"], card["end_s"]), (4.5, 6))
        self.assertEqual(check_primary_title_overlaps({"motion_graphics": {"layers": filtered}}), [])

    def test_text_occlusion_leaves_margin_around_subject(self):
        foreground = np.zeros((15, 15), dtype=np.float32)
        foreground[6:9, 6:9] = 1.0
        visible = erode_text_occlusion_mask(foreground, erode_px=2)
        self.assertEqual(visible[7, 7], 0.0)
        self.assertEqual(visible[7, 4], 0.0)
        self.assertEqual(visible[7, 3], 1.0)


class PhaseOneEditorialTests(unittest.TestCase):
    def test_peak_window_selection_and_report(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from leafray_stack.pro_studio.moment_selection import cuts_words, score_windows, word_spans
        from leafray_stack.pro_studio.narrative_editor import rank_clip_windows
        from leafray_stack.pro_studio.pro_director import _apply_moment_selection, _write_clip_selection_report
        from leafray_stack.pro_studio.scout_worker import SourceAnalysis

        samples = []
        for frame in range(32):
            peak = 12 <= frame < 21
            samples.append({
                "t": frame / 4, "sharp": 320 if peak else 15, "clipped": 0 if peak else 0.5,
                "flow": 64 if peak else 14, "pose": 170 if peak else 0, "cut": frame in (12, 21),
                "hash": (0xAAAA if peak else 0xFFFF), "occupied": [],
            })
        words = [{"word": "roast", "start": 3.2, "end": 3.8}, {"word": "coffee", "start": 4.6, "end": 5.1}]
        windows = score_windows(samples, 8, words, [0.01] * 32, 16 / 9, 9 / 16)
        ranked = rank_clip_windows({"c0": windows})
        self.assertEqual(len(ranked["c0"]), 3)
        best = ranked["c0"][0]
        self.assertGreaterEqual(best["in"], 3)
        self.assertLessEqual(best["out"], 5.25)
        self.assertTrue(all(not cuts_words(w["in"], w["out"], word_spans(words)) for w in windows))
        source = SourceAnalysis("c0", "fixture.mp4", "video", 8, 1920, 1080, 24, True, transcript_words=words)
        shots = [{"id": "peak", "role": "climax", "source_path": source.path, "source_in_s": 3, "source_out_s": 5.25}]
        rows = _apply_moment_selection(shots, [source], ranked, "", False)
        comp = {"meta": {"version": "v1_initial"}, "clip_selection": rows}
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "clip_selection_report.json"
            _write_clip_selection_report(path, comp, comp)
            artifact = json.loads(path.read_text(encoding="utf-8"))
        selected = artifact["final"][0]
        self.assertEqual(selected["chosen"], [best["in"], best["out"]])
        self.assertEqual(selected["signals"]["pose_velocity"], best["signals"]["pose_velocity"])
        self.assertIsNotNone(selected["runner_up"])
        self.assertTrue(selected["reject_reasons"])

    def test_baked_in_text_rejects_occupied_corner(self):
        import cv2

        from leafray_stack.pro_studio.editorial_graphics import choose_overlay_zone, overlay_regions
        from leafray_stack.pro_studio.moment_selection import occupancy_boxes
        from leafray_stack.pro_studio.pro_critic import editorial_overlay_issues

        gray = np.full((320, 180), 50, dtype=np.uint8)
        cv2.putText(gray, "HEAD START", (12, 58), cv2.FONT_HERSHEY_SIMPLEX, 0.43, 255, 1, cv2.LINE_AA)
        occupied = occupancy_boxes(gray)
        zones = overlay_regions(1080, 1920)
        zone, box = choose_overlay_zone("top_left", occupied, 1080, 1920)
        self.assertNotEqual(zone, "top_left")
        self.assertIsNotNone(box)
        self.assertLessEqual(box[2], 0.83)
        blocked = choose_overlay_zone("top_left", list(zones.values()), 1080, 1920)
        self.assertEqual(blocked, (None, None))
        layer = {"id": "headline", "start_s": 0, "content": {
            "editorial_box": zones["top_left"], "occupied_boxes": occupied,
        }}
        self.assertEqual(editorial_overlay_issues({"motion_graphics": {"layers": [layer]}})[0]["check"], "source_text_overlap")

    def test_local_luminance_polarity_and_scrim(self):
        from leafray_stack.pro_studio.pro_critic import local_overlay_contrast

        frame = np.full((20, 20, 3), 250, dtype=np.uint8)
        frame[:, :10] = 10
        options = ("#f7f2ea", "#e0a964")
        flip = local_overlay_contrast(frame, (0.5, 0, 1, 1), *options)
        self.assertEqual(flip["mode"], "dark_ink")
        self.assertGreaterEqual(flip["ratio"], 4.5)
        mixed = local_overlay_contrast(frame, (0, 0, 1, 1), *options, large=True)
        self.assertEqual(mixed["mode"], "scrim")
        self.assertGreaterEqual(mixed["ratio"], 3)
        self.assertGreater(mixed["scrim_alpha"], 0)

    def test_copy_gate_corrects_typos_and_uses_operator_glossary(self):
        from leafray_stack.pro_studio.editorial_graphics import copy_glossary, enforce_copy, validate_copy

        title = {"id": "title", "content": {"lines": ["Mokqila", "Daily Roised"], "subtitle": "rissing crema"}}
        caps = {"id": "cap", "content": {"emphasis_words": ["rissing", "Mokqila", "gobbledyfake"]}}
        glossary = copy_glossary('Use brand "Mokqila"')
        failures = validate_copy([title, caps], glossary)
        self.assertEqual(len(failures), 4)
        enforce_copy([title, caps], glossary)
        self.assertEqual(title["content"]["lines"], ["Mokqila", "Daily Roasted"])
        self.assertEqual(title["content"]["subtitle"], "rising crema")
        self.assertEqual(caps["content"]["emphasis_words"], ["rising", "Mokqila"])
        self.assertEqual(validate_copy([title, caps], glossary), [])

    def test_design_tokens_propagate_to_render_artifact(self):
        import json
        from pathlib import Path
        import subprocess
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from leafray_stack.engines.python import resolve_ffmpeg
        from leafray_stack.pro_studio.composition_engine import render_composition
        from leafray_stack.pro_studio.editorial_graphics import design_tokens, schedule_kinetic_layers

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "bright.mp4"
            subprocess.run([resolve_ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "color=white:s=360x640:r=24",
                            "-t", "3", "-c:v", "libx264", str(video)], check=True, timeout=20)
            pal = {"primary": "#111318", "ink": "#f7f2ea", "accent": "#e0a964", "surface": "#111318", "secondary": "#444444"}
            tokens = design_tokens(pal, "coffee commercial", "Instrument Serif", "softLand")
            shot = {"id": "shot", "source_path": str(video), "source_in_s": 0, "source_out_s": 3,
                    "timeline_start_s": 0, "timeline_end_s": 3}
            title = {"id": "t", "type": "kinetic_title", "z_layer": "foreground_overlay", "start_s": 0.25, "end_s": 2.7,
                     "content": {"lines": ["Daily Roast"], "accent_line": 0, "font_size": 38, "preferred_zone": "top_left"}}
            layers, rejected = schedule_kinetic_layers([title], [shot], 24)
            self.assertFalse(rejected)
            comp = {
                "meta": {"id": "editorial", "title": "Daily Roast", "production_type": "commercial",
                         "version": "v1", "width": 360, "height": 640, "fps": 24,
                         "duration_s": 3, "output_path": str(root / "output.mp4")},
                "creative_concept": {"theme": "Coffee", "brand_or_subject": "Daily Roast", "narrative_arc": [],
                                     "hook_strategy": "Roast", "mood": "Still"},
                "design_system": {"palette": pal, "tokens": tokens, "typography": {
                    "display_font": tokens["display_font"], "body_font": tokens["body_font"]}},
                "copy_glossary": [],
                "timeline": {"shots": [shot]},
                "motion_graphics": {"layers": layers},
                "color_grading": {"preset": "neutral"},
                "audio_design": {"master_lufs": -14, "music_bed": {"style": "none"}},
            }
            path = root / "composition.json"
            path.write_text(json.dumps(comp), encoding="utf-8")
            conn = root / "work" / "editorial_v1"
            # Stop at the browser boundary after the actual source-frame analysis,
            # artifact writes, and the cache-aware pass composition have run.
            with patch("leafray_stack.pro_studio.composition_engine._resolve_node_exe", side_effect=RuntimeError("browser boundary")):
                with self.assertRaisesRegex(RuntimeError, "browser boundary"):
                    render_composition(path, work_root=root / "work")
            self.assertEqual(json.loads((conn / "design_tokens.json").read_text(encoding="utf-8")), tokens)
            decisions = json.loads((conn / "editorial_overlay_report.json").read_text(encoding="utf-8"))
            decision = next(item for item in decisions if item["layer"] == "t")
            self.assertTrue(any(item["layer"] == "required_brand_end_card" for item in decisions))
            self.assertEqual(decision["zone"], "top_left")
            self.assertEqual(decision["contrast"]["mode"], "dark_ink")
            self.assertEqual(tokens["script_fallback"], "Noto Sans Devanagari")

    def test_hold_time_clamps_and_entrances_land_on_frames(self):
        import math

        from leafray_stack.pro_studio.editorial_graphics import kinetic_timing, schedule_kinetic_layers

        fps = 24
        self.assertIsNone(kinetic_timing(3, 29, fps))
        timing = kinetic_timing(2, 60, fps, line_count=2)
        self.assertEqual(timing["hold_frames"], math.ceil(1.4 * fps))
        self.assertGreaterEqual(timing["stagger_frames"] / fps, 0.2)
        self.assertLessEqual(timing["exit_frames"] / timing["enter_frames"], 0.75)
        self.assertGreaterEqual(timing["exit_frames"] / timing["enter_frames"], 0.65)
        shots = [{"timeline_start_s": 0, "timeline_end_s": 5}]
        layers = [{"id": str(i), "type": "kinetic_title", "start_s": start, "end_s": 2,
                   "content": {"lines": ["Roast"], "subtitle": "Coffee served hot"}}
                  for i, start in enumerate((0.16, 0.2))]
        scheduled, _ = schedule_kinetic_layers(layers, shots, fps)
        self.assertEqual(len(scheduled), 2)
        self.assertGreaterEqual(scheduled[1]["start_s"] - scheduled[0]["start_s"], 0.2)
        for layer in scheduled:
            self.assertAlmostEqual(layer["start_s"] * fps, round(layer["start_s"] * fps))
            self.assertAlmostEqual(layer["end_s"] * fps, round(layer["end_s"] * fps))
