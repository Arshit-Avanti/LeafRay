"""LEAFRAY Pro Studio — Footage-Aware Cinematic Color Grading Engine.

Combines V2's parametric filmic S-curve, 3-way Lift/Gamma/Gain, temperature/tint,
highlight roll-off, YCrCb skin-tone protection, halation, vignette, and 35mm grain
with V1's conservative auto exposure/WB, adaptive vibrance, local contrast, and
optional .cube 3D LUT trilinear blending.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Optional, Sequence

import cv2
import numpy as np


def measure_neutral_lab(bgr_u8: np.ndarray) -> dict[str, float]:
    """Measure median CIE LAB L* [0..100] and neutral a*/b* [-128..127], excluding skin & chroma outliers."""
    h, w = bgr_u8.shape[:2]
    tw, th = max(32, min(160, w // 6)), max(18, min(90, h // 6))
    thumb = cv2.resize(bgr_u8, (tw, th), interpolation=cv2.INTER_AREA) if (w > tw or h > th) else bgr_u8
    lab = cv2.cvtColor(thumb, cv2.COLOR_BGR2LAB).astype(np.float32)
    l_100 = lab[:, :, 0] * (100.0 / 255.0)
    a_s = lab[:, :, 1] - 128.0
    b_s = lab[:, :, 2] - 128.0
    chroma = np.sqrt(a_s * a_s + b_s * b_s)

    ycrcb = cv2.cvtColor(thumb, cv2.COLOR_BGR2YCrCb)
    skin = (ycrcb[:, :, 0] > 35) & (ycrcb[:, :, 0] < 245) & (ycrcb[:, :, 1] >= 133) & (ycrcb[:, :, 1] <= 176) & (ycrcb[:, :, 2] >= 77) & (ycrcb[:, :, 2] <= 127)
    mid_mask = (l_100 >= 8.0) & (l_100 <= 92.0)
    neutral_mask = mid_mask & (chroma <= 28.0) & (~skin)

    n_px = max(1, thumb.shape[0] * thumb.shape[1])
    use_mask = neutral_mask if int(np.sum(neutral_mask)) >= max(16, int(0.05 * n_px)) else mid_mask
    if not np.any(use_mask):
        use_mask = np.ones((thumb.shape[0], thumb.shape[1]), dtype=bool)
    l_vals = l_100[mid_mask] if np.any(mid_mask) else l_100.ravel()
    return {
        "l_med": round(float(np.median(l_vals)), 3),
        "a_med": round(float(np.median(a_s[use_mask])), 3),
        "b_med": round(float(np.median(b_s[use_mask])), 3),
        "neutral_frac": round(float(np.sum(neutral_mask)) / n_px, 4),
    }


def select_sequence_wb_anchor(shot_stats: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Select cleanest climax/reveal shot as WB/exposure anchor, falling back to sequence median."""
    if not shot_stats:
        return {"anchor_shot_id": "sequence_median", "l_med": 45.0, "a_med": 0.0, "b_med": 0.0}
    clean = [
        s for s in shot_stats
        if float(s.get("clipped_mean", 0.0)) < 0.08 and 22.0 <= float(s.get("l_med", 45.0)) <= 76.0
    ]
    preferred = [
        s for s in clean
        if any(k in str(s.get("role") or "").lower() for k in ("climax", "reveal", "hero", "final"))
    ]
    pool = preferred or clean
    if pool:
        best = max(pool, key=lambda s: float(s.get("sharp_med", 0.0)))
        return {
            "anchor_shot_id": str(best.get("shot_id") or "anchor"),
            "l_med": float(best.get("l_med", 45.0)),
            "a_med": float(best.get("a_med", 0.0)),
            "b_med": float(best.get("b_med", 0.0)),
        }
    return {
        "anchor_shot_id": "sequence_median",
        "l_med": round(float(np.median([float(s.get("l_med", 45.0)) for s in shot_stats])), 3),
        "a_med": round(float(np.median([float(s.get("a_med", 0.0)) for s in shot_stats])), 3),
        "b_med": round(float(np.median([float(s.get("b_med", 0.0)) for s in shot_stats])), 3),
    }


def compute_shot_lab_correction(
    shot_lab: dict[str, float],
    anchor: dict[str, Any],
    *,
    is_moody: bool = False,
) -> dict[str, Any]:
    """Compute bounded pre-LUT exposure_gain [0.85, 1.18] and wb_delta_ab [-8.0, +8.0]."""
    shot_l = max(12.0, float(shot_lab.get("l_med", 45.0)))
    anch_l = max(12.0, float(anchor.get("l_med", 45.0)))
    raw_gain = anch_l / shot_l
    gain = float(max(0.85, min(1.18, raw_gain)))
    if (is_moody or shot_l < 28.0) and gain > 1.0:
        # Preserve intentionally dark/moody shadow mood without washing out
        gain = 1.0 + (gain - 1.0) * 0.45
    gain = float(max(0.85, min(1.18, gain)))

    da = float(max(-8.0, min(8.0, float(anchor.get("a_med", 0.0)) - float(shot_lab.get("a_med", 0.0)))))
    db = float(max(-8.0, min(8.0, float(anchor.get("b_med", 0.0)) - float(shot_lab.get("b_med", 0.0)))))
    return {
        "wb_anchor_shot_id": str(anchor.get("anchor_shot_id") or "sequence_median"),
        "exposure_gain": round(gain, 4),
        "wb_delta_ab": [round(da, 3), round(db, 3)],
    }


def _load_cube_lut(path: Path) -> Optional[tuple[np.ndarray, int]]:
    """Parse a standard 3D .cube LUT file into (size^3, 3) float32 array and N."""
    if not path.is_file():
        return None
    size = 0
    rows: list[list[float]] = []
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.upper().startswith("LUT_3D_SIZE"):
            size = int(line.split()[-1])
            continue
        if line.upper().startswith(("TITLE", "DOMAIN_MIN", "DOMAIN_MAX")):
            continue
        parts = line.split()
        if len(parts) == 3:
            try:
                rows.append([float(parts[0]), float(parts[1]), float(parts[2])])
            except ValueError:
                continue
    if size < 2 or len(rows) != size ** 3:
        return None
    arr = np.array(rows, dtype=np.float32).reshape((size, size, size, 3))
    return arr, size


def _apply_3d_lut_trilinear(rgb01: np.ndarray, lut: np.ndarray, size: int) -> np.ndarray:
    """Fast trilinear interpolation of RGB float32 [0,1] through a (N,N,N,3) .cube table."""
    # .cube order: R varies fastest, G middle, B slowest => indexed [b, g, r]
    scaled = np.clip(rgb01, 0.0, 1.0) * (size - 1)
    r = scaled[:, :, 0]
    g = scaled[:, :, 1]
    b = scaled[:, :, 2]

    r0 = np.floor(r).astype(np.int32)
    g0 = np.floor(g).astype(np.int32)
    b0 = np.floor(b).astype(np.int32)
    r1 = np.minimum(r0 + 1, size - 1)
    g1 = np.minimum(g0 + 1, size - 1)
    b1 = np.minimum(b0 + 1, size - 1)

    fr = (r - r0)[:, :, None]
    fg = (g - g0)[:, :, None]
    fb = (b - b0)[:, :, None]

    c000 = lut[b0, g0, r0]
    c001 = lut[b0, g0, r1]
    c010 = lut[b0, g1, r0]
    c011 = lut[b0, g1, r1]
    c100 = lut[b1, g0, r0]
    c101 = lut[b1, g0, r1]
    c110 = lut[b1, g1, r0]
    c111 = lut[b1, g1, r1]

    c00 = c000 * (1.0 - fr) + c001 * fr
    c01 = c010 * (1.0 - fr) + c011 * fr
    c10 = c100 * (1.0 - fr) + c101 * fr
    c11 = c110 * (1.0 - fr) + c111 * fr

    c0 = c00 * (1.0 - fg) + c01 * fg
    c1 = c10 * (1.0 - fg) + c11 * fg
    return np.clip(c0 * (1.0 - fb) + c1 * fb, 0.0, 1.0)


class CinematicGrader:
    def __init__(self, config: dict, repo_root: Optional[Path] = None):
        self.cfg = dict(config or {})
        self._vignette_cache: dict[tuple[int, int, float], np.ndarray] = {}
        self._grain_cache: dict[tuple[int, int, float], list[np.ndarray]] = {}
        self._rng = np.random.default_rng(42)
        self._lut_data: Optional[tuple[np.ndarray, int]] = None
        lut_path_str = str(self.cfg.get("lut_path") or "").strip()
        if lut_path_str:
            p = Path(lut_path_str)
            if not p.is_absolute() and repo_root is not None:
                p = repo_root / p
            if not p.is_file():
                alt = Path(r"D:\LeafRayData\ag02\acquired_resources\luts") / Path(lut_path_str).name
                if alt.is_file():
                    p = alt
            self._lut_data = _load_cube_lut(p)

    def _get_vignette_u8(self, h: int, w: int, strength: float) -> np.ndarray:
        key = (h, w, round(strength, 3))
        if key not in self._vignette_cache:
            y = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
            x = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
            r2 = (x * x) * 0.85 + (y * y) * 1.05
            vig = 1.0 - strength * np.clip((r2 - 0.25) / 1.25, 0.0, 1.0) ** 1.6
            vig_u8 = np.clip(vig * 255.0 + 0.5, 0, 255).astype(np.uint8)
            self._vignette_cache[key] = cv2.merge([vig_u8, vig_u8, vig_u8])
        return self._vignette_cache[key]

    def _get_grain_u8(self, h: int, w: int, grain: float, frame_idx: int) -> tuple[np.ndarray, np.ndarray]:
        """Return precomputed positive/negative uint8 film grain planes (8 rotating patterns)."""
        key = (h, w, round(grain, 3))
        if key not in self._grain_cache:
            tiles: list[np.ndarray] = []
            sw, sh = max(32, w // 2), max(18, h // 2)
            for _ in range(8):
                g_s = self._rng.normal(0.0, grain * 11.5, (sh, sw)).astype(np.float32)
                g_f = cv2.resize(g_s, (w, h), interpolation=cv2.INTER_LINEAR)
                pos = np.clip(g_f, 0.0, 64.0).astype(np.uint8)
                neg = np.clip(-g_f, 0.0, 64.0).astype(np.uint8)
                tiles.append((cv2.merge([pos, pos, pos]), cv2.merge([neg, neg, neg])))
            self._grain_cache[key] = tiles
        bank = self._grain_cache[key]
        return bank[frame_idx % len(bank)]

    @staticmethod
    def _skin_mask(bgr_u8: np.ndarray) -> Optional[np.ndarray]:
        h, w = bgr_u8.shape[:2]
        sw, sh = max(64, w // 6), max(36, h // 6)
        small = cv2.resize(bgr_u8, (sw, sh), interpolation=cv2.INTER_AREA)
        ycrcb = cv2.cvtColor(small, cv2.COLOR_BGR2YCrCb)
        y, cr, cb = ycrcb[:, :, 0], ycrcb[:, :, 1], ycrcb[:, :, 2]
        mask_s = (
            (y > 35) & (y < 245) &
            (cr >= 133) & (cr <= 176) &
            (cb >= 77) & (cb <= 127)
        ).astype(np.float32)
        if float(np.max(mask_s)) < 0.05:
            return None
        mask_s = cv2.GaussianBlur(mask_s, (7, 7), 0)
        return cv2.resize(mask_s, (w, h), interpolation=cv2.INTER_LINEAR)

    def grade_frame(
        self,
        bgr_u8: np.ndarray,
        override: Optional[dict] = None,
        frame_idx: int = 0,
        *,
        defer_finishing_pass: bool = False,
    ) -> np.ndarray:
        cfg = self.cfg if not override else {**self.cfg, **override}
        h, w = bgr_u8.shape[:2]

        # 0a. Pre-LUT shot-to-shot CIE LAB WB normalization (bounded [-8, +8] LAB units)
        wb_delta = cfg.get("wb_delta_ab") or (0.0, 0.0)
        da = float(max(-8.0, min(8.0, wb_delta[0]))) if len(wb_delta) >= 2 else 0.0
        db = float(max(-8.0, min(8.0, wb_delta[1]))) if len(wb_delta) >= 2 else 0.0
        work_bgr = bgr_u8
        if abs(da) > 0.25 or abs(db) > 0.25:
            lab = cv2.cvtColor(bgr_u8, cv2.COLOR_BGR2LAB).astype(np.int16)
            lab[:, :, 1] = np.clip(lab[:, :, 1] + int(round(da)), 0, 255)
            lab[:, :, 2] = np.clip(lab[:, :, 2] + int(round(db)), 0, 255)
            work_bgr = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)

        # 0b. Optional conservative auto-exposure & white-balance pre-correction (thumbnail stats)
        auto_str = float(cfg.get("auto_exposure_wb", 0.0))
        gains_bgr = np.ones(3, dtype=np.float32)
        auto_gamma = 1.0
        if auto_str > 0.01:
            tw, th = max(32, min(160, w // 8)), max(18, min(90, h // 8))
            thumb = cv2.resize(work_bgr, (tw, th), interpolation=cv2.INTER_AREA).astype(np.float32) * (1.0 / 255.0)
            luma0 = 0.0722 * thumb[:, :, 0] + 0.7152 * thumb[:, :, 1] + 0.2126 * thumb[:, :, 2]
            mid = (luma0 > 0.15) & (luma0 < 0.85)
            if np.any(mid):
                means = np.mean(thumb[mid], axis=0)
                avg = float(np.mean(means))
                gains_bgr = (1.0 + (np.clip(avg / np.maximum(means, 1e-4), 0.80, 1.22) - 1.0) * auto_str).astype(np.float32)
            med = float(np.median(luma0))
            if 0.05 < med < 0.82:
                auto_gamma = 1.0 + (float(np.clip(math.log(0.42) / math.log(max(med, 0.05)), 0.72, 1.38)) - 1.0) * auto_str

        # 1-5: Bake ExposureGain + Auto-WB + Auto-Gamma + EV + Temp/Tint + Rolloff + Lift/Gamma/Gain + S-Curve into 256x3 BGR LUT
        exp_gain = float(max(0.85, min(1.18, cfg.get("exposure_gain", 1.0))))
        ev = float(cfg.get("exposure_ev", 0.0))
        temp = float(cfg.get("temperature", 0.0))
        tint = float(cfg.get("tint", 0.0))
        rolloff = float(cfg.get("highlight_rolloff", 0.35))
        lift = np.array(cfg.get("lift_rgb", [0.0, 0.0, 0.0]), dtype=np.float32)[::-1]  # BGR
        gamma_c = np.array(cfg.get("gamma_rgb", [1.0, 1.0, 1.0]), dtype=np.float32)[::-1]
        gain_c = np.array(cfg.get("gain_rgb", [1.0, 1.0, 1.0]), dtype=np.float32)[::-1]
        contrast = float(cfg.get("contrast", 1.0))

        ev_mul = (2.0 ** ev) * exp_gain
        # Temp warms Red & cools Blue; in BGR index 0=B, 1=G, 2=R
        temp_bgr = np.array([
            ev_mul * gains_bgr[0] * (1.0 - 0.14 * temp + 0.05 * tint),
            ev_mul * gains_bgr[1] * (1.0 - 0.08 * tint),
            ev_mul * gains_bgr[2] * (1.0 + 0.14 * temp + 0.05 * tint),
        ], dtype=np.float32)

        x = np.linspace(0.0, 1.0, 256, dtype=np.float32)[:, None]
        if abs(auto_gamma - 1.0) > 1e-3:
            x = np.power(x, auto_gamma)
        c_curve = np.clip(x * temp_bgr[None, :], 0.0, 1.5)
        if rolloff > 0.0:
            knee = 0.72
            over = np.maximum(c_curve - knee, 0.0)
            c_curve = np.where(c_curve > knee, knee + over / (1.0 + over * (2.2 * rolloff)), c_curve)
        c_curve = np.clip(c_curve, 0.0, 1.0)
        if np.any(np.abs(lift) > 1e-4) or np.any(np.abs(gain_c - 1.0) > 1e-4):
            c_curve = c_curve * gain_c[None, :] + lift[None, :] * (1.0 - c_curve)
        if np.any(np.abs(gamma_c - 1.0) > 1e-3):
            c_curve = np.power(np.clip(c_curve, 1e-5, 1.0), 1.0 / np.clip(gamma_c, 0.4, 2.5)[None, :])
        if abs(contrast - 1.0) > 1e-3:
            c_curve = np.clip(0.44 + (c_curve - 0.44) * contrast, 0.0, 1.0)
            toe = 0.015 * max(contrast - 1.0, 0.0)
            if toe > 0.0:
                c_curve = c_curve * (1.0 - toe) + toe * 0.35

        lut_u8 = np.clip(c_curve * 255.0 + 0.5, 0, 255).astype(np.uint8).reshape((1, 256, 3))
        out = cv2.LUT(work_bgr, lut_u8)

        # 6. Saturation via 3x3 luminance-preserving AVX2 matrix transform (9.7ms!)
        sat = float(cfg.get("saturation", 1.0))
        if abs(sat - 1.0) > 1e-3:
            # Rec.709 weights in BGR order: [0.0722, 0.7152, 0.2126]
            lw = np.array([0.0722, 0.7152, 0.2126], dtype=np.float32)
            mat = (1.0 - sat) * np.vstack([lw, lw, lw]) + np.eye(3, dtype=np.float32) * sat
            out = cv2.transform(out, mat)

        # 6b. Optional 3D .cube LUT blend
        lut_int = float(cfg.get("lut_intensity", 0.0))
        if self._lut_data is not None and lut_int > 0.01:
            lut_arr, lut_n = self._lut_data
            rgb_f = out[:, :, ::-1].astype(np.float32) * (1.0 / 255.0)
            lut_out = _apply_3d_lut_trilinear(rgb_f, lut_arr, lut_n)
            blended_rgb = rgb_f * (1.0 - lut_int) + lut_out * lut_int
            out = np.clip(blended_rgb[:, :, ::-1] * 255.0 + 0.5, 0, 255).astype(np.uint8)

        # 7. Skin-tone protection (only when skin exists; preserves natural chromaticity while keeping graded luma)
        skin_prot = float(cfg.get("skin_tone_protection", 0.0))
        if skin_prot > 0.01:
            smask = self._skin_mask(work_bgr)
            if smask is not None:
                smask *= skin_prot
                out = cv2.blendLinear(work_bgr, out, smask, 1.0 - smask)

        if defer_finishing_pass:
            return out
        return self.finish_frame(out, override=override, frame_idx=frame_idx)

    def finish_frame(self, bgr_u8: np.ndarray, override: Optional[dict] = None, frame_idx: int = 0) -> np.ndarray:
        """Apply optical finishing pass (halation, vignette, 35mm film grain) post-composite."""
        cfg = self.cfg if not override else {**self.cfg, **override}
        h, w = bgr_u8.shape[:2]
        out = bgr_u8

        if cfg.get("preset") == "car_night_cinema":
            luminance = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
            bright = np.where(luminance > 0.85, luminance, 0.0)
            glow = cv2.GaussianBlur(bright, (0, 0), 14.0) * 0.35
            out = np.clip(out.astype(np.float32) + (255.0 - out) * glow[..., None], 0, 255).astype(np.uint8)

        # 8. Anamorphic Warm Halation on bright speculars (quarter-res blur + C++ saturate add)
        halation = float(cfg.get("halation_strength", 0.0))
        if halation > 0.01:
            sw, sh = max(32, w // 6), max(18, h // 6)
            small_g = cv2.resize(cv2.cvtColor(out, cv2.COLOR_BGR2GRAY), (sw, sh), interpolation=cv2.INTER_AREA)
            bright = np.clip((small_g.astype(np.float32) - 199.0) * (1.0 / 56.0), 0.0, 1.0)
            if float(np.max(bright)) > 1e-3:
                bloom_s = cv2.GaussianBlur(bright, (0, 0), 5.0)
                bloom = cv2.resize(bloom_s, (w, h), interpolation=cv2.INTER_LINEAR)
                hal_bgr = np.zeros_like(out)
                hal_bgr[:, :, 2] = np.clip(bloom * (halation * 165.0), 0, 255).astype(np.uint8)
                hal_bgr[:, :, 1] = np.clip(bloom * (halation * 72.0), 0, 255).astype(np.uint8)
                hal_bgr[:, :, 0] = np.clip(bloom * (halation * 20.0), 0, 255).astype(np.uint8)
                out = cv2.add(out, hal_bgr)

        # 9. Cinematic Vignette (cached uint8 multiply)
        vig_str = float(cfg.get("vignette_strength", 0.0))
        if vig_str > 0.01:
            out = cv2.multiply(out, self._get_vignette_u8(h, w, vig_str), scale=1.0 / 255.0)

        # 10. Fine organic 35mm film grain (cached rotating pos/neg patterns)
        grain = float(cfg.get("film_grain", 0.0))
        if grain > 0.001:
            g_pos, g_neg = self._get_grain_u8(h, w, grain, frame_idx)
            out = cv2.subtract(cv2.add(out, g_pos), g_neg)

        return out
