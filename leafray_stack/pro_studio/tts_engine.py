"""Local CPU AI voiceover synthesis using hexgrad/kokoro (kokoro-onnx INT8)."""

from __future__ import annotations

import gc
import os
from pathlib import Path
from typing import Any, Optional

import numpy as np
import soundfile as sf

KOKORO_MODEL_PATH = Path(r"D:\LeafRayData\models\kokoro\kokoro-v1.0.int8.onnx")
KOKORO_VOICES_PATH = Path(r"D:\LeafRayData\models\kokoro\voices-v1.0.bin")


def kokoro_status() -> dict[str, Any]:
    """Return Kokoro ONNX runtime & local weight status."""
    runtime_ok = False
    try:
        import kokoro_onnx  # noqa: F401

        runtime_ok = True
    except Exception:
        runtime_ok = False
    weights_ok = KOKORO_MODEL_PATH.is_file() and KOKORO_VOICES_PATH.is_file()
    return {
        "runtime_installed": runtime_ok,
        "weights_present": weights_ok,
        "model_path": str(KOKORO_MODEL_PATH),
        "voices_path": str(KOKORO_VOICES_PATH),
        "ready": runtime_ok and weights_ok,
    }


def synthesize_voiceover(
    text: str,
    out_wav_path: str | Path,
    *,
    voice: str = "af_heart",
    speed: float = 1.0,
    lang: str = "en-us",
    min_avail_mb: int = 768,
) -> dict[str, Any]:
    """Synthesize clean voiceover WAV via Kokoro INT8 ONNX, then unload immediately."""
    clean_text = " ".join(str(text or "").split()).strip()
    out_p = Path(out_wav_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    if not clean_text:
        raise ValueError("Voiceover script cannot be empty.")
    st = kokoro_status()
    if not st["ready"]:
        raise FileNotFoundError("Kokoro ONNX runtime or local weights missing in D:\\LeafRayData\\models\\kokoro.")
    try:
        from leafray_worker.resources import available_memory_bytes

        if available_memory_bytes() < int(min_avail_mb) * (1024 * 1024):
            raise MemoryError("Insufficient available RAM for Kokoro voiceover synthesis.")
    except MemoryError:
        raise
    except Exception:
        pass

    from kokoro_onnx import Kokoro

    kokoro = Kokoro(str(KOKORO_MODEL_PATH), str(KOKORO_VOICES_PATH))
    try:
        samples, sr = kokoro.create(clean_text, voice=voice, speed=float(speed), lang=lang)
        audio = np.asarray(samples, dtype=np.float32)
        sf.write(str(out_p), audio, int(sr))
        dur = round(float(len(audio)) / max(1, int(sr)), 3)
        return {
            "provider": "kokoro_onnx_int8",
            "wav_path": str(out_p),
            "sample_rate": int(sr),
            "duration_s": dur,
            "voice": voice,
        }
    finally:
        del kokoro
        gc.collect()
