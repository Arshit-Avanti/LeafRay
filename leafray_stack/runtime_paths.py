"""Centralized D:\\LeafRayData path and environment lock for all LeafRay processes.

Ensures every runtime cache, temp directory, model cache, browser profile,
Crashpad dump directory, project directory, and default export directory
resolves strictly under ``D:\\LeafRayData`` with zero runtime writes to ``C:\\``.
"""

from __future__ import annotations

import os
from pathlib import Path
import tempfile

DEFAULT_DATA_ROOT = Path(r"D:\LeafRayData")


def _is_c_drive(raw_path: str | Path | None) -> bool:
    if not raw_path:
        return True
    s = str(raw_path).strip()
    if not s:
        return True
    drive = Path(s).drive.upper()
    return drive == "C:" or s.upper().startswith(("C:\\", "C:/"))


def _lock_env_dir(key: str, default_dir: Path, *, allow_existing_non_c: bool = True) -> Path:
    current = os.environ.get(key, "").strip()
    if allow_existing_non_c and current and not _is_c_drive(current) and Path(current).exists():
        target = Path(current)
    else:
        target = default_dir
        os.environ[key] = str(target)
    target.mkdir(parents=True, exist_ok=True)
    return target


def resolve_data_root(data_root: Path | str | None = None) -> Path:
    """Resolve the active LeafRay data root, rejecting C:\\ defaults."""
    if data_root is not None:
        return Path(data_root)
    env_root = os.environ.get("LEAFRAY_DATA_ROOT", "").strip()
    if env_root and not _is_c_drive(env_root):
        return Path(env_root)
    return DEFAULT_DATA_ROOT


def configure_runtime_paths(data_root: Path | str | None = None) -> Path:
    """Create D:\\LeafRayData directories and lock temp/cache/model/browser env vars."""
    root = resolve_data_root(data_root)
    cache_root = DEFAULT_DATA_ROOT if (data_root is not None and root != DEFAULT_DATA_ROOT) else root
    temp_root = cache_root / "temp"
    runtime_tmp = temp_root / "runtime_tmp"
    browser_profile = temp_root / "browser_profile"
    pkg_cache = temp_root / "pkg_cache"
    models = cache_root / "models"
    projects = root / "projects"
    outputs = root / "outputs"
    exports = root / "exports"
    logs = root / "logs"

    for d in (
        projects,
        outputs,
        exports,
        logs,
        root / "temp",
        models,
        models / "rapidocr",
        models / "faster_whisper",
        temp_root,
        runtime_tmp,
        browser_profile,
        browser_profile / "crashpad",
        browser_profile / "disk_cache",
        browser_profile / "env_home",
        pkg_cache,
        pkg_cache / "pip",
        pkg_cache / "uv",
        pkg_cache / "hf",
        pkg_cache / "hf" / "hub",
        pkg_cache / "torch",
        pkg_cache / "xdg",
        pkg_cache / "npm",
        pkg_cache / "matplotlib",
        pkg_cache / "hyperframes",
        pkg_cache / "playwright",
        pkg_cache / "puppeteer",
    ):
        d.mkdir(parents=True, exist_ok=True)

    os.environ.setdefault("PYTHONUTF8", "1")

    locked_tmp = _lock_env_dir("TEMP", runtime_tmp)
    _lock_env_dir("TMP", locked_tmp)
    _lock_env_dir("TMPDIR", locked_tmp)
    tempfile.tempdir = str(locked_tmp)

    _lock_env_dir("PIP_CACHE_DIR", pkg_cache / "pip")
    _lock_env_dir("UV_CACHE_DIR", pkg_cache / "uv")
    hf_home = _lock_env_dir("HF_HOME", pkg_cache / "hf")
    _lock_env_dir("HF_HUB_CACHE", hf_home / "hub")
    _lock_env_dir("HUGGINGFACE_HUB_CACHE", hf_home / "hub")
    _lock_env_dir("TORCH_HOME", pkg_cache / "torch")
    _lock_env_dir("XDG_CACHE_HOME", pkg_cache / "xdg")
    _lock_env_dir("npm_config_cache", pkg_cache / "npm")
    _lock_env_dir("MPLCONFIGDIR", pkg_cache / "matplotlib")
    _lock_env_dir("RAPIDOCR_CACHE_DIR", models / "rapidocr")
    _lock_env_dir("HYPERFRAMES_CACHE_DIR", pkg_cache / "hyperframes")
    _lock_env_dir("PLAYWRIGHT_BROWSERS_PATH", pkg_cache / "playwright")
    _lock_env_dir("PUPPETEER_CACHE_DIR", pkg_cache / "puppeteer")
    _lock_env_dir("PUPPETEER_TMP_DIR", browser_profile)

    os.environ["LEAFRAY_DATA_ROOT"] = str(root)
    os.environ["LEAFRAY_MODELS_DIR"] = str(models)
    os.environ["LEAFRAY_PROJECTS_DIR"] = str(projects)
    os.environ["LEAFRAY_OUTPUTS_DIR"] = str(outputs)
    os.environ["LEAFRAY_EXPORTS_DIR"] = str(exports)
    os.environ["LEAFRAY_LOGS_DIR"] = str(logs)
    os.environ["LEAFRAY_RUNTIME_TMP"] = str(locked_tmp)
    os.environ["LEAFRAY_BROWSER_PROFILE_DIR"] = str(browser_profile)

    node_stack_cand = root / "ag02" / "node_stack"
    default_node_stack = DEFAULT_DATA_ROOT / "ag02" / "node_stack"
    node_stack = node_stack_cand if node_stack_cand.is_dir() else default_node_stack
    _lock_env_dir("LEAFRAY_NODE_STACK_DIR", node_stack)
    return root


def runtime_tmp_dir(data_root: Path | str | None = None) -> Path:
    configure_runtime_paths(data_root)
    return Path(os.environ["TEMP"])


def browser_profile_dir(data_root: Path | str | None = None) -> Path:
    configure_runtime_paths(data_root)
    return Path(os.environ["LEAFRAY_BROWSER_PROFILE_DIR"])


def models_dir(data_root: Path | str | None = None) -> Path:
    configure_runtime_paths(data_root)
    return Path(os.environ["LEAFRAY_MODELS_DIR"])


def outputs_dir(data_root: Path | str | None = None) -> Path:
    configure_runtime_paths(data_root)
    return Path(os.environ["LEAFRAY_OUTPUTS_DIR"])


def projects_dir(data_root: Path | str | None = None) -> Path:
    configure_runtime_paths(data_root)
    return Path(os.environ["LEAFRAY_PROJECTS_DIR"])


def browser_subprocess_env(base_env: dict[str, str] | None = None) -> dict[str, str]:
    """Build a subprocess env dict for Node/Playwright/Puppeteer/Edge with all caches on D:."""
    configure_runtime_paths()
    env = dict(base_env if base_env is not None else os.environ)
    for key in (
        "TEMP",
        "TMP",
        "TMPDIR",
        "PIP_CACHE_DIR",
        "UV_CACHE_DIR",
        "HF_HOME",
        "HF_HUB_CACHE",
        "HUGGINGFACE_HUB_CACHE",
        "TORCH_HOME",
        "XDG_CACHE_HOME",
        "npm_config_cache",
        "MPLCONFIGDIR",
        "RAPIDOCR_CACHE_DIR",
        "HYPERFRAMES_CACHE_DIR",
        "PLAYWRIGHT_BROWSERS_PATH",
        "PUPPETEER_CACHE_DIR",
        "PUPPETEER_TMP_DIR",
        "LEAFRAY_DATA_ROOT",
        "LEAFRAY_MODELS_DIR",
        "LEAFRAY_PROJECTS_DIR",
        "LEAFRAY_OUTPUTS_DIR",
        "LEAFRAY_EXPORTS_DIR",
        "LEAFRAY_LOGS_DIR",
        "LEAFRAY_RUNTIME_TMP",
        "LEAFRAY_BROWSER_PROFILE_DIR",
        "LEAFRAY_NODE_STACK_DIR",
    ):
        if key in os.environ:
            env[key] = os.environ[key]
    return env
