"""Isolated OpenVINO GenAI backend adapter and device probe for Intel Core Ultra 5 125H (CPU/GPU/NPU)."""

from __future__ import annotations

import gc
import json
from pathlib import Path
import time
from typing import Any, Optional

from .local_inference import available_commit_bytes, available_memory_bytes, wait_for_inference_slot

OPENVINO_MODELS_DIR = Path(r"D:\LeafRayData\models\openvino")
DEFAULT_OV_MODEL_DIR = OPENVINO_MODELS_DIR / "Qwen3.5-4B-ov-int4"


def probe_openvino_genai(model_dir: Optional[Path] = None) -> dict[str, Any]:
    """Inspect OpenVINO GenAI runtime availability, Core Ultra devices, and local IR weights."""
    target_dir = Path(model_dir) if model_dir is not None else DEFAULT_OV_MODEL_DIR
    info: dict[str, Any] = {
        "runtime_installed": False,
        "devices": [],
        "npu_available": False,
        "gpu_available": False,
        "ir_model_dir": str(target_dir),
        "ir_model_present": target_dir.is_dir() and (target_dir / "openvino_model.xml").is_file(),
        "default_backend": "llama.cpp CPU",
        "status": "NOT_INSTALLED",
    }
    try:
        import openvino as ov
        import openvino_genai as ov_genai  # noqa: F401

        devices = list(ov.Core().available_devices)
        info["runtime_installed"] = True
        info["openvino_version"] = str(getattr(ov, "__version__", ""))
        info["devices"] = devices
        info["npu_available"] = "NPU" in devices
        info["gpu_available"] = any(str(d).startswith("GPU") for d in devices)
        info["status"] = "VERIFIED_ACTIVE" if info["ir_model_present"] else "PARTIAL_NO_IR_WEIGHTS"
    except Exception as exc:
        info["error"] = f"{type(exc).__name__}: {exc}"
        info["status"] = "BLOCKED"
    return info


def run_openvino_text_json(
    prompt: str,
    schema: dict[str, Any] | None = None,
    *,
    device: str = "NPU",
    max_tokens: int = 512,
    model_dir: Optional[Path] = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run local OpenVINO GenAI LLM generation when IR weights exist; unload immediately after."""
    target_dir = Path(model_dir) if model_dir is not None else DEFAULT_OV_MODEL_DIR
    if not (target_dir / "openvino_model.xml").is_file():
        raise FileNotFoundError(
            f"OpenVINO IR weights missing at {target_dir}; keeping llama.cpp CPU GGUF backend active."
        )
    if available_memory_bytes() < 768 * 2**20 or available_commit_bytes() < 1536 * 2**20:
        raise MemoryError("Insufficient available RAM for OpenVINO GenAI inference.")

    import openvino_genai as ov_genai

    with wait_for_inference_slot(180):
        t0 = time.monotonic()
        pipe = ov_genai.LLMPipeline(str(target_dir), device)
        try:
            cfg = ov_genai.GenerationConfig()
            cfg.max_new_tokens = int(max_tokens)
            cfg.temperature = 0.0
            full_prompt = prompt
            if schema is not None:
                full_prompt += "\nReturn strictly valid JSON only."
            raw = pipe.generate(full_prompt, cfg)
            dt = round(time.monotonic() - t0, 3)
            txt = str(raw).strip()
            s_idx, e_idx = txt.find("{"), txt.rfind("}")
            if s_idx != -1 and e_idx > s_idx:
                txt = txt[s_idx:e_idx + 1]
            parsed = json.loads(txt)
            return parsed, {"device": f"openvino:{device}", "seconds": dt, "model_dir": str(target_dir)}
        finally:
            del pipe
            gc.collect()
