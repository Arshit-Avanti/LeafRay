"""Lower typed composition operations to bounded, internally generated filters."""

import json
from math import ceil, hypot
from pathlib import Path
import subprocess

from .compiler import CompiledRenderPlan, RenderInput, _vp9_clip_with_possible_alpha
from .composition import CompositionSpec, SAMPLE_RATE, VisualClip
from .errors import WorkerError, WorkerFailure

MAX_INPUTS = 16
MAX_GRAPH_CHARS = 23_000
MEMORY_BUDGET = 1536 * 1024 ** 2
MAX_ACTIVE_LAYERS = 8


def number(value: float) -> str:
    return format(value, ".12g")


def curve(keys, prop: str, default: float, clock: str) -> str:
    """Evaluate outgoing easing on each segment with endpoint holds."""
    if not keys:
        return number(default)
    expression = number(getattr(keys[-1], prop))
    for left, right in reversed(list(zip(keys, keys[1:]))):
        start = getattr(left, prop)
        span = right.frame - left.frame
        if left.interpolation == "hold" or start == getattr(right, prop):
            segment = number(start)
        else:
            u = f"(({clock}-{left.frame})/{span})"
            eased = {
                "linear": u,
                "ease_in": f"pow({u},2)",
                "ease_out": f"(1-pow(1-{u},2))",
                "ease_in_out": f"({u}*{u}*(3-2*{u}))",
            }[left.interpolation]
            segment = f"({number(start)}+({number(getattr(right, prop)-start)})*{eased})"
        expression = f"if(lt({clock},{right.frame}),{segment},{expression})"
    if len(keys) > 1:
        expression = f"if(lt({clock},{keys[0].frame}),{number(getattr(keys[0],prop))},{expression})"
    return expression


def _even(value: float) -> int:
    return max(2, 2 * round(value / 2))


def _visual_filters(clip: VisualClip, record: dict | None, rate: str, timebase: str, width: int, height: int,
                    source: str, index: int):
    t, a = clip.transform, clip.animation
    chain = []
    w, h = _even(width * t.box_width), _even(height * t.box_height)
    if clip.graphic is not None:
        source = f"color=c=0x{clip.graphic.fill}:s={w}x{h}:r={rate},"
        source_frame = 0
    elif record["asset_kind"] == "image":
        chain.extend(["loop=loop=-1:size=1:start=0", f"settb={timebase}", "setpts=N"])
        source_frame = 0
    else:
        chain.extend(["setpts=PTS-STARTPTS", f"fps=fps={rate}:round=near"])
        source_frame = clip.source_frame
    chain.extend([
        f"trim=start_frame={source_frame}:end_frame={source_frame + clip.frame_count}",
        f"settb={timebase}", "setpts=N", "format=yuva444p",
    ])
    if t.crop is not None:
        c = t.crop
        chain.append(
            f"crop=w=max(1\\,floor(iw*{number(c.width)})):h=max(1\\,floor(ih*{number(c.height)}))"
            f":x=floor(iw*{number(c.x)}):y=floor(ih*{number(c.y)}):exact=1"
        )
    if clip.graphic is not None:
        if clip.graphic.shape == "ellipse":
            # Supersampling is deliberately omitted. Use fractional edge alpha on the pixel grid.
            chain.append("geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':"
                         "a='255*clip((1-sqrt(pow((2*X+1)/W-1,2)+pow((2*Y+1)/H-1,2)))*min(W,H)/2,0,1)'")
        elif clip.graphic.shape == "vignette":
            chain.append("geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':"
                         "a='255*clip(pow(sqrt(pow((2*X+1)/W-1,2)+pow((2*Y+1)/H-1,2))/1.25,2.2),0,1)'")
        elif clip.graphic.shape == "letterbox":
            chain.append("geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':"
                         "a='255*if(lt(Y,H*0.11)+gt(Y,H*0.89),1,0)'")
    elif t.fit == "fit":
        chain.extend([
            f"scale=w={w}:h={h}:force_original_aspect_ratio=decrease:reset_sar=1",
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black@0",
        ])
    elif t.fit == "fill":
        chain.extend([
            f"scale=w={w}:h={h}:force_original_aspect_ratio=increase:reset_sar=1",
            f"crop={w}:{h}",
        ])
    else:
        chain.extend([f"scale={w}:{h}", "setsar=1"])
    if clip.graphic is None:
        if t.brightness != 0.0 or t.contrast != 1.0 or t.saturation != 1.0:
            chain.append(
                f"eq=brightness={number(t.brightness)}:contrast={number(t.contrast)}:saturation={number(t.saturation)}"
            )
        if t.sharpen > 0.0:
            chain.append(f"unsharp=5:5:{number(t.sharpen)}:5:5:0.0")

    scale = curve(a.scale, "value", t.scale, f"(n+({clip.animation_offset}))")
    if scale != "1":
        chain.append(f"scale=w='max(2,2*round({w}*{scale}/2))':h='max(2,2*round({h}*{scale}/2))':eval=frame")
    rotation = curve(a.rotation, "value", t.rotation, f"(n+({clip.animation_offset}))")
    max_scale = max((key.value for key in a.scale), default=t.scale)
    stage_w, stage_h = _even(w * max_scale), _even(h * max_scale)
    filters = []
    if len(a.scale) > 1:
        # Animated scale produces variable-sized frames. Center those frames
        # on a fixed transparent surface before rotation or opacity filters.
        filters.extend([
            f"{source}{','.join(chain)}[scaled{index}]",
            f"color=c=black@0:s={stage_w}x{stage_h}:r={rate},format=yuva444p,"
            f"trim=end_frame={clip.frame_count}[plate{index}]",
        ])
        source = f"[plate{index}][scaled{index}]"
        chain = ["overlay=x=(main_w-overlay_w)/2:y=(main_h-overlay_h)/2:format=yuv444:"
                 "alpha=straight:shortest=1:eof_action=endall", "format=yuva444p"]
    rotating = rotation != "0"
    if rotating:
        stage_w = stage_h = 2 * ceil(hypot(stage_w, stage_h) / 2) + 2
        chain.append(f"rotate=a='({rotation})*PI/180':ow={stage_w}:oh={stage_h}:c=black@0")
    opacity = curve(a.opacity, "value", t.opacity, f"(N+({clip.animation_offset}))")
    if len(a.opacity) > 1:
        chain.append(f"geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':a='alpha(X,Y)*({opacity})'")
    elif opacity != "1":
        chain.append(f"lut=a='val*({opacity})'")

    # Overlay's n is one-based and belongs to the master canvas.
    clock = f"(n-1-{clip.start_frame}+({clip.animation_offset}))"
    x, y = curve(a.position, "x", t.x, clock), curve(a.position, "y", t.y, clock)
    sx, sy = number(t.anchor_x - 0.5), number(t.anchor_y - 0.5)
    if sx != "0" or sy != "0":
        ss = curve(a.scale, "value", t.scale, clock)
        dx = f"(2*round({w}*({ss})/2)*({sx}))"
        dy = f"(2*round({h}*({ss})/2)*({sy}))"
        if rotating:
            angle = f"({curve(a.rotation, 'value', t.rotation, clock)})*PI/180"
            dx, dy = f"({dx}*cos({angle})-{dy}*sin({angle}))", f"({dx}*sin({angle})+{dy}*cos({angle}))"
    else:
        dx = dy = "0"

    chain.extend([f"settb={timebase}", f"setpts=N+{clip.start_frame}"])
    overlay = (
        f"overlay=x='round(({x})*{width}-overlay_w/2-({dx}))':"
        f"y='round(({y})*{height}-overlay_h/2-({dy}))':"
        f"enable='gte(n,{clip.start_frame})*lt(n,{clip.start_frame + clip.frame_count})':"
        "format=yuv444:alpha=straight:eof_action=pass:repeatlast=0"
    )
    filters.append(f"{source}{','.join(chain)}[clip{index}]")
    return filters, overlay, stage_w * stage_h


def compile_composition(spec: CompositionSpec, records: dict, *, mode: str, encoder: str) -> CompiledRenderPlan:
    out = spec.output
    frames = spec.frame_count
    if frames <= 0:
        raise WorkerError(WorkerFailure.INVALID_INPUT)
    width, height = out.width, out.height
    if mode == "preview":
        scale = min(1, 960 / max(width, height), 540 / min(width, height))
        width, height = _even(width * scale), _even(height * scale)
    fr = out.frame_rate
    rate = f"{fr.numerator}/{fr.denominator}"
    timebase = f"{fr.denominator}/{fr.numerator}"
    duration = number(float(frames / fr.value))
    inputs: dict[str, RenderInput] = {}
    vp9_visual_inputs: set[str] = set()

    def input_label(asset_id, stream):
        if asset_id not in inputs:
            if asset_id not in records:
                raise WorkerError(WorkerFailure.NOT_FOUND)
            row = records[asset_id]
            inputs[asset_id] = RenderInput(
                3 + len(inputs), asset_id, Path(row["import_path"]), row["container_format"], False,
            )
        return f"[{inputs[asset_id].fd_index - 3}:{stream}:0]"

    filters = [
        f"color=c=0x{out.background}:s={width}x{height}:r={rate},"
        f"format=yuv444p,trim=end_frame={frames},settb={timebase},setpts=N[v0]",
        f"anullsrc=r={SAMPLE_RATE}:cl=stereo,atrim=end_sample={spec.sample_count}[a0]",
    ]
    video_index = 0
    active = []
    for layer in spec.video_tracks:
        if not layer.visible:
            continue
        for clip in layer.clips:
            source = ""
            record = None
            if clip.asset_id is not None:
                source = input_label(clip.asset_id, "v")
                record = records[clip.asset_id]
                if _vp9_clip_with_possible_alpha(record):
                    vp9_visual_inputs.add(clip.asset_id)
            clip_filters, overlay, pixels = _visual_filters(
                clip, record, rate, timebase, width, height, source, video_index,
            )
            filters.extend(clip_filters)
            filters.append(f"[v{video_index}][clip{video_index}]{overlay}[v{video_index+1}]")
            active.extend([(clip.start_frame, 1, pixels), (clip.start_frame + clip.frame_count, -1, -pixels)])
            video_index += 1
    filters.append(f"[v{video_index}]format=yuv420p[vout]")

    audio_index = 0
    audio_delay_bytes = 0
    for track in spec.audio_tracks:
        if track.muted:
            continue
        for clip in track.clips:
            if clip.muted or clip.volume == 0:
                continue
            source = input_label(clip.asset_id, "a")
            audio_delay_bytes += clip.start_sample * 8  # Two float32 channels.
            audio_index += 1
            filters.append(
                f"{source}aresample={SAMPLE_RATE},aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"atrim=start_sample={clip.source_sample}:end_sample={clip.source_sample + clip.sample_count},"
                f"asetpts=N/SR/TB,volume={number(clip.volume)},adelay={clip.start_sample}S:all=1[a{audio_index}]"
            )
    if audio_index:
        audio = "".join(f"[a{i}]" for i in range(audio_index + 1))
        filters.append(
            f"{audio}amix=inputs={audio_index + 1}:duration=first:normalize=0,"
            "alimiter=limit=0.95:level=0:latency=1[aout]"
        )
    else:
        filters.append("[a0]anull[aout]")

    graph = ";".join(filters)
    # Conservative filter surface estimate plus codec/graph overhead. The OS
    # Job Object remains the hard ceiling.
    count = pixels = 0
    peak_pixels = 0
    for _, delta, area in sorted(active):
        count += delta
        pixels += area
        if count > MAX_ACTIVE_LAYERS:
            raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
        peak_pixels = max(peak_pixels, pixels)
    # Framesync may prefetch the first frame of delayed layers. Account for
    # each layer's largest surface as well as simultaneous active surfaces.
    decode_bytes = 0
    for asset_id in inputs:
        record = records[asset_id]
        streams = record.get("streams")
        if streams is None:
            streams = json.loads(record.get("streams_json") or "[]")
        decode_bytes += 18 * max(
            (int(s.get("width", 0)) * int(s.get("height", 0)) for s in streams if s.get("codec_type") == "video"),
            default=0,
        )
    estimate = (192 * 1024 ** 2 + 32 * 1024 ** 2 * len(inputs) + decode_bytes + audio_delay_bytes
                + 16 * sum(area for _, _, area in active if area > 0)
                + 24 * (peak_pixels + width * height))
    if len(inputs) > MAX_INPUTS or len(graph) > MAX_GRAPH_CHARS or estimate > MEMORY_BUDGET:
        raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)

    args = ["-hide_banner", "-nostdin", "-loglevel", "error", "-xerror", "-progress", "pipe:2"]
    for ri in inputs.values():
        args.extend(["-threads", "2", "-protocol_whitelist", "fd", "-f", ri.demuxer])
        if ri.demuxer == "mov":
            args.extend(["-enable_drefs", "0", "-use_absolute_path", "0"])
        if ri.asset_id in vp9_visual_inputs:
            args.extend(["-c:v", "libvpx-vp9"])
        args.extend(["-fd", str(ri.fd_index), "-i", "fd:"])
    args.extend([
        "-filter_complex_threads", "1", "-filter_complex", graph, "-map", "[vout]", "-map", "[aout]",
        "-map_metadata", "-1", "-map_chapters", "-1", "-c:v", encoder, "-threads:v", "2",
        "-pix_fmt", "nv12" if encoder == "h264_qsv" else "yuv420p",
        "-preset", "veryfast", "-b:v", "1500k" if mode == "preview" else "5M",
        "-g", str(round(2 * fr.value)), "-c:a", "aac", "-b:a", "128k",
        "-t", duration, "-movflags", "+frag_keyframe+delay_moov+default_base_moof", "-f", "mp4", "pipe:1",
    ])
    if len(subprocess.list2cmdline(args).encode("utf-16-le")) // 2 > 29_000:
        raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
    return CompiledRenderPlan(
        mode, encoder, width, height, float(fr.value), spec.total_duration_ms(), list(inputs.values()), args, estimate,
    )
