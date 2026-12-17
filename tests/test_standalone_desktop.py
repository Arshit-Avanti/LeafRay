"""Cold Windows launcher and local Studio dependency regressions."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from leafray_stack.engines.python import PY_ENV_PYTHON, PY_ENV_ROOT, SAFE_SUBPROCESS_KWARGS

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
