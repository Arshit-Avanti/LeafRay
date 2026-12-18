"""LeafRay AG-02 reusable production component engines (codex-ready, isolated runtime)."""

from __future__ import annotations

from pathlib import Path
import os
import shutil
import subprocess
import sys

SAFE_SUBPROCESS_KWARGS: dict = {
    "stdin": subprocess.DEVNULL,
    **({"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}),
}

AG02_DATA_ROOT = Path(r"D:\LeafRayData\ag02")
STACK_ROOT = Path(__file__).resolve().parents[2]
PY_ENV_ROOT = AG02_DATA_ROOT / "py_env"
PY_ENV_PYTHON = PY_ENV_ROOT / "Scripts" / "python.exe"
PY_ENV_SITE_PACKAGES = PY_ENV_ROOT / "Lib" / "site-packages"
NODE_STACK_DIR = AG02_DATA_ROOT / "node_stack"
HYPERFRAMES_CMD = NODE_STACK_DIR / "node_modules" / ".bin" / "hyperframes.cmd"
FFMPEG_DEFAULT = (
    Path(os.environ.get("LOCALAPPDATA") or r"D:\LeafRayData\tools")
    / "Microsoft/WinGet/Packages"
    / "Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.1-full_build/bin/ffmpeg.exe"
)
FFPROBE_DEFAULT = FFMPEG_DEFAULT.with_name("ffprobe.exe")


def studio_python(*args: str) -> list[str]:
    return [str(PY_ENV_PYTHON), "-E", "-s", "-X", "utf8", "-u", "-B", *args]


def studio_python_command(module: str, *args: str) -> list[str]:
    """Run repository modules from the canonical Studio venv without Python environment overrides."""
    return studio_python("-m", module, *args)


def resolve_ffmpeg() -> str:
    return str(FFMPEG_DEFAULT) if FFMPEG_DEFAULT.is_file() else (shutil.which("ffmpeg") or "ffmpeg")


def resolve_ffprobe() -> str:
    return str(FFPROBE_DEFAULT) if FFPROBE_DEFAULT.is_file() else (shutil.which("ffprobe") or "ffprobe")


def clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(val)))


def aspect_size(aspect: str, high_res: bool = True) -> tuple[int, int]:
    if aspect == "9:16":
        return (1080, 1920) if high_res else (540, 960)
    if aspect == "1:1":
        return (1080, 1080) if high_res else (540, 540)
    return (1920, 1080) if high_res else (960, 540)
