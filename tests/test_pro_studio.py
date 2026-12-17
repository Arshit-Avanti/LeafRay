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


if __name__ == "__main__":
    unittest.main()
