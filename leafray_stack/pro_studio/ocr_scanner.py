"""RapidOCR real-pixel text & watermark detection for editorial overlay collision avoidance."""

from __future__ import annotations

import gc
from threading import Lock
from typing import Any

import numpy as np

from .moment_selection import occupancy_boxes

_OCR_LOCK = Lock()
_OCR_ENGINE: Any = None
_OCR_UNAVAILABLE = False


def unload_ocr_engine() -> None:
    """Release cached RapidOCR ONNX sessions."""
    global _OCR_ENGINE
    with _OCR_LOCK:
        _OCR_ENGINE = None
    gc.collect()


def _get_ocr_engine() -> Any:
    global _OCR_ENGINE, _OCR_UNAVAILABLE
    if _OCR_UNAVAILABLE:
        return None
    with _OCR_LOCK:
        if _OCR_ENGINE is not None:
            return _OCR_ENGINE
        try:
            import logging

            from leafray_stack.runtime_paths import configure_runtime_paths

            configure_runtime_paths()
            logging.getLogger("RapidOCR").setLevel(logging.ERROR)
            from rapidocr import RapidOCR

            _OCR_ENGINE = RapidOCR()
            return _OCR_ENGINE
        except Exception:
            _OCR_UNAVAILABLE = True
            return None


def detect_baked_text_boxes(
    frame_bgr: np.ndarray,
    *,
    min_score: float = 0.48,
    include_heuristic_fallback: bool = True,
) -> list[list[float]]:
    """Return normalized [x1, y1, x2, y2] bounding boxes of baked-in source text/logos."""
    import cv2

    if frame_bgr is None or frame_bgr.size == 0:
        return []
    h, w = frame_bgr.shape[:2]
    if h < 16 or w < 16:
        return []

    boxes: list[list[float]] = []
    engine = _get_ocr_engine()
    if engine is not None:
        try:
            res = engine(frame_bgr)
            raw_boxes = getattr(res, "boxes", None)
            raw_scores = getattr(res, "scores", None)
            if raw_boxes is None and isinstance(res, tuple) and res:
                raw_boxes = [item[0] for item in (res[0] or []) if len(item) >= 2]
                raw_scores = [item[2] if len(item) > 2 else 1.0 for item in (res[0] or [])]
            if raw_boxes is not None:
                for idx, poly in enumerate(raw_boxes):
                    score = float(raw_scores[idx]) if raw_scores is not None and idx < len(raw_scores) else 1.0
                    if score < min_score:
                        continue
                    pts = np.asarray(poly, dtype=np.float32)
                    if pts.ndim != 2 or pts.shape[0] < 3:
                        continue
                    x1 = max(0.0, min(1.0, float(np.min(pts[:, 0])) / float(w)))
                    y1 = max(0.0, min(1.0, float(np.min(pts[:, 1])) / float(h)))
                    x2 = max(0.0, min(1.0, float(np.max(pts[:, 0])) / float(w)))
                    y2 = max(0.0, min(1.0, float(np.max(pts[:, 1])) / float(h)))
                    if x2 - x1 > 0.01 and y2 - y1 > 0.01:
                        boxes.append([round(x1, 4), round(y1, 4), round(x2, 4), round(y2, 4)])
        except Exception:
            pass

    if not boxes and include_heuristic_fallback:
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY) if frame_bgr.ndim == 3 else frame_bgr
        return occupancy_boxes(gray)
    return sorted(boxes)[:48]
