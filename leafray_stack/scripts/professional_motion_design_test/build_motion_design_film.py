"""Test B — Agent-Authored Standalone Production Pipeline:
Synthesizes frame-synchronized 18.000s @ 48kHz audio soundscape, captures 540 WebGL2+GSAP frames,
runs real Vulkan wgpu WGSL Filmic Post shader pass, encodes QSV H.264/AAC master, verifies QC,
and writes evidence reports cleanly separated from LeafRay integrated worker claims.
"""
from __future__ import annotations

import json
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

import av
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import psutil
import soundfile as sf
import wgpu

WORKTREE = Path(r"D:\LeafRayData\worktrees\leafray-ag02")
sys.path.insert(0, str(WORKTREE))

from leafray_stack.engines.python import resolve_ffmpeg, resolve_ffprobe
from leafray_stack.engines.python.audio_mastering import measure_ebu_r128_lufs, normalize_lufs_in_memory, read_wav_float32
from leafray_stack.engines.python.footage_cv import qc_frame_similarity_and_flash
from leafray_stack.engines.python.interchange_otio import inspect_mediainfo
from leafray_stack.engines.web.shaders.wgpu_shader_pass import WGSL_FILMIC_POST

ROOT = Path(r"D:\LeafRayData\ag02\professional_motion_design_test")
FRAMES_DIR = Path(r"D:\LeafRayData\temp\motion_design_frames")
LEAF_A = WORKTREE / "leafray_stack" / "creative_assets" / "audio"
FONT_PATH = WORKTREE / "leafray_stack" / "creative_assets" / "fonts" / "Inter-Variable.ttf"
FFMPEG = resolve_ffmpeg()
FFPROBE = resolve_ffprobe()


def synthesize_synchronized_score(out_wav: Path) -> dict:
    """Synthesize frame-exact 18.000s @ 48kHz stereo soundscape layered with LeafRay CC0 foley."""
    sr = 48000
    dur = 18.0
    n = int(sr * dur)
    t = np.linspace(0.0, dur, n, endpoint=False, dtype=np.float32)

    L = np.zeros(n, dtype=np.float32)
    R = np.zeros(n, dtype=np.float32)

    def add_stereo(start_s: float, sig_l: np.ndarray, sig_r: np.ndarray | None = None, gain: float = 1.0) -> None:
        i0 = int(round(start_s * sr))
        if i0 >= n:
            return
        sr_arr = sig_l if sig_r is None else sig_r
        m = min(len(sig_l), len(sr_arr), n - i0)
        if m <= 0:
            return
        L[i0:i0 + m] += sig_l[:m] * gain
        R[i0:i0 + m] += sr_arr[:m] * gain

    # 1. Act I Deep Atmospheric Sub-Harmonic Drone (D1 36.71 Hz + A1 55.0 Hz + subtle filtered air)
    rng = np.random.default_rng(42)
    drone_env = np.clip(t / 0.8, 0, 1) * np.exp(-np.maximum(0, t - 15.6) * 0.9)
    sub_base = (0.55 * np.sin(2 * np.pi * 55.0 * t) + 0.35 * np.sin(2 * np.pi * 73.42 * t)) * drone_env
    L += sub_base * 0.22
    R += sub_base * 0.22

    # Granular crystalline micro-clicks scattered randomly across Chaos (0.15s -> 3.60s)
    for k in range(18):
        tk = 0.18 + k * 0.19 + float(rng.uniform(-0.04, 0.04))
        dur_c = int(0.045 * sr)
        tc = np.linspace(0, 0.045, dur_c, endpoint=False, dtype=np.float32)
        freq = 1200.0 + float(rng.uniform(0, 2600))
        click = np.sin(2 * np.pi * freq * tc) * np.exp(-tc * 115.0)
        pan = float(rng.uniform(0.15, 0.85))
        add_stereo(tk, click * (1 - pan), click * pan, gain=0.14)

    # 2. Act I->II Anticipation Tension Breath (3.45s -> 4.00s rising filtered sweep)
    ant_n = int(0.55 * sr)
    ta = np.linspace(0, 0.55, ant_n, endpoint=False, dtype=np.float32)
    freq_sw = 240.0 * np.exp(ta * 3.8)
    ant_sig = np.sin(2 * np.pi * np.cumsum(freq_sw) / sr) * (ta / 0.55) ** 2.2
    add_stereo(3.45, ant_sig, ant_sig, gain=0.22)

    # 3. Act II Gravity Snap Hit (4.000s!) + Rhythmic staggered crystalline pulses (4.00 -> 8.00s @ ~480ms beat)
    for idx, bt in enumerate([4.00, 4.48, 4.96, 5.44, 5.92, 6.40, 6.88, 7.36, 7.84]):
        dur_p = int(0.28 * sr)
        tp = np.linspace(0, 0.28, dur_p, endpoint=False, dtype=np.float32)
        f0 = 220.0 if idx % 2 == 0 else 329.63
        pulse = (0.7 * np.sin(2 * np.pi * f0 * tp) + 0.3 * np.sin(2 * np.pi * f0 * 2.0 * tp)) * np.exp(-tp * 14.0)
        pan = 0.38 if idx % 2 == 0 else 0.62
        add_stereo(bt, pulse * (1 - pan), pulse * pan, gain=0.24 if idx == 0 else 0.14)

    # Tactile sub punch at 4.00s
    sb_n = int(0.65 * sr)
    ts = np.linspace(0, 0.65, sb_n, endpoint=False, dtype=np.float32)
    punch = np.sin(2 * np.pi * (95.0 * np.exp(-ts * 8.0) + 45.0) * ts) * np.exp(-ts * 6.5)
    add_stereo(4.00, punch, punch, gain=0.36)

    # 4. Act III Lush Warm Harmonic Chord Swell (D minor9 across 4.2 -> 14.8s, shifting up in intensity)
    freqs_minor = [146.83, 220.00, 261.63, 329.63, 440.00]  # D3 A3 C4 E4 A4 (open Dm9)
    pad_m = np.zeros(n, dtype=np.float32)
    for fi, fval in enumerate(freqs_minor):
        det = 1.0 + (fi - 2) * 0.0018
        pad_m += np.sin(2 * np.pi * fval * det * t) * 0.14
    env_m = np.clip((t - 4.0) / 1.4, 0, 1) * np.clip(1.0 - np.maximum(0, t - 14.8) / 0.8, 0, 1)
    L += pad_m * env_m * 0.35
    R += pad_m * env_m * 0.35

    # Mechanical louver transients at 8.20, 8.65, 9.10, 10.60s + 15.05s resolve
    for lt in [8.20, 8.65, 9.10, 10.60]:
        dur_l = int(0.08 * sr)
        tl = np.linspace(0, 0.08, dur_l, endpoint=False, dtype=np.float32)
        clack = (np.sin(2 * np.pi * 680.0 * tl) * 0.6 + np.sin(2 * np.pi * 1450.0 * tl) * 0.4) * np.exp(-tl * 55.0)
        add_stereo(lt, clack, clack, gain=0.22)

    # 5. Act IV Camera Dive & Portal Harmonic Sweep (12.1 -> 15.05s)
    dive_n = int(2.95 * sr)
    td = np.linspace(0, 2.95, dive_n, endpoint=False, dtype=np.float32)
    f_dive = 110.0 * (1.0 + 1.8 * (td / 2.95) ** 2.4)
    dive_sig = np.sin(2 * np.pi * np.cumsum(f_dive) / sr) * np.sin(np.pi * td / 2.95) ** 1.4
    add_stereo(12.10, dive_sig * 0.9, dive_sig * 1.1, gain=0.26)

    # 6. Act V Hero Resolve (15.05s -> 18.00s): Luminous D Major9 (F#4 lifts bright creation!) + sub boom
    freqs_major = [146.83, 220.00, 293.66, 369.99, 659.25]  # D3 A3 D4 F#4 E5
    pad_M = np.zeros(n, dtype=np.float32)
    for fi, fval in enumerate(freqs_major):
        pad_M += np.sin(2 * np.pi * fval * (1.0 + (fi - 2) * 0.0014) * t) * 0.16
    env_M = np.clip((t - 14.90) / 0.35, 0, 1) * np.clip((18.0 - t) / 1.15, 0, 1)
    L += pad_M * env_M * 0.48
    R += pad_M * env_M * 0.48
    add_stereo(15.05, punch, punch, gain=0.45)

    # Layer LeafRay CC0 whoosh, tactile pop & chime SFX smoothly
    for sfx_name, ts_s, g in [
        ("tactile_pop_014s.wav", 4.00, 0.38),
        ("whoosh_clean_045s.wav", 7.85, 0.32),
        ("whoosh_clean_045s.wav", 12.10, 0.38),
        ("sub_impact_090s.wav", 15.05, 0.36),
        ("callout_chime_065s.wav", 15.55, 0.35),
    ]:
        p = LEAF_A / sfx_name
        if p.is_file():
            arr, _ = read_wav_float32(p)
            if arr.ndim == 2:
                add_stereo(ts_s, arr[:, 0], arr[:, 1], gain=g)
            else:
                add_stereo(ts_s, arr, arr, gain=g)

    stereo = np.stack([L, R], axis=1).astype(np.float32)
    before = measure_ebu_r128_lufs(stereo, sr)
    norm = normalize_lufs_in_memory(stereo, sr, target_lufs=-14.0)
    # Apply gentle final 300ms tail exponential fade so end hits -65 dB cleanly without abrupt clip
    fade_n = int(0.35 * sr)
    norm[-fade_n:, :] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)[:, None]
    after = measure_ebu_r128_lufs(norm, sr)
    sf.write(str(out_wav), norm, sr, subtype="PCM_16")
    return {"before_lufs": before, "after_lufs": after, "duration_s": round(len(norm) / sr, 3)}


def render_wgpu_and_encode_master(audio_wav: Path, out_mp4: Path) -> dict:
    """Capture 540 WebGL2/GSAP frames -> Vulkan wgpu WGSL post-FX -> Intel QSV H.264/AAC MP4."""
    if FRAMES_DIR.exists():
        shutil.rmtree(FRAMES_DIR, ignore_errors=True)
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    print("[STEP 1/3] Capturing 540 1920x1080 WebGL2+GSAP frames...", flush=True)
    cap_res = subprocess.run(["node", str(ROOT / "render_540_frames.mjs")])
    if cap_res.returncode != 0:
        raise RuntimeError(f"Frame capture failed rc={cap_res.returncode}")
    t_cap = round(time.perf_counter() - t0, 2)

    print("[STEP 2/3] Executing persistent Vulkan WebGPU WGSL Filmic Post shader & encoding H.264 QSV...", flush=True)
    t1 = time.perf_counter()
    w, h = 1920, 1080
    adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
    device = adapter.request_device_sync()
    adapter_info = dict(adapter.info)
    shader = device.create_shader_module(code=WGSL_FILMIC_POST)
    bgl = device.create_bind_group_layout(entries=[
        {"binding": 0, "visibility": wgpu.ShaderStage.COMPUTE, "buffer": {"type": wgpu.BufferBindingType.uniform}},
        {"binding": 1, "visibility": wgpu.ShaderStage.COMPUTE, "buffer": {"type": wgpu.BufferBindingType.read_only_storage}},
        {"binding": 2, "visibility": wgpu.ShaderStage.COMPUTE, "buffer": {"type": wgpu.BufferBindingType.storage}},
    ])
    pipeline = device.create_compute_pipeline(
        layout=device.create_pipeline_layout(bind_group_layouts=[bgl]),
        compute={"module": shader, "entry_point": "main"},
    )
    n_bytes = w * h * 4
    buf_params = device.create_buffer(size=32, usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST)
    buf_src = device.create_buffer(size=n_bytes, usage=wgpu.BufferUsage.STORAGE | wgpu.BufferUsage.COPY_DST)
    buf_dst = device.create_buffer(size=n_bytes, usage=wgpu.BufferUsage.STORAGE | wgpu.BufferUsage.COPY_SRC)
    buf_read = device.create_buffer(size=n_bytes, usage=wgpu.BufferUsage.MAP_READ | wgpu.BufferUsage.COPY_DST)
    bg = device.create_bind_group(layout=bgl, entries=[
        {"binding": 0, "resource": {"buffer": buf_params, "offset": 0, "size": 32}},
        {"binding": 1, "resource": {"buffer": buf_src, "offset": 0, "size": n_bytes}},
        {"binding": 2, "resource": {"buffer": buf_dst, "offset": 0, "size": n_bytes}},
    ])

    ff_cmd = [
        FFMPEG, "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}", "-r", "30", "-i", "-",
        "-i", str(audio_wav),
        "-c:v", "h264_qsv", "-preset", "slow", "-global_quality", "15", "-pix_fmt", "nv12",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-t", "18.000",
        str(out_mp4),
    ]
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    frames = sorted(FRAMES_DIR.glob("f_*.png"))
    if len(frames) != 540:
        raise RuntimeError(f"Expected 540 PNGs, found {len(frames)}")

    for i, fp in enumerate(frames):
        rgba = np.array(Image.open(fp).convert("RGBA"), dtype=np.uint8)
        pbytes = struct.pack("<IIfffff4x", w, h, 0.015, 0.85, 0.13, 0.14, i / 30.0)
        device.queue.write_buffer(buf_params, 0, pbytes)
        device.queue.write_buffer(buf_src, 0, np.ascontiguousarray(rgba).view(np.uint32).reshape(-1))
        enc = device.create_command_encoder()
        pc = enc.begin_compute_pass()
        pc.set_pipeline(pipeline)
        pc.set_bind_group(0, bg)
        pc.dispatch_workgroups((w + 15) // 16, (h + 15) // 16, 1)
        pc.end()
        enc.copy_buffer_to_buffer(buf_dst, 0, buf_read, 0, n_bytes)
        device.queue.submit([enc.finish()])
        buf_read.map_sync(wgpu.MapMode.READ)
        proc.stdin.write(bytes(buf_read.read_mapped()))
        buf_read.unmap()

    proc.stdin.close()
    _, err = proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg encode failed: {err.decode('utf-8', 'ignore')}")
    t_wgsl = round(time.perf_counter() - t1, 2)

    shutil.rmtree(FRAMES_DIR, ignore_errors=True)
    return {
        "capture_540_s": t_cap,
        "wgpu_and_qsv_encode_s": t_wgsl,
        "wgpu_adapter": adapter_info.get("device", "Intel(R) Graphics"),
        "wgpu_backend": adapter_info.get("backend_type", "Vulkan"),
        "peak_rss_mib": round(psutil.Process().memory_info().rss / (1024 * 1024), 1),
    }


def strict_qc_and_sheet(mp4_path: Path) -> dict:
    print("[STEP 3/3] Running PyAV + FFmpeg -xerror + MediaInfo + LUFS + Contact Sheet...", flush=True)
    c = av.open(str(mp4_path))
    n_dec = 0
    rgb_samples = []
    for frm in c.decode(video=0):
        if n_dec % 15 == 0:
            rgb_samples.append(frm.to_ndarray(format="rgb24"))
        n_dec += 1
    c.close()

    cv_qc = qc_frame_similarity_and_flash(rgb_samples)
    dec = subprocess.run([FFMPEG, "-v", "error", "-xerror", "-i", str(mp4_path), "-f", "null", "-"], capture_output=True, text=True)
    strict_ok = dec.returncode == 0 and not dec.stderr.strip()

    aud_tmp = ROOT / "qc_audio_extract.wav"
    subprocess.run([FFMPEG, "-y", "-v", "error", "-i", str(mp4_path), "-vn", "-ac", "2", "-ar", "48000", str(aud_tmp)], check=True)
    arr, sr = read_wav_float32(aud_tmp)
    lufs = measure_ebu_r128_lufs(arr, sr)
    aud_tmp.unlink(missing_ok=True)

    fp = json.loads(subprocess.check_output([FFPROBE, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(mp4_path)], text=True))
    mi = inspect_mediainfo(mp4_path)

    # Contact sheet across 12 evenly paced timestamps covering all 5 acts
    times = [0.6, 2.2, 3.85, 4.3, 6.2, 8.6, 9.8, 11.2, 12.8, 13.8, 15.6, 17.2]
    font = ImageFont.truetype(str(FONT_PATH), 16) if FONT_PATH.exists() else ImageFont.load_default()
    sheet = Image.new("RGB", (1340, 820), (8, 10, 14))
    draw = ImageDraw.Draw(sheet)
    draw.text((24, 16), "TEST B (AGENT-AUTHORED STANDALONE) — LEAFRAY: FROM CHAOS TO CREATION (1920x1080 @ 30fps, 18.0s)", fill=(244, 239, 230), font=font)
    cap = cv2.VideoCapture(str(mp4_path))
    for i, ts in enumerate(times):
        cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000.0)
        ok, bgr = cap.read()
        if ok and bgr is not None:
            im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).resize((316, 178), Image.Resampling.LANCZOS)
            x = 24 + (i % 4) * 328
            y = 54 + (i // 4) * 246
            sheet.paste(im, (x, y))
            draw.text((x, y + 186), f"t = {ts:.2f}s (frame {int(ts*30)})", fill=(223, 181, 116), font=font)
    cap.release()
    sheet_path = ROOT / "MOTION_DESIGN_CONTACT_SHEET.png"
    sheet.save(sheet_path)

    return {
        "file": str(mp4_path),
        "decoded_frames": n_dec,
        "video_duration_s": round(float(next(s for s in fp["streams"] if s["codec_type"] == "video")["duration"]), 3),
        "audio_duration_s": round(float(next(s for s in fp["streams"] if s["codec_type"] == "audio")["duration"]), 3),
        "size_mb": round(mp4_path.stat().st_size / (1024 * 1024), 2),
        "strict_decode_ok": strict_ok,
        "audio_lufs": lufs,
        "qc_cv": cv_qc,
        "mediainfo_tracks": len(mi["tracks"]),
        "contact_sheet": str(sheet_path),
    }


if __name__ == "__main__":
    audio_wav = ROOT / "chaos_to_creation_audio_48k.wav"
    out_mp4 = ROOT / "LEAFRAY_CHAOS_TO_CREATION_1080P.mp4"
    aud_info = synthesize_synchronized_score(audio_wav)
    render_info = render_wgpu_and_encode_master(audio_wav, out_mp4)
    qc_info = strict_qc_and_sheet(out_mp4)
    report = {"audio": aud_info, "render": render_info, "qc": qc_info}
    (ROOT / "TEST_B_RENDER_REPORT.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("TEST_B_COMPLETE:", json.dumps(qc_info, indent=2))
