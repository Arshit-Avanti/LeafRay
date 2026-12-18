"""Phase 1-4 verification: offline fonts, 4 studio archetypes, 10-rule visual linter, footage-hold end card, post-composite finish, and UI/IPC."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

FONTS_DIR = Path(r"D:\LeafRayData\assets\fonts")
TEMP_BASE = Path(r"D:\LeafRayData\temp")
STAGE00C_PY = Path(r"D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe")
WEB_RENDERER = REPO_ROOT / "leafray_stack" / "pro_studio" / "web_renderer.mjs"

REQUIRED_FONT_FACES = {
    ("Cormorant Garamond", 400, "normal"),
    ("Cormorant Garamond", 500, "normal"),
    ("Cormorant Garamond", 400, "italic"),
    ("IBM Plex Mono", 300, "normal"),
    ("IBM Plex Mono", 400, "normal"),
    ("Inter", 400, "normal"),
    ("Inter", 500, "normal"),
    ("Inter", 600, "normal"),
    ("Space Mono", 400, "normal"),
    ("Marcellus", 400, "normal"),
    ("Work Sans", 300, "normal"),
    ("Work Sans", 400, "normal"),
    ("Archivo", 700, "normal"),
    ("Archivo", 800, "normal"),
}


def _has_studio_media_deps() -> bool:
    return (
        importlib.util.find_spec("numpy") is not None
        and importlib.util.find_spec("cv2") is not None
    )


def _bad_slop_scene() -> dict:
    return {
        "meta": {"width": 1920, "height": 1080, "fps": 24, "duration_s": 4.0},
        "design_system": {
            "palette": {"primary": "#000000", "secondary": "#111111", "accent": "#e0a964", "surface": "#000000", "ink": "#FFFFFF"},
            "typography": {"display_font": "Archivo", "body_font": "Inter", "mono_font": "Space Mono"},
            "tokens": {
                "surface_dark": "#000000",
                "surface_light": "#FFFFFF",
                "radius_px": 16,
                "shadow": "0 14px 36px #0007",
                "textGlow": "0 0 20px gold",
                "easing": "cubic-bezier(0.34, 1.56, 0.64, 1)",
                "background": "radial-gradient(circle, #222 0%, #000 100%)",
                "brandMark": {"fontFamily": "Archivo", "fontSizePx": 48},
                "subline": {"fontFamily": "Inter", "fontSizePx": 22, "textTransform": "uppercase", "letterSpacingEm": 0.02},
                "safeMargins": {"marginXPct": 3.0, "marginYPct": 4.0, "minNegativeSpacePct": 50},
                "motion": {
                    "durationMs": 3200,
                    "easing": "bounceHard",
                    "inShot": {"risePx": 64, "scaleFrom": 1.18},
                    "endCard": {"scaleFrom": 1.12},
                },
                "ffmpegFiltergraph": "eq=contrast=1.02",
            },
        },
        "motion_graphics": {
            "layers": [
                {
                    "id": "ch0",
                    "type": "chapter_badge",
                    "start_s": 0.0,
                    "end_s": 2.0,
                    "z_layer": "foreground_overlay",
                    "content": {
                        "code": "01",
                        "label": "LATTE ART",
                        "borderRadius": 18,
                        "backdropFilter": "blur(12px)",
                        "showDot": True,
                        "containerStyle": "pill",
                        "editorial_box": [0.01, 0.01, 0.30, 0.15],
                        "local_contrast": {"ink": "#FFFFFF", "scrim": "#000000", "accent": "#e0a964"},
                        "rotateY": 45,
                    },
                },
                {
                    "id": "ec0",
                    "type": "end_card",
                    "start_s": 2.0,
                    "end_s": 4.0,
                    "z_layer": "foreground_overlay",
                    "content": {
                        "brand": "AVANTI BUCKS",
                        "tagline": "CRAFTED DAILY",
                        "monogram": "AB",
                        "show_rings": True,
                        "background": "radial-gradient(circle, #333, #000)",
                    },
                },
            ]
        },
    }


class StudioArchetypeAndLinterTests(unittest.TestCase):
    def test_offline_font_manifest_sha256_and_renderer_zero_network(self):
        manifest_path = FONTS_DIR / "font_manifest.json"
        self.assertTrue(manifest_path.is_file(), f"Missing {manifest_path}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["face_count"], 14)
        seen = set()
        for face in manifest["faces"]:
            seen.add((face["family"], int(face["weight"]), face["style"]))
            ttf_p = FONTS_DIR / face["ttf_file"]
            self.assertTrue(ttf_p.is_file(), f"Missing TTF {ttf_p}")
            self.assertEqual(hashlib.sha256(ttf_p.read_bytes()).hexdigest(), face["ttf_sha256"])
            if face.get("woff2_file"):
                w_p = FONTS_DIR / face["woff2_file"]
                self.assertTrue(w_p.is_file(), f"Missing WOFF2 {w_p}")
                self.assertEqual(hashlib.sha256(w_p.read_bytes()).hexdigest(), face["woff2_sha256"])
        self.assertEqual(seen, REQUIRED_FONT_FACES)

        renderer_src = WEB_RENDERER.read_text(encoding="utf-8")
        self.assertNotIn("fonts.googleapis.com", renderer_src)
        self.assertNotIn("fonts.gstatic.com", renderer_src)
        self.assertIn("document.fonts.ready", renderer_src)

    def test_four_studio_archetypes_and_template_mapping(self):
        from leafray_stack.pro_studio.editorial_graphics import design_tokens, load_studio_archetypes, srgb_luma

        data = load_studio_archetypes()
        archetypes = data["archetypes"]
        self.assertEqual(
            set(archetypes.keys()),
            {"quiet_editorial_a24", "swiss_minimalist_coffee", "high_contrast_luxury_aesop", "punchy_kinetic_reels"},
        )
        for tpl, arch_id in (
            ("cinematic", "quiet_editorial_a24"),
            ("documentary", "quiet_editorial_a24"),
            ("restaurant-food", "swiss_minimalist_coffee"),
            ("commercial-ads", "high_contrast_luxury_aesop"),
            ("high-energy-motion", "punchy_kinetic_reels"),
        ):
            tok = design_tokens({"primary": "#141312", "accent": "#3C6E71"}, "", "", "softLand", template_id=tpl)
            self.assertEqual(tok["archetype_id"], arch_id)
            self.assertGreaterEqual(srgb_luma(tok["surface_dark"]), 0.04)
            self.assertLessEqual(srgb_luma(tok["surface_light"]), 0.96)
            self.assertIn("noise=", tok["ffmpegFiltergraph"])
            self.assertIn("gradfun=", tok["ffmpegFiltergraph"])

    def test_python_and_js_10_rule_linter_rejects_and_clamps_slop(self):
        from leafray_stack.pro_studio.editorial_graphics import lint_scene, srgb_luma

        bad = _bad_slop_scene()
        py_res = lint_scene(bad, bad["design_system"]["tokens"], mutate=True)
        self.assertTrue(py_res["passed"])
        self.assertEqual(py_res["rules_checked"], 10)
        rules_hit = {c["rule"] for c in py_res["clamped"]}
        self.assertTrue({
            "no-slop-fx",
            "no-web-ui-chrome",
            "no-clipped-bw",
            "no-muddy-radials",
            "safe-margins",
            "max-frame-density",
            "no-canva-bounce",
            "hierarchy-ratio",
            "filmic-finish-guard",
        }.issubset(rules_hit), f"Missing rules in {rules_hit}")

        tok = bad["design_system"]["tokens"]
        self.assertEqual(tok["radius_px"], 0)
        self.assertEqual(tok["shadow"], "none")
        self.assertGreaterEqual(srgb_luma(tok["surface_dark"]), 0.04)
        self.assertLessEqual(srgb_luma(tok["surface_light"]), 0.96)
        self.assertNotIn("radial-gradient", tok["background"])
        self.assertLessEqual(tok["motion"]["durationMs"], 2000)
        self.assertLessEqual(tok["motion"]["inShot"]["risePx"], 32)
        self.assertLessEqual(tok["motion"]["inShot"]["scaleFrom"], 1.05)
        self.assertGreaterEqual(tok["brandMark"]["fontSizePx"] / tok["subline"]["fontSizePx"], 3.0)
        self.assertGreaterEqual(tok["subline"]["letterSpacingEm"], 0.08)
        self.assertIn("gradfun=", tok["ffmpegFiltergraph"])
        ch = bad["motion_graphics"]["layers"][0]["content"]
        self.assertGreaterEqual(ch["editorial_box"][0], 0.065)
        self.assertGreaterEqual(ch["editorial_box"][1], 0.075)
        self.assertFalse(ch["showDot"])
        self.assertNotIn("rotateY", ch)
        ec = bad["motion_graphics"]["layers"][1]["content"]
        self.assertNotIn("monogram", ec)
        self.assertFalse(ec["show_rings"])
        self.assertNotIn("radial-gradient", ec["background"])

        # Now test the exact JS lintScene() in Node.js against the same slop spec
        node_code = (
            "import { lintScene } from './leafray_stack/pro_studio/web_renderer.mjs';\n"
            f"const spec = {json.dumps(_bad_slop_scene())};\n"
            "const res = lintScene(spec, spec.design_system.tokens, { mutate: true });\n"
            "console.log(JSON.stringify({ res, spec }));\n"
        )
        proc = subprocess.run(
            [r"C:\Program Files\nodejs\node.exe", "--input-type=module", "-e", node_code],
            cwd=REPO_ROOT, capture_output=True, text=True, check=True, timeout=30,
        )
        js_out = json.loads(proc.stdout)
        js_rules = {c["rule"] for c in js_out["res"]["clamped"]}
        self.assertEqual(js_out["res"]["rulesChecked"], 10)
        self.assertTrue({
            "no-slop-fx", "no-web-ui-chrome", "no-clipped-bw", "no-muddy-radials",
            "safe-margins", "max-frame-density", "no-canva-bounce", "hierarchy-ratio", "filmic-finish-guard",
        }.issubset(js_rules))
        self.assertEqual(js_out["spec"]["design_system"]["tokens"]["radius_px"], 0)
        self.assertIn("gradfun=", js_out["spec"]["design_system"]["tokens"]["ffmpegFiltergraph"])

    def test_shot_grounded_chapter_copy(self):
        from leafray_stack.pro_studio.editorial_graphics import ground_chapter_copy

        self.assertEqual(
            ground_chapter_copy(
                "LATTE ART",
                vision_summary="Close-up of barista tamping espresso grounds in a portafilter.",
                role="prep",
                shot_idx=0,
            ),
            "ESPRESSO PREP",
        )
        self.assertEqual(
            ground_chapter_copy(
                "LATTE ART",
                vision_summary="Close-up espresso extraction streaming from bottomless portafilter.",
                role="process",
                shot_idx=1,
            ),
            "EXTRACTION",
        )
        self.assertEqual(
            ground_chapter_copy(
                "LATTE ART",
                vision_summary="Steamed milk poured into espresso creating rosetta latte art.",
                role="reveal",
                shot_idx=2,
            ),
            "LATTE ART",
        )

    def test_ui_visual_archetype_ipc_and_shortcut(self):
        TEMP_BASE.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="lr_arch_ui_", dir=TEMP_BASE) as td:
            scratch = Path(td)
            report = scratch / "report.txt"
            code = """
import sys, traceback
from pathlib import Path
from PySide6.QtWidgets import QApplication
from leafray_desktop.bridge import WorkerBridge
from leafray_desktop.main_window import MainWindow
from leafray_worker.templates import CreativeIntent

root = Path(sys.argv[1])
report = Path(sys.argv[2])
app = QApplication([])
bridge = WorkerBridge(root)
try:
    bridge.start()
    win = MainWindow(data_root=root)
    sv = win._studio_view
    sv._visual_archetype_combo.setCurrentIndex(sv._visual_archetype_combo.findData("quiet_editorial_a24"))
    sv._sfx_pack_combo.setCurrentIndex(sv._sfx_pack_combo.findData("editorial"))
    intent = sv.collect_intent()
    assert intent["visual_archetype"] == "quiet_editorial_a24"
    validated = CreativeIntent.model_validate(intent)
    assert validated.visual_archetype == "quiet_editorial_a24"
    bridge.call_sync("project_create", {"project_id": "arch-ipc", "name": "Arch Test"})
    bridge.call_sync("project_save_brief", {"project_id": "arch-ipc", "intent": intent})
    loaded = bridge.call_sync("project_get", {"project_id": "arch-ipc"})["creative_intent"]
    assert loaded["visual_archetype"] == "quiet_editorial_a24"
    sv.load_project_state("arch-ipc", "Arch Test", loaded, [])
    assert sv.collect_intent()["visual_archetype"] == "quiet_editorial_a24"
    win._poll_timer.stop()
    win._toast_timer.stop()
    win._bridge.stop()
    win.close()
    report.write_text("ok", encoding="utf-8")
except Exception:
    report.write_text(traceback.format_exc(), encoding="utf-8")
finally:
    bridge.stop()
"""
            runner = STAGE00C_PY if STAGE00C_PY.is_file() else Path(sys.executable)
            proc = subprocess.run(
                [str(runner), "-E", "-s", "-B", "-c", code, str(scratch / "data"), str(report)],
                cwd=REPO_ROOT,
                env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "TEMP": str(scratch), "TMP": str(scratch)},
                capture_output=True, text=True, timeout=60,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            rep_txt = report.read_text(encoding="utf-8") if report.is_file() else ""
            self.assertEqual(proc.returncode, 0, msg=f"stderr={proc.stderr}\nreport={rep_txt}")
            self.assertEqual(rep_txt, "ok")

        # Verify LEAFRAY.lnk shortcut target exists
        lnk = Path(r"C:\Users\Arshit Anand\OneDrive\Desktop\LEAFRAY.lnk")
        self.assertTrue(lnk.is_file(), f"Missing shortcut {lnk}")

    @unittest.skipUnless(_has_studio_media_deps(), "Requires numpy + cv2 in Pro Studio env")
    def test_merged_pipeline_render_with_archetype_footage_hold_audio_and_film_finish(self):
        from leafray_stack.engines.python import resolve_ffmpeg
        from leafray_stack.pro_studio.composition_engine import render_composition
        from leafray_stack.pro_studio.editorial_graphics import design_tokens, schedule_kinetic_layers

        TEMP_BASE.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="lr_merged_e2e_", dir=TEMP_BASE) as td:
            root = Path(td)
            clip = root / "coffee_clip.mp4"
            subprocess.run(
                [resolve_ffmpeg(), "-y", "-v", "error", "-f", "lavfi",
                 "-i", "testsrc2=size=1920x1080:rate=24:duration=3.5",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)],
                check=True, timeout=30,
            )
            pal = {"primary": "#141312", "secondary": "#E5DDD2", "accent": "#3C6E71", "surface": "#141312", "ink": "#F4F0EA"}
            tok = design_tokens(pal, "coffee", "", "softLand", template_id="restaurant-food", visual_archetype="swiss_minimalist_coffee")
            shot = {
                "id": "s0", "role": "prep", "source_path": str(clip),
                "source_in_s": 0.0, "source_out_s": 3.5,
                "timeline_start_s": 0.0, "timeline_end_s": 3.5,
                "speed_profile": {"mode": "constant"},
                "camera": {"move_type": "breathing_push", "start_scale": 1.0, "end_scale": 1.04},
                "transition_in": {"type": "cut", "duration_s": 0.0},
                "sfx_at_start": "none",
            }
            layers, rej = schedule_kinetic_layers([
                {"id": "ch0", "type": "chapter_badge", "start_s": 0.1, "end_s": 1.8, "z_layer": "foreground_overlay",
                 "content": {"code": "01", "label": "ESPRESSO PREP", "preferred_zone": "bottom_left", "containerStyle": "hairline_rule"}},
                {"id": "ec0", "type": "end_card", "start_s": 2.0, "end_s": 3.5, "z_layer": "foreground_overlay",
                 "content": {"brand": "AVANTI BUCKS", "tagline": "SINGLE ORIGIN ROAST", "preferred_zone": "center"}},
            ], [shot], 24.0)
            self.assertFalse(rej)
            out_mp4 = root / "final.mp4"
            comp = {
                "meta": {"id": "merged_smoke", "title": "Merged Smoke", "production_type": "commercial",
                         "template_id": "restaurant-food", "version": "v1", "width": 1920, "height": 1080,
                         "fps": 24, "duration_s": 3.5, "output_path": str(out_mp4)},
                "creative_concept": {"theme": "Coffee", "brand_or_subject": "AVANTI BUCKS", "tagline": "SINGLE ORIGIN ROAST",
                                     "narrative_arc": [], "hook_strategy": "Macro", "mood": "Warm"},
                "design_system": {"palette": pal, "tokens": tok, "typography": {
                    "display_font": tok["display_font"], "body_font": tok["body_font"], "mono_font": tok["mono_font"]}},
                "copy_glossary": ["avanti", "bucks", "espresso", "roast"],
                "creative_choices": {"meme_mode": "off", "sfx_pack": "editorial", "sfx_intensity": "medium", "music_bed_mode": "auto_cc0"},
                "timeline": {"shots": [shot]},
                "motion_graphics": {"engine": "chromium_gsap_three", "layers": layers},
                "color_grading": {"preset": "neutral", "film_grain": 0.0, "halation_strength": 0.0, "vignette_strength": 0.0},
                "audio_design": {"master_lufs": -14.0, "music_bed": {"style": "cafe_lofi", "gain_db": -12.0, "end_fade_ms": 500.0},
                                 "sfx_cues": [{"time_s": 0.05, "type": "whoosh", "gain_db": -10.0}]},
            }
            comp_path = root / "comp.json"
            comp_path.write_text(json.dumps(comp, indent=2), encoding="utf-8")
            metrics = render_composition(comp_path, work_root=root / "work", prefer_qsv=True)
            self.assertTrue(out_mp4.is_file() and out_mp4.stat().st_size > 10_000)
            self.assertIn("ffmpeg_post_composite_film_finish", metrics["engines_executed"])
            self.assertIn("sound_engine_r128", metrics["engines_executed"])
            self.assertTrue(metrics["closing_output_check"]["bright_pixel_ratio"] >= 0.00015)
            self.assertTrue(metrics["visual_lint"]["passed"])
            for chk in metrics["rendered_pixel_checks"]:
                self.assertTrue(chk["passed"], msg=f"Pixel check failed: {chk}")


if __name__ == "__main__":
    unittest.main()
