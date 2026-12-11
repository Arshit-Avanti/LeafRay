"""Assignment 07 tests: External Editor Controller (CapCut + Unified Schema) and Optional Proton VPN."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import unittest

from leafray_worker.decoder import BIN

from leafray_stack.autonomous.external_editor import (
    CapCutExternalController,
    EditKeyframe,
    ExternalAudioClipInstruction,
    ExternalEditProgram,
    ExternalEffectInstruction,
    ExternalExportRequest,
    ExternalTextOverlayInstruction,
    ExternalVideoClipInstruction,
    discover_capcut_installation,
)
from leafray_stack.autonomous.proton_vpn import (
    check_proton_vpn_connection,
    discover_proton_vpn,
    launch_proton_vpn,
)


class ExternalEditorAndProtonTests(unittest.TestCase):
    def test_discover_capcut_and_proton_installations(self):
        cc = discover_capcut_installation()
        self.assertTrue(cc.installed)
        self.assertIsNotNone(cc.exe_path)
        self.assertTrue(cc.exe_path.is_file())
        self.assertRegex(cc.version, r"^\d+\.\d+\.\d+\.\d+$")
        self.assertIsNotNone(cc.drafts_dir)

        pv = discover_proton_vpn()
        self.assertTrue(pv.installed)
        self.assertIsNotNone(pv.launcher_path)
        self.assertTrue(pv.launcher_path.is_file())
        self.assertTrue(pv.version.startswith("5.1"))

    def test_capcut_discovery_sorts_application_versions_numerically(self):
        with TemporaryDirectory(prefix="a07-versions-", dir=r"D:\LeafRayData\temp") as directory:
            local = Path(directory)
            apps = local / "CapCut" / "Apps"
            (apps / "9.9.0.4252").mkdir(parents=True)
            (apps / "10.0.0.4298").mkdir()
            (apps / "CapCut.exe").touch()
            self.assertEqual(discover_capcut_installation(local).version, "10.0.0.4298")

    def test_proton_vpn_requires_explicit_authorization_to_launch(self):
        st = launch_proton_vpn(authorized=False)
        self.assertTrue(st.installed)
        self.assertFalse(st.authorized)
        self.assertFalse(st.launched)
        self.assertIn("authorization required", st.note.lower())

        probe = check_proton_vpn_connection(authorized=False)
        self.assertTrue(probe.installed)
        self.assertIsInstance(probe.services, dict)

    def test_capcut_draft_synthesis_and_honest_export_boundary(self):
        root = Path(self.enterContext(TemporaryDirectory(prefix="lr-a07-source-", dir=r"D:\LeafRayData\temp")))
        v1 = v2 = a1 = root / "synthetic.mp4"
        subprocess.run(
            [str(BIN / "ffmpeg.exe"), "-v", "error", "-n", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=30",
             "-f", "lavfi", "-i", "sine=frequency=440", "-t", "5", "-c:v", "libx264",
             "-pix_fmt", "yuv420p", "-c:a", "aac", str(v1)],
            check=True, timeout=30,
        )

        prog = ExternalEditProgram(
            project_name="LeafRay_A07_Unit",
            provider_name="future_external_ai",
            model_name="structured-edit-v1",
            video_clips=[
                ExternalVideoClipInstruction(
                    asset_id="clip-1",
                    path=str(v1),
                    source_in_ms=500,
                    source_out_ms=3000,
                    speed=1.0,
                    keyframes=[
                        EditKeyframe(property="scale_x", time_ms=0, value=1.0),
                        EditKeyframe(property="scale_x", time_ms=2500, value=1.12),
                    ],
                ),
                ExternalVideoClipInstruction(
                    asset_id="clip-2",
                    path=str(v2),
                    source_in_ms=0,
                    source_out_ms=2500,
                    speed=1.25,
                    transition_in="Black Fade",
                    transition_ms=500,
                ),
            ],
            audio_clips=[
                ExternalAudioClipInstruction(
                    asset_id="aud-1",
                    path=str(a1),
                    source_in_ms=0,
                    source_out_ms=4500,
                    volume=0.8,
                )
            ],
            text_overlays=[
                ExternalTextOverlayInstruction(
                    text="ESPRESSO STUDY",
                    start_ms=300,
                    duration_ms=2000,
                    color_hex="#D4A373",
                )
            ],
            effects=[ExternalEffectInstruction(name="Uncached Cloud Glow", start_ms=0, duration_ms=1500)],
            export_request=ExternalExportRequest(requested=True, output_path="ignored.mp4"),
        )

        ctrl = CapCutExternalController()
        with TemporaryDirectory(prefix="lr-a07-cc-", dir=root) as td:
            res = ctrl.execute_program(
                prog,
                launch_desktop=False,
                register_in_root_meta=False,
                target_drafts_dir=Path(td),
            )
            self.assertTrue(res.ok)
            self.assertTrue(res.native_fallback_available)
            self.assertIsNotNone(res.draft_result)
            dc = json.loads(res.draft_result.draft_content_path.read_text(encoding="utf-8"))
            self.assertEqual(dc["new_version"], "193.0.0")
            self.assertEqual(len(dc["materials"]["videos"]), 2)
            self.assertEqual(len(dc["materials"]["audios"]), 1)
            self.assertEqual(len(dc["materials"]["texts"]), 1)
            self.assertGreaterEqual(len(dc["tracks"]), 3)
            self.assertIn("keyframes_transform_opacity", res.supported_executed)
            self.assertIn("typography_text_overlays", res.supported_executed)
            self.assertIn("headless_cli_project_export", res.unsupported_or_blocked)
            self.assertIn("unsupported_headless_export", res.export_status)


if __name__ == "__main__":
    unittest.main()
