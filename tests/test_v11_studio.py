"""Opt-in Qt Create acceptance using newly synthesized media only."""
import json
import os
from pathlib import Path
from tempfile import mkdtemp
import time
import unittest

from test_ag01 import TEMP_BASE, _get_qapp, _make_clip, _pump, _close_window, MainWindow


from leafray_stack.autonomous.semantic_direction import brief


@unittest.skipUnless(os.getenv("LEAFRAY_V11_FIXTURE"), "Local synthetic fixture required")
class TimedStudio(unittest.TestCase):
    def test_race(self):
        version = "v11"
        fixture = Path(os.environ["LEAFRAY_V11_FIXTURE"])
        proof = json.loads((fixture/"proof.json").read_text())
        style = json.loads((fixture/"style.json").read_text())
        prior = os.getenv("LEAFRAY_V11_CRITIQUE")
        critique = json.loads(Path(prior).read_text())["result"]["creative_evaluation"] if prior else None
        prompt = brief(proof["mapped"], style, "Paper plane versus drone. Preserve the full story and punchline.",
                       critique=critique)
        print(prompt, flush=True)
        run_create(self, version, fixture, proof, prompt, critique)


def run_create(self, version, fixture, proof, prompt, critique=None):
    app = _get_qapp()
    root = Path(mkdtemp(dir=TEMP_BASE, prefix=version+"-studio-"))
    print(root, flush=True)
    win = MainWindow(data_root=root / "data")
    try:
        win.show()
        _pump(app, 0.3)
        pid = "synthetic-" + version
        win._bridge.call_sync("project_create", {"project_id": pid, "name": "Color in motion"})
        path = fixture/"data/projects/synthetic-race/outputs"/(proof["final"]["job_id"]+".mp4")
        win._bridge.call_sync("media_import", {"project_id": pid, "source_path": str(path)})
        win.open_project(pid)
        view = win._studio_view
        view.set_studio_format("16:9")
        view.select_template("ai-auto-director")
        _pump(app, 1.5)
        view._prompt_edit.setPlainText(prompt)
        view._external_review.setChecked(os.getenv(f"LEAFRAY_{version.upper()}_FREE_PROBE") == "1")
        start = time.monotonic()
        view._create_btn.click()
        while time.monotonic() - start < 1200:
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
        self.assertTrue(30000 <= result["total_duration_ms"] <= 60000)
        plates = qc["synchronized_plates"]
        self.assertEqual(len(plates), 3)
        if version == "v12":
            self.assertTrue(qc["local_inference"]["windows"])
            self.assertEqual(result["production_runtime"]["processes"]["whisper_cpp"], 1)
            self.assertTrue(any("fx-forge" in plate["engine"] and plate["copy"] == "₹499" for plate in plates))
            self.assertTrue(any(plate["copy"] == "72%" and "lb-metric" in plate["engine"] for plate in plates))
            request = {"beats": []}
        else:
            request = json.loads(prompt.split("Timed edit ")[1])
        for event in request["beats"]:
            if event["kind"] in {"score","price","explain"}:
                self.assertTrue(any(p["ms"] == event["ms"] and p["copy"] == event["copy"] for p in plates))
        if critique and request["clear_at"] is not None:
            self.assertFalse(any("stat-ring" in p["engine"] for p in plates))
        self.assertEqual(qc["state"] == "evaluated",
                         any(e["task_kind"] == "multimodal_creative_evaluation" and e["ok"]
                             and e["model"] in qc["evaluator_provider"] for e in qc["provider_attempts"]))
        self.assertIn("strict_decode", result["validation"])
        self.assertEqual(result["production_runtime"]["denied"], 0)
    finally:
        _close_window(win, app)
