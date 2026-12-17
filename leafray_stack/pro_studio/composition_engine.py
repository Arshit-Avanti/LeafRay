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
from leafray_worker.studio_segments import (
    active, concat_segments, digest, file_digest, plan_segments, qsv_runtime_error, stream_signature,
)

from .editorial_graphics import PLACED_TYPES, choose_overlay_zone
from .moment_selection import occupancy_boxes
from .pro_critic import editorial_overlay_issues, local_overlay_contrast, wcag_contrast_ratio
from .grader import CinematicGrader
from .sound_engine import SR, render_master_audio
from .super_res import enhance_lowres_frame
from .vfx_effects import (
    FaceTracker,
    OpticalFlowTracker,
    PoseTracker,
    SubjectSegmenter,
    apply_anamorphic_streak_bgr,
    apply_angled_mask_wipe_bgr,
    apply_directional_motion_blur,
    apply_shockwave_displacement_bgr,
    apply_volumetric_light_shafts_bgr,
    composite_rgba_over_bgr,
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


def _validate_with_jsonschema_subprocess(comp_abs: Path) -> None:
    """Validate composition JSON strictly (uses jsonschema if installed, else Stage00c venv, plus core checks)."""
    try:
        import jsonschema  # type: ignore
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        comp = json.loads(comp_abs.read_text(encoding="utf-8"))
        jsonschema.validate(instance=comp, schema=schema)
        return
    except ImportError:
        pass
    stage_py = Path(r"D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe")
    if stage_py.is_file():
        code = (
            "import json, sys, jsonschema; "
            "schema=json.loads(open(sys.argv[1], encoding='utf-8').read()); "
            "comp=json.loads(open(sys.argv[2], encoding='utf-8').read()); "
            "jsonschema.validate(instance=comp, schema=schema)"
        )
        proc = subprocess.run(
            [str(stage_py), "-B", "-c", code, str(SCHEMA_PATH), str(comp_abs)],
            capture_output=True, text=True, timeout=20, **SAFE_SUBPROCESS_KWARGS,
        )
        if proc.returncode != 0:
            raise ValueError(f"Composition schema validation failed: {proc.stderr[:400]}")


def validate_composition(comp: dict[str, Any]) -> None:
    for req in ("meta", "creative_concept", "design_system", "timeline", "color_grading", "audio_design"):
        if req not in comp:
            raise ValueError(f"Missing required composition section: {req}")
    if not comp["timeline"].get("shots"):
        raise ValueError("Composition timeline must contain at least one shot.")


def ease_val(p: float, mode: str = "in_out_cubic") -> float:
    p = max(0.0, min(1.0, p))
    if mode == "linear":
        return p
    if mode == "out_expo":
        return 1.0 if p >= 1.0 else 1.0 - (2.0 ** (-10.0 * p))
    if mode == "out_quart":
        return 1.0 - ((1.0 - p) ** 4)
    return 4 * p * p * p if p < 0.5 else 1 - ((-2 * p + 2) ** 3) / 2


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

    def get_frame(self, path: str, time_s: float, target_w: int, target_h: int) -> np.ndarray:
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
            return last_frame.copy()

        if last_idx >= 0 and 0 < (idx - last_idx) <= 3:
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

        if frame.shape[1] != target_w or frame.shape[0] != target_h:
            fh, fw = frame.shape[:2]
            if fw < target_w or fh < target_h:
                frame = enhance_lowres_frame(frame, target_w, target_h)
            else:
                scale = max(target_w / fw, target_h / fh)
                nw, nh = int(round(fw * scale)), int(round(fh * scale))
                resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
                x0 = (nw - target_w) // 2
                y0 = (nh - target_h) // 2
                frame = resized[y0:y0 + target_h, x0:x0 + target_w]

        self.meta[apath] = (fps, n_frames, idx, frame)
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
) -> np.ndarray:
    if not cam:
        return frame
    h, w = frame.shape[:2]
    ep = ease_val(progress, cam.get("easing", "in_out_cubic"))
    scale = cam.get("start_scale", 1.0) + (cam.get("end_scale", 1.0) - cam.get("start_scale", 1.0)) * ep
    tx = (cam.get("start_x", 0.0) + (cam.get("end_x", 0.0) - cam.get("start_x", 0.0)) * ep) * w
    ty = (cam.get("start_y", 0.0) + (cam.get("end_y", 0.0) - cam.get("start_y", 0.0)) * ep) * h
    rot = cam.get("rotation_deg_start", 0.0) + (cam.get("rotation_deg_end", 0.0) - cam.get("rotation_deg_start", 0.0)) * ep

    if cam.get("face_track") and face_xy is not None and scale > 1.02:
        fx, fy = face_xy
        tx += (0.50 - fx) * w * 0.45 * (scale - 1.0)
        ty += (0.37 - fy) * h * 0.45 * (scale - 1.0)
    elif cam.get("object_track") and object_xy_norm is not None and scale > 1.02:
        ox, oy = object_xy_norm
        tx += (0.50 - ox) * w * 0.42 * (scale - 1.0)
        ty += (0.48 - oy) * h * 0.42 * (scale - 1.0)
    elif cam.get("subject_anchor_xy") and scale > 1.01:
        ax, ay = cam["subject_anchor_xy"]
        tx += (0.50 - float(ax)) * w * 0.55 * (scale - 1.0)
        ty += (0.46 - float(ay)) * h * 0.55 * (scale - 1.0)

    # Selective peak punch-in (e.g. 12-18% on peak LK optical flow velocity in fitness/action)
    peak_punch = float(cam.get("peak_punch_scale", 0.0))
    if peak_punch > 1e-4:
        peak_p = float(cam.get("peak_punch_progress", 0.5))
        sigma_p = max(0.06, float(cam.get("peak_punch_sigma", 0.16)))
        bell = math.exp(-((progress - peak_p) ** 2) / (2.0 * sigma_p * sigma_p))
        scale += peak_punch * bell

    # Subtle emphasis-beat punch-in (e.g. 4-8% on dialogue/interview emphasis beats)
    emph_scale = float(cam.get("emphasis_punch_scale", 0.0))
    emph_times = [float(t) for t in (cam.get("emphasis_times_local_s") or [])]
    if emph_scale > 1e-4 and emph_times:
        emph_env = 0.0
        for et in emph_times:
            dt = local_t - et
            if -0.28 <= dt <= 0.65:
                sigma_t = 0.20 if dt < 0 else 0.34
                emph_env = max(emph_env, math.exp(-(dt * dt) / (2.0 * sigma_t * sigma_t)))
        scale += emph_scale * emph_env

    amp = float(cam.get("handheld_amp", 0.0))
    if amp > 0.0:
        tx += math.sin(time_s * 1.9) * amp * w + math.cos(time_s * 3.1) * amp * 0.4 * w
        ty += math.cos(time_s * 1.5) * amp * h + math.sin(time_s * 2.7) * amp * 0.4 * h

    shake_i = float(cam.get("shake_intensity", 0.0))
    impacts = [float(x) for x in (cam.get("impact_times_local_s") or [])]
    trauma = 0.0
    for it in impacts:
        dt = local_t - it
        if 0.0 <= dt <= 0.45:
            trauma += math.exp(-dt * 9.5) * max(0.35, shake_i or 0.5)
    if shake_i > 0.001 or trauma > 0.001:
        tx += shake_i * w * 0.008 * math.sin(time_s * 6.2) + trauma * w * 0.014 * math.sin(time_s * 46.0)
        ty += shake_i * h * 0.008 * math.cos(time_s * 5.1) + trauma * h * 0.014 * math.cos(time_s * 51.0)
        rot += shake_i * 0.4 * math.sin(time_s * 4.2) + trauma * 1.2 * math.sin(time_s * 39.0)
        margin = max(abs(tx) / w, abs(ty) / h) * 2.1 + abs(math.radians(rot)) * 0.6
        scale = max(scale, 1.0 + margin + 0.005)

    if abs(scale - 1.0) < 1e-4 and abs(tx) < 0.2 and abs(ty) < 0.2 and abs(rot) < 1e-3:
        return frame

    M = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), rot, scale)
    M[0, 2] += tx
    M[1, 2] += ty
    return cv2.warpAffine(frame, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)


def _extract_shot_audio(source_path: str, src_in: float, src_out: float, out_wav: str, base_dir: Optional[Path] = None) -> str:
    dur = max(0.05, src_out - src_in)
    subprocess.run(
        [
            resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{src_in:.3f}", "-t", f"{dur:.3f}",
            "-i", str(_resolve_path(source_path, base_dir)),
            "-vn", "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", out_wav,
        ],
        check=True,
        **SAFE_SUBPROCESS_KWARGS,
    )
    return out_wav


class _QsvError(RuntimeError):
    pass


@contextmanager
def _video_encoder(path: Path, w: int, h: int, fps: float, encoder: str):
    pipe_kwargs = {k: v for k, v in SAFE_SUBPROCESS_KWARGS.items() if k != "stdin"}
    qsv = encoder == "h264_qsv"
    cmd = [
        resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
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
    segmentation = (comp.get("vfx_compositing") or {}).get("segmentation") or {}
    if any(layer["type"] == "monumental_behind" for layer in layers) and segmentation.get("model_path"):
        model = _resolve_path(segmentation["model_path"], base_dir)
        if model.is_file():
            matte = SubjectSegmenter(str(model), threshold=float(segmentation.get("threshold", 0.5)))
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
            if matte is not None:
                for fraction in (0.25, 0.5, 0.75):
                    frame = read_at(start + fraction * (end - start), graded=False)
                    if frame is not None:
                        matte.reset_temporal()
                        masks.append(matte.get_mask(frame) > 0.5)
            stable = (len(masks) == 3 and all(0.035 < mask.mean() < 0.78 for mask in masks)
                      and all((a & b).sum() / max(1, (a | b).sum()) >= 0.60 for a, b in zip(masks, masks[1:])))
            result["matte_stable"] = bool(stable)
            if not stable:
                diagnostics.append({**result, "rejected": "unstable_or_unavailable_matte"})
                continue
        if kind in PLACED_TYPES:
            occupancy = []
            middle = None
            for fraction in (0.20, 0.50, 0.80):
                frame = read_at(start + fraction * (end - start))
                if fraction == 0.50:
                    middle = frame
                if frame is not None:
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    occupancy.extend(occupancy_boxes(gray))
            reserved = [caption_box] if any(a < end and start < b for a, b in caption_spans) else []
            zone, rect = choose_overlay_zone(content.get("preferred_zone"), occupancy + reserved, w, h,
                                             vertical_inset=bar_height / h + 0.012)
            if rect is None or middle is None:
                diagnostics.append({**result, "rejected": "no_clear_safe_zone_or_frame", "occupied_boxes": occupancy})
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
                accent = tokens["accent"] if wcag_contrast_ratio(tokens["accent"], tokens["surface_dark"]) >= 4.5 else "#ffffff"
                contrast.update(ink="#ffffff", accent=accent, scrim=tokens["surface_dark"], scrim_alpha=1,
                                ratio=round(wcag_contrast_ratio(accent, tokens["surface_dark"]), 4), mode="pill")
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
    _validate_with_jsonschema_subprocess(comp_abs)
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

    shots = comp["timeline"]["shots"]
    vfx_cfg = comp.get("vfx_compositing", {})
    vfx_enabled = bool(vfx_cfg.get("enabled", False))
    graphics_enabled = comp.get("motion_graphics", {}).get("engine", "chromium_gsap_three") != "none"
    mg_layers = comp.get("motion_graphics", {}).get("layers", []) if graphics_enabled else []
    design = comp.get("design_system", {})
    letterbox = design.get("materials", {}).get("letterbox_ratio", 0)
    bar_height = 0
    if graphics_enabled and w >= h and letterbox > 1.78:
        visible_height = math.floor(w / letterbox + 0.5)
        half_padding = math.floor((h - visible_height) / 2 + 0.5)
        if half_padding > 2:
            bar_height = half_padding

    src_cache = VideoSourceCache(tmp_dir, base_dir=base_dir)
    resources.callback(src_cache.close)
    if "tokens" in design:
        (tmp_dir / "design_tokens.json").write_text(json.dumps(design["tokens"], indent=2), encoding="utf-8")
        issues = editorial_overlay_issues(comp)
        if issues:
            raise ValueError("Pro Studio copy/overlay gate: " + "; ".join(issue["detail"] for issue in issues))
        mg_layers, diagnostics = _prepare_editorial_overlays(comp, mg_layers, src_cache, base_dir, resources, bar_height)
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
        "version": 1, "canvas": [w, h, fps], "encoder": encoder_used, "bar_height": bar_height,
        "grade": comp["color_grading"], "vfx": vfx_cfg,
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
    for segment in segments:
        info_path = cache / f"{segment.key}.json"
        video_path = cache / f"{segment.key}.mp4"
        tail_path = cache / f"{segment.key}.npy"
        if info_path.is_file() and video_path.is_file() and tail_path.is_file():
            info = json.loads(info_path.read_text(encoding="utf-8"))
            hits[segment.start] = info
    misses = [
        fidx for segment in segments if segment.start not in hits
        for fidx in range(segment.start, segment.stop)
    ]
    graphics_frames = {
        z: [fidx for fidx in misses if any(active(layer, fidx, fps) for layer in mg_layers if layer["z_layer"] == z)]
        for z in sorted({layer["z_layer"] for layer in mg_layers})
    }
    graphics_indices = {z: set(indices) for z, indices in graphics_frames.items() if indices}

    engines_executed: list[str] = ["ffmpeg_9.1", "pro_composition_engine"]

    # 1. Pre-pass: MediaPipe Pose & OpticalFlow Object Tracking
    tracking_json_path = tmp_dir / "tracking.json"
    pose_cfg = vfx_cfg.get("pose_tracking", {})
    obj_cfg = vfx_cfg.get("object_tracking", {})
    run_pose = vfx_enabled and bool(pose_cfg.get("enabled"))
    run_obj = vfx_enabled and bool(obj_cfg.get("enabled"))
    run_lk_vel = any(bool((s.get("camera") or {}).get("punch_in_on_flow")) for s in shots)
    track_map: dict[str, dict[str, Any]] = {}

    if misses and (run_pose or run_obj or run_lk_vel):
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

        for fidx in range(misses[-1] + 1):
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
    z_passes: dict[str, AlphaMovReader] = {}
    needed_z = sorted(graphics_indices)
    browser_passes = []

    if needed_z:
        node_exe = _resolve_node_exe()
        env = dict(os.environ)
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
        for z_layer in needed_z:
            # Letterbox is applied directly below. A non-foreground pass lets the
            # renderer reuse its transparent PNG for inactive foreground frames.
            pass_name = "leafray_foreground" if z_layer == "foreground_overlay" else z_layer
            pass_layers = [{**layer, "z_layer": pass_name} for layer in mg_layers if layer["z_layer"] == z_layer]
            last_needed = graphics_frames[z_layer][-1]
            pass_key = digest({
                "canvas": [w, h, fps], "design": design, "layers": pass_layers, "tracking": track_map,
            })
            mov_path = cache / f"graphics-{pass_key}.mov"
            stamp = mov_path.with_suffix(".frames")
            if mov_path.is_file() and stamp.is_file() and int(stamp.read_text(encoding="ascii")) > last_needed:
                z_passes[z_layer] = AlphaMovReader(str(mov_path), w, h, graphics_frames[z_layer])
                resources.callback(z_passes[z_layer].release)
                continue
            pass_comp = {
                **comp, "meta": {**meta, "duration_s": (last_needed + 1) / fps},
                "motion_graphics": {**comp["motion_graphics"], "layers": pass_layers},
            }
            pass_path = tmp_dir / f"mg_{z_layer}.json"
            pass_path.write_text(json.dumps(pass_comp), encoding="utf-8")
            pending_mov = tmp_dir / f"mg_{z_layer}.mov"
            cmd = [node_exe, str(WEB_RENDERER), str(pass_path), pass_name, str(pending_mov)]
            if track_map and tracking_json_path.is_file():
                cmd.append(str(tracking_json_path))
            proc = subprocess.run(
                cmd, env=env, capture_output=True, text=True, timeout=600, **SAFE_SUBPROCESS_KWARGS
            )
            if proc.returncode != 0:
                raise RuntimeError(f"web_renderer failed ({z_layer}): {proc.stderr[:400]}")
            pending_mov.replace(mov_path)
            stamp.write_text(str(last_needed + 1), encoding="ascii")
            browser_passes.append(z_layer)
            z_passes[z_layer] = AlphaMovReader(str(mov_path), w, h, graphics_frames[z_layer])
            resources.callback(z_passes[z_layer].release)
        if browser_passes:
            engines_executed.extend(["chromium_d3d11_webgl2", "gsap_3", "threejs_webgl"])

    # 3. Initialize VFX Segmenter, FaceTracker, and CinematicGrader
    segmenter = None
    light_cfg = vfx_cfg.get("lighting_integration", {})
    matte_frames = set()
    if vfx_enabled and vfx_cfg.get("segmentation"):
        if float(light_cfg.get("rim_light_boost", 0)) > 0.08 or float(light_cfg.get("atmospheric_particles", 0)) > 0.01:
            matte_frames.update(misses)
        matte_frames.update(graphics_indices.get("ground_plane", ()))
        matte_frames.update(graphics_indices.get("behind_subject", ()))
    if matte_frames:
        sc = vfx_cfg["segmentation"]
        seg_model = _resolve_path(sc.get("model_path") or "selfie_segmenter.tflite", base_dir)
        segmenter = SubjectSegmenter(
            model_path=str(seg_model),
            threshold=float(sc.get("threshold", 0.50)),
            temporal_alpha=float(sc.get("temporal_alpha", 0.70)),
            edge_feather_px=int(sc.get("edge_feather_px", 5)),
        )
        resources.callback(segmenter.close)
        engines_executed.append("mediapipe_selfie_segmenter")

    face_tracker = None
    if misses and any((s.get("camera") or {}).get("face_track") for s in shots):
        face_model = _resolve_path("blaze_face_short_range.tflite", base_dir)
        if face_model.is_file():
            face_tracker = FaceTracker(str(face_model))
            resources.callback(face_tracker.close)
            engines_executed.append("mediapipe_face_detector")

    grader = CinematicGrader(comp["color_grading"], repo_root=REPO_ROOT)
    engines_executed.append("cinematic_filmic_grader")
    plane_cfg = vfx_cfg.get("perspective_plane", {})
    if vfx_enabled and plane_cfg.get("enabled"):
        engines_executed.append("perspective_homography_plane")

    # 4. Encode independent shot runs. Keep the pre-grade boundary frame for
    # transitions and restore the face tracker's smoothing state on a cache hit.
    silent_mp4 = str(tmp_dir / "video_silent.mp4")
    engines_executed.append(encoder_used)
    prev_shot_frame = None
    entries = []
    for segment in segments:
        stem = cache / segment.key
        video_path = stem.with_suffix(".mp4")
        tail_path = stem.with_suffix(".npy")
        info_path = stem.with_suffix(".json")
        info = hits.get(segment.start)
        if info is not None:
            prev_shot_frame = np.load(tail_path, allow_pickle=False)
            if misses and segment.stop <= misses[-1]:
                grade = {**comp["color_grading"], **(segment.shot.get("grade_override") or {})}
                grain = float(grade.get("film_grain", 0.0))
                if grain > 0.001:
                    grader._get_grain_u8(h, w, grain, segment.start)
            if face_tracker is not None:
                face_xy = info["face_center"]
                face_tracker._smooth_xy = tuple(face_xy) if face_xy is not None else None
            entries.append((video_path, info["stream"]))
            continue

        shot = segment.shot
        previous_matte = False
        segment_engines = []
        pending_video = stem.with_suffix(".pending.mp4")
        with _video_encoder(pending_video, w, h, fps, encoder_used) as video_pipe:
            for fidx in range(segment.start, segment.stop):
                t_sec = fidx / fps
                s_dur = max(0.01, shot["timeline_end_s"] - shot["timeline_start_s"])
                local_t = t_sec - shot["timeline_start_s"]
                prog = max(0.0, min(1.0, local_t / s_dur))

                if segmenter is not None and fidx in matte_frames and not previous_matte:
                    segmenter.reset_temporal()

                sp = shot.get("speed_profile", {})
                src_p = map_speed_ramp(prog, sp.get("mode", "constant"))
                src_t = shot["source_in_s"] + src_p * (shot["source_out_s"] - shot["source_in_s"])
                raw_frame = src_cache.get_frame(shot["source_path"], src_t, w, h)

                cam_cfg = shot.get("camera") or {}
                face_xy = face_tracker.get_face_center_norm(raw_frame) if (face_tracker and cam_cfg.get("face_track")) else None
                obj_xy_norm = None
                tr_cur = track_map.get(str(fidx))
                if cam_cfg.get("object_track") and tr_cur and tr_cur.get("object_xy"):
                    obj_xy_norm = (tr_cur["object_xy"][0] / w, tr_cur["object_xy"][1] / h)

                frame = apply_camera_transform(
                    raw_frame, cam_cfg, prog, t_sec, local_t=local_t,
                    face_xy=face_xy, object_xy_norm=obj_xy_norm,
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
                    elif tr_type == "whip_blur":
                        blur_amt = (1.0 - tp) * 28.0
                        frame = apply_directional_motion_blur(frame, blur_amt, angle_deg=0.0)
                        if prev_shot_frame is not None and tp < 0.45:
                            a = tp / 0.45
                            frame = cv2.addWeighted(apply_directional_motion_blur(prev_shot_frame, 22.0), 1.0 - a, frame, a, 0)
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
                        # Smooth liquid wave distortion bridge (CPU matching liquid_transition.glsl)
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

                # Segmentation matte for behind-subject VFX
                previous_matte = fidx in matte_frames
                fg_mask = segmenter.get_mask(frame) if previous_matte else None

                # Per-shot VFX (V1 optical/lighting effects)
                shot_vfx = shot.get("vfx_effects") or {}
                shock_at = shot_vfx.get("shockwave_at_local_s")
                if shock_at is not None:
                    dt = local_t - float(shock_at)
                    if 0.0 <= dt <= 0.65:
                        frame = apply_shockwave_displacement_bgr(frame, dt / 0.65)
                        if "vfx_shockwave" not in segment_engines:
                            segment_engines.append("vfx_shockwave")

                # Color grade BEFORE foreground clean graphics
                frame = grader.grade_frame(frame, override=shot.get("grade_override"), frame_idx=fidx)

                vol_str = float(shot_vfx.get("volumetric_shafts", light_cfg.get("volumetric_shafts", 0.0)))
                if vol_str > 0.01:
                    lp = shot_vfx.get("light_pos_norm", [0.72, 0.16])
                    frame = apply_volumetric_light_shafts_bgr(frame, (float(lp[0]), float(lp[1])), intensity=vol_str)
                    if "vfx_volumetric_shafts" not in segment_engines:
                        segment_engines.append("vfx_volumetric_shafts")

                ana_str = float(shot_vfx.get("anamorphic_streak", light_cfg.get("anamorphic_streak", 0.0)))
                if ana_str > 0.01:
                    frame = apply_anamorphic_streak_bgr(frame, intensity=ana_str)
                    if "vfx_anamorphic_streak" not in segment_engines:
                        segment_engines.append("vfx_anamorphic_streak")

                # Atmospheric dust motes occluded behind segmented subject when enabled
                part_str = float(light_cfg.get("atmospheric_particles", 0.0)) if vfx_enabled else 0.0
                if part_str > 0.01:
                    p_ov = render_atmospheric_particles_bgra(t_sec, w, h, count=48)
                    frame = composite_rgba_over_bgr(frame, p_ov, opacity=part_str, behind_mask=fg_mask)
                    if "vfx_atmospheric_particles" not in segment_engines:
                        segment_engines.append("vfx_atmospheric_particles")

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

                # Composite ground_plane (perspective-warped behind subject)
                if fidx in graphics_indices.get("ground_plane", ()):
                    ok, ov = z_passes["ground_plane"].read()
                    if ok and ov is not None:
                        if ov.shape[2] == 3:
                            ov = cv2.cvtColor(ov, cv2.COLOR_BGR2BGRA)
                        if plane_cfg.get("enabled") and plane_cfg.get("dst_quad_norm"):
                            ov = warp_perspective_overlay(ov, plane_cfg["dst_quad_norm"], w, h)
                        frame = composite_rgba_over_bgr(
                            frame, ov,
                            opacity=float(plane_cfg.get("opacity", 0.68)),
                            ambient_tint_strength=float(light_cfg.get("ambient_tint_strength", 0.35)),
                            behind_mask=fg_mask,
                        )

                # Composite behind_subject monumental typography
                if fidx in graphics_indices.get("behind_subject", ()):
                    ok, ov = z_passes["behind_subject"].read()
                    if ok and ov is not None:
                        if ov.shape[2] == 3:
                            ov = cv2.cvtColor(ov, cv2.COLOR_BGR2BGRA)
                        frame = composite_rgba_over_bgr(
                            frame, ov,
                            opacity=0.94,
                            ambient_tint_strength=float(light_cfg.get("ambient_tint_strength", 0.30)),
                            behind_mask=fg_mask,
                            contact_shadow_strength=float(light_cfg.get("contact_shadow_strength", 0.55)),
                        )

                # Subtle directional key-light rim wrap (right/top-right key edge only, never a uniform sticker outline)
                rim_boost = float(light_cfg.get("rim_light_boost", 0.0)) if vfx_enabled else 0.0
                if fg_mask is not None and rim_boost > 0.08:
                    grad_x = cv2.Sobel(fg_mask, cv2.CV_32F, 1, 0, ksize=3)
                    grad_y = cv2.Sobel(fg_mask, cv2.CV_32F, 0, 1, ksize=3)
                    dir_edge = np.clip(-grad_x * 0.8 + grad_y * 0.4, 0.0, 1.0)
                    dir_edge = cv2.GaussianBlur(dir_edge, (7, 7), 0)[:, :, None]
                    rim_col = np.array([135.0, 185.0, 225.0], dtype=np.float32) * (min(0.45, rim_boost) * 0.16)
                    frame = np.clip(frame.astype(np.float32) + dir_edge * rim_col, 0, 255).astype(np.uint8)

                # Keep the footage visible beneath a translucent closing card.
                active_end_card = next(
                    (layer for layer in mg_layers if layer.get("type") == "end_card" and active(layer, fidx, fps)),
                    None,
                )
                if active_end_card is not None:
                    ec_env = min(1.0, max(0.0, (t_sec - float(active_end_card["start_s"])) / 0.30))
                    blur_sigma = 4.2 * ec_env
                    if blur_sigma >= 0.35:
                        frame = cv2.GaussianBlur(frame, (0, 0), sigmaX=blur_sigma, sigmaY=blur_sigma)

                # Composite foreground_overlay
                if fidx in graphics_indices.get("foreground_overlay", ()):
                    ok, ov = z_passes["foreground_overlay"].read()
                    if ok and ov is not None:
                        if ov.shape[2] == 3:
                            ov = cv2.cvtColor(ov, cv2.COLOR_BGR2BGRA)
                        frame = composite_rgba_over_bgr(frame, ov, opacity=1.0)

                if bar_height:
                    frame[:bar_height, :] = (6, 5, 5)
                    frame[-bar_height:, :] = (6, 5, 5)
                video_pipe.write(frame.tobytes())
        stream = stream_signature(pending_video, resolve_ffprobe(), SAFE_SUBPROCESS_KWARGS)
        if int(stream["nb_frames"]) != segment.stop - segment.start:
            raise RuntimeError("FFmpeg segment frame count mismatch")
        pending_video.replace(video_path)
        np.save(tail_path, prev_shot_frame, allow_pickle=False)
        pending_info = stem.with_suffix(".pending.json")
        pending_info.write_text(json.dumps({
            "stream": stream, "face_center": face_tracker._smooth_xy if face_tracker else None,
        }), encoding="utf-8")
        pending_info.replace(info_path)
        entries.append((video_path, stream))
        engines_executed.extend(segment_engines)
    resources.close()

    concat_segments(
        cache, entries, Path(silent_mp4), width=w, height=h, fps=fps,
        ffmpeg=resolve_ffmpeg(), kwargs=SAFE_SUBPROCESS_KWARGS,
    )

    # 5. Audio pipeline: J-cut / L-cut source audio + music/SFX/ducking + EBU R128 mastering
    dialogue_tracks: list[dict[str, Any]] = []
    for idx, shot in enumerate(shots):
        ao = shot.get("audio_offset") or {}
        if ao.get("keep_source_audio"):
            j_lead = float(ao.get("j_cut_lead_s", 0.0))
            l_trail = float(ao.get("l_cut_trail_s", 0.0))
            src_in = max(0.0, shot["source_in_s"] - j_lead)
            src_out = shot["source_out_s"] + l_trail
            tl_start = max(0.0, shot["timeline_start_s"] - j_lead)
            wav_p = str(tmp_dir / f"src_audio_{idx}.wav")
            _extract_shot_audio(shot["source_path"], src_in, src_out, wav_p, base_dir=base_dir)
            dialogue_tracks.append({
                "wav_path": wav_p,
                "timeline_start_s": tl_start,
                "gain_db": float(ao.get("source_audio_gain_db", 0.0)),
            })

    master_wav = str(tmp_dir / "master_audio.wav")
    render_master_audio(comp["audio_design"], duration_s, dialogue_tracks, master_wav)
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

    mem_info = psutil.Process(os.getpid()).memory_info()
    peak_rss_mb = round(getattr(mem_info, "peak_wset", mem_info.rss) / (1024.0 * 1024.0), 1)
    return {
        **({"design_tokens": str(tmp_dir / "design_tokens.json"),
            "editorial_overlay_report": str(diagnostics_path)} if "tokens" in design else {}),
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
