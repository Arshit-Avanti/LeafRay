"""Cold Windows launcher and local Studio dependency regressions."""

import os
import asyncio
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event, Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from leafray_stack.engines.python import PY_ENV_PYTHON, PY_ENV_ROOT, SAFE_SUBPROCESS_KWARGS, studio_python

REPO_ROOT = Path(__file__).resolve().parents[1]


def explorer_env(scratch: Path) -> dict[str, str]:
    env = {name: os.environ[name] for name in (
        "SystemRoot", "WINDIR", "LOCALAPPDATA", "APPDATA", "USERPROFILE", "USERDOMAIN", "USERNAME",
    ) if name in os.environ}
    env.update(PATH=str(Path(env["SystemRoot"]) / "System32"), TEMP=str(scratch), TMP=str(scratch))
    return env


class StandaloneRuntimeTests(unittest.TestCase):
    def test_scout_and_native_dependencies_use_the_canonical_studio_venv(self):
        self.assertEqual(PY_ENV_PYTHON, Path(r"D:\LeafRayData\ag02\py_env\Scripts\python.exe"))
        code = """
import sys
from pathlib import Path
import cv2, jsonschema, mediapipe, numpy, psutil, scipy, soundfile, win32api
from leafray_stack.pro_studio import scout_worker, composition_engine
from leafray_stack.pro_studio.vfx_effects import _ensure_mediapipe
assert Path(sys.prefix).resolve() == Path(sys.argv[1]).resolve()
assert Path(mediapipe.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
assert Path(scout_worker.__file__).resolve().is_relative_to(Path.cwd())
assert Path(composition_engine.__file__).resolve().is_relative_to(Path.cwd())
assert _ensure_mediapipe()[2].PoseLandmarker
"""
        with tempfile.TemporaryDirectory(dir=r"D:\LeafRayData\temp") as temp:
            subprocess.run(
                [str(PY_ENV_PYTHON), "-E", "-s", "-B", "-c", code, str(PY_ENV_ROOT)],
                cwd=REPO_ROOT, env=explorer_env(Path(temp)), check=True, timeout=30,
                **SAFE_SUBPROCESS_KWARGS,
            )

    def test_dependency_message_does_not_disclose_traceback_paths(self):
        from leafray_worker.autonomous_bridge import _studio_process_failure

        error = _studio_process_failure([
            r'File "D:\private\footage.py", line 5',
            "ModuleNotFoundError: No module named 'mediapipe'",
        ])
        self.assertEqual(error.failure.name, "STUDIO_DEPENDENCY")
        self.assertIn("dependency missing: mediapipe", error.safe_message)
        self.assertNotIn("private", error.safe_message)

    def test_studio_waits_for_the_shared_slot_before_checking_memory(self):
        import win32api
        import win32event
        from leafray_stack.autonomous import local_inference

        mutex_name = rf"Local\LeafRayStudioContentionTest-{uuid.uuid4().hex}"
        create_mutex = win32event.CreateMutex
        wait = win32event.WaitForSingleObject
        owner_ready, waiting = Event(), Event()

        def hold_slot():
            lock = create_mutex(None, True, mutex_name)
            try:
                owner_ready.set()
                waiting.wait(5)
            finally:
                win32event.ReleaseMutex(lock)
                win32api.CloseHandle(lock)

        def notify_wait(handle, timeout):
            if timeout:
                waiting.set()
            return wait(handle, timeout)

        owner = Thread(target=hold_slot)
        owner.start()
        try:
            self.assertTrue(owner_ready.wait(5))
            with patch.object(win32event, "CreateMutex", side_effect=lambda a, b, n: create_mutex(a, b, mutex_name)), \
                    patch.object(win32event, "WaitForSingleObject", side_effect=notify_wait), \
                    patch.object(local_inference, "available_commit_bytes", return_value=0):
                with self.assertRaisesRegex(local_inference.InferenceBusy, "Inference busy"):
                    with local_inference._slot("llama_4b_vision"):
                        self.fail("A competing inference acquired the mutex")
                with local_inference.wait_for_inference_slot(3), self.assertRaises(MemoryError):
                    with local_inference._slot("llama_4b_vision"):
                        self.fail("The memory gate was bypassed")
            self.assertTrue(waiting.is_set())
        finally:
            waiting.set()
            owner.join(5)

    def test_consoleless_worker_reconnects_after_existing_owner_releases_lock(self):
        code = """
import sys
import traceback
from pathlib import Path
from PySide6.QtCore import QCoreApplication
from leafray_desktop.bridge import WorkerBridge

root, report = map(Path, sys.argv[1:])
app = QCoreApplication([])
owner, desktop = WorkerBridge(root), WorkerBridge(root)
try:
    assert sys.stdout is None and sys.stderr is None
    assert owner.start()["integrity_ok"]
    try:
        desktop.start()
    except RuntimeError as exc:
        assert "owns this data folder" in str(exc)
    else:
        raise AssertionError("The second worker acquired an owned database")
    owner.stop()
    result = desktop.call_sync("project_create", {"project_id": "fresh", "name": "Fresh"})
    assert result["project"]["project_id"] == "fresh"
    result = desktop.call_sync("worker_health")
    assert result["integrity_ok"]
    report.write_text("ok", encoding="utf-8")
except Exception:
    report.write_text(traceback.format_exc(), encoding="utf-8")
finally:
    desktop.stop()
    owner.stop()
"""
        with tempfile.TemporaryDirectory(dir=r"D:\LeafRayData\temp") as temp:
            scratch = Path(temp)
            report = scratch / "result.txt"
            subprocess.run(
                [str(Path(sys.executable).with_name("pythonw.exe")), "-E", "-s", "-B", "-c",
                 code, str(scratch / "data"), str(report)],
                cwd=REPO_ROOT, env=explorer_env(scratch), check=True, timeout=50,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            self.assertEqual(report.read_text(encoding="utf-8"), "ok")


class StudioProcessTests(unittest.IsolatedAsyncioTestCase):
    async def test_cofee0_traceback_reaches_the_worker_failure_summary(self):
        from leafray_worker.autonomous_bridge import _read_studio_process
        from leafray_worker.errors import WorkerError, WorkerFailure
        from leafray_worker.process_tree import owned_process_tree

        with tempfile.TemporaryDirectory(dir=r"D:\LeafRayData\temp") as temp:
            scratch = Path(temp)

            async def progress(*args):
                pass

            ctx = SimpleNamespace(
                job_id="job-test", project_id="fixture",
                media_store=SimpleNamespace(project=lambda _: scratch),
                cancel_event=asyncio.Event(), report_progress=progress,
            )
            async with owned_process_tree(
                *studio_python("-c", 'raise RuntimeError("Inference busy")'),
                cwd=REPO_ROOT, env=explorer_env(scratch),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                **SAFE_SUBPROCESS_KWARGS,
            ) as proc:
                with self.assertRaises(WorkerError) as result:
                    await _read_studio_process(ctx, proc, scratch / "receipt.json", None)
                self.assertEqual(proc.returncode, 1)
            self.assertIs(result.exception.failure, WorkerFailure.INFERENCE_BUSY)
            self.assertIn("Inference busy", result.exception.safe_message)
            log = (scratch / "outputs" / "logs" / "job-test_worker.log").read_text(encoding="utf-8")
            self.assertIn("RuntimeError: Inference busy", log)
            self.assertIn("process exit code: 1", log)

    async def test_closing_studio_job_terminates_descendants(self):
        import win32api
        import win32event
        from leafray_worker.process_tree import owned_process_tree

        code = (
            "import subprocess, sys, time; "
            "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
            "print(p.pid, flush=True); time.sleep(60)"
        )
        child = None
        try:
            async with owned_process_tree(
                *studio_python("-c", code), cwd=REPO_ROOT,
                stdout=asyncio.subprocess.PIPE, **SAFE_SUBPROCESS_KWARGS,
            ) as proc:
                pid = int(await asyncio.wait_for(proc.stdout.readline(), timeout=10))
                child = win32api.OpenProcess(0x00100000, False, pid)
            self.assertEqual(win32event.WaitForSingleObject(child, 5000), win32event.WAIT_OBJECT_0)
        finally:
            if child is not None:
                child.Close()


class PhaseDDesktopActivationTests(unittest.TestCase):
    def test_phase_d_desktop_ipc_engine_health_ui_and_nle_export(self):
        """Launch desktop-serve worker over Named Pipe IPC, inspect Pro Engines, UI widgets, NLE export, & LEAFRAY.lnk."""
        code = """
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback
import xml.etree.ElementTree as ET
from PySide6.QtWidgets import QApplication
from leafray_desktop.bridge import WorkerBridge
from leafray_desktop.main_window import MainWindow
from leafray_stack.engines.python import resolve_ffmpeg
from leafray_worker.errors import WorkerError
from leafray_worker.templates import CreativeIntent

root, report = map(Path, sys.argv[1:])
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
app = QApplication([])
bridge = WorkerBridge(root)
try:
    health = bridge.start()
    pe = health.get("pro_engines") or {}
    assert pe.get("llama_cpp", {}).get("status") == "active", pe
    assert pe.get("kokoro_onnx", {}).get("status") == "active", pe
    assert pe.get("birefnet", {}).get("status") == "active", pe
    assert pe.get("depth_anything_v2", {}).get("status") == "active", pe
    assert pe.get("deepfilternet", {}).get("status") == "active", pe
    assert pe.get("faster_whisper", {}).get("status") == "active", pe
    assert pe.get("openvino_genai", {}).get("status") == "partial", pe
    assert pe.get("whisperx", {}).get("status") == "blocked", pe

    win = MainWindow(data_root=root)
    win._settings_view.update_health(health, bridge.worker_pid)
    win._studio_view._voiceover_edit.setText("Handcrafted morning roast.")
    win._studio_view._denoise_chk.setChecked(True)
    win._studio_view._depth_chk.setChecked(True)
    intent_dict = win._studio_view.collect_intent()
    validated = CreativeIntent.model_validate(intent_dict)
    assert validated.voiceover_text == "Handcrafted morning roast."
    assert validated.denoise_dialogue is True
    assert validated.enable_depth_parallax is True
    assert validated.llm_backend in ("llama_cpp", "openvino_genai")
    win._poll_timer.stop()
    win._toast_timer.stop()
    win._bridge.stop()
    win.close()

    # Create a tiny valid clip and test timeline render -> NLE XML/EDL IPC export
    sample_mp4 = root / "sample.mp4"
    sample_mp4.parent.mkdir(parents=True, exist_ok=True)
    ff = resolve_ffmpeg()
    subprocess.run(
        [ff, "-y", "-f", "lavfi", "-i", "color=c=0x1e293b:s=320x180:r=24:d=1",
         "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(sample_mp4)],
        check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    bridge.call_sync("project_create", {"project_id": "phase-d-ipc", "name": "Phase D IPC"})
    imp = bridge.call_sync("media_import", {"project_id": "phase-d-ipc", "source_path": str(sample_mp4)})
    asset_id = imp["asset"]["asset_id"]
    tl_res = bridge.call_sync("timeline_create", {
        "project_id": "phase-d-ipc",
        "name": "Phase D Seq",
        "aspect_ratio": "16:9",
    })
    tl = tl_res["timeline"]
    tl2 = bridge.call_sync("timeline_add_clip", {
        "project_id": "phase-d-ipc",
        "timeline_id": tl["timeline_id"],
        "expected_revision": tl["revision"],
        "asset_id": asset_id,
        "in_ms": 0,
        "out_ms": 900,
    })["timeline"]
    rjob = bridge.call_sync("timeline_render", {
        "project_id": "phase-d-ipc",
        "timeline_id": tl["timeline_id"],
        "mode": "preview",
        "revision": tl2["revision"],
    })["job"]
    import time
    for _ in range(80):
        cur = bridge.call_sync("job_get", {"project_id": "phase-d-ipc", "job_id": rjob["job_id"]})["job"]
        if cur["status"] == "succeeded":
            break
        if cur["status"] in ("failed", "cancelled"):
            raise AssertionError(f"Render job failed: {cur}")
        time.sleep(0.2)
    else:
        raise AssertionError("Render job timed out")
    art_id = cur["result"]["artifact_id"]
    (root / "exports_test").mkdir(parents=True, exist_ok=True)
    xml_out = root / "exports_test" / "out.xml"
    edl_out = root / "exports_test" / "out.edl"
    res_xml = bridge.call_sync("artifact_export_nle", {
        "project_id": "phase-d-ipc", "artifact_id": art_id, "dest_path": str(xml_out), "fmt": "xml",
    })
    res_edl = bridge.call_sync("artifact_export_nle", {
        "project_id": "phase-d-ipc", "artifact_id": art_id, "dest_path": str(edl_out), "fmt": "edl",
    })
    ET.parse(res_xml["exported_path"])
    assert "TITLE:" in Path(res_edl["exported_path"]).read_text(encoding="utf-8")
    try:
        bridge.call_sync("artifact_export_nle", {
            "project_id": "phase-d-ipc", "artifact_id": art_id, "dest_path": str(xml_out), "fmt": "xml",
        })
    except WorkerError as exc:
        assert exc.failure.name == "DENIED"
    else:
        raise AssertionError("Duplicate NLE export path must be denied")
    report.write_text("ok", encoding="utf-8")
except Exception:
    report.write_text(traceback.format_exc(), encoding="utf-8")
finally:
    bridge.stop()
"""
        stage_py = Path(r"D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe")
        runner = stage_py if stage_py.is_file() else Path(sys.executable)
        with tempfile.TemporaryDirectory(dir=r"D:\LeafRayData\temp") as temp:
            scratch = Path(temp)
            report = scratch / "phase_d.txt"
            proc = subprocess.run(
                [str(runner), "-E", "-s", "-B", "-c", code, str(scratch / "data"), str(report)],
                cwd=REPO_ROOT, env={**explorer_env(scratch), "QT_QPA_PLATFORM": "offscreen"},
                capture_output=True, text=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW,
            )
            rep_txt = report.read_text(encoding="utf-8") if report.is_file() else ""
            self.assertEqual(proc.returncode, 0, msg=f"stderr={proc.stderr}\nreport={rep_txt}")
            self.assertEqual(rep_txt, "ok")

        # Verify desktop shortcut C:\Users\Arshit Anand\OneDrive\Desktop\LEAFRAY.lnk
        lnk_path = Path(r"C:\Users\Arshit Anand\OneDrive\Desktop\LEAFRAY.lnk")
        if lnk_path.is_file():
            ps = (
                "$ws = New-Object -ComObject WScript.Shell; "
                f"$l = $ws.CreateShortcut('{lnk_path}'); "
                "Write-Output ($l.TargetPath + '|' + $l.Arguments + '|' + $l.WorkingDirectory + '|' + $l.IconLocation)"
            )
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", ps],
                text=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW,
            ).strip()
            target, args, workdir, icon = out.split("|")
            self.assertEqual(target.lower(), r"d:\leafraydata\temp\stage00c\.venv\scripts\pythonw.exe")
            self.assertEqual(args, r"-E -s -B -m leafray_desktop --data-root D:\LeafRayData")
            self.assertEqual(workdir.lower(), r"d:\leafray")
            self.assertEqual(icon.lower(), r"d:\leafray\leafray_desktop\assets\leafray.ico,0")
