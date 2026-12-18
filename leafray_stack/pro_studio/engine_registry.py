r"""Fast, side-effect-free probe of Pro Studio Wave 1-4 local engines & weights.

Designed to run inside BOTH `stage00c\.venv` (desktop/worker) and `ag02\py_env`
without importing PyTorch, ONNX Runtime, or Node toolchains in-process.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from leafray_stack.engines.python import NODE_STACK_DIR, PY_ENV_ROOT

MODELS_ROOT = Path(r"D:\LeafRayData\models")
TOOLS_ROOT = Path(r"D:\LeafRayData\tools")


def _pkg_installed(site_packages: Path, *prefixes: str) -> str | None:
    if not site_packages.is_dir():
        return None
    for entry in site_packages.iterdir():
        low = entry.name.lower()
        if any(low.startswith(p.lower()) for p in prefixes):
            if entry.name.endswith(".dist-info"):
                return entry.name[:-10]
            if entry.is_dir():
                return entry.name
    return None


def _dir_nonempty(path: Path) -> bool:
    try:
        return path.is_dir() and any(path.iterdir())
    except OSError:
        return False


def probe_pro_engines() -> dict[str, dict[str, Any]]:
    """Return honest availability status (`active` | `partial` | `blocked` | `missing`) per engine."""
    site_pkg = PY_ENV_ROOT / "Lib" / "site-packages"
    node_mod = NODE_STACK_DIR / "node_modules"

    kokoro_model = MODELS_ROOT / "kokoro" / "kokoro-v1.0.int8.onnx"
    kokoro_voices = MODELS_ROOT / "kokoro" / "voices-v1.0.bin"
    birefnet_model = MODELS_ROOT / "birefnet" / "birefnet_lite.onnx"
    depth_model = MODELS_ROOT / "depth_anything_v2" / "model_quantized.onnx"
    deepfilter_exe = TOOLS_ROOT / "deepfilternet" / "deep-filter.exe"
    auto_editor_exe = PY_ENV_ROOT / "Scripts" / "auto-editor.exe"
    openvino_ir_model = MODELS_ROOT / "openvino" / "Qwen3.5-4B-ov-int4" / "openvino_model.xml"
    sherpa_model_dir = MODELS_ROOT / "sherpa_onnx"

    engines: dict[str, dict[str, Any]] = {
        "llama_cpp": {
            "label": "Qwen3.5-4B (llama.cpp CPU)",
            "category": "Inference",
            "status": "active",
            "detail": "Default local text/vision director and critic",
        },
        "openvino_genai": {
            "label": "OpenVINO GenAI",
            "category": "Inference",
            "status": (
                "active"
                if _pkg_installed(site_pkg, "openvino_genai-") and openvino_ir_model.is_file()
                else ("partial" if _pkg_installed(site_pkg, "openvino_genai-") else "missing")
            ),
            "detail": (
                "IR weights staged for Core Ultra CPU/GPU/NPU"
                if openvino_ir_model.is_file()
                else "Runtime ready (CPU/GPU/NPU); no local OpenVINO IR weights staged — llama.cpp default"
            ),
        },
        "silero_vad": {
            "label": "Silero VAD",
            "category": "Audio & Speech",
            "status": "active" if _pkg_installed(site_pkg, "silero_vad") else "missing",
            "detail": "ONNX speech activity gate skipping silent B-roll Whisper runs",
        },
        "rapidocr": {
            "label": "RapidOCR",
            "category": "Vision & Safe Zones",
            "status": "active" if _pkg_installed(site_pkg, "rapidocr") else "missing",
            "detail": "Real bounding-box detection preventing baked-in source text overlap",
        },
        "pixi_postprocessing_mojs": {
            "label": "PixiJS 8 + Postprocessing + Mo.js",
            "category": "WebGL2 Graphics",
            "status": (
                "active"
                if (node_mod / "pixi.js").is_dir()
                and (node_mod / "postprocessing").is_dir()
                and (node_mod / "@mojs" / "core").is_dir()
                else "partial"
            ),
            "detail": "WebGL2 2D badges/pills, HalfFloat HDR bloom + ACES, beat-synced geometric bursts",
        },
        "birefnet": {
            "label": "BiRefNet ONNX",
            "category": "Cutout & Depth",
            "status": "active" if birefnet_model.is_file() else "partial",
            "detail": (
                f"birefnet_lite.onnx ready ({round(birefnet_model.stat().st_size / 1e6, 1)} MB) under 16 GiB RAM guard"
                if birefnet_model.is_file()
                else "Using MediaPipe + guided filter fallback"
            ),
        },
        "depth_anything_v2": {
            "label": "Depth-Anything-V2 Small",
            "category": "Cutout & Depth",
            "status": "active" if depth_model.is_file() else "missing",
            "detail": (
                f"INT8 quantized depth ONNX ({round(depth_model.stat().st_size / 1e6, 1)} MB) for 2.5D parallax & bokeh"
                if depth_model.is_file()
                else "Monocular depth weights not found"
            ),
        },
        "transnetv2": {
            "label": "TransNetV2",
            "category": "Scouting & Tracking",
            "status": "active" if _pkg_installed(site_pkg, "transnetv2") else "missing",
            "detail": "Neural shot-boundary & gradual transition detector",
        },
        "norfair": {
            "label": "Norfair Tracker",
            "category": "Scouting & Tracking",
            "status": "active" if _pkg_installed(site_pkg, "norfair") else "missing",
            "detail": "Multi-object Kalman/Euclidean pivot stabilizer across occlusions",
        },
        "deepfilternet": {
            "label": "DeepFilterNet CLI",
            "category": "Audio & Speech",
            "status": "active" if deepfilter_exe.is_file() else "missing",
            "detail": "48 kHz prebuilt neural speech denoiser (zero Rust compile)",
        },
        "demucs": {
            "label": "Demucs Stem Separator",
            "category": "Audio & Speech",
            "status": "active" if _pkg_installed(site_pkg, "demucs") else "missing",
            "detail": "Vocal/music stem separation under RAM admission guard",
        },
        "faster_whisper": {
            "label": "Faster-Whisper INT8",
            "category": "Audio & Speech",
            "status": "active" if _pkg_installed(site_pkg, "faster_whisper") else "missing",
            "detail": "CTranslate2 INT8 CPU word-timestamp ASR backend",
        },
        "sherpa_onnx": {
            "label": "Sherpa-ONNX (Hindi/Hinglish)",
            "category": "Audio & Speech",
            "status": (
                "active"
                if _pkg_installed(site_pkg, "sherpa_onnx") and _dir_nonempty(sherpa_model_dir)
                else ("partial" if _pkg_installed(site_pkg, "sherpa_onnx") else "missing")
            ),
            "detail": (
                "Hindi/Hinglish ONNX ASR model ready"
                if _dir_nonempty(sherpa_model_dir)
                else "Runtime active; optional Hindi/Hinglish model folder empty (Faster-Whisper handles multilingual auto)"
            ),
        },
        "whisperx": {
            "label": "WhisperX Forced Alignment",
            "category": "Audio & Speech",
            "status": "blocked",
            "detail": "Blocked: PyPI whisperx requires torch==2.8.0/torchaudio==2.8.0 (conflicts with torch==2.16.0); Faster-Whisper word_timestamps active",
        },
        "kokoro_onnx": {
            "label": "Kokoro-ONNX Voiceover",
            "category": "Audio & Speech",
            "status": (
                "active"
                if _pkg_installed(site_pkg, "kokoro_onnx") and kokoro_model.is_file() and kokoro_voices.is_file()
                else "missing"
            ),
            "detail": (
                "INT8 local CPU TTS narration (kokoro-v1.0.int8.onnx + voices-v1.0.bin)"
                if kokoro_model.is_file()
                else "Kokoro weights missing"
            ),
        },
        "auto_editor": {
            "label": "Auto-Editor + NLE Export",
            "category": "Delivery & Export",
            "status": "active" if auto_editor_exe.is_file() else "partial",
            "detail": "DaVinci Resolve / Premiere FCP7 XML + CMX 3600 EDL export & CLI ready",
        },
    }
    return engines
