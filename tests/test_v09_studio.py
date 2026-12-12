"""Opt-in Qt Create acceptance using newly synthesized media only."""
import json
import os
from pathlib import Path
from tempfile import mkdtemp
import time
import unittest

from test_ag01 import TEMP_BASE, _get_qapp, _make_clip, _pump, _close_window, MainWindow


class StudioCreativeTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("LEAFRAY_V09_SYNTHETIC") == "1", "Opt-in Studio run")
    def test_studio_create(self):
        self._create("v09")

    @unittest.skipUnless(os.getenv("LEAFRAY_V10_FREE_PROBE") == "1", "Opt-in synthetic registry run")
    def test_registry_create(self):
        self._create("v10")

    def _create(self, version):
        app = _get_qapp()
        root = Path(mkdtemp(dir=TEMP_BASE, prefix=version+"-studio-"))
        print(root, flush=True)
        win = MainWindow(data_root=root / "data")
        try:
            win.show()
            _pump(app, 0.3)
            pid = "synthetic-" + version
            win._bridge.call_sync("project_create", {"project_id": pid, "name": "Color in motion"})
            for index, src in enumerate(("testsrc2", "smptebars")):
                path = _make_clip(root / f"clip{index}.mp4", source=src, duration=3.2, freq=440+index*220)
                win._bridge.call_sync("media_import", {"project_id": pid, "source_path": str(path)})
            win.open_project(pid)
            view = win._studio_view
            view.set_studio_format("16:9")
            view.select_template("ai-auto-director")
            _pump(app, 1.5)
            view._prompt_edit.setPlainText('Opening title: "Color in Motion"\nContrast motion with a still test pattern. Keep the closing hold brief.')
            if version == "v10":
                view._prompt_edit.setPlainText("Explain the difference between movement and a stationary pattern. "
                                               "Select one reusable callout based on the footage and customize its short text.")
            view._external_review.setChecked(os.getenv(f"LEAFRAY_{version.upper()}_FREE_PROBE") == "1")
            start = time.monotonic()
            view._create_btn.click()
            while time.monotonic() - start < 600:
                _pump(app, 0.1)
                run = win._coordinator.snapshot()
                if run["status"] in {"failed", "cancelled", "blocked_capability", "succeeded"}:
                    break
            self.assertEqual(run["status"], "succeeded", run.get("error_message"))
            result = run["artifact"]
            receipt = {"seconds": round(time.monotonic()-start, 1), "result": result}
            (root / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf8")
            qc = result["creative_evaluation"]
            print(receipt["seconds"], qc["provider_attempts"], qc["engines_executed"], qc["candidate_scores"])
            self.assertEqual(len(qc["source_evidence"]), 2)
            self.assertTrue(all(c["observed"]["sampled_frames"] and c["observed"]["audio_ms"]
                                for c in qc["source_evidence"]))
            if version == "v10":
                self.assertTrue(any(e["task_kind"] == "registry_direction" and e["ok"]
                                    for e in qc["provider_attempts"]))
                self.assertTrue(any("herk:" in e or "hyperframes-registry:" in e for e in qc["engines_executed"]))
            else:
                self.assertTrue(any("SplitText" in e for e in qc["engines_executed"]))
            self.assertIn("strict_decode", result["validation"])
            self.assertEqual(result["production_runtime"]["denied"], 0)
        finally:
            _close_window(win, app)
