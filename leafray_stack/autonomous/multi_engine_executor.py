"""Multi-Engine Production Executor (Composition Engine, CreativeProgrammer, OCIO, Vulkan WGSL, GLSL, Audio & OTIO).

Executes ``AutonomousProductionPlan`` using LeafRay's verified runtime engines:
- ``librosa`` beat alignment + contextual multi-stem mix + discrete CC0 SFX cues + ``pyloudnorm`` -14.0 LUFS
- Real ``PyOpenColorIO`` exposure calibration + verified CC0 ``.cube`` LUTs + CIELAB skin safety
- Real Vulkan ``wgpu`` WGSL compute color Hald CLUT applied to output frames + filmic optical pass
- Multi-layer custom components authored/compiled via ``creative_programmer`` (Three.js, GSAP, SVG, Anime.js)
- Headless WebGL2 GLSL shader transitions (``gl-transitions`` / custom AI GLSL)
- OpenTimelineIO (``.otio``) interchange export & ``pymediainfo`` stream verification
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import subprocess
from typing import Any

from leafray_stack.engines.python import PY_ENV_PYTHON, SAFE_SUBPROCESS_KWARGS, aspect_size, resolve_ffmpeg, resolve_ffprobe

from .ai_provider import AIProviderHub
from .composition_engine import run_gl_transition_clip
from .creative_programmer import CreativeAuthorSpec, author_and_verify_component
from .custom_capability import CustomOpticalSpec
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
    shot_index: int = 0
    source_in_ms: int = 0
    source_out_ms: int = 0
    pip_mode: str = "none"
    motion_curve: str = "cubic_bezier"
    push_in_zoom: float = 1.0
    audio_bridge: str = "none"
    sfx_cue: str = "none"
    shot_effects: list[str] = field(default_factory=list)
    render_key: str = ""
    render_digest: str = ""


def _file_digest(path):
    with Path(path).open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def _segment_key(cmd, lut_path=None, *, engine_digest="", dependencies=None):
    """Cover every input, filter, trim and encode option. Exclude destination only."""
    args = list(map(str, cmd[:-1]))
    for i in range(1, len(args)):
        if args[i-1] == "-i":
            args[i] = _file_digest(args[i])
    if lut_path:
        args.append(_file_digest(lut_path))
    return hashlib.sha256(json.dumps(
        ["leafray-stem-v13", args, engine_digest, dependencies], sort_keys=True, allow_nan=False
    ).encode()).hexdigest()


def _prior_segment(segments, key):
    for prior in segments or ():
        if key and prior.render_key == key and prior.rendered_path.is_file():
            if _file_digest(prior.rendered_path) == prior.render_digest:
                return prior.rendered_path
    return None


@dataclass
class PreparedMotionPlate:
    component_id: str
    webm_path: Path
    start_ms: int
    duration_ms: int
    safe_zone: str
    headline: str
    style: str
    engine: str
    source_sha256: str = ""
    ai_authored: bool = False
    placement: str = "opening_beat"
    design_key: tuple[str, ...] = ()
    artifact_digest: str = ""


@dataclass
class PreparedSfxCue:
    cue_id: str
    kind: str  # "whoosh" | "sub_impact" | "riser" | "pop" | "chime"
    audio_path: Path
    start_ms: int
    duration_ms: int
    gain: float = 0.38
    rationale: str = ""


def _accent_plates(plates, cues, catalog):
    """Rebuild audio from accepted plates, including cached graphics on recuts."""
    for index, plate in enumerate(plates):
        if len(cues) >= 6:
            break
        if any(c.start_ms - 250 <= plate.start_ms < c.start_ms + c.duration_ms for c in cues):
            continue
        kind = "pop" if index and "pop" in catalog else "chime"
        if kind in catalog:
            cues.append(PreparedSfxCue(
                cue_id=f"sfx-plate-{index:02d}", kind=kind, audio_path=catalog[kind],
                start_ms=plate.start_ms, duration_ms=min(650, plate.duration_ms), gain=0.28,
                rationale="Accent synchronized to graphic"))


@dataclass
class ExecutionArtifacts:
    prepared_clips: list[PreparedClipArtifact]
    mastered_audio_path: Path | None
    motion_overlay_path: Path | None
    audio_license_note: str
    audio_lufs_report: dict[str, Any] = field(default_factory=dict)
    wgpu_proof_png: Path | None = None
    wgpu_hald_png: Path | None = None
    beats_used_s: list[float] = field(default_factory=list)
    engines_executed: list[str] = field(default_factory=list)
    motion_plates: list[PreparedMotionPlate] = field(default_factory=list)
    sfx_cues: list[PreparedSfxCue] = field(default_factory=list)
    otio_path: Path | None = None
    ocio_active: bool = False
    shot_starts_ms: list[int] = field(default_factory=list)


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
    if len(arr) == 0:
        return np.zeros((target_n, 2), dtype=np.float32)
    if len(arr) >= target_n:
        return arr[:target_n].copy()
    xfade = min(int(0.18 * sr), len(arr) // 5)
    if xfade < 32:
        reps = (target_n // len(arr)) + 1
        return np.tile(arr, (reps, 1))[:target_n].copy()
    step = len(arr) - xfade
    out = np.zeros((target_n + len(arr), 2), dtype=np.float32)
    fade_in = np.sqrt(np.linspace(0.0, 1.0, xfade, dtype=np.float32))[:, None]
    fade_out = np.sqrt(np.linspace(1.0, 0.0, xfade, dtype=np.float32))[:, None]
    pos = 0
    first = True
    while pos < target_n:
        chunk = arr.copy()
        if not first:
            chunk[:xfade] *= fade_in
            out[pos:pos + xfade] *= fade_out
        out[pos:pos + len(chunk)] += chunk
        pos += step
        first = False
    return out[:target_n].copy()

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
        fo = min(int(0.9 * sr), target_n // 3)
        if fi > 10:
            m[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
        if fo > 10:
            m[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]
        mix += m * 0.72

for ap in cfg.get("ambient_paths", [])[:2]:
    amb = tile_or_trim(load_stereo(ap))
    mix += amb * 0.25

for idx, fp in enumerate(cfg.get("foley_paths", [])[:2]):
    foley = load_stereo(fp)
    start = min(target_n - 1, int((1.0 + idx * 3.0) * sr))
    take = min(len(foley), target_n - start)
    if take > 100:
        mix[start:start + take] += foley[:take] * 0.34

rms = float(np.sqrt(np.mean(mix ** 2)))
if rms > 1e-6:
    meter = pyln.Meter(sr)
    cur_lufs = float(meter.integrated_loudness(mix))
    mix = pyln.normalize.loudness(mix, cur_lufs, float(cfg["target_lufs"])).astype(np.float32)
    ceiling = 10.0 ** (-1.2 / 20.0)
    peak = float(np.max(np.abs(mix)))
    if peak > ceiling:
        mix = (np.tanh(mix / ceiling) * ceiling).astype(np.float32)
        cur2 = float(meter.integrated_loudness(mix))
        if cur2 < float(cfg["target_lufs"]) - 0.8:
            gain = min(ceiling / max(1e-6, float(np.max(np.abs(mix)))), 10.0 ** ((float(cfg["target_lufs"]) - cur2) / 20.0))
            mix = (mix * gain).astype(np.float32)
            if float(np.max(np.abs(mix))) > ceiling:
                mix = (np.tanh(mix / ceiling) * ceiling).astype(np.float32)
    final_lufs = float(meter.integrated_loudness(mix))
    peak_db = float(20.0 * np.log10(max(1e-7, float(np.max(np.abs(mix))))))
else:
    final_lufs, peak_db = -70.0, -70.0

out_p = pathlib.Path(cfg["out_wav"])
out_p.parent.mkdir(parents=True, exist_ok=True)
sf.write(str(out_p), np.clip(mix, -1.0, 1.0), sr, subtype="PCM_16")
rep = {"final_lufs": round(final_lufs, 2), "peak_dbtp": round(peak_db, 2), "beats_s": beats_s, "duration_s": round(target_n / sr, 3)}
pathlib.Path(cfg["report_json"]).write_text(json.dumps(rep), encoding="utf-8")
print("AUDIO_OK")
'''
    cfg_path = out_wav.with_suffix(".audio_cfg.json")
    script_path = out_wav.with_suffix(".audio_run.py")
    cfg_path.write_text(
        json.dumps(
            {
                "repo_root": str(Path(__file__).resolve().parents[2]),
                "music_path": str(music_path) if music_path else None,
                "ambient_paths": [str(p) for p in ambient_paths],
                "foley_paths": [str(p) for p in foley_paths],
                "target_duration_s": float(target_duration_s),
                "target_lufs": float(target_lufs),
                "out_wav": str(out_wav),
                "report_json": str(report_json),
                "compute_beats": compute_beats,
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
    """Align shot durations cleanly to nearest musical beats within bounded tolerance."""
    raw_durs_ms = [max(1300, int(round((s.out_ms - s.in_ms) / s.speed_factor))) for s in plan.shots]
    if not beats_s or len(raw_durs_ms) < 2:
        return raw_durs_ms

    from .transcript_edit import frame_grid
    beats_s = frame_grid(beats_s)
    snapped: list[int] = []
    cursor_s = 0.0
    for idx, dur_ms in enumerate(raw_durs_ms):
        if idx == len(raw_durs_ms) - 1:
            snapped.append(dur_ms)
            break
        target_end_s = cursor_s + dur_ms / 1000.0
        nearest = min(beats_s, key=lambda b: abs(b - target_end_s))
        if abs(nearest - target_end_s) <= 0.52:
            adj_ms = int(round((nearest - cursor_s) * 1000.0))
            if 1300 <= adj_ms <= 7500:
                dur_ms = adj_ms
        snapped.append(dur_ms)
        t_next = plan.shots[idx + 1].transition_ms
        if plan.shots[idx + 1].transition_in in ("CrossZoom", "DirectionalWarp", "custom_glsl"):
            t_next = 0
        cursor_s += max(0.5, (dur_ms - t_next) / 1000.0)
    return snapped


def _camera_motion_filter(
    width: int,
    height: int,
    frame_count: int,
    factor: float,
    curve: str,
    x: float,
    y: float,
    end_x: float | None = None,
    end_y: float | None = None,
    zoom_start: float | None = None,
    zoom_end: float | None = None,
) -> str:
    """Produce a frame-varying subject-tracked focal zoom on the normalized shot canvas."""
    progress = f"min(1,on/{max(1, frame_count - 1)})"
    if curve == "ease_in_out":
        motion = f"({progress})*({progress})*(3-2*({progress}))"
    elif curve == "cubic_bezier":
        motion = f"1-pow(1-({progress}),3)"
    elif curve == "spring_overshoot":
        motion = f"min(1,1-exp(-6*({progress}))*cos(9*({progress})))"
    else:
        motion = progress
    if zoom_start is not None and zoom_end is not None and abs(zoom_end - zoom_start) > 0.005 or (zoom_start is not None and zoom_start > 1.01):
        z0 = max(1.0, float(zoom_start if zoom_start is not None else 1.0))
        z1 = max(1.0, float(zoom_end if zoom_end is not None else factor))
        z_expr = f"{z0:.6f}+({z1 - z0:.6f})*({motion})"
    else:
        if factor < 1:
            motion = f"1-({motion})"
            factor = 1 / factor
        z_expr = f"1+{factor - 1:.6f}*({motion})"
    ax0 = max(0.0, min(1.0, float(x)))
    ay0 = max(0.0, min(1.0, float(y)))
    ax1 = max(0.0, min(1.0, float(end_x if end_x is not None else ax0)))
    ay1 = max(0.0, min(1.0, float(end_y if end_y is not None else ay0)))
    x_expr = f"({ax0:.5f}+({ax1 - ax0:.5f})*({progress}))" if abs(ax1 - ax0) > 0.01 else f"{ax0:.5f}"
    y_expr = f"({ay0:.5f}+({ay1 - ay0:.5f})*({progress}))" if abs(ay1 - ay0) > 0.01 else f"{ay0:.5f}"
    return (
        f"zoompan=z='{z_expr}':"
        f"x='{x_expr}*(iw-iw/zoom)':y='{y_expr}*(ih-ih/zoom)':"
        f"d=1:s={width}x{height}:fps=30,settb=1/30"
    )


def _interpolate_subject_focus(clip, shot) -> tuple[float, float, float, float]:
    """Resolve smooth start/end (x, y) normalized focus from MediaPipe trajectory or LK points."""
    reframe = getattr(shot, "reframe_target", "subject_follow")
    if reframe == "wide_preserve":
        return 0.5, 0.5, 0.5, 0.5
    traj = list(getattr(clip, "subject_trajectory", []) or [])
    if traj:
        def pick(ms_val: int) -> tuple[float, float]:
            pt = min(traj, key=lambda p: abs(float(p.get("ms", 0.0)) - ms_val))
            cx = max(0.18, min(0.82, float(pt.get("cx", 0.5))))
            cy = float(pt.get("cy", 0.45))
            if reframe == "upper_body":
                cy = max(0.16, cy - 0.14)
            else:
                # Slight upward headroom bias preserves full overhead arms/objects.
                cy = max(0.18, min(0.75, cy - 0.05))
            return cx, cy

        sx, sy = pick(shot.in_ms)
        ex, ey = pick(shot.out_ms)
        return sx, sy, ex, ey
    if shot.apply_lk_focus_nudge and clip.tracked_anchor_norm:
        ax0, ay0 = clip.tracked_anchor_norm[0]
        ax1, ay1 = clip.tracked_anchor_norm[-1] if len(clip.tracked_anchor_norm) >= 2 else (ax0, ay0)
        return float(ax0), float(ay0), float(ax1), float(ay1)
    return 0.5, 0.5, 0.5, 0.5


def _ffmpeg_filter_escape(p: Path) -> str:
    return p.as_posix().replace(":", r"\:")


def _build_wgpu_ocio_hald_and_proof(
    *,
    work_dir: Path,
    exposure_stops: float,
    warmth: float,
    wgsl_code: str | None = None,
    proof_spec: CustomOpticalSpec | None = None,
    proof_in_png: Path | None = None,
    proof_out_png: Path | None = None,
) -> tuple[Path | None, Path | None, dict[str, Any]]:
    """Run PyOpenColorIO + Vulkan wgpu WGSL compute shader over 16-bit Hald CLUT (125x125) and proof frame in one GPU session."""
    hald_out = work_dir / "wgpu_ocio_hald.ppm"
    rep_json = work_dir / "wgpu_ocio_report.json"
    code = r'''
import json, pathlib, sys
import numpy as np
from PIL import Image
cfg = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
sys.path.insert(0, cfg["repo_root"])
from leafray_stack.engines.python.color_science import apply_ocio_srgb_transform, skin_delta_e_itp_ok
from leafray_stack.engines.web.shaders.wgpu_shader_pass import run_custom_wgsl_compute, run_wgsl_filmic_pass

level = 5
grid = level * level
side = level * level * level
vals = np.linspace(0.0, 1.0, grid, dtype=np.float32)
b_idx, g_idx, r_idx = np.meshgrid(np.arange(grid), np.arange(grid), np.arange(grid), indexing="ij")
hald = np.stack([vals[r_idx], vals[g_idx], vals[b_idx]], axis=-1).reshape(side, side, 3)

hald_ocio = apply_ocio_srgb_transform(hald.reshape(-1, 3), exposure_stops=float(cfg["exposure_stops"])).reshape(side, side, 3)
rgba = np.zeros((side, side, 4), dtype=np.uint8)
rgba[:, :, :3] = np.clip(np.round(hald_ocio * 255.0), 0, 255).astype(np.uint8)
rgba[:, :, 3] = 255

default_wgsl = """struct Params {
    width: u32, height: u32,
    p0: f32, p1: f32, p2: f32, p3: f32, time_s: f32, _pad: f32,
};
@group(0) @binding(0) var<uniform> params: Params;
@group(0) @binding(1) var<storage, read> src_buf: array<u32>;
@group(0) @binding(2) var<storage, read_write> dst_buf: array<u32>;
@compute @workgroup_size(16, 16)
fn main(@builtin(global_invocation_id) gid: vec3<u32>) {
    if (gid.x >= params.width || gid.y >= params.height) { return; }
    let idx = gid.y * params.width + gid.x;
    let v = src_buf[idx];
    let r = f32(v & 255u) / 255.0;
    let g = f32((v >> 8u) & 255u) / 255.0;
    let b = f32((v >> 16u) & 255u) / 255.0;
    let warm = params.p1;
    let r2 = clamp(r * (1.0 + warm * 0.14), 0.0, 1.0);
    let g2 = clamp(g * (1.0 + warm * 0.03), 0.0, 1.0);
    let b2 = clamp(b * (1.0 - warm * 0.12), 0.0, 1.0);
    dst_buf[idx] = u32(r2 * 255.0 + 0.5) | (u32(g2 * 255.0 + 0.5) << 8u) | (u32(b2 * 255.0 + 0.5) << 16u) | (255u << 24u);
}"""

wgsl = cfg.get("wgsl_code") or default_wgsl
out_rgba, info = run_custom_wgsl_compute(
    rgba, wgsl,
    p0=0.0, p1=float(cfg["warmth"]), p2=0.1, p3=0.0, time_s=0.0,
)
wgsl_delta = (out_rgba[:, :, :3].astype(np.float32) - rgba[:, :, :3].astype(np.float32)) / 255.0
hald_final = np.clip(hald_ocio + wgsl_delta, 0.0, 1.0)
hdr = f"P6\n{side} {side}\n65535\n".encode("ascii")
pixels_u16 = np.clip(np.round(hald_final * 65535.0), 0, 65535).astype(">u2").tobytes()
pathlib.Path(cfg["hald_out"]).write_bytes(hdr + pixels_u16)

# Real colour-science CIELAB Delta-E skin preservation verification over transformed tone
ri = min(grid - 1, round(0.74 * (grid - 1)))
gi = min(grid - 1, round(0.57 * (grid - 1)))
bi = min(grid - 1, round(0.47 * (grid - 1)))
s_idx = ri + grid * (gi + grid * bi)
before_skin = np.array([[ri / (grid - 1), gi / (grid - 1), bi / (grid - 1)]], dtype=np.float32)
after_skin = np.array([hald_final.reshape(-1, 3)[s_idx]], dtype=np.float32)
skin_rep = skin_delta_e_itp_ok(before_skin, after_skin)
skin_ok = bool(skin_rep["skin_safe"])
skin_de = float(skin_rep["mean_delta_e2000"])

proof_ok = False
pin = cfg.get("proof_in")
pout = cfg.get("proof_out")
if pin and pout and pathlib.Path(pin).is_file():
    img = np.array(Image.open(pin).convert("RGBA"), dtype=np.uint8)
    ps = cfg["proof_spec"]
    p_arr, _ = run_wgsl_filmic_pass(
        img,
        grain_amp=float(ps["grain_amp"]),
        aberration_px=float(ps["aberration_px"]),
        halation_strength=float(ps["halation_strength"]),
        vignette_strength=float(ps["vignette_strength"]),
        time_s=0.5,
    )
    Image.fromarray(p_arr, mode="RGBA").save(pout)
    proof_ok = pathlib.Path(pout).is_file()

pathlib.Path(cfg["rep_json"]).write_text(json.dumps({"ok": True, "proof_ok": proof_ok, "skin_safe": skin_ok, "skin_de": round(float(skin_de), 2), "wgpu_info": info}), encoding="utf-8")
'''
    cfg_p = work_dir / "wgpu_hald_cfg.json"
    sc_p = work_dir / "wgpu_hald_run.py"
    cfg_p.write_text(
        json.dumps(
            {
                "repo_root": str(Path(__file__).resolve().parents[2]),
                "exposure_stops": exposure_stops,
                "warmth": warmth,
                "wgsl_code": wgsl_code,
                "hald_out": str(hald_out),
                "rep_json": str(rep_json),
                "proof_in": str(proof_in_png) if proof_in_png else None,
                "proof_out": str(proof_out_png) if proof_out_png else None,
                "proof_spec": (
                    {
                        "grain_amp": proof_spec.grain_amp,
                        "aberration_px": proof_spec.aberration_px,
                        "halation_strength": proof_spec.halation_strength,
                        "vignette_strength": proof_spec.vignette_strength,
                    }
                    if proof_spec else {}
                ),
            }
        ),
        encoding="utf-8",
    )
    sc_p.write_text(code, encoding="utf-8")
    try:
        proc = subprocess.run([str(PY_ENV_PYTHON), "-B", str(sc_p), str(cfg_p)], capture_output=True, text=True, timeout=45, **SAFE_SUBPROCESS_KWARGS)
        if proc.returncode == 0 and hald_out.is_file() and rep_json.is_file():
            rep = json.loads(rep_json.read_text(encoding="utf-8"))
            return hald_out, (proof_out_png if rep.get("proof_ok") else None), rep
    except Exception:
        pass
    return None, None, {"ok": False}


def _resolve_sfx_map(catalog: ResourceCatalog) -> dict[str, Path]:
    sfx_map: dict[str, Path] = {}
    candidates = [res.path for res in catalog.list_audio_beds()]
    sfx_dir = Path(__file__).resolve().parents[1] / "creative_assets" / "audio"
    if sfx_dir.is_dir():
        candidates.extend(sorted(sfx_dir.glob("*.wav")))
    hf_sfx = Path(r"D:\LeafRayData\ag02\node_stack\node_modules\hyperframes\dist\skills\media-use\audio\assets\sfx")
    if hf_sfx.is_dir():
        candidates.extend(sorted(hf_sfx.glob("*.mp3")))
    for p in candidates:
        if not p.is_file():
            continue
        stem = p.stem.lower()
        if "whoosh" in stem:
            sfx_map.setdefault("whoosh", p)
        elif "sub_impact" in stem or "impact" in stem:
            sfx_map.setdefault("sub_impact", p)
        elif "riser" in stem:
            sfx_map.setdefault("riser", p)
        elif "pop" in stem:
            sfx_map.setdefault("pop", p)
        elif "chime" in stem or "callout" in stem:
            sfx_map.setdefault("chime", p)
    return sfx_map


def execute_autonomous_plan(
    *,
    plan: AutonomousProductionPlan,
    report: FootageIntelligenceReport,
    catalog: ResourceCatalog,
    work_dir: Path,
    high_res: bool = True,
    ai_hub: AIProviderHub | None = None,
    compose_overlay_in_segments: bool = True,
    reuse_plates: list[PreparedMotionPlate] | None = None,
    reuse_segments: list[PreparedClipArtifact] | None = None,
    preserve_public_tail: bool = False,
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
        catalog.match_audio_bed(
            mood_tags=mood_keys,
            prefer_music=True,
            exclude_paths={str(p) for p in ambient_sources},
            preferred_id=getattr(plan.audio, "music_bed_id", ""),
        )
        if plan.audio.use_licensed_music
        else None
    )
    sfx_catalog = _resolve_sfx_map(catalog)
    foley_sources: list[Path] = []
    if plan.audio.use_contextual_foley:
        foley_cand = [a for a in catalog.list_audio_beds() if a.kind == "foley" and any(t in " ".join(mood_keys).lower() for t in a.mood_tags)]
        if foley_cand:
            foley_sources.append(foley_cand[0].path)

    music_path = music_res.path if music_res else None
    audio_license_note = music_res.license if music_res else "Original project audio only"

    estimated_total_s = max(
        6.0,
        sum(max(1.3, (s.out_ms - s.in_ms) / 1000.0 / s.speed_factor) - (s.transition_ms / 1000.0 if i > 0 else 0.0) for i, s in enumerate(plan.shots)),
    )
    mastered_wav = work_dir / "master_audio_48k.wav"
    audio_rep_json = work_dir / "master_audio_report.json"
    silent_bed = plan.timed_dialogue and not (music_path or ambient_sources or compose_overlay_in_segments)
    if silent_bed:
        # The source dialogue and SFX are mixed by the authoritative timeline.
        # Avoid generating and importing an unused stereo WAV full of zeros.
        audio_rep = {"beats_s": [], "final_lufs": -70.0, "silent_bed_skipped": True}
    else:
        audio_rep = _master_audio_in_py_env(
            music_path=music_path,
            ambient_paths=ambient_sources,
            foley_paths=[] if not compose_overlay_in_segments else foley_sources,
            target_duration_s=estimated_total_s + 0.4,
            target_lufs=plan.audio.target_lufs,
            out_wav=mastered_wav,
            report_json=audio_rep_json,
            compute_beats=bool(plan.audio.beat_sync_cuts),
        )
        engines.extend(["pyloudnorm_r128", "librosa_beats"])
    beats_s = audio_rep.get("beats_s", [])

    aligned_durs_ms = ([s.out_ms-s.in_ms for s in plan.shots] if plan.timed_dialogue
                       else _snap_durations_to_beats(plan, beats_s))
    exact_timeline_ms = sum(aligned_durs_ms) - sum(
        (s.transition_ms if s.transition_in not in ("CrossZoom", "DirectionalWarp", "custom_glsl") else 0)
        for s in plan.shots[1:]
    )
    if not silent_bed and abs(exact_timeline_ms / 1000.0 - estimated_total_s) > 0.25:
        audio_rep = _master_audio_in_py_env(
            music_path=music_path,
            ambient_paths=ambient_sources,
            foley_paths=[] if not compose_overlay_in_segments else foley_sources,
            target_duration_s=max(2.0, exact_timeline_ms / 1000.0),
            target_lufs=plan.audio.target_lufs,
            out_wav=mastered_wav,
            report_json=audio_rep_json,
            compute_beats=False,
        )
        if beats_s and not audio_rep.get("beats_s"):
            audio_rep["beats_s"] = beats_s

    # Precompute shot start timestamps on master timeline for synchronized graphics & SFX
    shot_starts_ms: list[int] = []
    cur_t = 0
    for idx, dur_ms in enumerate(aligned_durs_ms):
        if idx > 0:
            t_sub = plan.shots[idx].transition_ms if plan.shots[idx].transition_in not in ("CrossZoom", "DirectionalWarp", "custom_glsl") else 0
            cur_t = max(0, cur_t - t_sub)
        shot_starts_ms.append(cur_t)
        cur_t += dur_ms

    # Synchronized SFX cues anchored to cuts & climax events
    sfx_cues: list[PreparedSfxCue] = []
    if plan.audio.use_contextual_foley and sfx_catalog:
        for idx, shot in enumerate(plan.shots):
            cue_kind = shot.sfx_cue
            if cue_kind == "none":
                if idx > 0 and shot.transition_in in ("smoothleft", "smoothright", "whip_pan_left", "whip_pan_right", "CrossZoom", "DirectionalWarp", "custom_glsl"):
                    cue_kind = "whoosh"
                elif shot.narrative_act == "climax" and idx > 0:
                    cue_kind = "sub_impact"
            if cue_kind != "none" and cue_kind in sfx_catalog and len(sfx_cues) < 6:
                sfx_p = sfx_catalog[cue_kind]
                start_at = max(0, shot_starts_ms[idx] - (900 if cue_kind == "riser" else 120))
                gain = 0.42 if cue_kind in ("whoosh", "pop", "chime") else 0.48
                sfx_cues.append(
                    PreparedSfxCue(
                        cue_id=f"sfx-{idx:02d}-{cue_kind}",
                        kind=cue_kind,
                        audio_path=sfx_p,
                        start_ms=start_at,
                        duration_ms=900 if cue_kind != "riser" else 1700,
                        gain=gain,
                        rationale=f"Synchronized {cue_kind} for shot {idx} ({shot.role})",
                    )
                )

    # Multi-layer Programmable / Autonomous CreativeProgrammer Motion, 3D & Typography Plates
    motion_plates: list[PreparedMotionPlate] = []
    raw_layers = [ml for ml in plan.motion_layers if ml.enabled and ml.headline.strip()]
    if not raw_layers and plan.motion_graphics.enabled and plan.motion_graphics.headline.strip():
        raw_layers = [plan.motion_graphics]

    reuse_by_key = {
        (p.placement, p.style, p.headline, p.safe_zone): p
        for p in (reuse_plates or [])
        if p.artifact_digest and p.webm_path.is_file() and _file_digest(p.webm_path) == p.artifact_digest
    }
    ai_authored_budget = 1
    for l_idx, layer_dec in enumerate(raw_layers[:3]):
        if layer_dec.shot_index is not None and 0 <= layer_dec.shot_index < len(plan.shots):
            target_idx = layer_dec.shot_index
        elif layer_dec.placement == "closing_beat":
            target_idx = len(plan.shots) - 1
        elif layer_dec.placement == "mid_callout":
            target_idx = len(plan.shots) // 2
        elif layer_dec.placement == "climax_accent":
            target_idx = max(0, len(plan.shots) - 2)
        else:
            target_idx = 0

        target_shot = plan.shots[target_idx]
        target_clip = by_id[target_shot.asset_id]
        shot_safe_zone = layer_dec.safe_zone if reuse_plates else (target_clip.cleanest_overlay_zone or layer_dec.safe_zone)
        target_anchor = tuple(target_clip.tracked_anchor_norm[0]) if target_clip.tracked_anchor_norm else None
        target_dur_s = max(1.6, min(3.6, layer_dec.duration_ms / 1000.0, aligned_durs_ms[target_idx] / 1000.0 - 0.12))
        if layer_dec.cue_ms is not None:
            target_dur_s = min(2.4, (exact_timeline_ms-layer_dec.cue_ms)/1000)
        design_key = (layer_dec.registry_id, layer_dec.subline, layer_dec.accent_hex, layer_dec.eyebrow,
                      str(target_anchor), str(w), str(h), "30", str(l_idx), plan.niche, layer_dec.custom_brief)
        reused = reuse_by_key.get((layer_dec.placement, layer_dec.style, layer_dec.headline, shot_safe_zone))
        if reused is not None and reused.design_key == design_key and reused.duration_ms == round(target_dur_s * 1000):
            plate_start = layer_dec.cue_ms if layer_dec.cue_ms is not None else shot_starts_ms[target_idx] + (120 if l_idx == 0 else 80)
            motion_plates.append(
                PreparedMotionPlate(
                    component_id=reused.component_id,
                    webm_path=reused.webm_path,
                    start_ms=plate_start,
                    duration_ms=int(round(target_dur_s * 1000)),
                    safe_zone=shot_safe_zone,
                    headline=layer_dec.headline,
                    style=layer_dec.style,
                    engine=reused.engine,
                    design_key=design_key,
                    source_sha256=reused.source_sha256,
                    artifact_digest=reused.artifact_digest,
                    ai_authored=reused.ai_authored,
                    placement=layer_dec.placement,
                )
            )
            engines.append(reused.engine)
            continue
        style_map = {
            "threejs_accent": "threejs_scene",
            "svg_kinetic": "svg_motion",
            "kinetic_typography": "kinetic_typography",
            "editorial_callout": "html_motion_scene",
            "custom_authored": "threejs_scene" if l_idx == 2 else ("svg_motion" if l_idx == 0 else "html_motion_scene"),
        }
        prog_kind = style_map.get(layer_dec.style, "html_motion_scene")
        brief = layer_dec.custom_brief.strip() or f"{layer_dec.style} motion plate for {plan.niche}: {layer_dec.headline}"
        auth_spec = CreativeAuthorSpec(
            component_id=f"motion_plate_{l_idx:02d}_{layer_dec.placement}",
            kind=prog_kind,  # type: ignore[arg-type]
            creative_brief=brief[:380],
            width=w,
            height=h,
            fps=30,
            duration_s=target_dur_s,
            accent_hex=layer_dec.accent_hex,
            safe_zone=shot_safe_zone,  # type: ignore[arg-type]
            eyebrow=layer_dec.eyebrow or plan.niche[:32].upper(),
            headline=layer_dec.headline,
            subline=layer_dec.subline,
            style_hints=[layer_dec.registry_id] if layer_dec.registry_id else [],
            anchor_xy=(float(target_anchor[0]), float(target_anchor[1])) if target_anchor else None,
        )
        is_local_qwen = bool(ai_hub is not None and getattr(ai_hub.config, "allow_local_qwen", False))
        should_author_ai = (
            not is_local_qwen
            and not layer_dec.registry_id
            and ai_authored_budget > 0
            and ai_hub is not None
            and layer_dec.style != "kinetic_typography"
            and ai_hub.requests_remaining > 2
            and (layer_dec.style in ("custom_authored", "threejs_accent") or (l_idx == 0 and bool(layer_dec.custom_brief.strip())))
        )
        use_ai = ai_hub if should_author_ai else None
        ares = author_and_verify_component(auth_spec, work_dir / f"plate_{l_idx:02d}", ai_hub=use_ai, render_final=True)
        if ares.ok and ares.artifact_path is not None:
            if ares.ai_authored:
                ai_authored_budget -= 1
            plate_start = layer_dec.cue_ms if layer_dec.cue_ms is not None else shot_starts_ms[target_idx] + (120 if l_idx == 0 else 80)
            motion_plates.append(
                PreparedMotionPlate(
                    component_id=ares.component_id,
                    webm_path=ares.artifact_path,
                    start_ms=plate_start,
                    duration_ms=int(round(target_dur_s * 1000)),
                    safe_zone=shot_safe_zone,
                    headline=layer_dec.headline,
                    style=layer_dec.style,
                    engine=ares.engine,
                    design_key=design_key,
                    source_sha256=ares.source_sha256,
                    artifact_digest=_file_digest(ares.artifact_path),
                    ai_authored=ares.ai_authored,
                    placement=layer_dec.placement,
                )
            )
            engines.append(ares.engine)

    if plan.audio.use_contextual_foley:
        _accent_plates(motion_plates, sfx_cues, sfx_catalog)

    motion_webm = motion_plates[0].webm_path if motion_plates else None

    # Real PyOpenColorIO + Vulkan wgpu WGSL Hald CLUT Transform + Proof Frame in 1 GPU session
    wgpu_hald_png: Path | None = None
    wgpu_proof_png: Path | None = None
    ocio_active = False
    if plan.custom_optical.enabled:
        # Timed masters start neutral. A local exposure patch belongs only
        # to that shot's eq filter, never to the shared OCIO transform.
        avg_exp = 0.0 if plan.timed_dialogue else sum(s.exposure_gain for s in plan.shots) / max(1, len(plan.shots))
        src_png: Path | None = None
        dst_png: Path | None = None
        if by_id[plan.shots[0].asset_id].sample_frame_paths:
            sample_jpg = Path(by_id[plan.shots[0].asset_id].sample_frame_paths[0])
            if sample_jpg.is_file():
                src_png = work_dir / "wgpu_in.png"
                dst_png = work_dir / "wgpu_out.png"
                subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(sample_jpg), str(src_png)], check=True, **SAFE_SUBPROCESS_KWARGS)
        opt_spec = CustomOpticalSpec(
            name=plan.custom_optical.pass_name,
            grain_amp=plan.custom_optical.grain,
            aberration_px=1.2,
            halation_strength=plan.custom_optical.halation,
            vignette_strength=plan.custom_optical.vignette,
        )
        custom_wgsl_src: str | None = None
        if plan.custom_optical.wgsl_custom_brief.strip() and ai_hub is not None and not getattr(ai_hub.config, "allow_local_qwen", False) and ai_hub.requests_remaining > 5 and (ai_hub._remaining_seconds() if hasattr(ai_hub, "_remaining_seconds") else 999.0) > 400:
            wres = author_and_verify_component(
                CreativeAuthorSpec(
                    component_id="wgsl_optical_look",
                    kind="wgsl_compute",
                    creative_brief=plan.custom_optical.wgsl_custom_brief[:380],
                    width=128,
                    height=128,
                ),
                work_dir / "wgsl_custom",
                ai_hub=ai_hub,
                render_final=False,
            )
            if wres.ok and wres.source_code:
                custom_wgsl_src = wres.source_code
                engines.append(wres.engine)
        hald_p, proof_p, hald_rep = _build_wgpu_ocio_hald_and_proof(
            work_dir=work_dir,
            exposure_stops=avg_exp * 0.65,
            warmth=plan.color.warmth_shift,
            wgsl_code=custom_wgsl_src,
            proof_spec=opt_spec,
            proof_in_png=src_png,
            proof_out_png=dst_png,
        )
        if hald_p is not None and hald_rep.get("ok"):
            wgpu_hald_png = hald_p
            ocio_active = True
            engines.extend(["wgpu_vulkan_wgsl", "opencolorio_2.6", "colour_science_skin_de"])
        if proof_p is not None and proof_p.is_file():
            wgpu_proof_png = proof_p
            engines.append("wgpu_vulkan_wgsl")

    lut = catalog.select_lut([plan.niche, plan.sub_niche], preferred_name=plan.color.lut_filename)
    engines.append("cc0_lut_color_science")
    prepared: list[PreparedClipArtifact] = []
    engine_digest = _file_digest(ffmpeg) if plan.timed_dialogue else ""
    mean_luma = sum(by_id[s.asset_id].exposure_luma for s in plan.shots) / max(1, len(plan.shots))

    for idx, shot in enumerate(plan.shots):
        clip = by_id[shot.asset_id]
        seg_out = work_dir / f"seg_{idx:02d}_{shot.role}.mp4"
        target_dur_ms = aligned_durs_ms[idx]
        src_in_s = shot.in_ms / 1000.0
        src_span_s = max(1.0, (target_dur_ms / 1000.0) * shot.speed_factor)
        src_out_s = min(clip.duration_ms / 1000.0, src_in_s + src_span_s)
        actual_out_ms = int(round(((src_out_s - src_in_s) / shot.speed_factor) * 1000.0))

        from leafray_stack.engines.python.vfx_ffmpeg import (
            vfx_chromatic_aberration,
            vfx_halation_film_glow,
            vfx_handheld_micro_drift,
            vfx_lens_distortion,
            vfx_light_leak_warm_flare,
        )

        raw_gain = max(-0.14, min(0.14, (mean_luma - clip.exposure_luma) * 0.65))
        luma_delta = max(-0.08, min(0.08, raw_gain * 0.7 + shot.exposure_gain))
        contrast = plan.color.contrast_boost
        applied = [f"trim={src_in_s:.2f}-{src_out_s:.2f}s"]

        chain: list[str] = [
            f"trim=start={src_in_s:.4f}:end={src_out_s:.4f}",
            f"setpts=(PTS-STARTPTS)/{shot.speed_factor:.4f}",
            "fps=30,settb=1/30",
        ]
        if plan.timed_dialogue and shot.speed_factor == 1:
            # One CFR grid before partitioning. Millisecond rounding of 1/30 s
            # must never advance the start of a shot by a source frame.
            first, stop = round(shot.in_ms*.03), round(shot.out_ms*.03)
            if preserve_public_tail:
                # Cover the final source sample, including the partial frame.
                stop = (shot.out_ms * 30 + 999) // 1000
            # The approved WebM has a 43 ms video offset and a 624 ms
            # audio-only tail. Hold the endpoint within that measured budget.
            clock = (["fps=30:start_time=0", "tpad=stop_mode=clone:stop=20"]
                     if preserve_public_tail else
                     ["setpts=PTS-STARTPTS", "fps=30", "tpad=stop_mode=clone:stop=1"])
            chain = [*clock, f"trim=start_frame={first}:end_frame={stop}",
                     "setpts=PTS-STARTPTS", "settb=1/30"]
            actual_out_ms = round((stop-first)*1000/30)
        anchor_x, anchor_y, anchor_end_x, anchor_end_y = _interpolate_subject_focus(clip, shot)
        z_start = float(getattr(shot, "zoom_start", 1.0))
        z_end = float(getattr(shot, "zoom_end", shot.push_in_zoom))
        has_zoom_motion = abs(shot.push_in_zoom - 1.0) > 0.015 or abs(z_end - z_start) > 0.015 or z_start > 1.015
        if shot.scale_mode == "fill":
            if has_zoom_motion:
                chain.append(f"crop='min(iw,trunc(ih*{w}/{h}/2)*2)':'min(ih,trunc(iw*{h}/{w}/2)*2)',setsar=1")
                frames_n = max(2, round(actual_out_ms * 30 / 1000))
                chain.append(_camera_motion_filter(
                    w, h, frames_n, shot.push_in_zoom, shot.motion_curve,
                    anchor_x, anchor_y, end_x=anchor_end_x, end_y=anchor_end_y,
                    zoom_start=z_start, zoom_end=z_end,
                ))
                applied.append(f"camera_zoom:{z_start:.2f}->{z_end:.2f}:{shot.motion_curve}")
                if getattr(clip, "subject_trajectory", None) or (shot.apply_lk_focus_nudge and clip.tracked_anchor_norm):
                    applied.append("subject_tracked_anchor")
            else:
                chain.append(f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1")
                if "handheld_drift" in (shot.effects or []):
                    chain.append(vfx_handheld_micro_drift(w, h, amplitude_px=4))
                    applied.append("vfx:handheld_drift")
        else:
            chain.append(f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1")

        if clip.exposure_luma < 0.36:
            chain.append("hqdn3d=1.2:1.2:2.5:2.5")
            applied.append("shadow_denoise")
        kelvin_shift = max(-450.0, min(450.0, plan.color.warmth_shift * 2200.0 - clip.color_warmth_rb_diff * 900.0))
        if abs(kelvin_shift) > 40.0:
            temp = max(2200, min(11000, int(6500 + kelvin_shift)))
            chain.append(f"colortemperature=temperature={temp}:mix=0.40")
        sat = float(getattr(plan.color, "saturation_boost", 1.06))
        chain.append(f"eq=brightness={luma_delta:.4f}:contrast={contrast:.4f}:saturation={sat:.4f}")
        chain.append("curves=all='0/0.015 0.5/0.5 1/0.960'")
        applied.append("exposure_kelvin_curves_match")

        chain.append("unsharp=3:3:0.38:3:3:0.0")
        if "lens_distortion" in (shot.effects or []):
            chain.append(vfx_lens_distortion(k1=-0.05, k2=0.01))
            applied.append("vfx:lens_distortion")
        if "chromatic_aberration" in (shot.effects or []):
            chain.extend(["format=rgba", vfx_chromatic_aberration(px_shift=2), "format=yuv420p"])
            applied.append("vfx:chromatic_aberration")
        if plan.color.vignette_strength > 0.02:
            angle = 3.14159 / 5.0 * (0.65 + plan.color.vignette_strength)
            chain.append(f"vignette=angle={angle:.3f}")
            applied.append("optical_vignette")
        if plan.color.grain_strength > 0.5:
            chain.append(f"noise=c0s={int(round(plan.color.grain_strength))}:c0f=t+u")
            applied.append("film_grain")

        filter_inputs: list[str] = ["-i", str(clip.path)]
        base_str = "[0:v]" + ",".join(chain) + "[base0]"
        fc_parts = [base_str]
        cur_lbl = "base0"

        if "halation" in (shot.effects or []) and plan.color.halation_strength > 0.06:
            hal_f = vfx_halation_film_glow(intensity=min(0.32, plan.color.halation_strength), blur_sigma=10.0)
            fc_parts.append(f"[{cur_lbl}]format=rgb24,{hal_f},format=yuv420p[hal0]")
            cur_lbl = "hal0"
            applied.append("vfx:halation")
        if "light_leak" in (shot.effects or []):
            ll_f = vfx_light_leak_warm_flare(opacity=0.16)
            fc_parts.append(f"[{cur_lbl}]format=rgb24,{ll_f},format=yuv420p[ll0]")
            cur_lbl = "ll0"
            applied.append("vfx:light_leak")

        # Apply Vulkan wgpu + OpenColorIO computed 16-bit Hald CLUT directly across every video frame
        if wgpu_hald_png is not None and wgpu_hald_png.is_file():
            hald_idx = len(filter_inputs) // 2
            filter_inputs.extend(["-i", str(wgpu_hald_png)])
            fc_parts.append(
                f"[{cur_lbl}]scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb48le[wpre];"
                f"[wpre][{hald_idx}:v]haldclut=clut=first:interp=tetrahedral[wclut];"
                "[wclut]scale=out_color_matrix=bt709:in_range=pc:out_range=tv,format=yuv420p[wgraded]"
            )
            cur_lbl = "wgraded"
            applied.append("wgpu_ocio_haldclut")

        use_lut = lut is not None and lut.path.is_file() and plan.color.lut_intensity > 0.05
        if use_lut and lut is not None:
            lut_esc = _ffmpeg_filter_escape(lut.path)
            alpha = plan.color.lut_intensity
            if alpha >= 0.96:
                fc_parts.append(f"[{cur_lbl}]lut3d=file='{lut_esc}'[graded]")
            else:
                fc_parts.append(f"[{cur_lbl}]split[lraw][lsrc];[lsrc]lut3d=file='{lut_esc}'[lgraded];[lraw][lgraded]blend=all_mode=normal:all_opacity={alpha:.3f}[graded]")
            cur_lbl = "graded"
            applied.append(f"lut3d:{lut.filename}@{alpha:.2f}")

        if compose_overlay_in_segments and motion_webm is not None and idx == 0:
            ov_idx = len(filter_inputs) // 2
            filter_inputs.extend(["-c:v", "libvpx-vp9", "-i", str(motion_webm)])
            fc_parts.append(f"[{cur_lbl}]format=yuva420p[bg];[{ov_idx}:v]fps=30,format=yuva420p[fg];[bg][fg]overlay=0:0:eof_action=pass:shortest=0,format=yuv420p[vfin]")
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
        # Cache pre-transition video only. Cross-shot effects are rebuilt from
        # both verified neighbours downstream. Audio is mixed on one sample clock.
        key = _segment_key(cmd, lut.path if use_lut else None, engine_digest=engine_digest,
                           dependencies={"audio": plan.audio.model_dump(mode="json"),
                                         "audio_bridge": shot.audio_bridge, "sfx": shot.sfx_cue,
                                         "transition": [shot.transition_in, shot.transition_ms],
                                         "frames": [round(shot.in_ms*.03), round(shot.out_ms*.03)]}
                           ) if plan.timed_dialogue else ""
        previous = _prior_segment(reuse_segments, key)
        try:
            if previous is None:
                subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=240, **SAFE_SUBPROCESS_KWARGS)
            else:
                seg_out = previous
                applied.append("reused_verified_segment")
        except Exception as exc:
            err_msg = getattr(exc, "stderr", "") or str(exc)
            raise RuntimeError(f"Segment {idx} FFmpeg failed: {err_msg[:300]}") from exc

        t_in = shot.transition_in
        t_ms = shot.transition_ms
        if idx > 0 and t_in in ("CrossZoom", "DirectionalWarp", "custom_glsl") and prepared:
            fa = work_dir / f"gl_a_{idx}.png"
            fb = work_dir / f"gl_b_{idx}.png"
            gl_mp4 = work_dir / f"seg_{idx:02d}_gl_{t_in}.mp4"
            subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-sseof", "-0.08", "-i", str(prepared[-1].rendered_path), "-frames:v", "1", str(fa)], check=True, **SAFE_SUBPROCESS_KWARGS)
            subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(seg_out), "-frames:v", "1", str(fb)], check=True, **SAFE_SUBPROCESS_KWARGS)
            ok_gl = False
            if t_in == "custom_glsl":
                gl_res = author_and_verify_component(
                    CreativeAuthorSpec(
                        component_id=f"glsl_bridge_{idx}",
                        kind="glsl_transition",
                        creative_brief=plan.custom_optical.glsl_custom_brief or f"Fluid editorial transition entering {shot.role}",
                        width=w, height=h, fps=30, duration_s=0.5,
                    ),
                    work_dir / f"gl_auth_{idx}",
                    ai_hub=ai_hub if (ai_hub is not None and ai_hub.requests_remaining > 4 and (ai_hub._remaining_seconds() if hasattr(ai_hub, "_remaining_seconds") else 999.0) > 400) else None,
                    probe_frame_a=fa,
                    probe_frame_b=fb,
                    render_final=True,
                )
                if gl_res.ok and gl_res.artifact_path is not None:
                    gl_mp4 = gl_res.artifact_path
                    ok_gl = True
            else:
                ok_gl = run_gl_transition_clip(frame_a_png=fa, frame_b_png=fb, transition_name=t_in, out_mp4=gl_mp4, width=w, height=h, duration_s=0.45)

            if ok_gl:
                engines.append("webgl2_gl_transitions")
                prepared.append(
                    PreparedClipArtifact(
                        asset_id=shot.asset_id, role="detail", rendered_path=gl_mp4, duration_ms=500 if t_in == "custom_glsl" else 450,
                        transition_in="hard_cut", transition_ms=0, effects_applied=[f"gl_transition:{t_in}"],
                        shot_index=idx,
                    )
                )
                t_in, t_ms = "hard_cut", 0
            else:
                t_in = "smoothleft"

        if previous is not None:
            # Duration was probed on A and the artifact digest still matches.
            exact_ms = next(p.duration_ms for p in reuse_segments
                            if p.render_key == key and p.rendered_path == previous)
        else:
            probe = json.loads(subprocess.check_output(
                [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(seg_out)],
                timeout=30, **SAFE_SUBPROCESS_KWARGS,
            ))
            exact_ms = int(round(float(probe["format"]["duration"]) * 1000.0))
        if idx == 0 or exact_ms < 1500 or (t_ms >= exact_ms - 220):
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
                shot_index=idx,
                source_in_ms=int(round(src_in_s * 1000)),
                source_out_ms=int(round(src_out_s * 1000)),
                pip_mode=shot.pip_mode,
                motion_curve=shot.motion_curve,
                push_in_zoom=shot.push_in_zoom,
                audio_bridge=shot.audio_bridge,
                sfx_cue=shot.sfx_cue,
                shot_effects=list(shot.effects),
                render_key=key,
                render_digest=_file_digest(seg_out) if key else "",
            )
        )

    # Export industry-standard OpenTimelineIO interchange file cleanly
    otio_path: Path | None = None
    try:
        otio_clips = [
            {"asset_id": p.asset_id, "source_in_ms": p.source_in_ms, "duration_ms": p.duration_ms, "note": p.role}
            for p in prepared
        ]
        otio_path = work_dir / "timeline_interchange.otio"
        otio_sc = work_dir / "write_otio.py"
        otio_cfg = work_dir / "otio_cfg.json"
        otio_cfg.write_text(json.dumps({"repo_root": str(Path(__file__).resolve().parents[2]), "name": plan.niche[:40], "clips": otio_clips, "out": str(otio_path)}), encoding="utf-8")
        otio_sc.write_text(
            "import json, pathlib, sys; cfg=json.loads(pathlib.Path(sys.argv[1]).read_text()); sys.path.insert(0, cfg['repo_root']); "
            "from leafray_stack.engines.python.interchange_otio import export_recipes_to_otio; "
            "export_recipes_to_otio(cfg['name'], cfg['clips'], pathlib.Path(cfg['out']), fps=30.0)",
            encoding="utf-8",
        )
        if subprocess.run([str(PY_ENV_PYTHON), "-B", str(otio_sc), str(otio_cfg)], capture_output=True, timeout=20, **SAFE_SUBPROCESS_KWARGS).returncode == 0 and otio_path.is_file():
            engines.append("opentimelineio")
    except Exception:
        otio_path = None

    return ExecutionArtifacts(
        prepared_clips=prepared,
        mastered_audio_path=None if silent_bed else mastered_wav,
        motion_overlay_path=motion_webm,
        audio_license_note=audio_license_note,
        audio_lufs_report=audio_rep,
        wgpu_proof_png=wgpu_proof_png,
        wgpu_hald_png=wgpu_hald_png,
        beats_used_s=beats_s[:24],
        engines_executed=sorted(set(engines)),
        motion_plates=motion_plates,
        sfx_cues=sfx_cues,
        otio_path=otio_path,
        ocio_active=ocio_active,
        shot_starts_ms=shot_starts_ms,
    )
