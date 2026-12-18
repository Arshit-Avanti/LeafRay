import json
import os
import subprocess

from pathlib import Path
import tempfile
import unittest

from leafray_stack.pro_studio.creative_contracts import AudioEvent, CreativeChoices, MemeInsert
from leafray_stack.pro_studio.editorial_graphics import editorial_fallback_plate, rendered_pixel_stats, verify_editorial_plate
from leafray_stack.engines.python import resolve_ffmpeg


class LockOneTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=r"D:\LeafRayData\temp")
        self.addCleanup(self.temp.cleanup)
        self.tmp_path = Path(self.temp.name)

    def test_contract_round_trip(self):
        for item in (CreativeChoices(), CreativeChoices(meme_mode="subtle", meme_sources=["user_vault"]),
                     AudioEvent("a", 1, .2, "impact", "s1", -8, True, "cut"),
                     MemeInsert("m", "top_bar_caption", 1, .5, caption_text="Roast")):
            assert type(item)(**json.loads(json.dumps(item.to_dict()))) == item
        with self.assertRaises(ValueError):
            CreativeChoices(meme_mode="invalid")


    def test_blank_plate_and_fallback(self):
        import numpy as np
        blank = np.zeros((1080, 1920, 4), dtype=np.uint8)
        assert not rendered_pixel_stats(blank)["passed"]
        for kind in ("chapter_badge", "end_card"):
            layer = {"type": kind, "content": {"label": "FRESH ROAST", "brand": "COFFEE"}}
            stats, plate = verify_editorial_plate(blank, layer, {}, 1920, 1080, {"brand_or_subject": "COFFEE"})
            assert not stats["passed"] and stats["fallback"]["passed"]
            assert rendered_pixel_stats(plate, end_card=kind == "end_card")["passed"]


    def test_edge_editorial_alpha(self):
        from leafray_stack.pro_studio.composition_engine import AlphaMovReader, WEB_RENDERER, _resolve_node_exe
        tmp_path = self.tmp_path
        comp = {
            "meta": {"width": 1920, "height": 1080, "fps": 24, "duration_s": 3},
            "creative_concept": {"brand_or_subject": "COFFEE"},
            "design_system": {"palette": {"primary": "#111318", "accent": "#e0a964", "ink": "#ffffff"},
                              "typography": {"display_font": "Instrument Serif", "body_font": "Inter"}, "materials": {}},
            "motion_graphics": {"layers": [
                {"id": "badge", "type": "chapter_badge", "start_s": 0, "end_s": 1.5,
                 "z_layer": "leafray_foreground", "content": {"code": "01", "label": "FRESH ROAST"}},
                {"id": "end", "type": "end_card", "start_s": 1.5, "end_s": 3,
                 "z_layer": "leafray_foreground", "content": {"brand": "COFFEE", "tagline": "FRESH ROAST"}}
            ]}
        }
        source = tmp_path / "composition.json"
        plate = tmp_path / "plate.mov"
        source.write_text(json.dumps(comp), encoding="utf-8")
        subprocess.run([_resolve_node_exe(), str(WEB_RENDERER), str(source), "leafray_foreground", str(plate)],
                       env={**os.environ, "LEAFRAY_FFMPEG_EXE": resolve_ffmpeg(),
                            "LEAFRAY_BROWSER_PROFILE_DIR": str(tmp_path / "stale_profile"),
                            "LEAFRAY_RUNTIME_TMP": str(tmp_path / "stale_runtime")},
                       check=True, timeout=180)
        reader = AlphaMovReader(str(plate), 1920, 1080, [18, 54, 71])
        try:
            for end in (False, True, True):
                ok, frame = reader.read()
                assert ok
                stats = rendered_pixel_stats(frame, end_card=end)
                print(stats)
                assert stats["passed"]
        finally:
            reader.release()


    def test_native_overlay_1080p(self):
        import numpy as np
        from leafray_stack.pro_studio.composition_engine import VideoSourceCache, _native_overlay_encode
        tmp_path = self.tmp_path
        import cv2
        from leafray_stack.engines.python import resolve_ffprobe
        from leafray_worker.studio_segments import stream_signature

        base = tmp_path / "base.mkv"
        alpha = tmp_path / "plate.mov"
        output = tmp_path / "out.mp4"
        subprocess.run([resolve_ffmpeg(), "-y", "-loglevel", "error", "-f", "lavfi",
                        "-i", "color=c=blue:s=1920x1080:r=24:d=1",
                        "-c:v", "ffv1", "-pix_fmt", "bgr0", str(base)], check=True)
        source_cache = VideoSourceCache(tmp_path)
        try:
            assert source_cache.get_frame(str(base), 0, 480, 270).shape == (270, 480, 3)
            assert source_cache.get_frame(str(base), 0, 1920, 1080).shape == (1080, 1920, 3)
        finally:
            source_cache.close()
        plate = editorial_fallback_plate({"type": "end_card", "content": {"brand": "COFFEE"}},
                                        {}, 1920, 1080, {})
        subprocess.run([resolve_ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo",
                        "-pix_fmt", "bgra", "-s", "1920x1080", "-r", "24", "-i", "-",
                        "-c:v", "qtrle", "-pix_fmt", "argb", str(alpha)],
                        input=plate.tobytes() * 24, check=True)
        _native_overlay_encode(base, alpha, output, 0, 24, 24, "h264_qsv")
        signature = stream_signature(output, resolve_ffprobe(), {})
        assert (signature["codec_name"], signature["width"], signature["height"]) == ("h264", 1920, 1080)
        cap = cv2.VideoCapture(str(output))
        try:
            ok, frame = cap.read()
            assert ok and np.mean(frame) < 70 and np.max(frame) > 180
        finally:
            cap.release()


    def test_compact_schema_preserves_all_creative_fields(self):
        from leafray_stack.pro_studio.pro_director import _compact_beat_sheet_schema, _decode_beat_sheet, _blueprint_schema
        schema, aliases = _compact_beat_sheet_schema(_blueprint_schema(["c0"], [], include_vfx=True))
        assert set(schema["required"]) == {aliases[name] for name in _blueprint_schema(["c0"], [], include_vfx=True)["required"]}
        compressed = {aliases["shots"]: [{aliases["clip"]: "c0", aliases["source_in_s"]: 0.5}],
                      aliases["graphics"]: [{aliases["headline"]: "FRESH ROAST"}]}
        assert _decode_beat_sheet(compressed, aliases) == {"shots": [{"clip": "c0", "source_in_s": 0.5}],
                                                           "graphics": [{"headline": "FRESH ROAST"}]}

    def test_named_beat_objects_and_legacy_row_decode(self):
        from leafray_stack.pro_studio.pro_director import _compact_beat_sheet_schema, _decode_beat_sheet, _blueprint_schema
        schema, aliases = _compact_beat_sheet_schema(_blueprint_schema(["c0"], [], include_vfx=False))
        item = schema["properties"][aliases["shots"]]["items"]
        self.assertEqual(item["type"], "object")
        self.assertEqual(len(item["required"]), 10)
        self.assertFalse(item["additionalProperties"])
        self.assertNotIn("prefixItems", item)
        row = ["c0", "hook", 0, 1.5, "constant", 1.08, "none", "cut", "bed_only", "none"]
        decoded = _decode_beat_sheet({aliases["shots"]: [row]}, aliases)
        self.assertEqual(decoded["shots"][0]["source_out_s"], 1.5)
        self.assertEqual(decoded["shots"][0]["sfx_at_start"], "none")
