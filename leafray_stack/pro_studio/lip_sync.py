"""LEAFRAY Pro Studio — Rhubarb Lip-Sync Adapter & Whisper-Phoneme Viseme Analyzer.

Integrates DanielSWolf/rhubarb-lip-sync (MIT) mouth-shape viseme timeline (A-H, X):
- Uses local rhubarb.exe if installed by operator at D:\\LeafRayData\\tools\\rhubarb\\rhubarb.exe
  (does NOT download external binaries/acoustic models without authorization).
- Otherwise derives deterministic A-H / X viseme mouth cues directly from Whisper
  word timestamps + local speech audio RMS energy.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any, Optional

import numpy as np
import soundfile as sf

from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS

RHUBARB_CANDIDATES = (
    Path(r"D:\LeafRayData\tools\rhubarb\rhubarb.exe"),
    Path(r"D:\LeafRayData\bin\rhubarb.exe"),
)

# Rhubarb Preston Blair mouth shapes:
# X=Rest, A=Closed (M/B/P), B=Slightly open/teeth (K/S/T/EE), C=Open mid (EH/AE),
# D=Wide open (AA/AH), E=Rounded mid (AO/ER), F=Puckered (UW/W/OO), G=Teeth-lip (F/V), H=L-tongue
_CHAR_TO_VISEME = {
    "m": "A", "b": "A", "p": "A",
    "f": "G", "v": "G",
    "l": "H",
    "w": "F", "u": "F", "q": "F",
    "o": "E", "r": "E",
    "a": "D",
    "e": "C", "i": "B",
    "c": "B", "d": "B", "g": "B", "h": "C", "j": "B", "k": "B",
    "n": "B", "s": "B", "t": "B", "x": "B", "y": "B", "z": "B",
}


def find_rhubarb_executable() -> Optional[Path]:
    env_path = os.environ.get("LEAFRAY_RHUBARB_EXE", "").strip()
    if env_path and Path(env_path).is_file():
        return Path(env_path)
    for cand in RHUBARB_CANDIDATES:
        if cand.is_file():
            return cand
    found = shutil.which("rhubarb")
    return Path(found) if found else None


def extract_viseme_cues(
    wav_path: Optional[str | Path] = None,
    transcript_words: Optional[list[dict[str, Any]]] = None,
    duration_s: float = 10.0,
) -> dict[str, Any]:
    """Produce Rhubarb-format mouthCues [{start, end, value}] using rhubarb.exe or local phoneme heuristics."""
    exe = find_rhubarb_executable()
    if exe is not None and wav_path and Path(wav_path).is_file():
        try:
            proc = subprocess.run(
                [str(exe), "-f", "json", "--quiet", str(wav_path)],
                capture_output=True, text=True, timeout=60, **SAFE_SUBPROCESS_KWARGS,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                data = json.loads(proc.stdout)
                cues = data.get("mouthCues") or []
                if cues:
                    return {"engine": "rhubarb_cli", "mouthCues": cues, "pending_binary": False}
        except Exception:
            pass

    # Built-in Whisper-word + optional audio-energy viseme generator (zero downloads)
    cues: list[dict[str, Any]] = []
    words = sorted(transcript_words or [], key=lambda w: float(w.get("start", 0.0)))
    rms_env: Optional[np.ndarray] = None
    sr_env = 50.0  # 20ms hop
    if wav_path and Path(wav_path).is_file():
        try:
            sig, sr = sf.read(str(wav_path), always_2d=True, dtype="float32")
            mono = np.mean(np.abs(sig), axis=1)
            hop = max(1, int(sr / sr_env))
            n_bins = max(1, len(mono) // hop)
            rms_env = np.array([float(np.mean(mono[i * hop:(i + 1) * hop])) for i in range(n_bins)], dtype=np.float32)
        except Exception:
            rms_env = None

    cursor = 0.0
    for w in words:
        ws = max(cursor, float(w.get("start", 0.0)))
        we = min(duration_s, float(w.get("end", ws + 0.12)))
        if we <= ws + 0.02:
            continue
        if ws > cursor + 0.04:
            cues.append({"start": round(cursor, 3), "end": round(ws, 3), "value": "X"})
        letters = [ch for ch in str(w.get("word") or w.get("text") or "").lower() if ch.isalpha()]
        if not letters:
            cues.append({"start": round(ws, 3), "end": round(we, 3), "value": "C"})
        else:
            # Sample up to 4 visemes per word
            step_n = min(4, len(letters))
            seg_d = (we - ws) / step_n
            for idx in range(step_n):
                ch = letters[min(len(letters) - 1, int(idx * len(letters) / step_n))]
                vis = _CHAR_TO_VISEME.get(ch, "C")
                t0 = ws + idx * seg_d
                t1 = ws + (idx + 1) * seg_d
                if rms_env is not None:
                    b_idx = min(len(rms_env) - 1, max(0, int(t0 * sr_env)))
                    if rms_env[b_idx] < 0.004:
                        vis = "X"
                cues.append({"start": round(t0, 3), "end": round(t1, 3), "value": vis})
        cursor = we

    if cursor < duration_s:
        cues.append({"start": round(cursor, 3), "end": round(duration_s, 3), "value": "X"})

    # Coalesce adjacent identical shapes
    merged: list[dict[str, Any]] = []
    for c in cues:
        if merged and merged[-1]["value"] == c["value"] and abs(merged[-1]["end"] - c["start"]) < 0.02:
            merged[-1]["end"] = c["end"]
        else:
            merged.append(c)

    return {
        "engine": "whisper_phoneme_viseme_fallback",
        "mouthCues": merged,
        "pending_binary": exe is None,
    }
