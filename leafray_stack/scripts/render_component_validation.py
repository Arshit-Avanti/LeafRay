"""Render & validate LeafRay AG-02 reusable HyperFrames alpha overlays, WebGL gl-transitions, WebGPU WGSL,
and full multi-engine 16:9 / 9:16 composited videos ([COMPONENT TEST] — zero fake real-footage claims).
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import psutil

STACK_ROOT = Path(__file__).resolve().parents[1]
if str(STACK_ROOT) not in sys.path:
    sys.path.insert(0, str(STACK_ROOT))

from engines.python import HYPERFRAMES_CMD, NODE_STACK_DIR, resolve_ffmpeg, resolve_ffprobe
from engines.python.audio_mastering import build_dialogue_mastering_chain, measure_ebu_r128_lufs
from engines.python.color_science import build_lut3d_filter
from engines.python.vfx_ffmpeg import vfx_film_grain_organic, vfx_halation_film_glow
from engines.web.shaders.wgpu_shader_pass import run_wgsl_filmic_pass

FFMPEG = resolve_ffmpeg()
FFPROBE = resolve_ffprobe()
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
OUT_DIR = Path(r"D:\LeafRayData\ag02\renders\components")
BENCH_DIR = Path(r"D:\LeafRayData\ag02\renders\benchmarks")
AUDIO_ASSETS = STACK_ROOT / "creative_assets" / "audio"
FONT_INTER = STACK_ROOT / "creative_assets" / "fonts" / "Inter-Variable.ttf"


def _run_timed(cmd: list[str], env: dict[str, str] | None = None) -> tuple[float, float]:
    t0 = time.perf_counter()
    log = OUT_DIR / "_tmp_render.log"
    with log.open("w", encoding="utf-8", errors="replace") as lf:
        p = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, env=env)
        psp = psutil.Process(p.pid)
        peak = 0
        while p.poll() is None:
            try:
                mem = psp.memory_info().rss
                for ch in psp.children(recursive=True):
                    mem += ch.memory_info().rss
                peak = max(peak, mem)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            time.sleep(0.1)
    if p.returncode != 0:
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(cmd)}\n{log.read_text()[-1800:]}")
    return round(time.perf_counter() - t0, 2), round(peak / (1024 * 1024), 1)


def _probe(path: Path) -> dict:
    raw = subprocess.check_output(
        [FFPROBE, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)], text=True
    )
    d = json.loads(raw)
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), {})
    return {
        "duration_s": round(float(d.get("format", {}).get("duration", 0.0)), 3),
        "size_bytes": path.stat().st_size,
        "width": v.get("width"),
        "height": v.get("height"),
        "pix_fmt": v.get("pix_fmt"),
        "codec": v.get("codec_name"),
        "fps": v.get("r_frame_rate"),
        "audio_rate": a.get("sample_rate"),
        "alpha_mode": v.get("tags", {}).get("alpha_mode"),
    }


def _sheet(video: Path, timestamps: list[float], out_png: Path, title: str) -> None:
    font = ImageFont.truetype(str(FONT_INTER), 18) if FONT_INTER.is_file() else ImageFont.load_default()
    thumbs = []
    for idx, ts in enumerate(timestamps):
        tp = OUT_DIR / f"_snap_{idx}.png"
        subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-ss", str(ts), "-i", str(video), "-frames:v", "1", str(tp)], check=True)
        im = Image.open(tp).convert("RGB")
        w = 480
        h = int(round(im.height * (480 / im.width)))
        im = im.resize((w, h), Image.Resampling.LANCZOS)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, w, 30], fill=(10, 12, 16))
        dr.text((12, 6), f"t = {ts:.2f}s", fill=(235, 225, 205), font=font)
        thumbs.append(im)
    tw, th = thumbs[0].size
    sheet = Image.new("RGB", (tw * 2, th * 2 + 44), (14, 16, 20))
    dr = ImageDraw.Draw(sheet)
    dr.text((16, 11), title, fill=(245, 240, 230), font=font)
    for i, im in enumerate(thumbs):
        sheet.paste(im, ((i % 2) * tw, 44 + (i // 2) * th))
    sheet.save(out_png)


def _data_url(png_path: Path) -> str:
    b64 = base64.b64encode(png_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    hf_cache = Path(r"D:\LeafRayData\temp\hf-cache")
    hf_cache.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PUPPETEER_EXECUTABLE_PATH"] = CHROME
    env["HYPERFRAMES_BROWSER_PATH"] = CHROME
    env["HYPERFRAMES_RENDER_LOCK"] = "off"
    env["HYPERFRAMES_EXTRACT_CACHE_DIR"] = str(hf_cache)

    report: dict = {"label": "COMPONENT TEST — procedural/benchmark sources, zero fake real-footage claim", "artifacts": {}}

    # 1. Render all 4 reusable HyperFrames alpha WebM overlays (+ portrait variant)
    renderer_mjs = STACK_ROOT / "engines" / "web" / "render_motion_component.mjs"
    hf_jobs = [
        ("callout_16x9", STACK_ROOT / "engines/web/motion/editorial_callout", OUT_DIR / "overlay_editorial_callout_16x9_alpha.webm", "2d"),
        ("callout_9x16", STACK_ROOT / "engines/web/motion/editorial_callout_portrait", OUT_DIR / "overlay_editorial_callout_9x16_alpha.webm", "2d"),
        ("captions_9x16", STACK_ROOT / "engines/web/motion/caption_kinetic_overlay", OUT_DIR / "overlay_captions_hindi_hinglish_9x16_alpha.webm", "2d"),
        ("data_curve_16x9", STACK_ROOT / "engines/web/motion/data_trajectory_callout", OUT_DIR / "overlay_data_trajectory_16x9_alpha.webm", "2d"),
        ("spatial_rings_16x9", STACK_ROOT / "engines/web/motion/spatial_turntable_plate", OUT_DIR / "overlay_spatial_rings_16x9_alpha.webm", "webgl"),
    ]
    for name, comp_dir, out_webm, mode_gl in hf_jobs:
        if out_webm.is_file() and out_webm.stat().st_size > 10_000:
            print(f"[COMPONENT] Using existing alpha WebM: {out_webm.name}", flush=True)
            report["artifacts"][name] = {"file": str(out_webm), "render_s": 0.0, "peak_ram_mib": 0.0, **_probe(out_webm)}
            continue
        print(f"[COMPONENT] Rendering deterministic CDP + VP9 alpha WebM: {name}...", flush=True)
        tmp_frames = OUT_DIR / f"_frames_{name}"
        s, ram = _run_timed([
            "node", str(renderer_mjs), "--cli",
            str(comp_dir), str(out_webm), str(tmp_frames), mode_gl,
        ], env=env)
        subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-xerror", "-c:v", "libvpx-vp9", "-i", str(out_webm), "-f", "null", "-"], check=True)
        report["artifacts"][name] = {"file": str(out_webm), "render_s": s, "peak_ram_mib": ram, **_probe(out_webm)}

    # 2. Render WebGL gl-transitions transition sequence & WebGPU WGSL filmic post plate
    frame_a = BENCH_DIR / "hero_benchmark_e_documentary.png"
    frame_b = BENCH_DIR / "hero_benchmark_a_luxury.png"
    gl_dir = OUT_DIR / "_gl_frames"
    gl_out_mp4 = OUT_DIR / "transition_webgl_directional_warp.mp4"
    node_script = STACK_ROOT / "engines" / "web" / "shaders" / "gl_transition_runner.mjs"
    node_uri = node_script.as_uri()
    runner_js = f"""
    import {{ renderGlTransitionSequence }} from {json.dumps(node_uri)};
    await renderGlTransitionSequence({{
      frameADataUrl: {json.dumps(_data_url(frame_a))},
      frameBDataUrl: {json.dumps(_data_url(frame_b))},
      transitionName: "DirectionalWarp",
      width: 1280, height: 720, frameCount: 18,
      outDir: {json.dumps(str(gl_dir).replace("\\\\", "/"))}
    }});
    """
    tmp_mjs = OUT_DIR / "_run_gl.mjs"
    tmp_mjs.write_text(runner_js, encoding="utf-8")
    print("[COMPONENT] Rendering WebGL gl-transitions DirectionalWarp...", flush=True)
    gl_s, gl_ram = _run_timed(["node", str(tmp_mjs)], env=env)
    subprocess.run([
        FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
        "-framerate", "30", "-i", str(gl_dir / "frame_%04d.png"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(gl_out_mp4),
    ], check=True)
    report["artifacts"]["webgl_gl_transition"] = {"file": str(gl_out_mp4), "render_s": gl_s, "peak_ram_mib": gl_ram, **_probe(gl_out_mp4)}

    # WebGPU WGSL Filmic Pass side-by-side comparison + GL-transition midframe
    base_rgba = np.array(Image.open(frame_b).convert("RGBA").resize((1280, 720), Image.Resampling.LANCZOS))
    wgsl_rgba, wgsl_info = run_wgsl_filmic_pass(base_rgba, grain_amp=0.055, aberration_px=4.0, halation_strength=0.45, vignette_strength=0.28)
    split_rgba = base_rgba.copy()
    split_rgba[:, 640:, :] = wgsl_rgba[:, 640:, :]
    split_rgba[:, 638:642, :3] = [226, 169, 89]
    wgpu_png = OUT_DIR / "wgpu_wgsl_filmic_split_check.png"
    Image.fromarray(split_rgba).convert("RGB").save(wgpu_png)
    # Build combined WebGL + WebGPU check sheet
    font = ImageFont.truetype(str(FONT_INTER), 20)
    gl_mid = Image.open(gl_dir / "frame_0009.png").convert("RGB").resize((960, 540), Image.Resampling.LANCZOS)
    wg_im = Image.open(wgpu_png).convert("RGB").resize((960, 540), Image.Resampling.LANCZOS)
    combo = Image.new("RGB", (1920, 590), (14, 16, 20))
    dr = ImageDraw.Draw(combo)
    dr.text((18, 12), "WebGL gl-transitions (DirectionalWarp frame 9/18)     |     WebGPU WGSL Compute Shader (Left: Raw | Right: Aberration+Halation+Grain)", fill=(242, 236, 224), font=font)
    combo.paste(gl_mid, (0, 50))
    combo.paste(wg_im, (960, 50))
    combo.save(OUT_DIR / "sheet_webgl_wgpu_checks.png")
    report["artifacts"]["wgpu_wgsl_pass"] = {"file": str(wgpu_png), **wgsl_info}

    # 3. Full Multi-Engine Composited Validation Video (16:9) — [COMPONENT TEST]
    # Combines benchmark_e + benchmark_a + smoothleft transition + natural_cinematic LUT + halation + grain + 3 VP9 alpha overlays + SFX + EBU R128 -14 LUFS
    out_16x9 = OUT_DIR / "component_validation_16x9_composite.mp4"
    print("[COMPONENT] Compositing 16:9 multi-engine master...", flush=True)
    lut_f = build_lut3d_filter("natural_cinematic_v1", intensity=0.55)
    hal_f = vfx_halation_film_glow(0.18)
    grn_f = vfx_film_grain_organic(6)
    fc16 = (
        "[0:v]trim=start=1.0:end=4.5,setpts=PTS-STARTPTS,fps=30,settb=1/30[v0];"
        "[1:v]trim=start=2.5:end=6.3,setpts=PTS-STARTPTS,fps=30,settb=1/30[v1];"
        f"[v0][v1]xfade=transition=smoothleft:duration=0.35:offset=3.15,{hal_f},{lut_f},{grn_f}[vbase];"
        "[2:v]setpts=PTS-STARTPTS+0.4/TB[ov_call];"
        "[3:v]setpts=PTS-STARTPTS+2.2/TB[ov_rings];"
        "[vbase][ov_call]overlay=0:0:eof_action=pass[vm1];"
        "[vm1][ov_rings]overlay=0:0:eof_action=pass,format=yuv420p[vout];"
        "[0:a]atrim=start=1.0:end=4.5,asetpts=PTS-STARTPTS[a0];"
        "[1:a]atrim=start=2.5:end=6.3,asetpts=PTS-STARTPTS[a1];"
        "[a0][a1]acrossfade=d=0.35:c1=tri:c2=tri[abed];"
        "[4:a]adelay=3100|3100[awh];"
        "[abed][awh]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14.0:TP=-1.0:LRA=7,aresample=48000[aout]"
    )
    c_s, c_ram = _run_timed([
        FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(BENCH_DIR / "benchmark_e_documentary_16x9.mp4"),
        "-i", str(BENCH_DIR / "benchmark_a_luxury_16x9.mp4"),
        "-c:v", "libvpx-vp9", "-i", str(OUT_DIR / "overlay_editorial_callout_16x9_alpha.webm"),
        "-c:v", "libvpx-vp9", "-i", str(OUT_DIR / "overlay_spatial_rings_16x9_alpha.webm"),
        "-i", str(AUDIO_ASSETS / "whoosh_clean_045s.wav"),
        "-filter_complex", fc16,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", str(out_16x9),
    ])
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-xerror", "-i", str(out_16x9), "-f", "null", "-"], check=True)
    _sheet(out_16x9, [0.8, 2.2, 3.3, 5.4], OUT_DIR / "sheet_component_16x9.png", "COMPONENT TEST 16:9 - Edit + Halation + LUT + VP9 Alpha Callout & 3D Rings")
    report["artifacts"]["composite_16x9"] = {"file": str(out_16x9), "render_s": c_s, "peak_ram_mib": c_ram, **_probe(out_16x9)}

    # 4. Full Multi-Engine Composited Validation Video (9:16 Vertical) — [COMPONENT TEST]
    # Combines benchmark_d + ken-burns push + restaurant LUT + portrait editorial callout alpha + bilingual Hindi/Hinglish captions alpha + loudnorm
    out_9x16 = OUT_DIR / "component_validation_9x16_composite.mp4"
    print("[COMPONENT] Compositing 9:16 multi-engine master...", flush=True)
    lut_r = build_lut3d_filter("restaurant_appetizing_v1", intensity=0.60)
    fc9 = (
        f"[0:v]trim=start=0.5:end=6.5,setpts=PTS-STARTPTS,fps=30,settb=1/30,{lut_r}[vbase];"
        "[1:v]setpts=PTS-STARTPTS+0.3/TB[ov_top];"
        "[2:v]setpts=PTS-STARTPTS+1.6/TB[ov_cap];"
        "[vbase][ov_top]overlay=0:0:eof_action=pass[vm1];"
        "[vm1][ov_cap]overlay=0:0:eof_action=pass,format=yuv420p[vout];"
        "[0:a]atrim=start=0.5:end=6.5,asetpts=PTS-STARTPTS[abed];"
        "[3:a]adelay=1500|1500[asfx];"
        "[abed][asfx]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14.0:TP=-1.0:LRA=7,aresample=48000[aout]"
    )
    v_s, v_ram = _run_timed([
        FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(BENCH_DIR / "benchmark_d_restaurant_9x16.mp4"),
        "-c:v", "libvpx-vp9", "-i", str(OUT_DIR / "overlay_editorial_callout_9x16_alpha.webm"),
        "-c:v", "libvpx-vp9", "-i", str(OUT_DIR / "overlay_captions_hindi_hinglish_9x16_alpha.webm"),
        "-i", str(AUDIO_ASSETS / "callout_chime_065s.wav"),
        "-filter_complex", fc9,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", str(out_9x16),
    ])
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-xerror", "-i", str(out_9x16), "-f", "null", "-"], check=True)
    _sheet(out_9x16, [0.9, 2.3, 3.8, 5.2], OUT_DIR / "sheet_component_9x16.png", "COMPONENT TEST 9:16 - LUT + Portrait Callout Alpha + Hindi/Hinglish Captions Alpha")
    report["artifacts"]["composite_9x16"] = {"file": str(out_9x16), "render_s": v_s, "peak_ram_mib": v_ram, **_probe(out_9x16)}

    (OUT_DIR / "component_validation_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("ALL_COMPONENT_VALIDATIONS_COMPLETE:", json.dumps(list(report["artifacts"].keys())))


if __name__ == "__main__":
    main()
