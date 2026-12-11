"""Inspect a real sandboxed thumbnail from a completed synthetic final export."""

import asyncio
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from PySide6.QtGui import QImage

from leafray_worker.application_controller import ApplicationController, ApplicationEditRequest
from leafray_worker.decoder import BIN
from leafray_worker.errors import WorkerError
from leafray_worker.final_delivery import prepare_delivery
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
