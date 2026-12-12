"""Stage A — Footage Intelligence & Multi-Frame Contact Sheet Generator
Reads authorized public café footage under D:\\LeafRayData\\temp\\cx01-camera-acceptance-20261209\\sources
without modifying source files. Computes PySceneDetect boundaries, OpenCV Farneback optical flow,
Laplacian sharpness, exposure percentiles, dominant color palette, and exports visual contact sheets.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

WORKTREE = Path(r"D:\LeafRayData\worktrees\leafray-ag02")
sys.path.insert(0, str(WORKTREE))

from leafray_stack.engines.python.footage_cv import (
    compute_optical_flow_metrics,
    detect_cuts_pyscenedetect,
    extract_dominant_palette,
)

SOURCES_DIR = Path(r"D:\LeafRayData\temp\cx01-camera-acceptance-20261209\sources")
OUT_DIR = Path(r"D:\LeafRayData\ag02\professional_stress_test\analysis")
OUT_DIR.mkdir(parents=True, exist_ok=True)
FONT_PATH = WORKTREE / "leafray_stack" / "creative_assets" / "fonts" / "Inter-Variable.ttf"


def analyze_all_clips() -> dict:
    mp4s = sorted(SOURCES_DIR.glob("*.mp4"))
    report: dict = {"sources_dir": str(SOURCES_DIR), "clips": []}
    thumbs_grid: list[tuple[str, list[Image.Image]]] = []

    for mp4 in mp4s:
        cap = cv2.VideoCapture(str(mp4))
        fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
        nframes = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        dur = nframes / max(fps, 1.0)

        # Sample frames across 0.10..0.90 to compute sharpness, luma, palette & strips
        pcts = [0.08, 0.28, 0.50, 0.72, 0.90]
        lap_vals = []
        lumas = []
        overexp = []
        underexp = []
        strip_imgs = []
        mid_frame = None
        flow_samples = []
        prev_bgr = None

        for idx, p in enumerate(pcts):
            fi = min(max(int(nframes * p), 0), max(nframes - 1, 0))
            cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
            ok, bgr = cap.read()
            if not ok or bgr is None:
                continue
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            lap_vals.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))
            lumas.append(float(np.mean(gray)))
            overexp.append(float(np.mean(gray > 245)))
            underexp.append(float(np.mean(gray < 15)))
            if idx == 2:
                mid_frame = bgr.copy()
            if prev_bgr is not None:
                fm = compute_optical_flow_metrics(prev_bgr, bgr)
                fm["time_s"] = round(fi / max(fps, 1.0), 2)
                flow_samples.append(fm)
            prev_bgr = bgr.copy()

            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            pil = Image.fromarray(rgb)
            # Fit cleanly into 240x150 cell with aspect preserved
            pil.thumbnail((240, 150), Image.Resampling.LANCZOS)
            cell = Image.new("RGB", (240, 150), (14, 14, 17))
            cell.paste(pil, ((240 - pil.width) // 2, (150 - pil.height) // 2))
            strip_imgs.append(cell)

        cap.release()

        cuts = detect_cuts_pyscenedetect(mp4, adaptive=False)
        mean_mag = float(np.mean([f["mean_flow_px"] for f in flow_samples])) if flow_samples else 0.0
        peak_sample = max(flow_samples, key=lambda x: x["mean_flow_px"]) if flow_samples else {"time_s": dur * 0.5, "mean_flow_px": 0.0, "dominant_dx": 0.0, "dominant_dy": 0.0}
        flow = {
            "mean_magnitude": round(mean_mag, 3),
            "peak_time_s": peak_sample["time_s"],
            "peak_magnitude": peak_sample["mean_flow_px"],
            "dominant_dx": peak_sample["dominant_dx"],
            "dominant_dy": peak_sample["dominant_dy"],
        }
        palette = extract_dominant_palette(mid_frame, k=4) if mid_frame is not None else []

        # Track dominant motion/detail quadrant to check dynamic reframing & action apex
        clip_info = {
            "clip": mp4.name,
            "path": str(mp4),
            "resolution": f"{w}x{h}",
            "aspect_class": "9:16_portrait" if h > w else "16:9_landscape",
            "fps": round(fps, 3),
            "duration_s": round(dur, 2),
            "sharpness_laplacian_mean": round(float(np.mean(lap_vals or [0.0])), 2),
            "mean_luma_0_255": round(float(np.mean(lumas or [0.0])), 1),
            "overexposed_pct": round(100.0 * float(np.mean(overexp or [0.0])), 2),
            "underexposed_pct": round(100.0 * float(np.mean(underexp or [0.0])), 2),
            "pyscenedetect_cuts": cuts,
            "optical_flow": flow,
            "dominant_palette": palette,
        }
        report["clips"].append(clip_info)
        thumbs_grid.append((
            f"{mp4.name} | {w}x{h} | {dur:.1f}s | flow={flow['mean_magnitude']:.2f} | luma={clip_info['mean_luma_0_255']:.0f} | sharp={clip_info['sharpness_laplacian_mean']:.0f}",
            strip_imgs,
        ))
        print(f"ANALYZED {mp4.name}: {w}x{h} {dur:.2f}s flow={flow['mean_magnitude']:.2f} sharp={clip_info['sharpness_laplacian_mean']:.1f} luma={clip_info['mean_luma_0_255']:.1f} cuts={len(cuts)}")

    # Render contact sheet for visual inspection
    font = ImageFont.truetype(str(FONT_PATH), 18) if FONT_PATH.exists() else ImageFont.load_default()
    row_h = 192
    sheet = Image.new("RGB", (1260, 50 + len(thumbs_grid) * row_h), (12, 13, 16))
    draw = ImageDraw.Draw(sheet)
    draw.text((24, 14), "STAGE A — REAL FOOTAGE INTELLIGENCE & SCENE CONTACT SHEET (10 PUBLIC CLIPS)", fill=(240, 236, 228), font=font)
    for r, (label, cells) in enumerate(thumbs_grid):
        y = 48 + r * row_h
        draw.text((24, y), label, fill=(214, 168, 98), font=font)
        for c_idx, cell in enumerate(cells):
            sheet.paste(cell, (24 + c_idx * 244, y + 26))

    sheet_path = OUT_DIR / "stage_a_footage_intelligence_sheet.png"
    sheet.save(sheet_path)
    (OUT_DIR / "footage_intelligence_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"SAVED_SHEET: {sheet_path}")
    return report


if __name__ == "__main__":
    analyze_all_clips()
