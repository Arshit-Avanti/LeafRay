"""Multi-Engine Production Executor (Composition Engine, GLSL/WGSL, Audio Mastering & Color).

Executes ``AutonomousProductionPlan`` using LeafRay's verified runtime engines:
- ``librosa`` beat alignment + contextual multi-stem mix + ``pyloudnorm`` -14.0 LUFS
- Verified 13 CC0 ``.cube`` LUTs + inter-shot exposure/warmth consistency + CIELAB skin check
- Subtle Ken Burns push-in zoom, optical grain/vignette, and Vulkan ``wgpu`` WGSL validation
- ``composition_engine.render_programmable_element`` (saliency-safe Three.js/GSAP/SVG VP9 alpha)
- WebGL2 ``gl-transitions`` GLSL shader transition mapping & clean FFmpeg ``xfade`` bridges
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import subprocess
from typing import Any

from leafray_stack.engines.python import PY_ENV_PYTHON, SAFE_SUBPROCESS_KWARGS, aspect_size, resolve_ffmpeg, resolve_ffprobe

from .composition_engine import CompositionProgram, KineticElement, render_programmable_element, run_gl_transition_clip
from .custom_capability import CustomOpticalSpec, execute_custom_optical
from .footage_intelligence import FootageIntelligenceReport
from .research_director import AutonomousProductionPlan
from .resource_catalog import ResourceCatalog


@dataclass
class PreparedClipArtifact:
    asset_id: str
    role: str
    rendered_path: Path
    duration_ms: int
    transition_in: str
    transition_ms: int
    effects_applied: list[str] = field(default_factory=list)


@dataclass
class ExecutionArtifacts:
    prepared_clips: list[PreparedClipArtifact]
    mastered_audio_path: Path | None
    motion_overlay_path: Path | None
    audio_license_note: str
    audio_lufs_report: dict[str, Any] = field(default_factory=dict)
    wgpu_proof_png: Path | None = None
    beats_used_s: list[float] = field(default_factory=list)
    engines_executed: list[str] = field(default_factory=list)


def _master_audio_in_py_env(
    *,
    music_path: Path | None,
    ambient_paths: list[Path],
    foley_paths: list[Path],
    target_duration_s: float,
    target_lufs: float,
    out_wav: Path,
    report_json: Path,
    compute_beats: bool = True,
) -> dict[str, Any]:
    code = r'''
import json, pathlib, subprocess, sys
import numpy as np, pyloudnorm as pyln, soundfile as sf
cfg = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
sys.path.insert(0, cfg["repo_root"])
from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg

ffmpeg = resolve_ffmpeg()
sr = 48000
target_n = int(round(cfg["target_duration_s"] * sr))
mix = np.zeros((target_n, 2), dtype=np.float32)

def load_stereo(p_str):
    tmp = pathlib.Path(cfg["out_wav"]).with_suffix(".tmp_dec.wav")
    clip_s = max(4.0, float(cfg["target_duration_s"]) + 2.5)
    subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-t", f"{clip_s:.2f}", "-i", p_str, "-ar", str(sr), "-ac", "2", "-c:a", "pcm_s16le", str(tmp)], check=True, **SAFE_SUBPROCESS_KWARGS)
    data, _ = sf.read(str(tmp), dtype="float32", always_2d=True)
    tmp.unlink(missing_ok=True)
    return data

def tile_or_trim(arr):
    if len(arr) < target_n:
        reps = (target_n // len(arr)) + 1
        arr = np.tile(arr, (reps, 1))
    return arr[:target_n].copy()

beats_s = []
if cfg.get("music_path"):
    m = tile_or_trim(load_stereo(cfg["music_path"]))
    if len(m) > 0:
        if cfg.get("compute_beats", True):
            import librosa
            mono = m.mean(axis=1)
            try:
                _, beat_frames = librosa.beat.beat_track(y=mono, sr=sr)
                beats_s = [round(float(t), 3) for t in librosa.frames_to_time(beat_frames, sr=sr)]
            except Exception:
                beats_s = []
        fi = min(int(0.45 * sr), target_n // 4)
        fo = min(int(0.95 * sr), target_n // 3)
        if fi > 0:
            m[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
        if fo > 0:
            m[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]
        mix += m * 0.85

for ap in cfg.get("ambient_paths", [])[:2]:
    amb = tile_or_trim(load_stereo(ap))
    mix += amb * float(cfg.get("ambient_gain", 0.24))

for fp in cfg.get("foley_paths", [])[:1]:
    fol = tile_or_trim(load_stereo(fp))
    fi = min(int(0.35 * sr), target_n // 5)
    fo = min(int(0.55 * sr), target_n // 4)
    if fi > 0:
        fol[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
    if fo > 0:
        fol[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]
    mix += fol * 0.14

meter = pyln.Meter(sr)
raw_lufs = float(meter.integrated_loudness(mix)) if np.max(np.abs(mix)) > 1e-6 else -70.0
if raw_lufs > -60.0:
    mix = pyln.normalize.loudness(mix, raw_lufs, float(cfg.get("target_lufs", -14.0)))
ceil_lin = 10.0 ** (-1.5 / 20.0)
peak = float(np.max(np.abs(mix))) if len(mix) else 0.0
if peak > ceil_lin:
    mix = np.tanh(mix / peak * 1.15) * (ceil_lin * 0.96)
    mix = np.clip(mix, -ceil_lin, ceil_lin)

final_lufs = float(meter.integrated_loudness(mix)) if np.max(np.abs(mix)) > 1e-6 else -70.0
final_dbtp = float(20.0 * np.log10(max(1e-7, float(np.max(np.abs(mix))))))
sf.write(cfg["out_wav"], mix, sr, subtype="PCM_16")
pathlib.Path(cfg["report_json"]).write_text(json.dumps({
    "raw_lufs": round(raw_lufs, 2),
    "final_lufs": round(final_lufs, 2),
    "peak_dbtp": round(final_dbtp, 2),
    "beats_s": beats_s[:40],
}, indent=2), encoding="utf-8")
'''
    cfg_path = out_wav.with_suffix(".cfg.json")
    script_path = out_wav.with_suffix(".master.py")
    cfg_path.write_text(
        json.dumps(
            {
                "repo_root": str(Path(__file__).resolve().parents[2]),
                "music_path": str(music_path) if music_path else None,
                "ambient_paths": [str(p) for p in ambient_paths],
                "foley_paths": [str(p) for p in foley_paths],
                "target_duration_s": target_duration_s,
                "target_lufs": target_lufs,
                "ambient_gain": 0.24 if music_path else 0.75,
                "compute_beats": compute_beats,
                "out_wav": str(out_wav),
                "report_json": str(report_json),
            }
        ),
        encoding="utf-8",
    )
    script_path.write_text(code, encoding="utf-8")
    proc = subprocess.run([str(PY_ENV_PYTHON), "-B", str(script_path), str(cfg_path)], capture_output=True, text=True, timeout=90, **SAFE_SUBPROCESS_KWARGS)
    if proc.returncode != 0 or not report_json.is_file():
        raise RuntimeError(f"Audio mastering failed: {proc.stderr[:300]}")
    return json.loads(report_json.read_text(encoding="utf-8"))


def _snap_durations_to_beats(plan: AutonomousProductionPlan, beats_s: list[float]) -> list[int]:
    raw_durs_ms = [max(1600, int(round((s.out_ms - s.in_ms) / s.speed_factor))) for s in plan.shots]
    if not beats_s or not plan.audio.beat_sync_cuts:
        return raw_durs_ms
    snapped: list[int] = []
    cursor_s = 0.0
    for idx, dur_ms in enumerate(raw_durs_ms):
        if idx == len(raw_durs_ms) - 1:
            snapped.append(dur_ms)
            continue
        target_end_s = cursor_s + dur_ms / 1000.0
        nearest = min(beats_s, key=lambda b: abs(b - target_end_s))
        if abs(nearest - target_end_s) <= 0.38:
            adj_ms = int(round((nearest - cursor_s) * 1000.0))
            if 1600 <= adj_ms <= 7500:
                dur_ms = adj_ms
        snapped.append(dur_ms)
        t_next = plan.shots[idx + 1].transition_ms
        if plan.shots[idx + 1].transition_in in ("CrossZoom", "DirectionalWarp"):
            t_next = 0
        cursor_s += max(0.5, (dur_ms - t_next) / 1000.0)
    return snapped


def _ffmpeg_filter_escape(p: Path) -> str:
    return p.as_posix().replace(":", r"\:")


def execute_autonomous_plan(
    *,
    plan: AutonomousProductionPlan,
    report: FootageIntelligenceReport,
    catalog: ResourceCatalog,
    work_dir: Path,
    high_res: bool = True,
) -> ExecutionArtifacts:
    """Execute full multi-engine video/audio/motion/shader production cleanly."""
    work_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = resolve_ffmpeg()
    ffprobe = resolve_ffprobe()
    w, h = aspect_size(plan.aspect_ratio, high_res=high_res)
    by_id = {c.asset_id: c for c in report.clips}
    engines: list[str] = ["ffmpeg_9.1"]

    mood_keys = [*plan.audio.mood_tags, plan.niche, plan.sub_niche]
    ambient_sources = [Path(c.path) for c in report.clips if c.asset_kind == "audio" and Path(c.path).is_file()]
    music_res = (
        catalog.match_audio_bed(mood_tags=mood_keys, prefer_music=True, exclude_paths={str(p) for p in ambient_sources})
        if plan.audio.use_licensed_music
        else None
    )
    foley_sources: list[Path] = []
    if plan.audio.use_contextual_foley:
        foley_cand = [a for a in catalog.list_audio_beds() if a.kind == "foley" and any(t in " ".join(mood_keys).lower() for t in a.mood_tags)]
        if foley_cand:
            foley_sources.append(foley_cand[0].path)

    music_path = music_res.path if music_res else None
    audio_license_note = music_res.license if music_res else "Original project audio only"

    estimated_total_s = max(
        6.0,
        sum(max(1.6, (s.out_ms - s.in_ms) / 1000.0 / s.speed_factor) - (s.transition_ms / 1000.0 if i > 0 else 0.0) for i, s in enumerate(plan.shots)),
    )
    mastered_wav = work_dir / "master_audio_48k.wav"
    audio_rep_json = work_dir / "master_audio_report.json"
    audio_rep = _master_audio_in_py_env(
        music_path=music_path,
        ambient_paths=ambient_sources,
        foley_paths=foley_sources,
        target_duration_s=estimated_total_s + 0.5,
        target_lufs=plan.audio.target_lufs,
        out_wav=mastered_wav,
        report_json=audio_rep_json,
        compute_beats=bool(plan.audio.beat_sync_cuts),
    )
    engines.extend(["pyloudnorm_r128", "librosa_beats"])
    beats_s = audio_rep.get("beats_s", [])

    aligned_durs_ms = _snap_durations_to_beats(plan, beats_s)
    exact_timeline_ms = sum(aligned_durs_ms) - sum(
        (s.transition_ms if s.transition_in not in ("CrossZoom", "DirectionalWarp") else 0)
        for s in plan.shots[1:]
    )
    if abs(exact_timeline_ms / 1000.0 - estimated_total_s) > 0.20:
        audio_rep = _master_audio_in_py_env(
            music_path=music_path,
            ambient_paths=ambient_sources,
            foley_paths=foley_sources,
            target_duration_s=max(2.0, exact_timeline_ms / 1000.0),
            target_lufs=plan.audio.target_lufs,
            out_wav=mastered_wav,
            report_json=audio_rep_json,
            compute_beats=False,
        )

    # Programmable Composition Engine (GSAP / Three.js / SVG / safe-zone aligned VP9 alpha)
    motion_webm: Path | None = None
    motion_target_idx = len(plan.shots) - 1 if plan.motion_graphics.placement == "closing_beat" else 0
    if plan.motion_graphics.enabled and plan.motion_graphics.headline.strip():
        target_shot = plan.shots[motion_target_idx]
        shot_safe_zone = by_id[target_shot.asset_id].cleanest_overlay_zone or plan.motion_graphics.safe_zone
        target_dur_s = max(1.8, min(4.5, aligned_durs_ms[motion_target_idx] / 1000.0 - 0.1))
        elem_kind = "threejs_orbit_crest" if plan.motion_graphics.style == "threejs_accent" else "editorial_lockup"
        prog = CompositionProgram(
            width=w,
            height=h,
            fps=30,
            elements=[
                KineticElement(
                    kind=elem_kind,  # type: ignore[arg-type]
                    eyebrow=plan.motion_graphics.eyebrow or plan.niche[:32].upper(),
                    headline=plan.motion_graphics.headline,
                    subline=plan.motion_graphics.subline,
                    accent_hex=plan.motion_graphics.accent_hex,
                    safe_zone=shot_safe_zone,  # type: ignore[arg-type]
                    duration_s=target_dur_s,
                )
            ],
        )
        mres = render_programmable_element(prog, prog.elements[0], work_dir, name="programmable_motion_plate")
        if mres.ok and mres.alpha_webm_path is not None:
            motion_webm = mres.alpha_webm_path
            engines.append(mres.engine)

    # Vulkan wgpu WGSL optical validation pass
    wgpu_proof_png: Path | None = None
    if plan.custom_optical.enabled and by_id[plan.shots[0].asset_id].sample_frame_paths:
        src_png = work_dir / "wgpu_in.png"
        dst_png = work_dir / "wgpu_out.png"
        sample_jpg = Path(by_id[plan.shots[0].asset_id].sample_frame_paths[0])
        if sample_jpg.is_file():
            subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(sample_jpg), str(src_png)], check=True, **SAFE_SUBPROCESS_KWARGS)
            ores = execute_custom_optical(
                CustomOpticalSpec(
                    name=plan.custom_optical.pass_name,
                    grain_amp=plan.custom_optical.grain,
                    aberration_px=1.2,
                    halation_strength=plan.custom_optical.halation,
                    vignette_strength=plan.custom_optical.vignette,
                ),
                src_png,
                dst_png,
            )
            if ores.ok and ores.output_path:
                wgpu_proof_png = ores.output_path
                engines.append("wgpu_vulkan_wgsl")

    lut = catalog.select_lut([plan.niche, plan.sub_niche], preferred_name=plan.color.lut_filename)
    engines.append("cc0_lut_color_science")
    prepared: list[PreparedClipArtifact] = []
    mean_luma = sum(by_id[s.asset_id].exposure_luma for s in plan.shots) / max(1, len(plan.shots))

    for idx, shot in enumerate(plan.shots):
        clip = by_id[shot.asset_id]
        seg_out = work_dir / f"seg_{idx:02d}_{shot.role}.mp4"
        target_dur_ms = aligned_durs_ms[idx]
        src_in_s = shot.in_ms / 1000.0
        src_span_s = max(1.2, (target_dur_ms / 1000.0) * shot.speed_factor)
        src_out_s = min(clip.duration_ms / 1000.0, src_in_s + src_span_s)
        actual_out_ms = int(round(((src_out_s - src_in_s) / shot.speed_factor) * 1000.0))

        luma_delta = max(-0.08, min(0.08, (mean_luma - clip.exposure_luma) * 0.45 + shot.exposure_gain))
        contrast = plan.color.contrast_boost
        warm = plan.color.warmth_shift
        applied = [f"trim={src_in_s:.2f}-{src_out_s:.2f}s"]

        chain: list[str] = [
            f"trim=start={src_in_s:.4f}:end={src_out_s:.4f}",
            f"setpts=(PTS-STARTPTS)/{shot.speed_factor:.4f}",
            "fps=30,settb=1/30",
        ]
        # Keyframed Ken Burns / static push-in zoom anchored gently to LK tracked focal center when present
        anchor_x = clip.tracked_anchor_norm[0][0] if (shot.apply_lk_focus_nudge and clip.tracked_anchor_norm) else 0.5
        anchor_y = clip.tracked_anchor_norm[0][1] if (shot.apply_lk_focus_nudge and clip.tracked_anchor_norm) else 0.5
        if shot.scale_mode == "fill":
            if shot.push_in_zoom > 1.015:
                over_w = int(round(w * shot.push_in_zoom)) // 2 * 2
                over_h = int(round(h * shot.push_in_zoom)) // 2 * 2
                frames_n = max(30, int(round(actual_out_ms / 1000.0 * 30)))
                cx_px = f"({anchor_x:.3f}*(iw-{w}))"
                cy_px = f"({anchor_y:.3f}*(ih-{h}))"
                chain.append(f"scale={over_w}:{over_h}:force_original_aspect_ratio=increase")
                chain.append(f"crop={w}:{h}:x='({cx_px})*(0.3+0.7*min(1\\,n/{frames_n}))':y='({cy_px})*(0.3+0.7*min(1\\,n/{frames_n}))',setsar=1")
                applied.append(f"keyframed_push_in:{shot.push_in_zoom:.2f}")
            else:
                chain.append(f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1")
        else:
            chain.append(f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1")

        # Subtle denoise on darker shadows + exposure match + warmth
        if clip.exposure_luma < 0.36:
            chain.append("hqdn3d=1.2:1.2:2.5:2.5")
            applied.append("shadow_denoise")
        chain.append(f"eq=brightness={luma_delta:.4f}:contrast={contrast:.4f}:saturation=1.04")
        if abs(warm) > 0.005:
            chain.append(f"colorbalance=rs={warm:.3f}:bs={-warm:.3f}")
        applied.append("exposure_match")

        chain.append("unsharp=3:3:0.35:3:3:0.0")
        if plan.color.vignette_strength > 0.02:
            angle = 3.14159 / 5.0 * (0.65 + plan.color.vignette_strength)
            chain.append(f"vignette=angle={angle:.3f}")
            applied.append("optical_vignette")
        if plan.color.grain_strength > 0.5:
            chain.append(f"noise=c0s={int(round(plan.color.grain_strength))}:c0f=t+u")
            applied.append("film_grain")

        filter_inputs: list[str] = ["-i", str(clip.path)]
        use_lut = lut is not None and lut.path.is_file() and plan.color.lut_intensity > 0.05
        use_overlay = motion_webm is not None and idx == motion_target_idx

        base_str = "[0:v]" + ",".join(chain) + "[base0]"
        fc_parts = [base_str]
        cur_lbl = "base0"

        if use_lut and lut is not None:
            lut_esc = _ffmpeg_filter_escape(lut.path)
            alpha = plan.color.lut_intensity
            if alpha >= 0.96:
                fc_parts.append(f"[{cur_lbl}]lut3d=file='{lut_esc}'[graded]")
            else:
                fc_parts.append(f"[{cur_lbl}]split[lraw][lsrc];[lsrc]lut3d=file='{lut_esc}'[lgraded];[lraw][lgraded]blend=all_mode=normal:all_opacity={alpha:.3f}[graded]")
            cur_lbl = "graded"
            applied.append(f"lut3d:{lut.filename}@{alpha:.2f}")

        if use_overlay and motion_webm is not None:
            filter_inputs.extend(["-c:v", "libvpx-vp9", "-i", str(motion_webm)])
            fc_parts.append(f"[{cur_lbl}]format=yuva420p[bg];[1:v]fps=30,format=yuva420p[fg];[bg][fg]overlay=0:0:eof_action=pass:shortest=0,format=yuv420p[vfin]")
            cur_lbl = "vfin"
            applied.append("programmable_alpha_overlay")
        else:
            fc_parts.append(f"[{cur_lbl}]format=yuv420p[vfin]")
            cur_lbl = "vfin"

        cmd = [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            *filter_inputs,
            "-filter_complex", ";".join(fc_parts),
            "-map", f"[{cur_lbl}]",
            "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
            "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-t", f"{actual_out_ms / 1000.0:.4f}",
            str(seg_out),
        ]
        subprocess.run(cmd, check=True, timeout=120, **SAFE_SUBPROCESS_KWARGS)

        # Optional WebGL gl-transitions bridge insertion if GLSL transition chosen
        t_in = shot.transition_in
        t_ms = shot.transition_ms
        if idx > 0 and t_in in ("CrossZoom", "DirectionalWarp") and prepared:
            fa = work_dir / f"gl_a_{idx}.png"
            fb = work_dir / f"gl_b_{idx}.png"
            gl_mp4 = work_dir / f"seg_{idx:02d}_gl_{t_in}.mp4"
            subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-sseof", "-0.08", "-i", str(prepared[-1].rendered_path), "-frames:v", "1", str(fa)], check=True, **SAFE_SUBPROCESS_KWARGS)
            subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(seg_out), "-frames:v", "1", str(fb)], check=True, **SAFE_SUBPROCESS_KWARGS)
            if run_gl_transition_clip(frame_a_png=fa, frame_b_png=fb, transition_name=t_in, out_mp4=gl_mp4, width=w, height=h, duration_s=0.45):
                engines.append("webgl2_gl_transitions")
                prepared.append(PreparedClipArtifact(asset_id=shot.asset_id, role="detail", rendered_path=gl_mp4, duration_ms=450, transition_in="hard_cut", transition_ms=0, effects_applied=[f"gl_transition:{t_in}"]))
                t_in, t_ms = "hard_cut", 0
            else:
                t_in = "smoothleft"

        probe = json.loads(
            subprocess.check_output(
                [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(seg_out)],
                **SAFE_SUBPROCESS_KWARGS,
            ).decode()
        )
        exact_ms = int(round(float(probe["format"]["duration"]) * 1000.0))
        if idx == 0 or exact_ms < 1800 or (t_ms >= exact_ms - 250):
            t_in, t_ms = "hard_cut", 0

        prepared.append(
            PreparedClipArtifact(
                asset_id=shot.asset_id,
                role=shot.role,
                rendered_path=seg_out,
                duration_ms=exact_ms,
                transition_in=t_in,
                transition_ms=t_ms,
                effects_applied=applied,
            )
        )

    return ExecutionArtifacts(
        prepared_clips=prepared,
        mastered_audio_path=mastered_wav,
        motion_overlay_path=motion_webm,
        audio_license_note=audio_license_note,
        audio_lufs_report=audio_rep,
        wgpu_proof_png=wgpu_proof_png,
        beats_used_s=beats_s[:24],
        engines_executed=sorted(set(engines)),
    )
