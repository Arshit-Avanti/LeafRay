"""Deterministic procedural generator for LeafRay AG-02 3D LUTs (.cube) and CC0 studio WAV audio assets."""

from __future__ import annotations

import hashlib
import json
import math
import wave
from pathlib import Path
from typing import Callable

import numpy as np


STACK_ROOT = Path(__file__).resolve().parent.parent
LUT_DIR = STACK_ROOT / "creative_assets" / "luts"
AUDIO_DIR = STACK_ROOT / "creative_assets" / "audio"
SHADER_DIR = STACK_ROOT / "creative_assets" / "shaders"
MANIFEST_PATH = STACK_ROOT / "manifests" / "creative_assets_manifest.json"


def _luma(rgb: np.ndarray) -> np.ndarray:
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def _smooth_scurve(x: np.ndarray, strength: float) -> np.ndarray:
    # Balanced S-curve around midtone 0.5 with soft shoulder & toe roll-off
    curved = x + strength * (x * (1.0 - x) * (x - 0.5)) * 4.0
    return np.clip(curved, 0.0, 1.0)


def _skin_mask(rgb: np.ndarray) -> np.ndarray:
    # Protect natural warm red/orange skin hues (hue around 10..42 deg, moderate saturation)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    maxc = np.maximum(np.maximum(r, g), b)
    minc = np.minimum(np.minimum(r, g), b)
    sat = (maxc - minc) / (maxc + 1e-6)
    warm = np.clip((r - b) * 1.8, 0.0, 1.0) * np.clip((r - g * 0.85) * 2.5, 0.0, 1.0)
    return np.clip(warm * np.exp(-((sat - 0.35) ** 2) / 0.12), 0.0, 1.0)[..., None]


def _apply_grade(
    rgb: np.ndarray,
    *,
    contrast: float = 0.0,
    warmth: float = 0.0,
    tint: float = 0.0,
    saturation: float = 1.0,
    shadow_lift: float = 0.0,
    highlight_roll: float = 0.0,
    skin_protect: float = 0.75,
) -> np.ndarray:
    orig = rgb.copy()
    out = _smooth_scurve(rgb, contrast)

    # Soft lifted blacks (editorial fade without clipping shadows)
    if shadow_lift != 0.0:
        out = out + shadow_lift * np.exp(-3.5 * _luma(out)[..., None]) * (1.0 - out)

    # Gentle highlight roll-off
    if highlight_roll != 0.0:
        hi = np.clip((_luma(out) - 0.72) / 0.28, 0.0, 1.0)[..., None]
        out = out - highlight_roll * hi * (out - 0.88)

    # Color balance (warmth shifts R+/B-; tint shifts G/M)
    luma = _luma(out)[..., None]
    mid_weight = 4.0 * luma * (1.0 - luma)
    shift = np.stack(
        [
            warmth * 0.075 - tint * 0.025,
            tint * 0.04,
            -warmth * 0.075 - tint * 0.025,
        ],
        axis=-1,
    )
    out = out + shift * (0.45 + 0.55 * mid_weight)

    # Saturation adjustment around Rec.709 luminance
    l_after = _luma(out)[..., None]
    out = l_after + (out - l_after) * saturation

    # Skin-tone preservation blend
    if skin_protect > 0.0:
        sm = _skin_mask(orig) * skin_protect
        out = out * (1.0 - sm) + _smooth_scurve(orig, contrast * 0.45) * sm

    return np.clip(out, 0.0, 1.0)


LUT_SPECS: list[dict] = [
    {
        "id": "lut.natural_cinematic_v1",
        "title": "LeafRay Natural Cinematic",
        "niche": "Cinematic / General",
        "skin_safe": True,
        "guidance": "Balanced midtone contrast, soft highlight roll-off, neutral natural skin preservation.",
        "avoid": "Avoid on clinical medical footage needing strict diagnostic white accuracy.",
        "params": dict(contrast=0.14, warmth=0.06, tint=-0.02, saturation=1.04, shadow_lift=0.02, highlight_roll=0.10, skin_protect=0.85),
    },
    {
        "id": "lut.luxury_warm_editorial_v1",
        "title": "LeafRay Luxury Gold Editorial",
        "niche": "Luxury / Fashion / Jewelry",
        "skin_safe": True,
        "guidance": "Rich shadow separation, subtle golden midtones, cream highlight roll-off, protected skin.",
        "avoid": "Avoid on budget flash-sale promos or cool industrial tech.",
        "params": dict(contrast=0.18, warmth=0.12, tint=-0.04, saturation=0.96, shadow_lift=0.015, highlight_roll=0.14, skin_protect=0.85),
    },
    {
        "id": "lut.restaurant_appetizing_v1",
        "title": "LeafRay Culinary Appetizing Warmth",
        "niche": "Restaurant & Food / Cafe",
        "skin_safe": True,
        "guidance": "Boosts warm crust/caramel clarity, avoids sickly green casts, preserves fresh herb saturation.",
        "avoid": "Avoid pushing greens toward cyan/teal which makes food look unappetizing.",
        "params": dict(contrast=0.12, warmth=0.14, tint=-0.03, saturation=1.10, shadow_lift=0.01, highlight_roll=0.08, skin_protect=0.70),
    },
    {
        "id": "lut.documentary_neutral_archive_v1",
        "title": "LeafRay Documentary Truthful",
        "niche": "Documentary / Journalism",
        "skin_safe": True,
        "guidance": "Ultra-restrained tone curve preserving archival reality and accurate skin/environment hues.",
        "avoid": "Do not swap for stylized teal-orange grades on factual documentaries.",
        "params": dict(contrast=0.06, warmth=0.01, tint=0.0, saturation=0.98, shadow_lift=0.01, highlight_roll=0.06, skin_protect=0.92),
    },
    {
        "id": "lut.fashion_soft_film_v1",
        "title": "LeafRay Fashion Editorial Fade",
        "niche": "Fashion / Lifestyle",
        "skin_safe": True,
        "guidance": "Slightly lifted silver-gelatin shadows with controlled garment color fidelity.",
        "avoid": "Avoid heavy saturation boost on neon fabrics.",
        "params": dict(contrast=0.10, warmth=0.04, tint=-0.05, saturation=0.92, shadow_lift=0.045, highlight_roll=0.12, skin_protect=0.90),
    },
    {
        "id": "lut.travel_golden_hour_v1",
        "title": "LeafRay Travel Sunlit Vista",
        "niche": "Travel & Culture / Real Estate Exterior",
        "skin_safe": True,
        "guidance": "Crisp sky dynamic range, gentle golden sunlight warmth, pleasing foliage balance.",
        "avoid": "Avoid over-warming indoor overcast interiors.",
        "params": dict(contrast=0.15, warmth=0.11, tint=-0.01, saturation=1.09, shadow_lift=0.01, highlight_roll=0.11, skin_protect=0.80),
    },
    {
        "id": "lut.automotive_steel_crisp_v1",
        "title": "LeafRay Automotive Crisp Steel",
        "niche": "Automotive / Tech Hardware",
        "skin_safe": True,
        "guidance": "Cool specular precision on chrome/paint with punchy road blacks.",
        "avoid": "Avoid using unmasked cool shift on close-up portraits.",
        "params": dict(contrast=0.22, warmth=-0.09, tint=0.02, saturation=1.03, shadow_lift=0.0, highlight_roll=0.07, skin_protect=0.82),
    },
    {
        "id": "lut.fitness_kinetic_punch_v1",
        "title": "LeafRay Fitness Dynamic Punch",
        "niche": "Fitness & Sports",
        "skin_safe": True,
        "guidance": "Energetic micro-contrast and crisp athletic clarity with skin tone guard.",
        "avoid": "Keep skin_protect enabled to avoid harsh red sweat hues.",
        "params": dict(contrast=0.24, warmth=0.03, tint=0.0, saturation=1.08, shadow_lift=0.0, highlight_roll=0.06, skin_protect=0.88),
    },
    {
        "id": "lut.corporate_clean_studio_v1",
        "title": "LeafRay Corporate Clean Balanced",
        "niche": "Corporate / SaaS / B2B",
        "skin_safe": True,
        "guidance": "Neutral crisp studio balance tailored for office lighting, screens, and brand logos.",
        "avoid": "Avoid heavy film fade that softens UI text contrast.",
        "params": dict(contrast=0.09, warmth=-0.02, tint=0.01, saturation=1.02, shadow_lift=0.0, highlight_roll=0.05, skin_protect=0.90),
    },
    {
        "id": "lut.educational_legible_v1",
        "title": "LeafRay Educational Clarity",
        "niche": "Educational / Tutorial / Podcast",
        "skin_safe": True,
        "guidance": "Neutral daylight clarity prioritizing speaker eye contact and whiteboard/screen legibility.",
        "avoid": "Do not lower highlights aggressively on bright slides.",
        "params": dict(contrast=0.07, warmth=0.0, tint=0.0, saturation=1.01, shadow_lift=0.015, highlight_roll=0.03, skin_protect=0.92),
    },
    {
        "id": "lut.personal_brand_warmth_v1",
        "title": "LeafRay Creator Flattering Warmth",
        "niche": "Personal Branding / Talking Head",
        "skin_safe": True,
        "guidance": "Flattering neutral-warm key light roll-off keeping skin healthy and inviting.",
        "avoid": "Avoid green/cyan shadow cast.",
        "params": dict(contrast=0.11, warmth=0.07, tint=-0.04, saturation=1.03, shadow_lift=0.02, highlight_roll=0.09, skin_protect=0.95),
    },
    {
        "id": "lut.product_true_color_v1",
        "title": "LeafRay E-Commerce True Product",
        "niche": "Commercial Ads / E-Commerce",
        "skin_safe": True,
        "guidance": "Neutral gamma & clean brightness preserving exact advertised product SKU colors.",
        "avoid": "Never apply creative color casts when color fidelity of merchandise matters.",
        "params": dict(contrast=0.08, warmth=0.0, tint=0.0, saturation=1.02, shadow_lift=0.0, highlight_roll=0.04, skin_protect=0.90),
    },
    {
        "id": "lut.high_energy_vivid_v1",
        "title": "LeafRay High-Energy Modern Pop",
        "niche": "Viral Shorts / High-Energy Motion",
        "skin_safe": True,
        "guidance": "Saturated mobile-screen pop built for 9:16 social retention without blown whites.",
        "avoid": "Avoid stacking atop already heavily graded footage.",
        "params": dict(contrast=0.20, warmth=0.05, tint=-0.02, saturation=1.14, shadow_lift=0.0, highlight_roll=0.09, skin_protect=0.88),
    },
]


def write_cube_lut(path: Path, title: str, size: int = 17, **params: float) -> str:
    # Adobe .cube 3D LUT ordering: R varies fastest, then G, then B.
    axis = np.linspace(0.0, 1.0, size, dtype=np.float64)
    b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")
    grid = np.stack([r, g, b], axis=-1).reshape(-1, 3)
    graded = _apply_grade(grid, **params)

    lines = [
        f'TITLE "{title}"',
        "# Generated procedurally by LeafRay AG-02 (CC0-1.0 / MIT)",
        f"LUT_3D_SIZE {size}",
        "DOMAIN_MIN 0.0 0.0 0.0",
        "DOMAIN_MAX 1.0 1.0 1.0",
    ]
    for row in graded:
        lines.append(f"{row[0]:.6f} {row[1]:.6f} {row[2]:.6f}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_wav(path: Path, stereo: np.ndarray, sample_rate: int = 48000) -> dict:
    peak = float(np.max(np.abs(stereo))) if stereo.size else 0.0
    if peak > 0.89:
        stereo = stereo * (0.89 / peak)
        peak = 0.89
    rms = float(np.sqrt(np.mean(stereo ** 2))) if stereo.size else 0.0
    pcm = np.clip(np.round(stereo * 32767.0), -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return {
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "duration_s": round(stereo.shape[0] / sample_rate, 3),
        "sample_rate": sample_rate,
        "peak_dbfs": round(20.0 * math.log10(max(peak, 1e-6)), 2),
        "rms_dbfs": round(20.0 * math.log10(max(rms, 1e-6)), 2),
    }


def _gen_sfx(sr: int = 48000) -> list[dict]:
    rng = np.random.default_rng(20261208)
    entries = []

    def add(sfx_id: str, fname: str, use_case: str, arr: np.ndarray) -> None:
        meta = _write_wav(AUDIO_DIR / fname, arr, sr)
        entries.append({"asset_id": sfx_id, "file": f"creative_assets/audio/{fname}", "use_case": use_case, "license": "CC0-1.0 (Procedural LeafRay)", **meta})

    # 1. Clean Whoosh Short (0.45 s) — whip-pan / card transition
    t = np.linspace(0, 0.45, int(sr * 0.45), endpoint=False)
    env = np.sin(np.pi * (t / 0.45)) ** 1.6
    noise = rng.normal(0, 1, t.size)
    # Time-varying resonant sweep via smoothed cumsum difference + modulated sine body
    body = np.sin(2 * np.pi * (140 + 480 * np.sin(np.pi * t / 0.45)) * t) * 0.25
    lp = np.convolve(noise, np.hanning(31) / np.sum(np.hanning(31)), mode="same")
    stereo_w = np.stack([(lp * 0.55 + body) * env * (0.95 - 0.15 * np.cos(t * 9)), (lp * 0.55 + body) * env * (0.95 + 0.15 * np.cos(t * 9))], axis=1)
    add("sfx.whoosh_clean_045s", "whoosh_clean_045s.wav", "Whip-pan, kinetic card entrance, and short-form hook cut", stereo_w)

    # 2. Sub Impact Boom (0.90 s) — product hero reveal / title slam
    t = np.linspace(0, 0.90, int(sr * 0.90), endpoint=False)
    freq = 125.0 * np.exp(-t * 9.5) + 42.0
    phase = 2 * np.pi * np.cumsum(freq) / sr
    sub = np.sin(phase) * np.exp(-t * 4.2) * np.minimum(1.0, t / 0.008)
    click = np.sin(2 * np.pi * 1200 * t) * np.exp(-t * 85.0) * 0.25
    s = (sub * 0.78 + click)
    add("sfx.sub_impact_090s", "sub_impact_090s.wav", "Product hero reveal, headline beat drop, scene opening anchor", np.stack([s, s], axis=1))

    # 3. Kinetic Riser (1.80 s) — anticipation build into cut/drop
    t = np.linspace(0, 1.80, int(sr * 1.80), endpoint=False)
    f_sweep = 160.0 * (2.0 ** (t * 1.7))
    ph = 2 * np.pi * np.cumsum(f_sweep) / sr
    pad = (np.sin(ph) + 0.35 * np.sin(ph * 1.5)) * ((t / 1.80) ** 2.2) * np.clip((1.80 - t) / 0.025, 0.0, 1.0)
    air = np.convolve(rng.normal(0, 1, t.size), np.hanning(19) / np.sum(np.hanning(19)), mode="same") * 0.22 * ((t / 1.80) ** 2.6)
    add("sfx.kinetic_riser_180s", "kinetic_riser_180s.wav", "Pre-drop build leading into reveal or transition cut", np.stack([(pad + air) * 0.52, (pad - air * 0.8) * 0.52], axis=1))

    # 4. Crisp Callout Chime (0.65 s) — infographic / educational / UI highlight
    t = np.linspace(0, 0.65, int(sr * 0.65), endpoint=False)
    chime = (0.6 * np.sin(2 * np.pi * 880 * t) + 0.3 * np.sin(2 * np.pi * 1320 * t) + 0.15 * np.sin(2 * np.pi * 1760 * t)) * np.exp(-t * 7.5) * np.minimum(1.0, t / 0.005)
    add("sfx.callout_chime_065s", "callout_chime_065s.wav", "Educational label reveal, metric badge, subtle notification", np.stack([chime * 0.6, chime * 0.55], axis=1))

    # 5. Soft Pop Tactile (0.14 s) — caption word emphasis / bullet pop
    t = np.linspace(0, 0.14, int(sr * 0.14), endpoint=False)
    ph = 2 * np.pi * np.cumsum(380.0 + 420.0 * np.exp(-t * 55.0)) / sr
    pop = np.sin(ph) * np.exp(-t * 38.0) * np.minimum(1.0, t / 0.002)
    add("sfx.tactile_pop_014s", "tactile_pop_014s.wav", "Animated bullet list or kinetic caption emphasis pop", np.stack([pop * 0.65, pop * 0.65], axis=1))

    # 6. Warm Atmospheric Bed (6.0 s loopable subtle chord) — documentary/podcast under-bed
    t = np.linspace(0, 6.0, int(sr * 6.0), endpoint=False)
    fade = np.minimum(1.0, np.minimum(t / 0.35, (6.0 - t) / 0.35))
    bed_l = (0.35 * np.sin(2 * np.pi * 110.0 * t) + 0.25 * np.sin(2 * np.pi * 165.0 * t) + 0.18 * np.sin(2 * np.pi * 246.94 * t)) * fade * (0.85 + 0.15 * np.sin(2 * np.pi * 0.333 * t))
    bed_r = (0.35 * np.sin(2 * np.pi * 110.0 * t) + 0.25 * np.sin(2 * np.pi * 165.0 * t + 0.4) + 0.18 * np.sin(2 * np.pi * 220.0 * t)) * fade * (0.85 - 0.15 * np.sin(2 * np.pi * 0.333 * t))
    add("bed.warm_ambient_600s", "warm_ambient_600s.wav", "Loopable warm harmonic background bed suitable for ducked dialogue mixes", np.stack([bed_l * 0.35, bed_r * 0.35], axis=1))

    return entries


def main() -> None:
    LUT_DIR.mkdir(parents=True, exist_ok=True)
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)

    lut_assets = []
    for spec in LUT_SPECS:
        fname = spec["id"].split(".")[1] + ".cube"
        fpath = LUT_DIR / fname
        sha = write_cube_lut(fpath, spec["title"], size=17, **spec["params"])
        lut_assets.append({
            "asset_id": spec["id"],
            "title": spec["title"],
            "file": f"creative_assets/luts/{fname}",
            "format": "Adobe .cube 3D LUT (17x17x17)",
            "input_colorspace": "Rec.709 / sRGB SDR",
            "skin_tone_preserved": spec["skin_safe"],
            "target_niches": spec["niche"],
            "guidance": spec["guidance"],
            "avoid": spec["avoid"],
            "license": "CC0-1.0 (Procedural LeafRay)",
            "commercial_use": True,
            "sha256": sha,
        })

    audio_assets = _gen_sfx()
    shader_assets = []
    for p in sorted(SHADER_DIR.glob("*.glsl")):
        shader_assets.append({
            "asset_id": f"shader.{p.stem}",
            "file": f"creative_assets/shaders/{p.name}",
            "license": "MIT (LeafRay Original)",
            "commercial_use": True,
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        })

    manifest = {
        "schema_version": "1.0",
        "generated_by": "leafray_stack/scripts/build_creative_assets.py",
        "zero_cost_compliance": True,
        "third_party_copyrighted_media": False,
        "counts": {
            "luts": len(lut_assets),
            "audio_sfx_beds": len(audio_assets),
            "glsl_shaders": len(shader_assets),
        },
        "luts": lut_assets,
        "audio": audio_assets,
        "shaders": shader_assets,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"BUILT luts={len(lut_assets)} audio={len(audio_assets)} shaders={len(shader_assets)}")


if __name__ == "__main__":
    main()
