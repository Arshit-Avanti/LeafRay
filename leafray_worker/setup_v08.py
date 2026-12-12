"""Read-only preflight for the V08 Windows desktop and native worker."""

import asyncio
from io import BytesIO
from hashlib import file_digest
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import shutil
import sys

DESKTOP_REQUIREMENTS = {
    "PySide6-Essentials": "6.12.1",
    "PySide6-Addons": "6.12.1",
    "shiboken6": "6.12.1",
    "pydantic": "2.14.4",
    "jsonschema": "4.26.0",
    "pywin32": "312",
    "httpx": "0.29.0",
}
OPTIONAL_PACKAGES = ("hyperframes", "gsap", "three", "gl-transitions")


def check_setup() -> dict:
    required = {}
    for name, expected in DESKTOP_REQUIREMENTS.items():
        try:
            installed = version(name)
        except PackageNotFoundError:
            installed = None
        required[name] = {"expected": expected, "installed": installed, "ready": installed == expected}
    python_ok = sys.platform == "win32" and sys.version_info[:2] == (3, 12)
    codecs = {}
    decoder_profile = False
    if python_ok and all(check["ready"] for check in required.values()):
        import pywintypes

        from .decoder import BIN, PINS, run_codec
        from .errors import WorkerError
        from .local_files import locked_reader

        for tool, expected in PINS.items():
            try:
                with locked_reader(BIN / f"{tool}.exe") as stream:
                    ready = file_digest(stream, "sha256").hexdigest() == expected
            except (OSError, WorkerError, pywintypes.error):
                ready = False
            codecs[tool] = {"pin_matches": ready}
        if all(tool["pin_matches"] for tool in codecs.values()):
            output = BytesIO()
            try:
                asyncio.run(run_codec("ffprobe", ["-version"], None, output, limit=8192, timeout=8))
                decoder_profile = output.getvalue().startswith(b"ffprobe version 9.1")
            except WorkerError:
                pass
    ag02 = Path(r"D:\LeafRayData\ag02")
    package_root = ag02 / "node_stack" / "node_modules"
    optional = {}
    for module in OPTIONAL_PACKAGES:
        try:
            metadata = json.loads((package_root / module / "package.json").read_bytes())
            optional[module] = metadata["version"]
        except (OSError, ValueError, KeyError):
            optional[module] = None
    return {
        "ready": python_ok and all(check["ready"] for check in required.values())
        and bool(codecs) and all(tool["pin_matches"] for tool in codecs.values()) and decoder_profile,
        "python": {"installed": ".".join(map(str, sys.version_info[:3])), "required": "Windows Python 3.12"},
        "desktop_dependencies": required,
        "pinned_codecs": codecs,
        "sandboxed_ffprobe_runs": decoder_profile,
        "optional": {
            "node_on_path": shutil.which("node") is not None,
            "ag02_python_present": (ag02 / "py_env" / "Scripts" / "python.exe").is_file(),
            "installed_package_versions": optional,
        },
    }


if __name__ == "__main__":
    receipt = check_setup()
    print(json.dumps(receipt, indent=2))
    raise SystemExit(0 if receipt["ready"] else 2)
