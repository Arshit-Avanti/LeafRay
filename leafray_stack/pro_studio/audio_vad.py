"""Silero VAD v6 ONNX speech gating for silent B-roll skipping and speech timestamp extraction."""

from __future__ import annotations

import gc
import io
from threading import Lock
from typing import Any
import wave

import numpy as np

_VAD_LOCK = Lock()
_VAD_MODEL: Any = None
_VAD_LOAD_FAILED = False


def unload_vad_model() -> None:
    """Release cached Silero VAD ONNX session from RAM."""
    global _VAD_MODEL
    with _VAD_LOCK:
        _VAD_MODEL = None
    gc.collect()


def _get_vad_model() -> Any:
    global _VAD_MODEL, _VAD_LOAD_FAILED
    if _VAD_LOAD_FAILED:
        return None
    with _VAD_LOCK:
        if _VAD_MODEL is not None:
            return _VAD_MODEL
        try:
            from leafray_stack.runtime_paths import configure_runtime_paths

            configure_runtime_paths()
            from silero_vad import load_silero_vad

            _VAD_MODEL = load_silero_vad(onnx=True)
            return _VAD_MODEL
        except Exception:
            _VAD_LOAD_FAILED = True
            return None


def _spectral_speech_fallback(samples: np.ndarray) -> bool:
    if len(samples) < 8000:
        return False
    rms = float(np.sqrt(np.mean(samples ** 2)))
    if rms <= 0.010:
        return False
    chunk = samples[:min(len(samples), 16000 * 12)]
    win = np.hanning(len(chunk)).astype(np.float32)
    spec = np.abs(np.fft.rfft(chunk * win)) ** 2
    freqs = np.fft.rfftfreq(len(chunk), d=1.0 / 16000.0)
    total_e = float(np.sum(spec))
    if total_e <= 1e-9:
        return False
    speech_e = float(np.sum(spec[(freqs >= 280.0) & (freqs <= 3600.0)]))
    speech_ratio = speech_e / total_e
    if speech_ratio < 0.24:
        return False
    n_win = len(chunk) // 800
    if n_win >= 8 and rms < 0.035:
        frames = chunk[:n_win * 800].reshape(n_win, 800)
        f_rms = np.sqrt(np.mean(frames * frames, axis=1))
        mod = float(np.percentile(f_rms, 90)) / max(1e-5, float(np.percentile(f_rms, 15)))
        if mod < 1.65 and speech_ratio < 0.45:
            return False
    return True


def detect_speech_segments_vad(
    pcm_wav: bytes,
    *,
    threshold: float = 0.45,
    min_speech_ms: int = 250,
    min_silence_ms: int = 160,
    unload_after: bool = False,
) -> dict[str, Any]:
    """Detect speech intervals from a 16 kHz mono WAV buffer using Silero VAD ONNX."""
    if not pcm_wav:
        return {"has_speech": False, "provider": "none", "segments": [], "speech_ratio": 0.0}
    with wave.open(io.BytesIO(pcm_wav)) as wf:
        raw = wf.readframes(wf.getnframes())
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if len(samples) < 4000:
        return {"has_speech": False, "provider": "too_short", "segments": [], "speech_ratio": 0.0}
    if float(np.sqrt(np.mean(samples * samples))) <= 0.004:
        return {"has_speech": False, "provider": "energy_gate_silence", "segments": [], "speech_ratio": 0.0}

    model = _get_vad_model()
    if model is not None:
        try:
            from silero_vad import get_speech_timestamps

            raw_ts = get_speech_timestamps(
                samples,
                model,
                threshold=threshold,
                sampling_rate=16000,
                min_speech_duration_ms=min_speech_ms,
                min_silence_duration_ms=min_silence_ms,
                return_seconds=True,
            )
            segs = [
                {"start": round(float(item["start"]), 3), "end": round(float(item["end"]), 3)}
                for item in (raw_ts or [])
                if float(item.get("end", 0.0)) > float(item.get("start", 0.0))
            ]
            speech_dur = sum(s["end"] - s["start"] for s in segs)
            total_dur = len(samples) / 16000.0
            ratio = round(min(1.0, speech_dur / max(0.01, total_dur)), 4)
            return {
                "has_speech": len(segs) > 0 and speech_dur >= 0.30,
                "provider": "silero_vad_onnx",
                "segments": segs,
                "speech_ratio": ratio,
            }
        except Exception:
            pass
        finally:
            if unload_after:
                unload_vad_model()

    has_sp = _spectral_speech_fallback(samples)
    return {
        "has_speech": has_sp,
        "provider": "spectral_fallback",
        "segments": [{"start": 0.0, "end": round(len(samples) / 16000.0, 3)}] if has_sp else [],
        "speech_ratio": 0.5 if has_sp else 0.0,
    }
