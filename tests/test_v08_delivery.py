"""Inspect a real sandboxed thumbnail from a completed synthetic final export."""

import asyncio
import json
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from unittest.mock import patch

from PySide6.QtCore import QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QFileDialog, QLineEdit, QPushButton

from leafray_desktop.views.delivery_draft import show_delivery_draft

from leafray_stack.autonomous.evaluator import _TECH_AND_FILMSTRIP_SCRIPT, PY_ENV_PYTHON
from leafray_worker.application_controller import ApplicationController, ApplicationEditRequest
from leafray_worker.decoder import BIN
from leafray_worker.errors import WorkerError
from leafray_worker.final_delivery import _metadata, prepare_delivery
from leafray_worker.worker import LeafRayWorker


class V08DeliveryTests(unittest.TestCase):
    def test_completed_final_yields_project_scoped_thumbnail_and_private_draft(self):
        with TemporaryDirectory(dir=r"D:\LeafRayData\temp", prefix="v08-delivery-") as folder:
            root = Path(folder)
            fixture = root / "synthetic.mp4"
            subprocess.run([
                str(BIN / "ffmpeg.exe"), "-v", "error", "-n", "-f", "lavfi", "-i",
                "testsrc2=size=320x180:rate=30", "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(fixture),
            ], check=True, timeout=30)
            worker = LeafRayWorker(data_root=root)
            pid = "delivery-fixture"
            worker.repo.create_project(project_id=pid, name="Synthetic Cut", workspace_root=root / "projects" / pid)
            asset = asyncio.run(worker.media.import_file(pid, fixture))["asset_id"]
            request = ApplicationEditRequest.model_validate({
                "engine": "native",
                "program": {
                    "output": {"width": 320, "height": 180, "prefer_qsv": False},
                    "video_tracks": [{"track_id": "base", "clips": [{
                        "clip_id": "cut", "asset_id": asset, "start_frame": 0, "frame_count": 60,
                    }]}],
                },
            })
            control = ApplicationController()
            report = control.submit(worker, pid, "v08-delivery-fixture", request)
            preview, final = asyncio.run(control.run_jobs(worker, report["jobs"], timeout_s=60))
            self.assertEqual(final["status"], "succeeded", final)
            self.assertEqual(preview["status"], "succeeded", preview)
            aid = final["result"]["artifact_id"]
            with self.assertRaises(WorkerError):
                asyncio.run(prepare_delivery(worker, "wrong-project", aid))
            with self.assertRaises(WorkerError):
                asyncio.run(prepare_delivery(worker, pid, preview["result"]["artifact_id"]))
            draft = asyncio.run(prepare_delivery(worker, pid, aid))
            self.assertEqual(draft["video_sha256"], final["result"]["sha256"])
            jpeg = b64decode(draft["thumbnail_jpeg"], validate=True)
            image = QImage.fromData(jpeg, "JPEG")
            self.assertEqual((image.width(), image.height()), (1280, 720))
            self.assertEqual(sha256(jpeg).hexdigest(), draft["thumbnail_sha256"])
            self.assertTrue(0 < draft["thumbnail_time_ms"] < 2000)
            self.assertEqual(draft["metadata"]["visibility"], "private")
            self.assertEqual(draft["metadata"]["title"], "Synthetic Cut")
            self.assertIn(f"{draft['thumbnail_time_ms'] / 1000:.2f} s", draft["metadata"]["thumbnail_concept"])

            app = QApplication.instance() or QApplication([])
            target = root / "draft.json"

            def save_edited_draft():
                dialog = app.activeModalWidget()
                try:
                    dialog.findChildren(QLineEdit)[0].setText("Edited title")
                    button = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Save Draft...")
                    button.click()
                finally:
                    dialog.accept()

            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
                QTimer.singleShot(0, save_edited_draft)
                show_delivery_draft(None, draft)
            saved = json.loads(target.read_text(encoding="utf8"))
            self.assertEqual(saved["title"], "Edited title")
            self.assertEqual(saved["visibility"], "private")
            self.assertEqual(saved["video_sha256"], draft["video_sha256"])
            self.assertEqual(saved["thumbnail_sha256"], draft["thumbnail_sha256"])
            self.assertNotIn("thumbnail_jpeg", saved)

    def test_chapters_follow_rendered_grid_and_require_matching_shots(self):
        clips = [{"asset_id": str(i), "start_frame": frame} for i, frame in enumerate([0, 360, 750])]
        spec = {"output": {"frame_rate": {"numerator": 30, "denominator": 1}},
                "video_tracks": [{"track_id": "base", "clips": clips}]}
        plan = {"storyboard": [{"asset_id": str(i), "role": role}
                               for i, role in enumerate(["hook", "detail", "hero"])],
                "ai_reasoning_active": True, "vision_provider": "openrouter (fixture)",
                "sub_niche": "Pour over coffee", "target_audience_insight": "Home brewers"}
        draft = _metadata("Landscape Video", plan, 40, "", spec)
        self.assertEqual(draft["chapters"], ["00:00 Opening", "00:12 Details", "00:25 Highlight"])
        self.assertIn("00:12 Details", draft["description"])
        self.assertEqual(draft["title"], "Pour over coffee")
        self.assertEqual(draft["audience"], "Home brewers")
        self.assertEqual(_metadata("Custom", plan, 29, "", spec)["chapters"], [])
        clips[1]["asset_id"] = "other"
        self.assertEqual(_metadata("Custom", plan, 40, "", spec)["chapters"], [])

    @unittest.skipUnless(PY_ENV_PYTHON.is_file(), "Optional AG-02 environment unavailable")
    def test_review_sheet_includes_the_final_frame_and_counts_every_frame(self):
        with TemporaryDirectory(dir=r"D:\LeafRayData\temp", prefix="v08-grid-") as folder:
            root = Path(folder)
            video = root / "sample.mp4"
            subprocess.run([
                str(BIN / "ffmpeg.exe"), "-v", "error", "-f", "lavfi", "-i",
                "color=black:s=320x180:r=30:d=2", "-vf", "drawbox=color=white:t=fill:enable='eq(n,59)'",
                "-c:v", "libx264", str(video),
            ], check=True, timeout=30)
            sheet = root / "review.jpg"
            config = root / "cfg.json"
            config.write_text(json.dumps({
                "video_path": str(video), "sheet_path": str(sheet), "audio_preview_wav": str(root / "audio.wav")
            }), encoding="utf8")
            proc = subprocess.run([
                str(PY_ENV_PYTHON), "-B", "-c", _TECH_AND_FILMSTRIP_SCRIPT, str(config),
                str(Path(__file__).resolve().parents[1]),
            ], capture_output=True, check=True, timeout=90)
            report = json.loads(proc.stdout)
            self.assertEqual(report["frame_count"], 60)
            self.assertEqual(report["luma_samples_count"], 15)
            grid = QImage(str(sheet))
            self.assertFalse(grid.isNull())
            self.assertGreater(grid.pixelColor(1260, 505).lightness(), 240)
            self.assertLess(grid.pixelColor(900, 505).lightness(), 16)
