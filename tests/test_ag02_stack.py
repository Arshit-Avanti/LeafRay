"""Automated verification suite for LeafRay AG-02 technology stack, registries, and creative assets."""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STACK_ROOT = ROOT / "leafray_stack"
MANIFESTS = STACK_ROOT / "manifests"

sys.path.insert(0, str(STACK_ROOT / "creative_assets" / "typography"))
sys.path.insert(0, str(ROOT))

from leafray_worker.templates import TEMPLATE_BY_ID


class AG02StackTests(unittest.TestCase):
    def test_technologies_and_licenses_registry(self) -> None:
        tech_doc = json.loads((MANIFESTS / "production_technologies.json").read_text(encoding="utf-8"))
        lic_doc = json.loads((MANIFESTS / "technology_licenses.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tech_doc["mandatory_registry_a_through_l"], 120)
        self.assertGreaterEqual(tech_doc["total_technologies"], 130)
        by_id = {t["tech_id"]: t for t in tech_doc["technologies"]}
        self.assertEqual(by_id["tech.lygia"]["status"], "License-restricted")
        self.assertEqual(by_id["tech.remotion"]["status"], "License-restricted")
        self.assertEqual(by_id["tech.blender_excluded"]["status"], "Not applicable")
        self.assertEqual(by_id["tech.hyperframes"]["license"], "Apache-2.0")
        self.assertGreaterEqual(len(lic_doc["entries"]), 130)

    def test_1100_capabilities_unpadded_and_exact_distribution(self) -> None:
        cap_doc = json.loads((MANIFESTS / "production_capabilities.json").read_text(encoding="utf-8"))
        caps = cap_doc["capabilities"]
        self.assertEqual(cap_doc["total_capabilities"], 1100)
        self.assertEqual(len(caps), 1100)
        ids = {c["capability_id"] for c in caps}
        names = {c["name"] for c in caps}
        self.assertEqual(len(ids), 1100)
        self.assertEqual(len(names), 1100)

        expected = {
            "Professional cutting and editing": 80,
            "Advanced transitions": 100,
            "Visual effects and compositing": 120,
            "Motion graphics and animation": 150,
            "Color correction and cinematic grading": 65,
            "Audio production and sound design": 85,
            "Footage understanding and visual intelligence": 50,
            "Tracking, masking and stabilization": 50,
            "Captions and advanced typography": 60,
            "Video generation and enhancement": 60,
            "Creative composition and storytelling": 80,
            "Rendering and technical quality control": 50,
            "Advanced procedural 3D graphics": 60,
            "Reference-based creative production": 40,
            "Autonomous custom effect creation": 50,
        }
        self.assertEqual(cap_doc["category_counts"], expected)

    def test_adaptive_templates_and_niche_knowledge(self) -> None:
        tpl_doc = json.loads((MANIFESTS / "adaptive_templates_registry.json").read_text(encoding="utf-8"))
        niche_doc = json.loads((MANIFESTS / "niche_creative_knowledge.json").read_text(encoding="utf-8"))
        self.assertEqual(tpl_doc["count"], 11)
        tpl_ids = {t["template_id"] for t in tpl_doc["templates"]}
        self.assertEqual(tpl_ids, set(TEMPLATE_BY_ID.keys()))
        self.assertGreaterEqual(niche_doc["covered_niches_count"], 20)
        self.assertIn("extensible_unknown_niche_protocol", niche_doc)

    def test_creative_assets_luts_audio_shaders_integrity(self) -> None:
        manifest = json.loads((MANIFESTS / "creative_assets_manifest.json").read_text(encoding="utf-8"))
        self.assertTrue(manifest["zero_cost_compliance"])
        self.assertFalse(manifest["third_party_copyrighted_media"])

        # 13 Adobe .cube 17x17x17 LUTs
        self.assertEqual(len(manifest["luts"]), 13)
        for lut in manifest["luts"]:
            fpath = STACK_ROOT / lut["file"]
            self.assertTrue(fpath.exists(), lut["file"])
            self.assertEqual(hashlib.sha256(fpath.read_bytes()).hexdigest(), lut["sha256"])
            lines = [ln.strip() for ln in fpath.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
            self.assertIn("LUT_3D_SIZE 17", lines[:4])
            data_rows = [ln for ln in lines if ln[0].isdigit()]
            self.assertEqual(len(data_rows), 17 ** 3)

        # 6 stereo 48kHz CC0 WAV assets
        self.assertEqual(len(manifest["audio"]), 6)
        for snd in manifest["audio"]:
            fpath = STACK_ROOT / snd["file"]
            self.assertTrue(fpath.exists(), snd["file"])
            self.assertEqual(hashlib.sha256(fpath.read_bytes()).hexdigest(), snd["sha256"])
            self.assertLessEqual(snd["peak_dbfs"], -0.9)
            with wave.open(str(fpath), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 2)
                self.assertEqual(wf.getframerate(), 48000)

        # 6 MIT GLSL shaders
        self.assertGreaterEqual(len(manifest["shaders"]), 6)
        for sh in manifest["shaders"]:
            fpath = STACK_ROOT / sh["file"]
            self.assertTrue(fpath.exists(), sh["file"])
            self.assertEqual(hashlib.sha256(fpath.read_bytes()).hexdigest(), sh["sha256"])
            self.assertIn("SPDX-License-Identifier: MIT", fpath.read_text(encoding="utf-8"))

    def test_five_creative_benchmarks_and_quality_acceptance(self) -> None:
        comp_reg = json.loads((MANIFESTS / "creative_compositions_registry.json").read_text(encoding="utf-8"))
        eval_doc = json.loads((MANIFESTS / "creative_quality_evaluation.json").read_text(encoding="utf-8"))
        playbooks = json.loads((MANIFESTS / "creative_direction_playbooks.json").read_text(encoding="utf-8"))
        self.assertEqual(len(comp_reg["creative_benchmarks"]), 5)
        self.assertEqual(len(eval_doc["benchmarks"]), 5)
        self.assertEqual(len(playbooks["benchmarks"]), 5)
        for entry in comp_reg["creative_benchmarks"]:
            html = STACK_ROOT / entry["entry_html"]
            self.assertTrue(html.exists(), entry["entry_html"])
            self.assertTrue((html.parent / "vendor" / "fonts" / "CormorantGaramond-Variable.ttf").exists())

        # Ensure technical fixtures remain separate from creative acceptance claims
        self.assertIn("engineering_fixtures_only", comp_reg)
        for ev in eval_doc["benchmarks"]:
            self.assertGreaterEqual(len(ev["round1_weaknesses_caught"]), 1)
            self.assertGreaterEqual(len(ev["round2_corrections"]), 1)

    def test_multilingual_typography_and_subtitle_sanitizer(self) -> None:
        meta = json.loads((STACK_ROOT / "creative_assets" / "typography" / "typography_verification.json").read_text(encoding="utf-8"))
        self.assertTrue(meta["font_coverage"]["ok"])
        self.assertEqual(meta["font_coverage"]["missing_codepoints"], [])
        self.assertTrue((STACK_ROOT / "creative_assets" / "typography" / "sample_bilingual_hindi_hinglish.ass").exists())
        self.assertTrue((STACK_ROOT / "creative_assets" / "typography" / "sample_bilingual_hindi_hinglish.vtt").exists())


if __name__ == "__main__":
    unittest.main()
