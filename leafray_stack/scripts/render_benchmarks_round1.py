"""Render, mux bespoke stereo scores, verify, and extract multi-frame contact sheets for Benchmarks A-E."""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

from PIL import Image, ImageDraw
import psutil

FFMPEG = r"C:\Users\Arshit Anand\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe"
FFPROBE = r"C:\Users\Arshit Anand\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffprobe.exe"
HYPERFRAMES = r"D:\LeafRayData\ag02\node_stack\node_modules\.bin\hyperframes.cmd"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

STACK_ROOT = Path(__file__).resolve().parent.parent
RENDERS_DIR = Path(r"D:\LeafRayData\ag02\renders\benchmarks")
SCORES_DIR = Path(r"D:\LeafRayData\ag02\renders\scores")


SPECS = [
    {
        "id": "benchmark_a_luxury",
        "comp": "benchmark_a_luxury",
        "score": "score_a_luxury.wav",
        "lufs": -16,
        "timestamps": [0.8, 2.7, 4.5, 6.8],
        "out": "benchmark_a_luxury_16x9.mp4",
        "title": "Benchmark A — NOCTURNE IV Luxury Parfum",
    },
    {
        "id": "benchmark_b_sports",
        "comp": "benchmark_b_sports",
        "score": "score_b_sports.wav",
        "lufs": -13,
        "timestamps": [0.95, 2.4, 5.1, 6.6],
        "out": "benchmark_b_sports_9x16.mp4",
        "title": "Benchmark B — APEX STRIDE 01 Sports",
    },
    {
        "id": "benchmark_c_kinetic_type",
        "comp": "benchmark_c_kinetic_type",
        "score": "score_c_kinetic_type.wav",
        "lufs": -14,
        "timestamps": [0.9, 3.1, 5.4, 7.3],
        "out": "benchmark_c_kinetic_type_16x9.mp4",
        "title": "Benchmark C — Form Follows Rhythm",
    },
    {
        "id": "benchmark_d_restaurant",
        "comp": "benchmark_d_restaurant",
        "score": "score_d_restaurant.wav",
        "lufs": -14,
        "timestamps": [1.2, 3.6, 5.8, 7.2],
        "out": "benchmark_d_restaurant_9x16.mp4",
        "title": "Benchmark D — KAVIR ROASTERY Culinary",
    },
    {
        "id": "benchmark_e_documentary",
        "comp": "benchmark_e_documentary",
        "score": "score_e_documentary.wav",
        "lufs": -16,
        "timestamps": [1.4, 4.2, 6.4, 7.8],
        "out": "benchmark_e_documentary_16x9.mp4",
        "title": "Benchmark E — ABOVE THE MONSOON Atlas",
    },
]


def _run_checked(cmd: list[str], env: dict[str, str] | None = None) -> tuple[float, float]:
    t0 = time.perf_counter()
    log = RENDERS_DIR / "_tmp_cmd.log"
    with log.open("w", encoding="utf-8", errors="replace") as lf:
        p = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, env=env)
        psp = psutil.Process(p.pid)
        peak = 0
        while p.poll() is None:
            try:
                m = psp.memory_info().rss
                for ch in psp.children(recursive=True):
                    m += ch.memory_info().rss
                peak = max(peak, m)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            time.sleep(0.1)
    if p.returncode != 0:
        tail = log.read_text(encoding="utf-8", errors="replace")[-2200:]
        raise RuntimeError(f"Failed ({p.returncode}): {' '.join(cmd)}\n{tail}")
    return round(time.perf_counter() - t0, 2), round(peak / (1024 * 1024), 1)


def _probe(path: Path) -> dict:
    raw = subprocess.check_output(
        [FFPROBE, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        text=True,
    )
    d = json.loads(raw)
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), {})
    return {
        "duration_s": round(float(d.get("format", {}).get("duration", 0.0)), 3),
        "size_bytes": path.stat().st_size,
        "width": v.get("width"),
        "height": v.get("height"),
        "codec": v.get("codec_name"),
        "audio_rate": a.get("sample_rate"),
    }


def _make_contact_sheet(video: Path, timestamps: list[float], out_png: Path, title: str) -> None:
    thumbs = []
    for idx, ts in enumerate(timestamps):
        tp = RENDERS_DIR / f"_tmp_snap_{idx}.png"
        subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-ss", str(ts), "-i", str(video), "-frames:v", "1", str(tp)], check=True)
        im = Image.open(tp).convert("RGB")
        # Scale cleanly keeping aspect to width 480
        w = 480
        h = int(round(im.height * (480 / im.width)))
        im = im.resize((w, h), Image.Resampling.LANCZOS)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, w, 28], fill=(10, 12, 16))
        dr.text((12, 7), f"t = {ts:.2f}s", fill=(235, 225, 205))
        thumbs.append(im)

    tw, th = thumbs[0].size
    sheet = Image.new("RGB", (tw * 2, th * 2 + 42), (14, 16, 20))
    dr = ImageDraw.Draw(sheet)
    dr.text((16, 12), title, fill=(245, 240, 230))
    for i, im in enumerate(thumbs):
        x = (i % 2) * tw
        y = 42 + (i // 2) * th
        sheet.paste(im, (x, y))
    sheet.save(out_png)


def main() -> None:
    RENDERS_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PUPPETEER_EXECUTABLE_PATH"] = CHROME

    manifest = []
    only = os.environ.get("BENCHMARK_ONLY", "").strip()
    for sp in SPECS:
        if only and sp["id"] != only:
            continue
        comp_dir = STACK_ROOT / "compositions" / sp["comp"]
        raw_mp4 = RENDERS_DIR / f"_raw_{sp['comp']}.mp4"
        final_mp4 = RENDERS_DIR / sp["out"]
        score_wav = SCORES_DIR / sp["score"]

        print(f"[AG-02] Rendering {sp['id']}...", flush=True)
        hf_s, hf_ram = _run_checked([HYPERFRAMES, "render", str(comp_dir), "-w", "2", "-q", "looks", "-o", str(raw_mp4)], env=env)

        print(f"[AG-02] Muxing bespoke audio for {sp['id']}...", flush=True)
        mux_s, mux_ram = _run_checked([
            FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(raw_mp4), "-i", str(score_wav),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy",
            "-af", f"loudnorm=I={sp['lufs']}:TP=-1.0:LRA=9",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-shortest", "-movflags", "+faststart",
            str(final_mp4),
        ])

        # Strict decode verify
        subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-xerror", "-i", str(final_mp4), "-f", "null", "-"], check=True)

        sheet_png = RENDERS_DIR / f"sheet_{sp['comp']}.png"
        _make_contact_sheet(final_mp4, sp["timestamps"], sheet_png, sp["title"])
        # Also save hero midpoint PNG
        hero_png = RENDERS_DIR / f"hero_{sp['comp']}.png"
        subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-ss", str(sp["timestamps"][2]), "-i", str(final_mp4), "-frames:v", "1", str(hero_png)], check=True)

        rec = {
            "id": sp["id"],
            "file": str(final_mp4),
            "sheet": str(sheet_png),
            "hero_snap": str(hero_png),
            "hf_render_s": hf_s,
            "hf_peak_ram_mib": hf_ram,
            "mux_s": mux_s,
            **_probe(final_mp4),
            "strict_decode_passed": True,
        }
        manifest.append(rec)
        print(f"[AG-02] DONE {sp['id']}: {rec['duration_s']}s {rec['width']}x{rec['height']} ({hf_s}s render, {hf_ram} MiB)", flush=True)

    out_json = RENDERS_DIR / ("benchmarks_single.json" if only else "benchmarks_summary.json")
    out_json.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"ALL_BENCHMARKS_RENDERED count={len(manifest)}", flush=True)


if __name__ == "__main__":
    main()
