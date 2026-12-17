"""Norfair Kalman multi-object & keypoint tracker wrapper preserving NumPy 2.x compatibility."""

from __future__ import annotations

from typing import Optional

import numpy as np


class NorfairPivotTracker:
    """Stable subject pivot & joint-anchor tracker across temporary occlusions via tryolabs/norfair."""

    def __init__(self, *, distance_threshold: float = 0.22, hit_counter_max: int = 8):
        self._tracker = None
        self._last_xy: Optional[tuple[float, float]] = None
        try:
            from norfair import Tracker

            self._tracker = Tracker(
                distance_function="euclidean",
                distance_threshold=float(distance_threshold),
                hit_counter_max=int(hit_counter_max),
                initialization_delay=0,
            )
            self.provider = "norfair"
        except Exception:
            self._tracker = None
            self.provider = "ema_fallback"

    def update(self, detections_norm: list[tuple[float, float]]) -> Optional[tuple[float, float]]:
        """Update Kalman filter with candidate normalized (x, y) points and return stabilized primary pivot."""
        if self._tracker is None:
            if not detections_norm:
                return self._last_xy
            nx, ny = detections_norm[0]
            if self._last_xy is None:
                self._last_xy = (float(nx), float(ny))
            else:
                self._last_xy = (0.72 * self._last_xy[0] + 0.28 * float(nx), 0.72 * self._last_xy[1] + 0.28 * float(ny))
            return self._last_xy

        from norfair import Detection

        nf_dets = [Detection(points=np.array([[float(x), float(y)]], dtype=np.float32)) for x, y in detections_norm]
        tracked = self._tracker.update(detections=nf_dets)
        if not tracked:
            return self._last_xy
        # Prefer earliest persistent track ID for temporal consistency
        best = min(tracked, key=lambda o: (o.id if o.id is not None else 999999))
        est = best.estimate[0]
        self._last_xy = (
            float(max(0.05, min(0.95, float(est[0])))),
            float(max(0.05, min(0.95, float(est[1])))),
        )
        return self._last_xy
