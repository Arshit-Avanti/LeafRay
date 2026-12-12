"""Generate five bespoke, frame-timed stereo 48 kHz studio scores & foley beds for Benchmarks A-E."""

from __future__ import annotations

import json
import math
import wave
from pathlib import Path

import numpy as np

OUT_DIR = Path(r"D:\LeafRayData\ag02\renders\scores")


def _butter_lp(x: np.ndarray, cutoff_ratio: float) -> np.ndarray:
    # Fast deterministic exponential one-pole zero-phase-ish smoothing filter
    a = min(max(cutoff_ratio, 0.005), 0.99)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(x.shape[0]):
        acc = acc + a * (x[i] - acc)
        y[i] = acc
    return y


def _save_wav(path: Path, stereo: np.ndarray, sr: int = 48000) -> dict:
    peak = float(np.max(np.abs(stereo))) if stereo.size else 0.0
    if peak > 0.88:
        stereo = stereo * (0.88 / peak)
        peak = 0.88
    rms = float(np.sqrt(np.mean(stereo ** 2))) if stereo.size else 0.0
    pcm = np.clip(np.round(stereo * 32767.0), -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return {
        "file": str(path),
        "duration_s": round(stereo.shape[0] / sr, 3),
        "peak_dbfs": round(20.0 * math.log10(max(peak, 1e-6)), 2),
        "rms_dbfs": round(20.0 * math.log10(max(rms, 1e-6)), 2),
    }


def _place(buf: np.ndarray, t_sec: float, mono_or_stereo: np.ndarray, sr: int = 48000, gain: float = 1.0, pan: float = 0.0) -> None:
    idx = int(round(t_sec * sr))
    if idx < 0 or idx >= buf.shape[0]:
        return
    n = min(mono_or_stereo.shape[0], buf.shape[0] - idx)
    if mono_or_stereo.ndim == 1:
        gl = gain * math.sqrt(0.5 * (1.0 - pan))
        gr = gain * math.sqrt(0.5 * (1.0 + pan))
        buf[idx : idx + n, 0] += mono_or_stereo[:n] * gl
        buf[idx : idx + n, 1] += mono_or_stereo[:n] * gr
    else:
        buf[idx : idx + n] += mono_or_stereo[:n] * gain


def _pluck(freq: float, dur: float, sr: int = 48000, bright: float = 1.0) -> np.ndarray:
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    env = np.minimum(1.0, t / 0.004) * np.exp(-t * 4.5)
    body = (
        0.55 * np.sin(2 * np.pi * freq * t)
        + 0.25 * bright * np.sin(2 * np.pi * freq * 2.0 * t) * np.exp(-t * 7.0)
        + 0.12 * bright * np.sin(2 * np.pi * freq * 3.0 * t) * np.exp(-t * 11.0)
    )
    return body * env


def _score_a_luxury(sr: int = 48000) -> np.ndarray:
    dur = 8.0
    buf = np.zeros((int(sr * dur), 2), dtype=np.float64)
    t = np.linspace(0, dur, buf.shape[0], endpoint=False)
    # Velvet cello-like D-minor harmonic drone blooming around 2.4s hero reveal
    swell = np.exp(-((t - 4.2) ** 2) / 9.5) * 0.8 + 0.2 * np.minimum(1.0, t / 0.8)
    fade_out = np.clip((dur - t) / 1.1, 0.0, 1.0)
    drone_l = (0.42 * np.sin(2 * np.pi * 73.42 * t) + 0.22 * np.sin(2 * np.pi * 110.0 * t + 0.3) + 0.12 * np.sin(2 * np.pi * 174.61 * t)) * swell * fade_out * 0.45
    drone_r = (0.42 * np.sin(2 * np.pi * 73.42 * t + 0.2) + 0.22 * np.sin(2 * np.pi * 110.0 * t) + 0.12 * np.sin(2 * np.pi * 220.0 * t)) * swell * fade_out * 0.45
    buf[:, 0] += drone_l
    buf[:, 1] += drone_r

    # Glass crystal harmonic pings on silhouette graze & hero reveal
    for ts, f, p in [(0.45, 1174.66, -0.25), (2.40, 1760.0, 0.2), (3.85, 1396.91, -0.15), (5.45, 2217.46, 0.0)]:
        _place(buf, ts, _pluck(f, 1.8, sr, bright=0.6), sr, gain=0.28, pan=p)
    return buf


def _score_b_sports(sr: int = 48000) -> np.ndarray:
    dur = 7.5
    rng = np.random.default_rng(132)
    buf = np.zeros((int(sr * dur), 2), dtype=np.float64)
    beat = 60.0 / 132.0  # 0.4545 s

    def kick():
        tk = np.linspace(0, 0.28, int(sr * 0.28), endpoint=False)
        f = 135.0 * np.exp(-tk * 26.0) + 46.0
        ph = 2 * np.pi * np.cumsum(f) / sr
        return np.tanh(np.sin(ph) * 1.8) * np.exp(-tk * 9.5) * np.minimum(1.0, tk / 0.002)

    def snare():
        ts = np.linspace(0, 0.16, int(sr * 0.16), endpoint=False)
        nz = rng.normal(0, 1, ts.size)
        return (nz * 0.65 + np.sin(2 * np.pi * 195 * ts) * 0.35) * np.exp(-ts * 22.0)

    def hat():
        th = np.linspace(0, 0.05, int(sr * 0.05), endpoint=False)
        nz = np.diff(rng.normal(0, 1, th.size + 1))
        return nz * np.exp(-th * 65.0) * 0.35

    # Drive 132 BPM up to vacuum silence break at 4.8s..5.5s, then final slam!
    step = 0
    while True:
        tb = step * (beat * 0.5)
        if tb >= 7.1:
            break
        in_silence_break = 4.75 <= tb < 5.45
        if not in_silence_break:
            if step % 2 == 0:
                _place(buf, tb, kick(), sr, gain=0.72, pan=0.0)
            if step % 4 == 2:
                _place(buf, tb, snare(), sr, gain=0.45, pan=(0.15 if step % 8 == 2 else -0.15))
            _place(buf, tb, hat(), sr, gain=0.25, pan=0.25 if step % 2 else -0.25)
        step += 1

    # Breath pulse during silence vacuum + final slam at 5.5s
    _place(buf, 5.05, _pluck(65.0, 0.25, sr, bright=0.15), sr, gain=0.35)
    _place(buf, 5.50, kick(), sr, gain=0.95)
    _place(buf, 5.50, snare(), sr, gain=0.55)
    return buf


def _score_c_kinetic_type(sr: int = 48000) -> np.ndarray:
    dur = 8.0
    rng = np.random.default_rng(909)
    buf = np.zeros((int(sr * dur), 2), dtype=np.float64)
    # Tactile marimba/woodblock rhythmic plucks matching typography morphs
    notes = [
        (0.18, 293.66, -0.3), (0.62, 440.0, 0.25), (1.05, 587.33, 0.0),
        (2.20, 220.0, 0.0), (2.65, 329.63, -0.35), (3.10, 493.88, 0.35), (3.55, 659.25, 0.0),
        (4.60, 196.0, 0.0), (5.05, 392.0, -0.2), (5.50, 587.33, 0.2),
        (6.40, 440.0, 0.0), (6.75, 554.37, 0.15), (7.10, 659.25, -0.15),
    ]
    for ts, f, pan in notes:
        _place(buf, ts, _pluck(f, 0.75, sr, bright=0.95), sr, gain=0.55, pan=pan)

    # Paper swipe brush at 2.1s and 4.5s
    for sw in (2.15, 4.55, 6.25):
        ts = np.linspace(0, 0.32, int(sr * 0.32), endpoint=False)
        brush = _butter_lp(rng.normal(0, 1, ts.size), 0.18) * np.sin(np.pi * ts / 0.32) ** 1.5
        _place(buf, sw, brush, sr, gain=0.22, pan=0.2)
    return buf


def _score_d_restaurant(sr: int = 48000) -> np.ndarray:
    dur = 8.0
    rng = np.random.default_rng(4242)
    buf = np.zeros((int(sr * dur), 2), dtype=np.float64)
    t = np.linspace(0, dur, buf.shape[0], endpoint=False)
    # Gentle warm micro-simmer/steam floor + cozy acoustic chord arpeggio
    steam = _butter_lp(rng.normal(0, 1, buf.shape[0]), 0.14) * np.exp(-((t - 2.2) ** 2) / 4.5) * 0.16
    buf[:, 0] += steam
    buf[:, 1] += steam * 0.9

    chords = [
        (0.3, 261.63, -0.2), (0.85, 329.63, 0.2), (1.4, 392.0, -0.15), (1.95, 493.88, 0.15),
        (2.75, 220.0, 0.0), (3.3, 329.63, -0.25), (3.85, 440.0, 0.25), (4.4, 523.25, 0.0),
        (5.35, 349.23, -0.2), (5.85, 440.0, 0.2), (6.35, 523.25, 0.0),
    ]
    for ts, f, pan in chords:
        _place(buf, ts, _pluck(f, 1.5, sr, bright=0.55), sr, gain=0.40, pan=pan)
    return buf


def _score_e_documentary(sr: int = 48000) -> np.ndarray:
    dur = 8.5
    rng = np.random.default_rng(777)
    buf = np.zeros((int(sr * dur), 2), dtype=np.float64)
    t = np.linspace(0, dur, buf.shape[0], endpoint=False)
    # Distant monsoon atmospheric air + low felt-piano chords + subtle reticle ticks
    wind = _butter_lp(rng.normal(0, 1, buf.shape[0]), 0.025) * (0.28 + 0.12 * np.sin(2 * np.pi * 0.22 * t)) * np.clip((dur - t) / 1.0, 0.0, 1.0)
    buf[:, 0] += wind * 0.6
    buf[:, 1] += wind * 0.55

    for ts, f, pan in [(0.4, 130.81, -0.2), (1.9, 196.0, 0.2), (3.3, 233.08, -0.15), (4.8, 174.61, 0.15), (6.1, 130.81, 0.0), (6.5, 261.63, 0.0)]:
        _place(buf, ts, _pluck(f, 2.4, sr, bright=0.32), sr, gain=0.45, pan=pan)

    # Subtle cartographic reticle clicks at 3.3s, 3.8s, 4.3s
    for tk in (3.30, 3.80, 4.30, 6.00):
        c = _pluck(2400.0, 0.035, sr, bright=0.2) * np.exp(-np.linspace(0, 0.035, int(sr * 0.035)) * 120)
        _place(buf, tk, c, sr, gain=0.14, pan=0.1)
    return buf


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    specs = [
        ("score_a_luxury.wav", _score_a_luxury),
        ("score_b_sports.wav", _score_b_sports),
        ("score_c_kinetic_type.wav", _score_c_kinetic_type),
        ("score_d_restaurant.wav", _score_d_restaurant),
        ("score_e_documentary.wav", _score_e_documentary),
    ]
    for fname, fn in specs:
        arr = fn()
        results.append(_save_wav(OUT_DIR / fname, arr))
    (OUT_DIR / "scores_manifest.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"SCORES_READY count={len(results)}")


if __name__ == "__main__":
    main()
