"""Regression tests ensuring all LeafRay runtime paths stay locked onto D:\\LeafRayData."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from leafray_stack.runtime_paths import (
    DEFAULT_DATA_ROOT,
    browser_subprocess_env,
    configure_runtime_paths,
    models_dir,
    outputs_dir,
    projects_dir,
    runtime_tmp_dir,
)


class RuntimePathLockTests(unittest.TestCase):
    def test_c_drive_env_vars_are_overridden_to_d_drive(self):
        c_polluted = {
            "TEMP": r"C:\Users\Example\AppData\Local\Temp",
            "TMP": r"C:\Users\Example\AppData\Local\Temp",
            "TMPDIR": r"C:\Windows\Temp",
            "PIP_CACHE_DIR": r"C:\Users\Example\AppData\Local\pip\cache",
            "HF_HOME": r"C:\Users\Example\.cache\huggingface",
            "TORCH_HOME": r"C:\Users\Example\.cache\torch",
            "XDG_CACHE_HOME": r"C:\Users\Example\.cache",
            "npm_config_cache": r"C:\Users\Example\AppData\Local\npm-cache",
            "RAPIDOCR_CACHE_DIR": r"C:\Users\Example\.cache\rapidocr",
            "HYPERFRAMES_CACHE_DIR": r"C:\Users\Example\.cache\hyperframes",
            "MPLCONFIGDIR": r"C:\Users\Example\.matplotlib",
            "PLAYWRIGHT_BROWSERS_PATH": r"C:\Users\Example\AppData\Local\ms-playwright",
        }
        with patch.dict(os.environ, c_polluted, clear=False):
            root = configure_runtime_paths(DEFAULT_DATA_ROOT)
            self.assertEqual(root, DEFAULT_DATA_ROOT)
            self.assertEqual(Path(os.environ["TEMP"]), DEFAULT_DATA_ROOT / "temp" / "runtime_tmp")
            self.assertEqual(Path(os.environ["TMP"]), DEFAULT_DATA_ROOT / "temp" / "runtime_tmp")
            self.assertEqual(Path(tempfile.gettempdir()), DEFAULT_DATA_ROOT / "temp" / "runtime_tmp")
            self.assertEqual(Path(os.environ["PIP_CACHE_DIR"]), DEFAULT_DATA_ROOT / "temp" / "pkg_cache" / "pip")
            self.assertEqual(Path(os.environ["HF_HOME"]), DEFAULT_DATA_ROOT / "temp" / "pkg_cache" / "hf")
            self.assertEqual(Path(os.environ["TORCH_HOME"]), DEFAULT_DATA_ROOT / "temp" / "pkg_cache" / "torch")
            self.assertEqual(Path(os.environ["XDG_CACHE_HOME"]), DEFAULT_DATA_ROOT / "temp" / "pkg_cache" / "xdg")
            self.assertEqual(Path(os.environ["npm_config_cache"]), DEFAULT_DATA_ROOT / "temp" / "pkg_cache" / "npm")
            self.assertEqual(Path(os.environ["RAPIDOCR_CACHE_DIR"]), DEFAULT_DATA_ROOT / "models" / "rapidocr")
            self.assertEqual(Path(os.environ["HYPERFRAMES_CACHE_DIR"]), DEFAULT_DATA_ROOT / "temp" / "pkg_cache" / "hyperframes")
            self.assertEqual(Path(os.environ["MPLCONFIGDIR"]), DEFAULT_DATA_ROOT / "temp" / "pkg_cache" / "matplotlib")
            self.assertEqual(Path(os.environ["PLAYWRIGHT_BROWSERS_PATH"]), DEFAULT_DATA_ROOT / "temp" / "pkg_cache" / "playwright")
            self.assertEqual(models_dir(), DEFAULT_DATA_ROOT / "models")
            self.assertEqual(projects_dir(), DEFAULT_DATA_ROOT / "projects")
            self.assertEqual(outputs_dir(), DEFAULT_DATA_ROOT / "outputs")
            self.assertEqual(runtime_tmp_dir(), DEFAULT_DATA_ROOT / "temp" / "runtime_tmp")

            benv = browser_subprocess_env()
            for key in ("TEMP", "TMP", "LEAFRAY_BROWSER_PROFILE_DIR", "HYPERFRAMES_CACHE_DIR"):
                self.assertTrue(benv[key].upper().startswith("D:\\"), f"{key}={benv[key]}")

    def test_browser_profile_helper_targets_d_drive_and_cleans_up(self):
        mjs = Path(__file__).resolve().parents[1] / "leafray_stack" / "engines" / "web" / "browser_profile.mjs"
        code = (
            f"import {{ prepareBrowserProfile }} from {mjs.as_uri()!r};\n"
            "const p = prepareBrowserProfile('test-lock-');\n"
            "console.log(JSON.stringify({userDataDir: p.userDataDir, local: p.browserEnv.LOCALAPPDATA, tmp: p.browserEnv.TEMP, args: p.profileArgs}));\n"
            "p.cleanup();\n"
        )
        out = subprocess.check_output(
            ["node", "--input-type=module", "-e", code],
            env=browser_subprocess_env(),
            text=True,
            timeout=15,
        ).strip()
        import json

        info = json.loads(out)
        self.assertTrue(info["userDataDir"].upper().startswith(r"D:\LEAFRAYDATA\TEMP\BROWSER_PROFILE"))
        self.assertFalse(Path(info["userDataDir"]).exists())
        self.assertTrue(info["local"].upper().startswith(r"D:\LEAFRAYDATA\TEMP\BROWSER_PROFILE"))
        self.assertTrue(info["tmp"].upper().startswith(r"D:\LEAFRAYDATA\TEMP"))
        self.assertTrue(any("--crash-dumps-dir=D:\\LeafRayData\\temp\\browser_profile\\crashpad".lower() in a.lower() for a in info["args"]))
