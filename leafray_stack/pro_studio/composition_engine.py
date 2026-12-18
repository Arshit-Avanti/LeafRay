"""LEAFRAY Pro Studio — Windows-Compatible Executable Composition Engine.

Validates a declarative JSON composition against composition_schema.json and executes:
1. Optional MediaPipe Pose/Face + OpticalFlow LK tracking pre-pass
2. Headless Edge/Chromium D3D11 WebGL2 + Three.js + GSAP + GLSL RGBA layer rendering
3. Frame-by-frame timeline decoding, speed ramping, camera moves, trauma shake & transitions
   (including WebGL2 liquid_transition.glsl & angled mask wipe)
4. VFX segmentation, perspective ground projection, depth-occluded compositing,
   volumetric light shafts, anamorphic streaks, particles, energy arcs & shockwaves
5. Footage-aware cinematic color grading (filmic roll-off, 3D LUT, skin protection, halation, grain)
6. J/L-cut dialogue extraction + procedural/real-stem music/SFX + sidechain ducking + EBU R128 mastering
7. 1080p H.264/AAC MP4 muxing (Intel h264_qsv with atomic libx264 fallback) + psutil memory metrics.
"""

from __future__ import annotations

import json
import math
import os
from contextlib import ExitStack, contextmanager
from fractions import Fraction
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any, Optional

import cv2
import numpy as np
import psutil

from leafray_stack.engines.python import (
    NODE_STACK_DIR,
    SAFE_SUBPROCESS_KWARGS,
    STACK_ROOT,
    resolve_ffmpeg,
    resolve_ffprobe,
)
from leafray_stack.runtime_paths import browser_subprocess_env, configure_runtime_paths
from leafray_worker.studio_segments import (
    active, concat_segments, digest, file_digest, plan_segments, qsv_runtime_error, stream_signature,
)

from .creative_contracts import CreativeChoices, AudioEvent, MemeInsert
from .body_vfx import (
    FreezeCutoutPopState,
    GhostMotionTrailBuffer,
    apply_contour_outline_bgr,
    apply_joint_callout_leader_bgr,
    apply_key_light_rim_wrap_bgr,
    apply_subject_spotlight_bgr,
    enforce_body_fx_cap,
    evaluate_matte_stability,
    impact_decay_envelope,
    sample_ambient_colors,
    score_matte_frame,
)
from .camera_rig import (
    OneEuroFilter2D,
    apply_beat_flash_zoom_bgr,
    apply_directional_luma_wipe_bgr,
    apply_film_halation_glow_bgr,
    apply_radial_zoom_blur_bgr,
    apply_whip_pan_blur_bgr,
    build_camera_transition_report,
    clamp_affine_inside_bounds,
    compute_camera_state,
    ease_curve,
)
from .editorial_graphics import PLACED_TYPES, choose_overlay_zone, choose_compact_overlay_zone, editorial_fallback_plate, lint_scene, rendered_pixel_stats, verify_editorial_plate, template_allows_overlay, ensure_closing_card
from .moment_selection import occupancy_boxes
from .pro_critic import editorial_overlay_issues, local_overlay_contrast, wcag_contrast_ratio
from .grader import CinematicGrader
from .sound_engine import SR, render_master_audio
from .super_res import enhance_lowres_frame, reframe_with_lanczos_cas
from .vfx_effects import (
    FaceTracker,
    OpticalFlowTracker,
    PoseTracker,
    SubjectSegmenter,
    apply_anamorphic_streak_bgr,
    apply_angled_mask_wipe_bgr,
    apply_chromatic_aberration_bgr,
    apply_directional_motion_blur,
    apply_shockwave_displacement_bgr,
    apply_volumetric_light_shafts_bgr,
    composite_rgba_over_bgr,
    create_matte_segmenter,
    render_atmospheric_particles_bgra,
    render_energy_arc_bgra,
    warp_perspective_overlay,
)

PRO_STUDIO_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = PRO_STUDIO_DIR / "composition_schema.json"
WEB_RENDERER = PRO_STUDIO_DIR / "web_renderer.mjs"
NODE_STACK_MODULES = NODE_STACK_DIR / "node_modules"
REPO_ROOT = PRO_STUDIO_DIR.parents[1]
MODELS_DIR = Path(r"D:\LeafRayData\models")


def _resolve_node_exe() -> str:
    cand = Path(r"C:\Program Files\nodejs\node.exe")
    return str(cand) if cand.is_file() else (shutil.which("node") or "node")


def _resolve_path(p: str, base_dir: Optional[Path] = None) -> Path:
    path = Path(p)
    if path.is_absolute():
        return path
    if base_dir is not None and (base_dir / path).exists():
        return (base_dir / path).resolve()
    if (MODELS_DIR / path.name).is_file():
        return MODELS_DIR / path.name
    return (REPO_ROOT / path).resolve()


def _validate_with_jsonschema(comp_abs: Path) -> None:
    import jsonschema

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    comp = json.loads(comp_abs.read_text(encoding="utf-8"))
    from .editorial_graphics import normalize_design_fonts
    normalize_design_fonts(comp)
    jsonschema.validate(instance=comp, schema=schema)


def validate_composition(comp: dict[str, Any]) -> None:
    from .editorial_graphics import normalize_design_fonts
    normalize_design_fonts(comp)
    for req in ("meta", "creative_concept", "design_system", "timeline", "color_grading", "audio_design"):
        if req not in comp:
            raise ValueError(f"Missing required composition section: {req}")
    if not comp["timeline"].get("shots"):
        raise ValueError("Composition timeline must contain at least one shot.")


def ease_val(p: float, mode: str = "in_out_cubic") -> float:
    return ease_curve(p, mode)


def _build_action_effort_lut(n_steps: int = 256) -> np.ndarray:
    """Build a normalized C1 speed-ramp LUT:
    1.35x build-up (0.0..0.34) -> 0.65x peak effort (0.34..0.66) -> 1.0x release (0.66..1.0).
    """
    u = np.linspace(0.0, 1.0, n_steps + 1, dtype=np.float64)
    # Smooth logistic transitions between speed zones
    w_slow = 0.5 * (1.0 + np.tanh((u - 0.32) / 0.06)) * 0.5 * (1.0 - np.tanh((u - 0.66) / 0.06))
    w_rel = 0.5 * (1.0 + np.tanh((u - 0.66) / 0.06))
    w_build = np.clip(1.0 - w_slow - w_rel, 0.0, 1.0)
    speed = 1.35 * w_build + 0.65 * w_slow + 1.00 * w_rel
    cum = np.zeros_like(u)
    cum[1:] = np.cumsum(0.5 * (speed[:-1] + speed[1:]) * (1.0 / n_steps))
    cum /= max(float(cum[-1]), 1e-8)
    return cum


_ACTION_EFFORT_LUT = _build_action_effort_lut()


def _build_climax_slowmo_lut(n_steps: int = 256) -> np.ndarray:
    """Build normalized C1 climax slowmo LUT: 1.0x -> 0.45x -> 1.0x."""
    u = np.linspace(0.0, 1.0, n_steps + 1, dtype=np.float64)
    w_slow = 0.5 * (1.0 + np.tanh((u - 0.28) / 0.06)) * 0.5 * (1.0 - np.tanh((u - 0.72) / 0.06))
    speed = 1.0 * (1.0 - w_slow) + 0.45 * w_slow
    cum = np.zeros_like(u)
    cum[1:] = np.cumsum(0.5 * (speed[:-1] + speed[1:]) * (1.0 / n_steps))
    cum /= max(float(cum[-1]), 1e-8)
    return cum


_CLIMAX_SLOWMO_LUT = _build_climax_slowmo_lut()


def map_speed_ramp(progress: float, mode: str) -> float:
    p = max(0.0, min(1.0, progress))
    if mode == "constant" or not mode:
        return p
    if mode == "ramp_slow_center":
        return p + 0.18 * math.sin(2.0 * math.pi * p) / (2.0 * math.pi) * 2.4
    if mode == "ramp_action_effort":
        idx_f = p * (len(_ACTION_EFFORT_LUT) - 1)
        i0 = int(math.floor(idx_f))
        i1 = min(len(_ACTION_EFFORT_LUT) - 1, i0 + 1)
        frac = idx_f - i0
        return float(_ACTION_EFFORT_LUT[i0] * (1.0 - frac) + _ACTION_EFFORT_LUT[i1] * frac)
    if mode == "ramp_climax_slowmo":
        idx_f = p * (len(_CLIMAX_SLOWMO_LUT) - 1)
        i0 = int(math.floor(idx_f))
        i1 = min(len(_CLIMAX_SLOWMO_LUT) - 1, i0 + 1)
        frac = idx_f - i0
        return float(_CLIMAX_SLOWMO_LUT[i0] * (1.0 - frac) + _CLIMAX_SLOWMO_LUT[i1] * frac)
    if mode == "ramp_punch_in":
        return 1.0 - ((1.0 - p) ** 1.45)
    if mode == "ease_decel":
        return math.sin(p * math.pi * 0.5)
    return p


class AlphaMovReader:
    """Lossless 4-channel BGRA reader using pinned FFmpeg rawvideo pipe."""

    def __init__(self, mov_path: str, w: int, h: int, frames: list[int]):
        self.w, self.h = w, h
        self.frame_bytes = w * h * 4
        ranges: list[list[int]] = []
        for frame in frames:
            if ranges and ranges[-1][1] + 1 == frame:
                ranges[-1][1] = frame
            else:
                ranges.append([frame, frame])
        select = "+".join(f"between(n,{start},{end})" for start, end in ranges)
        ffmpeg = resolve_ffmpeg()
        self.proc = subprocess.Popen(
            [ffmpeg, "-loglevel", "error", "-i", mov_path, "-vf", f"select='{select}'",
             "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "bgra", "-"],
            stdout=subprocess.PIPE,
            **SAFE_SUBPROCESS_KWARGS,
        )

    def read(self):
        if self.proc.stdout is None:
            return False, None
        raw = self.proc.stdout.read(self.frame_bytes)
        if not raw or len(raw) < self.frame_bytes:
            return False, None
        return True, np.frombuffer(raw, dtype=np.uint8).reshape((self.h, self.w, 4)).copy()

    def release(self):
        try:
            if self.proc.stdout:
                self.proc.stdout.close()
            self.proc.wait(timeout=3)
        except Exception:
            self.proc.kill()
            self.proc.wait()


class VideoSourceCache:
    """Memory-efficient frame-accurate reader normalizing VFR webm/mp4 sources to CFR cleanly."""

    def __init__(self, tmp_dir: Path, base_dir: Optional[Path] = None):
        self.tmp_dir = tmp_dir
        self.base_dir = base_dir
        self.caps: dict[str, cv2.VideoCapture] = {}
        self.meta: dict[str, tuple[float, int, int, Optional[np.ndarray]]] = {}

    def get_frame(self, path: str, time_s: float, target_w: int, target_h: int, *, allow_oversample: bool = False) -> np.ndarray:
        apath = str(_resolve_path(path, self.base_dir))
        if apath not in self.caps:
            cap = cv2.VideoCapture(apath)
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
            if fps > 120.0 or fps < 5.0:
                cap.release()
                proxy = self.tmp_dir / ("cfr_" + Path(apath).name + ".mp4")
                if not proxy.exists():
                    subprocess.run(
                        [
                            resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
                            "-i", apath, "-vf", "fps=30", "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-an",
                            str(proxy),
                        ],
                        check=True,
                        **SAFE_SUBPROCESS_KWARGS,
                    )
                cap = cv2.VideoCapture(str(proxy))
                fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
            n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            self.caps[apath] = cap
            self.meta[apath] = (fps, n_frames, -1, None)

        cap = self.caps[apath]
        fps, n_frames, last_idx, last_frame = self.meta[apath]
        idx = max(0, int(round(time_s * fps)))
        if n_frames > 0:
            idx = min(idx, n_frames - 1)

        if idx == last_idx and last_frame is not None:
            frame = last_frame
        elif last_idx >= 0 and 0 < (idx - last_idx) <= 3:
            frame = last_frame
            for _ in range(idx - last_idx):
                ok, f = cap.read()
                if ok:
                    frame = f
        else:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if not ok:
                frame = last_frame if last_frame is not None else np.zeros((target_h, target_w, 3), dtype=np.uint8)

        # Always cache the native decoded frame. OCR thumbnails and the final
        # 1080p render may request the same source timestamp at different sizes.
        self.meta[apath] = (fps, n_frames, idx, frame)
        fh, fw = frame.shape[:2]
        if fw != target_w or fh != target_h:
            if fw < target_w or fh < target_h:
                frame = enhance_lowres_frame(frame, target_w, target_h)
            elif not allow_oversample:
                scale = max(target_w / fw, target_h / fh)
                nw, nh = int(round(fw * scale)), int(round(fh * scale))
                resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
                x0 = (nw - target_w) // 2
                y0 = (nh - target_h) // 2
                frame = resized[y0:y0 + target_h, x0:x0 + target_w]

        return frame.copy()

    def close(self):
        for cap in self.caps.values():
            cap.release()


def apply_camera_transform(
    frame: np.ndarray,
    cam: Optional[dict],
    progress: float,
    time_s: float,
    local_t: float = 0.0,
    face_xy: Optional[tuple[float, float]] = None,
    object_xy_norm: Optional[tuple[float, float]] = None,
    out_size: Optional[tuple[int, int]] = None,
) -> np.ndarray:
    sh, sw = frame.shape[:2]
    ow, oh = out_size if out_size is not None else (sw, sh)
    if not cam and sw == ow and sh == oh:
        return frame
    cam = cam or {}
    state = compute_camera_state(
        cam,
        progress,
        time_s,
        local_t,
        frame_w=ow,
        frame_h=oh,
        face_xy=face_xy,
        object_xy_norm=object_xy_norm,
    )
    scale = float(state["scale"])
    tx = float(state["tx"])
    ty = float(state["ty"])
    rot = float(state["rot"])
    radial_blur = float(state["radial_blur"])

    if sw == ow and sh == oh and abs(scale - 1.0) < 1e-4 and abs(tx) < 0.2 and abs(ty) < 0.2 and abs(rot) < 1e-3 and radial_blur <= 0.01:
        return frame

    mat, clamped_scale, _, _ = clamp_affine_inside_bounds(sw, sh, scale, tx, ty, rot, out_w=ow, out_h=oh)
    src_w = int(cam.get("source_width") or sw)
    eff_upscale = clamped_scale * (ow / max(1, src_w))
    out = reframe_with_lanczos_cas(
        frame,
        mat,
        ow,
        oh,
        zoom_scale=clamped_scale,
        effective_upscale=eff_upscale,
    )
    if radial_blur > 0.01:
        out = apply_radial_zoom_blur_bgr(out, strength=radial_blur)
    return out


def car_speed_segments(duration: float, source_fps: float) -> list[tuple[float, float, float]]:
    """Return source intervals with playback rates that preserve the shot duration."""
    fast, fast_time, slow = (2.0, 0.45, 0.60) if source_fps >= 48 else (1.8, 0.35, 0.80)
    slow_time = fast_time * (fast - 1.0) / (1.0 - slow)
    if duration < fast_time + slow_time + 0.15:
        return [(0.0, duration, 1.0)]
    fast_end = fast * fast_time
    slow_end = fast_end + slow * slow_time
    return [(0.0, fast_end, fast), (fast_end, slow_end, slow), (slow_end, duration, 1.0)]


def _prepare_car_retime(shot, temp_dir, base_dir):
    profile = shot.get("speed_profile", {})
    if profile.get("mode") != "car_piecewise":
        return
    start = float(shot["source_in_s"])
    duration = float(shot["source_out_s"]) - start
    fps = float(profile.get("source_fps") or 30.0)
    pieces = car_speed_segments(duration, fps)
    if len(pieces) == 1:
        return
    source = _resolve_path(shot["source_path"], base_dir)
    keep_audio = bool(shot.get("audio_offset", {}).get("keep_source_audio"))
    graph = [f"[0:v]fps={fps:g},split={len(pieces)}" + "".join(f"[vs{i}]" for i in range(len(pieces)))]
    if keep_audio:
        graph.append(f"[0:a]asplit={len(pieces)}" + "".join(f"[as{i}]" for i in range(len(pieces))))
    for i, (lo, hi, rate) in enumerate(pieces):
        graph.append(f"[vs{i}]trim=start={lo:.6f}:end={hi:.6f},setpts=(PTS-STARTPTS)/{rate:g},fps={fps:g}[v{i}]")
        if keep_audio:
            graph.append(f"[as{i}]atrim=start={lo:.6f}:end={hi:.6f},asetpts=PTS-STARTPTS,atempo={rate:g}[a{i}]")
    labels = "".join(f"[v{i}]" + (f"[a{i}]" if keep_audio else "") for i in range(len(pieces)))
    graph.append(labels + f"concat=n={len(pieces)}:v=1:a={int(keep_audio)}[vout]" + ("[aout]" if keep_audio else ""))
    proxy = temp_dir / f"{shot['id']}_retime.mp4"
    cmd = [resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{start:.6f}",
           "-t", f"{duration:.6f}", "-i", str(source), "-filter_complex_threads", "2",
           "-filter_complex", ";".join(graph), "-map", "[vout]", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "15"]
    if keep_audio:
        cmd += ["-map", "[aout]", "-c:a", "aac", "-ar", "48000"]
    subprocess.run([*cmd, str(proxy)], check=True, **SAFE_SUBPROCESS_KWARGS)
    shot.update(source_path=str(proxy), source_in_s=0.0, source_out_s=duration, speed_profile={"mode": "constant"})
    if keep_audio:
        shot["audio_offset"].update(j_cut_lead_s=0.0, l_cut_trail_s=0.0)


def _extract_shot_audio(source_path: str, src_in: float, src_out: float, out_wav: str,
                        base_dir: Optional[Path] = None, *, fade_in: float = 0, fade_out: float = 0) -> str:
    dur = max(0.05, src_out - src_in)
    fades = []
    if fade_in > 0:
        fades.append(f"afade=t=in:st=0:d={min(fade_in, dur / 2):.6f}")
    if fade_out > 0:
        tail = min(fade_out, dur / 2)
        fades.append(f"afade=t=out:st={dur - tail:.6f}:d={tail:.6f}")
    subprocess.run(
        [
            resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{src_in:.3f}", "-t", f"{dur:.3f}",
            "-i", str(_resolve_path(source_path, base_dir)),
            "-vn", *(["-af", ",".join(fades)] if fades else []),
            "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", out_wav,
        ],
        check=True,
        **SAFE_SUBPROCESS_KWARGS,
    )
    return out_wav


class _QsvError(RuntimeError):
    pass


@contextmanager
def _video_encoder(path: Path, w: int, h: int, fps: float, encoder: str, post_filtergraph: str = ""):
    pipe_kwargs = {k: v for k, v in SAFE_SUBPROCESS_KWARGS.items() if k != "stdin"}
    qsv = encoder == "h264_qsv"
    pix_fmt = "nv12" if qsv else "yuv420p"
    vf_args = ["-vf", f"{post_filtergraph},format={pix_fmt}"] if post_filtergraph else []
    cmd = [
        resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        *vf_args,
        "-an", "-c:v", encoder, "-preset", "medium", "-profile:v", "high", "-bf", "0",
        *(["-global_quality", "18", "-pix_fmt", "nv12"] if qsv else ["-crf", "17", "-pix_fmt", "yuv420p"]),
        "-video_track_timescale", str(Fraction(str(fps)).numerator),
        str(path),
    ]
    with path.with_suffix(".encode.log").open("w+b") as errors:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errors, **pipe_kwargs)
        assert proc.stdin is not None
        try:
            try:
                yield proc.stdin
                proc.stdin.close()
            except BrokenPipeError:
                pass
            if proc.wait(timeout=90):
                errors.seek(0)
                if qsv and qsv_runtime_error(errors.read(8192)):
                    raise _QsvError("FFmpeg QSV encoder reported an error")
                raise RuntimeError(f"FFmpeg video encode failed ({encoder})")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            try:
                proc.stdin.close()
            except BrokenPipeError:
                pass


def _native_overlay_encode(base_path: Path, plate_path: Path, output: Path,
                           start: int, stop: int, fps: float, encoder: str, bar_height: int = 0,
                           post_filtergraph: str = "") -> None:
    """Composite a lossless graded stem and aligned alpha plate using FFmpeg SIMD."""
    qsv = encoder == "h264_qsv"
    pix_fmt = "nv12" if qsv else "yuv420p"
    graph = (
        f"[1:v]trim=start_frame={start}:end_frame={stop},setpts=PTS-STARTPTS[plate];"
        "[0:v][plate]overlay=shortest=0:eof_action=pass:format=auto"
    )
    if bar_height:
        graph += (f",drawbox=x=0:y=0:w=iw:h={bar_height}:color=0x050506:t=fill"
                  f",drawbox=x=0:y=ih-{bar_height}:w=iw:h={bar_height}:color=0x050506:t=fill")
    if post_filtergraph:
        graph += f",{post_filtergraph},format={pix_fmt}"
    cmd = [
        resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
        "-filter_complex_threads", "2",
        "-i", str(base_path), "-i", str(plate_path),
        "-filter_complex", graph, "-frames:v", str(stop - start),
        "-an", "-c:v", encoder, "-preset", "medium", "-profile:v", "high", "-bf", "0",
        *(["-global_quality", "18", "-pix_fmt", "nv12"] if qsv else ["-crf", "17", "-pix_fmt", "yuv420p"]),
        "-video_track_timescale", str(Fraction(str(fps)).numerator), str(output)
    ]
    result = subprocess.run(cmd, capture_output=True, timeout=180, **SAFE_SUBPROCESS_KWARGS)
    if result.returncode:
        if qsv and qsv_runtime_error(result.stderr):
            raise _QsvError("FFmpeg native QSV overlay encode failed")
        raise RuntimeError(f"FFmpeg native overlay encode failed: {result.stderr[:500]!r}")


@contextmanager
def _ffv1_encoder(path: Path, w: int, h: int, fps: float, *, pix_fmt: str = "bgr24"):
    pipe_kwargs = {k: v for k, v in SAFE_SUBPROCESS_KWARGS.items() if k != "stdin"}
    out_fmt = "gray" if pix_fmt == "gray" else "bgr0"
    cmd = [
        resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", pix_fmt, "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        "-an", "-c:v", "ffv1", "-level", "3", "-coder", "0", "-slices", "4", "-slicecrc", "0",
        "-threads", "0", "-pix_fmt", out_fmt, str(path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, **pipe_kwargs)
    assert proc.stdin is not None
    try:
        yield proc.stdin
        proc.stdin.close()
        if proc.wait(timeout=90):
            raise RuntimeError("FFmpeg lossless base-stem write failed")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def _apply_footage_hold_bgr(frame_bgr: np.ndarray, treatment: dict[str, Any]) -> np.ndarray:
    """Darken, desaturate, and gently blur the final hero frame for footage-hold end cards."""
    exp_ev = float(treatment.get("exposureEv", -1.2))
    sat = float(treatment.get("saturation", 0.78))
    blur_px = float(treatment.get("gaussianBlurPx", 0.0))
    gain = float(2.0 ** exp_ev)
    work = frame_bgr.astype(np.float32) * gain
    if abs(sat - 1.0) > 1e-3:
        luma = (0.114 * work[:, :, 0] + 0.587 * work[:, :, 1] + 0.299 * work[:, :, 2])[:, :, None]
        work = luma + (work - luma) * sat
    out = np.clip(work, 0, 255).astype(np.uint8)
    if blur_px > 0.2:
        out = cv2.GaussianBlur(out, (0, 0), sigmaX=blur_px, sigmaY=blur_px)
    return out


def _prepare_editorial_overlays(comp, layers, src_cache, base_dir, resources, bar_height):
    """Sample reframed, graded footage before starting Chromium."""
    design = comp["design_system"]
    tokens = design["tokens"]
    palette = design["palette"]
    w, h, fps = (comp["meta"][key] for key in ("width", "height", "fps"))
    sample_w = min(w, 480)
    sample_h = round(sample_w * h / w)
    shots = comp["timeline"]["shots"]
    grader = CinematicGrader({**comp["color_grading"], "film_grain": 0}, repo_root=REPO_ROOT)
    matte = None
    preview_matte_provider = "none"
    segmentation = (comp.get("vfx_compositing") or {}).get("segmentation") or {}
    if any(layer["type"] == "monumental_behind" for layer in layers) and segmentation.get("model_path"):
        model = _resolve_path(segmentation["model_path"], base_dir)
        if model.is_file():
            if comp["meta"].get("visual_archetype") == "car_spatial_vfx":
                matte, preview_matte_provider = create_matte_segmenter(
                    str(model), onnx_model_path=segmentation.get("onnx_model_path"),
                    threshold=float(segmentation.get("threshold", 0.5)),
                    temporal_alpha=float(segmentation.get("temporal_alpha", 0.75)),
                )
            else:
                matte = SubjectSegmenter(str(model), threshold=float(segmentation.get("threshold", 0.5)))
                preview_matte_provider = "mediapipe_guided_filter"
            resources.callback(matte.close)

    def read_at(time_s, *, graded=True):
        shot = next((shot for shot in shots
                     if shot["timeline_start_s"] <= time_s < shot["timeline_end_s"]), None)
        if shot is None:
            return None
        local = time_s - shot["timeline_start_s"]
        progress = local / (shot["timeline_end_s"] - shot["timeline_start_s"])
        src_start = shot["source_in_s"]
        source_t = src_start + map_speed_ramp(progress, shot.get("speed_profile", {}).get("mode", "constant")) * (shot["source_out_s"] - src_start)
        frame = src_cache.get_frame(shot["source_path"], source_t, sample_w, sample_h)
        frame = apply_camera_transform(frame, shot.get("camera"), progress, time_s, local_t=local)
        if not graded:
            return frame
        override = {**(shot.get("grade_override") or {}), "film_grain": 0}
        return grader.grade_frame(frame, override=override, frame_idx=round(time_s * fps))

    def source_text_at(frame):
        from .ocr_scanner import detect_baked_text_boxes

        boxes = detect_baked_text_boxes(frame, include_heuristic_fallback=False)
        local = [box for box in boxes if (box[2] - box[0]) * (box[3] - box[1]) < 0.85]
        if len(local) == len(boxes):
            return local
        # Near-full-frame OCR polygons cannot identify the text position. A
        # tiled rescan retains genuine text while discarding frame-sized artifacts.
        fh, fw = frame.shape[:2]
        for y0, y1 in ((0, fh // 2), (fh // 2, fh)):
            for x0, x1 in ((0, fw // 2), (fw // 2, fw)):
                tile = frame[y0:y1, x0:x1]
                for bx1, by1, bx2, by2 in detect_baked_text_boxes(tile, include_heuristic_fallback=False):
                    if (bx2 - bx1) * (by2 - by1) < 0.85:
                        local.append([(x0 + bx1 * (x1-x0)) / fw, (y0 + by1 * (y1-y0)) / fh,
                                      (x0 + bx2 * (x1-x0)) / fw, (y0 + by2 * (y1-y0)) / fh])
        return local

    portrait = h > w
    caption_box = [0.08, 0.64, 0.83, 0.79] if portrait else [0.15, 0.74, 0.85, min(0.93, 1-bar_height/h)]
    caption_spans = [(cue["start_s"], cue["end_s"]) for layer in layers if layer["type"] == "caption_track"
                     for cue in layer.get("content", {}).get("cues", [])]
    kept, diagnostics = [], []
    for layer in layers:
        kind = layer["type"]
        content = layer.get("content") or {}
        start, end = layer["start_s"], layer["end_s"]
        mid = (start + end) / 2
        result = {"layer": layer["id"], "sample_time_s": round(mid, 4)}
        if kind == "monumental_behind":
            masks = []
            matte_scores = []
            if matte is not None:
                prev_m = None
                for fraction in (0.25, 0.5, 0.75):
                    frame = read_at(start + fraction * (end - start), graded=False)
                    if frame is not None:
                        matte.reset_temporal()
                        m_f32 = matte.get_mask(frame)
                        matte_scores.append(score_matte_frame(m_f32, frame, prev_m))
                        prev_m = m_f32
                        masks.append(m_f32 > 0.5)
            stab = evaluate_matte_stability(matte_scores, min_confidence=0.62, min_temporal_iou=0.78)
            stable = bool(stab["stable"]) and len(masks) == 3
            result["matte_provider"] = preview_matte_provider
            result["matte_stable"] = stable
            result["matte_confidence"] = stab["matte_confidence"]
            result["matte_temporal_iou"] = stab["matte_temporal_iou"]
            if not stable:
                # Graceful foreground safe-zone fallback instead of dropping behind-subject title
                fallback_zone_boxes = []
                middle = read_at(mid)
                if middle is not None:
                    fallback_zone_boxes = source_text_at(middle) + occupancy_boxes(
                        cv2.cvtColor(middle, cv2.COLOR_BGR2GRAY)
                    )
                reserved = [caption_box] if any(a < end and start < b for a, b in caption_spans) else []
                zone, rect = choose_overlay_zone("top_left", fallback_zone_boxes + reserved, w, h,
                                                 vertical_inset=bar_height / h + 0.012)
                if rect is None or middle is None:
                    diagnostics.append({**result, "rejected": stab["matte_fallback_reason"] or "unstable_or_unavailable_matte"})
                    continue
                contrast = local_overlay_contrast(middle, rect, palette["ink"], tokens["accent"], large=True,
                                                  surface_dark=tokens["surface_dark"])
                fb_content = {
                    "align": "right" if "right" in zone else "left",
                    "lines": [str(content.get("text") or "").upper()],
                    "subtitle": str(content.get("subtext") or ""),
                    "accent_line": 0,
                    "font_size": 76 if portrait else 92,
                    "editorial_box": rect,
                    "local_contrast": contrast,
                    "matte_fallback_reason": stab["matte_fallback_reason"],
                }
                diagnostics.append({**result, "fallback_to_foreground": True, "matte_fallback_reason": stab["matte_fallback_reason"], "zone": zone, "box": rect, "contrast": contrast})
                kept.append({**layer, "type": "kinetic_title", "z_layer": "foreground_overlay", "content": fb_content})
                continue
        if kind in PLACED_TYPES:
            occupancy = []
            source_text = []
            middle = None
            for fraction in (0.20, 0.50, 0.80):
                frame = read_at(start + fraction * (end - start))
                if fraction == 0.50:
                    middle = frame
                if frame is not None:
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    detected_text = source_text_at(frame)
                    source_text.extend(detected_text)
                    occupancy.extend(detected_text)
                    # A full-frame contour is scene texture, not an occupied object.
                    occupancy.extend(box for box in occupancy_boxes(gray)
                                     if (box[2] - box[0]) * (box[3] - box[1]) < 0.85)
            reserved = [caption_box] if any(a < end and start < b for a, b in caption_spans) else []
            zone, rect = choose_overlay_zone(content.get("preferred_zone"), occupancy + reserved, w, h,
                                             vertical_inset=bar_height / h + 0.012)
            if rect is None and middle is not None:
                zone, rect = choose_overlay_zone(content.get("preferred_zone"), source_text + reserved, w, h,
                                                 vertical_inset=bar_height / h + 0.012)
                if rect is None:
                    zone, rect = choose_compact_overlay_zone(content.get("preferred_zone"), source_text + reserved, w, h,
                                                              vertical_inset=bar_height / h + 0.012)
                if rect is not None:
                    result["placement_fallback"] = "source_text_safe_zone"
            if rect is None or middle is None:
                diagnostics.append({**result, "rejected": "no_clear_safe_zone_or_frame",
                                    "occupied_boxes": occupancy, "source_text_boxes": source_text})
                if kind in {"kinetic_title", "chapter_badge", "lower_third"}:
                    raise RuntimeError(f"No source-text-safe typography placement for scheduled layer {layer['id']}")
                continue
            large = kind == "kinetic_title" and not any(content.get(k) for k in ("eyebrow", "subtitle"))
            contrast = local_overlay_contrast(middle, rect, palette["ink"], tokens["accent"], large=large,
                                              surface_dark=tokens["surface_dark"])
            content = {**content, "editorial_box": rect, "local_contrast": contrast}
            diagnostics.append({**result, "zone": zone, "box": rect, "occupied_boxes": occupancy, "contrast": contrast})
        elif kind in ("caption_track", "end_card"):
            # Treat variable cue lengths and the closing card's WebGL highlights
            # conservatively with a persistent, high-contrast backing.
            rect = caption_box if kind == "caption_track" else (
                [0.08, 0.33, 0.83, 0.62] if portrait else [0.12, 0.31, 0.88, 0.69])
            frame = read_at(mid)
            if frame is not None:
                contrast = local_overlay_contrast(frame, rect, palette["ink"], tokens["accent"],
                                                  surface_dark=tokens["surface_dark"])
                ink_lifted = tokens.get("surface_light") or "#F4F0EA"
                accent = tokens["accent"] if wcag_contrast_ratio(tokens["accent"], tokens["surface_dark"]) >= 4.5 else ink_lifted
                is_footage_hold = kind == "end_card" and (tokens.get("endCard") or {}).get("plateMode") == "footage_hold"
                contrast.update(ink=ink_lifted, accent=accent, scrim=tokens["surface_dark"],
                                scrim_alpha=0,
                                ratio=round(wcag_contrast_ratio(ink_lifted, tokens["surface_dark"]), 4),
                                mode="footage_hold" if is_footage_hold else "pill")
                content = {**content, "editorial_box": rect, "local_contrast": contrast}
                diagnostics.append({**result, "box": rect, "contrast": contrast})
        elif kind == "monumental_behind":
            rect = [0.08, 0.25, 0.83, 0.71] if portrait else [0.06, 0.20, 0.94, 0.80]
            frame = read_at(mid)
            if frame is not None:
                contrast = local_overlay_contrast(frame, rect, palette["ink"], tokens["accent"],
                                                  large=not content.get("subtext"), surface_dark=tokens["surface_dark"])
                content = {**content, "editorial_box": rect, "local_contrast": contrast}
                result.update(box=rect, contrast=contrast)
            diagnostics.append(result)
        kept.append({**layer, "content": content})
    try:
        from .ocr_scanner import unload_ocr_engine

        unload_ocr_engine()
    except Exception:
        pass
    return kept, diagnostics


def render_composition(
    comp_path: str | Path,
    *,
    work_root: Optional[Path] = None,
    prefer_qsv: bool = False,
) -> dict[str, Any]:
    """Execute a validated Pro Studio composition JSON into a 1080p MP4 with telemetry."""
    t0 = time.monotonic()
    fallback = False
    try:
        result = _render_composition(comp_path, work_root, "h264_qsv" if prefer_qsv else "libx264")
    except _QsvError:
        fallback = True
        result = _render_composition(comp_path, work_root, "libx264")
    result["render_time_s"] = round(time.monotonic() - t0, 2)
    result["hardware_fallback"] = fallback
    return result


def _render_composition(comp_path: str | Path, work_root: Path | None, encoder_used: str) -> dict[str, Any]:
    with ExitStack() as resources:
        return _render_pass(comp_path, work_root, encoder_used, resources)


def _render_pass(comp_path: str | Path, work_root: Path | None, encoder_used: str,
                 resources: ExitStack) -> dict[str, Any]:
    comp_abs = Path(comp_path).resolve()
    base_dir = comp_abs.parent
    _validate_with_jsonschema(comp_abs)
    comp = json.loads(comp_abs.read_text(encoding="utf-8"))
    validate_composition(comp)

    meta = comp["meta"]
    w, h, fps = int(meta["width"]), int(meta["height"]), float(meta["fps"])
    duration_s = float(meta["duration_s"])
    total_frames = int(round(duration_s * fps))
    out_mp4 = _resolve_path(meta["output_path"], base_dir)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = (work_root or Path(r"D:\LeafRayData\temp\pro_studio_work")) / f"{meta['id']}_{meta['version']}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    choices = CreativeChoices(**comp.get("creative_choices", {}))
    audio_events = [AudioEvent(**event) for event in comp.get("audio_events", [])]
    meme_inserts = [MemeInsert(**insert) for insert in comp.get("meme_inserts", [])]
    for insert in meme_inserts:
        if insert.start_sec + insert.duration_sec > duration_s + 1 / fps:
            raise ValueError("Meme insert extends past timeline")
        if insert.license_tier == "CREATOR_MEME" and not choices.allow_non_commercial_memes:
            raise ValueError("Meme license is incompatible with creative choices")
        if choices.meme_mode != "off" and insert.mode in ("green_screen", "cutaway"):
            source = Path(insert.asset_path).resolve()
            if not source.is_relative_to(Path(r"D:\LeafRayData").resolve()) or not source.is_file():
                raise ValueError("Meme asset must be a local LeafRayData file")
    shots = comp["timeline"]["shots"]
    for shot in shots:
        _prepare_car_retime(shot, tmp_dir, base_dir)
    vfx_cfg = comp.get("vfx_compositing", {})
    vfx_enabled = bool(vfx_cfg.get("enabled", False))
    comp.setdefault("motion_graphics", {"engine": "chromium_gsap_three", "layers": []})
    graphics_enabled = comp.get("motion_graphics", {}).get("engine", "chromium_gsap_three") != "none"
    mg_layers = comp.get("motion_graphics", {}).get("layers", []) if graphics_enabled else []
    car_mode = meta.get("visual_archetype") == "car_spatial_vfx"
    if meta.get("template_id"):
        prohibited = [l["type"] for l in mg_layers
                      if not template_allows_overlay(meta["template_id"], l["type"], meta["production_type"])
                      and not (car_mode and l["type"] == "subject_callout" and (l.get("content") or {}).get("track_mode") == "object")]
        if prohibited:
            raise ValueError(f"Template prohibits overlay types: {prohibited}")
        if not template_allows_overlay(meta["template_id"], "ground_telemetry", meta["production_type"]):
            if any((shot.get("body_fx") or {}).get("primary") == "joint_callout_leader" for shot in shots):
                raise ValueError("Template prohibits joint telemetry")
    from .editorial_graphics import sanitize_overlay_layers, sanitize_overlay_text
    mg_layers = sanitize_overlay_layers(mg_layers)
    if choices.end_card_mode == "off":
        mg_layers = [layer for layer in mg_layers if layer["type"] != "end_card"]
    required_closing = (not car_mode and choices.end_card_mode != "off" and bool(sanitize_overlay_text(comp["creative_concept"].get("brand_or_subject"))) and (
        meta["production_type"] == "commercial" or meta.get("template_id") in
        ("commercial-ads", "restaurant-food", "personal-branding")
    ))
    if required_closing:
        graphics_enabled = True
        mg_layers = ensure_closing_card(mg_layers, comp["creative_concept"], duration_s, fps)
        required_closing = bool(mg_layers and mg_layers[-1]["type"] == "end_card")
    comp["motion_graphics"]["layers"] = mg_layers
    design = comp.get("design_system", {})
    if meme_inserts:
        design = {**design, "meme_inserts": [insert.to_dict() for insert in meme_inserts]}
    letterbox = design.get("materials", {}).get("letterbox_ratio", 0)
    bar_height = 0
    if graphics_enabled and w >= h and letterbox > 1.78:
        visible_height = math.floor(w / letterbox + 0.5)
        half_padding = math.floor((h - visible_height) / 2 + 0.5)
        if half_padding > 2:
            bar_height = half_padding

    cam_report = comp.get("camera_transition_plan") or build_camera_transition_report(
        shots, version=str(meta.get("version") or ""),
    )
    cam_report_path = tmp_dir / "camera_transition_report.json"
    cam_report_path.write_text(json.dumps(cam_report, indent=2), encoding="utf-8")

    src_cache = VideoSourceCache(tmp_dir, base_dir=base_dir)
    resources.callback(src_cache.close)
    lint_report = None
    if "tokens" in design:
        lint_report = lint_scene(comp, design["tokens"], mutate=True)
        design = comp.get("design_system", design)
        (tmp_dir / "design_tokens.json").write_text(json.dumps(design["tokens"], indent=2), encoding="utf-8")
        (tmp_dir / "visual_lint_report.json").write_text(json.dumps(lint_report, indent=2), encoding="utf-8")
        issues = editorial_overlay_issues(comp)
        if issues:
            raise ValueError("Pro Studio copy/overlay gate: " + "; ".join(issue["detail"] for issue in issues))
        with ExitStack() as preview_resources:
            mg_layers, diagnostics = _prepare_editorial_overlays(comp, mg_layers, src_cache, base_dir, preview_resources, bar_height)
        comp["motion_graphics"]["layers"] = mg_layers
        lint_report = lint_scene(comp, design["tokens"], mutate=True)
        mg_layers = comp["motion_graphics"]["layers"]
        diagnostics_path = tmp_dir / "editorial_overlay_report.json"
        diagnostics_path.write_text(json.dumps(diagnostics, indent=2), encoding="utf-8")

    cache = tmp_dir.parent / "segments" / digest({"composition": meta["id"]})
    cache.mkdir(parents=True, exist_ok=True)
    source_hashes: dict[Path, str] = {}

    def source_hash(path: str) -> str:
        source = _resolve_path(path, base_dir)
        if source not in source_hashes:
            source_hashes[source] = file_digest(source)
        return source_hashes[source]

    settings = {
        "version": 5, "canvas": [w, h, fps], "encoder": encoder_used, "bar_height": bar_height,
        "grade": comp["color_grading"], "vfx": vfx_cfg,
        "meme_inputs": [insert.to_dict() for insert in meme_inserts],
        "meme_mode": choices.meme_mode,
        "meme_asset_hashes": {insert.insert_id: source_hash(insert.asset_path)
                              for insert in meme_inserts if insert.mode in ("cutaway", "green_screen")
                              and choices.meme_mode != "off"},

    }
    lut = comp["color_grading"].get("lut_path")
    if lut:
        lut_file = REPO_ROOT / lut
        if not lut_file.is_file():
            lut_file = Path(r"D:\LeafRayData\ag02\acquired_resources\luts") / Path(lut).name
        if lut_file.is_file():
            settings["lut_sha256"] = file_digest(lut_file)
    segments = plan_segments(shots, mg_layers, total_frames, fps, source_hash, settings, design)
    hits = {}
    base_hits = {}
    for segment in segments:
        info_path = cache / f"{segment.key}.json"
        video_path = cache / f"{segment.key}.mp4"
        tail_path = cache / f"{segment.key}.npy"
        if not meme_inserts and info_path.is_file() and video_path.is_file() and tail_path.is_file():
            info = json.loads(info_path.read_text(encoding="utf-8"))
            hits[segment.start] = info
            continue
        if segment.base_key:
            b_info = cache / f"base-{segment.base_key}.json"
            b_video = cache / f"base-{segment.base_key}.mkv"
            b_tail = cache / f"base-{segment.base_key}.npy"
            if b_info.is_file() and b_video.is_file() and b_tail.is_file():
                base_hits[segment.start] = json.loads(b_info.read_text(encoding="utf-8"))
    misses = [
        fidx for segment in segments if segment.start not in hits
        for fidx in range(segment.start, segment.stop)
    ]
    base_misses = [
        fidx for segment in segments if segment.start not in hits and segment.start not in base_hits
        for fidx in range(segment.start, segment.stop)
    ]
    graphics_frames = {
        z: [fidx for fidx in misses if any(active(layer, fidx, fps) for layer in mg_layers if layer["z_layer"] == z)]
        for z in sorted({layer["z_layer"] for layer in mg_layers})
    }
    graphics_indices = {z: set(indices) for z, indices in graphics_frames.items() if indices}

    engines_executed: list[str] = ["ffmpeg_9.1", "pro_composition_engine"]

    # 1. Pre-pass: MediaPipe Pose & OpticalFlow Object Tracking (strictly gated on actual consumers & base misses!)
    tracking_json_path = tmp_dir / "tracking.json"
    pose_cfg = vfx_cfg.get("pose_tracking", {})
    obj_cfg = vfx_cfg.get("object_tracking", {})
    light_cfg = vfx_cfg.get("lighting_integration", {})
    uncached_shots = [seg.shot for seg in segments if seg.start not in hits and seg.start not in base_hits]
    needs_pose_data = (
        any((s.get("body_fx") or {}).get("primary") == "joint_callout_leader" for s in uncached_shots)
        or any(
            l.get("type") == "subject_callout" and (l.get("content") or {}).get("track_mode", "pose") == "pose"
            for l in mg_layers
        )
        or bool(light_cfg.get("energy_arcs"))
    )
    needs_obj_data = (
        any(bool((s.get("camera") or {}).get("object_track")) for s in uncached_shots)
        or any(
            l.get("type") == "subject_callout" and (l.get("content") or {}).get("track_mode") == "object"
            for l in mg_layers
        )
    )
    run_pose = vfx_enabled and bool(pose_cfg.get("enabled")) and needs_pose_data
    run_obj = vfx_enabled and bool(obj_cfg.get("enabled")) and needs_obj_data
    run_lk_vel = any(bool((s.get("camera") or {}).get("punch_in_on_flow")) for s in uncached_shots)
    track_map: dict[str, dict[str, Any]] = {}

    if base_misses and (run_pose or run_obj or run_lk_vel):
        pose_tracker = None
        if run_pose:
            mpath = _resolve_path(pose_cfg.get("model_path") or "pose_landmarker_lite.task", base_dir)
            pose_tracker = PoseTracker(str(mpath))
            resources.callback(pose_tracker.close)
            engines_executed.append("mediapipe_pose_landmarker")
        obj_tracker = None
        obj_initialized = False
        if run_obj:
            obj_tracker = OpticalFlowTracker(smoothing_alpha=float(obj_cfg.get("smoothing_alpha", 0.30)))
            engines_executed.append("opencv_lk_optical_flow")
        elif run_lk_vel:
            engines_executed.append("opencv_lk_optical_flow")

        prev_flow_gray = None
        prev_flow_pts = None
        flow_vel_by_shot: dict[str, list[tuple[float, float]]] = {}

        for fidx in range(base_misses[-1] + 1):
            t_sec = fidx / fps
            shot = next((s for s in shots if s["timeline_start_s"] <= t_sec < s["timeline_end_s"]), shots[-1])
            s_dur = max(0.01, shot["timeline_end_s"] - shot["timeline_start_s"])
            prog = (t_sec - shot["timeline_start_s"]) / s_dur
            sp = shot.get("speed_profile", {})
            src_p = map_speed_ramp(prog, sp.get("mode", "constant"))
            src_t = shot["source_in_s"] + src_p * (shot["source_out_s"] - shot["source_in_s"])
            frame = src_cache.get_frame(shot["source_path"], src_t, w, h)
            frame = apply_camera_transform(frame, shot.get("camera"), prog, t_sec, local_t=t_sec - shot["timeline_start_s"])
            entry: dict[str, Any] = {}
            if pose_tracker is not None:
                entry.update(pose_tracker.track(frame, fps=fps))
            if obj_tracker is not None:
                o_start = float(obj_cfg.get("start_s", 0.0))
                o_end = float(obj_cfg.get("end_s", duration_s))
                if o_start <= t_sec <= o_end:
                    if not obj_initialized:
                        ix, iy = obj_cfg.get("init_xy_norm", [0.5, 0.5])
                        tp = obj_tracker.initialize(frame, (float(ix) * w, float(iy) * h))
                        obj_initialized = True
                    else:
                        tp = obj_tracker.update(frame)
                    entry["object_xy"] = [round(tp.x, 1), round(tp.y, 1)]
                    entry["object_conf"] = round(tp.confidence, 2)
            if run_lk_vel and (shot.get("camera") or {}).get("punch_in_on_flow"):
                small_g = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (320, 180), interpolation=cv2.INTER_AREA)
                lk_vel = 0.0
                if prev_flow_gray is not None and prev_flow_pts is not None and len(prev_flow_pts) >= 4:
                    nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev_flow_gray, small_g, prev_flow_pts, None, winSize=(15, 15), maxLevel=2)
                    if nxt is not None and st is not None:
                        good = st.ravel() == 1
                        if np.any(good):
                            disp = np.linalg.norm(nxt[good] - prev_flow_pts[good], axis=1)
                            lk_vel = float(np.percentile(disp, 80) * fps)
                prev_flow_gray = small_g
                prev_flow_pts = cv2.goodFeaturesToTrack(small_g, maxCorners=24, qualityLevel=0.05, minDistance=16)
                entry["lk_flow_vel"] = round(lk_vel, 2)
                flow_vel_by_shot.setdefault(shot["id"], []).append((prog, lk_vel))
            track_map[str(fidx)] = entry

        for shot in shots:
            vels = flow_vel_by_shot.get(shot["id"])
            if vels and len(vels) >= 4:
                # Ignore boundary frame jump (first frame) when finding peak motion velocity
                inner = vels[1:-1] if len(vels) > 4 else vels
                best_prog, _ = max(inner, key=lambda x: x[1])
                shot.setdefault("camera", {})["peak_punch_progress"] = round(float(max(0.15, min(0.85, best_prog))), 3)

        tracking_json_path.write_text(json.dumps(track_map), encoding="utf-8")

    # 2. Headless Edge/Chromium D3D11 WebGL2 + GSAP + Three.js Motion Graphics RGBA passes
    # Batch all uncached z-layer passes into ONE persistent browser launch per render!
    z_passes: dict[str, AlphaMovReader] = {}
    needed_z = sorted(graphics_indices)
    browser_passes = []
    graphics_paths = {}
    browser_launches = 0
    browser_fallback = False
    pixel_checks = [check for info in hits.values() for check in info.get("rendered_pixel_checks", [])]
    fallback_layers = {}
    closing_reference = None
    fallback_passes = set()

    if needed_z:
        configure_runtime_paths()
        node_exe = _resolve_node_exe()
        env = browser_subprocess_env(os.environ)
        env["LEAFRAY_NODE_MODULES"] = str(NODE_STACK_MODULES)
        env["LEAFRAY_FFMPEG_EXE"] = resolve_ffmpeg()
        env["LEAFRAY_EDITORIAL_PYTHON"] = sys.executable
        _layer_engine_map = {
            "webgl_fluid": "webgl_fluid_navier_stokes",
            "quarks_vfx": "three_quarks_particle_vfx",
            "spark_splat": "spark_gaussian_splatting",
            "anatomy_reveal": "isometric_anatomy_reveal",
            "teardown_cutaway": "teardown_cutaway_3d",
            "vector_math_diagram": "manim_motion_canvas_vector",
            "lottie_animation": "lottie_vector_playback",
            "lip_sync_overlay": "rhubarb_viseme_lip_sync",
            "art_style_overlay": "mg_styles_15_art_overlay",
        }
        for lyr in mg_layers:
            mapped = _layer_engine_map.get(lyr.get("type", ""))
            if mapped and mapped not in engines_executed:
                engines_executed.append(mapped)
        batch_jobs: list[dict[str, Any]] = []
        for z_layer in needed_z:
            # Letterbox is applied directly below. A non-foreground pass lets the
            # renderer reuse its transparent PNG for inactive foreground frames.
            pass_name = "leafray_foreground" if z_layer == "foreground_overlay" else z_layer
            pass_layers = [{**layer, "z_layer": pass_name} for layer in mg_layers if layer["z_layer"] == z_layer]
            last_needed = graphics_frames[z_layer][-1]
            pass_key = digest({
                "renderer_version": 2, "canvas": [w, h, fps], "design": design, "layers": pass_layers, "tracking": track_map,
            })
            mov_path = cache / f"graphics-{pass_key}.mov"
            graphics_paths[z_layer] = mov_path
            stamp = mov_path.with_suffix(".frames")
            if mov_path.is_file() and stamp.is_file() and int(stamp.read_text(encoding="ascii")) > last_needed:
                continue
            pass_comp = {
                **comp, "meta": {**meta, "duration_s": (last_needed + 1) / fps},
                "motion_graphics": {**comp["motion_graphics"], "layers": pass_layers},
            }
            pass_path = tmp_dir / f"mg_{z_layer}.json"
            pass_path.write_text(json.dumps(pass_comp), encoding="utf-8")
            pending_mov = tmp_dir / f"mg_{z_layer}.mov"
            batch_jobs.append({
                "z_layer": z_layer,
                "passName": pass_name,
                "compPath": str(pass_path),
                "zLayer": pass_name,
                "outMovPath": str(pending_mov),
                "pending_mov": pending_mov,
                "mov_path": mov_path,
                "stamp": stamp,
                "last_needed": last_needed,
                "trackingJsonPath": str(tracking_json_path) if (track_map and tracking_json_path.is_file()) else None,
            })

        if batch_jobs:
            batch_manifest = tmp_dir / "web_batch.json"
            batch_manifest.write_text(json.dumps({
                "skipEditorialCheck": bool("tokens" in design and "copy_glossary" in comp),
                "passes": [
                    {k: v for k, v in job.items() if k in ("compPath", "zLayer", "outMovPath", "trackingJsonPath") and v is not None}
                    for job in batch_jobs
                ],
            }), encoding="utf-8")
            proc = subprocess.run(
                [node_exe, str(WEB_RENDERER), "--batch", str(batch_manifest)],
                env=env, capture_output=True, text=True, timeout=600, **SAFE_SUBPROCESS_KWARGS
            )
            browser_launches = 1
            browser_fallback = "Browser fallback: local Chromium" in proc.stdout
            for job in batch_jobs:
                if proc.returncode != 0:
                    pass_layers = [layer for layer in mg_layers if layer["z_layer"] == job["z_layer"]]
                    if not all(layer["type"] in PLACED_TYPES | {"end_card", "monumental_behind"} for layer in pass_layers):
                        raise RuntimeError(f"web_renderer failed ({job['z_layer']}): {proc.stderr[:400]}")
                    fallback_passes.add(job["z_layer"])
                    for layer in pass_layers:
                        stats, fallback = verify_editorial_plate(None, layer, design, w, h, comp["creative_concept"])
                        fallback_layers[layer["id"]] = fallback
                        pixel_checks.append({"layer": layer["id"], "type": layer["type"],
                                             "frame": min(total_frames - 1, round(layer["start_s"] * fps)),
                                             **stats, "reason": "browser_render_failed"})
                        if layer["type"] == "end_card":
                            closing_reference = fallback
                    continue
                job["pending_mov"].replace(job["mov_path"])
                job["stamp"].write_text(str(job["last_needed"] + 1), encoding="ascii")
                z_layer = job["z_layer"]
                browser_passes.append(z_layer)
        # Sample the actual decoded alpha channel at each scheduled editorial hold.
        for z_layer in needed_z:
            if z_layer in fallback_passes:
                continue
            for layer in (l for l in mg_layers if l["z_layer"] == z_layer
                          and l["type"] in PLACED_TYPES | {"end_card", "monumental_behind"}):
                layer_frames = [frame for frame in graphics_frames[z_layer] if active(layer, frame, fps)]
                if not layer_frames:
                    continue
                midpoint = round((layer["start_s"] + layer["end_s"]) * fps * 0.5)
                frame = min(layer_frames, key=lambda candidate: abs(candidate - midpoint))
                end_card = layer["type"] == "end_card"
                samples = sorted({layer_frames[0], frame, layer_frames[-1]}) if end_card else [frame]
                probe = AlphaMovReader(str(graphics_paths[z_layer]), w, h, samples)
                measured = []
                content = layer.get("content") or {}
                copy = " ".join(str(content.get(name) or "") for name in
                                ("brand", "label", "headline", "lines", "name", "title", "text", "metric"))
                expected_chars = sum(char.isalnum() for char in copy)
                try:
                    for sample in samples:
                        ok, plate = probe.read()
                        end_card_cfg = (design.get("tokens") or {}).get("endCard") or {}
                        stats = rendered_pixel_stats(
                            plate if ok else None, end_card=end_card,
                            transparent_end_card=end_card and (end_card_cfg.get("plateMode") == "footage_hold"),
                            compact_card=layer["type"] in {"chapter_badge", "glass_card", "emphasis_card", "lower_third"},
                            expected_chars=expected_chars)
                        measured.append({"frame": sample, **stats})
                        if end_card and ok and sample == total_frames - 1:
                            closing_reference = plate
                finally:
                    probe.release()
                stats = {**next(item for item in measured if item["frame"] == frame),
                         "passed": all(item["passed"] for item in measured), "samples": measured}
                if not stats["passed"]:
                    checked, fallback = verify_editorial_plate(None, layer, design, w, h, comp["creative_concept"])
                    fallback_layers[layer["id"]] = fallback
                    stats["fallback"] = checked["fallback"]
                    if end_card:
                        closing_reference = fallback
                pixel_checks.append({"layer": layer["id"], "type": layer["type"], **stats})
        if browser_passes:
            engines_executed.extend(["chromium_d3d11_webgl2", "gsap_3", "threejs_webgl"])

    # Cache authorized insert plates once. The cache key includes the asset digest.
    meme_plates = {}
    freeze_frames = {}
    if choices.meme_mode != "off":
        for insert in meme_inserts:
            if insert.mode == "top_bar_caption":
                layer = {"type": "chapter_badge", "content": {"label": insert.caption_text,
                         "editorial_box": [max(0.02, insert.position[0] - 0.22),
                                           max(0.02, insert.position[1] - 0.05), 0.94, 0.18]}}
                meme_plates[insert.insert_id] = editorial_fallback_plate(
                    layer, design, w, h, comp["creative_concept"])
            elif insert.mode in ("green_screen", "cutaway"):
                source = Path(insert.asset_path).resolve()
                if insert.mode == "green_screen":
                    output = tmp_dir / f"meme-{file_digest(source)[:20]}-{insert.chromakey_hex[1:]}.mov"
                    subprocess.run([resolve_ffmpeg(), "-y", "-loglevel", "error", "-i", str(source),
                                    "-t", str(insert.duration_sec), "-vf",
                                    f"fps={fps},format=rgba,colorkey=0x{insert.chromakey_hex[1:]}:0.18:0.08",
                                    "-an", "-c:v", "qtrle", "-pix_fmt", "argb", str(output)],
                                   check=True, **SAFE_SUBPROCESS_KWARGS)
                    signature = stream_signature(output, resolve_ffprobe(), SAFE_SUBPROCESS_KWARGS)
                    count = int(signature["nb_frames"])
                    reader = AlphaMovReader(str(output), int(signature["width"]), int(signature["height"]),
                                            list(range(count)))
                    resources.callback(reader.release)
                    meme_plates[insert.insert_id] = reader
    # 3. Initialize VFX Segmenter (ONNX optional -> MediaPipe fallback), FaceTracker, and CinematicGrader
    segmenter = None
    matte_provider_name = "none"
    base_miss_set = set(base_misses)
    matte_frames = set()
    is_vfx_cinematic = str(meta.get("production_type") or "") == "vfx_cinematic"
    if vfx_enabled and vfx_cfg.get("segmentation"):
        if is_vfx_cinematic and (float(light_cfg.get("rim_light_boost", 0)) > 0.08 or float(light_cfg.get("atmospheric_particles", 0)) > 0.01):
            matte_frames.update(base_miss_set)
        for seg in segments:
            if seg.start not in hits and seg.start not in base_hits:
                bfx = seg.shot.get("body_fx") or {}
                pri_fx = str(bfx.get("primary") or "none")
                if pri_fx not in ("none", "joint_callout_leader"):
                    matte_frames.update(range(seg.start, seg.stop))
        matte_frames.update(f for f in graphics_indices.get("ground_plane", ()) if f in base_miss_set)
        matte_frames.update(f for f in graphics_indices.get("behind_subject", ()) if f in base_miss_set)
    if matte_frames:
        sc = vfx_cfg["segmentation"]
        seg_model = _resolve_path(sc.get("model_path") or "selfie_segmenter.tflite", base_dir)
        segmenter, matte_provider_name = create_matte_segmenter(
            str(seg_model),
            onnx_model_path=sc.get("onnx_model_path"),
            threshold=float(sc.get("threshold", 0.50)),
            temporal_alpha=float(sc.get("temporal_alpha", 0.70)),
            edge_feather_px=int(sc.get("edge_feather_px", 5)),
        )
        resources.callback(segmenter.close)
        engines_executed.append(matte_provider_name)

    face_tracker = None
    if base_misses and any((s.get("camera") or {}).get("face_track") for s in shots):
        face_model = _resolve_path("blaze_face_short_range.tflite", base_dir)
        if face_model.is_file():
            face_tracker = FaceTracker(str(face_model))
            resources.callback(face_tracker.close)
            engines_executed.append("mediapipe_face_detector")

    post_filtergraph = str((design.get("tokens") or {}).get("ffmpegFiltergraph") or "")
    end_card_cfg = (design.get("tokens") or {}).get("endCard") or {}
    footage_hold_active = end_card_cfg.get("plateMode") == "footage_hold"
    footage_hold_treatment = dict(end_card_cfg.get("footageHoldTreatment") or {})
    end_hold_state: dict[str, Any] = {"held_bgr": None, "start_fidx": None}

    effective_grade = dict(comp["color_grading"])
    if post_filtergraph:
        if effective_grade.get("preset") == "car_night_cinema" and "blend=all_mode=screen" in post_filtergraph:
            effective_grade["preset"] = "cinematic"
        effective_grade["film_grain"] = 0.0
        effective_grade["vignette_strength"] = 0.0
    grader = CinematicGrader(effective_grade, repo_root=REPO_ROOT)
    engines_executed.append("cinematic_filmic_grader")
    if post_filtergraph:
        engines_executed.append("ffmpeg_post_composite_film_finish")
    plane_cfg = vfx_cfg.get("perspective_plane", {})
    if vfx_enabled and plane_cfg.get("enabled"):
        engines_executed.append("perspective_homography_plane")

    # Native-overlay shots never enter the BGRA Python decoder. Preserve the
    # exact optical finishing pipeline for shots that require it.
    native_starts = set()
    native_frames = set()
    end_card_layers = [l for l in mg_layers if l.get("type") == "end_card"]
    for segment in segments:
        shot = segment.shot
        body = shot.get("body_fx") or {}
        primary, atmosphere = enforce_body_fx_cap(body.get("primary"), body.get("atmospheric"))
        grade = {**comp["color_grading"], **(shot.get("grade_override") or {})}
        if post_filtergraph:
            grade["film_grain"] = 0.0
            grade["vignette_strength"] = 0.0
        frame_range = set(range(segment.start, segment.stop))
        has_depth_layers = any(frame_range.intersection(graphics_indices.get(z, ()))
                               for z in ("ground_plane", "behind_subject"))
        overlaps_footage_hold_ec = footage_hold_active and any(
            ec["start_s"] < segment.stop / fps and ec["end_s"] > segment.start / fps
            for ec in end_card_layers
        )
        if (segment.start not in hits and segment.base_key and not meme_inserts and not fallback_layers
                and not overlaps_footage_hold_ec
                and primary == "none" and atmosphere == "none" and not frame_range.intersection(matte_frames)
                and not has_depth_layers and frame_range.intersection(graphics_indices.get("foreground_overlay", ()))
                and all(float(grade.get(key, 0.0)) <= limit for key, limit in
                        (("film_grain", 0.001), ("halation_strength", 0.01), ("vignette_strength", 0.01)))):
            native_starts.add(segment.start)
            native_frames.update(frame_range)
    for z_layer in needed_z:
        if z_layer in fallback_passes:
            continue
        frames = graphics_frames[z_layer]
        if z_layer == "foreground_overlay":
            frames = [frame for frame in frames if frame not in native_frames]
        if frames:
            z_passes[z_layer] = AlphaMovReader(str(graphics_paths[z_layer]), w, h, frames)
            resources.callback(z_passes[z_layer].release)

    def _apply_overlays_and_grain_last(
        frame_bgr: np.ndarray,
        fidx: int,
        t_sec: float,
        shot: dict[str, Any],
        fg_mask: Optional[np.ndarray],
        ambient_tint: float,
        *,
        allow_behind_subject: bool = True,
    ) -> np.ndarray:
        out_f = frame_bgr
        # Composite ground_plane (perspective-warped behind subject)
        if "ground_plane" in z_passes and fidx in graphics_indices.get("ground_plane", ()):
            ok_ov, ov = z_passes["ground_plane"].read()
            if ok_ov and ov is not None:
                if ov.shape[2] == 3:
                    ov = cv2.cvtColor(ov, cv2.COLOR_BGR2BGRA)
                if plane_cfg.get("enabled") and plane_cfg.get("dst_quad_norm"):
                    ov = warp_perspective_overlay(ov, plane_cfg["dst_quad_norm"], w, h)
                out_f = composite_rgba_over_bgr(
                    out_f, ov,
                    opacity=float(plane_cfg.get("opacity", 0.68)),
                    ambient_tint_strength=ambient_tint,
                    behind_mask=fg_mask,
                )

        # Composite behind_subject monumental typography (fallback to foreground if matte unstable)
        if "behind_subject" in z_passes and fidx in graphics_indices.get("behind_subject", ()):
            ok_ov, ov = z_passes["behind_subject"].read()
            if ok_ov and ov is not None:
                if ov.shape[2] == 3:
                    ov = cv2.cvtColor(ov, cv2.COLOR_BGR2BGRA)
                out_f = composite_rgba_over_bgr(
                    out_f, ov,
                    opacity=0.94,
                    ambient_tint_strength=ambient_tint * 0.85,
                    behind_mask=fg_mask if allow_behind_subject else None,
                    contact_shadow_strength=float(light_cfg.get("contact_shadow_strength", 0.55)) if allow_behind_subject else 0.0,
                )

        # The closing plate holds over a darkened/desaturated/blurred final hero frame (or flat matte plate).
        active_end_card = next(
            (layer for layer in mg_layers if layer.get("type") == "end_card" and active(layer, fidx, fps)),
            None,
        )
        if active_end_card is not None and footage_hold_active:
            if end_hold_state["held_bgr"] is None:
                end_hold_state["held_bgr"] = _apply_footage_hold_bgr(out_f, footage_hold_treatment)
                end_hold_state["start_fidx"] = fidx
            elapsed = max(0, fidx - int(end_hold_state["start_fidx"]))
            blend_p = min(1.0, (elapsed + 1) / 6.0)
            if blend_p < 1.0:
                out_f = cv2.addWeighted(out_f, 1.0 - blend_p, end_hold_state["held_bgr"], blend_p, 0)
            else:
                out_f = end_hold_state["held_bgr"].copy()
        # Composite foreground_overlay
        if "foreground_overlay" in z_passes and fidx in graphics_indices.get("foreground_overlay", ()):
            ok_ov, ov = z_passes["foreground_overlay"].read()
            if ok_ov and ov is not None:
                if ov.shape[2] == 3:
                    ov = cv2.cvtColor(ov, cv2.COLOR_BGR2BGRA)
                out_f = composite_rgba_over_bgr(out_f, ov, opacity=1.0)

        for layer in mg_layers:
            if active_end_card and layer["type"] != "end_card":
                continue
            if layer["id"] in fallback_layers and active(layer, fidx, fps):
                out_f = composite_rgba_over_bgr(out_f, fallback_layers[layer["id"]])

        for insert in meme_inserts if choices.meme_mode != "off" else ():
            if not insert.start_sec <= t_sec < insert.start_sec + insert.duration_sec or active_end_card:
                continue
            if insert.mode == "top_bar_caption":
                out_f = composite_rgba_over_bgr(out_f, meme_plates[insert.insert_id])
            elif insert.mode == "cutaway":
                out_f = src_cache.get_frame(insert.asset_path, t_sec - insert.start_sec, w, h)
            elif insert.mode == "freeze_zoom":
                if insert.insert_id not in freeze_frames:
                    freeze_frames[insert.insert_id] = out_f.copy()
                still = freeze_frames[insert.insert_id]
                zoom = max(1.0, insert.scale)
                crop_w, crop_h = round(w / zoom), round(h / zoom)
                x = round((w - crop_w) * insert.position[0])
                y = round((h - crop_h) * insert.position[1])
                out_f = cv2.resize(still[y:y + crop_h, x:x + crop_w], (w, h), interpolation=cv2.INTER_CUBIC)
            elif insert.mode == "green_screen":
                reader = meme_plates[insert.insert_id]
                ok, plate = reader.read()
                if ok:
                    scale = min(w / plate.shape[1], h / plate.shape[0]) * min(1.0, insert.scale)
                    pw, ph = max(1, round(plate.shape[1] * scale)), max(1, round(plate.shape[0] * scale))
                    canvas = np.zeros((h, w, 4), dtype=np.uint8)
                    x, y = round((w - pw) * insert.position[0]), round((h - ph) * insert.position[1])
                    canvas[y:y+ph, x:x+pw] = cv2.resize(plate, (pw, ph), interpolation=cv2.INTER_AREA)
                    out_f = composite_rgba_over_bgr(out_f, canvas)

        # Grain-last optical unification pass AFTER graphics & VFX compositing
        out_f = grader.finish_frame(out_f, override=shot.get("grade_override"), frame_idx=fidx)
        if bar_height:
            out_f[:bar_height, :] = (6, 5, 5)
            out_f[-bar_height:, :] = (6, 5, 5)
        return out_f

    # 4. Encode independent shot runs. Keep the pre-grade boundary frame for
    # transitions and restore the face tracker's smoothing state on a cache hit.
    silent_mp4 = str(tmp_dir / "video_silent.mp4")
    engines_executed.append(encoder_used)
    prev_shot_frame = None
    entries = []
    vfx_body_rows: list[dict[str, Any]] = []
    grain_last_enabled = float(comp["color_grading"].get("film_grain", 0.0)) > 0.001 or ("noise=" in post_filtergraph)

    for segment in segments:
        stem = cache / segment.key
        video_path = stem.with_suffix(".mp4")
        tail_path = stem.with_suffix(".npy")
        info_path = stem.with_suffix(".json")
        shot = segment.shot
        bfx = shot.get("body_fx") or {}
        pri_fx, atm_fx = enforce_body_fx_cap(bfx.get("primary"), bfx.get("atmospheric"))
        g_ov = shot.get("grade_override") or {}
        cam_cfg = shot.get("camera") or {}
        native_4k_roi_used = bool(int(cam_cfg.get("source_width") or w) > w and float(cam_cfg.get("effective_max_zoom", 1.0)) > 1.15)

        info = hits.get(segment.start)
        if info is not None:
            prev_shot_frame = np.load(tail_path, allow_pickle=False)
            if misses and segment.stop <= misses[-1]:
                grade = {**comp["color_grading"], **g_ov}
                grain = float(grade.get("film_grain", 0.0))
                if grain > 0.001:
                    grader._get_grain_u8(h, w, grain, segment.start)
            if face_tracker is not None:
                face_xy = info["face_center"]
                face_tracker._smooth_xy = tuple(face_xy) if face_xy is not None else None
            entries.append((video_path, info["stream"]))
            vfx_body_rows.append({
                "shot_id": str(shot.get("id") or ""),
                "pose_peak_window_s": bfx.get("pose_peak_window_s"),
                "body_fx_primary": pri_fx,
                "body_fx_atmospheric": atm_fx,
                "matte_provider": info.get("matte_provider", "cached"),
                "matte_confidence": info.get("matte_confidence"),
                "matte_temporal_iou": info.get("matte_temporal_iou"),
                "matte_fallback_reason": info.get("matte_fallback_reason"),
                "wb_anchor_shot_id": g_ov.get("wb_anchor_shot_id"),
                "exposure_gain": g_ov.get("exposure_gain", 1.0),
                "wb_delta_ab": g_ov.get("wb_delta_ab", [0.0, 0.0]),
                "native_4k_roi_used": native_4k_roi_used,
                "grain_last_applied": grain_last_enabled,
                "base_stem_cache_hit": True,
                "final_segment_cache_hit": True,
            })
            continue

        native_overlay = segment.start in native_starts

        # Fast-path when base_stem_key hits (only overlays/tokens/copy/grain changed -> skip MediaPipe & base grade!)
        base_info = base_hits.get(segment.start)
        if base_info is not None:
            b_stem = cache / f"base-{segment.base_key}"
            b_video = b_stem.with_suffix(".mkv")
            b_tail = b_stem.with_suffix(".npy")
            b_mask_path = cache / f"base-{segment.base_key}_mask.mkv"
            cap_base = cv2.VideoCapture(str(b_video))
            cap_mask = cv2.VideoCapture(str(b_mask_path)) if b_mask_path.is_file() else None
            prev_shot_frame = np.load(b_tail, allow_pickle=False)
            if face_tracker is not None:
                face_xy = base_info.get("face_center")
                face_tracker._smooth_xy = tuple(face_xy) if face_xy is not None else None
            pending_video = stem.with_suffix(".pending.mp4")
            try:
                if native_overlay:
                    cap_base.release()
                    _native_overlay_encode(b_video, graphics_paths["foreground_overlay"], pending_video,
                                           segment.start, segment.stop, fps, encoder_used, bar_height,
                                           post_filtergraph=post_filtergraph)
                    engines_executed.append("ffmpeg_native_overlay")
                else:
                    with _video_encoder(pending_video, w, h, fps, encoder_used, post_filtergraph=post_filtergraph) as video_pipe:
                        for fidx in range(segment.start, segment.stop):
                            ok_b, base_frame = cap_base.read()
                            if not ok_b or base_frame is None:
                                base_frame = np.zeros((h, w, 3), dtype=np.uint8)
                            fg_mask = None
                            if cap_mask is not None:
                                ok_m, m_img = cap_mask.read()
                                if ok_m and m_img is not None:
                                    fg_mask = (m_img[:, :, 0] if m_img.ndim == 3 else m_img).astype(np.float32) / 255.0
                            frame = _apply_overlays_and_grain_last(
                                base_frame, fidx, fidx / fps, shot, fg_mask,
                                float(light_cfg.get("ambient_tint_strength", 0.35)),
                                allow_behind_subject=bool(base_info.get("matte_stable", True)),
                            )
                            video_pipe.write(frame.tobytes())
            finally:
                cap_base.release()
                if cap_mask is not None:
                    cap_mask.release()

            stream = stream_signature(pending_video, resolve_ffprobe(), SAFE_SUBPROCESS_KWARGS)
            if int(stream["nb_frames"]) != segment.stop - segment.start:
                raise RuntimeError("FFmpeg segment frame count mismatch")
            pending_video.replace(video_path)
            np.save(tail_path, prev_shot_frame, allow_pickle=False)
            pending_info = stem.with_suffix(".pending.json")
            seg_meta = {
                "stream": stream,
                "face_center": base_info.get("face_center"),
                "matte_provider": base_info.get("matte_provider", "cached"),
                "matte_confidence": base_info.get("matte_confidence"),
                "matte_temporal_iou": base_info.get("matte_temporal_iou"),
                "matte_fallback_reason": base_info.get("matte_fallback_reason"),
                "rendered_pixel_checks": [check for check in pixel_checks if segment.start <= check["frame"] < segment.stop],
            }
            pending_info.write_text(json.dumps(seg_meta), encoding="utf-8")
            pending_info.replace(info_path)
            entries.append((video_path, stream))
            vfx_body_rows.append({
                "shot_id": str(shot.get("id") or ""),
                "pose_peak_window_s": bfx.get("pose_peak_window_s"),
                "body_fx_primary": pri_fx,
                "body_fx_atmospheric": atm_fx,
                "matte_provider": seg_meta["matte_provider"],
                "matte_confidence": seg_meta["matte_confidence"],
                "matte_temporal_iou": seg_meta["matte_temporal_iou"],
                "matte_fallback_reason": seg_meta["matte_fallback_reason"],
                "wb_anchor_shot_id": g_ov.get("wb_anchor_shot_id"),
                "exposure_gain": g_ov.get("exposure_gain", 1.0),
                "wb_delta_ab": g_ov.get("wb_delta_ab", [0.0, 0.0]),
                "native_4k_roi_used": native_4k_roi_used,
                "grain_last_applied": grain_last_enabled,
                "base_stem_cache_hit": True,
                "final_segment_cache_hit": False,
            })
            continue

        # Full render pass (base_key miss)
        previous_matte = False
        segment_engines = []
        pivot_smoother = OneEuroFilter2D(min_cutoff=1.0, beta=0.02, d_cutoff=1.0)
        joint_smoother = OneEuroFilter2D(min_cutoff=1.2, beta=0.03, d_cutoff=1.0)
        ghost_buf = GhostMotionTrailBuffer(max_len=3)
        pw_range = bfx.get("pose_peak_window_s")
        freeze_pop = FreezeCutoutPopState(float(bfx.get("peak_t_local_s", 0.5)), duration_s=0.55) if pri_fx == "freeze_cutout_pop" else None
        shot_matte_scores: list[dict[str, float]] = []
        prev_raw_mask: Optional[np.ndarray] = None
        seg_has_mask = any(fidx in matte_frames for fidx in range(segment.start, segment.stop))

        b_stem = cache / f"base-{segment.base_key}" if segment.base_key else None
        base_pending = b_stem.with_suffix(".pending.mkv") if b_stem else None
        mask_pending = (cache / f"base-{segment.base_key}_mask.pending.mkv") if (b_stem and seg_has_mask) else None
        pending_video = stem.with_suffix(".pending.mp4")

        with ExitStack() as seg_stack:
            native_overlay = native_overlay and base_pending is not None
            video_pipe = (None if native_overlay else
                          seg_stack.enter_context(_video_encoder(pending_video, w, h, fps, encoder_used,
                                                                 post_filtergraph=post_filtergraph)))
            base_pipe = seg_stack.enter_context(_ffv1_encoder(base_pending, w, h, fps, pix_fmt="bgr24")) if base_pending else None
            mask_pipe = seg_stack.enter_context(_ffv1_encoder(mask_pending, w, h, fps, pix_fmt="gray")) if mask_pending else None

            for fidx in range(segment.start, segment.stop):
                t_sec = fidx / fps
                s_dur = max(0.01, shot["timeline_end_s"] - shot["timeline_start_s"])
                local_t = t_sec - shot["timeline_start_s"]
                prog = max(0.0, min(1.0, local_t / s_dur))

                if segmenter is not None and fidx in matte_frames and not previous_matte:
                    segmenter.reset_temporal()
                    prev_raw_mask = None

                sp = shot.get("speed_profile", {})
                src_p = map_speed_ramp(prog, sp.get("mode", "constant"))
                src_t = shot["source_in_s"] + src_p * (shot["source_out_s"] - shot["source_in_s"])
                use_native_4k = int(cam_cfg.get("source_width") or w) > w and float(cam_cfg.get("effective_max_zoom", 1.0)) > 1.05
                raw_frame = src_cache.get_frame(shot["source_path"], src_t, w, h, allow_oversample=use_native_4k)

                face_xy = face_tracker.get_face_center_norm(raw_frame) if (face_tracker and cam_cfg.get("face_track")) else None
                obj_xy_norm = None
                tr_cur = track_map.get(str(fidx))
                if cam_cfg.get("object_track") and tr_cur and tr_cur.get("object_xy"):
                    obj_xy_norm = (tr_cur["object_xy"][0] / w, tr_cur["object_xy"][1] / h)
                if face_xy is not None:
                    face_xy = pivot_smoother.filter(face_xy[0], face_xy[1], local_t)
                elif obj_xy_norm is not None:
                    obj_xy_norm = pivot_smoother.filter(obj_xy_norm[0], obj_xy_norm[1], local_t)

                frame = apply_camera_transform(
                    raw_frame, cam_cfg, prog, t_sec, local_t=local_t,
                    face_xy=face_xy, object_xy_norm=obj_xy_norm, out_size=(w, h),
                )

                # Motivated transition in
                tr = shot.get("transition_in") or {}
                tr_type = tr.get("type", "cut")
                tr_dur = float(tr.get("duration_s", 0.0))
                if tr_dur > 0.0 and local_t < tr_dur:
                    tp = max(0.0, min(1.0, local_t / tr_dur))
                    if tr_type == "fade_from_black":
                        frame = (frame.astype(np.float32) * ease_val(tp, "out_quart")).astype(np.uint8)
                    elif tr_type == "cross_dissolve" and prev_shot_frame is not None:
                        a = ease_val(tp, "in_out_cubic")
                        frame = cv2.addWeighted(prev_shot_frame, 1.0 - a, frame, a, 0)
                    elif tr_type == "whip_pan_blur":
                        angle_deg = float(tr.get("direction_deg", tr.get("angle_deg", 0.0)))
                        frame = apply_whip_pan_blur_bgr(prev_shot_frame, frame, tp, angle_deg=angle_deg)
                    elif tr_type == "whip_blur":
                        blur_amt = (1.0 - tp) * 28.0
                        frame = apply_directional_motion_blur(frame, blur_amt, angle_deg=float(tr.get("direction_deg", tr.get("angle_deg", 0.0))))
                        if prev_shot_frame is not None and tp < 0.45:
                            a = tp / 0.45
                            frame = cv2.addWeighted(apply_directional_motion_blur(prev_shot_frame, 22.0), 1.0 - a, frame, a, 0)
                    elif tr_type == "directional_luma_wipe":
                        decay_f = max(4, min(8, int(round(tr_dur * fps))))
                        frame = apply_directional_luma_wipe_bgr(
                            prev_shot_frame, frame, tp,
                            angle_deg=float(tr.get("direction_deg", tr.get("angle_deg", 12.0))),
                            decay_frames=decay_f,
                        )
                    elif tr_type == "film_halation_glow":
                        decay_f = max(4, min(8, int(round(tr_dur * fps))))
                        frame = apply_film_halation_glow_bgr(prev_shot_frame, frame, tp, decay_frames=decay_f)
                    elif tr_type == "beat_flash_zoom":
                        frame = apply_beat_flash_zoom_bgr(prev_shot_frame, frame, tp)
                    elif tr_type == "light_sweep":
                        flash = math.sin(tp * math.pi) ** 1.6
                        warm = np.zeros_like(frame, dtype=np.float32)
                        warm[:, :, 2] = 255.0 * flash * 0.52
                        warm[:, :, 1] = 195.0 * flash * 0.42
                        warm[:, :, 0] = 95.0 * flash * 0.25
                        base = cv2.addWeighted(prev_shot_frame, 1.0 - tp * 2.0, frame, tp * 2.0, 0) if (prev_shot_frame is not None and tp < 0.5) else frame
                        frame = np.clip(base.astype(np.float32) + warm, 0, 255).astype(np.uint8)
                    elif tr_type == "angled_mask_wipe" and prev_shot_frame is not None:
                        frame = apply_angled_mask_wipe_bgr(prev_shot_frame, frame, tp, angle_deg=float(tr.get("angle_deg", 18.0)))
                    elif tr_type == "liquid_glsl" and prev_shot_frame is not None:
                        yy, xx = np.mgrid[0:h:4, 0:w:4].astype(np.float32)
                        wave = 0.08 * np.sin((yy / h) * 7.2 + tp * 4.5) + 0.04 * np.cos((yy / h) * 14.5 - tp * 6.0)
                        front = (xx / w) + wave
                        thresh = -0.22 + tp * 1.44
                        mask_s = np.clip((front - (thresh - 0.04)) / 0.08, 0.0, 1.0)
                        mask = cv2.resize(mask_s, (w, h), interpolation=cv2.INTER_LINEAR)[:, :, None]
                        rim = 4.0 * mask * (1.0 - mask) * 0.28
                        frame = np.clip(frame.astype(np.float32) * (1.0 - mask) + prev_shot_frame.astype(np.float32) * mask + rim * np.array([105, 195, 255]), 0, 255).astype(np.uint8)
                    elif tr_type == "luma_wipe" and prev_shot_frame is not None:
                        cut_x = int(ease_val(tp, "in_out_cubic") * w)
                        mixed = prev_shot_frame.copy()
                        mixed[:, :cut_x] = frame[:, :cut_x]
                        frame = mixed

                prev_shot_frame = frame.copy()

                # Segmentation matte + confidence scoring
                previous_matte = fidx in matte_frames
                fg_mask = segmenter.get_mask(frame) if (segmenter is not None and previous_matte) else None
                if fg_mask is not None:
                    shot_matte_scores.append(score_matte_frame(fg_mask, frame, prev_raw_mask))
                    prev_raw_mask = fg_mask

                # Bounded impact decay envelope for shockwaves & chromatic split
                shot_vfx = shot.get("vfx_effects") or {}
                shock_at = shot_vfx.get("shockwave_at_local_s")
                if shock_at is not None:
                    env = impact_decay_envelope(local_t, float(shock_at), duration_s=0.35)
                    if env > 0.0:
                        dt_s = local_t - float(shock_at)
                        frame = apply_shockwave_displacement_bgr(frame, dt_s / 0.35, amplitude_px=16.0 * env)
                        ca_px = float(shot_vfx.get("chromatic_aberration_px", 3.5)) * env
                        if ca_px >= 0.8:
                            frame = apply_chromatic_aberration_bgr(frame, ca_px)
                        if "vfx_shockwave" not in segment_engines:
                            segment_engines.append("vfx_shockwave")

                # Base color grade (WB/exposure + curve + sat + LUT + skin protection; grain/halation deferred!)
                frame = grader.grade_frame(frame, override=shot.get("grade_override"), frame_idx=fidx, defer_finishing_pass=True)

                # Optional Depth-Anything-V2 2.5D parallax + bokeh (strictly gated on depth enablement)
                depth_bokeh = float(light_cfg.get("depth_bokeh", 0.0))
                if vfx_enabled and (vfx_cfg.get("enable_depth_parallax") or depth_bokeh > 0.02):
                    from .depth_fx import DepthAnythingEstimator, apply_depth_bokeh_and_parallax_bgr

                    if not hasattr(resources, "_depth_estimator"):
                        resources._depth_estimator = DepthAnythingEstimator()
                        resources.callback(resources._depth_estimator.close)
                    d_norm = resources._depth_estimator.estimate_depth(frame, infer_size=280)
                    frame = apply_depth_bokeh_and_parallax_bgr(
                        frame, d_norm,
                        bokeh_strength=max(0.22, depth_bokeh),
                        parallax_px=5.0 if vfx_cfg.get("enable_depth_parallax") else 0.0,
                        phase=prog * math.pi,
                    )
                    if "depth_anything_v2_25d" not in segment_engines:
                        segment_engines.append("depth_anything_v2_25d")

                # Sample real highlight/shadow ambient colors from graded shot
                ambient = sample_ambient_colors(frame)

                # Restrained Atmospheric Layer (max 1)
                if atm_fx == "volumetric_shafts" or float(shot_vfx.get("volumetric_shafts", 0.0)) > 0.01:
                    vol_str = float(shot_vfx.get("volumetric_shafts", light_cfg.get("volumetric_shafts", 0.0)))
                    if vol_str > 0.01:
                        lp = shot_vfx.get("light_pos_norm", [0.72, 0.16])
                        hi_c = tuple(c / 255.0 for c in ambient["highlight_bgr"])
                        frame = apply_volumetric_light_shafts_bgr(frame, (float(lp[0]), float(lp[1])), color_bgr=hi_c, intensity=vol_str)
                        if "vfx_volumetric_shafts" not in segment_engines:
                            segment_engines.append("vfx_volumetric_shafts")
                elif atm_fx == "anamorphic_streak" or float(shot_vfx.get("anamorphic_streak", 0.0)) > 0.01:
                    ana_str = float(shot_vfx.get("anamorphic_streak", light_cfg.get("anamorphic_streak", 0.0)))
                    if ana_str > 0.01:
                        hi_c = tuple(c / 255.0 for c in ambient["highlight_bgr"])
                        frame = apply_anamorphic_streak_bgr(frame, intensity=ana_str, streak_bgr=hi_c)
                        if "vfx_anamorphic_streak" not in segment_engines:
                            segment_engines.append("vfx_anamorphic_streak")
                elif atm_fx == "atmospheric_particles":
                    part_str = float(light_cfg.get("atmospheric_particles", 0.0)) if vfx_enabled else 0.0
                    if part_str > 0.01:
                        hi_u8 = tuple(int(max(60, min(255, c))) for c in ambient["highlight_bgr"])
                        p_ov = render_atmospheric_particles_bgra(t_sec, w, h, count=48, color_bgr=hi_u8)
                        frame = composite_rgba_over_bgr(frame, p_ov, opacity=part_str, behind_mask=fg_mask)
                        if "vfx_atmospheric_particles" not in segment_engines:
                            segment_engines.append("vfx_atmospheric_particles")

                # Restrained Primary Body FX (max 1 per shot)
                in_peak_burst = (
                    isinstance(pw_range, (list, tuple)) and len(pw_range) == 2
                    and float(pw_range[0]) <= t_sec <= float(pw_range[1])
                )
                if pri_fx == "key_light_rim_wrap" and fg_mask is not None:
                    frame = apply_key_light_rim_wrap_bgr(frame, fg_mask, strength=max(0.25, float(light_cfg.get("rim_light_boost", 0.35))), color_bgr=ambient["highlight_bgr"])
                elif pri_fx == "ghost_motion_trail" and fg_mask is not None:
                    frame = ghost_buf.apply(frame, fg_mask, in_burst=in_peak_burst)
                elif pri_fx == "contour_outline" and fg_mask is not None:
                    frame = apply_contour_outline_bgr(frame, fg_mask, thickness_px=2.0, color_bgr=ambient["highlight_bgr"])
                elif pri_fx == "subject_spotlight" and fg_mask is not None:
                    frame = apply_subject_spotlight_bgr(frame, fg_mask, dip_ev=-0.42, desat=0.16)
                elif pri_fx == "joint_callout_leader":
                    j_name = str(bfx.get("callout_joint") or "right_wrist")
                    j_pt = ((tr_cur or {}).get("joints_norm") or {}).get(j_name) if tr_cur else None
                    if j_pt:
                        frame = apply_joint_callout_leader_bgr(
                            frame, (float(j_pt[0]), float(j_pt[1])),
                            str(bfx.get("label") or "PEAK"), str(bfx.get("stat_text") or "ACTIVE"),
                            smoother=joint_smoother, t_s=local_t,
                        )
                elif pri_fx == "freeze_cutout_pop" and freeze_pop is not None and fg_mask is not None:
                    frame = freeze_pop.apply(frame, fg_mask, local_t)
                elif fg_mask is not None:
                    rim_boost = float(light_cfg.get("rim_light_boost", 0.0)) if vfx_enabled else 0.0
                    if rim_boost > 0.08:
                        frame = apply_key_light_rim_wrap_bgr(frame, fg_mask, strength=rim_boost * 0.65, color_bgr=ambient["highlight_bgr"])

                # Optional Pose-linked energy arcs
                for arc in (light_cfg.get("energy_arcs") or []):
                    if arc.get("start_s", 0) <= t_sec <= arc.get("end_s", 0) and tr_cur and tr_cur.get("detected"):
                        joints = tr_cur.get("joints", {})
                        ja = joints.get(arc.get("joint_a", "left_wrist"))
                        jb = joints.get(arc.get("joint_b", "right_wrist"))
                        if ja and jb:
                            arc_ov = render_energy_arc_bgra(t_sec, w, h, (ja[0], ja[1]), (jb[0], jb[1]), intensity=float(arc.get("intensity", 0.65)))
                            frame = composite_rgba_over_bgr(frame, arc_ov, opacity=0.85)
                            if "vfx_energy_arcs" not in segment_engines:
                                segment_engines.append("vfx_energy_arcs")

                # Persist lossless base-stem frame BEFORE WebGL2 overlays & grain-last finishing!
                if base_pipe is not None:
                    base_pipe.write(frame.tobytes())
                if mask_pipe is not None:
                    m_u8 = np.clip((fg_mask if fg_mask is not None else np.zeros((h, w), dtype=np.float32)) * 255.0, 0, 255).astype(np.uint8)
                    mask_pipe.write(m_u8.tobytes())

                # Evaluate provisional matte stability on the shot so far (or preflight)
                if video_pipe is not None:
                    frame = _apply_overlays_and_grain_last(
                        frame, fidx, t_sec, shot, fg_mask,
                        float(light_cfg.get("ambient_tint_strength", 0.35)),
                        allow_behind_subject=True,
                    )
                    video_pipe.write(frame.tobytes())

        if native_overlay:
            _native_overlay_encode(base_pending, graphics_paths["foreground_overlay"], pending_video,
                                   segment.start, segment.stop, fps, encoder_used, bar_height,
                                   post_filtergraph=post_filtergraph)
            engines_executed.append("ffmpeg_native_overlay")
        stream = stream_signature(pending_video, resolve_ffprobe(), SAFE_SUBPROCESS_KWARGS)
        if int(stream["nb_frames"]) != segment.stop - segment.start:
            raise RuntimeError("FFmpeg segment frame count mismatch")
        pending_video.replace(video_path)
        np.save(tail_path, prev_shot_frame, allow_pickle=False)

        matte_eval = evaluate_matte_stability(shot_matte_scores) if shot_matte_scores else {
            "stable": True, "matte_confidence": None, "matte_temporal_iou": None, "matte_fallback_reason": None,
        }
        if b_stem is not None and base_pending is not None and base_pending.is_file():
            base_pending.replace(b_stem.with_suffix(".mkv"))
            if mask_pending is not None and mask_pending.is_file():
                mask_pending.replace(cache / f"base-{segment.base_key}_mask.mkv")
            np.save(b_stem.with_suffix(".npy"), prev_shot_frame, allow_pickle=False)
            b_info_tmp = b_stem.with_suffix(".pending.json")
            b_info_tmp.write_text(json.dumps({
                "face_center": face_tracker._smooth_xy if face_tracker else None,
                "matte_provider": matte_provider_name,
                "matte_confidence": matte_eval["matte_confidence"],
                "matte_temporal_iou": matte_eval["matte_temporal_iou"],
                "matte_fallback_reason": matte_eval["matte_fallback_reason"],
                "matte_stable": matte_eval["stable"],
            }), encoding="utf-8")
            b_info_tmp.replace(b_stem.with_suffix(".json"))

        pending_info = stem.with_suffix(".pending.json")
        pending_info.write_text(json.dumps({
            "stream": stream,
            "face_center": face_tracker._smooth_xy if face_tracker else None,
            "matte_provider": matte_provider_name,
            "matte_confidence": matte_eval["matte_confidence"],
            "matte_temporal_iou": matte_eval["matte_temporal_iou"],
            "matte_fallback_reason": matte_eval["matte_fallback_reason"],
            "rendered_pixel_checks": [check for check in pixel_checks if segment.start <= check["frame"] < segment.stop],
        }), encoding="utf-8")
        pending_info.replace(info_path)
        entries.append((video_path, stream))
        engines_executed.extend(segment_engines)
        vfx_body_rows.append({
            "shot_id": str(shot.get("id") or ""),
            "pose_peak_window_s": bfx.get("pose_peak_window_s"),
            "body_fx_primary": pri_fx,
            "body_fx_atmospheric": atm_fx,
            "matte_provider": matte_provider_name,
            "matte_confidence": matte_eval["matte_confidence"],
            "matte_temporal_iou": matte_eval["matte_temporal_iou"],
            "matte_fallback_reason": matte_eval["matte_fallback_reason"],
            "wb_anchor_shot_id": g_ov.get("wb_anchor_shot_id"),
            "exposure_gain": g_ov.get("exposure_gain", 1.0),
            "wb_delta_ab": g_ov.get("wb_delta_ab", [0.0, 0.0]),
            "native_4k_roi_used": native_4k_roi_used,
            "grain_last_applied": grain_last_enabled,
            "base_stem_cache_hit": False,
            "final_segment_cache_hit": False,
        })
    resources.close()

    vfx_report_path = tmp_dir / "vfx_body_report.json"
    vfx_report_path.write_text(json.dumps({
        "version": str(meta.get("version") or ""),
        "shots": vfx_body_rows,
    }, indent=2), encoding="utf-8")

    concat_segments(
        cache, entries, Path(silent_mp4), width=w, height=h, fps=fps,
        ffmpeg=resolve_ffmpeg(), kwargs=SAFE_SUBPROCESS_KWARGS,
    )

    # 5. Audio pipeline: J-cut / L-cut source audio + music/SFX/ducking + EBU R128 mastering
    dialogue_tracks: list[dict[str, Any]] = []
    for idx, shot in enumerate(shots):
        ao = shot.get("audio_offset") or {}
        if ao.get("keep_source_audio"):
            j_lead = max(0.0, min(float(ao.get("j_cut_lead_s", 0.0)),
                                   float(shot["source_in_s"]), float(shot["timeline_start_s"])))
            l_trail = max(0.0, float(ao.get("l_cut_trail_s", 0.0)))
            src_in = max(0.0, shot["source_in_s"] - j_lead)
            src_out = shot["source_out_s"] + l_trail
            tl_start = max(0.0, shot["timeline_start_s"] - j_lead)
            wav_p = str(tmp_dir / f"src_audio_{idx}.wav")
            _extract_shot_audio(shot["source_path"], src_in, src_out, wav_p, base_dir=base_dir,
                                fade_in=min(j_lead, 0.30), fade_out=min(l_trail, 0.30))
            dialogue_tracks.append({
                "wav_path": wav_p,
                "timeline_start_s": tl_start,
                "gain_db": float(ao.get("source_audio_gain_db", 0.0)),
            })

    master_wav = str(tmp_dir / "master_audio.wav")
    audio_config = dict(comp["audio_design"])
    audio_config.update(template_id=meta.get("template_id", ""), production_type=meta.get("production_type", ""))
    if "creative_choices" in comp or audio_events:
        audio_config["creative_choices"] = choices.to_dict()
        audio_config["audio_events"] = [event.to_dict() for event in audio_events]
        audio_config["cut_timestamps"] = [float(shot["timeline_start_s"]) for shot in shots[1:]]
        audio_config["beat_timestamps"] = comp.get("beat_timestamps", [])
        audio_config["shots"] = shots
        audio_config["layers"] = mg_layers
        audio_config["meme_inserts"] = [insert.to_dict() for insert in meme_inserts]
        if choices.music_bed_mode == "off":
            audio_config["music_bed"] = {**audio_config.get("music_bed", {}),
                                         "style": "none", "external_audio_path": ""}
        elif choices.music_bed_mode == "custom":
            music = Path(choices.custom_music_path).resolve()
            if not music.is_relative_to(Path(r"D:\LeafRayData").resolve()) or not music.is_file():
                raise ValueError("Custom music must be a local LeafRayData file")
        if choices.sfx_pack == "off":
            audio_config["sfx_cues"] = []
    audio_mix_report = {}
    render_master_audio(audio_config, duration_s, dialogue_tracks, master_wav, mix_report=audio_mix_report)
    (tmp_dir / "audio_mix_report.json").write_text(json.dumps(audio_mix_report, indent=2), encoding="utf-8")
    engines_executed.append("sound_engine_r128")

    # 6. Final mux (H.264 + AAC 192kbps + faststart)
    subprocess.run(
        [
            resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
            "-i", silent_mp4, "-i", master_wav,
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart",
            str(out_mp4),
        ],
        check=True,
        **SAFE_SUBPROCESS_KWARGS,
    )

    closing_output_check = None
    if required_closing:
        cap = cv2.VideoCapture(str(out_mp4))
        try:
            stream_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            last_idx = max(0, (stream_frames - 1) if stream_frames > 0 else (total_frames - 1))
            cap.set(cv2.CAP_PROP_POS_FRAMES, min(total_frames - 1, last_idx))
            ok, final_frame = cap.read()
            if (not ok or final_frame is None) and last_idx > 0:
                cap.set(cv2.CAP_PROP_POS_FRAMES, last_idx - 1)
                ok, final_frame = cap.read()
                last_idx -= 1
        finally:
            cap.release()
        if not ok or final_frame is None:
            raise RuntimeError("Failed to decode the closing output frame")
        gray = cv2.cvtColor(final_frame, cv2.COLOR_BGR2GRAY)
        bright_ratio = cv2.countNonZero(cv2.compare(gray, 125, cv2.CMP_GT)) / gray.size
        closing_output_check = {"frame": last_idx, "bright_pixel_ratio": bright_ratio,
                                "duration_s": mg_layers[-1]["end_s"] - mg_layers[-1]["start_s"]}
        if closing_reference is not None:
            reference = cv2.cvtColor(closing_reference, cv2.COLOR_BGRA2GRAY)
            ref_alpha = cv2.extractChannel(closing_reference, 3)
            glyphs = cv2.bitwise_and(
                cv2.compare(reference, 175, cv2.CMP_GT),
                cv2.compare(ref_alpha, 128, cv2.CMP_GE),
            )
            if bar_height:
                glyphs[:bar_height] = 0
                glyphs[-bar_height:] = 0
            expected = cv2.countNonZero(glyphs)
            covered = cv2.countNonZero(cv2.bitwise_and(glyphs, cv2.compare(gray, 100, cv2.CMP_GT)))
            closing_output_check["glyph_coverage_ratio"] = covered / max(expected, 1)
            if expected > 0 and covered / max(expected, 1) < 0.75:
                raise RuntimeError("Closing card did not survive final compositing")
        if bright_ratio < 0.00015 or closing_output_check["duration_s"] < 1.2:
            raise RuntimeError("Closing card failed final output sanity gate")

    mem_info = psutil.Process(os.getpid()).memory_info()
    peak_rss_mb = round(getattr(mem_info, "peak_wset", mem_info.rss) / (1024.0 * 1024.0), 1)
    return {
        **({"design_tokens": str(tmp_dir / "design_tokens.json"),
            "editorial_overlay_report": str(diagnostics_path),
            "visual_lint": lint_report} if "tokens" in design else {}),
        "post_composite_filtergraph": post_filtergraph or None,
        "camera_transition_report": str(cam_report_path),
        "vfx_body_report": str(vfx_report_path),
        "rendered_pixel_checks": pixel_checks,
        "closing_output_check": closing_output_check,
        "audio_mix": audio_mix_report,
        "composition": str(comp_abs),
        "output_mp4": str(out_mp4),
        "resolution": f"{w}x{h}",
        "fps": fps,
        "duration_s": duration_s,
        "encoder": encoder_used,
        "encoder_preset": "medium",
        "segment_cache": {"hits": len(hits), "misses": len(segments) - len(hits), "stitch": "concat_stream_copy"},
        "active_frames": {
            "rendered": len(misses), "matte": len(matte_frames),
            "graphics_by_pass": {z: len(indices) for z, indices in graphics_frames.items()},
            "browser_passes_started": browser_passes,
        },
        "browser_launches": browser_launches,
        "browser_fallback": browser_fallback,
        "matte_frames_skipped": max(0, len(misses) - len(matte_frames)),
        "python_peak_rss_mb": peak_rss_mb,
        "size_mb": round(out_mp4.stat().st_size / 1e6, 2),
        "engines_executed": sorted(set(engines_executed)),
    }


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("comp_path")
    parser.add_argument("--work-root", default=None)
    parser.add_argument("--no-qsv", action="store_true")
    parser.add_argument("--metrics-out", default=None)
    ns = parser.parse_args()
    res = render_composition(
        ns.comp_path,
        work_root=Path(ns.work_root) if ns.work_root else None,
        prefer_qsv=not ns.no_qsv,
    )
    if ns.metrics_out:
        Path(ns.metrics_out).write_text(json.dumps(res, indent=2), encoding="utf-8")
    else:
        print(json.dumps(res, indent=2))
