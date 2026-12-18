"""LEAFRAY Pro Studio — Procedural & Real-Stem Sound Design, Mixing & Mastering Engine.

Supports:
- Rich BPM-locked harmonic musical beds (luxury_pulse, cinematic_percussion, warm_documentary, minimal_ambient)
- Verified real external audio beds / room tone (e.g. cafe-room-tone.wav, CC0 scores)
- Studio SFX synthesis (sub_impact, riser, whoosh, steam, liquid_pour, punch_snap, soft_chime, ui_tick)
- Dialogue HPF + presence EQ + soft-knee vocal leveling
- Envelope-following sidechain ducking under dialogue
- EBU R128 loudness & true-peak mastering via pinned FFmpeg
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import subprocess
from typing import Any, Optional

import numpy as np
import soundfile as sf
from scipy.signal import butter, filtfilt, resample_poly

from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg
from .creative_contracts import AudioEvent, CreativeChoices, MemeInsert

SR = 48000


def db_to_lin(db: float) -> float:
    return 10.0 ** (db / 20.0)


def lowpass(sig: np.ndarray, cutoff: float, order: int = 4) -> np.ndarray:
    nyq = SR * 0.5
    norm = np.clip(cutoff / nyq, 0.001, 0.99)
    b, a = butter(order, norm, btype="low")
    return filtfilt(b, a, sig, axis=0)


def highpass(sig: np.ndarray, cutoff: float, order: int = 3) -> np.ndarray:
    nyq = SR * 0.5
    norm = np.clip(cutoff / nyq, 0.001, 0.99)
    b, a = butter(order, norm, btype="high")
    return filtfilt(b, a, sig, axis=0)


def bandpass(sig: np.ndarray, low_hz: float, high_hz: float, order: int = 3) -> np.ndarray:
    nyq = SR * 0.5
    b, a = butter(order, [np.clip(low_hz / nyq, 0.001, 0.98), np.clip(high_hz / nyq, 0.002, 0.99)], btype="band")
    return filtfilt(b, a, sig, axis=0)


def soft_saturate(sig: np.ndarray, drive: float = 1.4) -> np.ndarray:
    return np.tanh(sig * drive) / np.tanh(drive)


def simple_reverb(stereo: np.ndarray, decay: float = 0.35, wet: float = 0.28) -> np.ndarray:
    out = stereo.copy()
    delays_ms = [(29.7, 31.3), (47.1, 53.9), (79.3, 83.7), (127.0, 139.0)]
    wet_sig = np.zeros_like(stereo)
    for idx, (dl, dr) in enumerate(delays_ms):
        sl = int(dl * SR / 1000.0)
        sr = int(dr * SR / 1000.0)
        g = decay * (0.72 ** idx)
        if sl < len(stereo):
            wet_sig[sl:, 0] += stereo[:-sl, 0] * g + stereo[:-sl, 1] * (g * 0.35)
        if sr < len(stereo):
            wet_sig[sr:, 1] += stereo[:-sr, 1] * g + stereo[:-sr, 0] * (g * 0.35)
    wet_sig = lowpass(wet_sig, 4200.0, order=2)
    return out * (1.0 - wet * 0.4) + wet_sig * wet


def _load_and_loop_stereo(path: str, duration_s: float, tmp_dir: str) -> Optional[np.ndarray]:
    if not path or not os.path.isfile(path):
        return None
    ffmpeg = resolve_ffmpeg()
    n = int(round(duration_s * SR))
    tmp_wav = os.path.join(tmp_dir, f"ext_{abs(hash(path)) % 100000}.wav")
    subprocess.run(
        [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-i", path, "-vn", "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", tmp_wav,
        ],
        check=True,
        **SAFE_SUBPROCESS_KWARGS,
    )
    try:
        data, _ = sf.read(tmp_wav, always_2d=True, dtype="float64")
    finally:
        if os.path.exists(tmp_wav):
            os.remove(tmp_wav)
    if len(data) == 0:
        return None
    if data.shape[1] == 1:
        data = np.repeat(data, 2, axis=1)
    elif data.shape[1] > 2:
        data = data[:, :2]
    if len(data) >= n:
        return data[:n].copy()
    xfade = min(int(0.20 * SR), len(data) // 4)
    if xfade < 32:
        reps = (n // len(data)) + 1
        return np.tile(data, (reps, 1))[:n].copy()
    step = len(data) - xfade
    out = np.zeros((n + len(data), 2), dtype=np.float64)
    fi = np.sqrt(np.linspace(0.0, 1.0, xfade))[:, None]
    fo = np.sqrt(np.linspace(1.0, 0.0, xfade))[:, None]
    pos = 0
    first = True
    while pos < n:
        chunk = data.copy()
        if not first:
            chunk[:xfade] *= fi
            out[pos:pos + xfade] *= fo
        out[pos:pos + len(chunk)] += chunk
        pos += step
        first = False
    return out[:n].copy()


def synth_music_bed(duration_s: float, style: str, bpm: float = 104.0, root_hz: float = 110.0) -> np.ndarray:
    style = {"cafe_lofi": "epiano_lofi", "high_energy_pulse": "luxury_pulse"}.get(style, style)
    n = int(duration_s * SR)
    t = np.arange(n, dtype=np.float64) / SR
    beat_s = 60.0 / max(bpm, 40.0)
    rng = np.random.default_rng(108)
    mix = np.zeros((n, 2), dtype=np.float64)
    if style == "none":
        return mix

    if style == "luxury_pulse":
        chords = [
            [1.0, 1.2, 1.5, 1.875, 2.25],
            [0.8909, 1.1225, 1.3348, 1.6818, 2.0],
            [0.7937, 1.0, 1.1892, 1.5, 1.875],
            [0.7491, 0.9439, 1.1225, 1.4142, 1.6818],
        ]
        bar_s = beat_s * 4.0
        pad = np.zeros((n, 2), dtype=np.float64)
        for i in range(int(np.ceil(duration_s / bar_s))):
            s0 = int(i * bar_s * SR)
            s1 = min(n, int((i + 1) * bar_s * SR))
            if s1 <= s0:
                continue
            seg_t = np.arange(s1 - s0) / SR
            env = np.minimum(seg_t / 0.35, 1.0) * np.minimum((seg_t[-1] - seg_t + 1e-4) / 0.45, 1.0)
            ratios = chords[i % len(chords)]
            for r_idx, ratio in enumerate(ratios):
                f = root_hz * ratio
                l_wave = np.sin(2 * np.pi * (f * 0.9985) * seg_t) + 0.25 * np.sin(4 * np.pi * (f * 0.9985) * seg_t)
                r_wave = np.sin(2 * np.pi * (f * 1.0015) * seg_t) + 0.25 * np.sin(4 * np.pi * (f * 1.0015) * seg_t)
                amp = 0.085 / (1.0 + 0.22 * r_idx)
                pad[s0:s1, 0] += l_wave * env * amp
                pad[s0:s1, 1] += r_wave * env * amp
            sub_f = root_hz * 0.5 * ratios[0]
            sub = np.sin(2 * np.pi * sub_f * seg_t) * env * 0.22
            pad[s0:s1, 0] += sub
            pad[s0:s1, 1] += sub
        mix += lowpass(pad, 1800.0, order=2)

        num_beats = int(duration_s / beat_s)
        for b in range(num_beats):
            bt = b * beat_s
            s0 = int(bt * SR)
            if b % 2 == 0 and s0 + int(0.22 * SR) < n:
                kt = np.arange(int(0.22 * SR)) / SR
                k_freq = 44.0 + 75.0 * np.exp(-kt * 32.0)
                k_sig = np.sin(2 * np.pi * np.cumsum(k_freq) / SR) * np.exp(-kt * 14.0) * 0.26
                mix[s0:s0 + len(kt), 0] += k_sig
                mix[s0:s0 + len(kt), 1] += k_sig
            s_off = int((bt + beat_s * 0.5) * SR)
            if s_off + int(0.05 * SR) < n:
                ht = np.arange(int(0.05 * SR)) / SR
                noise = rng.normal(0, 1, len(ht)) * np.exp(-ht * 85.0) * 0.055
                noise = highpass(noise, 4500.0, order=2)
                pan = 0.35 if (b % 2 == 0) else 0.65
                mix[s_off:s_off + len(ht), 0] += noise * (1.0 - pan)
                mix[s_off:s_off + len(ht), 1] += noise * pan

    elif style == "cinematic_percussion":
        drone_l = (
            0.22 * np.sin(2 * np.pi * (root_hz * 0.5) * t) +
            0.14 * np.sin(2 * np.pi * (root_hz * 0.998) * t + 0.4 * np.sin(2 * np.pi * 0.35 * t)) +
            0.09 * np.sin(2 * np.pi * (root_hz * 1.498) * t)
        )
        drone_r = (
            0.22 * np.sin(2 * np.pi * (root_hz * 0.5) * t) +
            0.14 * np.sin(2 * np.pi * (root_hz * 1.002) * t + 0.4 * np.sin(2 * np.pi * 0.37 * t)) +
            0.09 * np.sin(2 * np.pi * (root_hz * 1.502) * t)
        )
        swell = 0.55 + 0.45 * np.sin(np.pi * np.clip(t / max(duration_s, 1.0), 0.0, 1.0))
        mix[:, 0] += lowpass(drone_l, 950.0, order=2) * swell
        mix[:, 1] += lowpass(drone_r, 950.0, order=2) * swell

        step_s = beat_s * 0.5
        for step in range(int(duration_s / step_s)):
            s0 = int(step * step_s * SR)
            dur_k = int(0.28 * SR)
            if s0 + dur_k >= n:
                break
            kt = np.arange(dur_k) / SR
            accent = 1.0 if (step % 4 == 0) else (0.65 if step % 2 == 0 else 0.35)
            f0 = 52.0 if (step % 4 == 0) else 78.0
            k_freq = f0 + 95.0 * np.exp(-kt * 26.0)
            body = np.sin(2 * np.pi * np.cumsum(k_freq) / SR) * np.exp(-kt * 11.0)
            click = rng.normal(0, 1, dur_k) * np.exp(-kt * 110.0) * 0.12
            sig = (body * 0.32 + click) * accent
            pan = 0.5 + 0.15 * np.sin(step * 1.3)
            mix[s0:s0 + dur_k, 0] += sig * (1.0 - pan * 0.3)
            mix[s0:s0 + dur_k, 1] += sig * (0.7 + pan * 0.3)

    elif style == "epiano_lofi":
        # Adapted from elvarofficial/teardown score_kit: warm FM e-piano chords + sub bass
        chords = [
            [1.0, 1.25, 1.5, 1.875],
            [0.8909, 1.1225, 1.3348, 1.6818],
            [0.7937, 1.0, 1.1892, 1.5],
            [0.8409, 1.0595, 1.2599, 1.5],
        ]
        bar_s = beat_s * 4.0
        for i in range(int(np.ceil(duration_s / bar_s))):
            s0 = int(i * bar_s * SR)
            s1 = min(n, int((i + 1) * bar_s * SR))
            if s1 <= s0:
                continue
            seg_t = np.arange(s1 - s0) / SR
            for idx_n, ratio in enumerate(chords[i % len(chords)]):
                f = root_hz * 1.5 * ratio
                attack = np.minimum(seg_t / 0.008, 1.0)
                fm = 0.9 * np.exp(-seg_t * 14.0) * np.sin(2 * np.pi * f * 2.0 * seg_t)
                tone = (np.sin(2 * np.pi * f * seg_t + fm) + 0.18 * np.sin(2 * np.pi * f * 3.0 * seg_t)) * attack * np.exp(-seg_t * 1.45)
                delay = int(0.012 * idx_n * SR)
                if delay < len(tone):
                    mix[s0 + delay:s1, 0] += tone[:len(tone) - delay] * 0.075
                    mix[s0 + delay:s1, 1] += tone[:len(tone) - delay] * (0.075 * (0.94 if idx_n % 2 else 1.04))
            sub = np.sin(2 * np.pi * (root_hz * 0.5 * chords[i % len(chords)][0]) * seg_t) * np.exp(-seg_t * 1.1) * 0.19
            mix[s0:s1, 0] += sub
            mix[s0:s1, 1] += sub
        mix = lowpass(mix, 3600.0, order=2)

    else:
        chords = [
            [1.0, 1.25, 1.5, 1.875],
            [0.8909, 1.1225, 1.3348, 1.6818],
            [0.7491, 1.0, 1.25, 1.5],
            [0.8409, 1.0595, 1.2599, 1.5],
        ]
        bar_s = beat_s * 4.0
        for i in range(int(np.ceil(duration_s / bar_s))):
            s0 = int(i * bar_s * SR)
            s1 = min(n, int((i + 1) * bar_s * SR))
            if s1 <= s0:
                continue
            seg_t = np.arange(s1 - s0) / SR
            env = np.minimum(seg_t / 0.5, 1.0) * np.minimum((seg_t[-1] - seg_t + 1e-4) / 0.6, 1.0)
            for idx, ratio in enumerate(chords[i % len(chords)]):
                f = root_hz * ratio
                note_env = np.exp(-seg_t * 0.85) * 0.6 + 0.4
                l_w = np.sin(2 * np.pi * f * 0.999 * seg_t) * note_env * env * 0.08
                r_w = np.sin(2 * np.pi * f * 1.001 * seg_t) * note_env * env * 0.08
                mix[s0:s1, 0] += l_w
                mix[s0:s1, 1] += r_w
        mix = lowpass(mix, 1450.0, order=2)

    fade_in = min(int(0.6 * SR), n // 4)
    fade_out = min(int(1.2 * SR), n // 3)
    if fade_in > 1:
        mix[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
    if fade_out > 1:
        mix[-fade_out:] *= np.linspace(1, 0, fade_out)[:, None]
    return simple_reverb(soft_saturate(mix, 1.25), decay=0.32, wet=0.25)


def synth_sfx(sfx_type: str, duration_s: float = 0.8, *, velocity: float = 1.0) -> np.ndarray:
    n = max(int(duration_s * SR), int(0.1 * SR))
    t = np.arange(n, dtype=np.float64) / SR
    vel = float(np.clip(velocity, 0.5, 2.0))
    rng = np.random.default_rng(abs(hash(sfx_type)) % 100000)

    if sfx_type == "sub_impact":
        freq = 36.0 + 110.0 * np.exp(-t * 18.0)
        sub = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 3.8)
        punch = lowpass(rng.normal(0, 1, n) * np.exp(-t * 28.0), 600.0) * 0.45
        sig = soft_saturate(sub * 0.85 + punch, 1.8)
        return np.column_stack([sig, sig])

    elif sfx_type == "riser":
        prog = t / max(duration_s, 0.1)
        freq = (85.0 * vel) * (2.0 ** (prog * 2.6))
        tone = np.sin(2 * np.pi * np.cumsum(freq) / SR) * (prog ** 1.8) * 0.35
        noise = rng.normal(0, 1, n) * (prog ** 2.2) * 0.45
        n_lo = lowpass(noise, 700.0) * (1.0 - prog)
        n_hi = bandpass(noise, 900.0, min(8500.0, 4800.0 * vel)) * prog
        sig = (tone + n_lo + n_hi) * np.minimum((duration_s - t) / 0.03, 1.0)
        return simple_reverb(np.column_stack([sig, sig * 0.96]), decay=0.35, wet=0.3)

    elif sfx_type == "whoosh":
        env = np.sin(np.pi * (t / max(duration_s, 0.1))) ** (1.35 + 0.35 * vel)
        noise = rng.normal(0, 1, n)
        body = bandpass(noise, 220.0, min(4200.0, 2200.0 * vel)) * env * 0.65
        air = bandpass(noise, 1800.0, min(8500.0, 5400.0 * vel)) * (env ** 2) * 0.25
        pan = np.linspace(0.25, 0.75, n)
        sig = body + air
        return np.column_stack([sig * (1.0 - pan), sig * pan])

    elif sfx_type in ("steam", "espresso_steam"):
        env = np.minimum(t / 0.15, 1.0) * np.minimum((duration_s - t) / 0.35, 1.0)
        noise = rng.normal(0, 1, n)
        hiss = bandpass(noise, 2400.0, 9500.0) * env * 0.28
        rumble = lowpass(noise, 280.0) * env * 0.22
        return np.column_stack([hiss + rumble, hiss * 0.95 + rumble])

    elif sfx_type in ("liquid_pour", "espresso_pour"):
        env = np.minimum(t / 0.25, 1.0) * np.minimum((duration_s - t) / 0.4, 1.0)
        noise = rng.normal(0, 1, n)
        liquid = bandpass(noise, 450.0, 2200.0) * (0.7 + 0.3 * np.sin(2 * np.pi * 6.5 * t)) * env * 0.24
        warmth = lowpass(noise, 320.0) * env * 0.18
        return np.column_stack([liquid + warmth, liquid * 0.92 + warmth])

    elif sfx_type == "punch_snap":
        env = np.exp(-t * 32.0)
        thud = np.sin(2 * np.pi * (65.0 + 130.0 * np.exp(-t * 45.0)) * t) * np.exp(-t * 16.0) * 0.75
        snap = bandpass(rng.normal(0, 1, n), 1200.0, 5800.0) * env * 0.55
        sig = soft_saturate(thud + snap, 1.7)
        return np.column_stack([sig, sig])

    elif sfx_type == "soft_chime":
        env = np.exp(-t * 2.8) * np.minimum(t / 0.015, 1.0)
        sig = (
            0.5 * np.sin(2 * np.pi * 528.0 * t) +
            0.28 * np.sin(2 * np.pi * 792.0 * t) +
            0.15 * np.sin(2 * np.pi * 1056.0 * t)
        ) * env * 0.35
        return simple_reverb(np.column_stack([sig, sig]), decay=0.45, wet=0.4)

    elif sfx_type == "ui_tick":
        env = np.exp(-t * 95.0)
        sig = np.sin(2 * np.pi * 1850.0 * t) * env * 0.35
        return np.column_stack([sig, sig])

    elif sfx_type == "thud":
        sig = np.sin(2 * np.pi * 92.0 * t) * np.exp(-t / 0.12) * np.minimum(1.0, t / 0.002) * 0.72
        return np.column_stack([sig, sig])

    elif sfx_type == "motor":
        mod = 1.0 + 0.15 * np.sin(2 * np.pi * 17.0 * t)
        harm = sum(np.sin(2 * np.pi * 220.0 * h * t) / h for h in (1, 2, 3, 4))
        grit = bandpass(rng.normal(0, 1, n), 700.0, 2200.0)
        env = np.minimum(t / 0.06, 1.0) * np.minimum((duration_s - t) / 0.1, 1.0)
        sig = mod * (0.30 * harm + 0.35 * grit) * env
        return np.column_stack([sig, sig * 0.96])

    elif sfx_type == "airy":
        env = np.sin(np.pi * np.clip(t / max(duration_s, 0.05), 0.0, 1.0))
        sig = bandpass(rng.normal(0, 1, n), 350.0, 2800.0) * env * 0.55
        return np.column_stack([sig, sig * 0.94])

    elif sfx_type == "bang":
        freq = 48.0 + 90.0 * np.exp(-t / 0.03)
        body = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t / 0.12)
        crack = bandpass(rng.normal(0, 1, n), 500.0, 3200.0) * np.exp(-t / 0.05) * 0.85
        sig = soft_saturate(body * 0.85 + crack, 1.6)
        return np.column_stack([sig, sig])

    elif sfx_type in ("puff", "hiss"):
        fc = 900.0 if sfx_type == "puff" else 4800.0
        noise = bandpass(rng.normal(0, 1, n), fc * 0.45, min(11000.0, fc * 1.9))
        env = np.minimum(t / 0.08, 1.0) * np.exp(-t * (8.0 if sfx_type == "puff" else 2.4))
        sig = noise * env * 0.45
        return np.column_stack([sig, sig * 0.95])

    elif sfx_type == "rumble":
        sig = (np.sin(2 * np.pi * 58.0 * t) + 0.4 * np.sin(2 * np.pi * 116.0 * t)) * np.minimum(t / 0.2, 1.0) * np.minimum((duration_s - t) / 0.25, 1.0) * 0.42
        return np.column_stack([sig, sig])

    elif sfx_type == "beep":
        env = np.minimum(t / 0.004, 1.0) * np.minimum((duration_s - t) / 0.004, 1.0)
        sig = np.sin(2 * np.pi * 880.0 * t) * env * 0.35
        return np.column_stack([sig, sig])

    elif sfx_type == "rattle":
        sig = np.zeros(n, dtype=np.float64)
        step = max(1, int(0.055 * SR))
        for k0 in range(0, n - int(0.02 * SR), step):
            lt = np.arange(int(0.02 * SR)) / SR
            tick = np.sin(2 * np.pi * (2800.0 + (k0 % 700)) * lt) * np.exp(-lt / 0.004) * 0.25
            sig[k0:k0 + len(tick)] += tick
        return np.column_stack([sig, sig * 0.92])

    else:
        from .sfx_library import SYNTH_SFX_SPECS, synthesize_studio_sfx

        if sfx_type in SYNTH_SFX_SPECS:
            return synthesize_studio_sfx(sfx_type, duration_s, velocity=velocity)
        noise = rng.normal(0, 1, n)
        tone = lowpass(noise, 320.0) * 0.04
        return np.column_stack([tone, tone])


def _moving_avg_same(arr: np.ndarray, win: int) -> np.ndarray:
    """Exact O(N) equivalent of np.convolve(arr, np.ones(win) / win, mode='same')."""
    n = len(arr)
    if win <= 1 or n == 0:
        return arr.astype(np.float64, copy=True)
    left = win // 2
    right = win - 1 - left
    padded = np.zeros(n + left + right + 1, dtype=np.float64)
    padded[left + 1:left + 1 + n] = arr
    cs = np.cumsum(padded, dtype=np.float64)
    return (cs[win:win + n] - cs[:n]) / float(win)


def apply_sidechain_ducking(music: np.ndarray, dialogue: np.ndarray, duck_db: float = -10.5) -> np.ndarray:
    if dialogue is None or len(dialogue) == 0:
        return music
    n = min(len(music), len(dialogue))
    mono_dlg = np.mean(np.abs(dialogue[:n]), axis=1)
    win = max(1, int(0.18 * SR))
    env = _moving_avg_same(mono_dlg, win)
    speech_active = np.clip((env - 0.012) / 0.035, 0.0, 1.0)
    rel_win = max(1, int(0.28 * SR))
    speech_active = _moving_avg_same(speech_active, rel_win)
    duck_lin = db_to_lin(duck_db)
    gain_curve = 1.0 - speech_active * (1.0 - duck_lin)
    out = music.copy()
    out[:n] *= gain_curve[:, None]
    return out


DEEPFILTER_EXE = Path(r"D:\LeafRayData\tools\deepfilternet\deep-filter.exe")


def denoise_speech_wav(in_wav_path: str | Path, out_wav_path: str | Path) -> str:
    """Clean 48 kHz speech audio via Rikorose/DeepFilterNet prebuilt CLI (FFmpeg afftdn fallback)."""
    in_p = Path(in_wav_path)
    out_p = Path(out_wav_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    if DEEPFILTER_EXE.is_file():
        tmp_dir = out_p.parent / f"dfn_{out_p.stem}"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        try:
            proc = subprocess.run(
                [str(DEEPFILTER_EXE), "--output-dir", str(tmp_dir), str(in_p)],
                capture_output=True, text=True, timeout=120, **SAFE_SUBPROCESS_KWARGS,
            )
            produced = list(tmp_dir.glob("*.wav"))
            if proc.returncode == 0 and produced:
                import shutil

                shutil.move(str(produced[0]), str(out_p))
                return "deepfilternet_cli"
        except Exception:
            pass
    subprocess.run(
        [
            resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(in_p), "-af", "highpass=f=85,afftdn=nf=-25",
            "-ar", str(SR), "-ac", "2", str(out_p),
        ],
        check=True, **SAFE_SUBPROCESS_KWARGS,
    )
    return "ffmpeg_afftdn_fallback"


def separate_vocal_stem(in_audio_path: str | Path, out_dir: str | Path, *, min_avail_mb: int = 1536) -> dict[str, Any]:
    """Optional Demucs 2-stem vocal/accompaniment separation guarded by 16 GiB RAM check."""
    src_p = Path(in_audio_path)
    dst_dir = Path(out_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)
    try:
        from leafray_worker.resources import available_memory_bytes

        if available_memory_bytes() < int(min_avail_mb) * (1024 * 1024):
            return {"separated": False, "provider": "ram_guard_skipped", "vocals_wav": "", "no_vocals_wav": ""}
    except Exception:
        pass
    try:
        import gc
        from leafray_stack.runtime_paths import browser_subprocess_env, configure_runtime_paths

        configure_runtime_paths()
        import torch
        from demucs import separate as _demucs_sep  # noqa: F401

        from leafray_stack.engines.python import studio_python_command

        proc = subprocess.run(
            studio_python_command(
                "demucs.separate", "-n", "htdemucs", "--two-stems", "vocals",
                "-d", "cpu", "-o", str(dst_dir), str(src_p),
            ),
            env=browser_subprocess_env(),
            capture_output=True, text=True, timeout=300, **SAFE_SUBPROCESS_KWARGS,
        )
        gc.collect()
        if proc.returncode == 0:
            v_matches = list(dst_dir.rglob("vocals.wav"))
            nv_matches = list(dst_dir.rglob("no_vocals.wav"))
            if v_matches:
                return {
                    "separated": True,
                    "provider": "demucs_htdemucs",
                    "vocals_wav": str(v_matches[0]),
                    "no_vocals_wav": str(nv_matches[0]) if nv_matches else "",
                }
    except Exception:
        pass
    return {"separated": False, "provider": "demucs_unavailable", "vocals_wav": "", "no_vocals_wav": ""}


INTENSITY_GAIN_DB: dict[str, float] = {
    "low": -18.0,
    "medium": -15.0,
    "high": -12.0,
}

TITLE_LAYER_TYPES = frozenset({
    "kinetic_title", "glass_card", "emphasis_card", "chapter_badge", "lower_third",
})


def _resolve_choices(audio_cfg: dict[str, Any]) -> CreativeChoices:
    raw = audio_cfg.get("creative_choices")
    if isinstance(raw, CreativeChoices):
        return raw
    if isinstance(raw, dict) and raw:
        from .meme_engine import coerce_creative_choices

        return coerce_creative_choices(raw)
    env_raw = os.environ.get("LEAFRAY_CREATIVE_CHOICES_JSON", "").strip()
    if env_raw:
        try:
            from .meme_engine import coerce_creative_choices

            return coerce_creative_choices(json.loads(env_raw))
        except Exception:
            pass
    return CreativeChoices()


def build_audio_events(
    choices: CreativeChoices | dict[str, Any] | None,
    *,
    duration_s: float,
    shots: list[dict[str, Any]] | None = None,
    layers: list[dict[str, Any]] | None = None,
    meme_inserts: list[MemeInsert | dict[str, Any]] | None = None,
    assets_root: Path | str | None = None,
) -> list[AudioEvent]:
    """Automatically populate AudioEvent[] for transitions, titles, memes, and end card."""
    from .meme_engine import coerce_creative_choices
    from .sfx_library import select_sfx_for_pack

    c = coerce_creative_choices(choices)
    if c.sfx_pack == "off":
        return []

    base_db = INTENSITY_GAIN_DB.get(c.sfx_intensity, -15.0)
    events: list[AudioEvent] = []
    seen_times: list[float] = []

    def _add(t_s: float, dur_s: float, cat: str, role: str, gain_offset: float, duck: bool, reason: str, explicit_id: str | None = None) -> None:
        if t_s < 0.0 or t_s >= max(0.2, duration_s - 0.1):
            return
        entry = None if explicit_id else select_sfx_for_pack(c.sfx_pack, role, assets_root=assets_root)
        aid = explicit_id or (entry["asset_id"] if entry else "")
        if not aid:
            return
        d = max(0.15, min(2.5, float((entry or {}).get("duration_s") or dur_s)))
        events.append(
            AudioEvent(
                event_id=f"ae_{len(events):03d}",
                time_sec=round(float(t_s), 4),
                duration_sec=round(d, 4),
                category=cat,
                asset_id=aid,
                gain_db=round(float(base_db + gain_offset), 2),
                duck_dialogue=duck,
                trigger_reason=reason,
            )
        )
        seen_times.append(float(t_s))

    # 1. Cut transitions -> matched whoosh/riser
    for idx, sh in enumerate(shots or []):
        if idx == 0:
            continue
        t_cut = float(sh.get("timeline_start_s", 0.0))
        if any(abs(t_cut - st) < 0.35 for st in seen_times):
            continue
        tr = sh.get("transition_in") or {}
        tr_type = str(tr.get("type") if isinstance(tr, dict) else tr or "cut")
        if tr_type in ("whip_pan_blur", "beat_flash_zoom"):
            _add(max(0.0, t_cut - 0.14), 0.45, "transition", "whip", 0.5, True, f"cut_{tr_type}")
        elif tr_type in ("fade_from_black", "film_halation_glow", "directional_luma_wipe", "cross_dissolve"):
            _add(max(0.0, t_cut - 0.55), 1.15, "riser", "riser", -0.5, True, f"transition_{tr_type}")
        else:
            _add(max(0.0, t_cut - 0.18), 0.50, "transition", "cut_whoosh", -1.0, True, "scene_cut")

    # 2. Title / badge entrances -> subtle click / pop
    end_card_start: float | None = None
    for lyr in (layers or []):
        ltype = str(lyr.get("type") or "")
        t_start = float(lyr.get("start_s", 0.0))
        if ltype == "end_card":
            end_card_start = t_start
            continue
        if ltype in TITLE_LAYER_TYPES:
            if not any(abs(t_start - st) < 0.25 for st in seen_times):
                _add(t_start, 0.22, "ui_pop", "title_pop", -1.5, True, f"layer_{ltype}")

    # 3. Meme inserts -> synced comedic SFX
    for ins in (meme_inserts or []):
        if isinstance(ins, MemeInsert):
            m_start, m_mode, m_sfx = ins.start_sec, ins.mode, ins.sfx_asset_id
        else:
            m_start = float(ins.get("start_sec", 0.0))
            m_mode = str(ins.get("mode", "top_bar_caption"))
            m_sfx = ins.get("sfx_asset_id")
        role_map = {
            "freeze_zoom": "meme_boom",
            "cutaway": "meme_scratch",
            "green_screen": "meme_zap",
            "top_bar_caption": "meme_ding",
        }
        _add(m_start, 0.75, "meme_sfx", role_map.get(m_mode, "meme_ding"), 3.0, True, f"meme_{m_mode}", explicit_id=m_sfx)

    # 4. Closing end_card -> warm resolution chime
    chime_t = end_card_start if end_card_start is not None else max(0.0, duration_s - 1.55)
    _add(chime_t, 1.55, "end_chime", "end_chime", 0.5, False, "end_card_resolution")
    return events


def _apply_smooth_end_fade(sig: np.ndarray, fade_ms: float = 500.0) -> np.ndarray:
    """Apply a smooth raised-cosine fade-out (400-600 ms) so audio never cuts off abruptly."""
    n = len(sig)
    if n < 64:
        return sig
    clamped_ms = float(np.clip(fade_ms, 400.0, 600.0))
    fade_n = min(int(round(clamped_ms * SR / 1000.0)), max(32, n // 3))
    out = sig.copy()
    x = np.linspace(0.0, math.pi, fade_n, dtype=np.float64)
    curve = 0.5 * (1.0 + np.cos(x))
    out[-fade_n:] *= curve[:, None]
    return out


def apply_bollywood_music_ducking(
    music: np.ndarray,
    intervals: list[tuple[float, float]],
    *,
    duck_db: float = -14.0,
    attack_ms: float = 120.0,
    release_ms: float = 250.0,
) -> np.ndarray:
    """Aggressively duck music bed (-14 dB, 120 ms attack / 250 ms release) during Bollywood dialogue."""
    if not intervals or len(music) == 0:
        return music
    n = len(music)
    gain_curve = np.ones(n, dtype=np.float64)
    duck_lin = db_to_lin(duck_db)
    att_n = max(1, int(round(attack_ms * SR / 1000.0)))
    rel_n = max(1, int(round(release_ms * SR / 1000.0)))

    for start_s, end_s in intervals:
        s0 = max(0, int(round(start_s * SR)))
        s1 = min(n, int(round(end_s * SR)))
        if s1 <= s0:
            continue
        gain_curve[s0:s1] = np.minimum(gain_curve[s0:s1], duck_lin)
        # Smooth 120 ms attack before dialogue starts
        a0 = max(0, s0 - att_n)
        if s0 > a0:
            ramp_down = np.linspace(1.0, duck_lin, s0 - a0, dtype=np.float64)
            gain_curve[a0:s0] = np.minimum(gain_curve[a0:s0], ramp_down)
        # Smooth 250 ms release after dialogue ends
        r1 = min(n, s1 + rel_n)
        if r1 > s1:
            ramp_up = np.linspace(duck_lin, 1.0, r1 - s1, dtype=np.float64)
            gain_curve[s1:r1] = np.minimum(gain_curve[s1:r1], ramp_up)

    out = music.copy()
    out *= gain_curve[:, None]
    return out


def _find_speech_gap_time(
    dlg_mix: np.ndarray,
    proposed_s: float,
    clip_dur_s: float,
    total_dur_s: float,
    *,
    search_radius_s: float = 0.60,
) -> float:
    """Nudge a Bollywood dialogue clip within +/-0.6s to avoid overlapping active foreground speech."""
    n = len(dlg_mix)
    if n == 0:
        return proposed_s
    win_n = max(int(0.15 * SR), min(n, int(round(min(clip_dur_s, 1.5) * SR))))
    max_start_s = max(0.0, total_dur_s - max(0.4, min(clip_dur_s, 1.5)))

    def _window_rms(t_s: float) -> float:
        i0 = max(0, min(n - 1, int(round(t_s * SR))))
        i1 = min(n, i0 + win_n)
        if i1 <= i0:
            return 0.0
        seg = dlg_mix[i0:i1]
        return float(np.sqrt(np.mean(seg * seg)))

    base_rms = _window_rms(proposed_s)
    if base_rms <= 0.025:
        return proposed_s

    best_t = proposed_s
    best_rms = base_rms
    step = 0.02
    steps = int(round(search_radius_s / step))
    for k in range(1, steps + 1):
        for sign in (1.0, -1.0):
            cand_t = proposed_s + sign * k * step
            if 0.0 <= cand_t <= max_start_s:
                r = _window_rms(cand_t)
                if r < best_rms * 0.85:
                    best_rms = r
                    best_t = cand_t
                    if best_rms <= 0.02:
                        return round(best_t, 4)
    return round(best_t, 4)


def _place_on_sample_grid(dst: np.ndarray, clip: np.ndarray, start_s: float) -> None:
    """Add stereo clip onto dst strictly aligned to integer 48 kHz sample indices."""
    s0 = max(0, int(round(start_s * SR)))
    s1 = min(len(dst), s0 + len(clip))
    if s1 > s0:
        dst[s0:s1] += clip[: s1 - s0]


def render_master_audio(audio_cfg: dict, duration_s: float, dialogue_tracks: list[dict], out_wav_path: str, *, mix_report: dict | None = None) -> str:
    ffmpeg = resolve_ffmpeg()
    n = int(round(duration_s * SR))
    tmp_dir = os.path.dirname(os.path.abspath(out_wav_path))
    os.makedirs(tmp_dir, exist_ok=True)
    bed_cfg = audio_cfg.get("music_bed", {})
    choices = _resolve_choices(audio_cfg)

    # 1. Music bed selection honoring CreativeChoices.music_bed_mode
    music = np.zeros((n, 2), dtype=np.float64)
    bed_style = str(bed_cfg.get("style", "luxury_pulse"))
    music_gain_lin = db_to_lin(float(bed_cfg.get("gain_db", -12.0)))

    if choices.music_bed_mode == "off" or bed_style == "none":
        pass
    elif choices.music_bed_mode == "custom" and choices.custom_music_path and os.path.isfile(choices.custom_music_path):
        custom_sig = _load_and_loop_stereo(choices.custom_music_path, duration_s, tmp_dir)
        if custom_sig is not None:
            music += custom_sig * music_gain_lin
    else:
        from .sfx_library import MUSIC_BED_SPECS, select_music_bed

        if bed_style in MUSIC_BED_SPECS or bed_style == "auto" or bed_cfg.get("use_offline_cc0_bed"):
            picked = select_music_bed(
                str(bed_cfg.get("mood") or bed_style),
                mode="auto_cc0",
                assets_root=audio_cfg.get("assets_root"),
            )
            if picked and os.path.isfile(str(picked.get("path", ""))):
                bed_sig = _load_and_loop_stereo(str(picked["path"]), duration_s, tmp_dir)
                if bed_sig is not None:
                    music += bed_sig * music_gain_lin
        if float(np.max(np.abs(music))) < 1e-7:
            music = synth_music_bed(
                duration_s=duration_s,
                style=bed_style,
                bpm=float(bed_cfg.get("bpm", 104.0)),
                root_hz=float(bed_cfg.get("root_hz", 110.0)),
            ) * music_gain_lin

    ext_path = str(bed_cfg.get("external_audio_path") or "").strip()
    if ext_path and choices.music_bed_mode != "off":
        ext_sig = _load_and_loop_stereo(ext_path, duration_s, tmp_dir)
        if ext_sig is not None:
            music += ext_sig * db_to_lin(float(bed_cfg.get("external_gain_db", -10.0)))

    room_path = str(bed_cfg.get("room_tone_path") or "").strip()
    if room_path:
        rt_sig = _load_and_loop_stereo(room_path, duration_s, tmp_dir)
        if rt_sig is not None:
            music += rt_sig * db_to_lin(float(bed_cfg.get("room_tone_gain_db", -14.0)))

    # Guarantee smooth 400-600 ms fade-out on music bed at end card (never abrupt cutoff)
    if float(np.max(np.abs(music))) > 1e-8:
        music = _apply_smooth_end_fade(music, float(bed_cfg.get("end_fade_ms", 500.0)))

    # 2. Dialogue + optional Kokoro voiceover on 48 kHz integer sample grid
    dlg_mix = np.zeros((n, 2), dtype=np.float64)
    has_dialogue = False
    active_tracks = list(dialogue_tracks or [])

    vo_wav = str(audio_cfg.get("voiceover_wav_path") or "").strip()
    vo_text = str(audio_cfg.get("voiceover_text") or "").strip()
    if not vo_wav and vo_text:
        try:
            from .tts_engine import synthesize_voiceover

            cand_vo = os.path.join(tmp_dir, "kokoro_voiceover.wav")
            vo_res = synthesize_voiceover(
                vo_text, cand_vo,
                voice=str(audio_cfg.get("voiceover_voice") or "af_heart"),
                speed=float(audio_cfg.get("voiceover_speed") or 1.0),
            )
            vo_wav = vo_res["wav_path"]
        except Exception:
            vo_wav = ""
    if vo_wav and os.path.exists(vo_wav):
        active_tracks.append({"wav_path": vo_wav, "timeline_start_s": float(audio_cfg.get("voiceover_start_s", 0.25)), "gain_db": 0.0, "is_voiceover": True})

    denoise_enabled = bool(audio_cfg.get("denoise_dialogue"))
    for tidx, tr in enumerate(active_tracks):
        wav_path = tr["wav_path"]
        if not os.path.exists(wav_path):
            continue
        if denoise_enabled and not tr.get("is_voiceover"):
            cleaned_p = os.path.join(tmp_dir, f"dfn_clean_{tidx}.wav")
            try:
                denoise_speech_wav(wav_path, cleaned_p)
                if os.path.exists(cleaned_p):
                    wav_path = cleaned_p
            except Exception:
                pass
        data, file_sr = sf.read(wav_path, always_2d=True, dtype="float64")
        if data.shape[1] == 1:
            data = np.repeat(data, 2, axis=1)
        elif data.shape[1] > 2:
            data = data[:, :2]
        if file_sr != SR and len(data) > 1:
            g = math.gcd(int(file_sr), SR)
            data = resample_poly(data, SR // g, int(file_sr) // g, axis=0)
        seg = data * db_to_lin(float(tr.get("gain_db", 0.0)))
        f_len = min(int(0.025 * SR), len(seg) // 4)
        if f_len > 1:
            seg[:f_len] *= np.linspace(0, 1, f_len)[:, None]
            seg[-f_len:] *= np.linspace(1, 0, f_len)[:, None]
        _place_on_sample_grid(dlg_mix, seg, float(tr.get("timeline_start_s", 0.0)))
        if len(seg) > 0:
            has_dialogue = True

    dlg_cfg = audio_cfg.get("dialogue_processing", {})
    if has_dialogue and dlg_cfg.get("enabled", True):
        dlg_mix = highpass(dlg_mix, float(dlg_cfg.get("hpf_hz", 85.0)), order=3)
        pres = bandpass(dlg_mix, 2400.0, 5200.0, order=2)
        pres_gain = db_to_lin(float(dlg_cfg.get("presence_db", 2.5))) - 1.0
        dlg_mix = dlg_mix + pres * pres_gain
        peak = np.max(np.abs(dlg_mix)) + 1e-6
        dlg_mix = soft_saturate(dlg_mix / peak * 0.82, 1.35) * 0.85
        music = apply_sidechain_ducking(music, dlg_mix, float(dlg_cfg.get("ducking_db", -11.0)))

    # 3. SFX stems: AudioEvent[] + legacy sfx_cues + optional meme video audio
    sfx_duckable = np.zeros((n, 2), dtype=np.float64)
    sfx_dry = np.zeros((n, 2), dtype=np.float64)
    from .sfx_library import load_sfx_audio

    raw_events = list(audio_cfg.get("audio_events") or [])
    bolly_flag = audio_cfg.get("bollywood_sounds")
    if bolly_flag is None and os.environ.get("LEAFRAY_BOLLYWOOD_SOUNDS", "").strip() in ("1", "true", "True"):
        bolly_flag = True
    if not raw_events and (choices.sfx_pack != "off" or bolly_flag) and (
        audio_cfg.get("creative_choices") or os.environ.get("LEAFRAY_CREATIVE_CHOICES_JSON") or bolly_flag
    ):
        built = build_audio_events(
            choices,
            duration_s=duration_s,
            shots=audio_cfg.get("shots"),
            layers=audio_cfg.get("layers"),
            meme_inserts=audio_cfg.get("meme_inserts"),
            assets_root=audio_cfg.get("assets_root"),
        )
        raw_events = [e.to_dict() for e in built]
    if (bolly_flag or choices.meme_style == "indian_desi") and not any(ev.get("category") == "bollywood_meme_audio" for ev in raw_events):
        from .meme_engine import plan_memes_with_report

        mres = plan_memes_with_report(
            choices,
            timeline_duration_s=duration_s,
            shots=audio_cfg.get("shots"),
            user_prompt=str(audio_cfg.get("user_prompt") or ""),
            template_id=str(audio_cfg.get("template_id") or ""),
            production_type=str(audio_cfg.get("production_type") or ""),
            bollywood_sounds=bool(bolly_flag) if bolly_flag is not None else None,
            assets_root=audio_cfg.get("assets_root"),
        )
        for bev in mres.audio_events:
            if bev.category == "bollywood_meme_audio":
                raw_events.append(bev.to_dict())

    bollywood_intervals: list[tuple[float, float]] = []
    bollywood_mixed = []
    for ev in raw_events:
        aid = str(ev.get("asset_id") or "")
        if not aid:
            continue
        is_bolly = str(ev.get("category") or "") == "bollywood_meme_audio"
        loaded = load_sfx_audio(aid, assets_root=audio_cfg.get("assets_root"), target_sr=SR)
        if loaded is None and is_bolly:
            continue
        if loaded is not None:
            clip_sig, _ = loaded
        else:
            clip_sig = synth_sfx(aid, float(ev.get("duration_sec", 0.7)))
        max_len = int(round(float(ev.get("duration_sec", len(clip_sig) / SR)) * SR))
        if max_len > 32 and len(clip_sig) > max_len:
            clip_sig = clip_sig[:max_len].copy()
            fout = min(int(0.025 * SR), len(clip_sig) // 3)
            if fout > 1:
                clip_sig[-fout:] *= np.linspace(1.0, 0.0, fout)[:, None]
        ev_start = float(ev.get("time_sec", 0.0))
        clip_dur = len(clip_sig) / float(SR)
        if is_bolly and has_dialogue:
            ev_start = _find_speech_gap_time(dlg_mix, ev_start, clip_dur, duration_s, search_radius_s=0.60)
        clip_sig = clip_sig * db_to_lin(float(ev.get("gain_db", -9.5 if is_bolly else -14.0)))
        if is_bolly:
            _place_on_sample_grid(sfx_dry, clip_sig, ev_start)
            bollywood_intervals.append((ev_start, min(duration_s, ev_start + clip_dur)))
            bollywood_mixed.append({"asset_id": aid, "start_s": ev_start, "duration_s": clip_dur, "peak": float(np.max(np.abs(clip_sig)))})
        else:
            target_buf = sfx_duckable if ev.get("duck_dialogue", True) else sfx_dry
            _place_on_sample_grid(target_buf, clip_sig, ev_start)

    if bollywood_intervals and float(np.max(np.abs(music))) > 1e-8:
        music = apply_bollywood_music_ducking(
            music,
            bollywood_intervals,
            duck_db=float(dlg_cfg.get("bollywood_ducking_db", -14.0)),
            attack_ms=120.0,
            release_ms=250.0,
        )

    for cue in audio_cfg.get("sfx_cues", []):
        cue_dur = float(cue.get("duration_s", 0.8))
        cue_vel = float(cue.get("velocity", 1.0))
        cue_type = str(cue["type"])
        loaded = load_sfx_audio(cue_type, assets_root=audio_cfg.get("assets_root"), target_sr=SR)
        if loaded is not None and cue.get("prefer_library"):
            cue_sig, _ = loaded
        else:
            cue_sig = synth_sfx(cue_type, cue_dur, velocity=cue_vel)
        cue_sig = cue_sig * db_to_lin(float(cue.get("gain_db", -8.0)))
        pan = float(cue.get("pan", 0.0))
        if abs(pan) > 1e-3:
            l_g = np.clip(1.0 - max(pan, 0.0), 0.2, 1.0)
            r_g = np.clip(1.0 + min(pan, 0.0), 0.2, 1.0)
            cue_sig[:, 0] *= l_g
            cue_sig[:, 1] *= r_g
        if cue.get("align_peak") and cue.get("peak_time_s") is not None:
            peak_frac = 0.95 if cue_type == "riser" else 0.50
            start_s = float(cue["peak_time_s"]) - cue_dur * peak_frac
        else:
            start_s = float(cue["time_s"])
        _place_on_sample_grid(sfx_duckable, cue_sig, start_s)

    # Optional meme insert audio tracks (e.g. user vault MP4/MOV/WEBM green-screen memes)
    for ins in audio_cfg.get("meme_inserts", []):
        m_path = str(ins.get("asset_path") if isinstance(ins, dict) else getattr(ins, "asset_path", ""))
        if not m_path or not os.path.isfile(m_path):
            continue
        if Path(m_path).suffix.lower() not in (".mp4", ".mov", ".webm", ".wav", ".mp3", ".ogg"):
            continue
        m_dur = float(ins.get("duration_sec", 1.5) if isinstance(ins, dict) else getattr(ins, "duration_sec", 1.5))
        m_start = float(ins.get("start_sec", 0.0) if isinstance(ins, dict) else getattr(ins, "start_sec", 0.0))
        try:
            m_sig = _load_and_loop_stereo(m_path, m_dur, tmp_dir)
            if m_sig is not None:
                _place_on_sample_grid(sfx_duckable, m_sig * db_to_lin(-9.0), m_start)
        except Exception:
            pass

    if has_dialogue and dlg_cfg.get("enabled", True):
        sfx_duckable = apply_sidechain_ducking(sfx_duckable, dlg_mix, float(dlg_cfg.get("sfx_ducking_db", -6.0)))

    total = music + dlg_mix + sfx_duckable + sfx_dry
    max_amp = float(np.max(np.abs(total))) + 1e-6
    if max_amp > 0.89:
        total = total / max_amp * 0.89

    raw_wav = out_wav_path + ".raw.wav"
    sf.write(raw_wav, total.astype(np.float32), SR)

    target_lufs = float(audio_cfg.get("master_lufs", -14.0))
    try:
        subprocess.run(
            [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-i", raw_wav,
                "-af", f"loudnorm=I={target_lufs}:TP=-1.2:LRA=9:linear=true",
                "-ar", str(SR), "-ac", "2", out_wav_path,
            ],
            check=True,
            **SAFE_SUBPROCESS_KWARGS,
        )
    finally:
        if os.path.exists(raw_wav):
            os.remove(raw_wav)
    if mix_report is not None:
        mix_report.update(sample_rate=SR, bollywood_events=bollywood_mixed, bollywood_event_count=len(bollywood_mixed),
                          music_duck_db=float(dlg_cfg.get("bollywood_ducking_db", -14.0)), target_lufs=target_lufs)
    return out_wav_path
