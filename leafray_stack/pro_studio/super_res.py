"""LEAFRAY Pro Studio — Real-ESRGAN Super-Resolution & Detail Restoration Adapter.

Integrates xinntao/Real-ESRGAN (BSD-3-Clause) cleanly:
- Checks for operator-authorized weights/binary at D:\\LeafRayData\\models\\RealESRGAN_x4plus.pth
  or D:\\LeafRayData\\tools\\realesrgan\\realesrgan-ncnn-vulkan.exe.
- NEVER downloads AI model weights automatically without operator authorization
  (marks Real-ESRGAN AI weights as PENDING_AUTHORIZATION when absent).
- Provides a zero-download, real-time OpenCV Lanczos4 + Contrast Adaptive Sharpening (CAS)
  detail-preservation upscaler for low-res source clips.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import cv2
import numpy as np

REALESRGAN_MODEL_PATH = Path(r"D:\LeafRayData\models\RealESRGAN_x4plus.pth")
REALESRGAN_NCNN_EXE = Path(r"D:\LeafRayData\tools\realesrgan\realesrgan-ncnn-vulkan.exe")


def check_realesrgan_status() -> dict[str, Any]:
    weights_ok = REALESRGAN_MODEL_PATH.is_file()
    ncnn_ok = REALESRGAN_NCNN_EXE.is_file()
    authorized = os.environ.get("LEAFRAY_REALESRGAN_AUTHORIZED") == "1"
    return {
        "ai_weights_present": weights_ok or ncnn_ok,
        "operator_authorized": authorized,
        "status": "READY" if (weights_ok or ncnn_ok) and authorized else "PENDING_MODEL_AUTHORIZATION",
        "fallback_active": "lanczos4_cas_detail_restore",
        "expected_weights_path": str(REALESRGAN_MODEL_PATH),
    }


_CAS_KERNEL = np.ones((3, 3), dtype=np.uint8)
_CAS_HEADROOM_LUT = np.clip(
    np.minimum(np.arange(256, dtype=np.float32), 255.0 - np.arange(256, dtype=np.float32)) / 40.0,
    0.25, 1.0,
)
_CAS_CONTRAST_LUT = np.clip(np.arange(256, dtype=np.float32) / 64.0, 0.0, 1.0)


def apply_cas_sharpen(bgr_u8: np.ndarray, *, cas_strength: float = 0.24) -> np.ndarray:
    """Contrast Adaptive Sharpening (CAS) to preserve edge crispness on digital zoom/upscale without halo ringing."""
    strength = float(np.clip(cas_strength, 0.0, 0.85))
    if strength <= 0.01:
        return bgr_u8
    blur_u8 = cv2.GaussianBlur(bgr_u8, (0, 0), sigmaX=1.05)
    luma_u8 = cv2.cvtColor(bgr_u8, cv2.COLOR_BGR2GRAY)
    local_min = cv2.erode(luma_u8, _CAS_KERNEL)
    local_max = cv2.dilate(luma_u8, _CAS_KERNEL)
    diff_u8 = cv2.subtract(local_max, local_min)
    weight = strength * (0.45 + 0.55 * _CAS_CONTRAST_LUT[diff_u8]) * _CAS_HEADROOM_LUT[luma_u8]
    img_f = bgr_u8.astype(np.float32)
    detail = img_f - blur_u8.astype(np.float32)
    detail *= weight[:, :, None]
    img_f += detail
    np.clip(img_f, 0.0, 255.0, out=img_f)
    return img_f.astype(np.uint8)


def reframe_with_lanczos_cas(
    bgr_u8: np.ndarray,
    affine_m: np.ndarray,
    out_w: int,
    out_h: int,
    *,
    zoom_scale: float,
    effective_upscale: float | None = None,
    cas_strength: float = 0.24,
) -> np.ndarray:
    """Warp frame with Lanczos4 + Contrast Adaptive Sharpening whenever zoom > 1.10x or 4K ROI downscale."""
    eff = float(zoom_scale if effective_upscale is None else effective_upscale)
    native_downscale = bgr_u8.shape[1] > out_w and float(zoom_scale) > 1.10
    use_lanczos = float(zoom_scale) > 1.10 or eff > 1.10 or native_downscale
    interp = cv2.INTER_LANCZOS4 if use_lanczos else cv2.INTER_LINEAR
    warped = cv2.warpAffine(
        bgr_u8,
        affine_m,
        (out_w, out_h),
        flags=interp,
        borderMode=cv2.BORDER_REPLICATE,
    )
    if eff > 1.10 or float(zoom_scale) > 1.10:
        # Apply stronger CAS when upscaling past native resolution, mild crispness on >1.10x zoom or 4K ROI.
        applied_strength = cas_strength if eff > 1.10 else cas_strength * 0.55
        return apply_cas_sharpen(warped, cas_strength=applied_strength)
    return warped


def enhance_lowres_frame(bgr_u8: np.ndarray, target_w: int, target_h: int, *, cas_strength: float = 0.28) -> np.ndarray:
    """Restore edge crispness when upscaling sub-1080p raw footage without ringing or AI hallucination."""
    h, w = bgr_u8.shape[:2]
    if w == target_w and h == target_h:
        return bgr_u8
    scale = max(target_w / max(1, w), target_h / max(1, h))
    nw, nh = int(round(w * scale)), int(round(h * scale))
    interp = cv2.INTER_LANCZOS4 if scale > 1.05 else cv2.INTER_AREA
    resized = cv2.resize(bgr_u8, (nw, nh), interpolation=interp)
    x0 = max(0, (nw - target_w) // 2)
    y0 = max(0, (nh - target_h) // 2)
    cropped = resized[y0:y0 + target_h, x0:x0 + target_w]

    # Contrast Adaptive Sharpening (CAS) only when upscaling > 1.10x
    if scale > 1.10 and cas_strength > 0.01:
        return apply_cas_sharpen(cropped, cas_strength=cas_strength)
    return cropped
