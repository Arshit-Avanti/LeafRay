"""LEAFRAY Pro Studio — Unified VFX, Tracking, Segmentation, Lighting & Optical Effects.

Combines:
- MediaPipe Tasks (ImageSegmenter, PoseLandmarker, FaceDetector)
- V2 temporal EMA matte smoothing, perspective ground homography, ambient tinting,
  contact shadows, and directional motion blur
- V1 volumetric light shafts, anamorphic horizontal flares, trauma camera shake,
  radial shockwave displacement, angled light-edge mask wipes, procedural smoke,
  atmospheric bokeh particles, energy arcs, and Lucas-Kanade optical flow tracking.
"""

from __future__ import annotations

from collections import deque
import math
from dataclasses import dataclass
import os
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np

def _ensure_mediapipe():
    import mediapipe as mp
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision as mp_vision
    return mp, mp_python, mp_vision


def refine_matte_guided_filter(
    mask_f32: np.ndarray,
    guide_bgr_u8: np.ndarray,
    *,
    radius: int = 6,
    eps: float = 1e-3,
    subsample: int = 2,
) -> np.ndarray:
    """Fast RGB Guided Filter (He & Sun) guided by the full-resolution BGR/RGB frame
    so upscaled MediaPipe matte edges snap cleanly to skin, clothing, and props.
    """
    h, w = guide_bgr_u8.shape[:2]
    if mask_f32.shape[0] != h or mask_f32.shape[1] != w:
        mask = cv2.resize(mask_f32.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
    else:
        mask = mask_f32.astype(np.float32)

    active = (mask > 0.005).astype(np.uint8)
    nz = cv2.findNonZero(active)
    if nz is None:
        return np.zeros((h, w), dtype=np.float32)

    rx, ry, rw, rh = cv2.boundingRect(nz)
    pad = max(12, int(radius) * 2 + 4)
    x0, y0 = max(0, rx - pad), max(0, ry - pad)
    x1, y1 = min(w, rx + rw + pad), min(h, ry + rh + pad)
    roi_w, roi_h = x1 - x0, y1 - y0
    if roi_w < 16 or roi_h < 16:
        return np.clip(mask, 0.0, 1.0)

    guide_roi = guide_bgr_u8[y0:y1, x0:x1].astype(np.float32) * (1.0 / 255.0)
    mask_roi = mask[y0:y1, x0:x1]

    s = max(1, int(subsample))
    sw = max(16, roi_w // s)
    sh = max(16, roi_h // s)
    if s > 1 and roi_w >= 48 and roi_h >= 48:
        I_sub = cv2.resize(guide_roi, (sw, sh), interpolation=cv2.INTER_AREA)
        p_sub = cv2.resize(mask_roi, (sw, sh), interpolation=cv2.INTER_AREA)
        r_sub = max(2, int(round(radius / s)))
    else:
        I_sub = guide_roi
        p_sub = mask_roi
        r_sub = max(2, int(radius))

    k = (2 * r_sub + 1, 2 * r_sub + 1)
    Ib, Ig, Ir = cv2.split(I_sub)
    mIb = cv2.boxFilter(Ib, -1, k)
    mIg = cv2.boxFilter(Ig, -1, k)
    mIr = cv2.boxFilter(Ir, -1, k)
    mp = cv2.boxFilter(p_sub, -1, k)

    crr = cv2.boxFilter(Ir * Ir, -1, k) - mIr * mIr + eps
    crg = cv2.boxFilter(Ir * Ig, -1, k) - mIr * mIg
    crb = cv2.boxFilter(Ir * Ib, -1, k) - mIr * mIb
    cgg = cv2.boxFilter(Ig * Ig, -1, k) - mIg * mIg + eps
    cgb = cv2.boxFilter(Ig * Ib, -1, k) - mIg * mIb
    cbb = cv2.boxFilter(Ib * Ib, -1, k) - mIb * mIb + eps

    crp = cv2.boxFilter(Ir * p_sub, -1, k) - mIr * mp
    cgp = cv2.boxFilter(Ig * p_sub, -1, k) - mIg * mp
    cbp = cv2.boxFilter(Ib * p_sub, -1, k) - mIb * mp

    cof00 = cgg * cbb - cgb * cgb
    cof01 = crb * cgb - crg * cbb
    cof02 = crg * cgb - crb * cgg
    cof11 = crr * cbb - crb * crb
    cof12 = crb * crg - crr * cgb
    cof22 = crr * cgg - crg * crg

    det = crr * cof00 + crg * cof01 + crb * cof02
    det = np.where(np.abs(det) < 1e-7, 1e-7, det)

    ar = (cof00 * crp + cof01 * cgp + cof02 * cbp) / det
    ag = (cof01 * crp + cof11 * cgp + cof12 * cbp) / det
    ab = (cof02 * crp + cof12 * cgp + cof22 * cbp) / det
    b = mp - ar * mIr - ag * mIg - ab * mIb

    mar = cv2.boxFilter(ar, -1, k)
    mag = cv2.boxFilter(ag, -1, k)
    mab = cv2.boxFilter(ab, -1, k)
    mb = cv2.boxFilter(b, -1, k)
    if mar.shape[1] != roi_w or mar.shape[0] != roi_h:
        mar = cv2.resize(mar, (roi_w, roi_h), interpolation=cv2.INTER_LINEAR)
        mag = cv2.resize(mag, (roi_w, roi_h), interpolation=cv2.INTER_LINEAR)
        mab = cv2.resize(mab, (roi_w, roi_h), interpolation=cv2.INTER_LINEAR)
        mb = cv2.resize(mb, (roi_w, roi_h), interpolation=cv2.INTER_LINEAR)

    # Full-resolution RGB frame guides the upscaled linear coefficients
    q_roi = np.clip(
        mab * guide_roi[:, :, 0] + mag * guide_roi[:, :, 1] + mar * guide_roi[:, :, 2] + mb,
        0.0,
        1.0,
    ).astype(np.float32)

    out = np.zeros((h, w), dtype=np.float32)
    out[y0:y1, x0:x1] = q_roi
    return out


def erode_text_occlusion_mask(fg_mask: np.ndarray, erode_px: int = 2) -> np.ndarray:
    """Compute the background text-visibility mask (1 - fg_mask) and apply a 1-2 px
    morphological erode so behind-subject text never bleeds onto the subject.
    """
    text_vis = 1.0 - np.clip(fg_mask.astype(np.float32), 0.0, 1.0)
    px = max(0, min(3, int(erode_px)))
    if px <= 0:
        return text_vis
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    return cv2.erode(text_vis, kernel, iterations=px)


def tighten_birefnet_alpha(alpha: np.ndarray, previous: Optional[np.ndarray] = None) -> np.ndarray:
    """Make confident foreground opaque, close small holes, then smooth temporal edges."""
    alpha = np.clip((alpha - 0.20) / 0.45, 0.0, 1.0)
    alpha = cv2.morphologyEx(alpha, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    if previous is not None and previous.shape == alpha.shape:
        alpha = 0.75 * alpha + 0.25 * previous
    return alpha


class OnnxMatteProvider:
    """Optional local ONNX matte provider (e.g. RVM / BiRefNet-lite) gated by 16 GiB RAM guard.

    Never auto-downloads weights; falls back seamlessly to MediaPipe SubjectSegmenter when absent.
    """

    DEFAULT_MODELS = (
        Path(r"D:\LeafRayData\models\birefnet\birefnet_lite.onnx"),
        Path(r"D:\LeafRayData\models\birefnet_lite.onnx"),
        Path(r"D:\LeafRayData\models\rvm_mobilenetv3.onnx"),
    )

    def __init__(self, model_path: Optional[str | Path] = None, min_avail_mb: int = 1536):
        self.model_path: Optional[Path] = Path(model_path) if model_path else next((p for p in self.DEFAULT_MODELS if p.is_file()), None)
        self.session = None
        self.provider_name = "mediapipe_guided_filter"
        self._input_name = ""
        self._rec: list[np.ndarray] = []
        self._previous_alpha: Optional[np.ndarray] = None
        self._previous_gray: Optional[np.ndarray] = None
        self._frames_since_inference = 0
        self._remap_grid: Optional[tuple[np.ndarray, np.ndarray]] = None
        if self.model_path is None or not self.model_path.is_file():
            return
        if os.environ.get("LEAFRAY_ONNX_MATTE_AUTHORIZED", "1") != "1":
            return
        try:
            from leafray_worker.resources import available_memory_bytes

            if available_memory_bytes() < int(min_avail_mb) * (1024 * 1024):
                return
        except Exception:
            pass
        try:
            import onnxruntime as ort  # type: ignore

            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 4
            self.session = ort.InferenceSession(str(self.model_path), sess_options=opts, providers=["CPUExecutionProvider"])
            self._input_name = self.session.get_inputs()[0].name
            self.provider_name = f"onnx:{self.model_path.name}"
        except Exception:
            self.session = None
            self.provider_name = "mediapipe_guided_filter"

    @property
    def is_available(self) -> bool:
        return self.session is not None

    def _propagate_alpha(self, gray: np.ndarray, height: int, width: int) -> Optional[np.ndarray]:
        if self._previous_gray is None or self._previous_alpha is None or self._previous_alpha.shape != (height, width):
            return None
        # Estimate backwards flow from the current frame to the previous matte.
        flow = cv2.calcOpticalFlowFarneback(gray, self._previous_gray, None, 0.5, 2, 15, 2, 5, 1.1, 0)
        small_h, small_w = gray.shape
        flow = cv2.resize(flow, (width, height), interpolation=cv2.INTER_LINEAR)
        if self._remap_grid is None or self._remap_grid[0].shape != (height, width):
            self._remap_grid = np.meshgrid(np.arange(width, dtype=np.float32), np.arange(height, dtype=np.float32))
        grid_x, grid_y = self._remap_grid
        return cv2.remap(self._previous_alpha, grid_x + flow[..., 0] * (width / small_w),
                         grid_y + flow[..., 1] * (height / small_h), cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_CONSTANT)

    def get_mask(self, bgr_u8: np.ndarray) -> Optional[np.ndarray]:
        if self.session is None:
            return None
        h, w = bgr_u8.shape[:2]
        birefnet = "birefnet" in self.model_path.name.lower()
        propagated = None
        gray = None
        if birefnet:
            gray = cv2.resize(cv2.cvtColor(bgr_u8, cv2.COLOR_BGR2GRAY), (192, 192), interpolation=cv2.INTER_AREA)
            if self._previous_gray is not None and float(cv2.absdiff(gray, self._previous_gray).mean()) < 30.0:
                propagated = self._propagate_alpha(gray, h, w)
            # A 1024px CPU inference is expensive. Re-anchor at most six frames apart;
            # use motion-aligned alpha between keyframes and re-infer on scene changes.
            if propagated is not None and self._frames_since_inference < 5:
                self._frames_since_inference += 1
                self._previous_gray = gray
                self._previous_alpha = propagated
                return propagated
        inp = self.session.get_inputs()[0]
        shape = inp.shape
        th = int(shape[2]) if len(shape) >= 4 and isinstance(shape[2], int) and shape[2] > 0 else 512
        tw = int(shape[3]) if len(shape) >= 4 and isinstance(shape[3], int) and shape[3] > 0 else 512
        rgb = cv2.cvtColor(cv2.resize(bgr_u8, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        if birefnet:
            mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
            std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
            rgb = (rgb - mean) / std
        blob = np.transpose(rgb, (2, 0, 1))[None, :, :, :].astype(np.float32)
        outputs = self.session.run(None, {self._input_name: blob})
        alpha = np.squeeze(outputs[0]).astype(np.float32)
        if alpha.ndim == 3:
            alpha = alpha[0]
        if alpha.max() > 1.05 or alpha.min() < -0.05:
            alpha = 1.0 / (1.0 + np.exp(-np.clip(alpha, -10.0, 10.0)))
        alpha = np.clip(alpha, 0.0, 1.0)
        if alpha.shape[:2] != (h, w):
            alpha = cv2.resize(alpha, (w, h), interpolation=cv2.INTER_LINEAR)
        alpha = refine_matte_guided_filter(alpha, bgr_u8, radius=5, eps=1e-3)
        if birefnet:
            alpha = tighten_birefnet_alpha(alpha, propagated)
            self._previous_alpha = alpha.copy()
            self._previous_gray = gray
            self._frames_since_inference = 0
        return alpha

    def reset_temporal(self) -> None:
        self._rec.clear()
        self._previous_alpha = None
        self._previous_gray = None
        self._frames_since_inference = 0

    def close(self) -> None:
        import gc

        self.session = None
        gc.collect()


def create_matte_segmenter(
    mp_model_path: str,
    *,
    onnx_model_path: Optional[str | Path] = None,
    threshold: float = 0.48,
    temporal_alpha: float = 0.68,
    edge_feather_px: int = 5,
):
    """Return OnnxMatteProvider if operator-approved local .onnx + RAM guard allow, else MediaPipe SubjectSegmenter."""
    onnx_prov = OnnxMatteProvider(onnx_model_path)
    if onnx_prov.is_available:
        return onnx_prov, onnx_prov.provider_name
    return SubjectSegmenter(
        model_path=mp_model_path,
        threshold=threshold,
        temporal_alpha=temporal_alpha,
        edge_feather_px=edge_feather_px,
    ), "mediapipe_guided_filter"


class SubjectSegmenter:
    """Temporally smoothed foreground/background human matte extractor."""

    def __init__(
        self,
        model_path: str,
        threshold: float = 0.48,
        temporal_alpha: float = 0.68,
        edge_feather_px: int = 5,
    ):
        mp, mp_python, mp_vision = _ensure_mediapipe()
        self._mp = mp
        base_options = mp_python.BaseOptions(model_asset_path=str(model_path))
        options = mp_vision.ImageSegmenterOptions(
            base_options=base_options,
            output_category_mask=False,
            output_confidence_masks=True,
        )
        self.segmenter = mp_vision.ImageSegmenter.create_from_options(options)
        self.threshold = float(threshold)
        self.temporal_alpha = float(temporal_alpha)
        self.edge_feather_px = max(1, int(edge_feather_px) | 1)
        self._mask_history: deque[np.ndarray] = deque(maxlen=3)
        self._prev_mask: Optional[np.ndarray] = None

    def reset_temporal(self) -> None:
        self._mask_history.clear()
        self._prev_mask = None

    def _apply_3frame_ema(self, curr: np.ndarray) -> np.ndarray:
        if self._mask_history and self._mask_history[-1].shape != curr.shape:
            self._mask_history.clear()
        self._mask_history.append(curr.copy())
        n = len(self._mask_history)
        if n == 1:
            smoothed = curr
        elif n == 2:
            a = float(np.clip(self.temporal_alpha, 0.45, 0.85))
            smoothed = a * self._mask_history[1] + (1.0 - a) * self._mask_history[0]
        else:
            a = float(np.clip(self.temporal_alpha, 0.45, 0.80))
            w0 = a
            w1 = (1.0 - a) * 0.68
            w2 = (1.0 - a) * 0.32
            smoothed = (
                w0 * self._mask_history[2]
                + w1 * self._mask_history[1]
                + w2 * self._mask_history[0]
            )
        out = np.clip(smoothed, 0.0, 1.0).astype(np.float32)
        self._prev_mask = out
        return out

    def get_mask(self, bgr_u8: np.ndarray) -> np.ndarray:
        """Returns float32 foreground matte in [0, 1], shape (H, W) refined at full resolution."""
        h, w = bgr_u8.shape[:2]
        sw = min(640, w)
        sh = max(144, int(round(h * (sw / max(w, 1)))))
        small_bgr = cv2.resize(bgr_u8, (sw, sh), interpolation=cv2.INTER_AREA) if (sw != w or sh != h) else bgr_u8
        rgb = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2RGB)
        mp_img = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        res = self.segmenter.segment(mp_img)
        if not res.confidence_masks:
            return np.zeros((h, w), dtype=np.float32)

        if len(res.confidence_masks) >= 5:
            bg = res.confidence_masks[0].numpy_view().astype(np.float32)
            conf = np.clip(1.0 - bg, 0.0, 1.0)
        elif len(res.confidence_masks) > 1:
            conf = res.confidence_masks[1].numpy_view().astype(np.float32)
        else:
            conf = res.confidence_masks[0].numpy_view().astype(np.float32)

        if conf.shape[0] != sh or conf.shape[1] != sw:
            conf = cv2.resize(conf, (sw, sh), interpolation=cv2.INTER_LINEAR)

        # Soft S-curve around threshold + morphological cleanup for props/limbs
        soft = np.clip((conf - (self.threshold - 0.14)) / 0.28, 0.0, 1.0)
        k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        soft = cv2.morphologyEx(soft, cv2.MORPH_OPEN, k_open)
        soft = cv2.morphologyEx(soft, cv2.MORPH_CLOSE, k_close)

        # Upscale cleaned MediaPipe mask and refine with full-res RGB Guided Filter
        if sw != w or sh != h:
            soft = cv2.resize(soft, (w, h), interpolation=cv2.INTER_LINEAR)
        soft = refine_matte_guided_filter(soft, bgr_u8, radius=6, eps=1e-3)

        return self._apply_3frame_ema(soft)

    def close(self) -> None:
        self.segmenter.close()


class PoseTracker:
    """Tracks moving-subject body joints & computes smoothed velocity telemetry."""

    JOINT_MAP = {
        "nose": 0,
        "left_shoulder": 11,
        "right_shoulder": 12,
        "left_elbow": 13,
        "right_elbow": 14,
        "left_wrist": 15,
        "right_wrist": 16,
        "left_hip": 23,
        "right_hip": 24,
        "left_ankle": 27,
        "right_ankle": 28,
    }

    def __init__(self, model_path: str):
        mp, mp_python, mp_vision = _ensure_mediapipe()
        self._mp = mp
        base_options = mp_python.BaseOptions(model_asset_path=str(model_path))
        options = mp_vision.PoseLandmarkerOptions(
            base_options=base_options,
            num_poses=2,
            min_pose_detection_confidence=0.35,
            min_tracking_confidence=0.35,
        )
        self.detector = mp_vision.PoseLandmarker.create_from_options(options)
        self._prev_pts: dict[str, tuple[float, float]] = {}
        self._prev_norm_pts: dict[str, tuple[float, float]] = {}
        self._ema_norm_vel: float = 0.0
        self._prev_ema_vel: float = 0.0

    def track(self, bgr_u8: np.ndarray, fps: float = 30.0) -> dict:
        h, w = bgr_u8.shape[:2]
        rgb = cv2.cvtColor(bgr_u8, cv2.COLOR_BGR2RGB)
        mp_img = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        res = self.detector.detect(mp_img)
        if not res.pose_landmarks:
            self.reset_temporal()
            return {
                "detected": False,
                "joints": {},
                "joints_norm": {},
                "peak_velocity_px_s": 0.0,
                "norm_velocity": 0.0,
                "norm_accel": 0.0,
                "active_joint": "right_wrist",
                "center": (w * 0.5, h * 0.5),
            }

        best_pose = max(res.pose_landmarks, key=lambda lm: max(p.y for p in lm) - min(p.y for p in lm))
        joints = {}
        joints_norm = {}
        peak_vel = 0.0
        best_norm_vel = 0.0
        active_joint = "right_wrist"
        tracked_vel_joints = ("left_wrist", "right_wrist", "left_elbow", "right_elbow", "left_ankle", "right_ankle")
        for name, idx in self.JOINT_MAP.items():
            lm = best_pose[idx]
            nx, ny = float(lm.x), float(lm.y)
            px, py = nx * w, ny * h
            if name in self._prev_pts:
                ox, oy = self._prev_pts[name]
                onx, ony = self._prev_norm_pts[name]
                px = 0.65 * px + 0.35 * ox
                py = 0.65 * py + 0.35 * oy
                nx = 0.65 * nx + 0.35 * onx
                ny = 0.65 * ny + 0.35 * ony
                vel = float(np.hypot(px - ox, py - oy) * fps)
                nvel = float(np.hypot(nx - onx, ny - ony) * fps)
                if "wrist" in name or "elbow" in name:
                    peak_vel = max(peak_vel, vel)
                if name in tracked_vel_joints and float(lm.visibility) > 0.30 and nvel > best_norm_vel:
                    best_norm_vel = nvel
                    active_joint = name
            self._prev_pts[name] = (px, py)
            self._prev_norm_pts[name] = (nx, ny)
            joints[name] = (round(px, 2), round(py, 2), round(float(lm.visibility), 3))
            joints_norm[name] = (round(nx, 4), round(ny, 4), round(float(lm.visibility), 3))

        # Torso midpoint (shoulders + hips) contribution to normalized velocity
        t_nx = 0.25 * (joints_norm["left_shoulder"][0] + joints_norm["right_shoulder"][0] + joints_norm["left_hip"][0] + joints_norm["right_hip"][0])
        t_ny = 0.25 * (joints_norm["left_shoulder"][1] + joints_norm["right_shoulder"][1] + joints_norm["left_hip"][1] + joints_norm["right_hip"][1])
        if "_torso" in self._prev_norm_pts:
            tnx0, tny0 = self._prev_norm_pts["_torso"]
            t_nvel = float(np.hypot(t_nx - tnx0, t_ny - tny0) * fps)
            best_norm_vel = max(best_norm_vel, t_nvel)
        self._prev_norm_pts["_torso"] = (t_nx, t_ny)
        joints_norm["torso"] = (round(t_nx, 4), round(t_ny, 4), 1.0)

        # 3-frame EMA smoothing (alpha = 2 / (3 + 1) = 0.5)
        self._prev_ema_vel = self._ema_norm_vel
        self._ema_norm_vel = 0.5 * best_norm_vel + 0.5 * self._ema_norm_vel if self._ema_norm_vel > 0.0 else best_norm_vel
        norm_accel = (self._ema_norm_vel - self._prev_ema_vel) * fps

        cx = 0.5 * (joints["left_shoulder"][0] + joints["right_shoulder"][0])
        cy = 0.5 * (joints["left_shoulder"][1] + joints["right_shoulder"][1])
        return {
            "detected": True,
            "joints": joints,
            "joints_norm": joints_norm,
            "peak_velocity_px_s": round(peak_vel, 1),
            "norm_velocity": round(self._ema_norm_vel, 4),
            "norm_accel": round(norm_accel, 4),
            "active_joint": active_joint,
            "center": (round(cx, 2), round(cy, 2)),
        }

    def reset_temporal(self) -> None:
        self._prev_pts.clear()
        self._prev_norm_pts.clear()
        self._ema_norm_vel = 0.0
        self._prev_ema_vel = 0.0

    def close(self) -> None:
        self.detector.close()


class FaceTracker:
    """Tracks speaker face for smooth dynamic reframing in dialogue edits."""

    def __init__(self, model_path: str):
        mp, mp_python, mp_vision = _ensure_mediapipe()
        self._mp = mp
        base_options = mp_python.BaseOptions(model_asset_path=str(model_path))
        options = mp_vision.FaceDetectorOptions(base_options=base_options, min_detection_confidence=0.4)
        self.detector = mp_vision.FaceDetector.create_from_options(options)
        self._smooth_xy: Optional[tuple[float, float]] = None

    def get_face_center_norm(self, bgr_u8: np.ndarray) -> tuple[float, float]:
        h, w = bgr_u8.shape[:2]
        rgb = cv2.cvtColor(bgr_u8, cv2.COLOR_BGR2RGB)
        mp_img = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        res = self.detector.detect(mp_img)
        if res.detections:
            bb = res.detections[0].bounding_box
            nx = (bb.origin_x + bb.width * 0.5) / w
            ny = (bb.origin_y + bb.height * 0.42) / h
            if self._smooth_xy is None:
                self._smooth_xy = (nx, ny)
            else:
                self._smooth_xy = (0.12 * nx + 0.88 * self._smooth_xy[0], 0.12 * ny + 0.88 * self._smooth_xy[1])
        return self._smooth_xy if self._smooth_xy is not None else (0.5, 0.38)

    def close(self) -> None:
        self.detector.close()


@dataclass
class TrackPoint:
    x: float
    y: float
    confidence: float


class OpticalFlowTracker:
    """Lucas-Kanade optical flow point/object tracker with EMA smoothing."""

    def __init__(self, smoothing_alpha: float = 0.30):
        self.smoothing_alpha = float(np.clip(smoothing_alpha, 0.05, 1.0))
        self._prev_gray: Optional[np.ndarray] = None
        self._pt: Optional[np.ndarray] = None
        self._smooth_xy: Optional[Tuple[float, float]] = None

    def initialize(self, frame_bgr: np.ndarray, init_xy: Tuple[float, float]) -> TrackPoint:
        self._prev_gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        self._pt = np.array([[[float(init_xy[0]), float(init_xy[1])]]], dtype=np.float32)
        self._smooth_xy = (float(init_xy[0]), float(init_xy[1]))
        return TrackPoint(x=self._smooth_xy[0], y=self._smooth_xy[1], confidence=1.0)

    def update(self, frame_bgr: np.ndarray) -> TrackPoint:
        if self._prev_gray is None or self._pt is None or self._smooth_xy is None:
            raise RuntimeError("Tracker must be initialized before calling update().")
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        next_pt, status, err = cv2.calcOpticalFlowPyrLK(
            self._prev_gray,
            gray,
            self._pt,
            None,
            winSize=(21, 21),
            maxLevel=3,
            criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 20, 0.03),
        )
        self._prev_gray = gray
        if next_pt is not None and status is not None and int(status[0, 0]) == 1:
            raw_x, raw_y = float(next_pt[0, 0, 0]), float(next_pt[0, 0, 1])
            h, w = gray.shape[:2]
            if 0 <= raw_x < w and 0 <= raw_y < h:
                self._pt = next_pt
                sx = self.smoothing_alpha * raw_x + (1.0 - self.smoothing_alpha) * self._smooth_xy[0]
                sy = self.smoothing_alpha * raw_y + (1.0 - self.smoothing_alpha) * self._smooth_xy[1]
                self._smooth_xy = (sx, sy)
                conf = float(np.clip(1.0 - (float(err[0, 0]) / 40.0), 0.1, 1.0))
                return TrackPoint(x=sx, y=sy, confidence=conf)
        return TrackPoint(x=self._smooth_xy[0], y=self._smooth_xy[1], confidence=0.0)


def composite_rgba_over_bgr(
    base_bgr: np.ndarray,
    overlay_bgra: np.ndarray,
    opacity: float = 1.0,
    ambient_tint_strength: float = 0.0,
    behind_mask: Optional[np.ndarray] = None,
    contact_shadow_strength: float = 0.0,
    occlude_erode_px: int = 2,
) -> np.ndarray:
    """Alpha compositing with ROI cropping, depth occlusion, ambient tint & contact shadow."""
    if opacity <= 1e-4:
        return base_bgr
    h, w = base_bgr.shape[:2]
    if overlay_bgra.shape[0] != h or overlay_bgra.shape[1] != w:
        overlay_bgra = cv2.resize(overlay_bgra, (w, h), interpolation=cv2.INTER_LINEAR)
    a_u8 = overlay_bgra[:, :, 3]
    nz = cv2.findNonZero(a_u8)
    if nz is None:
        return base_bgr

    rx, ry, rw, rh = cv2.boundingRect(nz)
    pad = 28 if contact_shadow_strength > 0.01 else 2
    x0, y0 = max(0, rx - pad), max(0, ry - pad)
    x1, y1 = min(w, rx + rw + pad), min(h, ry + rh + pad)

    base_roi = base_bgr[y0:y1, x0:x1]
    ov_roi_bgr = overlay_bgra[y0:y1, x0:x1, :3]
    alpha = a_u8[y0:y1, x0:x1].astype(np.float32) * (opacity / 255.0)
    mask_roi = behind_mask[y0:y1, x0:x1] if behind_mask is not None else None

    if ambient_tint_strength > 0.01:
        thumb = cv2.resize(base_bgr, (64, 36), interpolation=cv2.INTER_AREA)
        scene_mean = np.mean(thumb.astype(np.float32), axis=(0, 1))
        scene_norm = np.clip(scene_mean / max(float(np.mean(scene_mean)), 1.0), 0.78, 1.25)
        tint_mul = (1.0 - ambient_tint_strength) + scene_norm * ambient_tint_strength
        ov_bgr_u8 = np.clip(ov_roi_bgr.astype(np.float32) * tint_mul[None, None, :], 0, 255).astype(np.uint8)
    else:
        ov_bgr_u8 = ov_roi_bgr

    occ_vis = erode_text_occlusion_mask(mask_roi, erode_px=occlude_erode_px) if mask_roi is not None else None
    if occ_vis is not None:
        alpha *= occ_vis

    if contact_shadow_strength > 0.01:
        rh_roi, rw_roi = alpha.shape[:2]
        sw, sh_h = max(16, rw_roi // 4), max(16, rh_roi // 4)
        sh_s = np.roll(cv2.resize(alpha, (sw, sh_h), interpolation=cv2.INTER_AREA), shift=(3, 2), axis=(0, 1))
        sh_s = cv2.GaussianBlur(sh_s, (7, 7), 0)
        sh = cv2.resize(sh_s, (rw_roi, rh_roi), interpolation=cv2.INTER_LINEAR)
        if occ_vis is not None:
            sh *= occ_vis
        dark_mul = np.clip(1.0 - sh * (contact_shadow_strength * 0.55), 0.0, 1.0)
        base_work = cv2.blendLinear(base_roi, np.zeros_like(base_roi), dark_mul, 1.0 - dark_mul)
    else:
        base_work = base_roi

    blended_roi = cv2.blendLinear(ov_bgr_u8, base_work, alpha, 1.0 - alpha)
    out = base_bgr.copy()
    out[y0:y1, x0:x1] = blended_roi
    return out


def warp_perspective_overlay(overlay_bgra: np.ndarray, dst_quad_norm: list[list[float]], out_w: int, out_h: int) -> np.ndarray:
    """Warp a flat RGBA graphic cleanly onto a 3D perspective plane (e.g., track floor / table surface)."""
    oh, ow = overlay_bgra.shape[:2]
    src = np.array([[0, 0], [ow - 1, 0], [ow - 1, oh - 1], [0, oh - 1]], dtype=np.float32)
    dst = np.array([[p[0] * out_w, p[1] * out_h] for p in dst_quad_norm], dtype=np.float32)
    H = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(
        overlay_bgra, H, (out_w, out_h),
        flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0),
    )


def apply_directional_motion_blur(bgr_u8: np.ndarray, strength: float = 0.0, angle_deg: float = 0.0) -> np.ndarray:
    """Apply subtle cinema shutter directional motion blur during whip transitions or fast action."""
    ksize = int(round(strength))
    if ksize < 3:
        return bgr_u8
    if ksize % 2 == 0:
        ksize += 1
    kernel = np.zeros((ksize, ksize), dtype=np.float32)
    kernel[ksize // 2, :] = 1.0 / ksize
    if abs(angle_deg) > 0.5:
        M = cv2.getRotationMatrix2D((ksize / 2.0, ksize / 2.0), angle_deg, 1.0)
        kernel = cv2.warpAffine(kernel, M, (ksize, ksize))
        s = kernel.sum()
        if s > 1e-6:
            kernel /= s
    return cv2.filter2D(bgr_u8, -1, kernel)


_LIGHT_GRID_CACHE: dict[tuple[int, int, float, float], np.ndarray] = {}


def apply_volumetric_light_shafts_bgr(
    bgr_u8: np.ndarray,
    light_pos_norm: Tuple[float, float] = (0.72, 0.16),
    color_bgr: Tuple[float, float, float] = (0.58, 0.84, 1.0),
    intensity: float = 0.35,
    num_samples: int = 12,
    decay: float = 0.90,
) -> np.ndarray:
    """Screen-space volumetric crepuscular light shafts (god rays) at 1/6th resolution."""
    if intensity <= 1e-4:
        return bgr_u8
    h, w = bgr_u8.shape[:2]
    sw, sh = max(64, w // 6), max(36, h // 6)
    small = cv2.resize(bgr_u8, (sw, sh), interpolation=cv2.INTER_AREA).astype(np.float32) * (1.0 / 255.0)
    luma = 0.0722 * small[:, :, 0] + 0.7152 * small[:, :, 1] + 0.2126 * small[:, :, 2]
    emitter = np.clip((luma - 0.38) * 1.8, 0.0, 1.0)

    lx, ly = light_pos_norm[0] * sw, light_pos_norm[1] * sh
    gkey = (sw, sh, round(light_pos_norm[0], 3), round(light_pos_norm[1], 3))
    glow = _LIGHT_GRID_CACHE.get(gkey)
    if glow is None:
        yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
        dist = np.sqrt(((xx - lx) / max(sw, 1)) ** 2 + ((yy - ly) / max(sh, 1)) ** 2)
        glow = (np.exp(-dist * dist * 26.0) * 0.75).astype(np.float32)
        _LIGHT_GRID_CACHE[gkey] = glow
    emitter = np.clip(emitter + glow, 0.0, 1.0)

    acc = np.zeros_like(emitter)
    weight = 1.0
    for s in range(num_samples):
        scale = 1.0 - (s / float(num_samples)) * 0.52
        M = np.array([[scale, 0, lx * (1.0 - scale)], [0, scale, ly * (1.0 - scale)]], dtype=np.float32)
        acc += cv2.warpAffine(emitter, M, (sw, sh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT) * weight
        weight *= decay

    acc /= max(float(num_samples) * 0.45, 1.0)
    rays = cv2.resize(acc, (w, h), interpolation=cv2.INTER_LINEAR)
    ray_u8 = np.clip(rays * (255.0 * float(intensity)), 0, 255).astype(np.uint8)
    ramp = np.arange(256, dtype=np.float32)
    lut = np.column_stack([
        np.clip(ramp * float(color_bgr[0]), 0, 255),
        np.clip(ramp * float(color_bgr[1]), 0, 255),
        np.clip(ramp * float(color_bgr[2]), 0, 255),
    ]).astype(np.uint8)
    light_u8 = lut[ray_u8]
    inv_light = cv2.subtract(255, light_u8)
    return cv2.add(cv2.multiply(bgr_u8, inv_light, scale=1.0 / 255.0), light_u8)


def apply_anamorphic_streak_bgr(
    bgr_u8: np.ndarray,
    intensity: float = 0.22,
    threshold: float = 0.76,
    streak_bgr: Tuple[float, float, float] = (1.0, 0.74, 0.44),
) -> np.ndarray:
    """Horizontal anamorphic flare streak on specular highlights."""
    if intensity <= 1e-4:
        return bgr_u8
    h, w = bgr_u8.shape[:2]
    sw, sh = max(64, w // 6), max(36, h // 6)
    small = cv2.resize(bgr_u8, (sw, sh), interpolation=cv2.INTER_AREA).astype(np.float32) * (1.0 / 255.0)
    luma = 0.0722 * small[:, :, 0] + 0.7152 * small[:, :, 1] + 0.2126 * small[:, :, 2]
    hi = np.clip((luma - threshold) / max(1.0 - threshold, 0.05), 0.0, 1.0)
    if float(np.max(hi)) <= 1e-3:
        return bgr_u8
    streak_s = cv2.GaussianBlur(small * hi[:, :, None], (0, 0), sigmaX=20.0, sigmaY=1.0)
    streak = cv2.resize(streak_s, (w, h), interpolation=cv2.INTER_LINEAR)
    sc = np.array(streak_bgr, dtype=np.float32)[None, None, :] * (255.0 * intensity * 2.1)
    light_u8 = np.clip(streak * sc, 0, 255).astype(np.uint8)
    inv_light = cv2.subtract(255, light_u8)
    return cv2.add(cv2.multiply(bgr_u8, inv_light, scale=1.0 / 255.0), light_u8)


def apply_shockwave_displacement_bgr(
    bgr_u8: np.ndarray,
    progress: float,
    center_norm: Tuple[float, float] = (0.5, 0.5),
    amplitude_px: float = 18.0,
    ring_width: float = 0.075,
) -> np.ndarray:
    """Radial shockwave ripple displacement on impact peaks."""
    p = max(0.0, min(1.0, progress))
    if p <= 1e-4 or p >= 0.999:
        return bgr_u8
    h, w = bgr_u8.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = center_norm[0] * w, center_norm[1] * h
    dx = (xx - cx) / max(w, 1)
    dy = (yy - cy) / max(h, 1)
    dist = np.sqrt(dx * dx + dy * dy) + 1e-6
    radius = p * 0.85
    envelope = np.exp(-((dist - radius) ** 2) / (2.0 * ring_width * ring_width)) * (1.0 - p)
    disp = envelope * amplitude_px
    map_x = np.clip(xx + (dx / dist) * disp, 0, w - 1).astype(np.float32)
    map_y = np.clip(yy + (dy / dist) * disp, 0, h - 1).astype(np.float32)
    return cv2.remap(bgr_u8, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)


def apply_angled_mask_wipe_bgr(
    frame_a_bgr: np.ndarray,
    frame_b_bgr: np.ndarray,
    progress: float,
    angle_deg: float = 18.0,
    feather_ratio: float = 0.08,
    accent_bgr: Tuple[float, float, float] = (115, 200, 245),
) -> np.ndarray:
    """Directional angled mask wipe transition with soft feather and light edge."""
    p = max(0.0, min(1.0, progress))
    p = 1.0 - ((1.0 - p) ** 3)
    h, w = frame_a_bgr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rad = math.radians(angle_deg)
    proj = (xx / w) * math.cos(rad) + (yy / h) * math.sin(rad)
    pmin, pmax = float(proj.min()), float(proj.max())
    pnorm = (proj - pmin) / max(pmax - pmin, 1e-5)
    thresh = -feather_ratio + p * (1.0 + 2.0 * feather_ratio)
    mask = np.clip((thresh - pnorm) / max(feather_ratio, 1e-4), 0.0, 1.0)
    mask = mask * mask * (3.0 - 2.0 * mask)
    rim = 4.0 * mask * (1.0 - mask) * 0.25
    a_f = frame_a_bgr.astype(np.float32)
    b_f = frame_b_bgr.astype(np.float32)
    out = b_f * mask[:, :, None] + a_f * (1.0 - mask[:, :, None])
    out += np.array(accent_bgr, dtype=np.float32)[None, None, :] * rim[:, :, None]
    return np.clip(out, 0, 255).astype(np.uint8)


_PARTICLE_PARAM_CACHE: dict[tuple[int, int, float], tuple[np.ndarray, ...]] = {}
_PARTICLE_STAMP_CACHE: dict[int, np.ndarray] = {}


def render_atmospheric_particles_bgra(
    t: float,
    width: int,
    height: int,
    count: int = 55,
    color_bgr: Tuple[int, int, int] = (145, 215, 255),
    speed: float = 0.055,
    max_radius_px: float = 5.0,
    seed: int = 101,
) -> np.ndarray:
    """Deterministic depth-layered atmospheric dust motes / embers (BGRA uint8)."""
    pkey = (int(count), int(seed), round(float(speed), 4), round(float(max_radius_px), 3))
    params = _PARTICLE_PARAM_CACHE.get(pkey)
    if params is None:
        rng = np.random.default_rng(seed)
        x0 = rng.uniform(0.0, 1.0, count).astype(np.float32)
        y0 = rng.uniform(0.0, 1.0, count).astype(np.float32)
        depth = rng.uniform(0.25, 1.0, count).astype(np.float32)
        phase = rng.uniform(0.0, 2.0 * math.pi, count).astype(np.float32)
        vy = (rng.uniform(0.4, 1.3, count) * speed).astype(np.float32)
        rads = np.maximum(1, np.rint(max_radius_px * depth)).astype(np.int32)
        params = (x0, y0, depth, phase, vy, rads)
        _PARTICLE_PARAM_CACHE[pkey] = params
    x0, y0, depth, phase, vy, rads = params

    tf = np.float32(t)
    px = np.mod(x0 + 0.03 * np.sin(tf * (0.7 + depth) + phase), 1.0)
    py = np.mod(y0 - tf * vy * depth, 1.0)
    cxs = (px * width).astype(np.int32)
    cys = (py * height).astype(np.int32)
    twinkle = 0.45 + 0.55 * np.sin(tf * 2.5 + phase)
    alphas = np.clip(0.16 + 0.50 * depth * twinkle, 0.0, 0.85).astype(np.float32)

    alpha_map = np.zeros((height, width), dtype=np.float32)
    for i in range(count):
        rad = int(rads[i])
        stamp = _PARTICLE_STAMP_CACHE.get(rad)
        if stamp is None:
            r_ext = rad * 3
            yy, xx = np.mgrid[-r_ext:r_ext + 1, -r_ext:r_ext + 1].astype(np.float32)
            stamp = np.exp(-((xx * xx + yy * yy) / max(float(rad * rad), 1.0)) * 0.65).astype(np.float32)
            _PARTICLE_STAMP_CACHE[rad] = stamp
        r_ext = rad * 3
        cx, cy = int(cxs[i]), int(cys[i])
        x_lo, x_hi = max(0, cx - r_ext), min(width, cx + r_ext + 1)
        y_lo, y_hi = max(0, cy - r_ext), min(height, cy + r_ext + 1)
        if x_lo >= x_hi or y_lo >= y_hi:
            continue
        sx0 = x_lo - (cx - r_ext)
        sy0 = y_lo - (cy - r_ext)
        sx1 = sx0 + (x_hi - x_lo)
        sy1 = sy0 + (y_hi - y_lo)
        alpha_map[y_lo:y_hi, x_lo:x_hi] += stamp[sy0:sy1, sx0:sx1] * alphas[i]

    alpha_clipped = np.clip(alpha_map, 0.0, 1.0)
    canvas = np.zeros((height, width, 4), dtype=np.uint8)
    col = np.array(color_bgr, dtype=np.float32)
    canvas[:, :, 0] = np.clip(alpha_map * col[0], 0.0, 255.0).astype(np.uint8)
    canvas[:, :, 1] = np.clip(alpha_map * col[1], 0.0, 255.0).astype(np.uint8)
    canvas[:, :, 2] = np.clip(alpha_map * col[2], 0.0, 255.0).astype(np.uint8)
    canvas[:, :, 3] = np.clip(alpha_clipped * 255.0, 0.0, 255.0).astype(np.uint8)
    return canvas


def render_energy_arc_bgra(
    t: float,
    width: int,
    height: int,
    p0_px: Tuple[float, float],
    p1_px: Tuple[float, float],
    color_bgr: Tuple[int, int, int] = (105, 195, 255),
    intensity: float = 0.75,
    seed: int = 7,
) -> np.ndarray:
    """Procedural energy arc between two pixel anchors (BGRA uint8)."""
    frame_seed = seed + int(t * 24.0) * 31
    rng = np.random.default_rng(frame_seed)
    pts = [p0_px, p1_px]
    disp = max(width, height) * 0.035
    for _ in range(5):
        new_pts = [pts[0]]
        for a, b in zip(pts[:-1], pts[1:]):
            mx = 0.5 * (a[0] + b[0]) + float(rng.uniform(-disp, disp))
            my = 0.5 * (a[1] + b[1]) + float(rng.uniform(-disp, disp))
            new_pts.append((mx, my))
            new_pts.append(b)
        pts = new_pts
        disp *= 0.52

    core = np.zeros((height, width), dtype=np.float32)
    poly = np.array(pts, dtype=np.int32).reshape((-1, 1, 2))
    cv2.polylines(core, [poly], isClosed=False, color=1.0, thickness=2, lineType=cv2.LINE_AA)
    glow_in = cv2.GaussianBlur(core, (0, 0), sigmaX=4.0) * 1.4
    glow_out = cv2.GaussianBlur(core, (0, 0), sigmaX=12.0) * 1.1
    col = np.array(color_bgr, dtype=np.float32)[None, None, :] / 255.0
    rgb = np.clip(col * (glow_out[:, :, None] + glow_in[:, :, None]) + core[:, :, None], 0.0, 1.0) * 255.0
    alpha = np.clip((core + glow_in * 0.7 + glow_out * 0.45) * intensity, 0.0, 1.0) * 255.0
    out = np.zeros((height, width, 4), dtype=np.uint8)
    out[:, :, :3] = rgb.astype(np.uint8)
    out[:, :, 3] = alpha.astype(np.uint8)
    return out


def apply_chromatic_aberration_bgr(bgr_u8: np.ndarray, shift_px: float = 0.0) -> np.ndarray:
    """Bounded horizontal RGB channel split driven by impact decay envelope."""
    px = int(round(max(0.0, min(10.0, shift_px))))
    if px < 1:
        return bgr_u8
    b, g, r = cv2.split(bgr_u8)
    h, w = b.shape
    r_shifted = np.empty_like(r)
    r_shifted[:, px:] = r[:, :-px]
    r_shifted[:, :px] = r[:, :1]
    b_shifted = np.empty_like(b)
    b_shifted[:, :-px] = b[:, px:]
    b_shifted[:, -px:] = b[:, -1:]
    return cv2.merge([b_shifted, g, r_shifted])
