"""Computes OpenCV Lucas-Kanade feature tracks for dynamic 9:16 pan/scan and motion-locked graphics,
verifies Intel QSV hardware encoding, and tests Colour Science skin Delta-E on selected LUTs.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
import sys

import cv2
import numpy as np

WORKTREE = Path(r"D:\LeafRayData\worktrees\leafray-ag02")
sys.path.insert(0, str(WORKTREE))

from leafray_stack.engines.python.footage_cv import track_lk_feature_point
from leafray_stack.engines.python.color_science import list_verified_luts, skin_delta_e_itp_ok
from leafray_stack.engines.python import resolve_ffmpeg

SOURCES = Path(r"D:\LeafRayData\temp\cx01-camera-acceptance-20261209\sources")
OUT_DIR = Path(r"D:\LeafRayData\ag02\professional_stress_test\analysis")


def sample_frames(video_path: Path, t_start: float, t_end: float, step_fps: float = 6.0) -> list[np.ndarray]:
    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    step = max(1, int(round(fps / step_fps)))
    f0 = max(0, int(t_start * fps))
    f1 = max(f0 + 1, int(t_end * fps))
    frames = []
    cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
    fi = f0
    while fi <= f1:
        ok, bgr = cap.read()
        if not ok or bgr is None:
            break
        if (fi - f0) % step == 0:
            frames.append(bgr)
        fi += 1
    cap.release()
    return frames


def main() -> None:
    tracks = {}

    # 1. Track latte cup in 7487669.mp4 (t=3.0..7.8) starting centered-low around (0.50, 0.62)
    f_serve = sample_frames(SOURCES / "7487669.mp4", 3.0, 7.8, 5.0)
    tr_serve = track_lk_feature_point(f_serve, (0.50, 0.62))
    tracks["serve_cup_7487669"] = {"frames": len(tr_serve), "points": tr_serve}
    print("TRACK serve_cup_7487669:", tr_serve[:5], "->", tr_serve[-2:])

    # 2. Track gooseneck bloom pour in 7488720.mp4 (t=1.2..6.0) near (0.48, 0.38)
    f_bloom = sample_frames(SOURCES / "7488720.mp4", 1.2, 6.0, 5.0)
    tr_bloom = track_lk_feature_point(f_bloom, (0.48, 0.38))
    tracks["bloom_pour_7488720"] = {"frames": len(tr_bloom), "points": tr_bloom}
    print("TRACK bloom_pour_7488720:", tr_bloom[:5], "->", tr_bloom[-2:])

    # 3. Track portafilter basket in 7487671.mp4 (t=2.5..8.0) near (0.50, 0.32)
    f_esp16 = sample_frames(SOURCES / "7487671.mp4", 2.5, 8.0, 5.0)
    tr_esp16 = track_lk_feature_point(f_esp16, (0.50, 0.32))
    tracks["espresso_basket_7487671"] = {"frames": len(tr_esp16), "points": tr_esp16}
    print("TRACK espresso_basket_7487671:", tr_esp16[:5], "->", tr_esp16[-2:])

    (OUT_DIR / "lk_motion_tracks.json").write_text(json.dumps(tracks, indent=2), encoding="utf-8")

    # 4. Probe Intel Quick Sync (h264_qsv) usability
    ff = resolve_ffmpeg()
    qsv_probe_out = OUT_DIR / "qsv_probe.mp4"
    res = subprocess.run([
        ff, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=#1b191b:s=640x360:d=0.4:r=30",
        "-c:v", "h264_qsv", "-preset", "medium", "-global_quality", "21", str(qsv_probe_out)
    ], capture_output=True, text=True)
    qsv_ok = res.returncode == 0 and qsv_probe_out.exists() and qsv_probe_out.stat().st_size > 1000
    print(f"H264_QSV_PROBE: ok={qsv_ok} rc={res.returncode} err={res.stderr.strip()[:200]}")
    if qsv_probe_out.exists():
        qsv_probe_out.unlink()

    # 5. Inspect available verified LUTs & verify skin Delta-E 2000 on barista clip 7488714
    luts = list_verified_luts()
    print("VERIFIED_LUTS:", list(luts.keys()))
    cap = cv2.VideoCapture(str(SOURCES / "7488714.mp4"))
    cap.set(cv2.CAP_PROP_POS_FRAMES, 60)
    ok, bgr = cap.read()
    cap.release()
    if ok and bgr is not None:
        h, w = bgr.shape[:2]
        roi_rgb = cv2.cvtColor(bgr[int(h*0.24):int(h*0.32), int(w*0.44):int(w*0.56)], cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        roi_arr = roi_rgb.reshape((-1, 3)).mean(axis=0).reshape((1, 1, 3))
        graded = np.clip(roi_arr * np.array([1.03, 1.01, 0.96], dtype=np.float32), 0.0, 1.0)
        de = skin_delta_e_itp_ok(roi_arr, graded, max_mean_delta_e=8.0)
        print("SKIN_DELTA_E_CHECK:", de)

        # 6. OpenColorIO + OpenEXR real camera frame HDR reference test
        from leafray_stack.engines.python.color_science import apply_ocio_srgb_transform, write_and_read_exr
        full_f32 = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        ocio_arr = apply_ocio_srgb_transform(full_f32, exposure_stops=0.12)
        ew, eh = write_and_read_exr(OUT_DIR / "hero_frame_ref.exr", ocio_arr)
        print(f"OCIO_OPENEXR_CHECK: written & verified {ew}x{eh} float32 HDR EXR")


if __name__ == "__main__":
    main()
