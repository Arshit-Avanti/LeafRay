"""Offline V13 CDP probe. No VP9 process or external texture loading."""
import os
from pathlib import Path
import tempfile
import unittest

from leafray_stack.autonomous.cards import compose_effect
from leafray_stack.autonomous.creative_programmer import (
    CreativeAuthorSpec, author_and_verify_component, validate_generated_html_js,
)


def examples():
    for name, text in (("fx-forge", "₹499"), ("fx-portal", "RUSH"), ("fx-windfall", "$50")):
        yield CreativeAuthorSpec(
            component_id=name, creative_brief="Synthetic reveal",
            width=960, height=540, duration_s=2, fps=12, safe_zone="center",
            headline=text, style_hints=[name],
            accent_hex="#19cafe" if name == "fx-portal" else "#fec853",
        )


class RevealQualification(unittest.TestCase):
    def test_closed_sources(self):
        for spec in examples():
            source, engine = compose_effect(spec.component_id, spec)
            self.assertEqual(engine, "leafray:" + spec.component_id)
            self.assertEqual(validate_generated_html_js(source), (True, []))
            self.assertEqual(source, compose_effect(spec.component_id, spec)[0])
            self.assertNotIn("Math.random", source)

    @unittest.skipUnless(os.getenv("LEAFRAY_V13_FX") == "1", "opt-in Chromium probe")
    def test_repeat_seek(self):
        out = Path(tempfile.mkdtemp(prefix="v13-fx-", dir=r"D:\LeafRayData\temp"))
        print(out, flush=True)
        for spec in examples():
            with self.subTest(name=spec.component_id):
                result = author_and_verify_component(spec, out, render_final=False)
                self.assertTrue(result.ok, result.error)
                self.assertIn("leafray:" + spec.component_id, result.engine)
                probe = result.inspection["probe"]
                print(spec.component_id, result.source_sha256, probe, flush=True)
                self.assertTrue(probe["repeatSeek"])
                self.assertFalse(probe["runtimeErrors"])
                self.assertIsNone(probe["outWebm"])
                self.assertTrue(.002 < probe["midAlphaFraction"] < .65)
