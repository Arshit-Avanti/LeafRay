"""Area F: Audio mastering (EBU R128 pyloudnorm/loudnorm, librosa beat/onset, RubberBand, ducking)."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import wave

import librosa
import numpy as np
import pyloudnorm as pyln


def read_wav_float32(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    if sw != 2:
        raise ValueError(f"Expected 16-bit PCM WAV, got sampwidth={sw}")
    data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        data = data.reshape(-1, ch)
    return data, sr


def measure_ebu_r128_lufs(audio: np.ndarray, sample_rate: int = 48000) -> dict[str, float]:
    """Measure integrated ITU-R BS.1770-4 / EBU R128 loudness & peak dBFS using pyloudnorm."""
    meter = pyln.Meter(sample_rate)
    lufs = float(meter.integrated_loudness(audio))
    peak = float(np.max(np.abs(audio))) + 1e-12
    peak_dbfs = 20.0 * np.log10(peak)
    return {"integrated_lufs": round(lufs, 3), "sample_peak_dbfs": round(float(peak_dbfs), 3)}


def normalize_lufs_in_memory(audio: np.ndarray, sample_rate: int = 48000, *, target_lufs: float = -14.0) -> np.ndarray:
    """Normalize stereo audio to exact target_lufs with peak ceiling guard at -1.0 dBFS."""
    meter = pyln.Meter(sample_rate)
    current = meter.integrated_loudness(audio)
    out = pyln.normalize.loudness(audio, current, target_lufs)
    ceiling = 10.0 ** (-1.0 / 20.0)
    peak = float(np.max(np.abs(out)))
    if peak > ceiling:
        out = out * (ceiling / peak)
    return out.astype(np.float32)


def analyze_beats_and_onsets(wav_path: Path) -> dict[str, Any]:
    """Extract beat timestamps (ms), BPM, and spectral flux onsets using librosa."""
    y, sr = librosa.load(str(wav_path), sr=48000, mono=True)
    tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr)
    beat_times_s = librosa.frames_to_time(beat_frames, sr=sr)
    onset_frames = librosa.onset.onset_detect(y=y, sr=sr)
    onset_times_s = librosa.frames_to_time(onset_frames, sr=sr)
    bpm = float(np.atleast_1d(tempo)[0])
    return {
        "estimated_bpm": round(bpm, 2),
        "beat_times_ms": [int(round(t * 1000.0)) for t in beat_times_s],
        "onset_times_ms": [int(round(t * 1000.0)) for t in onset_times_s],
    }


def build_dialogue_mastering_chain(*, target_lufs: float = -14.0, denoise_nf: float = -24.0) -> str:
    """FFmpeg audio filter chain combining high-pass, afftdn noise suppression, warm EQ, comp & EBU R128 loudnorm."""
    return (
        f"highpass=f=70,afftdn=nf={denoise_nf:.1f},"
        "equalizer=f=220:t=q:w=1.2:g=-1.5,equalizer=f=3200:t=q:w=1.1:g=1.8,"
        "acompressor=threshold=0.18:ratio=2.5:attack=12:release=110,"
        f"loudnorm=I={target_lufs:.1f}:TP=-1.0:LRA=7,aresample=48000:resampler=soxr"
    )


def build_music_ducking_graph(*, duck_db: float = -14.0) -> str:
    """FFmpeg sidechain ducking graph: dialogue [0:a] ducks music [1:a] cleanly and mixes stereo."""
    ratio = max(2.0, min(12.0, abs(duck_db) * 0.5))
    return (
        f"[0:a]asplit=2[voice_sc][voice_mix];"
        f"[1:a][voice_sc]sidechaincompress=threshold=0.04:ratio={ratio:.1f}:attack=25:release=380:makeup=1[music_ducked];"
        "[voice_mix][music_ducked]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.90:level=0:latency=1[aout]"
    )


def build_rubberband_stretch_filter(*, tempo: float = 1.0, pitch_semitones: float = 0.0) -> str:
    """Pitch-preserving time-stretch and pitch correction using FFmpeg librubberband."""
    t = max(0.5, min(2.0, tempo))
    pitch_scale = 2.0 ** (max(-6.0, min(6.0, pitch_semitones)) / 12.0)
    return f"rubberband=tempo={t:.4f}:pitch={pitch_scale:.5f}:formant=preserved"
