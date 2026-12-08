"""Assignment 04/33 tests: Schema v6 creative briefs, Desktop Operator IPC security, thumbnails, and UI workflow."""

import asyncio
import base64
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from leafray_desktop.bridge import WorkerBridge
from leafray_desktop.main_window import MainWindow
from leafray_desktop.theme import apply_studio_theme
from leafray_worker import SCHEMA_VERSION
from leafray_worker.desktop_ipc import DesktopOperatorServer, DesktopPipeClient
from leafray_worker.errors import WorkerError, WorkerFailure
from leafray_worker.ipc import WorkerPipeClient, WorkerPipeServer
from leafray_worker.templates import TEMPLATE_CATALOG
from leafray_worker.worker import LeafRayWorker

FFMPEG = (
    Path(os.environ["LOCALAPPDATA"])
    / "Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.1-full_build/bin/ffmpeg.exe"
)
TEMP_BASE = Path(r"D:\LeafRayData\temp")


def _make_clip(dest: Path, *, source: str = "testsrc2", freq: int = 440, duration: float = 2.0) -> Path:
    subprocess.run(
        [
            str(FFMPEG), "-y", "-f", "lavfi", "-i", f"{source}=s=640x360:r=30:d={duration}",
            "-f", "lavfi", "-i", f"sine=f={freq}:d={duration}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", str(dest),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return dest


def _get_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication(["leafray-test"])
        apply_studio_theme(app)
    return app  # type: ignore[return-value]


class Assignment04WorkerAndIPCTests(unittest.TestCase):
    def setUp(self) -> None:
        TEMP_BASE.mkdir(parents=True, exist_ok=True)
        self._tmp = TemporaryDirectory(prefix="a04-ipc-", dir=TEMP_BASE)
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_schema_v6_creative_intent_and_11_templates(self) -> None:
        self.assertEqual(len(TEMPLATE_CATALOG), 11)
        w = LeafRayWorker(data_root=self.root / "data")
        self.assertEqual(w.db.current_version(), SCHEMA_VERSION)
        self.assertEqual(SCHEMA_VERSION, 6)

        proj_ws = w.data_root / "projects" / "demo-a04"
        w.repo.create_project(project_id="demo-a04", name="Demo A04", workspace_root=proj_ws)

        saved = w.repo.save_creative_intent(
            "demo-a04",
            {
                "prompt": "Hook with espresso crema pour then cozy interior.",
                "niche": "Food & Hospitality",
                "sub_niche": "Cafe & Coffee",
                "template_id": "restaurant-food",
                "audience": "Coffee lovers",
                "objective": "Book tastings",
                "platform": "YouTube Shorts",
                "brand_name": "RoastLab",
                "brand_accent_hex": "#2DD4BF",
                "brand_constraints": ["No strobe cuts"],
                "target_duration_seconds": 30,
                "aspect_ratio": "9:16",
                "render_quality_preset": "standard",
            },
        )
        self.assertEqual(saved["template_id"], "restaurant-food")
        self.assertEqual(saved["niche"], "Food & Hospitality")
        self.assertEqual(saved["aspect_ratio"], "9:16")

        listed = w.repo.list_projects()
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["template_id"], "restaurant-food")

        with self.assertRaises(WorkerError) as ctx:
            w.repo.save_creative_intent("demo-a04", {"template_id": "unknown-template"})
        self.assertEqual(ctx.exception.failure, WorkerFailure.INVALID_INPUT)

    def test_desktop_ipc_security_pid_pinning_and_mcp_isolation(self) -> None:
        w = LeafRayWorker(data_root=self.root / "data")
        w.startup()
        pipe_name = rf"\\.\pipe\leafray_desktop_{secrets.token_hex(6)}"
        mcp_pipe = rf"\\.\pipe\leafray_mcp_{secrets.token_hex(6)}"
        key = secrets.token_bytes(32)

        dsrv = DesktopOperatorServer(w, pipe_name, session_auth_key=key, allowed_client_pid=os.getpid())
        msrv = WorkerPipeServer(w, mcp_pipe)
        try:
            dsrv.start()
            msrv.start()

            client = DesktopPipeClient(pipe_name, expected_server_pid=os.getpid(), session_auth_key=key)
            health = client.call("worker_health")
            self.assertEqual(health["schema_version"], SCHEMA_VERSION)
            self.assertFalse(health["capabilities"]["autonomous_ai_editing"])
            self.assertFalse(health["capabilities"]["youtube_publishing"])

            # Strict schema rejects extra fields
            with self.assertRaises(WorkerError) as exc:
                client.call("project_create", {"project_id": "bad", "name": "Bad", "extra": 1})
            self.assertEqual(exc.exception.failure, WorkerFailure.INVALID_INPUT)

            # Wrong session key is rejected
            bad_client = DesktopPipeClient(pipe_name, expected_server_pid=os.getpid(), session_auth_key=secrets.token_bytes(32))
            with self.assertRaises(WorkerError) as exc2:
                bad_client.call("worker_health")
            self.assertEqual(exc2.exception.failure, WorkerFailure.UNAUTHORIZED)

            # Existing MCP / raw WorkerPipeServer still denies timeline_render & footage_analysis
            w.repo.create_project(project_id="sec-a04", name="Sec", workspace_root=w.data_root / "projects" / "sec-a04")
            grant = w.permissions.issue_grant(client_id="mcp", project_id="sec-a04", scopes=["job:submit"])
            mcp_cli = WorkerPipeClient(mcp_pipe, expected_server_pid=os.getpid())
            with self.assertRaises(WorkerError) as exc3:
                mcp_cli.call("job_submit", {
                    "grant_id": grant["grant_id"],
                    "token": grant["token"],
                    "project_id": "sec-a04",
                    "task_type": "timeline_render",
                    "payload": {"timeline_id": "tl-0123456789abcdef", "mode": "preview"},
                })
            self.assertEqual(exc3.exception.failure, WorkerFailure.DENIED)
        finally:
            msrv.stop()
            dsrv.stop()
            w.shutdown_sync()

        # Verify mismatched allowed_client_pid blocks connection
        w2 = LeafRayWorker(data_root=self.root / "data2")
        w2.startup()
        pipe2 = rf"\\.\pipe\leafray_desktop_{secrets.token_hex(6)}"
        dsrv2 = DesktopOperatorServer(w2, pipe2, session_auth_key=key, allowed_client_pid=os.getpid() + 999999)
        try:
            dsrv2.start()
            c2 = DesktopPipeClient(pipe2, expected_server_pid=os.getpid(), session_auth_key=key)
            with self.assertRaises(WorkerError):
                c2.call("worker_health")
        finally:
            dsrv2.stop()
            w2.shutdown_sync()


class Assignment04DesktopWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        TEMP_BASE.mkdir(parents=True, exist_ok=True)
        self._tmp = TemporaryDirectory(prefix="a04-e2e-", dir=TEMP_BASE)
        self.root = Path(self._tmp.name)
        self.data_root = self.root / "data"
        self.fixtures = self.root / "fixtures"
        self.fixtures.mkdir(parents=True, exist_ok=True)
        self.clip1 = _make_clip(self.fixtures / "clip1.mp4", source="testsrc2", freq=440, duration=2.0)
        self.clip2 = _make_clip(self.fixtures / "clip2.mp4", source="smptebars", freq=660, duration=2.0)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_end_to_end_bridge_workflow_and_restart_recovery(self) -> None:
        bridge = WorkerBridge(data_root=self.data_root)
        try:
            health = bridge.start()
            self.assertEqual(health["schema_version"], SCHEMA_VERSION)
            pid = "cafe-reel"
            bridge.call_sync("project_create", {"project_id": pid, "name": "Cafe Reel"})
            a1 = bridge.call_sync("media_import", {"project_id": pid, "source_path": str(self.clip1)})["asset"]
            a2 = bridge.call_sync("media_import", {"project_id": pid, "source_path": str(self.clip2)})["asset"]

            # Thumbnail via AppContainer
            thumb = bridge.call_sync("media_thumbnail", {"project_id": pid, "asset_id": a1["asset_id"]})
            self.assertEqual(thumb["mime"], "image/jpeg")
            jpg = base64.b64decode(thumb["data_b64"])
            self.assertTrue(jpg.startswith(b"\xff\xd8"))

            # Cached 540p proxy via AppContainer
            proxy = bridge.call_sync("media_generate_proxy", {"project_id": pid, "asset_id": a1["asset_id"]})["proxy"]
            self.assertEqual(proxy["height"], 540)

            # Path traversal rejected
            with self.assertRaises(WorkerError) as exc:
                bridge.call_sync("media_import", {"project_id": pid, "source_path": str(self.fixtures / ".." / "x.mp4")})
            self.assertEqual(exc.exception.failure, WorkerFailure.DENIED)

            # Analysis submit + wait
            ajob = bridge.call_sync("analysis_submit", {"project_id": pid, "asset_id": a1["asset_id"], "sampling": "standard"})["job"]
            deadline = time.monotonic() + 45.0
            while time.monotonic() < deadline:
                cur = bridge.call_sync("job_get", {"project_id": pid, "job_id": ajob["job_id"]})["job"]
                if cur["status"] in ("succeeded", "failed", "cancelled"):
                    break
                time.sleep(0.15)
            self.assertEqual(cur["status"], "succeeded")
            report = bridge.call_sync("analysis_get", {"project_id": pid, "analysis_id": cur["result"]["analysis_id"]})["report"]
            self.assertGreaterEqual(len(report["visual"]["shots"]), 1)

            # Timeline create -> add 2 clips -> fade -> preview render -> export copy
            tl = bridge.call_sync("timeline_create", {"project_id": pid, "name": "Main", "aspect_ratio": "16:9", "fps": 30})["timeline"]
            tl = bridge.call_sync("timeline_add_clip", {
                "project_id": pid, "timeline_id": tl["timeline_id"],
                "expected_revision": tl["revision"], "asset_id": a1["asset_id"],
            })["timeline"]
            tl = bridge.call_sync("timeline_add_clip", {
                "project_id": pid, "timeline_id": tl["timeline_id"],
                "expected_revision": tl["revision"], "asset_id": a2["asset_id"],
                "transition_kind": "fade", "transition_ms": 300,
            })["timeline"]

            # Trim, split, reorder, and optimistic REVISION_CONFLICT
            c1 = tl["spec"]["video_tracks"][0]["clips"][0]
            tl = bridge.call_sync("timeline_trim_clip", {
                "project_id": pid, "timeline_id": tl["timeline_id"],
                "expected_revision": tl["revision"], "clip_id": c1["clip_id"],
                "in_ms": 0, "out_ms": 1500,
            })["timeline"]
            tl = bridge.call_sync("timeline_split_clip", {
                "project_id": pid, "timeline_id": tl["timeline_id"],
                "expected_revision": tl["revision"], "clip_id": c1["clip_id"],
                "split_offset_ms": 750,
            })["timeline"]
            vclips = tl["spec"]["video_tracks"][0]["clips"]
            self.assertEqual(len(vclips), 3)
            with self.assertRaises(WorkerError) as rev_exc:
                bridge.call_sync("timeline_reorder", {
                    "project_id": pid, "timeline_id": tl["timeline_id"],
                    "expected_revision": tl["revision"] - 1,
                    "track_index": 0,
                    "clip_ids": [c["clip_id"] for c in vclips],
                })
            self.assertEqual(rev_exc.exception.failure, WorkerFailure.REVISION_CONFLICT)

            rjob = bridge.call_sync("timeline_render", {
                "project_id": pid, "timeline_id": tl["timeline_id"], "mode": "preview", "revision": tl["revision"],
            })["job"]
            deadline = time.monotonic() + 60.0
            while time.monotonic() < deadline:
                cur = bridge.call_sync("job_get", {"project_id": pid, "job_id": rjob["job_id"]})["job"]
                if cur["status"] in ("succeeded", "failed", "cancelled"):
                    break
                time.sleep(0.15)
            self.assertEqual(cur["status"], "succeeded")

            art_id = cur["result"]["artifact_id"]
            exported = self.root / "exported_preview.mp4"
            exp_res = bridge.call_sync("artifact_export_copy", {
                "project_id": pid, "artifact_id": art_id, "dest_path": str(exported),
            })
            self.assertTrue(exported.is_file())
            self.assertEqual(exp_res["sha256"], cur["result"]["sha256"])

            # Submit second render and immediately cancel it
            cjob = bridge.call_sync("timeline_render", {
                "project_id": pid, "timeline_id": tl["timeline_id"], "mode": "final", "revision": tl["revision"],
            })["job"]
            cancelled = bridge.call_sync("job_cancel", {"project_id": pid, "job_id": cjob["job_id"]})["job"]
            self.assertIn(cancelled["status"], ("cancelled", "cancellation_requested"))
        finally:
            bridge.stop()

        # Restart recovery verification: new bridge recovers all persisted state
        bridge2 = WorkerBridge(data_root=self.data_root)
        try:
            bridge2.start()
            projs = bridge2.call_sync("project_list")["projects"]
            self.assertEqual(len(projs), 1)
            self.assertEqual(projs[0]["project_id"], "cafe-reel")
            arts = bridge2.call_sync("artifact_list", {"project_id": "cafe-reel"})["artifacts"]
            self.assertEqual(len(arts), 1)
        finally:
            bridge2.stop()

    def test_ui_mainwindow_all_views_and_playback_smoke(self) -> None:
        app = _get_qapp()
        win = MainWindow(data_root=self.data_root)
        try:
            win.show()
            app.processEvents()
            self.assertTrue(win._bridge.is_connected)
            for key in win._view_map:
                win.navigate_to(key)
                app.processEvents()
            win._enter_studio("9:16", "generate")
            app.processEvents()
            win._enter_studio("16:9", "edit")
            app.processEvents()
            win._activity_view.show_tab("outputs")
            win._settings_view._seg.set_current("diag", emit=True)
            win.resize(1024, 680)
            app.processEvents()
            self.assertTrue(win._compact_header)
            win.resize(1360, 860)
            app.processEvents()
            self.assertFalse(win._compact_header)
            win._bridge.call_sync("project_create", {"project_id": "ui-smoke", "name": "UI Smoke"})
            win._bridge.call_sync("media_import", {"project_id": "ui-smoke", "source_path": str(self.clip1)})
            win._refresh_projects()
            win.open_project("ui-smoke")
            app.processEvents()
            self.assertEqual(len(win._assets), 1)

            # Verify MediaLibraryView player loads verified media
            info = win._bridge.call_sync("media_preview_source", {"project_id": "ui-smoke", "asset_id": win._assets[0]["asset_id"]})
            win._media_view.load_preview_source(info)
            deadline = time.monotonic() + 4.0
            while time.monotonic() < deadline:
                app.processEvents()
                if win._media_view._player._duration_ms > 0:
                    break
                time.sleep(0.02)
            self.assertGreater(win._media_view._player._duration_ms, 0)
        finally:
            win.close()
            app.processEvents()
            self.assertFalse(win._bridge.is_connected)
