"""Assemble aspect-adaptive 9:16 and 16:9 luxury coffee commercial masters (36.00s, 30fps, QSV H.264 + 48kHz AAC),
export OpenTimelineIO (.otio) & JSON timelines, render lightweight preview first, then full exports + contact sheets.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
import sys
import time

import psutil

WORKTREE = Path(r"D:\LeafRayData\worktrees\leafray-ag02")
sys.path.insert(0, str(WORKTREE))

from leafray_stack.engines.python import resolve_ffmpeg, resolve_ffprobe
from leafray_stack.engines.python.editing_recipes import VideoWindow, EditRecipeResult
from leafray_stack.engines.python.interchange_otio import export_recipes_to_otio

ROOT = Path(r"D:\LeafRayData\ag02\professional_stress_test")
WORK = ROOT / "work"
CLIPS = WORK / "clips"
TRANS = WORK / "transitions"
OVLS = WORK / "overlays"
FFMPEG = resolve_ffmpeg()
FFPROBE = resolve_ffprobe()


def _probe_frames(p: Path) -> int:
    out = subprocess.check_output(
        [FFPROBE, "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(p)],
        text=True,
    ).strip()
    return int(out)


def assemble_master(aspect: str, *, preview_only: bool = False) -> dict:
    tag = "9x16" if aspect == "9:16" else "16x9"
    w, h = (1080, 1920) if aspect == "9:16" else (1920, 1080)
    t0 = time.perf_counter()

    # Exact frame-aligned video chunks summing strictly to 1080 frames (36.000s @ 30fps):
    # [0]s1(127f), [1]s2[0:93], [2]transA(15f), [3]s3[15:123](108f), [4]s4(144f),
    # [5]s5[0:144], [6]transB(18f), [7]s6[18:144](126f), [8]s7(144f), [9]s8(161f)
    # Overlays [10..13]: opening (0.00s), tracked (16.233s for 16:9 / 11.433s for 9:16), mantra (25.833s), endplate (30.633s)
    # Audio [14]: commercial_audio_master_48k.wav
    tracked_start = 11.433 if aspect == "9:16" else 16.233

    inputs = [
        str(CLIPS / f"{tag}_shot1.mp4"),
        str(CLIPS / f"{tag}_shot2.mp4"),
        str(TRANS / f"{tag}_transA_whip.mp4"),
        str(CLIPS / f"{tag}_shot3.mp4"),
        str(CLIPS / f"{tag}_shot4.mp4"),
        str(CLIPS / f"{tag}_shot5.mp4"),
        str(TRANS / f"{tag}_transB_chroma.mp4"),
        str(CLIPS / f"{tag}_shot6.mp4"),
        str(CLIPS / f"{tag}_shot7.mp4"),
        str(CLIPS / f"{tag}_shot8.mp4"),
        str(OVLS / f"kavir_opening_{tag}_alpha.webm"),
        str(OVLS / f"kavir_tracked_{tag}_alpha.webm"),
        str(OVLS / f"kavir_mantra_{tag}_alpha.webm"),
        str(OVLS / f"kavir_endplate_{tag}_alpha.webm"),
        str(WORK / "commercial_audio_master_48k.wav"),
    ]

    cmd = [FFMPEG, "-y", "-v", "error"]
    for idx, inp in enumerate(inputs):
        if 10 <= idx <= 13:
            cmd.extend(["-c:v", "libvpx-vp9"])
        cmd.extend(["-i", inp])

    fc = ";".join([
        "[0:v]trim=start_frame=0:end_frame=127,setpts=PTS-STARTPTS[v0]",
        "[1:v]trim=start_frame=0:end_frame=93,setpts=PTS-STARTPTS[v1]",
        "[2:v]trim=start_frame=0:end_frame=15,setpts=PTS-STARTPTS[v2]",
        "[3:v]trim=start_frame=15:end_frame=123,setpts=PTS-STARTPTS[v3]",
        "[4:v]trim=start_frame=0:end_frame=144,setpts=PTS-STARTPTS[v4]",
        "[5:v]trim=start_frame=0:end_frame=144,setpts=PTS-STARTPTS[v5]",
        "[6:v]trim=start_frame=0:end_frame=18,setpts=PTS-STARTPTS[v6]",
        "[7:v]trim=start_frame=18:end_frame=144,setpts=PTS-STARTPTS[v7]",
        "[8:v]trim=start_frame=0:end_frame=144,setpts=PTS-STARTPTS[v8]",
        "[9:v]trim=start_frame=0:end_frame=161,setpts=PTS-STARTPTS[v9]",
        "[v0][v1][v2][v3][v4][v5][v6][v7][v8][v9]concat=n=10:v=1:a=0,fps=30,format=yuva420p[base]",
        "[10:v]setpts=PTS-STARTPTS[o_open]",
        f"[11:v]setpts=PTS-STARTPTS+{tracked_start:.3f}/TB[o_track]",
        "[12:v]setpts=PTS-STARTPTS+25.833/TB[o_mantra]",
        "[13:v]setpts=PTS-STARTPTS+30.633/TB[o_end]",
        "[base][o_open]overlay=0:0:eof_action=pass:format=auto[c1]",
        "[c1][o_track]overlay=0:0:eof_action=pass:format=auto[c2]",
        "[c2][o_mantra]overlay=0:0:eof_action=pass:format=auto[c3]",
        "[c3][o_end]overlay=0:0:eof_action=pass:format=auto," + (
            f"scale={w//2}:{h//2}:flags=bilinear,format=yuv420p[vfinal]"
            if preview_only else
            "format=yuv420p[vfinal]"
        ),
    ])

    out_name = f"PREVIEW_{tag}.mp4" if preview_only else f"LEAFRAY_PREMIUM_COMMERCIAL_{tag}.mp4"
    out_path = (WORK / out_name) if preview_only else (ROOT / out_name)

    if preview_only:
        vcodec = ["-c:v", "h264_qsv", "-preset", "veryfast", "-global_quality", "23"]
    else:
        # High-quality Intel Quick Sync export cleanly calibrated for crisp commercial master
        vcodec = ["-c:v", "h264_qsv", "-preset", "slow", "-global_quality", "16", "-look_ahead", "1", "-pix_fmt", "nv12"]

    base_cmd = [*cmd, "-filter_complex", fc, "-map", "[vfinal]", "-map", "14:a"]
    tail_cmd = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-t", "36.000", str(out_path)]

    print(f"[MASTER] Rendering {out_name} (QSV)...", flush=True)
    res = subprocess.run([*base_cmd, *vcodec, *tail_cmd], capture_output=True, text=True)
    encoder_used = "h264_qsv"
    if res.returncode != 0:
        print(f"[MASTER] QSV fallback triggered ({res.stderr.strip()[:140]}); encoding libx264...", flush=True)
        encoder_used = "libx264"
        fb_vcodec = ["-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p"]
        res = subprocess.run([*base_cmd, *fb_vcodec, *tail_cmd], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Master render failed: {res.stderr[-1000:]}")

    dur_s = round(time.perf_counter() - t0, 2)
    frames = _probe_frames(out_path)
    return {
        "aspect": aspect,
        "preview_only": preview_only,
        "file": str(out_path),
        "encoder": encoder_used,
        "render_s": dur_s,
        "frames": frames,
        "size_bytes": out_path.stat().st_size,
        "peak_rss_mib": round(psutil.Process().memory_info().rss / (1024 * 1024), 1),
    }


def export_timelines() -> None:
    """Export both JSON and real OpenTimelineIO (.otio) timeline specs cleanly."""
    shot_defs = [
        ("shot1_beans", "coffee_mill_beans_ccby3.webm", 0, 4233, "Whole Roasted Beans Macro + WebGPU WGSL + Opening Crest"),
        ("shot2_grind", "coffee_mill_beans_ccby3.webm", 4233, 7333, "Manual Brass Burr Mill Crank (Speed 1.28x, J-cut Grinder Foley)"),
        ("transA_whip", "whip_pan_blur.glsl", 7333, 7833, "WebGL2 Moving-Frame Whip-Pan Transition (0.50s)"),
        ("shot3_prep", "7488717 / 7487673", 7833, 11433, "Tamping Portafilter (16:9) / Locking Brass Grouphead (9:16)"),
        ("shot4_bloom", "7488719 / 7488720", 11433, 16233, "Barista Kettle Craft (16:9) / Gooseneck Bloom + LK HUD (9:16)"),
        ("shot5_espresso", "7487671 / 7487674", 16233, 21033, "Bottomless Extraction Macro + WebGPU WGSL Halation + LK HUD (16:9)"),
        ("transB_chroma", "chromatic_pulse_transition.glsl", 21033, 21633, "WebGL2 Chromatic Optical Zoom Pulse Transition (0.60s)"),
        ("shot6_pour", "coffee_mill / 7488728", 21633, 25833, "Steaming Black Coffee Pour Into Porcelain + Native ASMR Audio"),
        ("shot7_crema", "coffee_mill / 7488726", 25833, 30633, "Golden Hazelnut Crema / French Press Plunge + Masked Typography"),
        ("shot8_serve", "7487669.mp4", 30633, 36000, "Latte Art Serve (VidStab + LK Crop 9:16 + Three.js Gold Rim Endplate)"),
    ]
    timeline_json = {
        "project": "KAVIR ROASTERY — Commercial Stress Test (9:16 & 16:9)",
        "duration_s": 36.0,
        "fps": 30,
        "bpm": 100.45,
        "audio_target_lufs": -14.0,
        "shots": [
            {"id": s[0], "source": s[1], "start_ms": s[2], "end_ms": s[3], "direction": s[4]}
            for s in shot_defs
        ],
    }
    (ROOT / "PRODUCTION_TIMELINE.json").write_text(json.dumps(timeline_json, indent=2), encoding="utf-8")

    clips_list = [
        {"asset_id": s[1], "source_in_ms": 0, "duration_ms": s[3] - s[2], "note": s[4]}
        for s in shot_defs
    ]
    otio_path = ROOT / "work" / "PRODUCTION_TIMELINE.otio"
    export_recipes_to_otio("KAVIR_ROASTERY_COMMERCIAL", clips_list, otio_path, fps=30.0)
    print(f"EXPORTED: {ROOT / 'PRODUCTION_TIMELINE.json'} and {otio_path}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["preview", "final"], default="preview")
    args = ap.parse_args()
    export_timelines()
    is_prev = args.mode == "preview"
    r16 = assemble_master("16:9", preview_only=is_prev)
    r9 = assemble_master("9:16", preview_only=is_prev)
    out_meta = WORK / ("preview_build_metrics.json" if is_prev else "final_build_metrics.json")
    out_meta.write_text(json.dumps({"m16": r16, "m9": r9}, indent=2), encoding="utf-8")
    print("ASSEMBLE_DONE:", json.dumps({"16x9": r16["file"], "9x16": r9["file"]}))
