"""TransNetV2 neural shot-boundary & gradual transition detector with PySceneDetect fallback."""

from __future__ import annotations

import gc
from pathlib import Path
from typing import Any

import cv2
import numpy as np


def detect_shot_boundaries_neural(
    video_path: str | Path,
    *,
    threshold: float = 0.45,
    max_frames: int = 3600,
    min_avail_mb: int = 1024,
) -> dict[str, Any]:
    """Return shot boundary timestamps (seconds) using TransNetV2 PyTorch on CPU, falling back cleanly."""
    vpath = Path(video_path)
    if not vpath.is_file():
        return {"provider": "none", "boundaries_s": [], "shot_ranges_s": []}

    cap = cv2.VideoCapture(str(vpath))
    if not cap.isOpened():
        return {"provider": "open_failed", "boundaries_s": [], "shot_ranges_s": []}
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
    if fps <= 0.0 or fps > 240.0:
        fps = 24.0

    # Fast RAM guard before loading TransNetV2 weights into PyTorch
    can_torch = True
    try:
        from leafray_worker.resources import available_memory_bytes

        if available_memory_bytes() < int(min_avail_mb) * (1024 * 1024):
            can_torch = False
    except Exception:
        pass

    frames_rgb: list[np.ndarray] = []
    diffs: list[float] = []
    prev_tiny: np.ndarray | None = None
    try:
        while len(frames_rgb) < max_frames:
            ok, frm = cap.read()
            if not ok or frm is None:
                break
            tiny = cv2.resize(frm, (48, 27), interpolation=cv2.INTER_AREA)
            frames_rgb.append(cv2.cvtColor(tiny, cv2.COLOR_BGR2RGB))
            if prev_tiny is not None:
                diffs.append(float(np.mean(np.abs(tiny.astype(np.float32) - prev_tiny.astype(np.float32)))))
            prev_tiny = tiny
    finally:
        cap.release()

    if len(frames_rgb) < 4:
        return {"provider": "too_short", "boundaries_s": [], "shot_ranges_s": [[0.0, round(len(frames_rgb) / fps, 3)]]}

    boundaries_s: list[float] = []
    provider = "opencv_diff_fallback"
    if can_torch and len(frames_rgb) >= 8:
        model = None
        try:
            from leafray_stack.runtime_paths import configure_runtime_paths

            configure_runtime_paths()
            import torch
            from transnetv2_pytorch import TransNetV2

            model = TransNetV2()
            model.eval()
            arr = np.asarray(frames_rgb, dtype=np.uint8)[None, ...]  # (1, T, 27, 48, 3)
            with torch.no_grad():
                tensor = torch.from_numpy(arr)
                out = model(tensor)
                logits = out[0] if isinstance(out, tuple) else out
                probs = torch.sigmoid(logits).squeeze().cpu().numpy()
            if probs.ndim == 0:
                probs = np.array([float(probs)])
            last_t = -1.0
            for idx, prob in enumerate(probs.tolist()):
                if float(prob) >= threshold:
                    t_s = round(idx / fps, 3)
                    if t_s - last_t >= 0.45 and t_s > 0.25:
                        boundaries_s.append(t_s)
                        last_t = t_s
            provider = "transnetv2_pytorch"
        except Exception:
            boundaries_s = []
        finally:
            del model
            gc.collect()

    if provider != "transnetv2_pytorch" and diffs:
        arr_d = np.asarray(diffs, dtype=np.float32)
        hi = max(24.0, float(np.mean(arr_d) + 3.0 * np.std(arr_d)))
        last_t = -1.0
        for idx, dval in enumerate(diffs, start=1):
            if dval >= hi:
                t_s = round(idx / fps, 3)
                if t_s - last_t >= 0.45:
                    boundaries_s.append(t_s)
                    last_t = t_s

    dur = round(len(frames_rgb) / fps, 3)
    pts = [0.0] + [b for b in boundaries_s if 0.25 < b < dur - 0.25] + [dur]
    shot_ranges = [[round(pts[i], 3), round(pts[i + 1], 3)] for i in range(len(pts) - 1) if pts[i + 1] > pts[i]]
    return {
        "provider": provider,
        "boundaries_s": boundaries_s,
        "shot_ranges_s": shot_ranges,
        "frame_count": len(frames_rgb),
        "fps": round(fps, 3),
    }
