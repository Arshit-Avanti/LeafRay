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
