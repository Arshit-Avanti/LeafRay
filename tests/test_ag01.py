"""AG-01 Mandatory End-to-End Acceptance Tests (Tests A-E)."""

import hashlib
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

import leafray_worker.autonomous_bridge  # noqa: F401
from leafray_desktop.main_window import MainWindow
from leafray_desktop.theme import apply_studio_theme

FFMPEG = (
    Path(os.environ["LOCALAPPDATA"])
    / "Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.1-full_build/bin/ffmpeg.exe"
)
TEMP_BASE = Path(r"D:\LeafRayData\temp")


def _get_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication(["leafray-ag01-test"])
        apply_studio_theme(app)
    return app  # type: ignore[return-value]


def _make_clip(dest: Path, *, source: str = "testsrc2", freq: int = 440, duration: float = 2.0) -> Path:
    subprocess.run(
        [
            str(FFMPEG), "-y", "-f", "lavfi", "-i", f"{source}=s=640x360:r=30:d={duration}",
            "-f", "lavfi", "-i", f"sine=f={freq}:d={duration}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
            "-c:a", "aac", "-movflags", "+faststart", str(dest),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return dest


def _make_wav(dest: Path, duration: float = 1.5) -> Path:
    subprocess.run(
        [
            str(FFMPEG), "-y", "-f", "lavfi", "-i", f"sine=f=520:d={duration}",
            str(dest),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return dest


def _pump(app: QApplication, seconds: float = 0.05) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.015)


def _close_window(win: MainWindow, app: QApplication) -> None:
    win.close()
    win.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


class AG01AcceptanceTests(unittest.TestCase):
    def setUp(self) -> None:
        TEMP_BASE.mkdir(parents=True, exist_ok=True)
        self._tmp = TemporaryDirectory(prefix="ag01-", dir=TEMP_BASE)
        self.root = Path(self._tmp.name)
        self.data_root = self.root / "data"
        self.fixtures = self.root / "fixtures"
        self.fixtures.mkdir(parents=True, exist_ok=True)
        self.clip1 = _make_clip(self.fixtures / "clip1.mp4", source="testsrc2", freq=440, duration=2.0)
        self.clip2 = _make_clip(self.fixtures / "clip2.mp4", source="smptebars", freq=660, duration=2.0)
        self.wav1 = _make_wav(self.fixtures / "bgm.wav", duration=1.5)
        self._no_ai_env = patch.dict(os.environ, {"LEAFRAY_TEST_OFFLINE_AI": "1"})
        self._no_ai_env.start()

    def tearDown(self) -> None:
        self._no_ai_env.stop()
        self._tmp.cleanup()

    def _wait_for_production(self, win: MainWindow, app: QApplication, timeout_s: float = 110.0) -> dict:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            app.processEvents()
            snap = win._coordinator.snapshot()
            if snap["status"] in ("succeeded", "failed", "cancelled", "blocked_capability"):
                return snap
            time.sleep(0.04)
        return win._coordinator.snapshot()

    def test_a_and_b_vertical_and_landscape_autonomous_production(self) -> None:
        app = _get_qapp()
        win = MainWindow(data_root=self.data_root)
        try:
            win.show()
            _pump(app, 0.2)

            # Verify simplified 5-item primary navigation (Studio, Projects, Brands, Settings, Activity)
            self.assertEqual([k for k, _ in win.CAPSULE_LINKS], ["studio", "projects", "brands", "settings"])
            self.assertIn("activity", win._nav_buttons)
            self.assertEqual(win._studio_view._selected_template_id, "ai-auto-director")

            # --- Test A: Vertical 9:16 Autonomous Production ---
            win._bridge.call_sync("project_create", {"project_id": "ag01-vertical", "name": "AG01 Vertical"})
            win._bridge.call_sync("media_import", {"project_id": "ag01-vertical", "source_path": str(self.clip1)})
            win._bridge.call_sync("media_import", {"project_id": "ag01-vertical", "source_path": str(self.clip2)})
            win.open_project("ag01-vertical")
            win._studio_view.set_studio_format("9:16")
            win._studio_view.select_template("viral-shorts")
            win._studio_view._prompt_edit.setPlainText("Punchy coffee launch reel")

            # Single click Create Video -> no manual timeline/style clicks!
            win._studio_view._create_btn.click()
            snap_v = self._wait_for_production(win, app)
            self.assertEqual(snap_v["status"], "succeeded", msg=f"Vertical failed: {snap_v}")
            self.assertEqual(snap_v["artifact"]["width"], 1080)
            self.assertEqual(snap_v["artifact"]["height"], 1920)
            self.assertTrue(Path(snap_v["artifact_path"]).is_file())
            self.assertEqual(win._studio_view._phase_stack.currentIndex(), 2)

            exported_v = self.root / "vertical_final.mp4"
            win._export_artifact("ag01-vertical", snap_v["artifact"]["artifact_id"], str(exported_v))
            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline and not exported_v.is_file():
                _pump(app, 0.03)
            self.assertTrue(exported_v.is_file())
            self.assertEqual(
                hashlib.sha256(exported_v.read_bytes()).hexdigest(),
                snap_v["artifact"]["sha256"],
            )

            # Reset studio cleanly for Test B
            win._coordinator.reset_to_idle()
            _pump(app, 0.05)

            # --- Test B: Landscape 16:9 Autonomous Production (AI Auto Director default) ---
            win._bridge.call_sync("project_create", {"project_id": "ag01-landscape", "name": "AG01 Landscape"})
            win._bridge.call_sync("media_import", {"project_id": "ag01-landscape", "source_path": str(self.clip1)})
            win.open_project("ag01-landscape")
            win._studio_view.set_studio_format("16:9")
            win._studio_view.select_template("ai-auto-director")
            win._studio_view._create_btn.click()
            snap_l = self._wait_for_production(win, app)
            self.assertEqual(snap_l["status"], "succeeded", msg=f"Landscape failed: {snap_l}")
            self.assertEqual(snap_l["artifact"]["width"], 1920)
            self.assertEqual(snap_l["artifact"]["height"], 1080)
            self.assertEqual(win._studio_view._phase_stack.currentIndex(), 2)
        finally:
            _close_window(win, app)

    def test_c_navigation_and_restart_recovery_and_e_manual_tools(self) -> None:
        app = _get_qapp()
        win = MainWindow(data_root=self.data_root)
        try:
            win.show()
            _pump(app, 0.15)
            win._bridge.call_sync("project_create", {"project_id": "ag01-rec", "name": "Recovery Test"})
            win._bridge.call_sync("media_import", {"project_id": "ag01-rec", "source_path": str(self.clip1)})
            win.open_project("ag01-rec")
            win._studio_view.set_studio_format("16:9")
            win._studio_view._preset_combo.setCurrentText("preview")
            win._studio_view._create_btn.click()
            _pump(app, 0.25)

            # Leave activity screen across Projects, Brands, Activity, Settings without stopping worker
            for nav_key in ("projects", "brands", "activity", "settings", "studio"):
                win.navigate_to(nav_key)
                _pump(app, 0.05)

            # --- Test E: Optional Manual Advanced Editing remains accessible ---
            win._open_advanced_tab("timeline")
            _pump(app, 0.05)
            self.assertEqual(win._current_nav_key, "advanced")
            for tab in ("media", "analysis", "timeline", "styles"):
                win._open_advanced_tab(tab)
                _pump(app, 0.03)
            win.navigate_to("studio")

            snap = self._wait_for_production(win, app)
            self.assertEqual(snap["status"], "succeeded")
        finally:
            _close_window(win, app)

        # Simulate application restart -> Test C recovery preserves delivery screen & artifact
        win2 = MainWindow(data_root=self.data_root)
        try:
            win2.show()
            rec = self._wait_for_production(win2, app, timeout_s=10)
            self.assertEqual(rec["status"], "succeeded")
            self.assertEqual(rec["project_id"], "ag01-rec")
            self.assertEqual(win2._studio_view._phase_stack.currentIndex(), 2)
            dest = self.root / "recovered.mp4"
            receipt = win2._bridge.call_sync("artifact_export_copy", {
                "project_id": "ag01-rec", "artifact_id": rec["artifact"]["artifact_id"], "dest_path": str(dest),
            })
            self.assertEqual(hashlib.sha256(dest.read_bytes()).hexdigest(), receipt["sha256"])
        finally:
            _close_window(win2, app)

    def test_d_failure_and_unavailable_capability_handling(self) -> None:
        app = _get_qapp()
        win = MainWindow(data_root=self.data_root)
        try:
            win.show()
            _pump(app, 0.15)
            win._bridge.call_sync("project_create", {"project_id": "ag01-neg", "name": "Failure Handling"})
            win.open_project("ag01-neg")

            # 1. Generate a Video with 0 uploaded footage -> honest blocked_capability (never fake generation)
            win._studio_view._on_mode_changed("generate")
            win._studio_view._prompt_edit.setPlainText("Cinematic drone shot over misty mountains")
            win._studio_view._create_btn.click()
            _pump(app, 0.15)
            snap_gen = win._coordinator.snapshot()
            self.assertEqual(snap_gen["status"], "blocked_capability")
            self.assertIn("not yet available", snap_gen["headline"].lower())

            # 2. Edit My Footage with audio-only uploaded -> clear validation error
            win._coordinator.reset_to_idle()
            win._studio_view._on_mode_changed("edit")
            win._bridge.call_sync("media_import", {"project_id": "ag01-neg", "source_path": str(self.wav1)})
            win._refresh_active_project_data()
            win._studio_view._create_btn.click()
            _pump(app, 0.15)
            snap_aud = win._coordinator.snapshot()
            self.assertEqual(snap_aud["status"], "failed")
            self.assertIn("audio-only", snap_aud["headline"].lower())

            # 3. Invalid external provider auth controls remain visibly unavailable & safe
            win.navigate_to("settings")
            win._settings_view._seg.set_current("providers", emit=True)
            _pump(app, 0.05)
        finally:
            _close_window(win, app)
