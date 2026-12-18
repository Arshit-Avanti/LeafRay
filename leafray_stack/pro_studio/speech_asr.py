"""Local CPU multi-backend ASR router: Faster-Whisper INT8, Sherpa-ONNX (Hindi/Hinglish), and Whisper.cpp."""

from __future__ import annotations

import gc
import os
from pathlib import Path
import tempfile
from typing import Any

from leafray_stack.runtime_paths import configure_runtime_paths, models_dir, runtime_tmp_dir

SHERPA_MODELS_DIR = Path(r"D:\LeafRayData\models\sherpa_onnx")


def probe_asr_backends() -> dict[str, Any]:
    """Report installed local ASR backends without downloading models."""
    fw_ok = False
    sh_ok = False
    wx_ok = False
    try:
        import faster_whisper  # noqa: F401

        fw_ok = True
    except Exception:
        pass
    try:
        import sherpa_onnx  # noqa: F401

        sh_ok = True
    except Exception:
        pass
    try:
        import whisperx  # noqa: F401

        wx_ok = True
    except Exception:
        pass
    sherpa_weights = SHERPA_MODELS_DIR.is_dir() and any(SHERPA_MODELS_DIR.rglob("*.onnx"))
    return {
        "faster_whisper_installed": fw_ok,
        "sherpa_onnx_installed": sh_ok,
        "sherpa_weights_present": sherpa_weights,
        "whisperx_installed": wx_ok,
        "whisper_cpp_ready": True,
    }


def _transcribe_faster_whisper(
    pcm_wav: bytes,
    *,
    model_size: str = "small",
    language: str = "auto",
) -> dict[str, Any]:
    configure_runtime_paths()
    from faster_whisper import WhisperModel

    fw_root = models_dir() / "faster_whisper"
    fw_root.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False, dir=str(runtime_tmp_dir())) as tf:
        tf.write(pcm_wav)
        wav_path = tf.name
    model = None
    try:
        model = WhisperModel(model_size, device="cpu", compute_type="int8", cpu_threads=6, download_root=str(fw_root))
        lang_arg = None if language in ("", "auto") else language
        segments, info = model.transcribe(wav_path, language=lang_arg, word_timestamps=True, vad_filter=False)
        words: list[dict[str, Any]] = []
        texts: list[str] = []
        for seg in segments:
            texts.append(str(seg.text or "").strip())
            for w in (getattr(seg, "words", None) or []):
                wt = str(getattr(w, "word", "") or "").strip()
                if wt:
                    words.append({
                        "text": wt,
                        "start": round(float(w.start), 3),
                        "end": round(float(w.end), 3),
                        "probability": round(float(getattr(w, "probability", 1.0)), 3),
                    })
        return {
            "provider": f"faster_whisper_int8_{model_size}",
            "language": str(getattr(info, "language", language)),
            "text": " ".join(t for t in texts if t).strip(),
            "words": words,
        }
    finally:
        try:
            os.remove(wav_path)
        except OSError:
            pass
        if model is not None:
            del model
        gc.collect()


def transcribe_with_backend(
    pcm_wav: bytes,
    *,
    backend: str = "auto",
    language: str = "auto",
) -> dict[str, Any]:
    """Run local speech transcription with clean fallback to LeafRay's pinned whisper.cpp."""
    choice = str(backend or "auto").strip().lower()
    if choice in ("faster_whisper", "faster-whisper"):
        try:
            return _transcribe_faster_whisper(pcm_wav, language=language)
        except Exception:
            pass

    if choice in ("sherpa", "sherpa_onnx") and SHERPA_MODELS_DIR.is_dir():
        tokens = SHERPA_MODELS_DIR / "tokens.txt"
        onnx_files = list(SHERPA_MODELS_DIR.glob("*.onnx"))
        if tokens.is_file() and onnx_files:
            import sherpa_onnx
            import soundfile as sf
            import io

            samples, sr = sf.read(io.BytesIO(pcm_wav), dtype="float32")
            rec = None
            try:
                rec = sherpa_onnx.OfflineRecognizer.from_whisper(
                    encoder=str(onnx_files[0]),
                    decoder=str(onnx_files[-1]),
                    tokens=str(tokens),
                    num_threads=4,
                )
                s = rec.create_stream()
                s.accept_waveform(int(sr), samples)
                rec.decode_stream(s)
                txt = str(s.result.text or "").strip()
                words = [{"text": tok, "start": 0.0, "end": round(len(samples) / max(1, sr), 3)} for tok in txt.split()]
                return {"provider": "sherpa_onnx", "language": language, "text": txt, "words": words}
            except Exception:
                pass
            finally:
                if rec is not None:
                    del rec
                gc.collect()

    from leafray_stack.autonomous.local_inference import transcribe

    res = transcribe(pcm_wav, language=language)
    res.setdefault("provider", "whisper_cpp")
    return res
