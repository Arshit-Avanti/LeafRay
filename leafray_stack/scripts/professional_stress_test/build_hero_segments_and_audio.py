"""Stage C, E, F, G — Multi-bus 48kHz Audio Mastering + WebGPU WGSL Post-FX +
VidStab 2-pass Stabilization + LUT Grading + WebGL2 Moving-Frame GLSL Transitions.
Runs sequentially on 16 GiB RAM laptop with Intel QSV (h264_qsv) and libx264 fallback.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
import shutil
import sys
import time

import av
import numpy as np
import psutil
import soundfile as sf

WORKTREE = Path(r"D:\LeafRayData\worktrees\leafray-ag02")
sys.path.insert(0, str(WORKTREE))

from leafray_stack.engines.python import resolve_ffmpeg, resolve_ffprobe
from leafray_stack.engines.python.audio_mastering import (
    analyze_beats_and_onsets,
    build_dialogue_mastering_chain,
    measure_ebu_r128_lufs,
    normalize_lufs_in_memory,
    read_wav_float32,
)
from leafray_stack.engines.python.color_science import build_lut3d_filter, match_shot_exposure_gain
from leafray_stack.engines.python.vfx_ffmpeg import (
    vfx_film_grain_organic,
    vfx_ken_burns_push,
    vfx_vidstab_two_pass_args,
)
from leafray_stack.engines.web.shaders.wgpu_shader_pass import WGSL_FILMIC_POST
import struct
import wgpu

ROOT = Path(r"D:\LeafRayData\ag02\professional_stress_test")
WORK = ROOT / "work"
CLIPS_DIR = WORK / "clips"
TRANS_DIR = WORK / "transitions"
TMP_DIR = Path(r"D:\LeafRayData\temp\stress_work")
CLIPS_DIR.mkdir(parents=True, exist_ok=True)
TRANS_DIR.mkdir(parents=True, exist_ok=True)
TMP_DIR.mkdir(parents=True, exist_ok=True)

PEXELS = Path(r"D:\LeafRayData\temp\cx01-camera-acceptance-20261209\sources")
EXTRA_V = ROOT / "sources_extra" / "video"
EXTRA_A = ROOT / "sources_extra" / "audio"
LEAF_A = WORKTREE / "leafray_stack" / "creative_assets" / "audio"
SHADERS = WORKTREE / "leafray_stack" / "creative_assets" / "shaders"
WEBGL_RUNNER = ROOT / "webgl_clip_transition.mjs"

FFMPEG = resolve_ffmpeg()
FFPROBE = resolve_ffprobe()

# Exact beat-locked cut points from Warm Sunset (100.45 BPM, librosa) -> 36.000s total
CUT_POINTS_S = [0.000, 4.224, 7.819, 11.424, 16.224, 21.621, 25.824, 30.624, 36.000]


def _run(cmd: list[str], *, desc: str) -> float:
    t0 = time.perf_counter()
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"[{desc}] failed (rc={p.returncode}):\n{p.stderr[-1000:]}")
    return round(time.perf_counter() - t0, 2)


def _encode_args(qsv: bool = True) -> list[str]:
    if qsv:
        return ["-c:v", "h264_qsv", "-preset", "medium", "-global_quality", "16", "-pix_fmt", "nv12"]
    return ["-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p"]


def build_audio_master() -> dict:
    """Stage G — Build multi-bus 36.0s 48kHz stereo master normalized strictly to -14.0 LUFS."""
    print("[AUDIO] Preparing 48kHz PCM tracks & building sidechain-ducked mix...", flush=True)
    music = EXTRA_A / "warm_sunset_music_48k.wav"
    amb = PEXELS / "cafe-ambiance.ogg"
    roaster = EXTRA_A / "coffee_roaster_ccby4.ogg"
    grinder = EXTRA_A / "coffee_grinder_pd.ogg"
    espresso = EXTRA_A / "espresso_machine_pd.ogg"
    moka_vid = EXTRA_V / "coffee_mill_beans_ccby3.webm"
    whoosh = LEAF_A / "whoosh_clean_045s.wav"
    sub_imp = LEAF_A / "sub_impact_090s.wav"
    chime = LEAF_A / "callout_chime_065s.wav"

    # Extract clean 48kHz native ASMR pour audio segment (261.0..266.0s) from Moka/Mill video
    asmr_pour_wav = WORK / "foley_asmr_pour.wav"
    _run([
        FFMPEG, "-y", "-v", "error", "-ss", "261.0", "-t", "5.2", "-i", str(moka_vid),
        "-vn", "-af", "highpass=f=80,afftdn=nf=-26,aresample=48000:resampler=soxr", "-ac", "2", str(asmr_pour_wav)
    ], desc="extract_asmr_pour")

    # Ensure all inputs are stereo 48kHz and pad foley cleanly to exact 36.000s so sidechaincompress NEVER stops early at 31.274s
    pre_norm_wav = WORK / "audio_pre_lufs.wav"
    norm_s = "aformat=sample_rates=48000:channel_layouts=stereo"
    fc = ";".join([
        # [0] Music bed: 36.0s Warm Sunset gentle warm low-cut + smooth 2.0s outro fade
        f"[0:a]{norm_s},atrim=0:36.0,asetpts=PTS-STARTPTS,highpass=f=42,equalizer=f=240:t=q:w=1.2:g=-1.5,volume=0.82,afade=t=in:st=0:d=0.45,afade=t=out:st=34.0:d=2.0[mus]",
        # [1] Real cafe ambience bed (-28 LUFS texture)
        f"[1:a]{norm_s},atrim=8.0:44.0,asetpts=PTS-STARTPTS,highpass=f=120,lowpass=f=6500,volume=0.16,afade=t=in:st=0:d=0.6,afade=t=out:st=33.8:d=2.2[amb]",
        # [2] Roaster beans tumbling @ 0.0 -> 4.3s
        f"[2:a]{norm_s},atrim=1.0:5.5,asetpts=PTS-STARTPTS,highpass=f=110,volume=0.52,afade=t=in:st=0:d=0.25,afade=t=out:st=3.7:d=0.6[f1]",
        # [3] Mechanical coffee grinder J-cut pre-roll @ 3870ms -> 7.9s
        f"[3:a]{norm_s},atrim=0.5:4.5,asetpts=PTS-STARTPTS,highpass=f=90,equalizer=f=1800:t=q:w=1.2:g=2.0,volume=0.48,afade=t=in:st=0:d=0.28,afade=t=out:st=3.5:d=0.5,adelay=3870:all=1[f2]",
        # [4] Pressurized espresso machine extraction @ 15950ms -> 21.65s
        f"[4:a]{norm_s},atrim=2.0:7.8,asetpts=PTS-STARTPTS,highpass=f=120,afftdn=nf=-28,volume=0.58,afade=t=in:st=0:d=0.35,afade=t=out:st=5.1:d=0.7,adelay=15950:all=1[f3]",
        # [5] Extracted ASMR coffee pour @ 21620ms -> 25.9s
        f"[5:a]{norm_s},atrim=0:4.4,asetpts=PTS-STARTPTS,volume=0.75,afade=t=in:st=0:d=0.25,afade=t=out:st=3.8:d=0.6,adelay=21620:all=1[f4]",
        # [6] Transition whooshes on WebGL shaders (7570ms & 21320ms)
        f"[6:a]{norm_s},asplit=2[w1a][w1b]",
        "[w1a]volume=0.32,adelay=7570:all=1[w1]",
        "[w1b]volume=0.32,adelay=21320:all=1[w2]",
        # [7] Warm sub-impact swell at Espresso apex (16224ms)
        f"[7:a]{norm_s},volume=0.28,adelay=16224:all=1[sub]",
        # [8] Soft endplate glint chime at Serve reveal (30624ms)
        f"[8:a]{norm_s},volume=0.26,adelay=30624:all=1[chime]",
        # Continuous 36.0s zero bed keeps foley_bus strictly 36.000s long!
        "anullsrc=r=48000:cl=stereo:d=36.0[sil36]",
        "[sil36][f1][f2][f3][f4][w1][w2][sub][chime]amix=inputs=9:duration=first:normalize=0,atrim=0:36.0,asetpts=PTS-STARTPTS[foley_bus]",
        "[foley_bus]asplit=2[f_sc][f_mix]",
        "[mus][f_sc]sidechaincompress=threshold=0.04:ratio=2.4:attack=30:release=420:makeup=1[mus_ducked]",
        "[mus_ducked][amb][f_mix]amix=inputs=3:duration=first:normalize=0,acompressor=threshold=0.22:ratio=2.0:attack=15:release=160,alimiter=limit=0.90:level=0:latency=1,aresample=48000:resampler=soxr,apad=whole_dur=36.0,atrim=0:36.0[aout]",
    ])
    _run([
        FFMPEG, "-y", "-v", "error",
        "-i", str(music), "-i", str(amb), "-i", str(roaster), "-i", str(grinder),
        "-i", str(espresso), "-i", str(asmr_pour_wav), "-i", str(whoosh), "-i", str(sub_imp), "-i", str(chime),
        "-filter_complex", fc, "-map", "[aout]", "-ac", "2", "-ar", "48000", str(pre_norm_wav)
    ], desc="build_pre_lufs_mix")

    raw_arr, sr = read_wav_float32(pre_norm_wav)
    dur_aud = len(raw_arr) / sr
    if abs(dur_aud - 36.0) > 0.05:
        raise RuntimeError(f"Expected 36.00s audio master, got {dur_aud:.3f}s")
    before_lufs = measure_ebu_r128_lufs(raw_arr, sr)
    norm_arr = normalize_lufs_in_memory(raw_arr, sr, target_lufs=-14.0)
    after_lufs = measure_ebu_r128_lufs(norm_arr, sr)
    master_wav = WORK / "commercial_audio_master_48k.wav"
    sf.write(str(master_wav), norm_arr, sr, subtype="PCM_16")
    beats_check = analyze_beats_and_onsets(master_wav)
    print(f"[AUDIO] Before={before_lufs} -> After={after_lufs} (target -14.0 LUFS @ {sr}Hz)", flush=True)
    return {
        "master_wav": str(master_wav),
        "sample_rate": sr,
        "duration_s": round(len(norm_arr) / sr, 3),
        "before_lufs": before_lufs,
        "after_lufs": after_lufs,
        "detected_bpm": beats_check["estimated_bpm"],
    }


def apply_wgpu_pass_to_clip(src_mp4: Path, out_mp4: Path, *, halation: float, grain: float, aberration: float) -> None:
    """Decode frames via PyAV, run persistent Vulkan WebGPU WGSL Filmic Post pipeline, encode via FFmpeg QSV."""
    container = av.open(str(src_mp4))
    stream = container.streams.video[0]
    w, h = stream.width, stream.height

    adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
    device = adapter.request_device_sync()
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

    proc = subprocess.Popen(
        [FFMPEG, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}", "-r", "30", "-i", "-",
         *_encode_args(True), str(out_mp4)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    assert proc.stdin is not None
    idx = 0
    for frm in container.decode(video=0):
        rgba = np.ascontiguousarray(frm.to_ndarray(format="rgba"))
        pbytes = struct.pack("<IIfffff4x", w, h, grain, aberration, halation, 0.14, idx / 30.0)
        device.queue.write_buffer(buf_params, 0, pbytes)
        device.queue.write_buffer(buf_src, 0, rgba.view(np.uint32).reshape(-1))
        enc = device.create_command_encoder()
        pc = enc.begin_compute_pass()
        pc.set_pipeline(pipeline)
        pc.set_bind_group(0, bg)
        pc.dispatch_workgroups((w + 15) // 16, (h + 15) // 16, 1)
        pc.end()
        enc.copy_buffer_to_buffer(buf_dst, 0, buf_read, 0, n_bytes)
        device.queue.submit([enc.finish()])
        buf_read.map_sync(wgpu.MapMode.READ)
        out_bytes = bytes(buf_read.read_mapped())
        buf_read.unmap()
        proc.stdin.write(out_bytes)
        idx += 1
    proc.stdin.close()
    _, err = proc.communicate()
    container.close()
    if proc.returncode != 0:
        raise RuntimeError(f"WGPU video encode failed: {err.decode('utf-8','ignore')}")


def render_webgl_transition_clip(
    clip_a: Path, clip_b: Path, out_mp4: Path, *,
    w: int, h: int, frames_n: int, glsl_path: Path, uniforms: dict
) -> None:
    """Extract tail of clip_a + head of clip_b as PNGs, run moving WebGL2 shader, encode QSV."""
    t_a_dir = TMP_DIR / f"{out_mp4.stem}_A"
    t_b_dir = TMP_DIR / f"{out_mp4.stem}_B"
    t_out_dir = TMP_DIR / f"{out_mp4.stem}_OUT"
    for d in (t_a_dir, t_b_dir, t_out_dir):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True, exist_ok=True)

    # Probe exact clip_a duration to extract last N frames cleanly
    dur_a = float(subprocess.check_output([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(clip_a)], text=True).strip())
    ss_a = max(0.0, dur_a - (frames_n / 30.0))
    _run([FFMPEG, "-y", "-v", "error", "-ss", f"{ss_a:.4f}", "-i", str(clip_a), "-frames:v", str(frames_n), str(t_a_dir / "a_%04d.png")], desc=f"extA_{out_mp4.stem}")
    _run([FFMPEG, "-y", "-v", "error", "-ss", "0", "-i", str(clip_b), "-frames:v", str(frames_n), str(t_b_dir / "b_%04d.png")], desc=f"extB_{out_mp4.stem}")

    cfg_path = TMP_DIR / f"{out_mp4.stem}_cfg.json"
    cfg_path.write_text(json.dumps({
        "framesADir": str(t_a_dir),
        "framesBDir": str(t_b_dir),
        "outDir": str(t_out_dir),
        "width": w,
        "height": h,
        "glslFile": str(glsl_path),
        "uniforms": uniforms,
    }), encoding="utf-8")
    _run(["node", str(WEBGL_RUNNER), str(cfg_path)], desc=f"webgl_{out_mp4.stem}")
    _run([
        FFMPEG, "-y", "-v", "error", "-framerate", "30", "-i", str(t_out_dir / "t_%04d.png"),
        *_encode_args(True), str(out_mp4)
    ], desc=f"enc_{out_mp4.stem}")
    for d in (t_a_dir, t_b_dir, t_out_dir):
        shutil.rmtree(d, ignore_errors=True)


def build_base_clips_and_transitions(aspect: str) -> dict:
    w, h = (1080, 1920) if aspect == "9:16" else (1920, 1080)
    tag = "9x16" if aspect == "9:16" else "16x9"
    tracks = json.loads((ROOT / "analysis" / "lk_motion_tracks.json").read_text(encoding="utf-8"))
    finfo = {c["clip"]: c for c in json.loads((ROOT / "analysis" / "footage_intelligence_report.json").read_text(encoding="utf-8"))["clips"]}

    lut_warm = build_lut3d_filter("luxury_warm_editorial_v1", intensity=0.82)
    lut_food = build_lut3d_filter("restaurant_appetizing_v1", intensity=0.84)

    # Note: Shot transitions 2->3 (15 frames = 0.500s centered @ 7.819s -> 0.250s overlap each side)
    # and 5->6 (18 frames = 0.600s centered @ 21.621s -> 0.300s overlap each side)
    tA_half = 0.250
    tB_half = 0.300

    # Prepare 8 pre-graded base segments aligned cleanly to beat grid
    seg_files: list[Path] = []

    def prep_clip(idx: int, src: Path, ss: float, out_dur: float, speed: float = 1.0, lut_fc: str = lut_food, extra_vf: str = "", use_wgpu: bool = False, stab: bool = False) -> Path:
        out_p = CLIPS_DIR / f"{tag}_shot{idx}.mp4"
        in_dur = out_dur * speed
        clip_meta = finfo.get(src.name, {"mean_luma_0_255": 95.0})
        gain_ev = match_shot_exposure_gain(96.0 / 255.0, clip_meta["mean_luma_0_255"] / 255.0)
        eq_str = f"eq=brightness={gain_ev*0.55:.3f}:contrast=1.04:saturation=1.06"
        scale_crop = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
        if extra_vf and "crop=" in extra_vf:
            scale_crop = extra_vf
        elif extra_vf:
            scale_crop = f"{scale_crop},{extra_vf}"

        vf_parts = [
            f"setpts=(PTS-STARTPTS)/{speed:.4f}" if abs(speed - 1.0) > 0.01 else "setpts=PTS-STARTPTS",
            "fps=30",
            scale_crop,
            eq_str,
            lut_fc,
            "vignette=PI/6.5",
        ]
        if stab:
            trf = TMP_DIR / f"{tag}_shot{idx}.trf"
            det, tx = vfx_vidstab_two_pass_args(trf, shakiness=5, smoothing=16)
            _run([FFMPEG, "-y", "-v", "error", "-ss", f"{ss:.3f}", "-t", f"{in_dur:.3f}", "-i", str(src), "-vf", f"{scale_crop},{det}", "-f", "null", "-"], desc=f"vidstab_det_{tag}_{idx}")
            vf_parts.insert(3, tx)

        raw_stage = TMP_DIR / f"{tag}_shot{idx}_prewgpu.mp4" if use_wgpu else out_p
        _run([
            FFMPEG, "-y", "-v", "error", "-ss", f"{ss:.3f}", "-t", f"{in_dur:.3f}", "-i", str(src),
            "-an", "-vf", ",".join(vf_parts), *_encode_args(True), str(raw_stage)
        ], desc=f"prep_{tag}_shot{idx}")
        if use_wgpu:
            apply_wgpu_pass_to_clip(raw_stage, out_p, halation=0.14, grain=0.022, aberration=1.2)
            raw_stage.unlink(missing_ok=True)
        seg_files.append(out_p)
        return out_p

    # Exact 30fps frame-aligned cuts summing strictly to 1080 frames (36.000s):
    # s1=127f, s2=93+15=108f, s3=15+108=123f, s4=144f, s5=144+18=162f, s6=18+126=144f, s7=144f, s8=161f
    s1_extra = "" if aspect == "16:9" else f"crop=h=ih:w=round(ih*9/16/2)*2:x='(iw-ow)/2',scale={w}:{h}:flags=lanczos,setsar=1"
    s1 = prep_clip(1, EXTRA_V / "coffee_mill_beans_ccby3.webm", 4.10, 127 / 30.0, speed=1.0, lut_fc=lut_warm, extra_vf=s1_extra, use_wgpu=True)

    s2_extra = "" if aspect == "16:9" else f"crop=h=ih:w=round(ih*9/16/2)*2:x='(iw-ow)/2',scale={w}:{h}:flags=lanczos,setsar=1"
    s2 = prep_clip(2, EXTRA_V / "coffee_mill_beans_ccby3.webm", 16.0, 108 / 30.0, speed=1.28, lut_fc=lut_warm, extra_vf=s2_extra)

    if aspect == "16:9":
        s3 = prep_clip(3, PEXELS / "7488717.mp4", 0.40, 123 / 30.0, speed=1.10, lut_fc=lut_warm)
    else:
        s3 = prep_clip(3, PEXELS / "7487673.mp4", 1.50, 123 / 30.0, speed=1.10, lut_fc=lut_warm)

    if aspect == "16:9":
        kb = vfx_ken_burns_push(w, h, duration_s=144 / 30.0, fps=30, zoom_end=1.07)
        s4 = prep_clip(4, PEXELS / "7488719.mp4", 1.20, 144 / 30.0, speed=1.0, lut_fc=lut_food, extra_vf=kb)
    else:
        s4 = prep_clip(4, PEXELS / "7488720.mp4", 1.20, 144 / 30.0, speed=1.0, lut_fc=lut_food)

    if aspect == "16:9":
        s5 = prep_clip(5, PEXELS / "7487671.mp4", 2.60, 162 / 30.0, speed=1.18, lut_fc=lut_food, extra_vf="unsharp=5:5:0.45", use_wgpu=True)
    else:
        s5 = prep_clip(5, PEXELS / "7487674.mp4", 2.20, 162 / 30.0, speed=1.18, lut_fc=lut_food, use_wgpu=True)

    if aspect == "16:9":
        s6 = prep_clip(6, EXTRA_V / "coffee_mill_beans_ccby3.webm", 261.2, 144 / 30.0, speed=1.0, lut_fc=lut_warm)
    else:
        s6 = prep_clip(6, PEXELS / "7488728.mp4", 5.80, 144 / 30.0, speed=1.0, lut_fc=lut_warm)

    if aspect == "16:9":
        s7 = prep_clip(7, EXTRA_V / "coffee_mill_beans_ccby3.webm", 205.2, 144 / 30.0, speed=1.0, lut_fc=lut_food)
    else:
        s7 = prep_clip(7, PEXELS / "7488726.mp4", 8.20, 144 / 30.0, speed=1.0, lut_fc=lut_food)

    if aspect == "16:9":
        kb8 = vfx_ken_burns_push(w, h, duration_s=161 / 30.0, fps=30, zoom_end=1.08)
        s8 = prep_clip(8, PEXELS / "7487669.mp4", 2.40, 161 / 30.0, speed=1.0, lut_fc=lut_warm, extra_vf=kb8, stab=True)
    else:
        avg_cx = sum(p[0] for p in tracks["serve_cup_7487669"]["points"][-10:]) / 10.0
        lk_crop = f"crop=w=608:h=1080:x='clip(round(iw*{avg_cx:.3f}-304),0,iw-608)':y=0,scale=1080:1920:flags=lanczos,setsar=1"
        s8 = prep_clip(8, PEXELS / "7487669.mp4", 2.40, 161 / 30.0, speed=1.0, lut_fc=lut_warm, extra_vf=lk_crop, stab=True)

    # Render Moving-Frame WebGL2 Shader Transitions (A: smooth whip_pan_blur @ 15f; B: restrained chromatic_pulse @ 18f)
    trans_a = TRANS_DIR / f"{tag}_transA_whip.mp4"
    render_webgl_transition_clip(
        s2, s3, trans_a, w=w, h=h, frames_n=15,
        glsl_path=SHADERS / "whip_pan_blur.glsl",
        uniforms={"angle": 0.0, "strength": 0.13},
    )
    trans_b = TRANS_DIR / f"{tag}_transB_chroma.mp4"
    render_webgl_transition_clip(
        s5, s6, trans_b, w=w, h=h, frames_n=18,
        glsl_path=SHADERS / "chromatic_pulse_transition.glsl",
        uniforms={"zoomAmount": 0.16, "chromaOffset": 0.0065},
    )
    print(f"[CLIPS] {aspect} 8 base segments + 2 WebGL shader transitions built.", flush=True)
    return {
        "aspect": aspect,
        "segments": [str(p) for p in seg_files],
        "trans_a": str(trans_a),
        "trans_b": str(trans_b),
    }


if __name__ == "__main__":
    t_start = time.perf_counter()
    audio_info = build_audio_master()
    meta_16 = build_base_clips_and_transitions("16:9")
    meta_9 = build_base_clips_and_transitions("9:16")
    manifest = {
        "audio": audio_info,
        "video_16x9": meta_16,
        "video_9x16": meta_9,
        "elapsed_s": round(time.perf_counter() - t_start, 2),
        "peak_rss_mib": round(psutil.Process().memory_info().rss / (1024 * 1024), 1),
    }
    (ROOT / "analysis" / "intermediate_build_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("ALL_SEGMENTS_AND_AUDIO_BUILT:", manifest["elapsed_s"], "s")
