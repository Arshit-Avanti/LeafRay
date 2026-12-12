"""Area G & QC: Classical computer vision (OpenCV flow, PySceneDetect cuts, skimage SSIM/PSNR, flash QC)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np
from scenedetect import open_video, SceneManager
from scenedetect.detectors import AdaptiveDetector, ContentDetector
from skimage.metrics import peak_signal_noise_ratio, structural_similarity


def detect_cuts_pyscenedetect(video_path: Path, *, adaptive: bool = True) -> list[dict[str, int]]:
    """Detect shot boundaries cleanly using PySceneDetect 0.7 Content/Adaptive detectors."""
    video = open_video(str(video_path))
    mgr = SceneManager()
    mgr.add_detector(AdaptiveDetector() if adaptive else ContentDetector(threshold=27.0))
    mgr.detect_scenes(video, show_progress=False)
    scenes = mgr.get_scene_list()
    return [{"start_ms": int(s[0].get_seconds() * 1000), "end_ms": int(s[1].get_seconds() * 1000)} for s in scenes]


def compute_optical_flow_metrics(frame_a_bgr: np.ndarray, frame_b_bgr: np.ndarray) -> dict[str, float]:
    """Compute dense Farneback optical flow magnitude & dominant pan vector (OpenCV)."""
    ga = cv2.cvtColor(cv2.resize(frame_a_bgr, (320, 180)), cv2.COLOR_BGR2GRAY)
    gb = cv2.cvtColor(cv2.resize(frame_b_bgr, (320, 180)), cv2.COLOR_BGR2GRAY)
    flow = cv2.calcOpticalFlowFarneback(ga, gb, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    dx = float(np.median(flow[..., 0]))
    dy = float(np.median(flow[..., 1]))
    mag = float(np.mean(np.hypot(flow[..., 0], flow[..., 1])))
    return {"mean_flow_px": round(mag, 4), "dominant_dx": round(dx, 4), "dominant_dy": round(dy, 4)}


def track_lk_feature_point(frames_bgr: list[np.ndarray], initial_xy: tuple[float, float]) -> list[tuple[float, float]]:
    """2D Lucas-Kanade sparse point tracker returning normalized (x, y) coordinates per frame."""
    if not frames_bgr:
        return []
    h, w = frames_bgr[0].shape[:2]
    prev_gray = cv2.cvtColor(frames_bgr[0], cv2.COLOR_BGR2GRAY)
    p0 = np.array([[[initial_xy[0] * w, initial_xy[1] * h]]], dtype=np.float32)
    track = [(round(float(initial_xy[0]), 4), round(float(initial_xy[1]), 4))]
    for frm in frames_bgr[1:]:
        gray = cv2.cvtColor(frm, cv2.COLOR_BGR2GRAY)
        p1, st, _ = cv2.calcOpticalFlowPyrLK(prev_gray, gray, p0, None, winSize=(21, 21), maxLevel=3)
        if p1 is not None and st[0][0] == 1:
            nx = max(0.0, min(1.0, float(p1[0][0][0]) / w))
            ny = max(0.0, min(1.0, float(p1[0][0][1]) / h))
            track.append((round(nx, 4), round(ny, 4)))
            p0 = p1
        else:
            track.append(track[-1])
        prev_gray = gray
    return track


def extract_dominant_palette(frame_bgr: np.ndarray, *, k: int = 5) -> list[str]:
    """K-means clustering in OpenCV to extract top dominant hex colors for graphic matching."""
    small = cv2.resize(frame_bgr, (96, 54))
    rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).reshape((-1, 3)).astype(np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 16, 1.0)
    _, labels, centers = cv2.kmeans(rgb, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.flatten(), minlength=k)
    order = np.argsort(-counts)
    return [f"#{int(centers[i][0]):02X}{int(centers[i][1]):02X}{int(centers[i][2]):02X}" for i in order]


def qc_frame_similarity_and_flash(frames_rgb: list[np.ndarray], *, reference_rgb: np.ndarray | None = None) -> dict[str, Any]:
    """Deterministic SSIM, PSNR, Laplacian sharpness & photosensitive strobe-flash check."""
    if not frames_rgb:
        return {"ok": False, "reason": "no_frames"}
    lumas = [float(np.mean(0.2126 * f[..., 0] + 0.7152 * f[..., 1] + 0.0722 * f[..., 2])) for f in frames_rgb]
    flashes = sum(1 for a, b in zip(lumas, lumas[1:]) if abs(b - a) > 38.0)
    sharpness = [float(cv2.Laplacian(cv2.cvtColor(f, cv2.COLOR_RGB2GRAY), cv2.CV_64F).var()) for f in frames_rgb]
    res: dict[str, Any] = {
        "mean_luma": round(float(np.mean(lumas)), 2),
        "flash_transitions": flashes,
        "photosensitive_safe": flashes <= 2,
        "mean_laplacian": round(float(np.mean(sharpness)), 2),
    }
    if reference_rgb is not None:
        a = cv2.resize(frames_rgb[0], (reference_rgb.shape[1], reference_rgb.shape[0]))
        res["ssim"] = round(float(structural_similarity(a, reference_rgb, channel_axis=-1, data_range=255)), 4)
        res["psnr"] = round(float(peak_signal_noise_ratio(reference_rgb, a, data_range=255)), 2)
    return res
