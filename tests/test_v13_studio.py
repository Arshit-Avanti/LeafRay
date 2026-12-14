"""Opt-in, offline Studio Create using the exact authorized Commons fixture."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from test_ag01 import TEMP_BASE, _get_qapp, _pump, _close_window, MainWindow
from leafray_worker.local_files import locked_reader, fingerprint

RAW = Path(r"D:\LeafRayData\production_evolution\benchmark_002\raw\moving_human_001.webm")
SHA = "aea294413cccdb508cf14d1e93d0562819952ab5c5203303cc36c8f9076b5cb1"


@unittest.skipUnless(os.getenv("LEAFRAY_V13_PUBLIC") == "1", "requires authorized Commons original")
class PublicStudio(unittest.TestCase):
    @patch.dict(os.environ, {"LEAFRAY_TEST_OFFLINE_AI": "1", "LEAFRAY_MEDIA_TRANSFER_AUTHORIZED": "0",
                             "LEAFRAY_PUBLIC_MATTE": "1"})
    def test_create(self):
        app = _get_qapp()
        root = Path(tempfile.mkdtemp(dir=TEMP_BASE, prefix="v13-human-"))
        print(root, flush=True)
        win = MainWindow(data_root=root/"data")
        try:
            win.show()
            _pump(app, .3)
            pid = "public-v13"
            win._bridge.call_sync("project_create", {"project_id": pid, "name": "Overhead strength"})
            with locked_reader(RAW) as source:
                self.assertEqual(fingerprint(source), SHA)
                asset = win._bridge.call_sync("media_import", {"project_id":pid, "source_path":str(RAW)})["asset"]
                self.assertEqual(asset["sha256"], SHA)
            (root/"asset.json").write_text(json.dumps(asset, indent=2), encoding="utf8")
            print(asset["asset_id"], asset["sha256"], flush=True)
            win.open_project(pid)
            view = win._studio_view
            view.set_studio_format("16:9")
            view.select_template("ai-auto-director")
            _pump(app, 1.5)
            view._prompt_edit.setPlainText("Subject reveal POWER. Keep the full overhead kettlebell squat. Metallic title and amber rim on the athlete.")
            view._external_review.setChecked(False)
            start = time.monotonic()
            view._create_btn.click()
            while time.monotonic() - start < 1000:
                _pump(app, .1)
                run = win._coordinator.snapshot()
                if run["status"] in {"failed", "cancelled", "blocked_capability", "succeeded"}:
                    break
            self.assertEqual(run["status"], "succeeded", run.get("error_message"))
            result = run["artifact"]
            receipt = {"seconds":round(time.monotonic()-start,1), "result":result}
            (root/"receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf8")
            self.assertIn("strict_decode", result["validation"])
            self.assertFalse(result["production_runtime"]["endpoints"])
            self.assertEqual(result["production_runtime"]["denied"], 0)
            self.assertTrue(15900 <= result["total_duration_ms"] <= 16100)
            print(receipt["seconds"], result["creative_evaluation"].get("subject_effect"), flush=True)
        finally:
            _close_window(win, app)
