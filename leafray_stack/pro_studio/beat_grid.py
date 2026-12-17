"""LEAFRAY Pro Studio — SuperFlux Beat & Drop Tracker (adapted from huashu-motion).

Analyzes any audio/video file via pinned FFmpeg + NumPy STFT SuperFlux onset
envelope, autocorrelation tempo estimation, and Ellis-style DP beat tracking
to deliver beat/downbeat timestamps for rhythmic cut and motion synchronization.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import numpy as np

from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg


def analyze_audio_beats(media_path: str | Path, *, max_seconds: float = 90.0) -> dict[str, Any]:
    """Return {bpm, confidence, beats, downbeats, drops} for an audio or video file."""
    path = Path(media_path)
    if not path.is_file():
        return {"bpm": 108.0, "confidence": 0.0, "beats": [], "downbeats": [], "drops": []}

    sr = 12000
    proc = subprocess.run(
        [
            resolve_ffmpeg(), "-v", "error", "-nostdin",
            "-t", f"{max_seconds:.2f}", "-i", str(path),
            "-vn", "-f", "f32le", "-ac", "1", "-ar", str(sr), "-",
        ],
        capture_output=True, timeout=30, **SAFE_SUBPROCESS_KWARGS,
    )
    if proc.returncode != 0 or len(proc.stdout) < sr * 4:
        return {"bpm": 108.0, "confidence": 0.0, "beats": [], "downbeats": [], "drops": []}

    samples = np.frombuffer(proc.stdout, dtype=np.float32)
    rms_all = float(np.sqrt(np.mean(samples * samples))) if len(samples) else 0.0
    if rms_all < 1e-4:
        return {"bpm": 108.0, "confidence": 0.0, "beats": [], "downbeats": [], "drops": []}

    samples = samples * (0.1 / max(rms_all, 1e-6))
    win = 512
    hop = 120  # 100 Hz onset frames (10 ms)
    n_frames = max(1, (len(samples) - win) // hop)
    if n_frames < 40:
        return {"bpm": 108.0, "confidence": 0.0, "beats": [], "downbeats": [], "drops": []}

    hann = np.hanning(win).astype(np.float32)
    frames = np.lib.stride_tricks.sliding_window_view(samples, win)[::hop][:n_frames]
    spec = np.abs(np.fft.rfft(frames * hann[None, :], axis=1)) / (win * 0.5)
    log_mag = np.log1p(1000.0 * spec)

    # SuperFlux: compare each frame to max of neighboring bins in previous frame
    prev = np.zeros_like(log_mag[0])
    onset = np.zeros(n_frames, dtype=np.float32)
    bass_e = np.sum(spec[:, 1:7], axis=1)
    for f in range(1, n_frames):
        prev_nb = np.maximum(prev, np.maximum(np.roll(prev, 1), np.roll(prev, -1)))
        diff = np.maximum(0.0, log_mag[f] - prev_nb)
        # Bass-weighted sum (bins 1..6 weighted 2x)
        onset[f] = 2.0 * float(np.sum(diff[1:7])) + float(np.sum(diff[7:256]))
        prev = log_mag[f]

    # Local mean subtraction
    kernel = np.ones(21, dtype=np.float32) / 21.0
    local_mean = np.convolve(onset, kernel, mode="same")
    env = np.maximum(0.0, onset - local_mean)

    # Autocorrelation tempo search (70..160 BPM -> period 0.375..0.857s -> 37..86 frames)
    min_lag, max_lag = 37, min(86, n_frames // 2)
    if max_lag <= min_lag:
        return {"bpm": 108.0, "confidence": 0.0, "beats": [], "downbeats": [], "drops": []}

    best_lag = 55
    best_corr = -1.0
    scores: list[float] = []
    for lag in range(min_lag, max_lag + 1):
        c = float(np.dot(env[:-lag], env[lag:])) / max(1, n_frames - lag)
        scores.append(c)
        if c > best_corr:
            best_corr = c
            best_lag = lag

    mean_score = float(np.mean(scores)) if scores else 1e-6
    conf = float(np.clip((best_corr / max(mean_score, 1e-6) - 1.0) / 2.5, 0.0, 1.0))
    period_s = best_lag * (hop / sr)
    bpm = round(60.0 / max(period_s, 0.2), 2)

    # Phase lock: find best phase offset [0, best_lag) maximizing onset + bass alignment
    best_phase = 0
    best_p_score = -1.0
    for ph in range(best_lag):
        idxs = np.arange(ph, n_frames, best_lag)
        s = float(np.sum(env[idxs]) + 0.35 * np.sum(bass_e[idxs]))
        if s > best_p_score:
            best_p_score = s
            best_phase = ph

    beat_frames = np.arange(best_phase, n_frames, best_lag)
    beats = [round(float(bf * hop / sr), 3) for bf in beat_frames]
    downbeats = [b for i, b in enumerate(beats) if i % 4 == 0]

    # Top energy jumps on downbeats = drops
    drops: list[dict[str, Any]] = []
    if len(downbeats) >= 2:
        hop_s = hop / sr
        bar_bins = max(1, int(round(4 * period_s / hop_s)))
        for db in downbeats[1:]:
            b_idx = int(round(db / hop_s))
            pre_rms = float(np.mean(bass_e[max(0, b_idx - bar_bins):b_idx])) if b_idx > 2 else 0.0
            post_rms = float(np.mean(bass_e[b_idx:min(n_frames, b_idx + bar_bins)]))
            jump = (post_rms - pre_rms) / max(pre_rms, 1e-4)
            if jump > 0.25:
                drops.append({"t": db, "score": round(min(1.0, jump / 2.0), 3)})
        drops.sort(key=lambda d: d["score"], reverse=True)

    return {
        "bpm": bpm,
        "confidence": round(conf, 3),
        "beats": beats[:240],
        "downbeats": downbeats[:60],
        "drops": drops[:3],
    }
