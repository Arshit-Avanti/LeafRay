"""LEAFRAY Pro Studio — Phase 2 Subject-Anchored Virtual Camera Rig & Motivated Transitions.

Provides:
- One-Euro 1D/2D smoothing filter for wobble-free subject pivot tracking
- 5 named camera moves (snap_punch_in, breathing_push, context_pull_out,
  impact_micro_dolly, scale_through_cut) + locked_off breather
- Resolution-aware zoom caps (1.12-1.18x on 1080p->1080p, larger on 4K sources)
- Motion & framing guardrails (handheld LK suppression, no opposite dolly,
  moving/locked-off alternation, strict black-edge bounds clamp)
- Motivated Transition Engine (~70-80% hard cuts, optical-flow matched whip_pan_blur,
  flare-gated directional_luma_wipe / film_halation_glow, beat-locked beat_flash_zoom,
  shader cooldowns, tight durations, J/L audio bridges, cut-peaking whoosh/riser)
- Concise camera_transition_report.json builder.
"""

from __future__ import annotations

import math
from typing import Any, Optional

import cv2
import numpy as np

from .vfx_effects import apply_directional_motion_blur

NAMED_CAMERA_MOVES = (
    "snap_punch_in",
    "breathing_push",
    "context_pull_out",
    "impact_micro_dolly",
    "scale_through_cut",
    "locked_off",
)

DYNAMIC_TRANSITION_TYPES = frozenset({
    "whip_pan_blur",
    "whip_blur",
    "directional_luma_wipe",
    "film_halation_glow",
    "light_sweep",
    "luma_wipe",
    "angled_mask_wipe",
    "liquid_glsl",
    "beat_flash_zoom",
})

ALL_CROSS_TRANSITIONS = DYNAMIC_TRANSITION_TYPES | {"cross_dissolve"}


class OneEuroFilter:
    """Casiez et al. (2012) One-Euro adaptive low-pass filter."""

    def __init__(self, min_cutoff: float = 1.0, beta: float = 0.02, d_cutoff: float = 1.0):
        self.min_cutoff = max(0.05, float(min_cutoff))
        self.beta = max(0.0, float(beta))
        self.d_cutoff = max(0.05, float(d_cutoff))
        self._x_prev: Optional[float] = None
        self._dx_prev: float = 0.0
        self._t_prev: Optional[float] = None

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * max(cutoff, 1e-4))
        return 1.0 / (1.0 + tau / max(dt, 1e-4))

    def reset(self) -> None:
        self._x_prev = None
        self._dx_prev = 0.0
        self._t_prev = None

    def filter(self, value: float, t_s: float) -> float:
        val = float(value)
        t = float(t_s)
        if self._x_prev is None or self._t_prev is None:
            self._x_prev = val
            self._dx_prev = 0.0
            self._t_prev = t
            return val
        dt = max(1e-3, t - self._t_prev)
        dx = (val - self._x_prev) / dt
        a_d = self._alpha(self.d_cutoff, dt)
        edx = a_d * dx + (1.0 - a_d) * self._dx_prev
        cutoff = self.min_cutoff + self.beta * abs(edx)
        a = self._alpha(cutoff, dt)
        x_hat = a * val + (1.0 - a) * self._x_prev
        self._x_prev = x_hat
        self._dx_prev = edx
        self._t_prev = t
        return x_hat


class OneEuroFilter2D:
    """2D One-Euro smoother for normalized subject pivot coordinates."""

    def __init__(self, min_cutoff: float = 1.0, beta: float = 0.02, d_cutoff: float = 1.0):
        self._fx = OneEuroFilter(min_cutoff=min_cutoff, beta=beta, d_cutoff=d_cutoff)
        self._fy = OneEuroFilter(min_cutoff=min_cutoff, beta=beta, d_cutoff=d_cutoff)

    def reset(self) -> None:
        self._fx.reset()
        self._fy.reset()

    def filter(self, x: float, y: float, t_s: float) -> tuple[float, float]:
        return self._fx.filter(x, t_s), self._fy.filter(y, t_s)


def smooth_pivot_track(
    points: list[dict[str, Any]],
    *,
    min_cutoff: float = 1.0,
    beta: float = 0.02,
) -> list[dict[str, Any]]:
    """Apply One-Euro smoothing to a raw list of {t, x, y, source} pivot samples."""
    if not points:
        return []
    filt = OneEuroFilter2D(min_cutoff=min_cutoff, beta=beta, d_cutoff=1.0)
    smoothed: list[dict[str, Any]] = []
    for idx, pt in enumerate(sorted(points, key=lambda p: float(p.get("t", 0.0)))):
        t_s = float(pt.get("t", idx * 0.25))
        sx, sy = filt.filter(float(pt.get("x", 0.5)), float(pt.get("y", 0.45)), t_s)
        smoothed.append({
            "t": round(t_s, 3),
            "x": round(max(0.05, min(0.95, sx)), 4),
            "y": round(max(0.05, min(0.95, sy)), 4),
            "source": str(pt.get("source", "salient")),
        })
    return smoothed


def interpolate_pivot(
    pivot_track: list[dict[str, Any]],
    local_t: float,
    default_xy: tuple[float, float] = (0.5, 0.45),
) -> tuple[float, float]:
    """Linearly interpolate a smoothed pivot trajectory at local_t."""
    if not pivot_track:
        return default_xy
    if len(pivot_track) == 1 or local_t <= float(pivot_track[0]["t"]):
        return float(pivot_track[0]["x"]), float(pivot_track[0]["y"])
    if local_t >= float(pivot_track[-1]["t"]):
        return float(pivot_track[-1]["x"]), float(pivot_track[-1]["y"])
    for a, b in zip(pivot_track[:-1], pivot_track[1:]):
        ta, tb = float(a["t"]), float(b["t"])
        if ta <= local_t <= tb:
            u = (local_t - ta) / max(1e-5, tb - ta)
            return (
                float(a["x"]) + (float(b["x"]) - float(a["x"])) * u,
                float(a["y"]) + (float(b["y"]) - float(a["y"])) * u,
            )
    return default_xy


def extract_salient_pivot(bgr_or_gray: np.ndarray) -> tuple[float, float]:
    """Locate the dominant center-weighted salient region centroid in normalized [0..1] coords."""
    if bgr_or_gray.ndim == 3:
        gray = cv2.cvtColor(bgr_or_gray, cv2.COLOR_BGR2GRAY)
    else:
        gray = bgr_or_gray
    h, w = gray.shape[:2]
    if h < 8 or w < 8:
        return 0.5, 0.46
    small = cv2.resize(gray, (96, max(48, round(96 * h / max(1, w)))), interpolation=cv2.INTER_AREA)
    sh, sw = small.shape[:2]
    gx = cv2.Sobel(small, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(small, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.sqrt(gx * gx + gy * gy)
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    nx = (xx + 0.5) / sw
    ny = (yy + 0.5) / sh
    center_prior = np.exp(-(((nx - 0.5) / 0.38) ** 2 + ((ny - 0.46) / 0.38) ** 2))
    energy = mag * center_prior
    thresh = float(np.percentile(energy, 75))
    weights = np.where(energy >= thresh, energy, 0.0)
    total = float(np.sum(weights))
    if total <= 1e-4:
        return 0.5, 0.46
    cx = float(np.sum(weights * nx) / total)
    cy = float(np.sum(weights * ny) / total)
    return round(max(0.18, min(0.82, cx)), 4), round(max(0.18, min(0.82, cy)), 4)


def measure_flare_energy(gray: np.ndarray) -> float:
    """Measure real highlight/flare/steam energy fraction near clip boundaries."""
    if gray.size == 0:
        return 0.0
    hi = np.clip((gray.astype(np.float32) - 205.0) / 50.0, 0.0, 1.0)
    return float(np.mean(hi))


def summarize_optical_flow(
    samples: list[dict[str, Any]],
    duration_s: float,
    mean_motion: float = 0.0,
) -> dict[str, Any]:
    """Summarize LK optical-flow vectors, handheld instability, and real dolly direction."""
    if not samples:
        return {
            "head_vec": [0.0, 0.0],
            "tail_vec": [0.0, 0.0],
            "head_mag": 0.0,
            "tail_mag": 0.0,
            "mean_mag": 0.0,
            "dir_jitter": 0.0,
            "handheld_strong": mean_motion > 9.0,
            "dolly_direction": "none",
            "dominant_pan_vec": [0.0, 0.0],
        }

    mags = [float(s.get("flow", 0.0)) for s in samples]
    vxs = [float(s.get("vx", 0.0)) for s in samples]
    vys = [float(s.get("vy", 0.0)) for s in samples]
    rdivs = [float(s.get("radial_div", 0.0)) for s in samples]

    # Compute directional sign-flip jitter across samples with appreciable motion
    sign_flips = 0
    active_pairs = 0
    for i in range(1, len(vxs)):
        if mags[i] > 3.0 and mags[i - 1] > 3.0:
            active_pairs += 1
            dot = vxs[i] * vxs[i - 1] + vys[i] * vys[i - 1]
            if dot < 0.0:
                sign_flips += 1
    dir_jitter = sign_flips / max(1, active_pairs)
    mean_mag = float(np.mean(mags)) if mags else 0.0
    handheld_strong = (mean_mag >= 18.0 and dir_jitter >= 0.25) or (mean_mag >= 28.0) or (mean_motion >= 9.5 and dir_jitter >= 0.2)

    head_slice = [s for s in samples if float(s.get("t", 0.0)) <= min(0.75, max(0.35, duration_s * 0.25))] or samples[:2]
    tail_slice = [s for s in samples if float(s.get("t", 0.0)) >= max(0.0, duration_s - min(0.75, max(0.35, duration_s * 0.25)))] or samples[-2:]
    head_vx = float(np.median([float(s.get("vx", 0.0)) for s in head_slice]))
    head_vy = float(np.median([float(s.get("vy", 0.0)) for s in head_slice]))
    tail_vx = float(np.median([float(s.get("vx", 0.0)) for s in tail_slice]))
    tail_vy = float(np.median([float(s.get("vy", 0.0)) for s in tail_slice]))

    med_rdiv = float(np.median(rdivs)) if rdivs else 0.0
    if med_rdiv > 0.18:
        dolly_dir = "push_in"
    elif med_rdiv < -0.18:
        dolly_dir = "pull_out"
    else:
        dolly_dir = "none"

    return {
        "head_vec": [round(head_vx, 3), round(head_vy, 3)],
        "tail_vec": [round(tail_vx, 3), round(tail_vy, 3)],
        "head_mag": round(float(math.hypot(head_vx, head_vy)), 3),
        "tail_mag": round(float(math.hypot(tail_vx, tail_vy)), 3),
        "mean_mag": round(mean_mag, 3),
        "dir_jitter": round(dir_jitter, 3),
        "handheld_strong": bool(handheld_strong),
        "dolly_direction": dolly_dir,
        "dominant_pan_vec": [round(float(np.median(vxs)), 3), round(float(np.median(vys)), 3)],
    }


def resolve_zoom_cap(
    source_w: int,
    source_h: int,
    target_w: int,
    target_h: int,
    *,
    is_scale_through: bool = False,
) -> float:
    """Cap digital zoom at 1.12-1.18x on 1080p->1080p, allowing larger reframes cleanly on 4K."""
    if source_w <= 0 or source_h <= 0 or target_w <= 0 or target_h <= 0:
        return 1.16
    ratio = min(source_w / target_w, source_h / target_h)
    if ratio <= 1.15:
        return 1.18 if is_scale_through else 1.16
    if ratio >= 1.85:
        return 1.48 if not is_scale_through else 1.32
    t = (ratio - 1.15) / (1.85 - 1.15)
    base = 1.16 + t * (1.48 - 1.16)
    return round(min(1.32, base) if is_scale_through else base, 3)


def ease_curve(p: float, mode: str = "in_out_cubic") -> float:
    """Measured filmic ease curves including snapSettle, softLand, glide, whip, and accelExit."""
    p = max(0.0, min(1.0, float(p)))
    m = str(mode or "in_out_cubic")
    if m == "linear":
        return p
    if m == "out_expo":
        return 1.0 if p >= 1.0 else 1.0 - (2.0 ** (-10.0 * p))
    if m == "out_quart":
        return 1.0 - ((1.0 - p) ** 4)
    if m in ("snapSettle", "snap_settle"):
        # Reaches ~54% travel in first 10% of time, settles smoothly without overshoot
        return 1.0 - ((1.0 - p) ** 7.4)
    if m in ("softLand", "soft_land"):
        return 1.0 - ((1.0 - p) ** 3.0)
    if m == "glide":
        return 1.0 - ((1.0 - p) ** 2.2)
    if m == "whip":
        return 1.0 - ((1.0 - p) ** 4.0)
    if m in ("accelExit", "crashOut", "in_expo"):
        return 0.0 if p <= 0.0 else (p ** 3.2)
    if m == "in_cubic":
        return p * p * p
    return 4.0 * p * p * p if p < 0.5 else 1.0 - ((-2.0 * p + 2.0) ** 3) / 2.0


def clamp_affine_inside_bounds(
    w: int,
    h: int,
    scale: float,
    tx_px: float,
    ty_px: float,
    rot_deg: float,
    *,
    out_w: Optional[int] = None,
    out_h: Optional[int] = None,
) -> tuple[np.ndarray, float, float, float]:
    """Build affine warp matrix strictly clamped inside source bounds (supports native 4K->1080p ROI)."""
    ow = int(out_w or w)
    oh = int(out_h or h)
    base_scale = max(ow / max(1, w), oh / max(1, h))
    zoom_scale = max(1.0, float(scale))
    total_scale = base_scale * zoom_scale
    rad = math.radians(float(rot_deg))
    cos_a = abs(math.cos(rad))
    sin_a = abs(math.sin(rad))
    if abs(rot_deg) > 1e-3:
        min_sx = (ow * cos_a + oh * sin_a) / max(1.0, w - 1.0)
        min_sy = (ow * sin_a + oh * cos_a) / max(1.0, h - 1.0)
        total_scale = max(total_scale, min_sx, min_sy)
        zoom_scale = max(zoom_scale, total_scale / max(1e-6, base_scale))

    half_x = (0.5 * ow * cos_a + 0.5 * oh * sin_a) / max(1e-6, total_scale)
    half_y = (0.5 * ow * sin_a + 0.5 * oh * cos_a) / max(1e-6, total_scale)

    tx_src = (float(tx_px) / max(1, ow)) * w / zoom_scale
    ty_src = (float(ty_px) / max(1, oh)) * h / zoom_scale
    cx_src = w * 0.5 - tx_src
    cy_src = h * 0.5 - ty_src

    min_cx = min(w * 0.5, half_x)
    max_cx = max(w * 0.5, w - half_x)
    min_cy = min(h * 0.5, half_y)
    max_cy = max(h * 0.5, h - half_y)
    cx_src = max(min_cx, min(max_cx, cx_src))
    cy_src = max(min_cy, min(max_cy, cy_src))

    mat = cv2.getRotationMatrix2D((cx_src, cy_src), float(rot_deg), total_scale)
    mat[0, 2] += (ow * 0.5) - cx_src
    mat[1, 2] += (oh * 0.5) - cy_src
    return mat, zoom_scale, cx_src, cy_src


def compute_camera_state(
    cam: dict[str, Any],
    progress: float,
    time_s: float,
    local_t: float,
    *,
    frame_w: int,
    frame_h: int,
    face_xy: Optional[tuple[float, float]] = None,
    object_xy_norm: Optional[tuple[float, float]] = None,
) -> dict[str, Any]:
    """Compute bounded scale, translation, rotation, and radial blur for any camera move."""
    move_type = str(cam.get("move_type") or "")
    fps = float(cam.get("fps") or 24.0)
    shot_dur = float(cam.get("duration_s") or 0.0)
    if shot_dur <= 0.0 and 0.05 < progress < 0.99:
        shot_dur = local_t / max(progress, 1e-4)
    shot_dur = max(0.5, shot_dur)

    src_w = int(cam.get("source_width") or frame_w)
    src_h = int(cam.get("source_height") or frame_h)
    ref_w = int(cam.get("target_width") or (1920 if src_w <= 2048 and frame_w < src_w else frame_w))
    ref_h = int(cam.get("target_height") or (1080 if src_h <= 1152 and frame_h < src_h else frame_h))
    is_st = move_type == "scale_through_cut" or bool(cam.get("scale_through_exit")) or bool(cam.get("scale_through_enter"))
    cap = float(cam.get("max_zoom_cap") or resolve_zoom_cap(src_w, src_h, ref_w, ref_h, is_scale_through=is_st))

    if move_type == "locked_off" or cam.get("handheld_flow_suppressed"):
        return {"scale": 1.0, "tx": 0.0, "ty": 0.0, "rot": 0.0, "radial_blur": 0.0, "cap": cap}

    start_s = float(cam.get("start_scale", 1.0))
    end_s = float(cam.get("end_scale", 1.0))
    easing = str(cam.get("easing") or "in_out_cubic")
    radial_blur = 0.0

    if move_type == "snap_punch_in":
        punch_frames = int(cam.get("punch_frames") or 5)
        punch_dur = max(3.0 / max(fps, 12.0), min(0.32, punch_frames / max(fps, 12.0)))
        u = min(1.0, max(0.0, local_t / punch_dur))
        ep = ease_curve(u, "snapSettle")
        scale = start_s + (end_s - start_s) * ep
    elif move_type == "breathing_push":
        ep = ease_curve(progress, cam.get("easing") or "glide")
        scale = start_s + (end_s - start_s) * ep
    elif move_type == "context_pull_out":
        ep = ease_curve(progress, cam.get("easing") or "softLand")
        scale = start_s + (end_s - start_s) * ep
    elif move_type == "impact_micro_dolly":
        impacts = [float(x) for x in (cam.get("impact_times_local_s") or [])]
        beat_t = impacts[0] if impacts else (shot_dur * 0.5)
        if local_t <= beat_t:
            u = local_t / max(0.15, beat_t)
            ep = 0.30 * ease_curve(u, "glide")
        else:
            u = min(1.0, (local_t - beat_t) / max(0.16, min(0.35, shot_dur - beat_t)))
            ep = 0.30 + 0.70 * ease_curve(u, "snapSettle")
        scale = start_s + (end_s - start_s) * ep
    else:
        ep = ease_curve(progress, easing)
        scale = start_s + (end_s - start_s) * ep

    # Scale-through-cut exit (1.00 -> 1.28x ease-in) / enter (1.20 -> 1.00x ease-out) with radial blur
    ramp_dur = min(0.26, shot_dur * 0.32)
    if cam.get("scale_through_enter") and local_t < ramp_dur:
        v = max(0.0, min(1.0, local_t / max(1e-4, ramp_dur)))
        enter_peak = min(cap, float(cam.get("scale_through_enter_scale", 1.20)))
        enter_s = enter_peak - (enter_peak - 1.0) * ease_curve(v, "softLand")
        scale = max(scale, enter_s)
        radial_blur = max(radial_blur, float(cam.get("radial_blur_strength", 0.30)) * (1.0 - v))
    if cam.get("scale_through_exit") and (shot_dur - local_t) < ramp_dur:
        u = max(0.0, min(1.0, 1.0 - ((shot_dur - local_t) / max(1e-4, ramp_dur))))
        exit_peak = min(cap, float(cam.get("scale_through_exit_scale", 1.28)))
        exit_s = 1.0 + (exit_peak - 1.0) * (u * u)
        scale = max(scale, exit_s)
        radial_blur = max(radial_blur, float(cam.get("radial_blur_strength", 0.35)) * u)

    ep_pan = ease_curve(progress, easing)
    tx = (float(cam.get("start_x", 0.0)) + (float(cam.get("end_x", 0.0)) - float(cam.get("start_x", 0.0))) * ep_pan) * frame_w
    ty = (float(cam.get("start_y", 0.0)) + (float(cam.get("end_y", 0.0)) - float(cam.get("start_y", 0.0))) * ep_pan) * frame_h
    rot = float(cam.get("rotation_deg_start", 0.0)) + (float(cam.get("rotation_deg_end", 0.0)) - float(cam.get("rotation_deg_start", 0.0))) * ep_pan

    # Subject-anchored pivot tracking (prefer live tracker -> smoothed pivot_track -> static anchor)
    pivot_xy: Optional[tuple[float, float]] = None
    if cam.get("face_track") and face_xy is not None:
        pivot_xy = face_xy
    elif cam.get("object_track") and object_xy_norm is not None:
        pivot_xy = object_xy_norm
    elif cam.get("pivot_track"):
        pivot_xy = interpolate_pivot(cam["pivot_track"], local_t)
    elif cam.get("subject_anchor_xy"):
        ax, ay = cam["subject_anchor_xy"]
        pivot_xy = (float(ax), float(ay))

    if pivot_xy is not None and scale > 1.01:
        px, py = pivot_xy
        weight = 0.55 if not cam.get("face_track") else 0.48
        target_y = 0.38 if cam.get("pivot_source") == "face" or cam.get("face_track") else 0.46
        tx += (0.50 - px) * frame_w * weight * (scale - 1.0)
        ty += (target_y - py) * frame_h * weight * (scale - 1.0)

    # Selective peak / emphasis punches
    peak_punch = float(cam.get("peak_punch_scale", 0.0))
    if peak_punch > 1e-4:
        peak_p = float(cam.get("peak_punch_progress", 0.5))
        sigma_p = max(0.06, float(cam.get("peak_punch_sigma", 0.16)))
        scale += peak_punch * math.exp(-((progress - peak_p) ** 2) / (2.0 * sigma_p * sigma_p))

    emph_scale = float(cam.get("emphasis_punch_scale", 0.0))
    emph_times = [float(t) for t in (cam.get("emphasis_times_local_s") or [])]
    if emph_scale > 1e-4 and emph_times:
        emph_env = 0.0
        for et in emph_times:
            dt = local_t - et
            if -0.28 <= dt <= 0.65:
                sigma_t = 0.20 if dt < 0 else 0.34
                emph_env = max(emph_env, math.exp(-(dt * dt) / (2.0 * sigma_t * sigma_t)))
        scale += emph_scale * emph_env

    amp = float(cam.get("handheld_amp", 0.0))
    if amp > 0.0:
        tx += math.sin(time_s * 1.9) * amp * frame_w + math.cos(time_s * 3.1) * amp * 0.4 * frame_w
        ty += math.cos(time_s * 1.5) * amp * frame_h + math.sin(time_s * 2.7) * amp * 0.4 * frame_h

    shake_i = float(cam.get("shake_intensity", 0.0))
    impacts = [float(x) for x in (cam.get("impact_times_local_s") or [])]
    trauma = 0.0
    for it in impacts:
        dt = local_t - it
        if 0.0 <= dt <= 0.45:
            trauma += math.exp(-dt * 9.5) * max(0.35, shake_i or 0.5)
    if not cam.get("spatial_impact") and (shake_i > 0.001 or (trauma > 0.001 and move_type != "impact_micro_dolly")):
        tx += shake_i * frame_w * 0.008 * math.sin(time_s * 6.2) + trauma * frame_w * 0.012 * math.sin(time_s * 46.0)
        ty += shake_i * frame_h * 0.008 * math.cos(time_s * 5.1) + trauma * frame_h * 0.012 * math.cos(time_s * 51.0)
        rot += shake_i * 0.35 * math.sin(time_s * 4.2) + trauma * 0.9 * math.sin(time_s * 39.0)
        margin = max(abs(tx) / max(1, frame_w), abs(ty) / max(1, frame_h)) * 2.1 + abs(math.radians(rot)) * 0.6
        scale = max(scale, 1.0 + margin + 0.005)

    if cam.get("spatial_impact"):
        elapsed = min((local_t - t for t in impacts if 0 <= local_t - t <= 0.22), default=None)
        if elapsed is not None:
            pulse = math.sin(math.pi * elapsed / 0.22)
            scale += 0.07 * pulse
            decay = math.exp(-elapsed * 18.0) * pulse
            tx += 14.0 * decay * math.sin(elapsed * 67.0)
            ty += 14.0 * decay * math.cos(elapsed * 61.0)
    scale = max(1.0, min(cap, scale))
    return {"scale": scale, "tx": tx, "ty": ty, "rot": rot, "radial_blur": radial_blur, "cap": cap}


def _slice_pivot_track(src: Any, s_in: float, s_out: float) -> list[dict[str, Any]]:
    pts = list(getattr(src, "pivot_track", None) or [])
    if not pts:
        fc = getattr(src, "face_center", None)
        if fc is not None:
            return [{"t": 0.0, "x": round(float(fc[0]), 4), "y": round(float(fc[1]), 4), "source": "face"}]
        return []
    sub = [
        {
            "t": round(max(0.0, float(p["t"]) - s_in), 3),
            "x": float(p["x"]),
            "y": float(p["y"]),
            "source": str(p.get("source", "salient")),
        }
        for p in pts
        if (s_in - 0.3) <= float(p["t"]) <= (s_out + 0.3)
    ]
    if not sub:
        sub = [{"t": 0.0, "x": float(pts[0]["x"]), "y": float(pts[0]["y"]), "source": str(pts[0].get("source", "salient"))}]
    return smooth_pivot_track(sub)


def configure_camera_rig(
    shots: list[dict[str, Any]],
    analyses_by_path: dict[str, Any],
    *,
    target_w: int = 1920,
    target_h: int = 1080,
    fps: float = 24.0,
    template_id: str = "",
    production_type: str = "commercial",
    beat_grid: Optional[dict[str, Any]] = None,
) -> None:
    """Assign subject-anchored named camera moves and enforce motion/resolution/pacing guardrails."""
    if not shots:
        return

    drops = [float(d.get("t", -1.0)) for d in ((beat_grid or {}).get("drops") or []) if isinstance(d, dict)]
    downbeats = [float(b) for b in ((beat_grid or {}).get("downbeats") or [])]
    high_energy = (
        template_id in {"high-energy-motion", "viral-shorts"}
        or production_type == "vfx_cinematic"
    )
    moving_streak = 0

    for idx, sh in enumerate(shots):
        src = analyses_by_path.get(str(sh.get("source_path") or ""))
        src_w = int(getattr(src, "width", 0) or target_w)
        src_h = int(getattr(src, "height", 0) or target_h)
        s_in = float(sh.get("source_in_s", 0.0))
        s_out = float(sh.get("source_out_s", s_in + 2.0))
        tl_s = float(sh.get("timeline_start_s", 0.0))
        tl_e = float(sh.get("timeline_end_s", tl_s + (s_out - s_in)))
        tl_dur = max(0.5, tl_e - tl_s)

        cam = dict(sh.get("camera") or {})
        cam["fps"] = float(fps)
        cam["duration_s"] = round(tl_dur, 3)
        cam["source_width"] = src_w
        cam["source_height"] = src_h
        cam["target_width"] = int(target_w)
        cam["target_height"] = int(target_h)

        flow_sum = dict(getattr(src, "optical_flow_summary", None) or {})
        handheld_strong = bool(flow_sum.get("handheld_strong"))
        dolly_dir = str(flow_sum.get("dolly_direction") or "none")
        pan_vec = flow_sum.get("dominant_pan_vec") or [0.0, 0.0]

        pivot_track = _slice_pivot_track(src, s_in, s_out) if src is not None else []
        pivot_src = str(getattr(src, "pivot_source", "") or ("face" if getattr(src, "face_center", None) else "salient"))
        if cam.get("face_track"):
            pivot_src = "face"
        elif cam.get("object_track"):
            pivot_src = "object"
        if pivot_track:
            cam["pivot_track"] = pivot_track
            med_x = float(np.median([p["x"] for p in pivot_track]))
            med_y = float(np.median([p["y"] for p in pivot_track]))
            cam["subject_anchor_xy"] = [round(med_x, 3), round(med_y, 3)]
        elif getattr(src, "face_center", None) is not None:
            fc = src.face_center
            cam.setdefault("subject_anchor_xy", [round(float(fc[0]), 3), round(float(fc[1]), 3)])
        else:
            cam.setdefault("subject_anchor_xy", [0.5, 0.46])
        cam["pivot_source"] = pivot_src

        role = str(sh.get("role") or "").lower()
        is_last = idx == len(shots) - 1
        has_drop_inside = next((d - tl_s for d in drops if tl_s + 0.15 <= d <= tl_e - 0.15), None)
        has_downbeat_inside = next((b - tl_s for b in downbeats if tl_s + 0.25 <= b <= tl_e - 0.25), None)

        # Select named camera move by shot intent and template policy
        explicit_move = str(cam.get("move_type") or "")
        if explicit_move in NAMED_CAMERA_MOVES:
            move = explicit_move
        elif idx == 0 and (high_energy or "hook" in role or "prep" in role or "open" in role):
            move = "snap_punch_in"
        elif has_drop_inside is not None or (cam.get("impact_times_local_s") and not is_last):
            move = "impact_micro_dolly"
        elif is_last or any(k in role for k in ("reveal", "final", "outro", "hero")):
            move = "context_pull_out"
        elif any(k in role for k in ("climax", "peak", "action", "lockout", "drive")):
            move = "snap_punch_in" if high_energy else "impact_micro_dolly"
        elif idx > 0 and moving_streak >= 1 and not is_last and not high_energy:
            move = "locked_off"
            cam["suppression_reason"] = "pacing_breather_locked_off"
        elif idx > 0 and moving_streak >= 2:
            move = "locked_off"
            cam["suppression_reason"] = "pacing_breather_locked_off"
        else:
            move = "breathing_push"

        # Guardrail 1: Suppress synthetic zoom/shake when LK flow indicates strong handheld motion
        if handheld_strong:
            move = "locked_off"
            cam["handheld_flow_suppressed"] = True
            cam["suppression_reason"] = "handheld_optical_flow"
            cam["handheld_amp"] = 0.0
            cam["shake_intensity"] = 0.0

        # Guardrail 2: Never push opposite to the real camera dolly direction
        is_push = move in ("snap_punch_in", "breathing_push", "impact_micro_dolly", "scale_through_cut")
        if dolly_dir == "pull_out" and is_push:
            move = "context_pull_out" if not handheld_strong else "locked_off"
            cam["dolly_guard_applied"] = True
            if move == "locked_off":
                cam["suppression_reason"] = "opposite_dolly_direction"
        elif dolly_dir == "push_in" and move == "context_pull_out":
            move = "breathing_push" if not handheld_strong else "locked_off"
            cam["dolly_guard_applied"] = True
            if move == "locked_off":
                cam["suppression_reason"] = "opposite_dolly_direction"

        # Guardrail 3: Never allow >2 consecutive moving shots without locked_off breather
        if move != "locked_off" and moving_streak >= 2 and not is_last:
            move = "locked_off"
            cam["suppression_reason"] = "pacing_breather_locked_off"

        cap = resolve_zoom_cap(src_w, src_h, target_w, target_h, is_scale_through=(move == "scale_through_cut"))
        cam["move_type"] = move
        cam["max_zoom_cap"] = cap

        if move == "locked_off":
            cam["start_scale"] = 1.0
            cam["end_scale"] = 1.0
            cam["start_x"] = 0.0
            cam["end_x"] = 0.0
            cam["handheld_amp"] = 0.0
            cam["shake_intensity"] = 0.0
            moving_streak = 0
        elif move == "snap_punch_in":
            cam["start_scale"] = 1.0
            cam["end_scale"] = round(min(cap, 1.13 if high_energy else 1.11), 3)
            cam["punch_frames"] = int(cam.get("punch_frames") or 5)
            cam["easing"] = "snapSettle"
            moving_streak += 1
        elif move == "breathing_push":
            cam["start_scale"] = 1.0
            cam["end_scale"] = round(min(cap, 1.05), 3)
            cam["easing"] = "glide"
            moving_streak += 1
        elif move == "context_pull_out":
            cam["start_scale"] = round(min(cap, 1.10), 3)
            cam["end_scale"] = 1.0
            cam["easing"] = "softLand"
            moving_streak += 1
        elif move == "impact_micro_dolly":
            cam["start_scale"] = 1.0
            cam["end_scale"] = round(min(cap, 1.09 if not high_energy else 1.12), 3)
            cam["easing"] = "snapSettle"
            if not cam.get("impact_times_local_s"):
                beat_local = has_drop_inside if has_drop_inside is not None else (has_downbeat_inside if has_downbeat_inside is not None else tl_dur * 0.48)
                cam["impact_times_local_s"] = [round(float(beat_local), 3)]
            moving_streak += 1
        elif move == "scale_through_cut":
            cam["start_scale"] = 1.0
            cam["end_scale"] = round(min(cap, 1.12), 3)
            cam["easing"] = "glide"
            moving_streak += 1

        # Lateral drift must never oppose real camera pan direction
        if move != "locked_off" and abs(float(pan_vec[0])) > 1.5:
            # Real camera panning right yields negative background flow (pan_vec[0] < 0)
            real_pan_sign = -1.0 if pan_vec[0] > 0 else 1.0
            drift = 0.012 * real_pan_sign
            cam["start_x"] = round(-drift * 0.5, 4)
            cam["end_x"] = round(drift * 0.5, 4)
        elif move == "locked_off":
            cam["start_x"] = 0.0
            cam["end_x"] = 0.0

        max_scale = max(float(cam.get("start_scale", 1.0)), float(cam.get("end_scale", 1.0)))
        if cam.get("scale_through_exit"):
            max_scale = max(max_scale, min(cap, float(cam.get("scale_through_exit_scale", 1.28))))
        if cam.get("scale_through_enter"):
            max_scale = max(max_scale, min(cap, float(cam.get("scale_through_enter_scale", 1.20))))
        eff_upscale = max_scale * (target_w / max(1, src_w))
        cam["effective_max_zoom"] = round(max_scale, 3)
        cam["cas_sharpen_applied"] = bool(eff_upscale > 1.10 or max_scale > 1.10)
        sh["camera"] = cam


def optical_flow_vectors_match(
    vec_a: tuple[float, float] | list[float],
    vec_b: tuple[float, float] | list[float],
    *,
    min_mag: float = 1.5,
    max_angle_deg: float = 45.0,
) -> tuple[bool, float]:
    """Return (matched, dominant_angle_deg) when Shot A tail & Shot B head share a pan direction."""
    ax, ay = float(vec_a[0]), float(vec_a[1])
    bx, by = float(vec_b[0]), float(vec_b[1])
    ma = math.hypot(ax, ay)
    mb = math.hypot(bx, by)
    if ma < min_mag or mb < min_mag:
        return False, 0.0
    cos_sim = (ax * bx + ay * by) / (ma * mb)
    if cos_sim < math.cos(math.radians(max_angle_deg)):
        return False, 0.0
    avg_x = ax / ma + bx / mb
    avg_y = ay / ma + by / mb
    angle_deg = math.degrees(math.atan2(avg_y, avg_x))
    return True, round(angle_deg, 1)


def plan_motivated_transitions(
    shots: list[dict[str, Any]],
    analyses_by_path: dict[str, Any],
    *,
    fps: float = 24.0,
    template_id: str = "",
    production_type: str = "commercial",
    beat_grid: Optional[dict[str, Any]] = None,
    min_hard_cut_ratio: float = 0.70,
) -> list[dict[str, Any]]:
    """Enforce ~70-80% hard cuts, gate stylized transitions on footage/audio motivation,
    enforce GLSL shader cooldowns, tight durations, J/L audio bridges, and cut-peaking SFX cues.
    """
    if not shots:
        return []

    drops = [float(d.get("t", -1.0)) for d in ((beat_grid or {}).get("drops") or []) if isinstance(d, dict)]
    downbeats = [float(b) for b in ((beat_grid or {}).get("downbeats") or [])]
    is_high_energy = (
        template_id in {"high-energy-motion", "viral-shorts"}
        or production_type == "vfx_cinematic"
    )

    internal_cuts = max(0, len(shots) - 1)
    if internal_cuts >= 4:
        max_stylized = max(1, int(math.floor(internal_cuts * (1.0 - min_hard_cut_ratio) + 1e-9)))
    elif internal_cuts == 3:
        max_stylized = 1 if min_hard_cut_ratio <= 0.70 else 0
    elif internal_cuts >= 1 and min_hard_cut_ratio <= 0.50:
        max_stylized = 1
    else:
        max_stylized = 0

    candidates: list[tuple[float, int, dict[str, Any]]] = []

    for idx, sh in enumerate(shots):
        tr = dict(sh.get("transition_in") or {"type": "cut", "duration_s": 0.0})
        req_type = str(tr.get("type") or "cut")
        if idx == 0:
            if req_type == "fade_from_black":
                sh["transition_in"] = {"type": "fade_from_black", "duration_s": round(max(0.35, min(0.55, float(tr.get("duration_s") or 0.40))), 3), "motivation": "opening_reveal"}
            else:
                sh["transition_in"] = {"type": "cut", "duration_s": 0.0, "motivation": "hard_cut_open"}
            continue

        prev_sh = shots[idx - 1]
        src_a = analyses_by_path.get(str(prev_sh.get("source_path") or ""))
        src_b = analyses_by_path.get(str(sh.get("source_path") or ""))
        flow_a = dict(getattr(src_a, "optical_flow_summary", None) or {})
        flow_b = dict(getattr(src_b, "optical_flow_summary", None) or {})
        hi_a = dict(getattr(src_a, "highlight_energy", None) or {})

        tail_vec_a = flow_a.get("tail_vec") or [0.0, 0.0]
        head_vec_b = flow_b.get("head_vec") or [0.0, 0.0]
        flow_match, flow_angle = optical_flow_vectors_match(tail_vec_a, head_vec_b)
        tail_flare = float(hi_a.get("tail_flare", 0.0))
        luma_a = float(getattr(src_a, "mean_luma", 0.45) or 0.45)
        luma_b = float(getattr(src_b, "mean_luma", 0.45) or 0.45)
        mood_shift = abs(luma_a - luma_b) >= 0.14
        act_change = str(prev_sh.get("role", "")).lower() != str(sh.get("role", "")).lower() and (
            "climax" in str(sh.get("role", "")).lower()
            or "reveal" in str(sh.get("role", "")).lower()
            or "final" in str(sh.get("role", "")).lower()
        )
        cut_t = float(sh.get("timeline_start_s", 0.0))
        near_drop = any(abs(d - cut_t) <= 0.22 for d in drops)
        near_downbeat = any(abs(b - cut_t) <= 0.18 for b in downbeats)

        # Evaluate if requested or inferred transition is genuinely motivated
        chosen_type = "cut"
        chosen_dur = 0.0
        motivation = "hard_cut_backbone"
        priority = 0.0
        angle = 0.0

        if req_type in ("whip_pan_blur", "whip_blur"):
            if flow_match:
                chosen_type = "whip_pan_blur"
                chosen_dur = 0.24
                motivation = f"matched_optical_flow_{flow_angle}deg"
                angle = flow_angle
                priority = 3.0
            else:
                motivation = "unmotivated_whip_flow_mismatch"
        elif req_type in ("directional_luma_wipe", "film_halation_glow", "light_sweep", "luma_wipe"):
            if tail_flare >= 0.05 or luma_a >= 0.62:
                chosen_type = req_type if req_type in ("directional_luma_wipe", "film_halation_glow") else "directional_luma_wipe"
                chosen_dur = 0.26
                motivation = "highlight_flare_energy"
                priority = 2.6
            else:
                motivation = "no_highlight_flare_motivation"
        elif req_type == "beat_flash_zoom":
            if is_high_energy and (near_downbeat or near_drop):
                chosen_type = "beat_flash_zoom"
                chosen_dur = round(max(2.0 / max(fps, 12.0), min(4.0 / max(fps, 12.0), 3.0 / max(fps, 12.0))), 3)
                motivation = "beat_grid_downbeat"
                priority = 2.9
            else:
                motivation = "no_downbeat_or_sports_template"
        elif req_type in ("angled_mask_wipe", "liquid_glsl"):
            if act_change or near_drop or mood_shift:
                chosen_type = req_type
                chosen_dur = 0.26
                motivation = "beat_drop" if near_drop else ("act_change" if act_change else "mood_shift")
                priority = 2.3
            else:
                motivation = "unmotivated_glsl_cut"
        elif req_type == "cross_dissolve":
            if act_change or mood_shift:
                chosen_type = "cross_dissolve"
                chosen_dur = round(max(0.35, min(0.55, float(tr.get("duration_s") or 0.42))), 3)
                motivation = "mood_shift" if mood_shift else "act_change"
                priority = 1.8
            else:
                motivation = "unmotivated_dissolve_cut"
        else:
            # Hard cut requested — upgrade ONLY if high-confidence downbeat/flow/flare motivation at act turn
            if flow_match and (act_change or near_drop):
                chosen_type, chosen_dur, angle, motivation, priority = "whip_pan_blur", 0.24, flow_angle, f"matched_optical_flow_{flow_angle}deg", 2.5
            elif is_high_energy and (near_drop or near_downbeat):
                chosen_type, chosen_dur, motivation, priority = "beat_flash_zoom", round(3.0 / max(fps, 12.0), 3), "beat_grid_downbeat", 2.4
            elif tail_flare >= 0.08 and act_change:
                chosen_type, chosen_dur, motivation, priority = "film_halation_glow", 0.26, "highlight_flare_energy", 2.1

        candidates.append((priority, idx, {
            "type": chosen_type,
            "duration_s": chosen_dur,
            "angle_deg": angle,
            "motivation": motivation,
        }))

    # Select top <= max_stylized motivated transitions and enforce shader cooldowns
    chosen_indices: dict[int, dict[str, Any]] = {}
    ranked_cands = sorted([c for c in candidates if c[2]["type"] != "cut" and c[0] > 0.0], key=lambda x: (-x[0], x[1]))
    selected_idx_set: set[int] = set()
    for _prio, idx, spec in ranked_cands:
        if len(selected_idx_set) >= max_stylized:
            break
        selected_idx_set.add(idx)
        chosen_indices[idx] = spec

    last_stylized_type: Optional[str] = None
    last_stylized_idx: int = -99
    for _prio, idx, spec in candidates:
        if idx not in selected_idx_set:
            sh = shots[idx]
            sh["transition_in"] = {
                "type": "cut",
                "duration_s": 0.0,
                "motivation": spec["motivation"] if spec["type"] == "cut" else "hard_cut_backbone",
            }
            continue
        t_type = spec["type"]
        # Cooldown: never repeat the exact same stylized shader back-to-back (or within 1 cut)
        if t_type == last_stylized_type and (idx - last_stylized_idx) <= 2:
            shots[idx]["transition_in"] = {
                "type": "cut",
                "duration_s": 0.0,
                "motivation": "cooldown_downgraded_to_cut",
                "cooldown_replaced_from": t_type,
            }
            continue

        dur = float(spec["duration_s"])
        if t_type == "beat_flash_zoom":
            dur = round(max(2.0 / max(fps, 12.0), min(4.0 / max(fps, 12.0), dur)), 3)
        elif t_type in ("cross_dissolve", "fade_from_black"):
            dur = round(max(0.35, min(0.55, dur)), 3)
        else:
            dur = round(max(0.18, min(0.32, dur)), 3)

        tr_out: dict[str, Any] = {
            "type": t_type,
            "duration_s": dur,
            "motivation": spec["motivation"],
        }
        if abs(float(spec.get("angle_deg", 0.0))) > 0.1:
            tr_out["direction_deg"] = float(spec["angle_deg"])
            tr_out["angle_deg"] = float(spec["angle_deg"])
        shots[idx]["transition_in"] = tr_out
        last_stylized_type = t_type
        last_stylized_idx = idx

    # J/L Audio Bridges (+0.20 to +0.35s) + velocity-matched whoosh/riser peaking on cut frame
    sfx_cues: list[dict[str, Any]] = []
    for idx, sh in enumerate(shots):
        ao = sh.setdefault("audio_offset", {})
        if ao.get("keep_source_audio"):
            if idx > 0:
                j_val = float(ao.get("j_cut_lead_s", 0.0))
                ao["j_cut_lead_s"] = round(max(0.20, min(0.35, j_val if j_val > 0.0 else 0.25)), 3)
            if idx < len(shots) - 1:
                l_val = float(ao.get("l_cut_trail_s", 0.0))
                ao["l_cut_trail_s"] = round(max(0.20, min(0.35, l_val if l_val > 0.0 else 0.30)), 3)

        if idx == 0:
            continue
        tr = sh.get("transition_in") or {}
        t_type = str(tr.get("type") or "cut")
        cam = sh.get("camera") or {}
        is_scale_cut = bool(cam.get("scale_through_enter")) or bool((shots[idx - 1].get("camera") or {}).get("scale_through_exit"))
        if t_type in DYNAMIC_TRANSITION_TYPES or is_scale_cut:
            cut_t = float(sh.get("timeline_start_s", 0.0))
            if t_type in ("beat_flash_zoom", "film_halation_glow") or is_scale_cut:
                sfx_type = "riser" if t_type == "beat_flash_zoom" else "whoosh"
                dur_s = 0.42 if sfx_type == "riser" else 0.36
                vel = 1.35 if t_type in ("whip_pan_blur", "beat_flash_zoom") else 1.0
            else:
                sfx_type = "whoosh"
                dur_s = 0.38
                vel = 1.25 if t_type in ("whip_pan_blur", "whip_blur") else 0.95
            peak_offset = dur_s * (0.95 if sfx_type == "riser" else 0.50)
            sfx_cues.append({
                "type": sfx_type,
                "time_s": round(max(0.0, cut_t - peak_offset), 3),
                "peak_time_s": round(cut_t, 3),
                "align_peak": True,
                "duration_s": dur_s,
                "velocity": vel,
                "gain_db": -9.5 if vel > 1.1 else -11.0,
            })

    return sfx_cues


def build_camera_transition_report(
    shots: list[dict[str, Any]],
    *,
    version: str = "",
) -> dict[str, Any]:
    """Build concise camera_transition_report.json summarizing camera moves, pivots, caps, and transitions."""
    rows: list[dict[str, Any]] = []
    for sh in shots:
        cam = sh.get("camera") or {}
        tr = sh.get("transition_in") or {}
        ao = sh.get("audio_offset") or {}
        max_zoom = max(
            float(cam.get("effective_max_zoom", 0.0)),
            float(cam.get("start_scale", 1.0)),
            float(cam.get("end_scale", 1.0)),
        )
        rows.append({
            "shot_id": str(sh.get("id") or ""),
            "role": str(sh.get("role") or ""),
            "camera_move": str(cam.get("move_type") or ("locked_off" if max_zoom <= 1.001 else "custom")),
            "pivot_source": str(cam.get("pivot_source") or "center"),
            "max_zoom": round(max_zoom, 3),
            "zoom_cap": round(float(cam.get("max_zoom_cap", 1.18)), 3),
            "cas_sharpen_applied": bool(cam.get("cas_sharpen_applied", max_zoom > 1.10)),
            "suppression_reason": cam.get("suppression_reason"),
            "transition_in": str(tr.get("type") or "cut"),
            "transition_duration_s": round(float(tr.get("duration_s", 0.0)), 3),
            "transition_motivation": str(tr.get("motivation") or ("hard_cut_backbone" if tr.get("type", "cut") == "cut" else "director_selected")),
            "j_cut_lead_s": round(float(ao.get("j_cut_lead_s", 0.0)), 3),
            "l_cut_trail_s": round(float(ao.get("l_cut_trail_s", 0.0)), 3),
        })
    internal = rows[1:] if len(rows) > 1 else []
    hard_cuts = sum(1 for r in internal if r["transition_in"] == "cut")
    return {
        "version": version,
        "total_shots": len(rows),
        "internal_cuts": len(internal),
        "hard_cut_ratio": round(hard_cuts / max(1, len(internal)), 3) if internal else 1.0,
        "shots": rows,
    }


def apply_radial_zoom_blur_bgr(
    bgr_u8: np.ndarray,
    strength: float = 0.30,
    center_norm: tuple[float, float] = (0.5, 0.5),
) -> np.ndarray:
    """Brief radial zoom blur for scale_through_cut exit/enter transitions."""
    s = float(max(0.0, min(0.85, strength)))
    if s <= 0.01:
        return bgr_u8
    h, w = bgr_u8.shape[:2]
    cx, cy = center_norm[0] * w, center_norm[1] * h
    acc = bgr_u8.astype(np.float32) * 0.45
    weights = 0.45
    for k, step in enumerate((1.0 + 0.025 * s, 1.0 + 0.055 * s)):
        mat = cv2.getRotationMatrix2D((cx, cy), 0.0, step)
        warped = cv2.warpAffine(bgr_u8, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        wt = 0.30 - 0.05 * k
        acc += warped.astype(np.float32) * wt
        weights += wt
    return np.clip(acc / weights, 0.0, 255.0).astype(np.uint8)


def apply_whip_pan_blur_bgr(
    prev_bgr: Optional[np.ndarray],
    curr_bgr: np.ndarray,
    tp: float,
    angle_deg: float = 0.0,
) -> np.ndarray:
    """Direction-matched whip-pan blur bridge along dominant optical-flow pan angle."""
    tp = max(0.0, min(1.0, float(tp)))
    blur_curr = (1.0 - tp) * 26.0
    out = apply_directional_motion_blur(curr_bgr, blur_curr, angle_deg=angle_deg)
    if prev_bgr is not None and tp < 0.50:
        a = tp / 0.50
        blurred_prev = apply_directional_motion_blur(prev_bgr, 12.0 + tp * 18.0, angle_deg=angle_deg)
        out = cv2.addWeighted(blurred_prev, 1.0 - a, out, a, 0.0)
    return out


def apply_directional_luma_wipe_bgr(
    prev_bgr: Optional[np.ndarray],
    curr_bgr: np.ndarray,
    tp: float,
    *,
    angle_deg: float = 12.0,
    decay_frames: int = 6,
) -> np.ndarray:
    """Directional luma wipe with 4-8 frame smooth decay and soft-knee highlight glow (no white clip)."""
    if prev_bgr is None:
        return curr_bgr
    tp = max(0.0, min(1.0, float(tp)))
    h, w = curr_bgr.shape[:2]
    prev_gray = cv2.cvtColor(prev_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rad = math.radians(angle_deg)
    sweep = 0.5 + 0.5 * ((xx / max(1, w) - 0.5) * math.cos(rad) + (yy / max(1, h) - 0.5) * math.sin(rad))
    key = 0.58 * prev_gray + 0.42 * sweep
    softness = max(0.14, min(0.28, decay_frames * 0.032))
    thresh = -softness + ease_curve(tp, "softLand") * (1.0 + 2.0 * softness)
    alpha = np.clip((thresh - key) / softness, 0.0, 1.0)
    alpha = alpha * alpha * (3.0 - 2.0 * alpha)
    decay_env = math.sin(tp * math.pi) ** 1.4
    rim = 4.0 * alpha * (1.0 - alpha) * decay_env
    base = prev_bgr.astype(np.float32) * (1.0 - alpha[:, :, None]) + curr_bgr.astype(np.float32) * alpha[:, :, None]
    # Soft-knee warm highlight bloom: compresses near 255 so highlights never harsh-clip
    glow = rim[:, :, None] * np.array([72.0, 108.0, 138.0], dtype=np.float32)
    headroom = np.clip((250.0 - base) / 250.0, 0.08, 1.0)
    return np.clip(base + glow * headroom, 0.0, 252.0).astype(np.uint8)


def apply_film_halation_glow_bgr(
    prev_bgr: Optional[np.ndarray],
    curr_bgr: np.ndarray,
    tp: float,
    *,
    decay_frames: int = 6,
) -> np.ndarray:
    """Optical film halation glow transition decaying smoothly over 4-8 frames without white clip."""
    tp = max(0.0, min(1.0, float(tp)))
    base = curr_bgr if prev_bgr is None else cv2.addWeighted(prev_bgr, 1.0 - ease_curve(tp, "softInOut"), curr_bgr, ease_curve(tp, "softInOut"), 0.0)
    src_for_halo = prev_bgr if (prev_bgr is not None and tp < 0.45) else curr_bgr
    small = cv2.resize(src_for_halo, (max(64, curr_bgr.shape[1] // 4), max(36, curr_bgr.shape[0] // 4)), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    luma = 0.0722 * small[:, :, 0] + 0.7152 * small[:, :, 1] + 0.2126 * small[:, :, 2]
    hi = np.clip((luma - 0.62) / 0.38, 0.0, 1.0)
    bloom_s = cv2.GaussianBlur(small * hi[:, :, None], (0, 0), sigmaX=7.5, sigmaY=7.5)
    bloom = cv2.resize(bloom_s, (curr_bgr.shape[1], curr_bgr.shape[0]), interpolation=cv2.INTER_LINEAR)
    decay_scale = max(0.6, min(1.3, 6.0 / max(4, min(8, decay_frames))))
    env = math.sin(tp * math.pi) ** (1.25 * decay_scale)
    base_f = base.astype(np.float32)
    halo_bgr = bloom * np.array([115.0, 165.0, 225.0], dtype=np.float32)[None, None, :] * env
    # Soft-knee compression prevents harsh white clipping
    headroom = np.clip((248.0 - base_f) / 248.0, 0.05, 1.0)
    return np.clip(base_f + halo_bgr * headroom, 0.0, 250.0).astype(np.uint8)


def apply_beat_flash_zoom_bgr(
    prev_bgr: Optional[np.ndarray],
    curr_bgr: np.ndarray,
    tp: float,
) -> np.ndarray:
    """2-4 frame downbeat-locked micro-zoom + soft non-clipping flash impulse."""
    tp = max(0.0, min(1.0, float(tp)))
    h, w = curr_bgr.shape[:2]
    zoom = 1.0 + 0.06 * (1.0 - tp)
    mat, _, _, _ = clamp_affine_inside_bounds(w, h, zoom, 0.0, 0.0, 0.0)
    zoomed = cv2.warpAffine(curr_bgr, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    if prev_bgr is not None and tp < 0.35:
        a = tp / 0.35
        zoomed = cv2.addWeighted(prev_bgr, 1.0 - a, zoomed, a, 0.0)
    flash_env = math.sin(tp * math.pi) ** 1.4
    z_f = zoomed.astype(np.float32)
    headroom = np.clip((248.0 - z_f) / 248.0, 0.05, 1.0)
    return np.clip(z_f + 46.0 * flash_env * headroom, 0.0, 250.0).astype(np.uint8)
