"""Honest Editorial Quality Evaluator, Reference Critic & Structural Refiner.

Measures actual *editorial contribution* (pacing compression, temporal re-cuts, camera choreography,
OCIO/WGSL/LUT color transformation, sound/SFX/dialogue mixing, and graphic craft) against raw
source footage rather than source beauty or clean encoding alone.

Enforces dense 12-panel labeled chronological filmstrips + audio waveform/cut plots, structured
6-dimension rubrics, mandatory time-coded observations, anti-rubber-stamp caps preventing
unearned 90+ ratings, meaningful Candidate A vs B structural comparisons, and explicit preservation
of final operator creative acceptance authority.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import statistics
import subprocess
from typing import Any

from leafray_stack.engines.python import PY_ENV_PYTHON, SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg, studio_python

from .ai_provider import AIProviderHub
from .research_director import AutonomousProductionPlan, MotionGraphicDecision, ShotPlan

_REPO_ROOT = Path(__file__).resolve().parents[2]

ALLOWED_REFINEMENTS = (
    "none",
    "smooth_camera_reset",
    "lift_exposure_and_lut",
    "trim_tail_tighter",
    "replace_weak_window",
    "remove_distracting_effects",
    "soften_vignette",
    "reposition_overlay_safe_zone",
    "tighten_pacing_and_recut",
    "reorder_story_arc",
    "upgrade_color_and_optical",
    "reposition_or_upgrade_graphics",
    "enhance_sfx_and_jl_bridges",
)


@dataclass
class EvaluationReport:
    technical_passed: bool
    strict_decode_ok: bool
    duration_s: float
    integrated_lufs: float
    true_peak_dbtp: float
    black_frames_fraction: float
    frozen_gaps_count: int
    overall_score: int  # 0-100 calibrated editorial contribution score
    ai_artistic_critique_active: bool
    critique_summary: str
    weaknesses: list[str] = field(default_factory=list)
    recommended_refinement: str = "none"
    evaluator_provider: str = "classical_technical_only"
    contact_sheet_path: str = ""
    dimension_scores: dict[str, int] = field(default_factory=dict)
    observations: list[dict[str, Any]] = field(default_factory=list)
    editorial_contribution: dict[str, Any] = field(default_factory=dict)
    calibration_applied: list[str] = field(default_factory=list)
    operator_authority_retained: bool = True
    mediainfo_tracks: int = 0
    rubric: str = "v13-preview-1"
    temporal: dict[str, Any] = field(default_factory=dict)
    creative_passed: bool = False


_TECH_AND_FILMSTRIP_SCRIPT = r'''
import json, pathlib, subprocess, sys
import av, cv2, librosa, numpy as np, pyloudnorm as pyln, soundfile as sf
sys.path.insert(0, sys.argv[2])
from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg

cfg = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
mp4 = pathlib.Path(cfg["video_path"])
sheet_out = pathlib.Path(cfg["sheet_path"])
audio_prev_out = pathlib.Path(cfg["audio_preview_wav"])
cut_times_s = [float(x) for x in cfg.get("cut_times_s", [])]
beats_s = [float(x) for x in cfg.get("beats_s", [])]
ffmpeg = resolve_ffmpeg()

wav_tmp = mp4.with_suffix(".eval_audio.wav")
lufs = -70.0
peak_dbtp = -70.0
onsets_s = []
wave_vals = None
try:
    ok = subprocess.run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(mp4), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(wav_tmp)],
        capture_output=True, **SAFE_SUBPROCESS_KWARGS
    ).returncode == 0
    if ok and wav_tmp.is_file():
        y, sr = sf.read(str(wav_tmp), dtype="float32", always_2d=True)
        if len(y) > sr // 2:
            meter = pyln.Meter(sr)
            lufs = float(meter.integrated_loudness(y))
            # Estimate intersample peaks with overlap across block boundaries.
            from scipy.signal import resample_poly
            peak = float(np.max(np.abs(y)))
            for offset in range(0, len(y), sr):
                start = max(0, offset - 64)
                block = resample_poly(y[start:offset+sr+64], 4, 1, axis=0)
                idx = 4 * (offset-start)
                peak = max(peak, float(np.max(np.abs(block[idx:idx+4*sr]))))
            peak_dbtp = float(20.0 * np.log10(max(1e-7, peak)))
            if not np.isfinite(lufs):
                lufs = -70.0
            mono = y.mean(axis=1)
            wave_vals = mono
            on_f = librosa.onset.onset_detect(y=mono[::3], sr=sr // 3)
            onsets_s = [round(float(t), 3) for t in librosa.frames_to_time(on_f, sr=sr // 3)]
        # Export compact <= 1MB audio snippet for AI multimodal review
        subprocess.run(
            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-t", "8.0", "-i", str(wav_tmp), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(audio_prev_out)],
            capture_output=True, **SAFE_SUBPROCESS_KWARGS
        )
finally:
    wav_tmp.unlink(missing_ok=True)

container = av.open(str(mp4))
vstream = container.streams.video[0]
frame_count = 0
black_count = 0
frozen_gaps = 0
prev_small = None
lumas = []
flow_energy = []
sampled_for_grid = {}
total_est = int(vstream.frames or 0)
if total_est <= 0 and vstream.duration:
    total_est = round(float(vstream.duration * vstream.time_base) * float(vstream.average_rate or 30))
if total_est <= 0 and container.duration:
    total_est = max(12, int(round(float(container.duration / av.time_base) * float(vstream.average_rate or 30))))

# Capture 12 chronological frames evenly spaced across duration
target_indices = sorted({min(max(0, total_est - 1), int(round(i * max(1, total_est - 1) / 11))) for i in range(12)})

# Preserve the opening and ending while inspecting both sides of up to three cuts.
if total_est >= 12 and cut_times_s:
    fps = float(vstream.average_rate or 30)
    boundaries = [t for t in cut_times_s if t > 0]
    selected = [boundaries[i] for i in np.linspace(0, len(boundaries)-1, min(3, len(boundaries)), dtype=int)]
    pairs = {round(t * fps) + d for t in selected for d in (-2, 2)}
    anchors = {0, total_est - 1} | {i for i in pairs if 0 <= i < total_est}
    for _ in range(12 - len(anchors)):
        ordered = sorted(anchors)
        a, b = max(zip(ordered, ordered[1:]), key=lambda ab: ab[1]-ab[0])
        anchors.add((a+b)//2)
    target_indices = sorted(anchors)

fps = float(vstream.average_rate or 30)
last = prior = None
previous_delta = 0
flash_frames = []
cut_deltas = {}
cuts = {round(t*fps) for t in cut_times_s if t > 0}
shot_luma = {i: [] for i in sorted({0, *cuts})}
shot_start = 0
for frame in container.decode(video=0):
    if frame_count in cuts:
        shot_start = frame_count
    # Preview renders are planar YUV. Inspect even frames between filmstrip
    # samples for a single-frame excursion followed by a return to the scene.
    if frame.format.name in ("yuv420p", "yuvj420p"):
        plane = frame.planes[0]
        luma = np.ndarray((frame.height, frame.width), dtype=np.uint8,
                          buffer=plane, strides=(plane.line_size, 1))
    else:
        luma = frame.to_ndarray(format="gray")
    current = cv2.resize(luma, (64, 36), interpolation=cv2.INTER_AREA)
    if last is not None:
        delta = cv2.mean(cv2.absdiff(current, last))[0]
        if frame_count in cuts:
            cut_deltas[round(frame_count/fps, 3)] = round(delta, 1)
        if prior is not None and min(delta, previous_delta) > 45 and cv2.mean(cv2.absdiff(prior, current))[0] < 9:
            flash_frames.append(round((frame_count-1)/fps, 3))
        previous_delta = delta
    prior, last = last, current
    # Decode every frame, but only convert sampled frames. Interleaving a second
    # sampling grid here would crowd the ending out of the twelve-tile sheet.
    tile_needed = frame_count in target_indices
    if not tile_needed and frame_count % 4:
        frame_count += 1
        continue
    arr_bgr = frame.to_ndarray(format="bgr24")
    if tile_needed:
        ts_s = float(frame.pts * vstream.time_base) if frame.pts is not None else (frame_count / float(vstream.average_rate or 30))
        tile = cv2.resize(arr_bgr, (360, max(2, int(round(arr_bgr.shape[0] * 360 / arr_bgr.shape[1])))), interpolation=cv2.INTER_AREA)
        cv2.rectangle(tile, (0, 0), (360, 22), (10, 12, 16), -1)
        boundary = min((ct for ct in cut_times_s if ct > 0), key=lambda ct: abs(ts_s-ct), default=None)
        near_cut = boundary is not None and abs(ts_s-boundary) <= 0.15
        tag = f" [{'BEFORE' if ts_s < boundary else 'AFTER'} {boundary:.2f}s]" if near_cut else ""
        cv2.putText(tile, f"t={ts_s:.2f}s{tag}", (8, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (95, 220, 160) if near_cut else (238, 240, 245), 1, cv2.LINE_AA)
        sampled_for_grid[frame_count] = tile
    if frame_count % 4 == 0:
        gray = cv2.cvtColor(arr_bgr, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (96, 54), interpolation=cv2.INTER_AREA)
        m = float(small.mean() / 255.0)
        lumas.append(m)
        shot_luma[shot_start].append(m)
        if m < 0.04:
            black_count += 1
        if prev_small is not None:
            diff = float(np.mean(np.abs(small.astype(np.float32) - prev_small.astype(np.float32))))
            flow_energy.append(diff)
            if diff < 0.14:
                frozen_gaps += 1
        prev_small = small
    frame_count += 1

dur_s = float(container.duration / av.time_base) if container.duration else (frame_count / float(vstream.average_rate or 30))
container.close()

# Container duration can include AAC padding beyond the last picture.
target_indices = sorted(sampled_for_grid)
# Assemble crisp 4x3 contact sheet + bottom audio/cut timeline bar
tiles = [sampled_for_grid[k] for k in sorted(sampled_for_grid.keys())][:12]
if tiles:
    th, tw = tiles[0].shape[:2]
    while len(tiles) < 12:
        tiles.append(np.full((th, tw, 3), (12, 14, 18), dtype=np.uint8))
    rows = [np.hstack(tiles[r*4:(r+1)*4]) for r in range(3)]
    grid_img = np.vstack(rows)
    gw = grid_img.shape[1]
    bar_h = 110
    bar = np.full((bar_h, gw, 3), (16, 19, 25), dtype=np.uint8)
    if wave_vals is not None and len(wave_vals) > gw:
        step = max(1, len(wave_vals) // gw)
        for x in range(gw):
            seg = wave_vals[x*step:(x+1)*step]
            if len(seg) > 0:
                amp = min(1.0, float(np.max(np.abs(seg))) * 1.8)
                hb = max(1, int(amp * (bar_h // 2 - 16)))
                cv2.line(bar, (x, bar_h//2 - hb), (x, bar_h//2 + hb), (105, 185, 240), 1)
    for bs in beats_s:
        bx = int((bs / max(0.5, dur_s)) * gw)
        if 0 <= bx < gw:
            cv2.line(bar, (bx, bar_h - 18), (bx, bar_h), (80, 140, 95), 1)
    for ct in cut_times_s:
        cx = int((ct / max(0.5, dur_s)) * gw)
        if 0 <= cx < gw:
            cv2.line(bar, (cx, 18), (cx, bar_h - 4), (45, 220, 145), 2)
    cv2.putText(bar, f"AUDIO & CUT SYNC | dur={dur_s:.2f}s | LUFS={lufs:.1f} | cuts={len(cut_times_s)} | onsets={len(onsets_s)}", (10, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (230, 236, 244), 1, cv2.LINE_AA)
    cv2.imwrite(str(sheet_out), np.vstack([grid_img, bar]), [int(cv2.IMWRITE_JPEG_QUALITY), 88])

beat_deltas_ms = []
if beats_s and cut_times_s:
    for ct in cut_times_s[1:]:
        nearest = min(beats_s, key=lambda b: abs(b - ct))
        beat_deltas_ms.append(round(abs(nearest - ct) * 1000.0, 1))

black_frac = black_count / max(1, len(lumas))
mi_tracks = 0
try:
    from leafray_stack.engines.python.interchange_otio import inspect_mediainfo
    mi = inspect_mediainfo(mp4)
    mi_tracks = len(mi.get("tracks") or [])
except Exception:
    mi_tracks = 0

print(json.dumps({
    "strict_decode_ok": frame_count > 10,
    "frame_count": frame_count,
    "temporal": {"frames": frame_count, "flash_count": len(flash_frames),
                 "flash_candidates_s": flash_frames[:12], "cut_luma_deltas": cut_deltas,
                 "fps": round(fps, 5), "sample_frames": target_indices,
                 "audio_samples": len(wave_vals) if wave_vals is not None else 0,
                 "onset_count": len(onsets_s),
                 "cue_onsets": [{"cue_ms": cue, "nearest_mix_delta_ms":
                     min((round(t*1000)-cue for t in onsets_s if abs(t*1000-cue) <= 250),
                         key=abs, default=None)}
                     for cue in cfg.get("cue_ms", [])],
                 "audio_excerpt_s": min(8, round(len(wave_vals)/48000, 3))
                     if audio_prev_out.is_file() and wave_vals is not None else 0,
                 "shot_luma": [{"start": i, "samples": len(values),
                                "median": round(float(np.median(values)), 4),
                                "bright": round(float(np.percentile(values, 90)), 4)}
                               for i, values in shot_luma.items() if values],
                 "peak_estimator": "4x_polyphase"},
    "duration_s": round(dur_s, 3),
    "mean_luma": round(float(np.mean(lumas)) if lumas else 0.0, 3),
    "luma_std": round(float(np.std(lumas)) if lumas else 0.0, 3),
    "avg_frame_motion_diff": round(float(np.mean(flow_energy)) if flow_energy else 0.0, 3),
    "integrated_lufs": round(lufs, 2),
    "true_peak_dbtp": round(peak_dbtp, 2),
    "black_frames_fraction": round(black_frac, 4),
    "frozen_gaps_count": int(frozen_gaps),
    "luma_samples_count": len(lumas),
    "avg_cut_beat_delta_ms": round(float(np.mean(beat_deltas_ms)), 1) if beat_deltas_ms else None,
    "mediainfo_tracks": mi_tracks,
    "audio_preview_ready": audio_prev_out.is_file() and audio_prev_out.stat().st_size <= 1_800_000,
}))
'''


def _eval_schema(duration_s: float) -> dict[str, Any]:
    return {"type":"object", "additionalProperties":False, "properties":{
        "score":{"type":"integer","minimum":0,"maximum":100},
        "second":{"type":"number","minimum":0,"maximum":duration_s},
        "finding":{"type":"string","minLength":8,"maxLength":220,"pattern":r"\S"},
        "fix":{"enum":list(ALLOWED_REFINEMENTS)},
    }, "required":["score","second","finding","fix"]}


def _compute_editorial_contribution(plan: AutonomousProductionPlan, tech: dict[str, Any]) -> dict[str, Any]:
    shots = getattr(plan, "shots", []) or []
    source_assets = {getattr(s, "asset_id", i) for i, s in enumerate(shots)}
    raw_source_count = max(1, len(source_assets))
    edit_shot_count = len(shots)
    durs_s = [
        max(0.5, (getattr(s, "out_ms", 2500) - getattr(s, "in_ms", 0)) / 1000.0 / max(0.25, getattr(s, "speed_factor", 1.0)))
        for s in shots
    ]
    avg_dur = round(sum(durs_s) / max(1, len(durs_s)), 2)
    dur_std = round(statistics.pstdev(durs_s), 2) if len(durs_s) >= 2 else 0.0
    non_hard_transitions = sum(1 for s in shots[1:] if getattr(s, "transition_in", "hard_cut") != "hard_cut")
    zoom_or_speed = sum(
        1
        for s in shots
        if abs(getattr(s, "push_in_zoom", 1.0) - 1.0) > 0.015 or abs(getattr(s, "speed_factor", 1.0) - 1.0) > 0.05
    )
    sfx_count = sum(1 for s in shots if getattr(s, "sfx_cue", "none") != "none")
    bridge_count = sum(1 for s in shots if getattr(s, "audio_bridge", "none") != "none")
    motion_layers = getattr(plan, "motion_layers", None) or (
        [plan.motion_graphics] if getattr(getattr(plan, "motion_graphics", None), "enabled", False) else []
    )
    motion_plate_count = sum(1 for ml in motion_layers if getattr(ml, "enabled", False))
    lut_intensity = float(getattr(getattr(plan, "color", None), "lut_intensity", 0.0))

    techniques_used = 0
    if edit_shot_count > raw_source_count or (avg_dur <= 3.6 and edit_shot_count >= 2):
        techniques_used += 1
    if non_hard_transitions >= 1:
        techniques_used += 1
    if zoom_or_speed >= 1:
        techniques_used += 1
    if motion_plate_count >= 1:
        techniques_used += 1
    if sfx_count >= 1 or bridge_count >= 1:
        techniques_used += 1
    if lut_intensity >= 0.20:
        techniques_used += 1

    return {
        "unique_visual_sources": raw_source_count,
        "edit_shot_count": edit_shot_count,
        "avg_shot_duration_s": avg_dur,
        "shot_duration_variety_std_s": dur_std,
        "non_hard_transitions": non_hard_transitions,
        "dynamic_zoom_or_speed_shots": zoom_or_speed,
        "motion_plates_active": motion_plate_count,
        "sfx_cues_scheduled": sfx_count,
        "audio_jl_bridges": bridge_count,
        "lut_intensity": round(lut_intensity, 2),
        "editorial_techniques_count": techniques_used,
        "avg_cut_beat_delta_ms": tech.get("avg_cut_beat_delta_ms"),
        "timed_dialogue": bool(getattr(plan, "timed_dialogue", False)),
    }


def _calibrate_editorial_score(
    *,
    raw_score: int,
    dim_scores: dict[str, int],
    observations: list[dict[str, Any]],
    weaknesses: list[str],
    rec_fix: str,
    contrib: dict[str, Any],
    tech: dict[str, Any],
) -> tuple[int, list[str], str, list[str]]:
    """Prevent unsupported 90+ scores and measure real editorial contribution vs raw playback."""
    score = max(0, min(100, int(raw_score)))
    cal_notes: list[str] = []
    out_weak = list(weaknesses)
    out_fix = rec_fix

    if dim_scores:
        weighted = round(sum(max(0, min(100, v)) for v in dim_scores.values()) / max(1, len(dim_scores)))
        if score > weighted + 6:
            score = weighted + 4
            cal_notes.append(f"Clamped inflated overall score ({raw_score}) near dimension mean ({weighted}).")
        low_dims = [k for k, v in dim_scores.items() if v < 74]
        if len(low_dims) >= 2 and score > 82:
            score = 82
            cal_notes.append(f"Capped <=82 because {len(low_dims)} rubric dimensions scored <74: {', '.join(low_dims)}.")

    # Respect a deliberate single take when the reviewer supplies evidence.
    if (
        not observations and contrib["edit_shot_count"] <= contrib["unique_visual_sources"]
        and contrib["motion_plates_active"] == 0
        and contrib["sfx_cues_scheduled"] == 0
        and contrib["dynamic_zoom_or_speed_shots"] == 0
    ):
        if score > 72:
            score = 72
            cal_notes.append("Anti-rubber-stamp cap (<=72): 1:1 static assembly with minimal editorial intervention.")
        msg = "Minimal editorial contribution: 1-cut-per-source playback lacks multi-beat pacing, graphics, and sound design."
        if msg not in out_weak:
            out_weak.append(msg)
        if out_fix == "none":
            out_fix = "tighten_pacing_and_recut"

    # Guard against unsupported 90+ claims lacking high multi-technique craft or concrete observations
    if score >= 90 and not observations:
        score = min(score, 84)
        cal_notes.append("Capped <90: exceptional rating requires time-coded observations.")

    if (
        contrib["edit_shot_count"] == 1
        and float(tech.get("duration_s", 0.0) or 0.0) > 8.0
        and contrib["dynamic_zoom_or_speed_shots"] == 0
        and contrib["motion_plates_active"] == 0
    ):
        score = min(score, 58)
        cal_notes.append("Weak-edit rejection (<=58): single static long take (>8s) lacks pacing, reframing, or visual storytelling.")
        msg = "Single static long take (>8s) lacks pacing cuts, dynamic reframing, or visual storytelling."
        if msg not in out_weak:
            out_weak.append(msg)
        if out_fix == "none":
            out_fix = "tighten_pacing_and_recut"

    if not contrib.get("timed_dialogue", False) and float(tech.get("integrated_lufs", -70.0) or -70.0) <= -34.0:
        score = min(score, 60)
        cal_notes.append("Weak-edit rejection (<=60): unintended near-silent audio mix without music or SFX energy.")
        msg = "Unintended near-silent audio mix lacks music, ambience, or SFX energy."
        if msg not in out_weak:
            out_weak.append(msg)
        if out_fix == "none":
            out_fix = "enhance_sfx_and_jl_bridges"

    luma_count = int(tech.get("luma_samples_count", 0) or 0)
    frozen_cnt = int(tech.get("frozen_gaps_count", 0) or 0)
    frozen_ratio = (frozen_cnt / max(1, luma_count)) if luma_count > 0 else 0.0
    if (frozen_cnt > 18 or frozen_ratio > 0.68) and score > 78:
        score = 78
        cal_notes.append(f"Capped <=78 due to sustained static/frozen playback ({frozen_cnt} gaps, ratio={frozen_ratio:.2f}).")
        if "Near-static visual intervals linger too long without cutting or framing motion." not in out_weak:
            out_weak.append("Near-static visual intervals linger too long without cutting or framing motion.")
        if out_fix == "none":
            out_fix = "tighten_pacing_and_recut"

    if not tech.get("strict_decode_ok", True) or tech.get("black_frames_fraction", 0.0) >= 0.08:
        score = min(score, 52)
        cal_notes.append("Hard technical cap <=52 due to decode or black-frame fault.")

    return score, out_weak[:6], out_fix, cal_notes


def evaluate_rendered_video(
    *,
    video_path: Path,
    plan: AutonomousProductionPlan,
    work_dir: Path,
    ai_hub: AIProviderHub | None = None,
    beats_s: list[float] | None = None,
    cut_times_s_override: list[float] | None = None,
    cue_ms: list[int] | None = None,
    multimodal_authorized: bool = True,
) -> EvaluationReport:
    """Run strict technical verification + dense 12-panel filmstrip & audio-synced editorial critique."""
    work_dir.mkdir(parents=True, exist_ok=True)
    qc_script = work_dir / "eval_qc.py"
    qc_cfg = work_dir / "eval_qc_cfg.json"
    sheet = work_dir / f"{video_path.stem}_eval_sheet.jpg"
    audio_prev = work_dir / f"{video_path.stem}_eval_audio_prev.wav"

    # Use exact rendered cut timestamps when supplied, otherwise derive from plan shots
    if cut_times_s_override:
        cut_times_s = [round(float(x), 3) for x in cut_times_s_override]
    else:
        cut_times_s = [0.0]
        t_acc = 0.0
        for idx, sh in enumerate(getattr(plan, "shots", []) or []):
            dur_s = max(0.6, (getattr(sh, "out_ms", 2500) - getattr(sh, "in_ms", 0)) / 1000.0 / max(0.25, getattr(sh, "speed_factor", 1.0)))
            if idx > 0:
                t_acc = max(0.0, t_acc - (getattr(sh, "transition_ms", 0) / 1000.0))
                cut_times_s.append(round(t_acc, 3))
            t_acc += dur_s

    qc_cfg.write_text(
        json.dumps(
            {
                "video_path": str(video_path),
                "sheet_path": str(sheet),
                "audio_preview_wav": str(audio_prev),
                "cut_times_s": cut_times_s,
                "cue_ms": cue_ms or [],
                "beats_s": beats_s or [],
            }
        ),
        encoding="utf-8",
    )
    qc_script.write_text(_TECH_AND_FILMSTRIP_SCRIPT, encoding="utf-8")
    proc = subprocess.run(
        studio_python(str(qc_script), str(qc_cfg), str(_REPO_ROOT)),
        capture_output=True, text=True, timeout=90, **SAFE_SUBPROCESS_KWARGS,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Technical QC failed: {proc.stderr[:300]}")
    tech = json.loads(proc.stdout)

    tech_ok = (
        tech["strict_decode_ok"]
        and tech["black_frames_fraction"] < 0.08
        and -22.0 <= tech["integrated_lufs"] <= -10.0
        and tech["true_peak_dbtp"] <= -0.5
    )

    contrib = _compute_editorial_contribution(plan, tech)
    # Deterministic honest base score reflecting editorial techniques rather than raw clip beauty
    base_score = 54 + min(24, contrib["editorial_techniques_count"] * 4) if tech_ok else 44
    summary = (
        f"Technical verification {'PASSED' if tech_ok else 'FAILED'} "
        f"({tech['duration_s']}s, {tech['integrated_lufs']} LUFS, {tech['true_peak_dbtp']} dBTP, "
        f"techniques={contrib['editorial_techniques_count']}/6); AI editorial critique unavailable."
    )
    weaknesses: list[str] = []
    if tech["mean_luma"] < 0.24:
        weaknesses.append("Rendered frames appear underexposed.")
    if tech["black_frames_fraction"] >= 0.08:
        weaknesses.append("Excessive near-black frames detected.")
    if tech["frozen_gaps_count"] > 4:
        weaknesses.append("Static low-motion intervals detected.")


    if not tech_ok:
        weaknesses.append(f"Technical gates failed (luma={tech['mean_luma']}, LUFS={tech['integrated_lufs']}, black={tech['black_frames_fraction']}).")
    rec_fix = (
        "lift_exposure_and_lut" if tech["mean_luma"] < 0.22
        else ("enhance_sfx_and_jl_bridges" if (not contrib.get("timed_dialogue") and tech["integrated_lufs"] <= -34.0)
              else ("tighten_pacing_and_recut" if (weaknesses or (contrib["edit_shot_count"] == 1 and tech["duration_s"] > 8.0 and contrib["dynamic_zoom_or_speed_shots"] == 0)) else "none"))
    )
    provider = "classical_technical_only"
    ai_active = False
    dim_scores: dict[str, int] = {}
    observations: list[dict[str, Any]] = []
    cal_notes: list[str] = []

    if ai_hub is not None and sheet.is_file():
        prompt = (
            "You are LeafRay's Hostile Senior Post-Production Supervisor & Quality Critic.\n"
            "Do NOT praise source footage beauty or basic H.264/AAC encoding! Score ONLY actual EDITORIAL CONTRIBUTION vs raw clips.\n"
            "Each tile is a full frame. Do not mistake the timestamp header or waveform for letterboxing. "
            "Inspect the attached 12-panel 4x3 chronological contact sheet (BEFORE/AFTER labels identify paired frames around ONE cut, bottom bar shows audio waveform, cut lines, and music beats) and compressed audio mix when present.\n"
            f"Shot boundaries in seconds excluding start: {[x for x in cut_times_s if x>0]}. "
            "Use these exact cut times. Do not infer a second cut from the neighboring panel. "
            f"Concept: {plan.creative_concept}\n"
            f"Reference Principle: {getattr(plan, 'research_reference_principle', '')}\n"
            f"Motion Overlay Safe Zone: {plan.motion_graphics.safe_zone}, Headline: {plan.motion_graphics.headline!r}\n"
            f"Measured Editorial Contribution vs Raw Sources:\n{json.dumps(contrib)}\n"
            f"Measured QC Telemetry: duration={tech['duration_s']}s, luma={tech['mean_luma']}, "
            f"avg_motion={tech.get('avg_frame_motion_diff')}, LUFS={tech['integrated_lufs']}, peak={tech['true_peak_dbtp']} dBTP, frozen_gaps={tech['frozen_gaps_count']}.\n"
            f"Temporal evidence: {json.dumps(tech.get('temporal', {}))}. "
            "The audio excerpt starts at zero. Never infer later dialogue fidelity from that excerpt. "
            "A nearest mix onset could be speech or music. It does not identify the effect. "
            "Assess continuity at measured cuts, overlay relevance to the story, and the visibility of action. "
            "Do not infer animation fluidity from stills. "
            "Luma changes at cuts and possible flashes are cues to inspect, not proof of defects. "
            "Use the same 100 point rubric on every preview. Narrative and edit continuity 25, "
            "composition and typography 20, motion and VFX integration 20, timing and audio evidence 15, "
            "creative purpose and consistency 20. Do not claim to hear absent audio or infer matte "
            "stability from stills. Flag uncertain findings as such. "
            "Choose one executable remedy or none. Put the affected moment first. "
            "Return only score, second, finding, fix. State one visible problem at that second. "
            "Keep all timestamps within the video and use only visible or measured evidence.\n"
            "Do NOT hand out 90+ scores lightly; only genuine broadcast-grade multi-layer storytelling earns 86+."
        )
        if getattr(plan, "timed_dialogue", False):
            prompt += (" Speech timing is locked. For visible snap-back after a push-in use smooth_camera_reset. "
                       "Otherwise prefer remove_distracting_effects, soften_vignette, "
                       "lift_exposure_and_lut, upgrade_color_and_optical or none.")
        is_local_qwen = bool(getattr(ai_hub.config, "allow_local_qwen", False))
        audio_list = None if is_local_qwen else ([audio_prev] if tech.get("audio_preview_ready") and audio_prev.is_file() else None)
        res = ai_hub.request_structured(
            task_kind="multimodal_creative_evaluation",
            prompt=prompt,
            schema=_eval_schema(float(tech["duration_s"])),
            image_paths=[sheet],
            audio_paths=audio_list,
            prefer_antigravity=False,
            effort="medium",
            escalation_effort="low",
            multimodal_authorized=multimodal_authorized,
            max_output_tokens=180 if is_local_qwen else 1600,
            temperature=0.2,
        )
        from jsonschema import Draft202012Validator
        if (res.ok and res.is_real_ai and res.payload and
                Draft202012Validator(_eval_schema(float(tech["duration_s"]))).is_valid(res.payload)
                and math.isfinite(res.payload["second"])):
            ai_active = True
            provider = f"{res.provider} ({res.model})"
            raw_score = int(res.payload["score"])
            summary = res.payload["finding"]
            rec_fix = res.payload["fix"]
            observations.append(dict(timestamp_s=round(res.payload["second"], 3), area="editorial", finding=summary))
            if rec_fix != "none":
                weaknesses.append(summary)
            base_score, weaknesses, rec_fix, cal_notes = _calibrate_editorial_score(
                raw_score=raw_score,
                dim_scores=dim_scores,
                observations=observations,
                weaknesses=weaknesses,
                rec_fix=rec_fix,
                contrib=contrib,
                tech=tech,
            )
        else:
            weaknesses.append(f"AI visual critic unavailable ({res.error_detail[:240]}).")

    is_weak_static = (
        contrib["edit_shot_count"] == 1
        and float(tech.get("duration_s", 0.0) or 0.0) > 8.0
        and contrib["dynamic_zoom_or_speed_shots"] == 0
        and contrib["motion_plates_active"] == 0
    )
    is_weak_silent = not contrib.get("timed_dialogue", False) and float(tech.get("integrated_lufs", -70.0) or -70.0) <= -34.0
    creative_ok = bool(ai_active and tech_ok and base_score >= 68 and not is_weak_static and not is_weak_silent)

    return EvaluationReport(
        technical_passed=tech_ok,
        strict_decode_ok=tech["strict_decode_ok"],
        duration_s=tech["duration_s"],
        integrated_lufs=tech["integrated_lufs"],
        true_peak_dbtp=tech["true_peak_dbtp"],
        black_frames_fraction=tech["black_frames_fraction"],
        frozen_gaps_count=tech["frozen_gaps_count"],
        overall_score=base_score,
        ai_artistic_critique_active=ai_active,
        critique_summary=summary,
        weaknesses=weaknesses,
        recommended_refinement=rec_fix,
        evaluator_provider=provider,
        contact_sheet_path=str(sheet),
        dimension_scores=dim_scores,
        observations=observations,
        editorial_contribution=contrib,
        calibration_applied=cal_notes,
        operator_authority_retained=True,
        mediainfo_tracks=int(tech.get("mediainfo_tracks", 0) or 0),
        temporal=tech.get("temporal", {}),
        creative_passed=creative_ok,
    )


def apply_bounded_refinement(
    plan: AutonomousProductionPlan,
    eval_report: EvaluationReport,
    *,
    footage_report: Any | None = None,
) -> tuple[AutonomousProductionPlan, bool]:
    """Apply structural within-project editorial refinement (zero cross-project RSI)."""
    fix = eval_report.recommended_refinement
    if plan.timed_dialogue and fix in {"trim_tail_tighter","replace_weak_window","tighten_pacing_and_recut",
                                       "reorder_story_arc","enhance_sfx_and_jl_bridges"}:
        return plan, False
    updated = plan.model_copy(deep=True)
    if fix == "smooth_camera_reset":
        if not (plan.timed_dialogue and eval_report.ai_artistic_critique_active and eval_report.observations):
            return plan, False
        at = round(eval_report.observations[0]["timestamp_s"] * 1000)
        for left, right in zip(updated.shots, updated.shots[1:]):
            if (left.asset_id == right.asset_id and left.out_ms == right.in_ms
                    and abs(at-right.in_ms) <= 350 and abs(left.push_in_zoom-1) > .015
                    and left.speed_factor == right.speed_factor == 1 and right.transition_in == "hard_cut"):
                left.push_in_zoom = 1.0
                updated.planning_notes.append(f"Removed camera reset at {right.in_ms} ms without retiming dialogue.")
                return updated, True
        return plan, False
    if (plan.timed_dialogue and eval_report.ai_artistic_critique_active and eval_report.observations
            and fix in {"remove_distracting_effects","reposition_or_upgrade_graphics","reposition_overlay_safe_zone"}):
        at = round(eval_report.observations[0]["timestamp_s"] * 1000)
        for index, layer in enumerate(updated.motion_layers):
            if layer.cue_ms is None or not layer.cue_ms <= at < layer.cue_ms + 2400:
                continue
            if layer.registry_id.startswith(("stat-", "section-", "fx-")):
                layer.registry_id = "lb-metric" if layer.registry_id.startswith("stat-") else "lb-callout"
                layer.rationale = f"Compact overlay preserves action at {at} ms"
                if index == 0:
                    updated.motion_graphics = layer
                updated.planning_notes.append(layer.rationale)
                return updated, True
    if fix in ("tighten_pacing_and_recut", "trim_tail_tighter", "replace_weak_window"):
        # Joining a forward overlap avoids replaying action. Preserve reverse
        # jumps, explicit transitions, distinct assets and deliberate speed changes.
        merged = []
        remap = {}
        for i, shot in enumerate(updated.shots):
            prev = merged[-1] if merged else None
            if (prev and prev.asset_id == shot.asset_id and shot.transition_in == "hard_cut"
                    and prev.in_ms < shot.in_ms <= prev.out_ms - 250 and shot.out_ms > prev.out_ms
                    and prev.speed_factor == shot.speed_factor and shot.out_ms - prev.in_ms <= 7000):
                prev.out_ms = shot.out_ms
            else:
                merged.append(shot)
            remap[i] = len(merged)-1
        if len(merged) < len(updated.shots):
            updated.shots = merged
            for layer in updated.motion_layers:
                if layer.shot_index in remap:
                    layer.shot_index = remap[layer.shot_index]
            updated.target_duration_s = min(120, max(.5, sum(
                (s.out_ms-s.in_ms)/s.speed_factor-s.transition_ms for s in merged) / 1000))
            updated.planning_notes.append("Joined overlapping source ranges to remove repeated action.")
            return updated, True
    if fix == "none":
        return plan, False
    if fix in ("replace_weak_window", "remove_distracting_effects"):
        if not eval_report.observations:
            return plan, False
        target = float(eval_report.observations[0]["timestamp_s"]) * 1000
        cursor = 0.0
        for index, shot in enumerate(updated.shots):
            cursor += (shot.out_ms-shot.in_ms)/shot.speed_factor - shot.transition_ms
            if cursor > target:
                break
        if fix == "remove_distracting_effects":
            shot.effects = []
            shot.transition_in, shot.transition_ms, shot.sfx_cue = "hard_cut", 0, "none"
            shot.push_in_zoom = 1.0
        else:
            clip = next((c for c in getattr(footage_report, "clips", []) if c.asset_id == shot.asset_id), None)
            alternatives = [w for w in getattr(clip, "best_windows", []) if w.is_usable and w.duration_ms >= 1500
                            and all(w.end_ms <= s.in_ms or w.start_ms >= s.out_ms for s in updated.shots
                                    if s.asset_id == shot.asset_id)]
            if not alternatives:
                return plan, False
            best = max(alternatives, key=lambda w: w.quality_score)
            span = min(best.duration_ms, shot.out_ms-shot.in_ms)
            shot.in_ms, shot.out_ms = best.start_ms, best.start_ms + span
        if updated == plan:
            return plan, False
        updated.planning_notes.append(f"{fix} at {target:.0f} ms on shot {index+1}")
        return updated, True
    if fix == "lift_exposure_and_lut" and plan.timed_dialogue and not eval_report.ai_artistic_critique_active:
        # A low overall mean alone does not justify a global regrade. Protect
        # fades to black and shots with bright sections. Try only the darkest
        # qualifying interval and keep the shared LUT and dialogue untouched.
        windows = eval_report.temporal.get("shot_luma", [])
        if (not plan.shots or eval_report.temporal.get("fps") != 30
                or [w["start"] for w in windows] != [round(s.in_ms*.03) for s in plan.shots]
                or any(s.speed_factor != 1 or s.transition_in != "hard_cut" for s in plan.shots)
                or any(a.out_ms != b.in_ms for a,b in zip(plan.shots, plan.shots[1:]))):
            return plan, False
        candidates = [(w["median"], i) for i, w in enumerate(windows)
                      if w["samples"] >= 8 and .04 <= w["median"] < .22 and w["bright"] < .32
                      and plan.shots[i].exposure_gain == 0]
        if not candidates:
            return plan, False
        median, index = min(candidates)
        shot = updated.shots[index]
        shot.exposure_gain = round(min(.06, .24 - median), 4)
        updated.planning_notes.append(f"Local exposure trial {shot.in_ms}-{shot.out_ms} ms, median {median}.")
        return AutonomousProductionPlan.model_validate(updated.model_dump()), True
    if fix == "lift_exposure_and_lut":
        updated.color.lut_intensity = max(0.28, updated.color.lut_intensity - 0.12)
        updated.color.contrast_boost = max(1.00, updated.color.contrast_boost - 0.02)
        for s in updated.shots:
            s.exposure_gain = min(0.18, s.exposure_gain + 0.06)
        updated.planning_notes.append("Refinement: lifted shot exposure and balanced LUT intensity.")
        return updated, True

    if fix == "upgrade_color_and_optical":
        updated.color.lut_intensity = max(0.42, min(0.68, updated.color.lut_intensity + 0.08))
        updated.color.warmth_shift = max(-0.12, min(0.14, updated.color.warmth_shift + 0.04))
        updated.color.halation_strength = max(0.22, min(0.36, updated.color.halation_strength + 0.06))
        for s in updated.shots:
            if s.narrative_act in ("climax", "resolution") and "halation" not in s.effects:
                s.effects = (s.effects + ["halation"])[:6]
            if s.narrative_act == "climax" and "light_leak" not in s.effects:
                s.effects = (s.effects + ["light_leak"])[:6]
        updated.planning_notes.append("Refinement: upgraded highlight halation, warm color balance, and climax optical accents.")
        return updated, True

    if fix == "soften_vignette":
        updated.color.vignette_strength = max(0.06, updated.color.vignette_strength * 0.5)
        updated.color.grain_strength = max(2.0, updated.color.grain_strength * 0.7)
        updated.planning_notes.append("Refinement: softened edge vignette and optical grain.")
        return updated, True

    if fix in ("reposition_overlay_safe_zone", "reposition_or_upgrade_graphics"):
        order = ["bottom_left", "bottom_right", "top_left", "top_right"]
        cur = updated.motion_graphics.safe_zone
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "top_left"
        updated.motion_graphics.safe_zone = nxt  # type: ignore[assignment]
        if updated.motion_layers:
            seen_heads: set[str] = set()
            for idx_ml, ml in enumerate(updated.motion_layers):
                if ml.safe_zone == cur:
                    ml.safe_zone = order[(order.index(cur) + 1 + idx_ml) % len(order)]  # type: ignore[assignment]
                if ml.headline in seen_heads:
                    ml.headline = f"{ml.eyebrow.title()} · {ml.placement.replace('_', ' ').title()}"[:64]
                seen_heads.add(ml.headline)
                if idx_ml == 0 and ml.style in ("editorial_callout", "kinetic_typography"):
                    ml.style = "custom_authored"
        elif fix == "reposition_or_upgrade_graphics":
            mg = MotionGraphicDecision(
                enabled=True,
                style="custom_authored",
                safe_zone=nxt,  # type: ignore[arg-type]
                eyebrow=updated.niche[:32].upper(),
                headline=updated.creative_concept.split(".")[0][:42],
                subline=updated.narrative_arc[:56],
                placement="opening_beat",
                duration_ms=2600,
                custom_brief="Minimal animated hairline accent and crisp staggered headline in clean corner zone.",
                rationale="Refinement: added custom authored opening plate into clean zone.",
            )
            updated.motion_graphics = mg
            updated.motion_layers = [mg]
        updated.planning_notes.append(f"Refinement: upgraded/repositioned non-duplicate graphics into clean zone {nxt}.")
        return updated, True

    if fix == "reorder_story_arc":
        hint_order = list(getattr(footage_report, "story_order_hint", []) or [])
        shots = list(updated.shots)
        if len(shots) >= 3:
            if hint_order:
                rank_map = {aid: i for i, aid in enumerate(hint_order)}
                shots.sort(key=lambda s: (rank_map.get(s.asset_id, 99), s.in_ms))
            # Prevent identical back-to-back clip sources where multiple sources exist
            arranged: list[ShotPlan] = []
            pool = list(shots)
            while pool:
                prev_id = arranged[-1].asset_id if arranged else None
                pick_i = next((i for i, cand in enumerate(pool) if cand.asset_id != prev_id), 0)
                cand = pool.pop(pick_i)
                arranged.append(cand)
            acts = ["opening", "development", "climax", "resolution"]
            roles = ["hook", "establish", "detail", "hero", "resolve"]
            n_arr = len(arranged)
            for i, s in enumerate(arranged):
                act_idx = min(3, (i * 4) // max(1, n_arr))
                s.narrative_act = acts[act_idx]  # type: ignore[arg-type]
                if i == 0:
                    s.role = "hook"
                    s.transition_in = "hard_cut"
                    s.transition_ms = 0
                elif i == n_arr - 1:
                    s.role = "resolve"
                elif s.narrative_act == "climax":
                    s.role = "hero"
                else:
                    s.role = roles[1 + (i % 2)]  # type: ignore[arg-type]
                if i > 0 and s.transition_in == "hard_cut" and (s.out_ms - s.in_ms) >= 1900:
                    s.transition_in = "smoothleft" if i % 2 == 1 else "DirectionalWarp"
                    s.transition_ms = 280
                if abs(s.push_in_zoom - 1.0) <= 0.015:
                    s.push_in_zoom = 1.08 if i % 2 == 0 else 0.94
                if s.audio_bridge == "none" and i > 0:
                    s.audio_bridge = "j_cut" if i % 2 == 1 else "l_cut"
            updated.shots = arranged
            updated.planning_notes.append("Refinement: reordered shots along causal story progression with alternating cuts & camera motion.")
            return updated, True

    if fix == "enhance_sfx_and_jl_bridges":
        updated.audio.use_licensed_music = True
        updated.audio.use_contextual_foley = True
        updated.audio.beat_sync_cuts = True
        for i, s in enumerate(updated.shots):
            if i > 0:
                if s.sfx_cue == "none":
                    s.sfx_cue = "whoosh" if s.transition_in != "hard_cut" else ("sub_impact" if s.narrative_act == "climax" else "pop")
                if s.audio_bridge == "none":
                    s.audio_bridge = "j_cut" if i % 2 == 1 else "l_cut"
        updated.planning_notes.append("Refinement: activated licensed music bed, J/L audio bridges, and transition SFX punctuation.")
        return updated, True

    if fix == "tighten_pacing_and_recut":
        if len(updated.shots) == 1 and (updated.shots[0].out_ms - updated.shots[0].in_ms) > 7000 and not plan.timed_dialogue:
            s0 = updated.shots[0]
            a, b = s0.in_ms, s0.out_ms
            span = b - a
            t1 = a + round(span * 0.34)
            t2 = a + round(span * 0.72)
            updated.shots = [
                s0.model_copy(update={"role": "hook", "narrative_act": "opening", "in_ms": a, "out_ms": t1, "zoom_start": 1.0, "zoom_end": 1.08, "push_in_zoom": 1.08, "reframe_target": "subject_follow", "transition_in": "hard_cut", "transition_ms": 0}),
                s0.model_copy(update={"role": "hero", "narrative_act": "climax", "in_ms": t1, "out_ms": t2, "zoom_start": 1.08, "zoom_end": 1.15, "push_in_zoom": 1.15, "reframe_target": "upper_body", "transition_in": "smoothleft", "transition_ms": 280, "sfx_cue": "whoosh"}),
                s0.model_copy(update={"role": "resolve", "narrative_act": "resolution", "in_ms": t2, "out_ms": b, "zoom_start": 1.12, "zoom_end": 1.0, "push_in_zoom": 1.12, "reframe_target": "wide_preserve", "transition_in": "fade", "transition_ms": 260, "sfx_cue": "sub_impact"}),
            ]
            updated.planning_notes.append("Split overly long static take into 3 narrative beats with dynamic reframing.")
            return updated, True
        # Trim one overlong silent visual without manufacturing a new transition or SFX.
        by_id = {c.asset_id: c for c in getattr(footage_report, "clips", [])}
        eligible = [s for s in updated.shots if s.out_ms-s.in_ms >= 2200
                    and getattr(getattr(by_id.get(s.asset_id), "audio_telemetry", None),
                                "audio_character", "") != "speech_or_foreground_foley"]
        if eligible:
            longest = max(eligible, key=lambda s: (s.out_ms-s.in_ms)/s.speed_factor)
            longest.out_ms -= min(600, (longest.out_ms-longest.in_ms)//7)
            updated.planning_notes.append("Trimmed a long hold while preserving the original cut order.")
            return updated, True

    if fix == "trim_tail_tighter":
        changed = False
        for s in updated.shots:
            if s.out_ms - s.in_ms > 2400:
                s.out_ms -= 400
                changed = True
        if changed:
            updated.planning_notes.append("Refinement: tightened long shot tails.")
            return updated, True

    return plan, False


def compare_candidates_editorial(
    *,
    eval_a: EvaluationReport,
    eval_b: EvaluationReport,
    original_timeline_id: str,
    alternative_timeline_id: str,
    original_sha: str,
    alternative_sha: str,
    trigger: str,
) -> tuple[bool, dict[str, Any]]:
    """Honest Candidate A vs Candidate B selection checking both technical QC & editorial contribution."""
    no_regression = (
        eval_b.technical_passed
        and eval_b.strict_decode_ok
        and eval_b.temporal.get("flash_count", 0) <= eval_a.temporal.get("flash_count", 0)
        and eval_b.black_frames_fraction <= eval_a.black_frames_fraction + 0.01
        and eval_b.frozen_gaps_count <= eval_a.frozen_gaps_count + 1
    )
    evidence_fields = ("frames", "fps", "sample_frames", "audio_samples", "audio_excerpt_s")
    comparable = (all(eval_a.temporal.get(k) == eval_b.temporal.get(k) for k in evidence_fields)
                  and eval_a.evaluator_provider == eval_b.evaluator_provider
                  and eval_a.rubric == eval_b.rubric
                  and eval_a.dimension_scores.keys() == eval_b.dimension_scores.keys()
                  and eval_a.ai_artistic_critique_active == eval_b.ai_artistic_critique_active)
    technical_gain = (eval_b.black_frames_fraction < eval_a.black_frames_fraction
                      or eval_b.frozen_gaps_count < eval_a.frozen_gaps_count)
    better = (eval_b.overall_score > eval_a.overall_score if eval_a.ai_artistic_critique_active
              else technical_gain)
    select_b = bool(no_regression and original_sha != alternative_sha
                    and comparable and (not eval_a.technical_passed or better))
    decision = "selected_refined_reedit" if select_b else "preserved_original_no_improvement"
    evidence = {
        "original_timeline_id": original_timeline_id,
        "alternative_timeline_id": alternative_timeline_id,
        "selected_timeline_id": alternative_timeline_id if select_b else original_timeline_id,
        "original_preview_sha256": original_sha,
        "alternative_preview_sha256": alternative_sha,
        "decision": decision,
        "refinement_trigger": trigger,
        "comparable_reviews": comparable,
        "review_evidence": {
            name: {"reviewer": report.evaluator_provider, "ai": report.ai_artistic_critique_active,
                   "rubric": report.rubric if report.ai_artistic_critique_active else "local_technical",
                   "score": report.overall_score, "temporal": report.temporal,
                   "technical_passed": report.technical_passed, "observations": report.observations,
                   "black_fraction": report.black_frames_fraction, "frozen_gaps": report.frozen_gaps_count,
                   "integrated_lufs": report.integrated_lufs, "recommended": report.recommended_refinement}
            for name, report in (("original", eval_a), ("refined", eval_b))
        },
        "scores": {"original": eval_a.overall_score, "refined": eval_b.overall_score} if comparable else {},
        "dimension_comparison": {"original": eval_a.dimension_scores, "refined": eval_b.dimension_scores},
        "editorial_contribution_comparison": {
            "original": eval_a.editorial_contribution,
            "refined": eval_b.editorial_contribution,
        },
        "operator_authority_retained": True,
    }
    return select_b, evidence
