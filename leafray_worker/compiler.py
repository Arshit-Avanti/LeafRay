"""Secure timeline-to-FFmpeg render plan compiler for AppContainer multi-fd execution."""

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Any, Literal

from .effects import AUDIO_FINISH, EXPOSURE_FILTERS
from .errors import WorkerError, WorkerFailure
from .composition import CompositionSpec
from .timeline import ASPECT_PRESETS, ClipTransform, TimelineSpec, VideoClip

PREVIEW_BITRATE = "1500k"
PREVIEW_AUDIO_BITRATE = "96k"


@dataclass(frozen=True)
class RenderInput:
    fd_index: int
    asset_id: str
    path: Path
    demuxer: str
    is_proxy: bool


@dataclass(frozen=True)
class CompiledRenderPlan:
    mode: Literal["preview", "final"]
    encoder: str
    width: int
    height: int
    fps: float
    total_duration_ms: int
    inputs: list[RenderInput]
    ffmpeg_args: list[str]
    estimated_memory_bytes: int | None = None
    expected_frames: int | None = None


def _resolve_target_geometry(spec: TimelineSpec, mode: Literal["preview", "final"]) -> tuple[int, int, int, str, str]:
    out = spec.output
    fps = min(out.fps, 30) if mode == "preview" else out.fps
    if mode == "preview":
        if out.aspect_ratio in ASPECT_PRESETS:
            w, h = ASPECT_PRESETS[out.aspect_ratio]["preview"]
        else:
            scale = min(1.0, 540.0 / out.height)
            w = max(64, int(round(out.width * scale)) // 2 * 2)
            h = max(64, int(round(out.height * scale)) // 2 * 2)
        return w, h, fps, PREVIEW_BITRATE, PREVIEW_AUDIO_BITRATE
    return out.width, out.height, fps, out.video_bitrate, out.audio_bitrate


def _vp9_clip_with_possible_alpha(asset: dict[str, Any]) -> bool:
    return asset.get("container_format") == "matroska" and any(
        stream.get("codec_type") == "video" and stream.get("codec_name") == "vp9"
        for stream in asset.get("streams", [])
    )


def _build_video_clip_chain(
    in_label: str,
    out_label: str,
    clip: VideoClip,
    asset_info: dict[str, Any],
    *,
    target_w: int,
    target_h: int,
    target_fps: int,
    allow_alpha: bool,
    planned_frames: int | None = None,
) -> str:
    dur_s = clip.duration_ms / 1000.0
    parts: list[str] = []
    if asset_info["asset_kind"] == "image":
        parts.append(f"loop=loop=-1:size=1:start=0,trim=duration={dur_s:.6f}")
    else:
        in_s = clip.in_ms / 1000.0
        out_s = clip.out_ms / 1000.0
        parts.append(f"trim=start={in_s:.6f}:end={out_s:.6f},setpts=PTS-STARTPTS")

    # Normalize VFR and timebase deterministically.
    parts.append(f"fps={target_fps},settb=1/{target_fps}")

    t: ClipTransform = clip.transform
    if t.crop is not None:
        parts.append(f"crop={t.crop.width}:{t.crop.height}:{t.crop.x}:{t.crop.y}")

    alpha_source = allow_alpha and _vp9_clip_with_possible_alpha(asset_info)
    if alpha_source:
        parts.append("format=yuva420p")
    box_w = t.width or target_w
    box_h = t.height or target_h
    if t.scale_mode == "fit":
        matte = "black@0" if alpha_source else "black"
        parts.append(f"scale={box_w}:{box_h}:force_original_aspect_ratio=decrease")
        parts.append(f"pad={box_w}:{box_h}:(ow-iw)/2:(oh-ih)/2:color={matte}")
    elif t.scale_mode == "fill":
        parts.append(f"scale={box_w}:{box_h}:force_original_aspect_ratio=increase")
        parts.append(f"crop={box_w}:{box_h}")
    else:
        parts.append(f"scale={box_w}:{box_h}")

    exposure = EXPOSURE_FILTERS.get(clip.exposure_correction)
    if exposure is not None:
        parts.append(exposure)
    if planned_frames is not None:
        # A VFR trim can yield an endpoint shortfall after CFR conversion.
        # Allow at most two repeated frames and let export validation reject larger deficits.
        parts.extend(["tpad=stop_mode=clone:stop=2", f"trim=end_frame={planned_frames}", "setpts=N"])
    parts.append("setsar=1")
    if allow_alpha and t.opacity < 1.0:
        parts.append(f"format=yuva420p,colorchannelmixer=aa={t.opacity:.3f}")
    else:
        parts.append("format=yuva420p" if allow_alpha else "format=yuv420p")
    return f"[{in_label}]" + ",".join(parts) + f"[{out_label}]"


def compile_render_plan(
    spec: TimelineSpec | CompositionSpec,
    asset_records: dict[str, dict[str, Any]],
    *,
    mode: Literal["preview", "final"],
    encoder: str,
    master_gain_db: float = 0.0,
    lut_path: Path | None = None,
    exact_frame_grid: bool = False,
) -> CompiledRenderPlan:
    """Compile a validated TimelineSpec into an explicit multi-fd FFmpeg argument array."""
    if encoder not in ("h264_qsv", "libx264") or not math.isfinite(master_gain_db) or not -10 <= master_gain_db <= 8:
        raise WorkerError(WorkerFailure.INVALID_INPUT)
    if isinstance(spec, CompositionSpec):
        from .composition_render import compile_composition

        return compile_composition(
            spec,
            asset_records,
            mode=mode,
            encoder=encoder,
            master_gain_db=master_gain_db,
            lut_path=lut_path,
        )
    total_ms = spec.total_duration_ms()
    if total_ms <= 0:
        raise WorkerError(WorkerFailure.INVALID_INPUT)

    target_w, target_h, target_fps, v_bitrate, a_bitrate = _resolve_target_geometry(spec, mode)
    def frame_at(ms: int) -> int:
        return (ms * target_fps + 500) // 1000

    expected_frames = frame_at(total_ms) if exact_frame_grid else None
    if exact_frame_grid and not expected_frames:
        raise WorkerError(WorkerFailure.INVALID_INPUT)
    total_s = expected_frames / target_fps if expected_frames else total_ms / 1000.0

    # Assign unique deterministic fd:3, fd:4, ... per distinct input file (proxy for preview when present).
    input_map: dict[str, RenderInput] = {}
    inputs: list[RenderInput] = []
    vp9_overlay_ids = {
        c.asset_id for track in spec.video_tracks if track.layer > 0 for c in track.clips
        if _vp9_clip_with_possible_alpha(asset_records.get(c.asset_id, {}))
    }

    def ensure_input(asset_id: str) -> RenderInput:
        if asset_id in input_map:
            return input_map[asset_id]
        rec = asset_records.get(asset_id)
        if rec is None:
            raise WorkerError(WorkerFailure.NOT_FOUND)
        use_proxy = (
            mode == "preview" and rec.get("proxy_path") is not None and asset_id not in vp9_overlay_ids
        )
        path = Path(rec["proxy_path"]) if use_proxy else Path(rec["import_path"])
        demuxer = "mov" if use_proxy else rec["container_format"]
        fd_idx = 3 + len(inputs)
        ri = RenderInput(fd_index=fd_idx, asset_id=asset_id, path=path, demuxer=demuxer, is_proxy=use_proxy)
        input_map[asset_id] = ri
        inputs.append(ri)
        return ri

    for vt in spec.video_tracks:
        for vc in vt.clips:
            ensure_input(vc.asset_id)
    for at in spec.audio_tracks:
        for ac in at.clips:
            ensure_input(ac.asset_id)

    if not inputs or bool(spec.output.color_look) != bool(lut_path):
        raise WorkerError(WorkerFailure.INVALID_INPUT)
    lut_index = len(inputs)
    if lut_path is not None:
        inputs.append(RenderInput(3 + lut_index, "leafray-hald-clut", lut_path, "ppm_pipe", False))

    ffmpeg_idx = {ri.asset_id: idx for idx, ri in enumerate(inputs)}
    filters: list[str] = []

    # --- 1. Base video track (layer 0) ---
    base_track = sorted(spec.video_tracks, key=lambda t: t.layer)[0]
    base_clips = sorted(base_track.clips, key=lambda c: (c.start_ms, c.clip_id)) if base_track.layer == 0 else []

    if not base_clips:
        filters.append(f"color=c=black:s={target_w}x{target_h}:r={target_fps}:d={total_s:.6f},setsar=1,format=yuv420p[vbase]")
    else:
        seg_labels: list[str] = []
        cursor_ms = 0
        gap_count = 0

        def add_gap(start_ms: int, end_ms: int) -> str:
            nonlocal gap_count
            duration = ((frame_at(end_ms) - frame_at(start_ms)) / target_fps
                        if exact_frame_grid else (end_ms - start_ms) / 1000.0)
            lbl = f"vgap_{gap_count}"
            gap_count += 1
            filters.append(
                f"color=c=black:s={target_w}x{target_h}:r={target_fps}:d={duration:.6f},setsar=1,format=yuv420p,settb=1/{target_fps}[{lbl}]"
            )
            return lbl

        running_label: str | None = None
        for idx, clip in enumerate(base_clips):
            clip_lbl = f"vc_base_{idx}"
            in_stream = f"{ffmpeg_idx[clip.asset_id]}:v:0"
            end_ms = clip.start_ms + clip.duration_ms
            planned = frame_at(end_ms) - frame_at(clip.start_ms) if exact_frame_grid else None
            if planned == 0:
                raise WorkerError(WorkerFailure.INVALID_INPUT)
            filters.append(
                _build_video_clip_chain(
                    in_stream, clip_lbl, clip, asset_records[clip.asset_id],
                    target_w=target_w, target_h=target_h, target_fps=target_fps, allow_alpha=False,
                    planned_frames=planned,
                )
            )
            if running_label is None:
                if (frame_at(clip.start_ms) if exact_frame_grid else clip.start_ms) > 0:
                    g_lbl = add_gap(0, clip.start_ms)
                    joined = f"vjoin_start"
                    filters.append(f"[{g_lbl}][{clip_lbl}]concat=n=2:v=1:a=0,settb=1/{target_fps}[{joined}]")
                    running_label = joined
                else:
                    running_label = clip_lbl
                cursor_ms = clip.start_ms + clip.duration_ms
            else:
                if clip.transition_in.kind != "hard_cut":
                    offset_s = clip.start_ms / 1000.0
                    dur_s = clip.transition_in.duration_ms / 1000.0
                    if exact_frame_grid:
                        offset_s = frame_at(clip.start_ms) / target_fps
                        dur_s = (frame_at(cursor_ms) - frame_at(clip.start_ms)) / target_fps
                        if not dur_s:
                            raise WorkerError(WorkerFailure.INVALID_INPUT)
                        # Project concat timestamps back onto the common framesync clock.
                        aligned = f"aligned_{idx}"
                        filters.append(f"[{running_label}]setpts=N[{aligned}]")
                        running_label = aligned
                    out_lbl = f"vxf_{idx}"
                    filters.append(
                        f"[{running_label}][{clip_lbl}]xfade=transition={clip.transition_in.kind}:duration={dur_s:.6f}:offset={offset_s:.6f},settb=1/{target_fps}[{out_lbl}]"
                    )
                    running_label = out_lbl
                elif ((frame_at(clip.start_ms) > frame_at(cursor_ms)) if exact_frame_grid else clip.start_ms > cursor_ms):
                    g_lbl = add_gap(cursor_ms, clip.start_ms)
                    out_lbl = f"vcat_{idx}"
                    filters.append(f"[{running_label}][{g_lbl}][{clip_lbl}]concat=n=3:v=1:a=0,settb=1/{target_fps}[{out_lbl}]")
                    running_label = out_lbl
                else:
                    out_lbl = f"vcat_{idx}"
                    filters.append(f"[{running_label}][{clip_lbl}]concat=n=2:v=1:a=0,settb=1/{target_fps}[{out_lbl}]")
                    running_label = out_lbl
                cursor_ms = clip.start_ms + clip.duration_ms

        if ((frame_at(cursor_ms) < frame_at(total_ms)) if exact_frame_grid else cursor_ms < total_ms):
            g_lbl = add_gap(cursor_ms, total_ms)
            filters.append(f"[{running_label}][{g_lbl}]concat=n=2:v=1:a=0,settb=1/{target_fps}[vbase]")
        else:
            filters.append(f"[{running_label}]null[vbase]")

    # --- 2. Overlay video tracks (layer > 0) ---
    current_v = "vbase"
    overlay_idx = 0
    for vt in sorted(spec.video_tracks, key=lambda t: t.layer):
        if vt is base_track:
            continue
        for clip in sorted(vt.clips, key=lambda c: (c.start_ms, c.clip_id)):
            ov_lbl = f"vov_src_{overlay_idx}"
            shifted_lbl = f"vov_pts_{overlay_idx}"
            next_v = f"vcomp_{overlay_idx}"
            overlay_idx += 1
            in_stream = f"{ffmpeg_idx[clip.asset_id]}:v:0"
            filters.append(
                _build_video_clip_chain(
                    in_stream, ov_lbl, clip, asset_records[clip.asset_id],
                    target_w=target_w, target_h=target_h, target_fps=target_fps, allow_alpha=True,
                )
            )
            start_s = clip.start_ms / 1000.0
            end_s = (clip.start_ms + clip.duration_ms) / 1000.0
            filters.append(f"[{ov_lbl}]setpts=PTS-STARTPTS+{start_s:.6f}/TB[{shifted_lbl}]")
            filters.append(
                f"[{current_v}][{shifted_lbl}]overlay=x={clip.transform.x}:y={clip.transform.y}:enable='between(t,{start_s:.6f},{end_s:.6f})':eof_action=pass:shortest=0[{next_v}]"
            )
            current_v = next_v

    if lut_path is not None:
        filters.extend([
            f"[{current_v}]scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb48le[grade_rgb]",
            f"[grade_rgb][{lut_index}:v:0]haldclut=clut=first:interp=tetrahedral[graded_rgb]",
            "[graded_rgb]scale=out_color_matrix=bt709:in_range=pc:out_range=tv,format=yuv420p[graded_sdr]",
        ])
        current_v = "graded_sdr"
    if spec.intro_accent is not None:
        accent_w, accent_h = (target_w // 8) // 2 * 2, max(4, target_h // 96 // 2 * 2)
        margin = target_w // 14
        filters.extend([
            f"color=c=0x{spec.intro_accent}:s={accent_w}x{accent_h}:r={target_fps}:d=1.2[intro_accent]",
            f"[{current_v}][intro_accent]overlay="
            f"x='-overlay_w+({margin}+overlay_w)*(1-pow(max(0,1-t/0.34),3))':"
            "y=main_h*0.87:enable='lt(t,1.2)':eof_action=pass:repeatlast=0[with_accent]",
        ])
        current_v = "with_accent"
    picture_grid = f"settb=1/{target_fps},setpts=N,trim=end_frame={expected_frames}," if expected_frames else ""
    filters.append(f"[{current_v}]{picture_grid}format=yuv420p[vout]")

    # --- 3. Unified synchronized audio mixing ---
    if expected_frames:
        samples = round(expected_frames * 48000 / target_fps)
        filters.append(f"anullsrc=r=48000:cl=stereo,atrim=end_sample={samples}[abase]")
    else:
        filters.append(f"anullsrc=r=48000:cl=stereo:d={total_s:.6f}[abase]")
    audio_branches: list[str] = ["[abase]"]
    a_idx = 0

    def add_audio_branch(clip_obj, asset_id: str, extra_fade_in_ms: int = 0, extra_fade_out_ms: int = 0) -> None:
        nonlocal a_idx
        rec = asset_records[asset_id]
        if not rec["has_audio"] or clip_obj.muted or clip_obj.volume <= 0.0:
            return
        in_s = clip_obj.in_ms / 1000.0
        out_s = clip_obj.out_ms / 1000.0
        dur_s = clip_obj.duration_ms / 1000.0
        chain = [
            f"atrim=start={in_s:.6f}:end={out_s:.6f}",
            "asetpts=PTS-STARTPTS",
            "aresample=48000:async=1",
            "aformat=sample_fmts=fltp:channel_layouts=stereo",
        ]
        if abs(clip_obj.volume - 1.0) > 1e-4:
            chain.append(f"volume={clip_obj.volume:.4f}")
        fi_ms = max(clip_obj.fade_in_ms, extra_fade_in_ms)
        fo_ms = max(clip_obj.fade_out_ms, extra_fade_out_ms)
        if fi_ms > 0 and fi_ms < clip_obj.duration_ms:
            chain.append(f"afade=t=in:st=0:d={fi_ms / 1000.0:.6f}")
        if fo_ms > 0 and fo_ms < clip_obj.duration_ms:
            chain.append(f"afade=t=out:st={(clip_obj.duration_ms - fo_ms) / 1000.0:.6f}:d={fo_ms / 1000.0:.6f}")
        if clip_obj.start_ms > 0:
            chain.append(f"adelay={clip_obj.start_ms}|{clip_obj.start_ms}")
        lbl = f"ab_{a_idx}"
        a_idx += 1
        filters.append(f"[{ffmpeg_idx[asset_id]}:a:0]" + ",".join(chain) + f"[{lbl}]")
        audio_branches.append(f"[{lbl}]")

    for vt in spec.video_tracks:
        ordered = sorted(vt.clips, key=lambda c: (c.start_ms, c.clip_id))
        for i, vc in enumerate(ordered):
            fi = vc.transition_in.duration_ms if (vt is base_track and i > 0 and vc.transition_in.kind != "hard_cut") else 0
            fo = (
                ordered[i + 1].transition_in.duration_ms
                if (vt is base_track and i + 1 < len(ordered) and ordered[i + 1].transition_in.kind != "hard_cut")
                else 0
            )
            add_audio_branch(vc, vc.asset_id, extra_fade_in_ms=fi, extra_fade_out_ms=fo)

    for at in spec.audio_tracks:
        for ac in at.clips:
            add_audio_branch(ac, ac.asset_id)

    if len(audio_branches) == 1:
        filters.append("[abase]anull[aout]")
    else:
        finish = f",{AUDIO_FINISH}" if spec.output.audio_finish else ""
        if master_gain_db:
            finish += f",volume={master_gain_db:.3f}dB,alimiter=limit=0.84:level=0:latency=1"
        filters.append(
            "".join(audio_branches)
            + f"amix=inputs={len(audio_branches)}:duration=first:dropout_transition=0:normalize=0{finish}[aout]"
        )

    args = ["-hide_banner", "-nostdin", "-loglevel", "error", "-xerror", "-progress", "pipe:2", "-threads", "2"]
    for ri in inputs:
        args.extend(["-protocol_whitelist", "fd", "-f", ri.demuxer])
        if ri.demuxer == "mov":
            args.extend(["-enable_drefs", "0", "-use_absolute_path", "0"])
        if ri.asset_id in vp9_overlay_ids:
            args.extend(["-c:v", "libvpx-vp9"])
        args.extend(["-fd", str(ri.fd_index), "-i", "fd:"])
    output_color = (
        ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
        if lut_path is not None else []
    )
    if lut_path is not None and encoder == "libx264":
        output_color.extend(["-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709"])
    pix_fmt = "nv12" if encoder == "h264_qsv" else "yuv420p"
    preset = "medium" if encoder == "h264_qsv" or mode == "final" else "veryfast"
    gop = str(target_fps * 2)
    args.extend([
        "-filter_complex_threads", "2",
        "-filter_complex", ";".join(filters),
        "-map", "[vout]",
        "-map", "[aout]",
        "-map_metadata", "-1",
        "-map_chapters", "-1",
        "-c:v", encoder,
        "-threads:v", "2",
        "-pix_fmt", pix_fmt,
        *output_color,
        "-preset", preset,
        "-b:v", v_bitrate,
        "-g", gop,
        "-c:a", "aac",
        "-b:a", a_bitrate,
        "-ar", "48000",
        "-ac", "2",
        "-movflags", "+frag_keyframe+delay_moov+default_base_moof",
        "-f", "mp4",
        "pipe:1",
    ])
    return CompiledRenderPlan(
        mode=mode,
        encoder=encoder,
        width=target_w,
        height=target_h,
        fps=target_fps,
        total_duration_ms=total_ms,
        inputs=inputs,
        ffmpeg_args=args,
        expected_frames=expected_frames,
    )
