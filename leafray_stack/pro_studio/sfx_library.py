"""LEAFRAY Pro Studio — Offline CC0 SFX, DSP Transition Synth & Music Bed Library.

All assets, caches, and manifests resolve strictly under ``D:\\LeafRayData\\assets\\``
(never ``C:\\``). Metadata/catalog inspection functions use pure Python stdlib so both
``stage00c\\.venv`` (Desktop/Worker) and ``ag02\\py_env`` (Pro Studio) can import this
module safely. Audio synthesis and DSP functions lazy-import NumPy/SciPy/SoundFile.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import urllib.request
import wave
import zipfile
from typing import Any

from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg
from leafray_stack.runtime_paths import configure_runtime_paths, resolve_data_root

SR = 48000
AUDIO_EXTS = frozenset({".wav", ".mp3", ".flac", ".ogg", ".m4a"})

# Curated Kenney CC0 packs (Creative Commons Zero 1.0 Public Domain)
KENNEY_PACKS: dict[str, tuple[str, ...]] = {
    "impact-sounds": (
        "Audio/impactPunch_heavy_000.ogg",
        "Audio/impactPunch_heavy_001.ogg",
        "Audio/impactPunch_medium_000.ogg",
        "Audio/impactMetal_heavy_000.ogg",
        "Audio/impactMetal_heavy_001.ogg",
        "Audio/impactMetal_medium_000.ogg",
        "Audio/impactSoft_heavy_000.ogg",
        "Audio/impactSoft_medium_000.ogg",
        "Audio/impactBell_heavy_000.ogg",
        "Audio/impactGlass_medium_000.ogg",
        "Audio/impactWood_heavy_000.ogg",
        "Audio/impactGeneric_light_000.ogg",
    ),
    "interface-sounds": (
        "Audio/click_001.ogg",
        "Audio/click_002.ogg",
        "Audio/confirmation_001.ogg",
        "Audio/confirmation_002.ogg",
        "Audio/drop_001.ogg",
        "Audio/drop_002.ogg",
        "Audio/error_001.ogg",
        "Audio/glass_001.ogg",
        "Audio/glitch_001.ogg",
        "Audio/glitch_002.ogg",
        "Audio/maximize_001.ogg",
        "Audio/minimize_001.ogg",
        "Audio/open_001.ogg",
        "Audio/pluck_001.ogg",
        "Audio/question_001.ogg",
        "Audio/scratch_001.ogg",
        "Audio/scroll_001.ogg",
        "Audio/select_001.ogg",
        "Audio/switch_001.ogg",
        "Audio/tick_001.ogg",
        "Audio/toggle_001.ogg",
        "Audio/bong_001.ogg",
    ),
    "ui-audio": (
        "Audio/click1.ogg",
        "Audio/click2.ogg",
        "Audio/mouseclick1.ogg",
        "Audio/rollover1.ogg",
        "Audio/switch1.ogg",
        "Audio/switch2.ogg",
    ),
    "digital-audio": (
        "Audio/highUp.ogg",
        "Audio/highDown.ogg",
        "Audio/zap1.ogg",
        "Audio/zap2.ogg",
        "Audio/powerUp1.ogg",
        "Audio/powerUp2.ogg",
        "Audio/threeTone1.ogg",
        "Audio/twoTone1.ogg",
    ),
    "music-jingles": (
        "Audio/Hit jingles/jingles_HIT00.ogg",
        "Audio/Hit jingles/jingles_HIT01.ogg",
        "Audio/Hit jingles/jingles_HIT02.ogg",
        "Audio/Pizzicato jingles/jingles_PIZZI00.ogg",
        "Audio/Steel jingles/jingles_STEEL00.ogg",
    ),
}

SYNTH_SFX_SPECS: dict[str, dict[str, Any]] = {
    # Editorial Pack
    "editorial_soft_air_whoosh": {"pack": "editorial", "role": "cut_whoosh", "duration_s": 0.55, "tags": ["whoosh", "soft", "transition"]},
    "editorial_fast_whip_whoosh": {"pack": "editorial", "role": "cut_whoosh", "duration_s": 0.36, "tags": ["whoosh", "whip", "fast"]},
    "editorial_silky_riser": {"pack": "editorial", "role": "riser", "duration_s": 1.35, "tags": ["riser", "swell", "transition"]},
    "editorial_title_pop": {"pack": "editorial", "role": "title_pop", "duration_s": 0.18, "tags": ["pop", "click", "title"]},
    "editorial_end_chime": {"pack": "editorial", "role": "end_chime", "duration_s": 1.65, "tags": ["chime", "chord", "end_card"]},
    "editorial_shutter_snap": {"pack": "editorial", "role": "title_pop", "duration_s": 0.16, "tags": ["shutter", "snap", "photo"]},
    # Cinematic Pack
    "cinematic_sub_drop": {"pack": "cinematic", "role": "impact", "duration_s": 1.30, "tags": ["sub", "drop", "bass", "impact"]},
    "cinematic_metallic_hit": {"pack": "cinematic", "role": "impact", "duration_s": 1.10, "tags": ["metal", "hit", "impact"]},
    "cinematic_reverse_cymbal": {"pack": "cinematic", "role": "riser", "duration_s": 1.45, "tags": ["cymbal", "reverse", "swell"]},
    "cinematic_tension_pulse": {"pack": "cinematic", "role": "cut_whoosh", "duration_s": 0.85, "tags": ["pulse", "tension", "cinematic"]},
    # Creator / Meme SFX Pack
    "creator_vine_boom": {"pack": "creator_meme", "role": "meme_boom", "duration_s": 1.05, "tags": ["boom", "vine_boom", "punch", "meme"]},
    "creator_record_scratch": {"pack": "creator_meme", "role": "meme_scratch", "duration_s": 0.55, "tags": ["scratch", "vinyl", "cutaway", "meme"]},
    "creator_cartoon_boing": {"pack": "creator_meme", "role": "meme_boing", "duration_s": 0.60, "tags": ["boing", "pop", "cartoon", "meme"]},
    "creator_cash_ding": {"pack": "creator_meme", "role": "meme_ding", "duration_s": 0.85, "tags": ["ding", "chime", "cash", "meme"]},
    "creator_dramatic_sting": {"pack": "creator_meme", "role": "meme_sting", "duration_s": 1.25, "tags": ["sting", "dun_dun", "dramatic", "meme"]},
    "creator_glitch_zap": {"pack": "creator_meme", "role": "meme_zap", "duration_s": 0.42, "tags": ["glitch", "zap", "digital", "meme"]},
    "creator_crowd_reaction": {"pack": "creator_meme", "role": "meme_crowd", "duration_s": 1.40, "tags": ["crowd", "gasp", "applause", "meme"]},
}

MUSIC_BED_SPECS: dict[str, dict[str, Any]] = {
    "cafe_lofi": {
        "bpm": 92.0,
        "root_hz": 110.0,
        "bars": 6,  # ~15.65s seamless bar-aligned phrase
        "moods": ["cafe", "coffee", "food", "restaurant", "warm", "cozy", "vlog", "lofi"],
        "description": "Warm FM electric piano & subtle vinyl texture (92 BPM, CC0/Procedural)",
    },
    "upbeat_commercial": {
        "bpm": 116.0,
        "root_hz": 130.81,
        "bars": 8,  # ~16.55s
        "moods": ["commercial", "product", "retail", "tech", "unboxing", "upbeat", "bright"],
        "description": "Bright commercial pluck & crisp groove (116 BPM, CC0/Procedural)",
    },
    "cinematic_warm": {
        "bpm": 88.0,
        "root_hz": 98.0,
        "bars": 6,  # ~16.36s
        "moods": ["cinematic", "story", "documentary", "travel", "luxury", "emotional"],
        "description": "Warm cinematic harmonic pad & deep strings bed (88 BPM, CC0/Procedural)",
    },
    "high_energy_pulse": {
        "bpm": 128.0,
        "root_hz": 110.0,
        "bars": 8,  # 15.0s
        "moods": ["sports", "fitness", "gaming", "viral", "high_energy", "action", "shorts"],
        "description": "Driving sub pulse & tight transient groove (128 BPM, CC0/Procedural)",
    },
    "podcast_ambient": {
        "bpm": 80.0,
        "root_hz": 110.0,
        "bars": 6,  # 18.0s
        "moods": ["podcast", "educational", "tutorial", "dialogue", "interview", "minimal"],
        "description": "Restrained low-mid ambient bed engineered to stay clear under voice (80 BPM, CC0/Procedural)",
    },
}

PACK_ROLE_TO_SYNTH: dict[str, dict[str, str]] = {
    "editorial": {
        "cut_whoosh": "editorial_soft_air_whoosh",
        "whip": "editorial_fast_whip_whoosh",
        "riser": "editorial_silky_riser",
        "title_pop": "editorial_title_pop",
        "end_chime": "editorial_end_chime",
        "impact": "editorial_shutter_snap",
    },
    "cinematic": {
        "cut_whoosh": "cinematic_tension_pulse",
        "whip": "editorial_fast_whip_whoosh",
        "riser": "cinematic_reverse_cymbal",
        "title_pop": "editorial_title_pop",
        "end_chime": "editorial_end_chime",
        "impact": "cinematic_sub_drop",
        "metallic": "cinematic_metallic_hit",
    },
    "creator_meme": {
        "cut_whoosh": "editorial_fast_whip_whoosh",
        "whip": "editorial_fast_whip_whoosh",
        "riser": "editorial_silky_riser",
        "title_pop": "creator_cash_ding",
        "end_chime": "editorial_end_chime",
        "impact": "creator_vine_boom",
        "meme_boom": "creator_vine_boom",
        "meme_scratch": "creator_record_scratch",
        "meme_boing": "creator_cartoon_boing",
        "meme_ding": "creator_cash_ding",
        "meme_sting": "creator_dramatic_sting",
        "meme_zap": "creator_glitch_zap",
        "meme_crowd": "creator_crowd_reaction",
    },
}


def resolve_assets_root(assets_root: Path | str | None = None) -> Path:
    """Resolve the LeafRay assets root strictly under ``D:\\LeafRayData\\assets`` (or explicit test root)."""
    if assets_root is not None:
        root = Path(assets_root)
    else:
        data_root = resolve_data_root()
        root = data_root / "assets"
    for sub in (
        "sfx",
        "sfx/cc0",
        "sfx/synth",
        "music_beds",
        "user_music",
        "builtin_memes",
        "public_memes_cache",
        "public_memes_cache/media",
        "bollywood_memes_cache",
        "bollywood_memes_cache/audio",
        "bollywood_memes_cache/visuals",
        "user_memes",
        "user_memes/green_screen",
        "user_memes/cutaways",
        "user_memes/indian_desi",
        "user_memes/gaming_sports",
        "user_memes/sfx",
    ):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def catalog_path(assets_root: Path | str | None = None) -> Path:
    return resolve_assets_root(assets_root) / "asset_catalog.json"


def load_asset_catalog(assets_root: Path | str | None = None) -> dict[str, Any]:
    root = resolve_assets_root(assets_root)
    cpath = root / "asset_catalog.json"
    if cpath.is_file():
        try:
            data = json.loads(cpath.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("schema_version", 1)
                data.setdefault("sfx_cc0", [])
                data.setdefault("sfx_synth", [])
                data.setdefault("music_beds", [])
                data.setdefault("builtin_memes", [])
                data.setdefault("public_memes", [])
                data.setdefault("bollywood_sounds", [])
                data.setdefault("bollywood_visuals", [])
                data.setdefault("user_music", [])
                data.setdefault("user_memes", [])
                return data
        except Exception:
            pass
    return {
        "schema_version": 1,
        "assets_root": str(root),
        "sfx_cc0": [],
        "sfx_synth": [],
        "music_beds": [],
        "builtin_memes": [],
        "public_memes": [],
        "bollywood_sounds": [],
        "bollywood_visuals": [],
        "user_music": [],
        "user_memes": [],
    }


def save_asset_catalog(catalog: dict[str, Any], assets_root: Path | str | None = None) -> Path:
    root = resolve_assets_root(assets_root)
    cpath = root / "asset_catalog.json"
    catalog["assets_root"] = str(root)
    tmp = root / f".asset_catalog.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(catalog, indent=2), encoding="utf-8")
    tmp.replace(cpath)
    return cpath


def _wave_duration_s(wav_path: Path) -> float:
    try:
        with wave.open(str(wav_path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate() or SR
            return round(frames / float(rate), 4)
    except Exception:
        return 0.0


def scan_user_music(assets_root: Path | str | None = None) -> list[dict[str, Any]]:
    root = resolve_assets_root(assets_root)
    um_dir = root / "user_music"
    items: list[dict[str, Any]] = []
    for p in sorted(um_dir.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in AUDIO_EXTS:
            continue
        items.append({
            "asset_id": f"user_music_{p.stem}",
            "name": p.stem,
            "path": str(p),
            "sha256": sha256_file(p),
            "size_bytes": p.stat().st_size,
            "license_tier": "CREATOR_MEME",
            "source": "user_music",
        })
    return items


def get_vault_counts(assets_root: Path | str | None = None) -> dict[str, Any]:
    """Return live cached counts & folder paths (pure stdlib, safe in both venvs)."""
    root = resolve_assets_root(assets_root)
    cat = load_asset_catalog(root)
    cc0_files = [p for p in (root / "sfx" / "cc0").glob("*.wav") if p.is_file()]
    synth_files = [p for p in (root / "sfx" / "synth").glob("*.wav") if p.is_file()]
    bed_files = [p for p in (root / "music_beds").glob("*") if p.is_file() and p.suffix.lower() in AUDIO_EXTS]
    builtin_files = [p for p in (root / "builtin_memes").glob("*") if p.is_file() and p.suffix.lower() != ".json"]
    pub_media_dir = root / "public_memes_cache" / "media"
    pub_files = [p for p in pub_media_dir.glob("*") if p.is_file()] if pub_media_dir.is_dir() else []
    bolly_audio_dir = root / "bollywood_memes_cache" / "audio"
    bolly_vis_dir = root / "bollywood_memes_cache" / "visuals"
    bolly_audio_files = [p for p in bolly_audio_dir.glob("*.wav") if p.is_file()] if bolly_audio_dir.is_dir() else []
    bolly_vis_files = [p for p in bolly_vis_dir.glob("*") if p.is_file()] if bolly_vis_dir.is_dir() else []
    user_memes = [
        p for p in (root / "user_memes").rglob("*")
        if p.is_file() and p.suffix.lower() in {".mp4", ".mov", ".webm", ".gif", ".png", ".jpg", ".jpeg", ".webp", ".wav", ".mp3"}
    ]
    user_music = scan_user_music(root)
    pub_catalog_count = len(cat.get("public_memes") or [])
    pub_json = root / "public_memes_cache" / "public_catalog.json"
    if pub_catalog_count == 0 and pub_json.is_file():
        try:
            pub_data = json.loads(pub_json.read_text(encoding="utf-8"))
            pub_catalog_count = len(pub_data.get("items") or [])
        except Exception:
            pass
    return {
        "cc0_sfx_count": len(cc0_files) or len(cat.get("sfx_cc0") or []),
        "synth_sfx_count": len(synth_files) or len(cat.get("sfx_synth") or []),
        "music_beds_count": len(bed_files) or len(cat.get("music_beds") or []),
        "builtin_memes_count": len(builtin_files) or len(cat.get("builtin_memes") or []),
        "public_memes_cached_count": max(len(pub_files), pub_catalog_count),
        "public_memes_media_files": len(pub_files),
        "bollywood_sounds_count": len(bolly_audio_files) or len(cat.get("bollywood_sounds") or []),
        "bollywood_visuals_count": len(bolly_vis_files) or len(cat.get("bollywood_visuals") or []),
        "user_memes_count": len(user_memes),
        "user_music_count": len(user_music),
        "paths": {
            "assets_root": str(root),
            "sfx_cc0": str(root / "sfx" / "cc0"),
            "sfx_synth": str(root / "sfx" / "synth"),
            "music_beds": str(root / "music_beds"),
            "user_music": str(root / "user_music"),
            "builtin_memes": str(root / "builtin_memes"),
            "public_memes_cache": str(root / "public_memes_cache"),
            "bollywood_memes_cache": str(root / "bollywood_memes_cache"),
            "user_memes": str(root / "user_memes"),
            "asset_catalog": str(root / "asset_catalog.json"),
        },
    }


def trim_onset_and_normalize(
    audio: Any,
    sr: int = SR,
    *,
    target_peak_db: float = -3.0,
    threshold_db: float = -45.0,
    min_keep_ms: float = 35.0,
) -> Any:
    """Trim leading/trailing silence to exact sound onset and peak-normalize to -3 dBFS."""
    import numpy as np

    sig = np.asarray(audio, dtype=np.float64)
    if sig.ndim == 1:
        sig = np.column_stack([sig, sig])
    elif sig.shape[1] == 1:
        sig = np.repeat(sig, 2, axis=1)
    elif sig.shape[1] > 2:
        sig = sig[:, :2]
    if len(sig) == 0:
        return sig

    peak_env = np.max(np.abs(sig), axis=1)
    global_peak = float(np.max(peak_env))
    if global_peak <= 1e-8:
        return np.zeros((max(1, int(0.05 * sr)), 2), dtype=np.float64)

    thresh = global_peak * (10.0 ** (threshold_db / 20.0))
    active = np.flatnonzero(peak_env >= max(thresh, 1e-6))
    if len(active) > 0:
        pre_pad = min(int(0.002 * sr), int(active[0]))
        post_pad = int(0.015 * sr)
        start = max(0, int(active[0]) - pre_pad)
        end = min(len(sig), int(active[-1]) + post_pad)
        min_len = int(min_keep_ms * sr / 1000.0)
        if end - start < min_len:
            end = min(len(sig), start + min_len)
        sig = sig[start:end].copy()

    # Smooth 2 ms de-click onset and 6 ms tail fade-out
    fin = min(int(0.002 * sr), len(sig) // 4)
    fout = min(int(0.006 * sr), len(sig) // 4)
    if fin > 1:
        sig[:fin] *= np.linspace(0.0, 1.0, fin)[:, None]
    if fout > 1:
        sig[-fout:] *= np.linspace(1.0, 0.0, fout)[:, None]

    cur_peak = float(np.max(np.abs(sig)))
    if cur_peak > 1e-8:
        target_lin = 10.0 ** (target_peak_db / 20.0)
        sig = sig * (target_lin / cur_peak)
    return np.clip(sig, -0.99, 0.99)


def write_pcm16_wav(path: Path, stereo: Any, sr: int = SR) -> Path:
    import numpy as np
    import soundfile as sf

    path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(stereo, dtype=np.float64)
    if arr.ndim == 1:
        arr = np.column_stack([arr, arr])
    arr = np.clip(arr, -0.999, 0.999)
    sf.write(str(path), arr, sr, subtype="PCM_16")
    return path


def convert_audio_to_48k_wav(
    src_path: Path,
    dst_wav: Path,
    *,
    trim_onset: bool = True,
    target_peak_db: float = -3.0,
) -> Path:
    """Convert any audio file via FFmpeg to 48 kHz 16-bit PCM stereo WAV, onset-trimmed & normalized."""
    import soundfile as sf

    configure_runtime_paths()
    ffmpeg = resolve_ffmpeg()
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    temp_dir = resolve_data_root() / "temp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lr_sfx_", dir=str(temp_dir)) as td:
        raw_wav = Path(td) / "decoded.wav"
        subprocess.run(
            [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(src_path), "-vn", "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(raw_wav),
            ],
            check=True,
            **SAFE_SUBPROCESS_KWARGS,
        )
        data, _ = sf.read(str(raw_wav), always_2d=True, dtype="float64")
    if trim_onset:
        data = trim_onset_and_normalize(data, SR, target_peak_db=target_peak_db)
    else:
        import numpy as np

        peak = float(np.max(np.abs(data))) if len(data) else 0.0
        if peak > 1e-8:
            data = data * ((10.0 ** (target_peak_db / 20.0)) / peak)
    return write_pcm16_wav(dst_wav, data, SR)


def synthesize_studio_sfx(sfx_id: str, duration_s: float | None = None, *, velocity: float = 1.0) -> Any:
    """Generate crisp, zero-copyright studio transition & creator/meme SFX at 48 kHz stereo."""
    import numpy as np
    from .sound_engine import bandpass, highpass, lowpass, simple_reverb, soft_saturate

    spec = SYNTH_SFX_SPECS.get(sfx_id, {})
    dur = float(duration_s if duration_s is not None else spec.get("duration_s", 0.7))
    dur = max(0.12, min(dur, 6.0))
    n = max(int(round(dur * SR)), int(0.12 * SR))
    t = np.arange(n, dtype=np.float64) / SR
    vel = float(np.clip(velocity, 0.5, 2.0))
    seed = int(hashlib.sha256(sfx_id.encode("utf-8")).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)

    if sfx_id == "editorial_soft_air_whoosh":
        env = np.sin(np.pi * (t / dur)) ** 1.4
        noise = rng.normal(0.0, 1.0, n)
        body = bandpass(noise, 180.0, 2600.0) * env * 0.65
        air = bandpass(noise, 2200.0, 7200.0) * (env ** 1.8) * 0.28
        pan = np.linspace(0.32, 0.68, n)
        sig = body + air
        out = np.column_stack([sig * (1.0 - pan), sig * pan])

    elif sfx_id == "editorial_fast_whip_whoosh":
        env = np.sin(np.pi * (t / dur)) ** 2.2
        noise = rng.normal(0.0, 1.0, n)
        sweep = bandpass(noise, 340.0, min(9200.0, 5600.0 * vel)) * env
        core = np.sin(2 * np.pi * np.cumsum(140.0 + 380.0 * np.sin(np.pi * t / dur)) / SR) * env * 0.22
        pan = np.linspace(0.18, 0.82, n)
        sig = soft_saturate(sweep * 0.8 + core, 1.35)
        out = np.column_stack([sig * (1.0 - pan), sig * pan])

    elif sfx_id == "editorial_silky_riser":
        prog = t / dur
        freq = (95.0 * vel) * (2.0 ** (prog * 2.4))
        tone = np.sin(2 * np.pi * np.cumsum(freq) / SR) * (prog ** 1.9) * 0.34
        noise = rng.normal(0.0, 1.0, n) * (prog ** 2.1)
        shimmer = bandpass(noise, 1200.0, 8200.0) * 0.45
        sub = lowpass(noise, 650.0) * (1.0 - 0.5 * prog) * 0.25
        sig = (tone + shimmer + sub) * np.minimum((dur - t) / 0.025, 1.0)
        out = simple_reverb(np.column_stack([sig, sig * 0.96]), decay=0.35, wet=0.28)

    elif sfx_id == "editorial_title_pop":
        f = 520.0 + 760.0 * np.exp(-t * 95.0)
        pop = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 38.0) * 0.72
        click = highpass(rng.normal(0.0, 1.0, n) * np.exp(-t * 140.0), 2200.0) * 0.25
        sig = pop + click
        out = np.column_stack([sig, sig])

    elif sfx_id == "editorial_end_chime":
        env = np.exp(-t * 2.3) * np.minimum(t / 0.012, 1.0)
        # Warm Cmaj9 resolving chord tail
        freqs = (261.63, 329.63, 392.00, 493.88, 587.33)
        weights = (0.36, 0.28, 0.24, 0.16, 0.12)
        l_sig = np.zeros(n, dtype=np.float64)
        r_sig = np.zeros(n, dtype=np.float64)
        for idx_f, (freq, w) in enumerate(zip(freqs, weights)):
            delay = int(idx_f * 0.018 * SR)
            if delay < n:
                seg_t = t[: n - delay]
                l_sig[delay:] += np.sin(2 * np.pi * (freq * 0.999) * seg_t) * w
                r_sig[delay:] += np.sin(2 * np.pi * (freq * 1.001) * seg_t) * w
        out = simple_reverb(np.column_stack([l_sig * env, r_sig * env]), decay=0.42, wet=0.34)

    elif sfx_id == "editorial_shutter_snap":
        snap1 = bandpass(rng.normal(0.0, 1.0, n), 1600.0, 7200.0) * np.exp(-t * 135.0) * 0.8
        d_idx = int(0.038 * SR)
        snap2 = np.zeros(n, dtype=np.float64)
        if d_idx < n:
            lt = t[: n - d_idx]
            snap2[d_idx:] = bandpass(rng.normal(0.0, 1.0, len(lt)), 1900.0, 6500.0) * np.exp(-lt * 150.0) * 0.55
        sig = soft_saturate(snap1 + snap2, 1.4)
        out = np.column_stack([sig, sig])

    elif sfx_id == "cinematic_sub_drop":
        # Smooth sweep from 55 Hz -> 28 Hz with transient punch
        freq = 28.0 + 27.0 * np.exp(-t * 2.4)
        sub = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 2.2)
        punch = np.sin(2 * np.pi * (60.0 + 95.0 * np.exp(-t * 32.0)) * t) * np.exp(-t * 16.0) * 0.42
        air = lowpass(rng.normal(0.0, 1.0, n) * np.exp(-t * 12.0), 420.0) * 0.25
        sig = soft_saturate(sub * 0.85 + punch + air, 1.55)
        out = np.column_stack([sig, sig])

    elif sfx_id == "cinematic_metallic_hit":
        ratios = (1.0, 1.47, 2.09, 2.86, 3.74)
        metal = np.zeros(n, dtype=np.float64)
        for r_idx, ratio in enumerate(ratios):
            metal += np.sin(2 * np.pi * (185.0 * ratio) * t) * np.exp(-t * (2.6 + 0.9 * r_idx)) * (0.42 / (1.0 + 0.4 * r_idx))
        clang = bandpass(rng.normal(0.0, 1.0, n), 1400.0, 6800.0) * np.exp(-t * 18.0) * 0.45
        sub = np.sin(2 * np.pi * (55.0 + 80.0 * np.exp(-t * 24.0)) * t) * np.exp(-t * 6.5) * 0.65
        out = simple_reverb(np.column_stack([metal + clang + sub, (metal * 0.95) + clang + sub]), decay=0.45, wet=0.35)

    elif sfx_id == "cinematic_reverse_cymbal":
        prog = t / dur
        swell_env = (prog ** 3.2) * np.minimum((dur - t) / 0.02, 1.0)
        noise = rng.normal(0.0, 1.0, n)
        cym = bandpass(noise, 2600.0, 11500.0) * 0.6 + bandpass(noise, 800.0, 2600.0) * 0.35
        shimmer = np.sin(2 * np.pi * 4200.0 * t) * 0.06 + np.sin(2 * np.pi * 5850.0 * t) * 0.04
        sig = (cym + shimmer) * swell_env
        out = simple_reverb(np.column_stack([sig, sig * 0.94]), decay=0.38, wet=0.32)

    elif sfx_id == "cinematic_tension_pulse":
        env = np.sin(np.pi * (t / dur)) ** 1.3
        p1 = np.sin(2 * np.pi * 62.0 * t) * (0.65 + 0.35 * np.sin(2 * np.pi * 6.0 * t))
        p2 = bandpass(rng.normal(0.0, 1.0, n), 300.0, 1400.0) * 0.25
        sig = soft_saturate((p1 + p2) * env, 1.45)
        out = simple_reverb(np.column_stack([sig, sig * 0.97]), decay=0.36, wet=0.25)

    elif sfx_id == "creator_vine_boom":
        # Punchy low-end boom: sharp click transient + 115->38Hz pitch drop + saturated warmth
        freq = 38.0 + 78.0 * np.exp(-t * 22.0)
        body = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 3.1)
        harmonic = np.sin(2 * np.pi * np.cumsum(freq * 2.0) / SR) * np.exp(-t * 6.0) * 0.28
        transient = lowpass(rng.normal(0.0, 1.0, n) * np.exp(-t * 48.0), 1800.0) * 0.55
        sig = soft_saturate(body * 0.95 + harmonic + transient, 2.05)
        out = simple_reverb(np.column_stack([sig, sig]), decay=0.28, wet=0.16)

    elif sfx_id == "creator_record_scratch":
        # Rapid FM vinyl-chirp forward/back scratch
        mod = 16.0 * np.sin(2 * np.pi * 7.5 * t) * np.exp(-t * 2.5)
        chirp = np.sin(2 * np.pi * (520.0 * t + 0.14 * np.sin(2 * np.pi * 11.0 * t) + mod * 0.04))
        grit = bandpass(rng.normal(0.0, 1.0, n), 900.0, 4800.0) * 0.55
        env = np.sin(np.pi * (t / dur)) ** 0.85 * (0.55 + 0.45 * np.abs(np.sin(2 * np.pi * 8.0 * t)))
        sig = soft_saturate(bandpass(chirp * 0.6 + grit, 450.0, 5200.0) * env, 1.65)
        out = np.column_stack([sig, sig * 0.95])

    elif sfx_id == "creator_cartoon_boing":
        # Elastic bouncing pitch oscillation
        bounce = 240.0 + 180.0 * np.sin(2 * np.pi * 13.0 * t) * np.exp(-t * 3.8) + 220.0 * t
        sig = (
            np.sin(2 * np.pi * np.cumsum(bounce) / SR) * 0.72
            + np.sin(4 * np.pi * np.cumsum(bounce) / SR) * 0.22
        ) * np.exp(-t * 3.2) * np.minimum(t / 0.004, 1.0)
        out = np.column_stack([sig, sig])

    elif sfx_id == "creator_cash_ding":
        latch = bandpass(rng.normal(0.0, 1.0, n), 1800.0, 6200.0) * np.exp(-t * 95.0) * 0.6
        d_idx = int(0.045 * SR)
        bell = np.zeros(n, dtype=np.float64)
        if d_idx < n:
            bt = t[: n - d_idx]
            bell[d_idx:] = (
                0.55 * np.sin(2 * np.pi * 1567.98 * bt)
                + 0.35 * np.sin(2 * np.pi * 2349.32 * bt)
                + 0.22 * np.sin(2 * np.pi * 3135.96 * bt)
            ) * np.exp(-bt * 4.2) * np.minimum(bt / 0.003, 1.0)
        sig = latch + bell
        out = simple_reverb(np.column_stack([sig, sig * 0.97]), decay=0.35, wet=0.25)

    elif sfx_id == "creator_dramatic_sting":
        # Two-hit "dun-DUN" dramatic comedic sting
        sig = np.zeros(n, dtype=np.float64)
        hits = ((0.0, 146.83, 0.22), (0.26, 130.81, 0.95))
        for start_s, root_f, decay_len in hits:
            s0 = int(start_s * SR)
            if s0 >= n:
                continue
            lt = t[: n - s0]
            env = np.exp(-lt / max(0.08, decay_len * 0.38)) * np.minimum(lt / 0.006, 1.0)
            brass = (
                0.60 * np.sin(2 * np.pi * root_f * lt)
                + 0.45 * np.sin(2 * np.pi * (root_f * 1.5) * lt)
                + 0.32 * np.sin(2 * np.pi * (root_f * 2.0) * lt)
                + 0.20 * np.sin(2 * np.pi * (root_f * 3.0) * lt)
            )
            sub = np.sin(2 * np.pi * (root_f * 0.5) * lt) * 0.55
            sig[s0:] += soft_saturate((brass + sub) * env, 1.7) * 0.75
        out = simple_reverb(np.column_stack([sig, sig * 0.96]), decay=0.38, wet=0.28)

    elif sfx_id == "creator_glitch_zap":
        # Digital glitch FM + stepped sample-hold zap
        step_hz = np.where((np.arange(n) // 360) % 2 == 0, 1480.0, 740.0) * np.exp(-t * 4.5) + 220.0
        tone = np.sign(np.sin(2 * np.pi * np.cumsum(step_hz) / SR)) * 0.42
        zap = bandpass(rng.normal(0.0, 1.0, n), 1600.0, 8800.0) * 0.48
        env = np.exp(-t * 7.5) * np.minimum(t / 0.002, 1.0)
        sig = (tone + zap) * env
        out = np.column_stack([sig, np.roll(sig, 18)])

    elif sfx_id == "creator_crowd_reaction":
        # Filtered multi-band stereo crowd gasp + light applause swell
        noise_l = rng.normal(0.0, 1.0, n)
        noise_r = rng.normal(0.0, 1.0, n)
        gasp_env = np.sin(np.pi * np.clip(t / dur, 0.0, 1.0)) ** 1.25
        mod = 0.78 + 0.22 * np.sin(2 * np.pi * 11.5 * t)
        l_sig = bandpass(noise_l, 420.0, 3600.0) * gasp_env * mod
        r_sig = bandpass(noise_r, 440.0, 3800.0) * gasp_env * (1.0 - 0.15 * np.sin(2 * np.pi * 9.0 * t))
        out = simple_reverb(np.column_stack([l_sig, r_sig]), decay=0.40, wet=0.32)

    else:
        from .sound_engine import synth_sfx

        out = synth_sfx(sfx_id, dur, velocity=vel)

    return trim_onset_and_normalize(out, SR, target_peak_db=-3.0)


def _synth_named_music_bed(bed_id: str) -> tuple[Any, dict[str, Any]]:
    """Synthesize a clean, seamless bar-aligned royalty-free music bed & beat grid."""
    import numpy as np
    from .sound_engine import highpass, lowpass, simple_reverb, soft_saturate, synth_music_bed

    spec = MUSIC_BED_SPECS[bed_id]
    bpm = float(spec["bpm"])
    root_hz = float(spec["root_hz"])
    bars = int(spec["bars"])
    beat_s = 60.0 / bpm
    duration_s = round(bars * 4.0 * beat_s, 4)
    n = int(round(duration_s * SR))
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(int(hashlib.sha256(bed_id.encode("utf-8")).hexdigest()[:8], 16))

    if bed_id == "cafe_lofi":
        sig = synth_music_bed(duration_s, "epiano_lofi", bpm=bpm, root_hz=root_hz)
        vinyl = bandpass_safe(rng.normal(0.0, 1.0, len(sig)), 1800.0, 6200.0) * 0.004
        sig[:, 0] += vinyl
        sig[:, 1] += vinyl * 0.85
    elif bed_id == "upbeat_commercial":
        chords = [
            [1.0, 1.25, 1.5, 2.0],
            [1.1225, 1.4142, 1.6818, 2.2449],
            [0.8909, 1.1225, 1.3348, 1.7818],
            [0.9439, 1.1892, 1.4142, 1.8877],
        ]
        sig = np.zeros((n, 2), dtype=np.float64)
        step_s = beat_s * 0.5
        steps = int(duration_s / step_s)
        for st in range(steps):
            s0 = int(round(st * step_s * SR))
            dur_n = min(int(0.28 * SR), n - s0)
            if dur_n <= 16:
                break
            lt = np.arange(dur_n, dtype=np.float64) / SR
            bar_idx = (st // 8) % len(chords)
            ratio = chords[bar_idx][st % 4]
            f = root_hz * 2.0 * ratio
            pluck = (np.sin(2 * np.pi * f * lt) + 0.3 * np.sin(4 * np.pi * f * lt)) * np.exp(-lt * 11.0) * np.minimum(lt / 0.004, 1.0)
            pan = 0.35 if st % 2 == 0 else 0.65
            sig[s0 : s0 + dur_n, 0] += pluck * 0.14 * (1.0 - pan * 0.35)
            sig[s0 : s0 + dur_n, 1] += pluck * 0.14 * (0.65 + pan * 0.35)
            if st % 2 == 0:
                kf = 48.0 + 70.0 * np.exp(-lt * 34.0)
                kick = np.sin(2 * np.pi * np.cumsum(kf) / SR) * np.exp(-lt * 15.0) * 0.18
                sig[s0 : s0 + dur_n, 0] += kick
                sig[s0 : s0 + dur_n, 1] += kick
        sig = simple_reverb(lowpass(sig, 4200.0, order=2), decay=0.25, wet=0.22)
    elif bed_id == "cinematic_warm":
        sig = synth_music_bed(duration_s, "warm_documentary", bpm=bpm, root_hz=root_hz)
    elif bed_id == "high_energy_pulse":
        sig = synth_music_bed(duration_s, "luxury_pulse", bpm=bpm, root_hz=root_hz)
    else:  # podcast_ambient
        chords = [
            [1.0, 1.5, 2.0],
            [0.8909, 1.3348, 1.7818],
            [0.7937, 1.1892, 1.5],
            [0.9439, 1.4142, 1.8877],
        ]
        bar_s = beat_s * 4.0
        sig = np.zeros((n, 2), dtype=np.float64)
        for b in range(bars):
            s0 = int(round(b * bar_s * SR))
            s1 = min(n, int(round((b + 1) * bar_s * SR)))
            if s1 <= s0:
                continue
            lt = np.arange(s1 - s0, dtype=np.float64) / SR
            env = np.minimum(lt / 0.5, 1.0) * np.minimum((lt[-1] - lt + 1e-4) / 0.5, 1.0)
            for ratio in chords[b % len(chords)]:
                f = root_hz * ratio
                sig[s0:s1, 0] += np.sin(2 * np.pi * (f * 0.999) * lt) * env * 0.07
                sig[s0:s1, 1] += np.sin(2 * np.pi * (f * 1.001) * lt) * env * 0.07
        sig = lowpass(highpass(sig, 90.0, order=2), 1150.0, order=2)

    # Seamless loop crossfade boundaries (15 ms) + normalize to -6 dBFS
    fade = min(int(0.015 * SR), n // 8)
    if fade > 1:
        sig[:fade] *= np.linspace(0.0, 1.0, fade)[:, None]
        sig[-fade:] *= np.linspace(1.0, 0.0, fade)[:, None]
    peak = float(np.max(np.abs(sig)))
    if peak > 1e-8:
        sig = soft_saturate(sig * (0.501 / peak), 1.05)

    beats = [round(i * beat_s, 4) for i in range(bars * 4)]
    downbeats = [round(i * 4.0 * beat_s, 4) for i in range(bars)]
    meta = {
        "asset_id": bed_id,
        "bpm": bpm,
        "root_hz": root_hz,
        "duration_s": duration_s,
        "beat_grid_s": beats,
        "downbeats_s": downbeats,
        "moods": list(spec["moods"]),
        "description": spec["description"],
        "license_tier": "COMMERCIAL_SAFE",
        "license": "CC0 / Procedural Studio Synth",
    }
    return sig, meta


def bandpass_safe(sig: Any, low_hz: float, high_hz: float) -> Any:
    from .sound_engine import bandpass

    return bandpass(sig, low_hz, high_hz, order=2)


def _download_kenney_zip(slug: str, dest_zip: Path, *, timeout_s: float = 15.0) -> bool:
    url = f"https://kenney.nl/assets/{slug}"
    try:
        html = urllib.request.urlopen(
            urllib.request.Request(url, headers={"User-Agent": "LeafRayStudio/1.0"}),
            timeout=timeout_s,
        ).read().decode("utf-8", "ignore")
        m = re.search(r"data-download-id=['\"]([^'\"]+)['\"]", html)
        if not m:
            return False
        fid = m.group(1)
        link_json = urllib.request.urlopen(
            urllib.request.Request(
                f"https://kenney.nl/download-link/{fid}",
                headers={"User-Agent": "LeafRayStudio/1.0", "Referer": url},
            ),
            timeout=timeout_s,
        ).read().decode("utf-8")
        dl_url = json.loads(link_json).get("url")
        if not dl_url:
            return False
        payload = urllib.request.urlopen(
            urllib.request.Request(dl_url, headers={"User-Agent": "LeafRayStudio/1.0"}),
            timeout=60.0,
        ).read()
        dest_zip.parent.mkdir(parents=True, exist_ok=True)
        dest_zip.write_bytes(payload)
        return True
    except Exception:
        return False


def _infer_cc0_tags(pack: str, stem: str) -> tuple[str, list[str]]:
    low = stem.lower()
    if any(k in low for k in ("punch", "metal", "soft", "wood", "glass", "impact", "bong")):
        return "impact", ["impact", "hit", pack]
    if any(k in low for k in ("click", "tick", "select", "switch", "toggle", "rollover", "scroll", "open", "close", "back")):
        return "ui_pop", ["ui", "click", "pop", pack]
    if any(k in low for k in ("glitch", "zap", "scratch")):
        return "glitch", ["glitch", "zap", "creator", pack]
    if any(k in low for k in ("confirmation", "powerup", "threetone", "twotone", "jingles", "pluck", "maximize")):
        return "chime", ["chime", "ding", "sting", pack]
    if any(k in low for k in ("highup", "highdown", "drop")):
        return "transition", ["whoosh", "drop", pack]
    return "sfx", [pack]


def install_cc0_kenney_packs(
    assets_root: Path | str | None = None,
    *,
    allow_download: bool = True,
) -> list[dict[str, Any]]:
    """Convert curated Kenney CC0 audio files to 48 kHz 16-bit onset-trimmed WAVs."""
    root = resolve_assets_root(assets_root)
    cc0_dir = root / "sfx" / "cc0"
    cc0_dir.mkdir(parents=True, exist_ok=True)
    dl_dir = resolve_data_root() / "temp" / "kenney_dl"
    dl_dir.mkdir(parents=True, exist_ok=True)

    license_notice = root / "sfx" / "cc0" / "LICENSE_CC0.txt"
    if not license_notice.is_file():
        license_notice.write_text(
            "Kenney Audio Packs (Impact Sounds, Interface Sounds, UI Audio, Digital Audio, Music Jingles)\n"
            "License: Creative Commons Zero (CC0 1.0 Universal Public Domain)\n"
            "https://creativecommons.org/publicdomain/zero/1.0/\n"
            "Source: https://kenney.nl/assets\n",
            encoding="utf-8",
        )

    entries: list[dict[str, Any]] = []
    for slug, members in KENNEY_PACKS.items():
        zpath = dl_dir / f"{slug}.zip"
        if not zpath.is_file() and allow_download:
            _download_kenney_zip(slug, zpath)
        if not zpath.is_file():
            continue
        try:
            with zipfile.ZipFile(zpath) as zf:
                names = set(zf.namelist())
                for member in members:
                    if member not in names:
                        continue
                    stem = Path(member).stem
                    asset_id = f"cc0_{slug.replace('-', '_')}_{stem}"
                    dst_wav = cc0_dir / f"{asset_id}.wav"
                    if not dst_wav.is_file():
                        with tempfile.TemporaryDirectory(prefix="kcc0_", dir=str(dl_dir)) as td:
                            raw_ogg = Path(td) / Path(member).name
                            raw_ogg.write_bytes(zf.read(member))
                            convert_audio_to_48k_wav(raw_ogg, dst_wav, trim_onset=True, target_peak_db=-3.0)
                    role, tags = _infer_cc0_tags(slug, stem)
                    entries.append({
                        "asset_id": asset_id,
                        "name": stem,
                        "pack": slug,
                        "role": role,
                        "tags": tags,
                        "path": str(dst_wav),
                        "duration_s": _wave_duration_s(dst_wav),
                        "sample_rate": SR,
                        "channels": 2,
                        "sha256": sha256_file(dst_wav),
                        "size_bytes": dst_wav.stat().st_size,
                        "license_tier": "COMMERCIAL_SAFE",
                        "license": "CC0-1.0 (Kenney)",
                    })
        except Exception:
            continue
    return entries


def ensure_offline_sfx_and_beds(
    assets_root: Path | str | None = None,
    *,
    download_cc0: bool = True,
    force_regen_synth: bool = False,
) -> dict[str, Any]:
    """Ensure all studio synth SFX, 5 mood music beds, CC0 WAVs, and asset_catalog.json exist on D:."""
    root = resolve_assets_root(assets_root)
    cat = load_asset_catalog(root)

    # 1. Studio Procedural SFX
    synth_dir = root / "sfx" / "synth"
    synth_entries: list[dict[str, Any]] = []
    for sfx_id, spec in SYNTH_SFX_SPECS.items():
        wav_path = synth_dir / f"{sfx_id}.wav"
        if force_regen_synth or not wav_path.is_file():
            sig = synthesize_studio_sfx(sfx_id, spec["duration_s"])
            write_pcm16_wav(wav_path, sig, SR)
        synth_entries.append({
            "asset_id": sfx_id,
            "pack": spec["pack"],
            "role": spec["role"],
            "tags": list(spec["tags"]),
            "path": str(wav_path),
            "duration_s": _wave_duration_s(wav_path),
            "sample_rate": SR,
            "channels": 2,
            "sha256": sha256_file(wav_path),
            "size_bytes": wav_path.stat().st_size,
            "license_tier": "COMMERCIAL_SAFE",
            "license": "CC0 / Procedural Studio Synth",
        })

    # 2. Offline Mood Music Beds (5 beds)
    beds_dir = root / "music_beds"
    bed_entries: list[dict[str, Any]] = []
    for bed_id, spec in MUSIC_BED_SPECS.items():
        wav_path = beds_dir / f"{bed_id}.wav"
        if force_regen_synth or not wav_path.is_file():
            sig, meta = _synth_named_music_bed(bed_id)
            write_pcm16_wav(wav_path, sig, SR)
        else:
            beat_s = 60.0 / float(spec["bpm"])
            bars = int(spec["bars"])
            dur_s = _wave_duration_s(wav_path)
            meta = {
                "asset_id": bed_id,
                "bpm": float(spec["bpm"]),
                "root_hz": float(spec["root_hz"]),
                "duration_s": dur_s,
                "beat_grid_s": [round(i * beat_s, 4) for i in range(bars * 4)],
                "downbeats_s": [round(i * 4.0 * beat_s, 4) for i in range(bars)],
                "moods": list(spec["moods"]),
                "description": spec["description"],
                "license_tier": "COMMERCIAL_SAFE",
                "license": "CC0 / Procedural Studio Synth",
            }
        bed_entries.append({
            **meta,
            "path": str(wav_path),
            "sample_rate": SR,
            "channels": 2,
            "sha256": sha256_file(wav_path),
            "size_bytes": wav_path.stat().st_size,
        })

    # 3. Real CC0 Kenney SFX
    cc0_entries = install_cc0_kenney_packs(root, allow_download=download_cc0)
    if not cc0_entries and (root / "sfx" / "cc0").is_dir():
        for wav in sorted((root / "sfx" / "cc0").glob("*.wav")):
            role, tags = _infer_cc0_tags("cc0", wav.stem)
            cc0_entries.append({
                "asset_id": wav.stem,
                "name": wav.stem,
                "pack": "kenney_cc0",
                "role": role,
                "tags": tags,
                "path": str(wav),
                "duration_s": _wave_duration_s(wav),
                "sample_rate": SR,
                "channels": 2,
                "sha256": sha256_file(wav),
                "size_bytes": wav.stat().st_size,
                "license_tier": "COMMERCIAL_SAFE",
                "license": "CC0-1.0 (Kenney)",
            })

    cat["sfx_synth"] = synth_entries
    cat["sfx_cc0"] = cc0_entries
    cat["music_beds"] = bed_entries
    cat["user_music"] = scan_user_music(root)
    save_asset_catalog(cat, root)
    return cat


def select_sfx_for_pack(
    pack: str,
    role: str,
    *,
    assets_root: Path | str | None = None,
) -> dict[str, Any] | None:
    """Resolve the best matching offline SFX entry for a given pack & role."""
    if pack == "off":
        return None
    root = resolve_assets_root(assets_root)
    cat = load_asset_catalog(root)
    synth_map = {e["asset_id"]: e for e in cat.get("sfx_synth") or [] if Path(e.get("path", "")).is_file()}
    cc0_list = [e for e in cat.get("sfx_cc0") or [] if Path(e.get("path", "")).is_file()]

    target_id = PACK_ROLE_TO_SYNTH.get(pack, PACK_ROLE_TO_SYNTH["editorial"]).get(role)
    if target_id and target_id in synth_map:
        return synth_map[target_id]

    # Try matching CC0 item by role
    cc0_role_map = {
        "title_pop": "ui_pop",
        "impact": "impact",
        "meme_boom": "impact",
        "meme_zap": "glitch",
        "meme_scratch": "glitch",
        "meme_ding": "chime",
        "end_chime": "chime",
        "cut_whoosh": "transition",
    }
    wanted_cc0 = cc0_role_map.get(role, role)
    for item in cc0_list:
        if item.get("role") == wanted_cc0:
            return item

    if target_id:
        return {"asset_id": target_id, "path": str(root / "sfx" / "synth" / f"{target_id}.wav"), "license_tier": "COMMERCIAL_SAFE"}
    return None


def select_music_bed(
    mood_or_niche: str = "",
    *,
    mode: str = "auto_cc0",
    custom_path: str | None = None,
    assets_root: Path | str | None = None,
) -> dict[str, Any] | None:
    """Select an offline CC0 music bed (or custom track) matching mood/niche/template."""
    if mode == "off":
        return None
    if mode == "custom" and custom_path:
        p = Path(custom_path)
        if p.is_file():
            return {
                "asset_id": f"custom_{p.stem}",
                "path": str(p),
                "bpm": 108.0,
                "license_tier": "CREATOR_MEME",
                "source": "custom",
            }
    root = resolve_assets_root(assets_root)
    cat = load_asset_catalog(root)
    beds = [b for b in (cat.get("music_beds") or []) if Path(b.get("path", "")).is_file()]
    if not beds:
        # Check files directly
        for bed_id, spec in MUSIC_BED_SPECS.items():
            cand = root / "music_beds" / f"{bed_id}.wav"
            if cand.is_file():
                beds.append({"asset_id": bed_id, "path": str(cand), **spec, "license_tier": "COMMERCIAL_SAFE"})
    if not beds:
        return None

    q = (mood_or_niche or "").lower()
    best = beds[0]
    best_score = -1
    for b in beds:
        score = sum(2 for tag in b.get("moods", []) if tag in q)
        if b.get("asset_id", "") in q:
            score += 3
        if score > best_score:
            best_score = score
            best = b
    if best_score <= 0:
        for b in beds:
            if b.get("asset_id") == "upbeat_commercial":
                return b
    return best


def load_sfx_audio(
    asset_id: str,
    *,
    assets_root: Path | str | None = None,
    target_sr: int = SR,
) -> tuple[Any, dict[str, Any]] | None:
    """Load an SFX WAV from catalog/synth/user vault as 48 kHz float64 stereo array."""
    import numpy as np
    import soundfile as sf

    root = resolve_assets_root(assets_root)
    cat = load_asset_catalog(root)
    entry: dict[str, Any] | None = None
    for bucket in ("sfx_synth", "sfx_cc0", "bollywood_sounds", "user_memes"):
        for item in cat.get(bucket) or []:
            if item.get("asset_id") == asset_id:
                entry = item
                break
        if entry:
            break

    cand_paths: list[Path] = []
    if entry and entry.get("path"):
        cand_paths.append(Path(entry["path"]))
    cand_paths.extend([
        root / "sfx" / "synth" / f"{asset_id}.wav",
        root / "sfx" / "cc0" / f"{asset_id}.wav",
        root / "bollywood_memes_cache" / "audio" / f"{asset_id}.wav",
        root / "user_memes" / "sfx" / f"{asset_id}.wav",
    ])
    if os.path.isfile(asset_id):
        cand_paths.insert(0, Path(asset_id))

    for p in cand_paths:
        if p.is_file():
            try:
                data, file_sr = sf.read(str(p), always_2d=True, dtype="float64")
            except Exception:
                tmp_wav = resolve_data_root() / "temp" / f"sfx_dec_{abs(hash(str(p))) % 100000}.wav"
                convert_audio_to_48k_wav(p, tmp_wav, trim_onset=True)
                data, file_sr = sf.read(str(tmp_wav), always_2d=True, dtype="float64")
            if data.shape[1] == 1:
                data = np.repeat(data, 2, axis=1)
            elif data.shape[1] > 2:
                data = data[:, :2]
            if file_sr != target_sr and len(data) > 1:
                from scipy.signal import resample_poly

                g = math.gcd(int(file_sr), int(target_sr))
                data = resample_poly(data, target_sr // g, int(file_sr) // g, axis=0)
            return data, (entry or {"asset_id": asset_id, "path": str(p), "license_tier": "COMMERCIAL_SAFE"})

    if asset_id in SYNTH_SFX_SPECS:
        sig = synthesize_studio_sfx(asset_id)
        return sig, {"asset_id": asset_id, "license_tier": "COMMERCIAL_SAFE"}
    return None
