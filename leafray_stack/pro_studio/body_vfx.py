"""LEAFRAY Pro Studio — Phase 3 Velocity-Triggered Body VFX, Matte Confidence & Impact Envelopes.

Provides:
- Pose velocity peak-action window selector (fixing late trailing callouts)
- Restrained 6-effect body library (max 1 primary body FX + 1 atmospheric layer per shot)
- Matte confidence scoring (Temporal IoU + RGB edge alignment + fg_area sanity)
- Bounded decay envelopes for trauma shake / chromatic split / flash / bloom
- Real highlight/shadow ambient color sampling.
"""

from __future__ import annotations

from collections import deque
import math
from typing import Any, Optional, Sequence

import cv2
import numpy as np

from .camera_rig import OneEuroFilter2D

BODY_FX_PRIMARY = (
    "none",
    "key_light_rim_wrap",
    "ghost_motion_trail",
    "contour_outline",
    "subject_spotlight",
    "joint_callout_leader",
    "freeze_cutout_pop",
)

BODY_FX_ATMOSPHERIC = (
    "none",
    "atmospheric_particles",
    "volumetric_shafts",
    "anamorphic_streak",
)


def enforce_body_fx_cap(
    primary_list: Sequence[str] | str | None,
    atmospheric_list: Sequence[str] | str | None = None,
) -> tuple[str, str]:
    """Enforce hard cap: at most 1 primary body FX + 1 subtle atmospheric layer per shot."""
    def _pick(items: Sequence[str] | str | None, allowed: tuple[str, ...]) -> str:
        if items is None:
            return "none"
        seq = [items] if isinstance(items, str) else list(items)
        for item in seq:
            cand = str(item or "none").strip()
            if cand != "none" and cand in allowed:
                return cand
        return "none"

    return _pick(primary_list, BODY_FX_PRIMARY), _pick(atmospheric_list, BODY_FX_ATMOSPHERIC)


def smooth_ema_series(values: Sequence[float], window: int = 3) -> list[float]:
    """Apply a 3-frame exponential moving average to a scalar curve."""
    if not values:
        return []
    alpha = 2.0 / (max(1, int(window)) + 1.0)
    out = [float(values[0])]
    for v in values[1:]:
        out.append(alpha * float(v) + (1.0 - alpha) * out[-1])
    return out


def select_peak_action_window(
    velocity_curve: Sequence[dict[str, Any]],
    duration_s: float,
    *,
    min_dur_s: float = 0.8,
    max_dur_s: float = 3.5,
    trailing_fraction: float = 0.15,
    trailing_penalty: float = 0.28,
) -> dict[str, Any]:
    """Select the highest-energy contiguous action window (0.8-3.5s where v >= p65),
    penalizing the final 15% trailing frames unless a genuine velocity maximum occurs there.
    """
    dur = max(0.2, float(duration_s))
    if not velocity_curve:
        s0 = round(dur * 0.20, 3)
        s1 = round(min(dur, s0 + min(max_dur_s, max(min_dur_s, dur * 0.45))), 3)
        return {
            "start_s": s0,
            "end_s": s1,
            "peak_t_s": round(0.5 * (s0 + s1), 3),
            "peak_velocity": 0.0,
            "p65_threshold": 0.0,
            "penalized_trailing": False,
        }

    pts = sorted(velocity_curve, key=lambda item: float(item.get("t", 0.0)))
    times = [float(p.get("t", 0.0)) for p in pts]
    raw_v = [float(p.get("v", 0.0)) for p in pts]
    smoothed = smooth_ema_series(raw_v, window=3)

    cutoff_t = dur * (1.0 - max(0.0, min(0.4, trailing_fraction)))
    non_trail_max = max((v for t, v in zip(times, smoothed) if t < cutoff_t), default=0.0)
    trail_max = max((v for t, v in zip(times, smoothed) if t >= cutoff_t), default=0.0)
    genuine_trail_peak = trail_max > max(non_trail_max * 1.12, 1e-4)

    scored = []
    penalized_trailing = False
    for t, v in zip(times, smoothed):
        if t >= cutoff_t and not genuine_trail_peak:
            scored.append(v * (1.0 - trailing_penalty))
            penalized_trailing = True
        else:
            scored.append(v)

    p65 = float(np.percentile(scored, 65)) if scored else 0.0
    # Find contiguous runs >= p65
    runs: list[tuple[int, int, float]] = []
    i = 0
    n = len(scored)
    while i < n:
        if scored[i] >= p65 and scored[i] > 1e-6:
            j = i
            energy = scored[i]
            while j + 1 < n and scored[j + 1] >= p65:
                j += 1
                energy += scored[j]
            runs.append((i, j, energy))
            i = j + 1
        else:
            i += 1

    if not runs:
        best_idx = int(np.argmax(scored)) if scored else 0
        peak_t = times[best_idx] if times else dur * 0.5
        half = min(max_dur_s, max(min_dur_s, dur * 0.4)) * 0.5
        start_s = max(0.0, min(dur - min(dur, min_dur_s), peak_t - half))
        end_s = min(dur, max(start_s + min(dur, min_dur_s), peak_t + half))
        return {
            "start_s": round(start_s, 3),
            "end_s": round(end_s, 3),
            "peak_t_s": round(peak_t, 3),
            "peak_velocity": round(float(smoothed[best_idx]) if smoothed else 0.0, 4),
            "p65_threshold": round(p65, 4),
            "penalized_trailing": penalized_trailing,
        }

    # Pick highest integrated-energy contiguous burst
    bi, bj, _ = max(runs, key=lambda r: (r[2], r[1] - r[0]))
    peak_local_idx = max(range(bi, bj + 1), key=lambda k: scored[k])
    peak_t = times[peak_local_idx]
    start_s = times[bi]
    end_s = times[bj]
    dt_est = max(0.12, (times[-1] - times[0]) / max(1, len(times) - 1)) if len(times) > 1 else 0.25
    end_s = min(dur, end_s + dt_est * 0.5)

    span = end_s - start_s
    target_min = min(dur, min_dur_s)
    if span < target_min:
        pad = 0.5 * (target_min - span)
        start_s = max(0.0, start_s - pad)
        end_s = min(dur, start_s + target_min)
        start_s = max(0.0, end_s - target_min)
    elif span > max_dur_s:
        half = 0.5 * max_dur_s
        start_s = max(start_s, min(end_s - max_dur_s, peak_t - half))
        end_s = min(dur, start_s + max_dur_s)

    return {
        "start_s": round(start_s, 3),
        "end_s": round(end_s, 3),
        "peak_t_s": round(peak_t, 3),
        "peak_velocity": round(float(smoothed[peak_local_idx]), 4),
        "p65_threshold": round(p65, 4),
        "penalized_trailing": penalized_trailing,
    }


def score_matte_frame(
    mask_f32: np.ndarray,
    bgr_u8: np.ndarray,
    prev_mask_f32: Optional[np.ndarray] = None,
) -> dict[str, float]:
    """Compute matte confidence from temporal IoU, RGB edge alignment, and fg area sanity."""
    h, w = bgr_u8.shape[:2]
    m = mask_f32.astype(np.float32)
    if m.shape[0] != h or m.shape[1] != w:
        m = cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR)
    sw, sh = min(320, w), max(36, round(min(320, w) * h / max(1, w)))
    ms = cv2.resize(m, (sw, sh), interpolation=cv2.INTER_AREA) if (w > sw or h > sh) else m
    bs = cv2.resize(bgr_u8, (sw, sh), interpolation=cv2.INTER_AREA) if (w > sw or h > sh) else bgr_u8

    bin_cur = ms > 0.5
    fg_area = float(np.mean(bin_cur))
    if 0.03 <= fg_area <= 0.85:
        area_score = 1.0
    elif fg_area < 0.03:
        area_score = max(0.0, fg_area / 0.03)
    else:
        area_score = max(0.0, (1.0 - fg_area) / 0.15)

    # Temporal IoU
    if prev_mask_f32 is not None:
        pm = prev_mask_f32.astype(np.float32)
        pms = cv2.resize(pm, (sw, sh), interpolation=cv2.INTER_AREA) if pm.shape[:2] != (sh, sw) else pm
        bin_prev = pms > 0.5
        inter = int(np.sum(bin_cur & bin_prev))
        union = int(np.sum(bin_cur | bin_prev))
        temporal_iou = (inter / union) if union > 0 else 1.0
    else:
        temporal_iou = 1.0

    # Edge alignment between alpha gradient and RGB Sobel gradient
    agx = cv2.Sobel(ms, cv2.CV_32F, 1, 0, ksize=3)
    agy = cv2.Sobel(ms, cv2.CV_32F, 0, 1, ksize=3)
    amag = np.sqrt(agx * agx + agy * agy)
    alpha_edges = amag > 0.16

    gray = cv2.cvtColor(bs, cv2.COLOR_BGR2GRAY).astype(np.float32)
    igx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    igy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    imag = np.sqrt(igx * igx + igy * igy)
    img_thresh = max(14.0, float(np.percentile(imag, 65)))
    img_edges = cv2.dilate((imag >= img_thresh).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0

    n_alpha_edges = int(np.sum(alpha_edges))
    if n_alpha_edges < 8:
        edge_align = 0.25 if fg_area >= 0.03 else 0.0
    else:
        edge_align = float(np.sum(alpha_edges & img_edges)) / n_alpha_edges

    confidence = (0.45 * edge_align) + (0.35 * temporal_iou) + (0.20 * area_score)
    return {
        "confidence": round(float(max(0.0, min(1.0, confidence))), 4),
        "temporal_iou": round(float(max(0.0, min(1.0, temporal_iou))), 4),
        "edge_alignment": round(float(max(0.0, min(1.0, edge_align))), 4),
        "fg_area": round(float(fg_area), 4),
    }


def evaluate_matte_stability(
    frame_scores: Sequence[dict[str, float]],
    *,
    min_confidence: float = 0.62,
    min_temporal_iou: float = 0.78,
) -> dict[str, Any]:
    """Summarize shot-level matte stability and determine whether foreground fallback is needed."""
    if not frame_scores:
        return {
            "stable": False,
            "matte_confidence": 0.0,
            "matte_temporal_iou": 0.0,
            "matte_fallback_reason": "no_matte_samples",
        }
    med_conf = float(np.median([s["confidence"] for s in frame_scores]))
    med_iou = float(np.median([s["temporal_iou"] for s in frame_scores]))
    med_area = float(np.median([s["fg_area"] for s in frame_scores]))
    reason = None
    if med_area < 0.03 or med_area > 0.85:
        reason = "area_out_of_bounds"
    elif med_iou < min_temporal_iou:
        reason = "low_temporal_iou"
    elif med_conf < min_confidence:
        reason = "low_matte_confidence"
    return {
        "stable": reason is None,
        "matte_confidence": round(med_conf, 4),
        "matte_temporal_iou": round(med_iou, 4),
        "matte_fallback_reason": reason,
    }


def sample_ambient_colors(bgr_u8: np.ndarray) -> dict[str, tuple[float, float, float]]:
    """Sample real highlight and shadow BGR colors from the frame rather than hardcoded RGB."""
    h, w = bgr_u8.shape[:2]
    sw, sh = max(32, min(160, w // 6)), max(18, min(90, h // 6))
    small = cv2.resize(bgr_u8, (sw, sh), interpolation=cv2.INTER_AREA).astype(np.float32)
    luma = 0.0722 * small[:, :, 0] + 0.7152 * small[:, :, 1] + 0.2126 * small[:, :, 2]
    flat = small.reshape(-1, 3)
    lflat = luma.reshape(-1)
    hi_mask = lflat >= float(np.percentile(lflat, 82))
    lo_mask = lflat <= float(np.percentile(lflat, 22))
    hi_bgr = tuple(float(v) for v in np.median(flat[hi_mask], axis=0)) if np.any(hi_mask) else (210.0, 215.0, 225.0)
    lo_bgr = tuple(float(v) for v in np.median(flat[lo_mask], axis=0)) if np.any(lo_mask) else (22.0, 24.0, 28.0)
    return {"highlight_bgr": hi_bgr, "shadow_bgr": lo_bgr}


def impact_decay_envelope(
    local_t: float,
    peak_t: float,
    *,
    duration_s: float = 0.32,
    decay_rate: float = 9.5,
) -> float:
    """Bounded impact envelope returning exact 0.0 outside [peak_t, peak_t + duration_s]."""
    dur = max(0.15, min(0.45, float(duration_s)))
    dt = float(local_t) - float(peak_t)
    if dt < 0.0 or dt > dur:
        return 0.0
    # Smooth tail taper so envelope drops cleanly to exact 0.0 at dt == dur
    tail = 1.0 - (dt / dur) ** 3
    return float(max(0.0, min(1.0, math.exp(-dt * decay_rate) * tail)))


# ---------------------------------------------------------------------------
# Restrained 6-Effect Body VFX Library
# ---------------------------------------------------------------------------

def apply_key_light_rim_wrap_bgr(
    bgr_u8: np.ndarray,
    fg_mask: np.ndarray,
    *,
    strength: float = 0.35,
    color_bgr: Optional[tuple[float, float, float]] = None,
) -> np.ndarray:
    """Detect brightest frame edge from luma histogram and wrap directional rim along that side."""
    if fg_mask is None or strength <= 0.01:
        return bgr_u8
    h, w = bgr_u8.shape[:2]
    gray = cv2.cvtColor(bgr_u8, cv2.COLOR_BGR2GRAY).astype(np.float32)
    band_x = max(8, w // 10)
    band_y = max(8, h // 10)
    edges_luma = {
        "left": float(np.percentile(gray[:, :band_x], 85)),
        "right": float(np.percentile(gray[:, -band_x:], 85)),
        "top": float(np.percentile(gray[:band_y, :], 85)),
        "bottom": float(np.percentile(gray[-band_y:, :], 85)),
    }
    brightest = max(edges_luma, key=edges_luma.get)
    grad_x = cv2.Sobel(fg_mask.astype(np.float32), cv2.CV_32F, 1, 0, ksize=3)
    grad_y = cv2.Sobel(fg_mask.astype(np.float32), cv2.CV_32F, 0, 1, ksize=3)
    # Mask interior-facing gradient along dominant key side
    if brightest == "right":
        dir_edge = np.clip(-grad_x, 0.0, 1.0)
    elif brightest == "left":
        dir_edge = np.clip(grad_x, 0.0, 1.0)
    elif brightest == "top":
        dir_edge = np.clip(grad_y, 0.0, 1.0)
    else:
        dir_edge = np.clip(-grad_y, 0.0, 1.0)

    # Restrict rim strictly near the foreground silhouette boundary
    ring = dir_edge * np.clip(fg_mask.astype(np.float32) * 2.0, 0.0, 1.0)
    ring = cv2.GaussianBlur(ring, (7, 7), 0)[:, :, None]
    rim_col = np.array(
        color_bgr if color_bgr is not None else sample_ambient_colors(bgr_u8)["highlight_bgr"],
        dtype=np.float32,
    ) * min(0.55, float(strength)) * 0.35
    out_f = bgr_u8.astype(np.float32)
    headroom = np.clip((252.0 - out_f) / 252.0, 0.1, 1.0)
    return np.clip(out_f + ring * rim_col[None, None, :] * headroom, 0.0, 255.0).astype(np.uint8)


class GhostMotionTrailBuffer:
    """Stores 2-3 delayed silhouette frames for burst-only translucent ghost trails."""

    def __init__(self, max_len: int = 3):
        self._buf: deque[tuple[np.ndarray, np.ndarray]] = deque(maxlen=max(2, int(max_len)))

    def clear(self) -> None:
        self._buf.clear()

    def apply(self, bgr_u8: np.ndarray, fg_mask: np.ndarray, *, in_burst: bool) -> np.ndarray:
        if not in_burst or fg_mask is None:
            self._buf.clear()
            return bgr_u8
        alphas = (0.35, 0.18, 0.08)
        out_f = bgr_u8.astype(np.float32)
        bg_only = 1.0 - np.clip(fg_mask.astype(np.float32), 0.0, 1.0)
        for idx, (hist_bgr, hist_mask) in enumerate(reversed(self._buf)):
            if idx >= len(alphas):
                break
            a = alphas[idx] * np.clip(hist_mask.astype(np.float32), 0.0, 1.0) * bg_only
            a3 = a[:, :, None]
            out_f = hist_bgr.astype(np.float32) * a3 + out_f * (1.0 - a3)
        self._buf.append((bgr_u8.copy(), fg_mask.astype(np.float32).copy()))
        return np.clip(out_f, 0.0, 255.0).astype(np.uint8)


def apply_contour_outline_bgr(
    bgr_u8: np.ndarray,
    fg_mask: np.ndarray,
    *,
    thickness_px: float = 2.0,
    color_bgr: tuple[float, float, float] = (100.0, 169.0, 224.0),
    opacity: float = 0.82,
) -> np.ndarray:
    """Single crisp antialiased silhouette stroke (1.5-2.5px) via morphological gradient."""
    if fg_mask is None or opacity <= 0.01:
        return bgr_u8
    px = max(1, min(3, int(round(thickness_px))))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * px + 1, 2 * px + 1))
    m_clean = cv2.GaussianBlur(np.clip(fg_mask.astype(np.float32), 0.0, 1.0), (3, 3), 0.7)
    dil = cv2.dilate(m_clean, k)
    ero = cv2.erode(m_clean, k)
    ring = np.clip((dil - ero) * 1.4, 0.0, 1.0)
    # Gaussian antialiasing prevents stair-stepping
    ring = cv2.GaussianBlur(ring, (3, 3), 0.65) * float(np.clip(opacity, 0.0, 1.0))
    col = np.array(color_bgr, dtype=np.float32)[None, None, :]
    r3 = ring[:, :, None]
    out_f = bgr_u8.astype(np.float32) * (1.0 - r3) + col * r3
    return np.clip(out_f, 0.0, 255.0).astype(np.uint8)


def apply_subject_spotlight_bgr(
    bgr_u8: np.ndarray,
    fg_mask: np.ndarray,
    *,
    dip_ev: float = -0.42,
    desat: float = 0.16,
) -> np.ndarray:
    """Background-only exposure dip (-0.30 to -0.55 EV) + subtle desat (-12% to -20%), foreground untouched."""
    if fg_mask is None:
        return bgr_u8
    ev = float(max(-0.55, min(-0.30, dip_ev)))
    ds = float(max(0.12, min(0.20, desat)))
    gain = 2.0 ** ev
    bg_f = bgr_u8.astype(np.float32) * gain
    gray = (0.0722 * bg_f[:, :, 0] + 0.7152 * bg_f[:, :, 1] + 0.2126 * bg_f[:, :, 2])[:, :, None]
    bg_desat = bg_f * (1.0 - ds) + gray * ds
    fg = np.clip(fg_mask.astype(np.float32), 0.0, 1.0)[:, :, None]
    out = bgr_u8.astype(np.float32) * fg + bg_desat * (1.0 - fg)
    return np.clip(out, 0.0, 255.0).astype(np.uint8)


def apply_joint_callout_leader_bgr(
    bgr_u8: np.ndarray,
    anchor_xy_norm: tuple[float, float],
    label: str,
    stat_text: str,
    *,
    safe_box_norm: Optional[tuple[float, float, float, float]] = None,
    smoother: Optional[OneEuroFilter2D] = None,
    t_s: float = 0.0,
    accent_bgr: tuple[int, int, int] = (100, 169, 224),
    surface_bgr: tuple[int, int, int] = (24, 19, 17),
) -> np.ndarray:
    """One-Euro smoothed thin 1.0-1.5px vector leader from active joint to a safe-zone stat tag."""
    h, w = bgr_u8.shape[:2]
    ax, ay = float(anchor_xy_norm[0]), float(anchor_xy_norm[1])
    if smoother is not None:
        ax, ay = smoother.filter(ax, ay, t_s)
    ax = max(0.05, min(0.95, ax))
    ay = max(0.05, min(0.95, ay))
    px, py = int(round(ax * w)), int(round(ay * h))

    if safe_box_norm is not None:
        bx1, by1, bx2, by2 = safe_box_norm
    elif ax < 0.55:
        bx1, by1, bx2, by2 = 0.64, 0.14, 0.90, 0.24
    else:
        bx1, by1, bx2, by2 = 0.08, 0.14, 0.34, 0.24

    rx1, ry1 = int(round(bx1 * w)), int(round(by1 * h))
    rx2, ry2 = int(round(bx2 * w)), int(round(by2 * h))
    target_x = rx1 if px < rx1 else (rx2 if px > rx2 else (rx1 + rx2) // 2)
    target_y = (ry1 + ry2) // 2
    elbow_x = int(round(0.5 * (px + target_x)))

    out = bgr_u8.copy()
    thick = 1 if max(w, h) < 900 else 2
    cv2.line(out, (px, py), (elbow_x, target_y), accent_bgr, thick, cv2.LINE_AA)
    cv2.line(out, (elbow_x, target_y), (target_x, target_y), accent_bgr, thick, cv2.LINE_AA)
    cv2.circle(out, (px, py), max(3, thick + 2), accent_bgr, -1, cv2.LINE_AA)

    tag_w = max(140, rx2 - rx1)
    tag_h = max(46, ry2 - ry1)
    tx0 = max(8, min(w - tag_w - 8, rx1))
    ty0 = max(8, min(h - tag_h - 8, ry1))
    overlay = out.copy()
    cv2.rectangle(overlay, (tx0, ty0), (tx0 + tag_w, ty0 + tag_h), surface_bgr, -1)
    cv2.addWeighted(overlay, 0.84, out, 0.16, 0.0, dst=out)
    cv2.rectangle(out, (tx0, ty0), (tx0 + tag_w, ty0 + tag_h), accent_bgr, 1, cv2.LINE_AA)
    cv2.putText(out, str(label or "JOINT")[:18].upper(), (tx0 + 10, ty0 + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.42, accent_bgr, 1, cv2.LINE_AA)
    cv2.putText(out, str(stat_text or "PEAK")[:16], (tx0 + 10, ty0 + tag_h - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.54, (240, 244, 248), 1, cv2.LINE_AA)
    return out


class FreezeCutoutPopState:
    """0.4-0.7s hero silhouette freeze with subtle overshoot (0.97 -> 1.02 -> 1.00) over softened bg."""

    def __init__(self, start_s: float, duration_s: float = 0.55):
        self.start_s = float(start_s)
        self.duration_s = max(0.40, min(0.70, float(duration_s)))
        self.frozen_bgr: Optional[np.ndarray] = None
        self.frozen_mask: Optional[np.ndarray] = None

    def active(self, local_t: float) -> bool:
        return self.start_s <= local_t <= (self.start_s + self.duration_s)

    def apply(self, bgr_u8: np.ndarray, fg_mask: np.ndarray, local_t: float) -> np.ndarray:
        if not self.active(local_t) or fg_mask is None:
            return bgr_u8
        if self.frozen_bgr is None:
            self.frozen_bgr = bgr_u8.copy()
            self.frozen_mask = np.clip(fg_mask.astype(np.float32), 0.0, 1.0).copy()
        u = max(0.0, min(1.0, (local_t - self.start_s) / max(1e-4, self.duration_s)))
        # Subtle scale overshoot 0.97 -> 1.02 -> 1.00
        if u < 0.35:
            p = u / 0.35
            scale = 0.97 + 0.05 * (1.0 - (1.0 - p) ** 2)
        else:
            p = (u - 0.35) / 0.65
            scale = 1.02 - 0.02 * (p * p * (3.0 - 2.0 * p))

        h, w = bgr_u8.shape[:2]
        bg_soft = cv2.GaussianBlur(bgr_u8, (0, 0), sigmaX=3.2, sigmaY=3.2).astype(np.float32) * 0.86
        mat = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), 0.0, scale)
        fg_scaled = cv2.warpAffine(self.frozen_bgr, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
        m_scaled = cv2.warpAffine(self.frozen_mask, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
        m3 = np.clip(m_scaled, 0.0, 1.0)[:, :, None]
        return np.clip(fg_scaled * m3 + bg_soft * (1.0 - m3), 0.0, 255.0).astype(np.uint8)
