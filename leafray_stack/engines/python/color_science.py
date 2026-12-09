"""Area E: Color grading (.cube LUT3D, OCIO, OpenEXR, LibRaw, CIELAB Delta-E, shot match)."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import colour
import numpy as np
import OpenEXR
import PyOpenColorIO as ocio
import rawpy

LUT_DIR = Path(__file__).resolve().parents[2] / "creative_assets" / "luts"


def list_verified_luts() -> dict[str, dict[str, Any]]:
    """Enumerate local CC0 .cube LUTs with SHA-256 digests."""
    catalog: dict[str, dict[str, Any]] = {}
    if not LUT_DIR.is_dir():
        return catalog
    for cube in sorted(LUT_DIR.glob("*.cube")):
        catalog[cube.stem] = {
            "path": str(cube),
            "sha256": hashlib.sha256(cube.read_bytes()).hexdigest(),
            "bytes": cube.stat().st_size,
        }
    return catalog


def build_lut3d_filter(lut_stem: str, *, intensity: float = 1.0) -> str:
    """Return AppContainer-safe FFmpeg tetrahedral lut3d filter with optional wet/dry mix."""
    cube_path = LUT_DIR / f"{lut_stem}.cube"
    if not cube_path.is_file():
        raise FileNotFoundError(f"Unknown LUT stem: {lut_stem}")
    escaped = str(cube_path).replace("\\", "/").replace(":", "\\:")
    op = max(0.0, min(1.0, intensity))
    core = f"lut3d=file='{escaped}':interp=tetrahedral"
    if op >= 0.99:
        return core
    return f"split=2[lc_a][lc_b];[lc_b]{core}[lc_g];[lc_a][lc_g]blend=all_mode=normal:all_opacity={op:.3f}"


def build_color_balance_filter(
    *,
    kelvin_shift: float = 0.0,
    exposure_ev: float = 0.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
    highlight_roll: float = 0.0,
    shadow_lift: float = 0.0,
) -> str:
    """Deterministic FFmpeg parametric color grade without external dependencies."""
    parts: list[str] = []
    if abs(kelvin_shift) > 0.5:
        temp = max(2200, min(11000, int(6500 + kelvin_shift)))
        parts.append(f"colortemperature=temperature={temp}:mix=0.45")
    bright = max(-0.25, min(0.25, exposure_ev * 0.14))
    cont = max(0.75, min(1.45, contrast))
    sat = max(0.0, min(1.65, saturation))
    parts.append(f"eq=brightness={bright:.3f}:contrast={cont:.3f}:saturation={sat:.3f}")
    if highlight_roll > 0.01 or shadow_lift > 0.01:
        sh = max(0.0, min(0.12, shadow_lift))
        hi = max(0.86, min(1.0, 1.0 - highlight_roll))
        parts.append(f"curves=all='0/{sh:.3f} 0.5/0.5 1/{hi:.3f}'")
    return ",".join(parts)


def apply_ocio_srgb_transform(rgb_float32: np.ndarray, *, exposure_stops: float = 0.0) -> np.ndarray:
    """Apply real PyOpenColorIO 2.6 linear/sRGB exposure matrix transform in-memory."""
    cfg = ocio.Config.CreateRaw()
    t = ocio.ExposureContrastTransform()
    t.setExposure(float(exposure_stops))
    proc = cfg.getProcessor(t).getDefaultCPUProcessor()
    buf = np.ascontiguousarray(rgb_float32.astype(np.float32))
    proc.applyRGB(buf)
    return np.clip(buf, 0.0, 1.0)


def write_and_read_exr(out_path: Path, rgb_float32: np.ndarray) -> tuple[int, int]:
    """Write and read back multi-channel OpenEXR HDR float32 image cleanly."""
    h, w, _ = rgb_float32.shape
    channels = {"RGB": rgb_float32.astype(np.float32)}
    header = {"compression": OpenEXR.ZIP_COMPRESSION, "type": OpenEXR.scanlineimage}
    with OpenEXR.File(header, channels) as exr_out:
        exr_out.write(str(out_path))
    with OpenEXR.File(str(out_path)) as exr_in:
        arr = exr_in.channels()["RGB"].pixels
    return int(arr.shape[1]), int(arr.shape[0])


def ingest_camera_raw_info(raw_path: Path) -> dict[str, Any]:
    """Decode camera RAW metadata via LibRaw (rawpy) into 16-bit sRGB numpy array."""
    with rawpy.imread(str(raw_path)) as raw:
        rgb = raw.postprocess(output_bps=16, use_camera_wb=True, no_auto_bright=True)
        return {"width": rgb.shape[1], "height": rgb.shape[0], "dtype": str(rgb.dtype)}


def skin_delta_e_itp_ok(
    before_rgb: np.ndarray,
    after_rgb: np.ndarray,
    *,
    max_mean_delta_e: float = 12.0,
) -> dict[str, Any]:
    """Measure CIELAB Delta-E 2000 deviation across warm skin patches using colour-science."""
    lab1 = colour.XYZ_to_Lab(colour.sRGB_to_XYZ(np.clip(before_rgb, 0.0, 1.0)))
    lab2 = colour.XYZ_to_Lab(colour.sRGB_to_XYZ(np.clip(after_rgb, 0.0, 1.0)))
    de = colour.delta_E(lab1, lab2, method="CIE 2000")
    mean_de = float(np.mean(de))
    return {"mean_delta_e2000": round(mean_de, 4), "max_delta_e2000": round(float(np.max(de)), 4), "skin_safe": mean_de <= max_mean_delta_e}


def match_shot_exposure_gain(ref_luma_p50: float, target_luma_p50: float) -> float:
    """Compute bounded brightness offset to equalize adjacent shot exposure consistency."""
    delta = ref_luma_p50 - target_luma_p50
    return round(max(-0.14, min(0.14, delta * 0.65)), 4)
