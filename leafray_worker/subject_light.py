"""Opt-in local subject lighting on the approved public fixture, before typography."""
import asyncio
import hashlib
import io
from pathlib import Path
import re
import tempfile

from leafray_stack.autonomous.matting import MatteRejected, segment
from .decoder import run_codec, run_codec_multi
from .errors import WorkerError, WorkerFailure
from .local_files import locked_reader, fingerprint
from .media_store import _demux_input_flags

PUBLIC_SHA = "aea294413cccdb508cf14d1e93d0562819952ab5c5203303cc36c8f9076b5cb1"
WIDTH, HEIGHT, COUNT = 384, 216, 30


def direct_subject(plan, intel, prompt):
    """Use measured action to stage a single reveal. Keep the complete exercise."""
    from leafray_stack.autonomous.semantic_direction import Direction, Beat, apply_direction
    match = re.match(r"Subject reveal ([A-Z0-9]{2,10})\.", prompt)
    if not match:
        raise ValueError("Expected a short title")
    clip, = intel.clips
    direction = Direction(zone=clip.cleanest_overlay_zone or "bottom_left", color="#FFB054",
                          rhythm=[clip.duration_ms/1000],
                          beats=[Beat(ms=0, kind="title", copy=match[1])])
    return apply_direction(plan, intel, prompt + "\nTimed edit " + direction.model_dump_json(by_alias=True), None)


def choose_window(clip, frames):
    # Avoid cuts, the opening title, and the final hold. Prefer sustained action.
    cuts = [round(ms*.03) for ms in clip.cuts_ms]
    targets = [clip.peak_action_ms, *(s["ms"] for s in sorted(
        clip.samples, key=lambda s: s["motion"], reverse=True))]
    for ms in targets:
        start = round(ms*.03) - COUNT//2
        if (start >= 75 and start+COUNT < frames-21
                and all(not start-3 <= cut < start+COUNT+3 for cut in cuts)):
            return start
    raise MatteRejected("NO_WINDOW")


async def illuminate(ctx, stem, start, folder, width, height):
    """Decode the exact verified grade, infer on RGB, composite at stem resolution."""
    pixels = io.BytesIO()
    trim = f"trim=start_frame={start}:end_frame={start+COUNT},setpts=PTS-STARTPTS"
    with locked_reader(stem.rendered_path) as video:
        if not stem.render_digest or fingerprint(video) != stem.render_digest:
            raise WorkerError(WorkerFailure.DENIED)
        await run_codec("ffmpeg", ["-v","error","-threads","2", *_demux_input_flags("mov"),
            "-vf",f"{trim},scale={WIDTH}:{HEIGHT}", "-frames:v",str(COUNT),
            "-pix_fmt","rgb24","-f","rawvideo","pipe:1"], video, pixels,
            limit=WIDTH*HEIGHT*3*COUNT, cancel=ctx.cancel_event)
        if pixels.tell() != WIDTH*HEIGHT*3*COUNT:
            raise MatteRejected("INCOMPLETE")
        matte = await asyncio.to_thread(segment, pixels.getvalue(), WIDTH, HEIGHT)
        n = WIDTH*HEIGHT
        distinct = len({hashlib.sha256(matte.alpha[i:i+n]).digest() for i in range(0,len(matte.alpha),n)})
        if distinct < COUNT//2:
            raise MatteRejected("STATIC")
        # The outer part of the blurred silhouette supplies the amber glow.
        # No low-resolution source pixels replace the full-size plate.
        graph = (f"[0:v]{trim},format=yuv420p[base];"
                 "[1:v]split[core][soft];[soft]gblur=sigma=4[blur];"
                 "[blur][core]blend=all_expr='max(0,A-B)*1.6',"
                 "fade=in:s=0:n=7,fade=out:s=21:n=8,"
                 f"scale={width}:{height}[mask];"
                 f"color=c=0xffad4a:s={width}x{height}:r=30:d=1[gold];"
                 "[gold][mask]alphamerge[light];[base][light]overlay=shortest=1:format=yuv420[v]")
        output = io.BytesIO()
        with tempfile.TemporaryFile(dir=folder) as masks:
            masks.write(matte.alpha)
            masks.flush()
            await run_codec_multi("ffmpeg", ["-v","error","-filter_complex_threads","2",
                "-threads","2","-protocol_whitelist","fd","-f","mov","-enable_drefs","0",
                "-use_absolute_path","0","-fd","3","-i","fd:",
                "-protocol_whitelist","fd","-f","rawvideo","-pixel_format","gray",
                "-video_size",f"{WIDTH}x{HEIGHT}","-framerate","30","-fd","4","-i","fd:",
                "-filter_complex",graph,"-map","[v]","-an","-frames:v",str(COUNT),
                "-c:v","libx264","-threads","2","-preset","veryfast","-crf","14","-bf","0",
                "-colorspace","bt709","-movflags","+frag_keyframe+empty_moov+default_base_moof",
                "-f","mp4","pipe:1"], [video, masks], output, limit=16<<20,
                cancel=ctx.cancel_event, timeout=45)
    path = Path(folder)/"subject-light.mp4"
    with path.open("xb") as dest:
        dest.write(output.getbuffer())
    rec = await ctx.media_store.import_file(ctx.project_id, path, internal_stem=True,
        expected_sha256=hashlib.sha256(output.getbuffer()).hexdigest())
    if round(rec["duration_seconds"]*30) != COUNT:
        raise MatteRejected("DURATION")
    return rec, dict(matte.metrics, state="accepted", start_frame=start, distinct_masks=distinct,
                     mask_sha256=hashlib.sha256(matte.alpha).hexdigest(), plate_sha256=rec["sha256"])


def _render_behind_text_rgba(width: int, height: int, headline: str, accent_hex: str) -> bytes:
    """Render clean high-contrast wide typography plate (RGBA8888) headlessly via PY_ENV_PYTHON Pillow."""
    import json
    import subprocess
    from leafray_stack.engines.python import PY_ENV_PYTHON, SAFE_SUBPROCESS_KWARGS
    font_path = Path(__file__).resolve().parents[1] / "leafray_stack/engines/web/motion/editorial_callout/vendor/fonts/BarlowCondensed-ExtraBoldItalic.ttf"
    text = (headline or "POWER").strip().upper()[:18]
    code = (
        "import json, sys; from PIL import Image, ImageDraw, ImageFont; "
        "c = json.loads(sys.argv[1]); w, h = c['w'], c['h']; "
        "img = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(img); "
        "px = int(h * (0.28 if len(c['text']) <= 8 else 0.21)); "
        "font = ImageFont.truetype(c['font'], px) if c['font'] else ImageFont.load_default(); "
        "bbox = d.textbbox((0, 0), c['text'], font=font); "
        "tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]; "
        "x = (w - tw) // 2 - bbox[0]; y = int(h * 0.22) - bbox[1]; "
        "hx = c['hex'].lstrip('#'); col = tuple(int(hx[i:i+2], 16) for i in (0, 2, 4)) + (232,); "
        "d.text((x, y + 6), c['text'], font=font, fill=(8, 12, 18, 160)); "
        "d.text((x, y), c['text'], font=font, fill=col); "
        "sys.stdout.buffer.write(img.tobytes())"
    )
    cfg = json.dumps({"w": int(width), "h": int(height), "text": text,
                      "font": str(font_path) if font_path.is_file() else "", "hex": accent_hex})
    proc = subprocess.run([str(PY_ENV_PYTHON), "-E", "-s", "-B", "-c", code, cfg],
                          capture_output=True, timeout=20, check=True, **SAFE_SUBPROCESS_KWARGS)
    if len(proc.stdout) != width * height * 4:
        raise MatteRejected("TEXT_RENDER")
    return proc.stdout


async def apply_shot_subject_matte(
    ctx,
    stem,
    style: str,
    *,
    folder: Path,
    width: int,
    height: int,
    frame_count: int,
    accent_hex: str = "#FFB054",
    headline: str = "",
    out_name: str = "shot-matte.mp4",
) -> tuple[dict, dict]:
    """Apply AI-directed MediaPipe foreground/background compositing onto an entire shot stem."""
    if style not in ("subtle_rim_glow", "background_dim_focus", "subject_behind_text"):
        raise MatteRejected("UNSUPPORTED_STYLE")
    n = min(max(15, int(frame_count)), 210)
    pixels = io.BytesIO()
    with locked_reader(stem.rendered_path) as video:
        if stem.render_digest and fingerprint(video) != stem.render_digest:
            raise WorkerError(WorkerFailure.DENIED)
        await run_codec(
            "ffmpeg",
            [
                "-v", "error", "-threads", "2", *_demux_input_flags("mov"),
                "-vf", f"scale={WIDTH}:{HEIGHT}",
                "-frames:v", str(n),
                "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1",
            ],
            video,
            pixels,
            limit=WIDTH * HEIGHT * 3 * n,
            cancel=ctx.cancel_event,
        )
        raw_rgb = pixels.getvalue()
        frame_bytes = WIDTH * HEIGHT * 3
        actual_n = len(raw_rgb) // frame_bytes
        if actual_n < 12:
            raise MatteRejected("INCOMPLETE")
        raw_rgb = raw_rgb[:actual_n * frame_bytes]

        # Run MediaPipe segmentation in <=45 frame batches inside AppContainer
        alpha_chunks: list[bytes] = []
        chunk_metrics: list[dict] = []
        for offset in range(0, actual_n, 45):
            cnt = min(45, actual_n - offset)
            sl = raw_rgb[offset * frame_bytes:(offset + cnt) * frame_bytes]
            m = await asyncio.to_thread(segment, sl, WIDTH, HEIGHT)
            alpha_chunks.append(m.alpha)
            chunk_metrics.append(m.metrics)
        full_alpha = b"".join(alpha_chunks)
        plane = WIDTH * HEIGHT
        distinct = len({hashlib.sha256(full_alpha[i:i + plane]).digest() for i in range(0, len(full_alpha), plane)})
        if distinct < max(4, actual_n // 4):
            raise MatteRejected("STATIC")

        hex6 = accent_hex.lstrip("#") if len(accent_hex) == 7 and accent_hex.startswith("#") else "FFB054"
        fade_out_s = max(0, actual_n - 7)
        dur_s = actual_n / 30.0
        extra_inputs = []
        if style == "subtle_rim_glow":
            graph = (
                "[0:v]format=yuv420p[base];"
                f"[1:v]split[core][soft];[soft]gblur=sigma=3.5[blur];"
                f"[blur][core]blend=all_expr='max(0,A-B)*1.55',fade=in:s=0:n=6,fade=out:s={fade_out_s}:n=6,scale={width}:{height}[mask];"
                f"color=c=0x{hex6}:s={width}x{height}:r=30:d={dur_s:.3f}[gold];"
                "[gold][mask]alphamerge[light];[base][light]overlay=shortest=1:format=yuv420[v]"
            )
            cmd_extra = []
        elif style == "background_dim_focus":
            graph = (
                "[0:v]format=yuv420p[base];"
                f"[1:v]negate,gblur=sigma=2.2,fade=in:s=0:n=6,fade=out:s={fade_out_s}:n=6,scale={width}:{height}[bgmask];"
                f"color=c=0x05080d:s={width}x{height}:r=30:d={dur_s:.3f},format=rgba[dim];"
                "[dim][bgmask]alphamerge,colorchannelmixer=aa=0.22[bgover];"
                "[base][bgover]overlay=shortest=1:format=yuv420[v]"
            )
            cmd_extra = []
        else:
            txt_rgba = await asyncio.to_thread(_render_behind_text_rgba, width, height, headline or "POWER", f"#{hex6}")
            txt_tmp = tempfile.TemporaryFile(dir=folder)
            txt_tmp.write(txt_rgba)
            txt_tmp.flush()
            txt_tmp.seek(0)
            extra_inputs.append(txt_tmp)
            cmd_extra = [
                "-protocol_whitelist", "fd", "-f", "rawvideo", "-pixel_format", "rgba",
                "-video_size", f"{width}x{height}", "-framerate", "30", "-fd", "5", "-i", "fd:",
            ]
            graph = (
                f"[2:v]tpad=stop_mode=clone:stop={actual_n}[txt];"
                "[0:v]format=yuv420p,split[b0][b1];"
                f"[1:v]gblur=sigma=1.2,scale={width}:{height}[fgm];"
                "[b0]format=rgba[vrgba];[vrgba][fgm]alphamerge[fg];"
                "[b1][txt]overlay=0:0:shortest=1[mid];"
                "[mid][fg]overlay=shortest=1:format=yuv420[v]"
            )

        output = io.BytesIO()
        try:
            with tempfile.TemporaryFile(dir=folder) as masks:
                masks.write(full_alpha)
                masks.flush()
                masks.seek(0)
                await run_codec_multi(
                    "ffmpeg",
                    [
                        "-v", "error", "-filter_complex_threads", "2", "-threads", "2",
                        "-protocol_whitelist", "fd", "-f", "mov", "-enable_drefs", "0",
                        "-use_absolute_path", "0", "-fd", "3", "-i", "fd:",
                        "-protocol_whitelist", "fd", "-f", "rawvideo", "-pixel_format", "gray",
                        "-video_size", f"{WIDTH}x{HEIGHT}", "-framerate", "30", "-fd", "4", "-i", "fd:",
                        *cmd_extra,
                        "-filter_complex", graph, "-map", "[v]", "-an", "-frames:v", str(actual_n),
                        "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-crf", "16", "-bf", "0",
                        "-colorspace", "bt709", "-movflags", "+frag_keyframe+empty_moov+default_base_moof",
                        "-f", "mp4", "pipe:1",
                    ],
                    [video, masks, *extra_inputs],
                    output,
                    limit=24 << 20,
                    cancel=ctx.cancel_event,
                    timeout=60,
                )
        finally:
            for f in extra_inputs:
                f.close()

    path = Path(folder) / out_name
    if path.exists():
        path.unlink()
    with path.open("xb") as dest:
        dest.write(output.getbuffer())
    rec = await ctx.media_store.import_file(
        ctx.project_id,
        path,
        internal_stem=True,
        expected_sha256=hashlib.sha256(output.getbuffer()).hexdigest(),
    )
    return rec, {
        "state": "accepted",
        "style": style,
        "frames": actual_n,
        "distinct_masks": distinct,
        "chunks": len(chunk_metrics),
        "stem_sha256": rec["sha256"],
    }
