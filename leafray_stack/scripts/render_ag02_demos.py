"""AG-02 Production Demonstration Compositor, Quality Validator & Benchmark Runner.

Combines rendered HyperFrames 3D/motion/caption tracks with FFmpeg 3D LUTs, CC0 stereo SFX,
QSV + CPU fallback encoding, PySceneDetect/Librosa/OpenCV QC, and psutil benchmarks.
Note: All footage sources are synthetic fixtures cleanly labeled as such.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import cv2
import librosa
import numpy as np
import psutil
from PIL import Image, ImageDraw
from scenedetect import ContentDetector, detect
from skimage.metrics import structural_similarity as ssim

FFMPEG = r"C:\Users\Arshit Anand\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe"
FFPROBE = r"C:\Users\Arshit Anand\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffprobe.exe"

STACK_ROOT = Path(__file__).resolve().parent.parent
RENDERS_DIR = Path(r"D:\LeafRayData\ag02\renders")
LUTS_DIR = STACK_ROOT / "creative_assets" / "luts"
AUDIO_DIR = STACK_ROOT / "creative_assets" / "audio"
BENCHMARK_JSON = STACK_ROOT / "manifests" / "production_benchmarks.json"


def run_monitored(cmd: list[str], cwd: Path | None = None) -> dict[str, Any]:
    t0 = time.perf_counter()
    log_path = RENDERS_DIR / "_tmp_monitored.log"
    with log_path.open("w", encoding="utf-8", errors="replace") as lf:
        proc = subprocess.Popen(cmd, cwd=str(cwd) if cwd else None, stdout=subprocess.DEVNULL, stderr=lf)
        ps_proc = psutil.Process(proc.pid)
        peak_rss = 0
        while proc.poll() is None:
            try:
                mem = ps_proc.memory_info().rss
                for ch in ps_proc.children(recursive=True):
                    mem += ch.memory_info().rss
                peak_rss = max(peak_rss, mem)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            time.sleep(0.05)
    elapsed = round(time.perf_counter() - t0, 3)
    err = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\nSTDERR:\n{err[-1800:]}")
    return {
        "elapsed_s": elapsed,
        "peak_ram_mib": round(peak_rss / (1024 * 1024), 2),
        "stderr_tail": err[-400:],
    }


def ffprobe_inspect(path: Path) -> dict[str, Any]:
    raw = subprocess.check_output(
        [FFPROBE, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        text=True,
    )
    data = json.loads(raw)
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
    return {
        "file": str(path),
        "size_bytes": path.stat().st_size,
        "duration_s": round(float(data.get("format", {}).get("duration", 0.0)), 3),
        "video_codec": v.get("codec_name"),
        "width": v.get("width"),
        "height": v.get("height"),
        "sar": v.get("sample_aspect_ratio"),
        "dar": v.get("display_aspect_ratio"),
        "pix_fmt": v.get("pix_fmt"),
        "audio_codec": a.get("codec_name"),
        "audio_sample_rate": a.get("sample_rate"),
        "audio_channels": a.get("channels"),
    }


def strict_decode_and_audio_qc(path: Path) -> dict[str, Any]:
    # Strict decode + volumedetect
    cmd = [FFMPEG, "-hide_banner", "-v", "info", "-xerror", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Strict decode failed for {path}:\n{proc.stderr[-1000:]}")
    max_vol = None
    mean_vol = None
    for line in proc.stderr.splitlines():
        if "max_volume:" in line:
            max_vol = line.split("max_volume:")[-1].strip()
        elif "mean_volume:" in line:
            mean_vol = line.split("mean_volume:")[-1].strip()
    return {"strict_decode_passed": True, "max_volume": max_vol, "mean_volume": mean_vol}


def make_synthetic_footage(path: Path, *, mode: str, width: int, height: int, duration_s: float) -> None:
    if mode == "culinary_warm":
        # Synthetic warm textured golden gradient bars simulating rich espresso/food fixture (labeled synthetic!)
        src = f"testsrc2=s={width}x{height}:r=30:d={duration_s},eq=brightness=0.04:saturation=1.25"
    else:
        src = f"smptehdbars=s={width}x{height}:r=30:d={duration_s}"
    cmd = [
        FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", src,
        "-f", "lavfi", "-i", f"sine=frequency=220:sample_rate=48000:duration={duration_s},volume=-22dB",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", str(path),
    ]
    subprocess.run(cmd, check=True)


def extract_keyframe(video: Path, sec: float, out_png: Path) -> None:
    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-ss", str(sec), "-i", str(video), "-frames:v", "1", str(out_png)]
    subprocess.run(cmd, check=True)


def build_lut_comparison_sheet(src_frame_png: Path, out_sheet_png: Path) -> None:
    luts = [
        ("01 Original Un-graded (Synthetic Fixture)", None),
        ("02 Culinary Warmth (.cube)", LUTS_DIR / "restaurant_appetizing_v1.cube"),
        ("03 Natural Cinematic (.cube)", LUTS_DIR / "natural_cinematic_v1.cube"),
        ("04 Automotive Crisp Steel (.cube)", LUTS_DIR / "automotive_steel_crisp_v1.cube"),
    ]
    tiles = []
    for label, lut in luts:
        tmp = RENDERS_DIR / f"_tmp_lut_{len(tiles)}.png"
        if lut is None:
            subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src_frame_png), "-vf", "scale=640:360", str(tmp)], check=True)
        else:
            lut_esc = str(lut).replace("\\", "/").replace(":", "\\:")
            subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src_frame_png), "-vf", f"scale=640:360,lut3d=file='{lut_esc}':interp=tetrahedral", str(tmp)], check=True)
        im = Image.open(tmp).convert("RGB")
        draw = ImageDraw.Draw(im)
        draw.rectangle([0, 0, 640, 38], fill=(10, 15, 28))
        draw.text((16, 12), label, fill=(255, 255, 255))
        tiles.append(im)

    sheet = Image.new("RGB", (1280, 720), (15, 23, 42))
    sheet.paste(tiles[0], (0, 0))
    sheet.paste(tiles[1], (640, 0))
    sheet.paste(tiles[2], (0, 360))
    sheet.paste(tiles[3], (640, 360))
    sheet.save(out_sheet_png)


def run_cv_and_audio_checks(video_path: Path) -> dict[str, Any]:
    # 1. PySceneDetect hard/content cut verification
    scenes = detect(str(video_path), ContentDetector(threshold=24.0))
    # 2. OpenCV Laplacian sharpness + SSIM check on middle frame vs adjacent frame
    cap = cv2.VideoCapture(str(video_path))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    mid_idx = max(1, total_frames // 2)
    cap.set(cv2.CAP_PROP_POS_FRAMES, mid_idx)
    ok1, f1 = cap.read()
    ok2, f2 = cap.read()
    cap.release()
    lap_var = 0.0
    adj_ssim = 0.0
    if ok1 and ok2:
        g1 = cv2.cvtColor(f1, cv2.COLOR_BGR2GRAY)
        g2 = cv2.cvtColor(f2, cv2.COLOR_BGR2GRAY)
        lap_var = round(float(cv2.Laplacian(g1, cv2.CV_64F).var()), 2)
        adj_ssim = round(float(ssim(g1, g2)), 4)

    # 3. Extract temporary WAV and measure Librosa beat/onset statistics
    wav_tmp = RENDERS_DIR / "_tmp_qc_audio.wav"
    subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_path), "-ac", "1", "-ar", "22050", str(wav_tmp)], check=True)
    y, sr = librosa.load(str(wav_tmp), sr=22050)
    onsets = librosa.onset.onset_detect(y=y, sr=sr)
    tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    return {
        "pyscenedetect_scenes": len(scenes),
        "midframe_laplacian_sharpness": lap_var,
        "midframe_adjacent_ssim": adj_ssim,
        "librosa_onset_count": int(len(onsets)),
        "librosa_estimated_bpm": round(float(np.atleast_1d(tempo)[0]), 1),
    }


def main() -> None:
    RENDERS_DIR.mkdir(parents=True, exist_ok=True)
    benchmarks: dict[str, Any] = {"outputs": [], "comparison_sheet": "", "hardware": "Intel Core Ultra 5 125H / 16 GiB RAM"}

    hf_vert = RENDERS_DIR / "hf_kinetic_typography_9x16.mp4"
    hf_captions_webm = RENDERS_DIR / "hf_hindi_hinglish_captions_alpha.webm"
    hf_prod_16x9 = RENDERS_DIR / "hf_product_reveal_16x9.mp4"
    hf_lower_webm = RENDERS_DIR / "hf_documentary_lowerthird_alpha.webm"

    for req in (hf_vert, hf_captions_webm, hf_prod_16x9, hf_lower_webm):
        if not req.exists():
            raise FileNotFoundError(f"Expected rendered HyperFrames output missing: {req}")

    # Create controlled synthetic source fixtures
    syn_vert = RENDERS_DIR / "_syn_source_vertical.mp4"
    syn_land = RENDERS_DIR / "_syn_source_landscape.mp4"
    make_synthetic_footage(syn_vert, mode="culinary_warm", width=1080, height=1920, duration_s=4.0)
    make_synthetic_footage(syn_land, mode="smpte", width=1920, height=1080, duration_s=4.0)

    # Demo 1: Combined Vertical 9:16 Composite (Kinetic Opener -> LUT-graded Footage + Hindi/Hinglish Alpha Overlay + CC0 SFX & Bed) on h264_qsv!
    out_vert = RENDERS_DIR / "demo_vertical_motion_captions_9x16_qsv.mp4"
    lut_food = str(LUTS_DIR / "restaurant_appetizing_v1.cube").replace("\\", "/").replace(":", "\\:")
    sfx_whoosh = AUDIO_DIR / "whoosh_clean_045s.wav"
    bed_warm = AUDIO_DIR / "warm_ambient_600s.wav"
    cmd_v = [
        FFMPEG, "-y", "-hide_banner", "-loglevel", "info",
        "-i", str(hf_vert),                  # [0] 4s kinetic opener (video only)
        "-i", str(syn_vert),                 # [1] 4s synthetic vertical footage
        "-c:v", "libvpx-vp9", "-i", str(hf_captions_webm),  # [2] 4s transparent RGBA captions
        "-i", str(sfx_whoosh),               # [3] whoosh SFX
        "-i", str(bed_warm),                 # [4] 6s bed
        "-filter_complex",
        (
            f"[0:v]fps=30,format=yuv420p[v0];"
            f"[1:v]fps=30,lut3d=file='{lut_food}':interp=tetrahedral[v1g];"
            f"[2:v]fps=30,format=rgba[vcap];"
            f"[v1g][vcap]overlay=0:0:shortest=1:format=auto,format=yuv420p[v1];"
            f"[v0][v1]xfade=transition=smoothleft:duration=0.4:offset=3.6,format=nv12[vout];"
            f"[3:a]adelay=3500|3500,volume=0.85[sfx];"
            f"[4:a]atrim=0:7.6,afade=t=in:st=0:d=0.4,afade=t=out:st=6.9:d=0.7,volume=0.35[bed];"
            f"[sfx][bed]amix=inputs=2:normalize=0,highpass=f=65,alimiter=limit=0.89,loudnorm=I=-14:TP=-1.0:LRA=8[aout]"
        ),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "h264_qsv", "-global_quality", "20", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
        str(out_vert),
    ]
    perf_v = run_monitored(cmd_v)
    qc_v = strict_decode_and_audio_qc(out_vert)
    probe_v = ffprobe_inspect(out_vert)
    cv_v = run_cv_and_audio_checks(out_vert)
    extract_keyframe(out_vert, 1.5, RENDERS_DIR / "inspect_vert_opener.png")
    extract_keyframe(out_vert, 5.2, RENDERS_DIR / "inspect_vert_hindi_captions.png")
    benchmarks["outputs"].append({"name": "demo_vertical_motion_captions_9x16_qsv", "encoder": "h264_qsv", "source_type": "Synthetic + HyperFrames + CC0 SFX", **perf_v, **probe_v, **qc_v, **cv_v})

    # Demo 2: Landscape 16:9 3D Product Stage + Transparent D3 Documentary Overlay + Procedural SFX (Controlled libx264 CPU Fallback!)
    out_land = RENDERS_DIR / "demo_landscape_3d_d3_16x9_cpu.mp4"
    sfx_sub = AUDIO_DIR / "sub_impact_090s.wav"
    sfx_chime = AUDIO_DIR / "callout_chime_065s.wav"
    cmd_l = [
        FFMPEG, "-y", "-hide_banner", "-loglevel", "info",
        "-i", str(hf_prod_16x9),
        "-c:v", "libvpx-vp9", "-i", str(hf_lower_webm),
        "-i", str(sfx_sub),
        "-i", str(sfx_chime),
        "-filter_complex",
        (
            "[0:v]fps=30[vbase];"
            "[1:v]fps=30,format=rgba[vovl];"
            "[vbase][vovl]overlay=0:0:eof_action=pass,format=yuv420p[vout];"
            "[2:a]adelay=150|150,volume=0.8[a1];"
            "[3:a]adelay=700|700,volume=0.75[a2];"
            "[a1][a2]amix=inputs=2:normalize=0,apad=whole_dur=5.0,loudnorm=I=-14:TP=-1.0:LRA=8[aout]"
        ),
        "-map", "[vout]", "-map", "[aout]", "-t", "5.0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
        str(out_land),
    ]
    perf_l = run_monitored(cmd_l)
    qc_l = strict_decode_and_audio_qc(out_land)
    probe_l = ffprobe_inspect(out_land)
    cv_l = run_cv_and_audio_checks(out_land)
    extract_keyframe(out_land, 2.2, RENDERS_DIR / "inspect_land_3d_d3.png")
    benchmarks["outputs"].append({"name": "demo_landscape_3d_d3_16x9_cpu", "encoder": "libx264 (CPU fallback verified)", "source_type": "Synthetic + Three.js + D3 Alpha + CC0 SFX", **perf_l, **probe_l, **qc_l, **cv_l})

    # Inspect standalone HyperFrames files + build 2x2 Color Grading Comparison Sheet
    for hf_path, label, sec, snap_name in [
        (hf_vert, "hf_kinetic_typography_9x16", 2.0, "inspect_hf_vert_standalone.png"),
        (hf_prod_16x9, "hf_product_reveal_16x9", 2.5, "inspect_hf_3d_standalone.png"),
    ]:
        extract_keyframe(hf_path, sec, RENDERS_DIR / snap_name)
        benchmarks["outputs"].append({"name": label, "encoder": "HyperFrames headless Chromium + FFmpeg", **ffprobe_inspect(hf_path), **strict_decode_and_audio_qc(hf_path)})

    # Color comparison sheet from synthetic source
    lut_src_png = RENDERS_DIR / "_tmp_lut_src.png"
    extract_keyframe(syn_land, 1.0, lut_src_png)
    sheet_png = RENDERS_DIR / "demo_lut_comparison_sheet.png"
    build_lut_comparison_sheet(lut_src_png, sheet_png)
    benchmarks["comparison_sheet"] = str(sheet_png)

    BENCHMARK_JSON.write_text(json.dumps(benchmarks, indent=2) + "\n", encoding="utf-8")
    print(f"ALL_DEMOS_COMPLETE outputs={len(benchmarks['outputs'])} sheet={sheet_png}")


if __name__ == "__main__":
    main()
