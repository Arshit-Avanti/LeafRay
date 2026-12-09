"""Technical QC + Multimodal Creative Quality Evaluator & Bounded Refiner.

Strictly uses Gemini 3.8 Flash for multimodal contact-sheet inspection (escalating to
Antigravity CLI if unavailable); honestly distinguishes classical technical verification
from artistic AI critique when both AI providers are unavailable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import subprocess
from typing import Any

from leafray_stack.engines.python import PY_ENV_PYTHON, SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg

from .ai_provider import AIProviderHub
from .research_director import AutonomousProductionPlan

_REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass
class EvaluationReport:
    technical_passed: bool
    strict_decode_ok: bool
    duration_s: float
    integrated_lufs: float
    true_peak_dbtp: float
    black_frames_fraction: float
    frozen_gaps_count: int
    overall_score: int  # 0-100
    ai_artistic_critique_active: bool
    critique_summary: str
    weaknesses: list[str] = field(default_factory=list)
    recommended_refinement: str = "none"  # "none" | "lift_exposure_and_lut" | "trim_tail_tighter" | "soften_vignette" | "reposition_overlay_safe_zone"
    evaluator_provider: str = "classical_technical_only"
    contact_sheet_path: str = ""


_TECH_QC_SCRIPT = r'''
import json, pathlib, sys
import av, cv2, numpy as np, pyloudnorm as pyln, soundfile as sf
sys.path.insert(0, sys.argv[2])
from leafray_stack.engines.python import resolve_ffmpeg

mp4 = pathlib.Path(sys.argv[1])
wav_tmp = mp4.with_suffix(".eval_audio.wav")
ffmpeg = resolve_ffmpeg()

lufs = -70.0
peak_dbtp = -70.0
try:
    ok = __import__("subprocess").run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(mp4), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(wav_tmp)],
        capture_output=True
    ).returncode == 0
    if ok and wav_tmp.is_file():
        y, sr = sf.read(str(wav_tmp), dtype="float32", always_2d=True)
        if len(y) > sr // 2:
            meter = pyln.Meter(sr)
            lufs = float(meter.integrated_loudness(y))
            peak_dbtp = float(20.0 * np.log10(max(1e-7, float(np.max(np.abs(y))))))
finally:
    wav_tmp.unlink(missing_ok=True)

container = av.open(str(mp4))
vstream = container.streams.video[0]
frame_count = 0
black_count = 0
frozen_gaps = 0
prev_small = None
lumas = []
for frame in container.decode(video=0):
    frame_count += 1
    if frame_count % 4 != 0:
        continue
    arr = frame.to_ndarray(format="gray")
    small = cv2.resize(arr, (96, 54), interpolation=cv2.INTER_AREA)
    m = float(small.mean() / 255.0)
    lumas.append(m)
    if m < 0.04:
        black_count += 1
    if prev_small is not None:
        diff = float(np.mean(np.abs(small.astype(np.float32) - prev_small.astype(np.float32))))
        if diff < 0.15:
            frozen_gaps += 1
    prev_small = small
dur_s = float(container.duration / av.time_base) if container.duration else (frame_count / float(vstream.average_rate or 30))
container.close()

black_frac = black_count / max(1, len(lumas))
print(json.dumps({
    "strict_decode_ok": frame_count > 10,
    "frame_count": frame_count,
    "duration_s": round(dur_s, 3),
    "mean_luma": round(float(np.mean(lumas)) if lumas else 0.0, 3),
    "integrated_lufs": round(lufs, 2),
    "true_peak_dbtp": round(peak_dbtp, 2),
    "black_frames_fraction": round(black_frac, 4),
    "frozen_gaps_count": int(frozen_gaps),
}))
'''


def _eval_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "overall_score": {"type": "integer"},
            "critique_summary": {"type": "string"},
            "weaknesses": {"type": "array", "items": {"type": "string"}},
            "recommended_refinement": {
                "type": "string",
                "enum": ["none", "lift_exposure_and_lut", "trim_tail_tighter", "soften_vignette", "reposition_overlay_safe_zone"],
            },
        },
        "required": ["overall_score", "critique_summary", "weaknesses", "recommended_refinement"],
    }


def evaluate_rendered_video(
    *,
    video_path: Path,
    plan: AutonomousProductionPlan,
    work_dir: Path,
    ai_hub: AIProviderHub | None = None,
) -> EvaluationReport:
    """Run strict technical verification + AI creative quality evaluation."""
    work_dir.mkdir(parents=True, exist_ok=True)
    qc_script = work_dir / "eval_qc.py"
    qc_script.write_text(_TECH_QC_SCRIPT, encoding="utf-8")
    proc = subprocess.run([str(PY_ENV_PYTHON), "-B", str(qc_script), str(video_path), str(_REPO_ROOT)], capture_output=True, text=True, timeout=90, **SAFE_SUBPROCESS_KWARGS)
    if proc.returncode != 0:
        raise RuntimeError(f"Technical QC failed: {proc.stderr[:300]}")
    tech = json.loads(proc.stdout)

    sheet = work_dir / f"{video_path.stem}_eval_sheet.png"
    dur = max(2.0, float(tech["duration_s"]))
    subprocess.run(
        [
            resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(video_path),
            "-vf", f"fps=6/{dur:.3f},scale=480:-1,tile=3x2",
            "-frames:v", "1", "-update", "1", str(sheet),
        ],
        check=True,
        timeout=30,
        **SAFE_SUBPROCESS_KWARGS,
    )

    tech_ok = (
        tech["strict_decode_ok"]
        and tech["black_frames_fraction"] < 0.08
        and -22.0 <= tech["integrated_lufs"] <= -10.0
        and tech["true_peak_dbtp"] <= -0.5
    )

    score = 78 if tech_ok else 45
    summary = (
        f"Technical verification {'PASSED' if tech_ok else 'FAILED'} "
        f"({tech['duration_s']}s, {tech['integrated_lufs']} LUFS, {tech['true_peak_dbtp']} dBTP, luma={tech['mean_luma']}); "
        "AI artistic visual review unavailable."
    )
    weaknesses: list[str] = []
    if tech["mean_luma"] < 0.24:
        weaknesses.append("Rendered frames appear slightly dark.")
    if tech["black_frames_fraction"] >= 0.08:
        weaknesses.append("Excessive near-black frames detected.")
    if tech["frozen_gaps_count"] > 4:
        weaknesses.append("Static/frozen low-motion segments detected.")

    rec_fix = "lift_exposure_and_lut" if tech["mean_luma"] < 0.22 else "none"
    provider = "classical_technical_only"
    ai_active = False

    if ai_hub is not None and sheet.is_file():
        prompt = (
            "You are LeafRay's Chief Film & Motion Quality Critic.\n"
            "Inspect the attached 3x2 chronological contact sheet from the rendered edit.\n"
            f"Concept: {plan.creative_concept}\n"
            f"Motion Overlay Safe Zone: {plan.motion_graphics.safe_zone}, Headline: {plan.motion_graphics.headline!r}\n"
            f"Measured Technical Telemetry: duration={tech['duration_s']}s, luma={tech['mean_luma']}, "
            f"LUFS={tech['integrated_lufs']}, peak={tech['true_peak_dbtp']} dBTP, black={tech['black_frames_fraction']}.\n"
            "Evaluate temporal visual progression across the 6 panels, framing, color/lighting cohesion, typography placement/contrast, and recommend at most ONE actionable fix if needed."
        )
        res = ai_hub.request_structured(
            task_kind="multimodal_creative_evaluation",
            prompt=prompt,
            schema=_eval_schema(),
            image_paths=[sheet],
            prefer_antigravity=False,
            max_output_tokens=900,
            temperature=0.2,
        )
        if res.ok and res.is_real_ai and res.payload:
            ai_active = True
            provider = f"{res.provider} ({res.model})"
            score = max(0, min(100, int(res.payload.get("overall_score", score))))
            summary = str(res.payload.get("critique_summary") or summary)
            weaknesses = [str(w) for w in (res.payload.get("weaknesses") or weaknesses)][:6]
            cand_fix = str(res.payload.get("recommended_refinement") or "none")
            if cand_fix in ("none", "lift_exposure_and_lut", "trim_tail_tighter", "soften_vignette", "reposition_overlay_safe_zone"):
                rec_fix = cand_fix
        else:
            weaknesses.append(f"AI visual critic unavailable ({res.error_detail[:100]}).")

    return EvaluationReport(
        technical_passed=tech_ok,
        strict_decode_ok=tech["strict_decode_ok"],
        duration_s=tech["duration_s"],
        integrated_lufs=tech["integrated_lufs"],
        true_peak_dbtp=tech["true_peak_dbtp"],
        black_frames_fraction=tech["black_frames_fraction"],
        frozen_gaps_count=tech["frozen_gaps_count"],
        overall_score=score,
        ai_artistic_critique_active=ai_active,
        critique_summary=summary,
        weaknesses=weaknesses,
        recommended_refinement=rec_fix,
        evaluator_provider=provider,
        contact_sheet_path=str(sheet),
    )


def apply_bounded_refinement(plan: AutonomousProductionPlan, eval_report: EvaluationReport) -> tuple[AutonomousProductionPlan, bool]:
    """Apply at most one bounded within-project refinement step (zero cross-project RSI)."""
    fix = eval_report.recommended_refinement
    if fix == "none" and eval_report.overall_score >= 74 and eval_report.technical_passed:
        return plan, False
    updated = plan.model_copy(deep=True)
    if fix == "lift_exposure_and_lut":
        updated.color.lut_intensity = max(0.28, updated.color.lut_intensity - 0.12)
        updated.color.contrast_boost = max(1.00, updated.color.contrast_boost - 0.02)
        for s in updated.shots:
            s.exposure_gain = min(0.18, s.exposure_gain + 0.06)
        updated.planning_notes.append("Bounded refinement: lifted shot exposure and balanced LUT intensity.")
        return updated, True
    if fix == "soften_vignette":
        updated.color.vignette_strength = max(0.06, updated.color.vignette_strength * 0.5)
        updated.color.grain_strength = max(2.0, updated.color.grain_strength * 0.7)
        updated.planning_notes.append("Bounded refinement: softened edge vignette and grain.")
        return updated, True
    if fix == "reposition_overlay_safe_zone":
        order = ["bottom_left", "bottom_right", "top_left", "top_right"]
        cur = updated.motion_graphics.safe_zone
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "top_left"
        updated.motion_graphics.safe_zone = nxt  # type: ignore[assignment]
        updated.planning_notes.append(f"Bounded refinement: repositioned motion overlay safe zone to {nxt}.")
        return updated, True
    if fix == "trim_tail_tighter":
        changed = False
        for s in updated.shots:
            if s.out_ms - s.in_ms > 2800:
                s.out_ms -= 400
                changed = True
        if changed:
            updated.planning_notes.append("Bounded refinement: tightened long shot tails.")
            return updated, True
    return plan, False
