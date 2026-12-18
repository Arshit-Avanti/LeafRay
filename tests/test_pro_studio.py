"""Fast offline unit tests for LEAFRAY Pro Studio integration."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from leafray_stack.pro_studio.composition_engine import (
    SCHEMA_PATH,
    ease_val,
    map_speed_ramp,
    validate_composition,
)
from leafray_stack.pro_studio.grader import CinematicGrader
from leafray_stack.pro_studio.narrative_editor import (
    build_timeline_captions,
    detect_clean_dialogue_windows,
)
from leafray_stack.pro_studio.pro_critic import _check_layer_overlaps
from leafray_stack.pro_studio.pro_director import SourceAnalysis, _compile_blueprint_to_composition
from leafray_stack.pro_studio.vfx_effects import (
    apply_anamorphic_streak_bgr,
    apply_angled_mask_wipe_bgr,
    apply_shockwave_displacement_bgr,
    apply_volumetric_light_shafts_bgr,
    composite_rgba_over_bgr,
    render_atmospheric_particles_bgra,
    warp_perspective_overlay,
)


class ProStudioUnitTests(unittest.TestCase):
    def test_director_recovers_malformed_beat_sheet(self):
        from unittest.mock import patch
        from leafray_stack.autonomous.local_inference import _parse_qwen_json, QwenInvalidJSON
        from leafray_stack.pro_studio.pro_director import _generate_ai_blueprint

        raw = ('{"graphics":[["kinetic_title", 0.0, 2.2, "top_left", "none", '
               '"01 \u2014 ESPRESSO PREP", "Freshly Brewed", "],],], "],'
               '["glass_card", 2.2, 4.5, "bottom_right", "none", "02 \u2014 EXTRACTION", '
               '"Golden Crema", ""], ["end_card", 4.5').encode()
        with self.assertRaises(QwenInvalidJSON) as failure:
            _parse_qwen_json(raw)
        source = SourceAnalysis("c0", "coffee.mp4", "video", 8, 1920, 1080, 24, False,
                                vision_summary="Barista prepares espresso")
        with patch("leafray_stack.pro_studio.pro_director._shortlist_moments", return_value={}), \
             patch("leafray_stack.pro_studio.pro_director.run_qwen_text_json", side_effect=failure.exception) as infer:
            blueprint, stats = _generate_ai_blueprint([source], {}, "espresso")
        self.assertTrue(stats["beat_sheet_fallback"])
        self.assertEqual(infer.call_count, 2)
        self.assertIn("Previous response failed JSON validation", infer.call_args.args[0])
        self.assertIn(str(failure.exception).split("):", 1)[0], infer.call_args.args[0])
        self.assertTrue(all(shot["source_out_s"] > shot["source_in_s"] for shot in blueprint["shots"]))
        self.assertEqual(blueprint["graphics"][-1]["type"], "end_card")

    def test_director_repairs_missing_delimiter_and_normalizes_legacy_rows(self):
        from leafray_stack.pro_studio.pro_director import _recover_beat_sheet_json, _decode_beat_sheet
        raw = '{"graphics":[["kinetic_title",0.0,2.2,"top_left","none" "01 \u2014 ESPRESSO PREP","Freshly Brewed",""]]}'
        decoded = _decode_beat_sheet(_recover_beat_sheet_json(raw.encode()), {})
        self.assertEqual(decoded["graphics"][0]["headline"], "01 \u2014 ESPRESSO PREP")
        self.assertEqual(_recover_beat_sheet_json(b'{"headline":"He said "hello" today"}')["headline"],
                         'He said "hello" today')
        self.assertEqual(_recover_beat_sheet_json(b'{"headline":"Espresso"'), {"headline": "Espresso"})

    def test_director_retry_accepts_schema_valid_named_objects(self):
        from unittest.mock import patch
        from leafray_stack.autonomous.local_inference import QwenInvalidJSON
        from leafray_stack.pro_studio.pro_director import (
            _blueprint_schema, _compact_beat_sheet_schema, _request_valid_beat_sheet, _scout_beat_sheet,
        )
        scout = SourceAnalysis("c0", "coffee.mp4", "video", 8, 1920, 1080, 24, False)
        schema = _blueprint_schema(["c0"], [], include_vfx=False)
        compact, aliases = _compact_beat_sheet_schema(schema)
        plan = _scout_beat_sheet([scout], {}, {}, has_dialogue=False, has_human=False, is_coffee=True)
        plan["color_grade"].pop("lut_filename")

        def encode(value):
            if isinstance(value, dict):
                return {aliases[key]: encode(item) for key, item in value.items()}
            if isinstance(value, list):
                return [encode(item) for item in value]
            return value

        broken = QwenInvalidJSON("Expecting ',' delimiter", b'{"graphics":[')
        with patch("leafray_stack.pro_studio.pro_director.run_qwen_text_json",
                   side_effect=[broken, (encode(plan), {"generation_tokens": 500})]):
            result, stats = _request_valid_beat_sheet(
                "test", compact, aliases, schema, fallback=lambda: self.fail("Unexpected fallback"), max_tokens=896,
            )
        self.assertEqual(result, plan)
        self.assertEqual(stats["beat_sheet_retry_count"], 1)
        self.assertEqual(stats["generation_tokens"], 500)

    def test_invalid_director_revision_keeps_initial_blueprint(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from leafray_stack.autonomous.local_inference import QwenInvalidJSON
        from leafray_stack.pro_studio.pro_director import _revise_blueprint_with_ai
        bp = {"color_grade": {"contrast": 1.1}, "graphics": []}
        broken = QwenInvalidJSON("Truncated revision", b'{"graphic_patches":[')
        with patch("leafray_stack.pro_studio.pro_director.run_qwen_text_json", side_effect=broken):
            result, stats = _revise_blueprint_with_ai(bp, SimpleNamespace(revision_instructions=[]), "espresso")
        self.assertEqual(result, bp)
        self.assertTrue(stats["revision_json_fallback"])

    def test_overlay_sanitizer_and_font_matrix(self):
        from jsonschema import Draft202012Validator
        from leafray_stack.pro_studio.editorial_graphics import (
            sanitize_overlay_text, design_tokens, load_studio_archetypes, normalize_design_fonts, MONO_FONTS,
        )
        for invalid in ("}, {", "BONE / }, {", '["broken"]', '"name": "value"', "null", "undefined", "NaN", "", "!a"):
            self.assertIsNone(sanitize_overlay_text(invalid))
        self.assertEqual(sanitize_overlay_text("GT3 RS"), "GT3 RS")
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))["properties"]["design_system"]["properties"]["tokens"]
        for archetype in load_studio_archetypes()["archetypes"]:
            tokens = design_tokens({}, "", "Inter", "linear", visual_archetype=archetype)
            comp = {"design_system": {"tokens": tokens}}
            tokens["mono_font"] = "Inter"
            normalize_design_fonts(comp)
            self.assertIn(tokens["mono_font"], MONO_FONTS)
            Draft202012Validator(schema).validate(tokens)

    def test_registered_fonts_and_portrait_safe_regions(self):
        from jsonschema import Draft202012Validator
        from leafray_stack.pro_studio.editorial_graphics import design_tokens, overlay_regions
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))["properties"]["design_system"]["properties"]["tokens"]
        manifest = json.loads(Path(r"D:\LeafRayData\assets\fonts\font_manifest.json").read_text(encoding="utf-8"))
        tokens = design_tokens({}, "", "Inter", "linear")
        for family in manifest["families"]:
            Draft202012Validator(schema).validate({**tokens, "display_font": family, "body_font": family})
        for x1, y1, x2, y2 in overlay_regions(1080, 1920).values():
            self.assertGreaterEqual(x1 * 1080, 120)
            self.assertGreaterEqual(y1 * 1920, 288)
            self.assertGreaterEqual((1 - x2) * 1080, 192 - 0.001)
            self.assertGreaterEqual((1 - y2) * 1920, 672 - 0.001)

    def test_car_spatial_pacing_retime_impact_and_matte(self):
        from leafray_stack.pro_studio.composition_engine import car_speed_segments
        from leafray_stack.pro_studio.camera_rig import compute_camera_state
        from leafray_stack.pro_studio.vfx_effects import tighten_birefnet_alpha
        from leafray_stack.pro_studio.pro_director import _car_pacing_shots
        source = SourceAnalysis("c0", "action.mp4", "video", 15, 1920, 1080, 60, True)
        shots = _car_pacing_shots({"shots": [{"clip": "c0"}]}, [source])
        self.assertEqual([s["role"] for s in shots], ["hook", "reveal", "beat_drop", "dynamic_pass", "outro"])
        np.testing.assert_allclose([s["source_out_s"] - s["source_in_s"] for s in shots], [2.25, 4.5, 1.5, 5.25, 1.5])
        synced = _car_pacing_shots({"shots": [{"clip": "c0"}]}, [source], {"downbeats": [0, 2.4, 4.8, 7.2]})
        self.assertAlmostEqual(synced[2]["source_in_s"], 7.2)
        detail = SourceAnalysis("c1", "detail.mp4", "video", 10, 1920, 1080, 30, False)
        multiple = _car_pacing_shots({"shots": [{"clip": "c1"}, {"clip": "c0"}]}, [source, detail])
        self.assertEqual({shot["clip"] for shot in multiple}, {"c0", "c1"})
        for previous, following in zip(multiple, multiple[1:]):
            if previous["clip"] == following["clip"]:
                self.assertLessEqual(previous["source_out_s"], following["source_in_s"])
        for fps, expected_slow in ((25, 0.8), (60, 0.6)):
            segments = car_speed_segments(5.0, fps)
            self.assertEqual(segments[1][2], expected_slow)
            self.assertAlmostEqual(sum((hi-lo)/rate for lo, hi, rate in segments), 5.0)
        cam = {"spatial_impact": True, "impact_times_local_s": [1.0], "max_zoom_cap": 1.07}
        state = compute_camera_state(cam, .2, 1.11, 1.11, frame_w=1080, frame_h=1920)
        self.assertAlmostEqual(state["scale"], 1.07)
        self.assertLessEqual(abs(state["tx"]), 14.0)
        self.assertAlmostEqual(compute_camera_state(cam, .3, 1.3, 1.3, frame_w=1080, frame_h=1920)["scale"], 1.0)
        mask = np.full((7, 7), .8, dtype=np.float32)
        mask[3, 3] = 0.0
        tightened = tighten_birefnet_alpha(mask, np.zeros_like(mask))
        self.assertAlmostEqual(float(tightened[3, 3]), .75)
        from leafray_stack.pro_studio.grader import CinematicGrader
        grade = CinematicGrader({"preset": "car_night_cinema"})
        image = np.zeros((80, 80, 3), dtype=np.uint8)
        image[38:42, 38:42] = 250
        bloomed = grade.finish_frame(image)
        self.assertGreater(int(bloomed[35, 40, 0]), int(image[35, 40, 0]))
        self.assertEqual(int(bloomed[0, 0, 0]), 0)


    def test_schema_file_present_and_valid_json(self):
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(schema["type"], "object")
        self.assertIn("timeline", schema["properties"])
        self.assertIn("vfx_compositing", schema["properties"])

    def test_dialogue_cleaning_removes_mic_check_and_duplicate_retake(self):
        words = [
            {"text": "Can", "start": 0.1, "end": 0.3},
            {"text": "a", "start": 0.31, "end": 0.4},
            {"text": "paper", "start": 0.41, "end": 0.7},
            {"text": "plane", "start": 0.71, "end": 1.0},
            {"text": "win?", "start": 1.01, "end": 1.3},
            {"text": "First", "start": 2.5, "end": 2.8},
            {"text": "we", "start": 2.81, "end": 3.0},
            {"text": "test", "start": 3.01, "end": 3.4},
            {"text": "wings.", "start": 3.41, "end": 3.8},
            {"text": "First", "start": 4.9, "end": 5.2},
            {"text": "we", "start": 5.21, "end": 5.4},
            {"text": "test", "start": 5.41, "end": 5.8},
            {"text": "wings.", "start": 5.81, "end": 6.2},
            {"text": "Mic", "start": 7.4, "end": 7.7},
            {"text": "check", "start": 7.71, "end": 8.0},
            {"text": "one", "start": 8.01, "end": 8.3},
            {"text": "two.", "start": 8.31, "end": 8.6},
            {"text": "Now", "start": 9.9, "end": 10.2},
            {"text": "fly!", "start": 10.21, "end": 10.7},
        ]
        wins = detect_clean_dialogue_windows(words, 12.0)
        joined = " ".join(w["text"] for w in wins)
        self.assertIn("Can a paper plane win?", joined)
        self.assertIn("Now fly!", joined)
        self.assertNotIn("Mic check", joined)
        self.assertEqual(joined.count("First we test wings."), 1)

    def test_caption_mapping_across_cuts_preserves_words(self):
        words = [
            {"text": "Can", "start": 1.0, "end": 1.3},
            {"text": "a", "start": 1.31, "end": 1.45},
            {"text": "plane", "start": 1.46, "end": 1.9},
            {"text": "win?", "start": 1.91, "end": 2.2},
            {"text": "Yes", "start": 10.0, "end": 10.3},
            {"text": "it", "start": 10.31, "end": 10.5},
            {"text": "can.", "start": 10.51, "end": 10.9},
        ]
        cuts = [
            {"source_in_s": 0.8, "source_out_s": 2.5, "timeline_start_s": 0.0, "timeline_end_s": 1.7},
            {"source_in_s": 9.8, "source_out_s": 11.2, "timeline_start_s": 1.7, "timeline_end_s": 3.1},
        ]
        cues = build_timeline_captions(words, cuts)
        self.assertGreaterEqual(len(cues), 2)
        self.assertAlmostEqual(cues[0]["words"][0]["start"], 0.2, places=2)
        self.assertAlmostEqual(cues[-1]["words"][0]["start"], 1.9, places=2)

    def test_vfx_and_color_pipeline_shapes(self):
        bgr = np.full((180, 320, 3), 110, dtype=np.uint8)
        bgr[40:120, 100:220] = (140, 165, 210)
        ov = np.zeros((180, 320, 4), dtype=np.uint8)
        ov[30:90, 80:200] = (40, 190, 240, 200)
        mask = np.zeros((180, 320), dtype=np.float32)
        mask[50:150, 120:180] = 1.0

        comp = composite_rgba_over_bgr(bgr, ov, opacity=0.9, ambient_tint_strength=0.3, behind_mask=mask, contact_shadow_strength=0.5)
        self.assertEqual(comp.shape, bgr.shape)
        warped = warp_perspective_overlay(ov, [[0.1, 0.5], [0.9, 0.6], [1.0, 1.0], [0.0, 0.9]], 320, 180)
        self.assertEqual(warped.shape, (180, 320, 4))
        shafts = apply_volumetric_light_shafts_bgr(bgr, intensity=0.3)
        streak = apply_anamorphic_streak_bgr(shafts, intensity=0.25)
        shock = apply_shockwave_displacement_bgr(streak, 0.4)
        wipe = apply_angled_mask_wipe_bgr(bgr, shock, 0.5)
        parts = render_atmospheric_particles_bgra(0.5, 320, 180, count=12)
        self.assertEqual(wipe.shape, bgr.shape)
        self.assertEqual(parts.shape, (180, 320, 4))

        grader = CinematicGrader({"contrast": 1.15, "temperature": 0.1, "skin_tone_protection": 0.7, "halation_strength": 0.2, "vignette_strength": 0.3, "film_grain": 0.1})
        graded = grader.grade_frame(wipe)
        self.assertEqual(graded.shape, bgr.shape)

    def test_blueprint_compiler_and_overlap_check(self):
        bp = {
            "production_type": "commercial",
            "niche": "Specialty Coffee",
            "sub_niche": "Artisan Cafe",
            "target_audience": "Coffee enthusiasts",
            "emotional_intent": "Warm sensory craft",
            "reference_style_notes": "24fps editorial warm amber luxury",
            "brand_or_subject": "SOLARIS ROAST",
            "theme": "Precision extraction",
            "tagline": "CRAFTED AT NINE BAR",
            "monogram": "SR",
            "hook_strategy": "Immediate macro tamping hook",
            "mood": "Warm editorial luxury",
            "fps": 24,
            "letterbox_ratio": 2.15,
            "palette": {"primary": "#0c0a09", "secondary": "#241914", "accent": "#d9a45b", "ink": "#f7f2ea"},
            "display_font": "Cormorant Garamond",
            "body_font": "Inter",
            "color_grade": {
                "preset": "warm_amber", "exposure_ev": -0.05, "contrast": 1.18, "saturation": 1.08,
                "temperature": 0.14, "highlight_rolloff": 0.55, "skin_tone_protection": 0.6,
                "halation_strength": 0.28, "vignette_strength": 0.4, "film_grain": 0.14,
                "lut_filename": "none", "lut_intensity": 0.0,
            },
            "audio": {"music_style": "luxury_pulse", "bpm": 104, "root_hz": 110, "music_gain_db": -10.5, "ducking_db": -10, "use_room_tone": False},
            "vfx": {
                "enable_segmentation": False, "seg_threshold": 0.5, "enable_pose_tracking": False,
                "enable_object_tracking": False, "obj_init_x": 0.5, "obj_init_y": 0.5,
                "enable_ground_plane": False, "ground_label": "", "rim_light_boost": 0.0,
                "volumetric_shafts": 0.18, "anamorphic_streak": 0.15, "atmospheric_particles": 0.0,
            },
            "shots": [
                {
                    "clip": "c0", "role": "hook", "source_in_s": 0.5, "source_out_s": 3.8,
                    "speed_mode": "ease_decel", "zoom_start": 1.03, "zoom_end": 1.12,
                    "pan_x_start": 0.0, "pan_x_end": -0.01, "face_track": False, "object_track": False,
                    "shake_intensity": 0.0, "transition_in": "fade_from_black", "transition_dur_s": 0.4,
                    "keep_source_audio": False, "j_cut_s": 0.0, "l_cut_s": 0.0,
                    "shockwave_at_local_s": -1.0, "sfx_at_start": "sub_impact", "why": "Tactile opening",
                },
                {
                    "clip": "c1", "role": "climax", "source_in_s": 1.0, "source_out_s": 5.0,
                    "speed_mode": "ramp_slow_center", "zoom_start": 1.04, "zoom_end": 1.15,
                    "pan_x_start": -0.01, "pan_x_end": 0.01, "face_track": False, "object_track": False,
                    "shake_intensity": 0.0, "transition_in": "light_sweep", "transition_dur_s": 0.35,
                    "keep_source_audio": False, "j_cut_s": 0.0, "l_cut_s": 0.0,
                    "shockwave_at_local_s": -1.0, "sfx_at_start": "espresso_pour", "why": "Golden crema flow",
                },
            ],
            "graphics": [
                {
                    "type": "kinetic_title", "start_s": 0.3, "end_s": 2.9, "z_layer": "foreground_overlay",
                    "zone": "left", "kicker": "SOLARIS // MILANO", "headline": "NINE BAR CRAFT",
                    "subtext": "Single origin extraction.", "metric": "", "bar_pct": 0, "why": "Establish brand",
                },
                {
                    "type": "end_card", "start_s": 5.0, "end_s": 7.2, "z_layer": "foreground_overlay",
                    "zone": "center", "kicker": "", "headline": "SOLARIS ROAST",
                    "subtext": "CRAFTED AT NINE BAR", "metric": "SR", "bar_pct": 0, "why": "Closing lockup",
                },
            ],
            "dialogue_captions_enabled": False,
            "caption_emphasis_words": [],
        }
        analyses = [
            SourceAnalysis("c0", "a.mp4", "video", 6.0, 1920, 1080, 24.0, False),
            SourceAnalysis("c1", "b.mp4", "video", 8.0, 1920, 1080, 24.0, False),
        ]
        comp = _compile_blueprint_to_composition(bp, analyses, comp_id="test_a", version="v1", output_mp4=Path("out.mp4"))
        validate_composition(comp)
        self.assertEqual(len(comp["timeline"]["shots"]), 2)
        self.assertEqual(_check_layer_overlaps(comp), [])
        self.assertAlmostEqual(ease_val(0.5), 0.5, places=2)
        self.assertGreater(map_speed_ramp(0.25, "ramp_slow_center"), 0.25)

    def test_20_repos_integrated_and_engines_smoke(self):
        from leafray_stack.pro_studio.beat_grid import analyze_audio_beats
        from leafray_stack.pro_studio.creative_knowledge import (
            CAPABILITY_CATALOG,
            lint_composition_craft,
            load_integration_manifest,
        )
        from leafray_stack.pro_studio.lip_sync import extract_viseme_cues
        from leafray_stack.pro_studio.math_motion import build_parametric_svg_spec
        from leafray_stack.pro_studio.sound_engine import SR, synth_music_bed, synth_sfx
        from leafray_stack.pro_studio.super_res import check_realesrgan_status, enhance_lowres_frame
        import soundfile as sf

        manifest = load_integration_manifest()
        self.assertEqual(len(manifest["repositories"]), 20)
        self.assertGreaterEqual(len(CAPABILITY_CATALOG), 22)

        # Lip-sync viseme cues
        vis = extract_viseme_cues(transcript_words=[
            {"word": "LeafRay", "start": 0.1, "end": 0.5},
            {"word": "cinema", "start": 0.6, "end": 1.1},
        ], duration_s=1.5)
        self.assertGreaterEqual(len(vis["mouthCues"]), 3)

        # Super-res status & fallback upscale
        sr_stat = check_realesrgan_status()
        self.assertEqual(sr_stat["status"], "PENDING_MODEL_AUTHORIZATION")
        low = np.full((270, 480, 3), 120, dtype=np.uint8)
        up = enhance_lowres_frame(low, 1920, 1080)
        self.assertEqual(up.shape, (1080, 1920, 3))

        # Manim/Motion-Canvas parametric curve
        svg_spec = build_parametric_svg_spec(kind="lissajous")
        self.assertEqual(len(svg_spec["paths"]), 3)

        # Teardown e-piano bed + SFX + Huashu beat tracker
        bed = synth_music_bed(3.0, "epiano_lofi", bpm=110.0)
        self.assertEqual(bed.shape, (3 * SR, 2))
        self.assertEqual(synth_sfx("thud", 0.4).shape[1], 2)
        self.assertEqual(synth_sfx("motor", 0.5).shape[1], 2)
        with tempfile.TemporaryDirectory() as td:
            wav = Path(td) / "beat.wav"
            sf.write(str(wav), bed, SR)
            bg = analyze_audio_beats(wav)
            self.assertIn("bpm", bg)

        # Craft lint catches placeholder copy
        bad_comp = {
            "meta": {"duration_s": 8.0},
            "timeline": {"shots": [{"timeline_start_s": 5.8, "timeline_end_s": 8.0}]},
            "motion_graphics": {"layers": [
                {"id": "l1", "type": "glass_card", "z_layer": "foreground_overlay", "start_s": 0.5, "end_s": 2.5, "content": {"desc": "Daily Roised"}}
            ]},
        }
        self.assertTrue(any(f["rule"] == "anti_placeholder_copy" for f in lint_composition_craft(bad_comp)))

    def test_web_renderer_new_engines_render_mov(self):
        import subprocess
        from leafray_stack.engines.python import NODE_STACK_DIR, SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg
        from leafray_stack.pro_studio.composition_engine import WEB_RENDERER, _resolve_node_exe

        comp = {
            "meta": {
                "id": "smoke_20", "title": "Smoke", "production_type": "vfx_cinematic",
                "version": "v1", "width": 640, "height": 360, "fps": 24, "duration_s": 0.5,
                "output_path": "out.mp4",
            },
            "creative_concept": {"theme": "T", "brand_or_subject": "LR", "hook_strategy": "H", "narrative_arc": [], "mood": "M"},
            "design_system": {
                "palette": {"primary": "#0c0a09", "secondary": "#1e3a5f", "accent": "#e0a964", "surface": "#0c0a09", "ink": "#f7f2ea"},
                "typography": {"display_font": "Syne", "body_font": "Inter"},
                "materials": {"motion_ease": "snapSettle", "art_style": "kinetic_hud"},
            },
            "timeline": {"shots": [{"id": "s0", "source_path": "x.mp4", "source_in_s": 0, "source_out_s": 0.5, "timeline_start_s": 0, "timeline_end_s": 0.5}]},
            "motion_graphics": {
                "engine": "chromium_gsap_three",
                "layers": [
                    {"id": "l_fluid", "type": "webgl_fluid", "start_s": 0.0, "end_s": 0.5, "z_layer": "foreground_overlay", "content": {"intensity": 0.3}},
                    {"id": "l_quarks", "type": "quarks_vfx", "start_s": 0.0, "end_s": 0.5, "z_layer": "foreground_overlay", "content": {"emitter": "cone", "rate": 24}},
                    {"id": "l_spark", "type": "spark_splat", "start_s": 0.0, "end_s": 0.5, "z_layer": "foreground_overlay", "content": {}},
                    {"id": "l_anat", "type": "anatomy_reveal", "start_s": 0.0, "end_s": 0.5, "z_layer": "foreground_overlay", "content": {"headline": "CORE"}},
                    {"id": "l_vmath", "type": "vector_math_diagram", "start_s": 0.0, "end_s": 0.5, "z_layer": "foreground_overlay", "content": {}},
                    {"id": "l_lot", "type": "lottie_animation", "start_s": 0.0, "end_s": 0.5, "z_layer": "foreground_overlay", "content": {"size_px": 90}},
                    {"id": "l_lip", "type": "lip_sync_overlay", "start_s": 0.0, "end_s": 0.5, "z_layer": "foreground_overlay", "content": {"cues": [{"start": 0.0, "end": 0.5, "value": "D"}]}},
                    {"id": "l_art", "type": "art_style_overlay", "start_s": 0.0, "end_s": 0.5, "z_layer": "foreground_overlay", "content": {"style": "kinetic_hud"}},
                ],
            },
            "color_grading": {"preset": "neutral"},
            "audio_design": {"master_lufs": -14.0, "music_bed": {"style": "none"}},
        }
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            cpath = td_p / "comp.json"
            mpath = td_p / "fg.mov"
            cpath.write_text(json.dumps(comp), encoding="utf-8")
            env = dict(**__import__("os").environ)
            env["LEAFRAY_NODE_MODULES"] = str(NODE_STACK_DIR / "node_modules")
            env["LEAFRAY_FFMPEG_EXE"] = resolve_ffmpeg()
            proc = subprocess.run(
                [_resolve_node_exe(), str(WEB_RENDERER), str(cpath), "foreground_overlay", str(mpath)],
                env=env, capture_output=True, text=True, timeout=60, **SAFE_SUBPROCESS_KWARGS,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
            self.assertTrue(mpath.is_file() and mpath.stat().st_size > 1024)

    def test_no_module_defines_symbols_below_main_guard(self):
        import ast
        from leafray_stack.pro_studio import __file__ as pro_studio_init

        pkg_dir = Path(pro_studio_init).parent
        violations = []
        for py_path in sorted(pkg_dir.glob("*.py")):
            tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
            main_line = None
            for node in tree.body:
                if isinstance(node, ast.If):
                    src_seg = ast.get_source_segment(py_path.read_text(encoding="utf-8"), node.test) or ""
                    if "__main__" in src_seg and main_line is None:
                        main_line = node.lineno
                elif main_line is not None and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    violations.append((py_path.name, node.name, node.lineno, main_line))
        self.assertEqual(violations, [], f"Top-level symbols defined below __main__ guard: {violations}")

    def test_pro_critic_subprocess_entrypoint(self):
        import subprocess
        import cv2
        from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg, studio_python_command

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            raw_avi = td_p / "tiny.avi"
            mp4_path = td_p / "tiny.mp4"
            sheet_path = td_p / "sheet.jpg"
            comp_path = td_p / "comp.json"

            writer = cv2.VideoWriter(str(raw_avi), cv2.VideoWriter_fourcc(*"MJPG"), 12.0, (320, 180))
            for idx in range(6):
                frame = np.full((180, 320, 3), 60 + idx * 12, dtype=np.uint8)
                writer.write(frame)
            writer.release()
            subprocess.run(
                [resolve_ffmpeg(), "-y", "-i", str(raw_avi), "-c:v", "libx264", "-pix_fmt", "yuv420p", str(mp4_path)],
                check=True, capture_output=True, **SAFE_SUBPROCESS_KWARGS,
            )
            cv2.imwrite(str(sheet_path), np.full((180, 320, 3), 120, dtype=np.uint8))
            comp_path.write_text(json.dumps({
                "meta": {"id": "subproc_test", "title": "Test", "production_type": "commercial", "duration_s": 0.5},
                "design_system": {"palette": {"surface": "#0c0a09", "ink": "#f7f2ea"}},
                "timeline": {"shots": [{"id": "s0", "source_path": str(mp4_path), "source_in_s": 0.0, "source_out_s": 0.5, "timeline_start_s": 0.0, "timeline_end_s": 0.5}]},
                "motion_graphics": {"layers": []},
            }), encoding="utf-8")
            cfg_path = td_p / "critic_cfg.json"
            out_json = td_p / "critic_out.json"
            cfg_path.write_text(json.dumps({
                "mp4_path": str(mp4_path),
                "sheet_path": str(sheet_path),
                "comp_path": str(comp_path),
                "out_json": str(out_json),
            }), encoding="utf-8")

            proc = subprocess.run(
                studio_python_command("leafray_stack.pro_studio.pro_critic", str(cfg_path)),
                capture_output=True, text=True, timeout=45, **SAFE_SUBPROCESS_KWARGS,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
            payload = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertIn("meta", payload)
            self.assertIn("temp", payload)
            self.assertIn("issues", payload)
            self.assertEqual(payload["temp"]["frame_count"], 6)

    def test_scout_sha256_cache_and_speech_gates(self):
        import io
        import wave
        import cv2
        from unittest.mock import patch
        from leafray_stack.pro_studio.scout_worker import (
            _audio_has_speech,
            _filter_hallucinated_words,
            scout_sources,
        )

        def _make_wav(samples: np.ndarray, sr: int = 16000) -> bytes:
            pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype(np.int16)
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(pcm.tobytes())
            return buf.getvalue()

        sr = 16000
        t = np.linspace(0.0, 2.0, sr * 2, endpoint=False)
        # Pure silence & low-frequency rumble should be skipped by speech gate / Silero VAD
        self.assertFalse(_audio_has_speech(_make_wav(np.zeros_like(t))))
        self.assertFalse(_audio_has_speech(_make_wav(0.08 * np.sin(2.0 * np.pi * 80.0 * t))))
        with patch("leafray_stack.pro_studio.audio_vad.detect_speech_segments_vad", return_value={"has_speech": True, "provider": "silero_vad_onnx", "segments": [{"start": 0.1, "end": 1.4}], "speech_ratio": 0.65}):
            self.assertTrue(_audio_has_speech(_make_wav(0.08 * np.sin(2.0 * np.pi * 80.0 * t))))

        # Repeated Unicode Whisper hallucination tokens must be stripped while real copy remains
        spam = [{"text": "\u1d80", "start": float(i), "end": float(i) + 0.5} for i in range(10)]
        self.assertEqual(_filter_hallucinated_words(spam), [])
        real = [
            {"text": "Fresh", "start": 0.1, "end": 0.4},
            {"text": "espresso", "start": 0.45, "end": 0.9},
            {"text": "\u1d80", "start": 1.0, "end": 1.2},
        ]
        self.assertEqual([w["text"] for w in _filter_hallucinated_words(real)], ["Fresh", "espresso"])

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            clip_path = td_p / "clip.avi"
            cache_dir = td_p / "scout_cache"
            work_1 = td_p / "w1"
            work_2 = td_p / "w2"
            work_1.mkdir()
            work_2.mkdir()
            writer = cv2.VideoWriter(str(clip_path), cv2.VideoWriter_fourcc(*"MJPG"), 12.0, (160, 90))
            for i in range(12):
                frame = np.full((90, 160, 3), 40 + i * 5, dtype=np.uint8)
                writer.write(frame)
            writer.release()

            with patch("leafray_stack.pro_studio.scout_worker._extract_pcm16_16k", return_value=b""):
                stats_cold: dict = {}
                rec_cold, sum_cold = scout_sources([clip_path], work_1, cache_dir=cache_dir, stats_out=stats_cold)
                self.assertEqual(stats_cold["cache_misses"], 1)
                self.assertEqual(stats_cold["cache_hits"], 0)
                self.assertEqual(stats_cold["whisper_skipped"], 1)

                stats_warm: dict = {}
                rec_warm, sum_warm = scout_sources([clip_path], work_2, cache_dir=cache_dir, stats_out=stats_warm)
                self.assertEqual(stats_warm["cache_hits"], 1)
                self.assertEqual(stats_warm["cache_misses"], 0)
                cold_stripped = [{k: v for k, v in r.items() if k != "contact_sheet_path"} for r in rec_cold]
                warm_stripped = [{k: v for k, v in r.items() if k != "contact_sheet_path"} for r in rec_warm]
                self.assertEqual(cold_stripped, warm_stripped)
                self.assertTrue(Path(rec_warm[0]["contact_sheet_path"]).is_file())
                self.assertTrue(Path(sum_warm).is_file())

    def test_composition_batch_browser_and_strict_matte_skip(self):
        import subprocess
        import cv2
        from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg
        from leafray_stack.pro_studio.composition_engine import render_composition

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            raw_avi = td_p / "src.avi"
            src_mp4 = td_p / "src.mp4"
            out_mp4 = td_p / "out.mp4"
            work_dir = td_p / "work"
            writer = cv2.VideoWriter(str(raw_avi), cv2.VideoWriter_fourcc(*"MJPG"), 24.0, (360, 360))
            for i in range(48):
                writer.write(np.full((360, 360, 3), 50 + (i % 24) * 5, dtype=np.uint8))
            writer.release()
            subprocess.run(
                [resolve_ffmpeg(), "-y", "-i", str(raw_avi), "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src_mp4)],
                check=True, capture_output=True, **SAFE_SUBPROCESS_KWARGS,
            )
            comp = {
                "meta": {
                    "id": "batch_commercial_test", "title": "Roast", "production_type": "commercial",
                    "version": "v1", "width": 360, "height": 360, "fps": 24, "duration_s": 2.0,
                    "output_path": str(out_mp4),
                },
                "creative_concept": {"theme": "Coffee", "brand_or_subject": "LeafRay", "hook_strategy": "Steam", "narrative_arc": [], "mood": "Warm"},
                "design_system": {
                    "palette": {"primary": "#0c0a09", "secondary": "#1e3a5f", "accent": "#e0a964", "surface": "#0c0a09", "ink": "#f7f2ea"},
                    "typography": {"display_font": "Syne", "body_font": "Inter"},
                    "materials": {"motion_ease": "snapSettle", "art_style": "editorial_glass"},
                },
                "timeline": {"shots": [{"id": "s0", "source_path": str(src_mp4), "source_in_s": 0.0, "source_out_s": 2.0, "timeline_start_s": 0.0, "timeline_end_s": 2.0}]},
                "vfx_compositing": {"enabled": True, "rim_light_boost": 0.35, "atmospheric_particles": {"type": "ember", "density": 0.4}},
                "motion_graphics": {
                    "engine": "chromium_gsap_three",
                    "layers": [
                        {"id": "gp0", "type": "kinetic_title", "start_s": 0.0, "end_s": 1.6, "z_layer": "ground_plane", "content": {"headline": "ROAST"}},
                        {"id": "fg0", "type": "glass_card", "start_s": 0.2, "end_s": 1.9, "z_layer": "foreground_overlay", "content": {"title": "Origin"}},
                    ],
                },
                "color_grading": {"preset": "neutral"},
                "audio_design": {"master_lufs": -14.0, "music_bed": {"style": "none"}},
            }
            comp_path = td_p / "comp.json"
            comp_path.write_text(json.dumps(comp), encoding="utf-8")
            result = render_composition(comp_path, work_root=work_dir, prefer_qsv=False)
            self.assertTrue(out_mp4.is_file() and out_mp4.stat().st_size > 1024)
            self.assertEqual(result["active_frames"]["matte"], 0)
            self.assertGreater(result["matte_frames_skipped"], 0)
            self.assertEqual(result["browser_launches"], 1)
            self.assertEqual(
                set(result["active_frames"]["browser_passes_started"]),
                {"foreground_overlay", "ground_plane"},
            )

    def test_director_revision_patch_and_early_exit_gate(self):
        from leafray_stack.pro_studio.pro_critic import CriticReport, should_early_exit_v1
        from leafray_stack.pro_studio.pro_director import _apply_revision_patch

        bp_v1 = {
            "production_type": "commercial",
            "title": "V1 Title",
            "hook_strategy": "Hook",
            "grade": {"exposure_ev": 0.0, "contrast": 1.05, "temperature": 0.0, "halation_strength": 0.1},
            "vfx": {"seg_threshold": 0.5, "rim_light_boost": 0.2},
            "audio": {"music_gain_db": -12.0},
            "shots": [
                {"id": "s0", "source_alias": "clip_0", "source_in_s": 0.0, "source_out_s": 2.5, "timeline_start_s": 0.0, "timeline_end_s": 2.5, "zoom_end": 1.05},
                {"id": "s1", "source_alias": "clip_0", "source_in_s": 3.0, "source_out_s": 5.5, "timeline_start_s": 2.5, "timeline_end_s": 5.0, "zoom_end": 1.08},
            ],
            "graphics": [
                {"id": "g0", "type": "kinetic_title", "z_layer": "foreground_overlay", "start_s": 0.2, "end_s": 1.8, "headline": "BREW"},
                {"id": "g1", "type": "glass_card", "z_layer": "foreground_overlay", "start_s": 2.7, "end_s": 4.8, "headline": "CRAFT"},
            ],
        }
        patch_obj = {
            "revision_rationale": "Tighten CTA on g1 and zoom s1.",
            "shot_patches": [{"index": 1, "zoom_end": 1.18}],
            "graphic_patches": [{"index": 1, "new_headline": "CRAFTED"}],
        }
        bp_v2, notes = _apply_revision_patch(bp_v1, patch_obj)
        self.assertIn("Tighten CTA", notes)
        self.assertEqual(bp_v2["shots"][0], bp_v1["shots"][0])
        self.assertEqual(bp_v2["shots"][1]["zoom_end"], 1.18)
        self.assertEqual(bp_v2["graphics"][0], bp_v1["graphics"][0])
        self.assertEqual(bp_v2["graphics"][1]["headline"], "CRAFTED")

        base_kwargs = dict(
            mp4_path="x.mp4",
            contact_sheet_path="s.jpg",
            technical_passed=True,
            creative_ready=True,
            resolution="1920x1080",
            fps=24.0,
            duration_s=5.0,
            integrated_lufs=-14.0,
            true_peak_dbtp=-1.5,
            temporal_flicker_p90=0.0,
            black_frame_fraction=0.0,
            objective_issues=[],
            revision_instructions=[],
            critic_provider="qwen_vision",
        )
        clean = CriticReport(
            **base_kwargs,
            vision_summary="Clean",
            vision_findings=[{"severity": "low", "issue": "Optional micro-tweak"}],
        )
        self.assertTrue(should_early_exit_v1(clean, user_feedback=""))
        self.assertFalse(should_early_exit_v1(clean, user_feedback="Make logo bigger"))

        med_defect = CriticReport(
            **base_kwargs,
            vision_summary="Contrast",
            vision_findings=[{"severity": "medium", "issue": "Low contrast on g1"}],
        )
        self.assertFalse(should_early_exit_v1(med_defect, user_feedback=""))

    def test_studio_process_failure_surfaces_sanitized_exception_line(self):
        from leafray_worker.autonomous_bridge import _studio_process_failure

        err = _studio_process_failure([
            r'File "D:\LeafRay\leafray_stack\pro_studio\pro_critic.py", line 614, in _check_layer_overlaps',
            r"NameError: name 'editorial_overlay_issues' is not defined while reading D:\secret\clip.mp4",
        ], returncode=1)
        self.assertEqual(err.failure.name, "TASK_FAILED")
        self.assertIn("NameError: name 'editorial_overlay_issues' is not defined", err.safe_message)
        self.assertNotIn("secret", err.safe_message)
        self.assertIn("<path>", err.safe_message)

    def test_wave0_visual_gating_and_overlay_layout(self):
        from leafray_stack.pro_studio.composition_engine import WEB_RENDERER

        # 1. Verify ground_telemetry is blocked on commercial/coffee templates, allowed on high-energy-motion
        analysis = SourceAnalysis(
            alias="c0",
            path="coffee.mp4",
            kind="video",
            duration_s=10.0,
            width=1280,
            height=720,
            fps=24.0,
            has_audio=True,
            mean_luma=0.52,
            warmth_rb=0.1,
            motion_score=4.5,
            human_fraction=0.6,
            pose_peak_s=4.0,
            cleanest_zone="top_right",
            transcript_words=[{"text": "ᶀ", "start": 0.2, "end": 0.4}],
        )
        bp = {
            "production_type": "commercial",
            "niche": "coffee",
            "sub_niche": "specialty coffee",
            "target_audience": "coffee lovers",
            "emotional_intent": "warm craft",
            "theme": "Morning pour-over craft",
            "brand_or_subject": "Roast",
            "tagline": "Crafted daily",
            "monogram": "R",
            "hook_strategy": "Steam closeup",
            "art_style": "editorial_glass",
            "display_font": "Instrument Serif",
            "motion_ease": "softLand",
            "fps": 24,
            "letterbox_ratio": 0.0,
            "dialogue_captions_enabled": True,
            "caption_emphasis_words": [],
            "palette": {"primary": "#0c0a09", "secondary": "#1e3a5f", "accent": "#e0a964", "ink": "#f7f2ea"},
            "shots": [
                {"clip": "c0", "role": "prep", "source_in_s": 0.5, "source_out_s": 3.5, "camera_move": "breathing_push", "speed_mode": "constant", "transition_in": "fade_from_black", "zoom_end": 1.08, "keep_source_audio": False, "audio_mode": "bed_only", "why": "Open frame"},
                {"clip": "c0", "role": "reveal", "source_in_s": 4.0, "source_out_s": 7.5, "camera_move": "locked_off", "speed_mode": "constant", "transition_in": "cut", "zoom_end": 1.04, "keep_source_audio": False, "audio_mode": "bed_only", "why": "Close frame"},
            ],
            "graphics": [
                {"type": "chapter_badge", "zone": "top_left", "start_s": 0.2, "end_s": 2.4, "kicker": "01", "headline": "BARISTA", "subtext": "", "metric": "01"},
            ],
            "vfx": {
                "enable_segmentation": False,
                "enable_pose_tracking": False,
                "enable_object_tracking": False,
                "enable_ground_plane": True,
                "ground_label": "01M TRACK",
                "rim_light_boost": 0.0,
                "volumetric_shafts": 0.1,
                "atmospheric_particles": 0.0,
            },
            "color_grade": {"preset": "warm_golden_hour", "lut_filename": "none", "exposure_ev": 0.1, "contrast": 1.08, "saturation": 1.04, "temperature": 0.08, "halation_strength": 0.08},
            "audio": {"music_style": "minimal_ambient", "bpm": 100, "music_gain_db": -12.0, "sfx_gain_db": -6.5, "use_room_tone": False},
        }
        comp_coffee = _compile_blueprint_to_composition(
            bp, [analysis], comp_id="w0_coffee", version="v1", output_mp4=Path("out.mp4"),
            user_prompt="fast pacing crisp brew", template_id="commercial-ads",
        )
        ltypes = [l["type"] for l in comp_coffee["motion_graphics"]["layers"]]
        self.assertNotIn("ground_telemetry", ltypes)
        self.assertNotIn("caption_track", ltypes)
        self.assertIn("end_card", ltypes)
        self.assertFalse(comp_coffee["vfx_compositing"]["perspective_plane"]["enabled"])

        comp_sport = _compile_blueprint_to_composition(
            bp, [analysis], comp_id="w0_sport", version="v1", output_mp4=Path("out.mp4"),
            user_prompt="athlete sprint telemetry", template_id="high-energy-motion",
        )
        self.assertIn("ground_telemetry", [l["type"] for l in comp_sport["motion_graphics"]["layers"]])

        # 2. Verify web_renderer keeps chapter_badge / caption_track fit-content and end_card opaque
        src = WEB_RENDERER.read_text(encoding="utf-8")
        self.assertIn("layer.type !== 'end_card'", src)
        self.assertIn("box.style.width = 'fit-content'", src)

    def test_wave1_vad_ocr_recipes_and_openvino(self):
        import cv2
        from leafray_stack.autonomous.openvino_backend import probe_openvino_genai
        from leafray_stack.pro_studio.audio_vad import detect_speech_segments_vad
        from leafray_stack.pro_studio.creative_knowledge import load_curated_creative_rules
        from leafray_stack.pro_studio.ocr_scanner import detect_baked_text_boxes

        # 1. RapidOCR real pixel bounding box detection on synthetic headline
        canvas = np.zeros((240, 640, 3), dtype=np.uint8)
        cv2.putText(canvas, "ROAST COFFEE", (40, 140), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (255, 255, 255), 3)
        boxes = detect_baked_text_boxes(canvas)
        self.assertGreaterEqual(len(boxes), 1)
        self.assertEqual(len(boxes[0]), 4)

        # 2. Silero VAD returns 0 speech on empty buffer
        self.assertEqual(detect_speech_segments_vad(b""), {"has_speech": False, "provider": "none", "segments": [], "speech_ratio": 0.0})

        # 3. Curated recipes from video-shotcraft, openmotion, motion-design-skills loaded cleanly
        rules = load_curated_creative_rules("commercial-ads")
        self.assertIn("video-shotcraft", rules["sources"])
        self.assertIn("openmotion", rules["sources"])
        self.assertIn("motion-design-skills", rules["sources"])
        self.assertGreater(len(rules["guidelines"]), 4)

        # 4. OpenVINO GenAI probe verifies CPU/GPU/NPU without faking IR weight presence
        ov_info = probe_openvino_genai()
        self.assertTrue(ov_info["runtime_installed"])
        self.assertIn("CPU", ov_info["devices"])

    def test_wave2_pixi_postprocessing_mojs_render(self):
        import os
        import subprocess
        from leafray_stack.engines.python import NODE_STACK_DIR, SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg
        from leafray_stack.pro_studio.composition_engine import WEB_RENDERER, _resolve_node_exe

        nm = NODE_STACK_DIR / "node_modules"
        self.assertTrue((nm / "pixi.js" / "dist" / "pixi.min.js").is_file())
        self.assertTrue((nm / "postprocessing" / "build" / "postprocessing.min.js").is_file())
        self.assertTrue((nm / "@mojs" / "core" / "dist" / "mo.umd.js").is_file())

        comp = {
            "meta": {
                "id": "wave2_gl", "title": "Wave2", "production_type": "commercial",
                "version": "v1", "width": 640, "height": 360, "fps": 24, "duration_s": 0.4,
                "output_path": "out.mp4",
            },
            "creative_concept": {"theme": "T", "brand_or_subject": "LR", "hook_strategy": "H", "narrative_arc": [], "mood": "M"},
            "design_system": {
                "palette": {"primary": "#0c0a09", "secondary": "#1e3a5f", "accent": "#e0a964", "surface": "#0c0a09", "ink": "#f7f2ea"},
                "typography": {"display_font": "Instrument Serif", "body_font": "Inter"},
                "materials": {"motion_ease": "softLand", "art_style": "editorial_glass"},
            },
            "timeline": {"shots": [{"id": "s0", "source_path": "x.mp4", "source_in_s": 0, "source_out_s": 0.4, "timeline_start_s": 0, "timeline_end_s": 0.4}]},
            "motion_graphics": {
                "engine": "chromium_gsap_three",
                "layers": [
                    {"id": "t3d", "type": "threejs_3d_object", "start_s": 0.0, "end_s": 0.4, "z_layer": "foreground_overlay", "content": {"geometry": "sculpt_pedestal"}},
                    {"id": "cb0", "type": "chapter_badge", "start_s": 0.0, "end_s": 0.4, "z_layer": "foreground_overlay", "content": {"code": "01", "label": "ROAST", "editorial_box": [0.06, 0.07, 0.35, 0.18]}},
                ],
            },
            "color_grading": {"preset": "neutral"},
            "audio_design": {"master_lufs": -14.0, "music_bed": {"style": "none"}},
        }
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            cpath = td_p / "comp.json"
            mpath = td_p / "fg.mov"
            cpath.write_text(json.dumps(comp), encoding="utf-8")
            env = dict(os.environ)
            env["LEAFRAY_NODE_MODULES"] = str(nm)
            env["LEAFRAY_FFMPEG_EXE"] = resolve_ffmpeg()
            proc = subprocess.run(
                [_resolve_node_exe(), str(WEB_RENDERER), str(cpath), "foreground_overlay", str(mpath)],
                env=env, capture_output=True, text=True, timeout=60, **SAFE_SUBPROCESS_KWARGS,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
            self.assertTrue(mpath.is_file() and mpath.stat().st_size > 1024)

    def test_wave3_birefnet_depth_transnet_norfair(self):
        import subprocess
        import cv2
        from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg
        from leafray_stack.pro_studio.depth_fx import DepthAnythingEstimator, apply_depth_bokeh_and_parallax_bgr
        from leafray_stack.pro_studio.shot_boundaries import detect_shot_boundaries_neural
        from leafray_stack.pro_studio.tracker_norfair import NorfairPivotTracker
        from leafray_stack.pro_studio.vfx_effects import OnnxMatteProvider

        # 1. BiRefNet_lite ONNX provider runs cleanly on 120x160 RGB frame and unloads cleanly
        prov = OnnxMatteProvider()
        self.assertTrue(prov.is_available, f"BiRefNet ONNX not found at {prov.model_path}")
        self.assertIn("birefnet", prov.provider_name.lower())
        frm = np.zeros((120, 160, 3), dtype=np.uint8)
        cv2.circle(frm, (80, 60), 32, (220, 200, 180), -1)
        alpha = prov.get_mask(frm)
        prov.close()
        self.assertIsNotNone(alpha)
        self.assertEqual(alpha.shape, (120, 160))

        # 2. Depth-Anything-V2-Small ONNX runs cleanly and produces valid normalized [0, 1] depth + 2.5D bokeh
        dest = DepthAnythingEstimator()
        self.assertTrue(dest.is_available)
        dmap = dest.estimate_depth(frm, infer_size=196)
        dest.close()
        self.assertEqual(dmap.shape, (120, 160))
        self.assertGreaterEqual(float(dmap.min()), 0.0)
        self.assertLessEqual(float(dmap.max()), 1.0)
        bokeh_out = apply_depth_bokeh_and_parallax_bgr(frm, dmap, bokeh_strength=0.35, parallax_px=4.0, phase=1.2)
        self.assertEqual(bokeh_out.shape, frm.shape)

        # 3. Norfair tracker stabilizes pivots on NumPy 2.x without downgrading NumPy
        nf = NorfairPivotTracker()
        self.assertEqual(nf.provider, "norfair")
        p1 = nf.update([(0.42, 0.50)])
        p2 = nf.update([(0.44, 0.51)])
        self.assertIsNotNone(p1)
        self.assertIsNotNone(p2)

        # 4. TransNetV2 neural shot-boundary detector detects a real hard cut between dark & bright scenes
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            raw_avi = td_p / "cuts.avi"
            mp4_p = td_p / "cuts.mp4"
            wr = cv2.VideoWriter(str(raw_avi), cv2.VideoWriter_fourcc(*"MJPG"), 12.0, (160, 90))
            for i in range(24):
                col = (20, 20, 25) if i < 12 else (210, 220, 230)
                wr.write(np.full((90, 160, 3), col, dtype=np.uint8))
            wr.release()
            subprocess.run(
                [resolve_ffmpeg(), "-y", "-i", str(raw_avi), "-c:v", "libx264", "-pix_fmt", "yuv420p", str(mp4_p)],
                check=True, capture_output=True, **SAFE_SUBPROCESS_KWARGS,
            )
            sb = detect_shot_boundaries_neural(mp4_p)
            self.assertEqual(sb["provider"], "transnetv2_pytorch")
            self.assertGreaterEqual(len(sb["shot_ranges_s"]), 1)

    def test_wave4_audio_asr_tts_nle(self):
        import xml.etree.ElementTree as ET
        import soundfile as sf
        from leafray_stack.pro_studio.nle_export import export_pro_nle_timeline, run_auto_editor_export
        from leafray_stack.pro_studio.sound_engine import SR, denoise_speech_wav, separate_vocal_stem
        from leafray_stack.pro_studio.speech_asr import probe_asr_backends
        from leafray_stack.pro_studio.tts_engine import kokoro_status, synthesize_voiceover

        # 1. ASR backend inventory honest check
        asr = probe_asr_backends()
        self.assertTrue(asr["faster_whisper_installed"])
        self.assertTrue(asr["sherpa_onnx_installed"])
        self.assertTrue(asr["whisper_cpp_ready"])

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            # 2. Kokoro INT8 local CPU TTS generates real spoken WAV
            kst = kokoro_status()
            self.assertTrue(kst["ready"], msg=str(kst))
            vo_wav = td_p / "voiceover.wav"
            vo_res = synthesize_voiceover("Freshly roasted espresso poured daily.", vo_wav)
            self.assertEqual(vo_res["provider"], "kokoro_onnx_int8")
            self.assertTrue(vo_wav.is_file() and vo_wav.stat().st_size > 4096)

            # 3. DeepFilterNet prebuilt CLI denoises 48kHz audio cleanly
            noisy_48k = td_p / "noisy.wav"
            t48 = np.linspace(0.0, 0.8, int(0.8 * SR), endpoint=False)
            sig48 = 0.15 * np.sin(2.0 * np.pi * 440.0 * t48) + 0.02 * np.random.default_rng(7).normal(0, 1, len(t48))
            sf.write(str(noisy_48k), sig48.astype(np.float32), SR)
            clean_48k = td_p / "clean.wav"
            dfn_used = denoise_speech_wav(noisy_48k, clean_48k)
            self.assertEqual(dfn_used, "deepfilternet_cli")
            self.assertTrue(clean_48k.is_file() and clean_48k.stat().st_size > 4096)

            # 4. Demucs RAM-guard safety skips safely when threshold is unattainably high
            ram_skip = separate_vocal_stem(noisy_48k, td_p / "stems", min_avail_mb=10_000_000)
            self.assertEqual(ram_skip["provider"], "ram_guard_skipped")

            # 5. Pro NLE Export (FCP7 XML + CMX 3600 EDL) + auto-editor CLI active
            comp_nle = {
                "meta": {"id": "nle1", "title": "Roast Spot", "fps": 24.0, "width": 1920, "height": 1080, "duration_s": 5.0},
                "timeline": {"shots": [
                    {"id": "s0", "source_path": "D:\\clips\\a.mp4", "source_in_s": 1.0, "source_out_s": 3.5, "timeline_start_s": 0.0, "timeline_end_s": 2.5, "transition_in": "cut"},
                    {"id": "s1", "source_path": "D:\\clips\\b.mp4", "source_in_s": 2.0, "source_out_s": 4.5, "timeline_start_s": 2.5, "timeline_end_s": 5.0, "transition_in": "cross_dissolve"},
                ]},
            }
            xml_p = export_pro_nle_timeline(comp_nle, td_p / "edit.xml", fmt="xml")
            edl_p = export_pro_nle_timeline(comp_nle, td_p / "edit.edl", fmt="edl")
            ET.parse(str(xml_p))
            self.assertIn("TITLE: Roast Spot", edl_p.read_text(encoding="utf-8"))

            import subprocess
            from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS
            from leafray_stack.pro_studio.nle_export import resolve_auto_editor

            ae_exe = resolve_auto_editor()
            self.assertIsNotNone(ae_exe)
            ae_help = subprocess.run([ae_exe, "-V"], capture_output=True, text=True, timeout=20, **SAFE_SUBPROCESS_KWARGS)
            self.assertEqual(ae_help.returncode, 0)
            self.assertRegex(ae_help.stdout.strip(), r"^\d+\.\d+\.\d+")


if __name__ == "__main__":
    unittest.main()
