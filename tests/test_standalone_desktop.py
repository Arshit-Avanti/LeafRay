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
