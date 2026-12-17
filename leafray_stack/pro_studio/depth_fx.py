"""Depth-Anything-V2-Small ONNX estimator for 2.5D parallax, shallow DOF bokeh, and occlusion masks."""

from __future__ import annotations

import gc
import os
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

DEFAULT_DEPTH_MODEL = Path(r"D:\LeafRayData\models\depth_anything_v2\model_quantized.onnx")
_IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


class DepthAnythingEstimator:
    """Lazy-loaded ONNX Depth-Anything-V2-Small estimator guarded for 16 GiB RAM laptops."""

    def __init__(self, model_path: Optional[str | Path] = None, *, min_avail_mb: int = 1024):
        self.model_path = Path(model_path) if model_path else DEFAULT_DEPTH_MODEL
        self.session = None
        self._input_name = ""
        if not self.model_path.is_file():
            return
        if os.environ.get("LEAFRAY_DEPTH_AUTHORIZED", "1") != "1":
            return
        try:
            from leafray_worker.resources import available_memory_bytes

            if available_memory_bytes() < int(min_avail_mb) * (1024 * 1024):
                return
        except Exception:
            pass
        try:
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 4
            self.session = ort.InferenceSession(str(self.model_path), sess_options=opts, providers=["CPUExecutionProvider"])
            self._input_name = self.session.get_inputs()[0].name
        except Exception:
            self.session = None

    @property
    def is_available(self) -> bool:
        return self.session is not None

    def estimate_depth(self, bgr_u8: np.ndarray, *, infer_size: int = 280) -> np.ndarray:
        """Return normalized inverse depth in [0.0, 1.0] (1.0 = nearest foreground)."""
        h, w = bgr_u8.shape[:2]
        if self.session is None or h < 16 or w < 16:
            # Smooth vertical gradient heuristic fallback when ONNX unavailable
            yy = np.linspace(0.15, 0.85, h, dtype=np.float32)[:, None]
            return np.broadcast_to(yy, (h, w)).copy()

        # Depth-Anything-V2 requires dims divisible by patch size 14
        side = max(140, (int(infer_size) // 14) * 14)
        rgb = cv2.cvtColor(cv2.resize(bgr_u8, (side, side), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        norm = (rgb - _IMAGENET_MEAN) / _IMAGENET_STD
        blob = np.transpose(norm, (2, 0, 1))[None, :, :, :].astype(np.float32)
        pred = np.squeeze(self.session.run(None, {self._input_name: blob})[0]).astype(np.float32)
        dmin, dmax = float(np.min(pred)), float(np.max(pred))
        if dmax - dmin > 1e-6:
            pred = (pred - dmin) / (dmax - dmin)
        else:
            pred = np.full_like(pred, 0.5)
        if pred.shape[:2] != (h, w):
            pred = cv2.resize(pred, (w, h), interpolation=cv2.INTER_LINEAR)
        return np.clip(pred, 0.0, 1.0)

    def close(self) -> None:
        self.session = None
        gc.collect()


def apply_depth_bokeh_and_parallax_bgr(
    bgr_u8: np.ndarray,
    depth_norm: np.ndarray,
    *,
    bokeh_strength: float = 0.35,
    parallax_px: float = 6.0,
    phase: float = 0.0,
) -> np.ndarray:
    """Apply subtle 2.5D depth-weighted parallax shift and shallow-DOF background soften."""
    h, w = bgr_u8.shape[:2]
    d = np.clip(depth_norm.astype(np.float32), 0.0, 1.0)
    if d.shape[:2] != (h, w):
        d = cv2.resize(d, (w, h), interpolation=cv2.INTER_LINEAR)

    work = bgr_u8
    if abs(float(parallax_px)) > 0.25:
        import math

        shift_scale = float(parallax_px) * math.sin(float(phase))
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        map_x = np.clip(xx - (d - 0.5) * shift_scale, 0.0, float(w - 1))
        work = cv2.remap(work, map_x, yy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    if bokeh_strength > 0.02:
        blur_bg = cv2.GaussianBlur(work, (0, 0), sigmaX=2.2 + 3.5 * float(bokeh_strength))
        bg_weight = np.clip((0.58 - d) / 0.45, 0.0, 1.0) * float(np.clip(bokeh_strength, 0.0, 0.85))
        w3 = bg_weight[:, :, None]
        work = np.clip(work.astype(np.float32) * (1.0 - w3) + blur_bg.astype(np.float32) * w3, 0.0, 255.0).astype(np.uint8)
    return work
