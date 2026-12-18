"""LEAFRAY Pro Studio — Multimodal Audiovisual Critic & Objective Quality Gate.

Combines:
- 3x3 high-res timestamped visual contact sheet + audio waveform/cut timeline bar
- EBU R128 loudness & true-peak verification via FFmpeg
- V1 objective checks (temporal flicker, black/frozen frames, safe margins, layer overlap,
  narrative duration preservation)
- Qwen3.5-4B Vision multimodal inspection of rendered frames for real creative flaws
  (contrast/scrim, safe-zone collisions, matte artifacts, shot-to-shot color consistency,
  pacing, storytelling payoff, restraint).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import subprocess
from typing import Any, Optional

from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg, resolve_ffprobe
from .creative_knowledge import lint_composition_craft
from .narrative_editor import count_causal_stage_regressions

PRIMARY_TITLE_TYPES = frozenset({"kinetic_title", "monumental_behind", "end_card"})
GLOBAL_NON_SHOT_BOUND_TYPES = frozenset({
    "caption_track", "threejs_shader", "art_style_overlay", "ground_telemetry",
    "webgl_fluid", "quarks_vfx", "spark_splat",
})


def _parse_hex_rgb(hex_color: str) -> tuple[float, float, float] | None:
    s = str(hex_color or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return None
    try:
        return int(s[0:2], 16) / 255.0, int(s[2:4], 16) / 255.0, int(s[4:6], 16) / 255.0
    except ValueError:
        return None


def wcag_relative_luminance(hex_color: str) -> float:
    """WCAG 2.1 relative luminance for an sRGB #RRGGBB hex string."""
    rgb = _parse_hex_rgb(hex_color)
    if rgb is None:
        return 0.0

    def _lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (_lin(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def wcag_contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    """WCAG 2.1 contrast ratio in [1.0, 21.0] between two hex colors."""
    l1 = wcag_relative_luminance(fg_hex)
    l2 = wcag_relative_luminance(bg_hex)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def check_wcag_aa_contrast(
    comp: dict[str, Any],
    bp: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Enforce WCAG AA contrast: >= 4.5:1 for small text and >= 3.0:1 for large text."""
    issues: list[dict[str, Any]] = []
    pal = (comp.get("design_system") or {}).get("palette") or {}
    if not pal and bp:
        pal = bp.get("palette") or {}

    bg_primary = str(pal.get("surface") or pal.get("primary") or "#0c0a09")
    ink = str(pal.get("ink") or "#f7f2ea")
    accent = str(pal.get("accent") or "#d9a45b")

    if _parse_hex_rgb(ink) and _parse_hex_rgb(bg_primary):
        cr_ink = wcag_contrast_ratio(ink, bg_primary)
        if cr_ink < 4.5:
            issues.append({
                "check": "wcag_aa_small_text_contrast",
                "time_s": 0.0,
                "severity": "fail",
                "detail": f"Palette ink {ink} on {bg_primary} contrast {cr_ink:.2f}:1 < 4.5:1 WCAG AA.",
            })

    if _parse_hex_rgb(accent) and _parse_hex_rgb(bg_primary):
        cr_acc = wcag_contrast_ratio(accent, bg_primary)
        if cr_acc < 3.0:
            issues.append({
                "check": "wcag_aa_large_text_contrast",
                "time_s": 0.0,
                "severity": "fail",
                "detail": f"Palette accent {accent} on {bg_primary} contrast {cr_acc:.2f}:1 < 3.0:1 WCAG AA.",
            })

    # Also validate raw blueprint palette if supplied before compiler normalization
    if bp and isinstance(bp.get("palette"), dict):
        bpal = bp["palette"]
        b_bg = str(bpal.get("primary") or bg_primary)
        b_ink = str(bpal.get("ink") or "")
        b_acc = str(bpal.get("accent") or "")
        if _parse_hex_rgb(b_ink) and _parse_hex_rgb(b_bg):
            cr_bi = wcag_contrast_ratio(b_ink, b_bg)
            if cr_bi < 4.5:
                issues.append({
                    "check": "wcag_aa_blueprint_ink_contrast",
                    "time_s": 0.0,
                    "severity": "fail",
                    "detail": f"Blueprint ink {b_ink} on {b_bg} contrast {cr_bi:.2f}:1 < 4.5:1 WCAG AA.",
                })
        if _parse_hex_rgb(b_acc) and _parse_hex_rgb(b_bg):
            cr_ba = wcag_contrast_ratio(b_acc, b_bg)
            if cr_ba < 3.0:
                issues.append({
                    "check": "wcag_aa_blueprint_accent_contrast",
                    "time_s": 0.0,
                    "severity": "fail",
                    "detail": f"Blueprint accent {b_acc} on {b_bg} contrast {cr_ba:.2f}:1 < 3.0:1 WCAG AA.",
                })

    for lyr in (comp.get("motion_graphics") or {}).get("layers", []):
        content = lyr.get("content") or {}
        fg = content.get("color") or content.get("text_color")
        bg = content.get("bg_color") or bg_primary
        if fg and _parse_hex_rgb(str(fg)) and _parse_hex_rgb(str(bg)):
            font_sz = float(content.get("font_size", 18 if lyr.get("type") != "monumental_behind" else 220))
            is_large = font_sz >= 24.0
            min_cr = 3.0 if is_large else 4.5
            cr = wcag_contrast_ratio(str(fg), str(bg))
            if cr < min_cr:
                issues.append({
                    "check": "wcag_aa_layer_contrast",
                    "time_s": round(float(lyr.get("start_s", 0.0)), 2),
                    "severity": "fail",
                    "detail": f"Layer '{lyr.get('id')}' contrast {cr:.2f}:1 < {min_cr:.1f}:1 ({'large' if is_large else 'small'} text).",
                })
    return issues


def check_primary_title_overlaps(comp: dict[str, Any]) -> list[dict[str, Any]]:
    """Fail if any two primary titles overlap in time."""
    issues: list[dict[str, Any]] = []
    layers = (comp.get("motion_graphics") or {}).get("layers", [])
    primaries = [l for l in layers if l.get("type") in PRIMARY_TITLE_TYPES]
    for i in range(len(primaries)):
        for j in range(i + 1, len(primaries)):
            a, b = primaries[i], primaries[j]
            ov = min(float(a["end_s"]), float(b["end_s"])) - max(float(a["start_s"]), float(b["start_s"]))
            if ov > 0.05:
                issues.append({
                    "check": "primary_title_overlap",
                    "time_s": round(max(float(a["start_s"]), float(b["start_s"])), 2),
                    "severity": "fail",
                    "detail": f"Primary titles '{a['id']}' and '{b['id']}' overlap by {ov:.2f}s.",
                })
    return issues


def _find_owning_shot(layer: dict[str, Any], shots: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not shots:
        return None
    l_s = float(layer.get("start_s", 0.0))
    l_e = float(layer.get("end_s", 0.0))
    best_sh = None
    best_ov = -1.0
    for sh in shots:
        sh_s = float(sh["timeline_start_s"])
        sh_e = float(sh["timeline_end_s"])
        ov = min(l_e, sh_e) - max(l_s, sh_s)
        if ov > best_ov:
            best_ov = ov
            best_sh = sh
    if best_ov > 0.0:
        return best_sh
    return min(shots, key=lambda sh: abs(float(sh["timeline_start_s"]) - l_s))


def check_overlay_shot_bounds(comp: dict[str, Any]) -> list[dict[str, Any]]:
    """Fail if any non-bridge overlay bleeds past its owning shot's out-point."""
    issues: list[dict[str, Any]] = []
    shots = (comp.get("timeline") or {}).get("shots", [])
    layers = (comp.get("motion_graphics") or {}).get("layers", [])
    if not shots:
        return issues

    for lyr in layers:
        ltype = str(lyr.get("type") or "")
        if ltype in GLOBAL_NON_SHOT_BOUND_TYPES:
            continue
        content = lyr.get("content") or {}
        if lyr.get("is_transition_bridge") or content.get("transition_bridge"):
            continue
        owner = _find_owning_shot(lyr, shots)
        if owner is None:
            continue
        l_e = float(lyr.get("end_s", 0.0))
        sh_e = float(owner["timeline_end_s"])
        if l_e > sh_e + 1e-3:
            issues.append({
                "check": "overlay_bleeds_past_shot_out",
                "time_s": round(sh_e, 2),
                "severity": "fail",
                "detail": f"Overlay '{lyr.get('id')}' ends at {l_e:.3f}s past owning shot '{owner.get('id')}' out-point {sh_e:.3f}s.",
            })
    return issues


def check_causal_stage_order(
    comp: dict[str, Any],
    analyses: list[Any] | None = None,
    user_prompt: str = "",
) -> list[dict[str, Any]]:
    """Fail if shots regress out of deterministic causal stage order (prep -> process -> reveal)."""
    shots = (comp.get("timeline") or {}).get("shots", [])
    lookup: dict[str, str] = {}
    for a in (analyses or []):
        path = getattr(a, "path", None) if not isinstance(a, dict) else a.get("path")
        alias = getattr(a, "alias", None) if not isinstance(a, dict) else a.get("alias")
        vs = getattr(a, "vision_summary", "") if not isinstance(a, dict) else a.get("vision_summary", "")
        if path:
            lookup[str(path)] = str(vs or "")
        if alias:
            lookup[str(alias)] = str(vs or "")

    regs = count_causal_stage_regressions(shots, lookup, user_prompt=user_prompt)
    if regs > 0:
        return [{
            "check": "causal_stage_regression",
            "time_s": 0.0,
            "severity": "fail",
            "detail": f"Timeline contains {regs} causal stage order inversion(s) (reveal before prep/process).",
        }]
    return []


WIDGET_OVERLAY_TYPES = frozenset({
    "kinetic_title", "glass_card", "emphasis_card", "infographic_panel", "chapter_badge",
    "lower_third", "vector_math_diagram", "anatomy_reveal", "teardown_cutaway",
    "subject_callout", "custom_svg_diagram", "fascia_network", "lip_sync_overlay",
    "lottie_animation", "threejs_3d_object",
})


def _estimate_layer_area_fraction(layer: dict[str, Any], w: int, h: int) -> float:
    c = layer.get("content") or {}
    box = c.get("editorial_box")
    if isinstance(box, (list, tuple)) and len(box) == 4:
        return max(0.0, (float(box[2]) - float(box[0])) * (float(box[3]) - float(box[1])))
    ltype = str(layer.get("type") or "")
    if ltype == "chapter_badge":
        return 0.045
    if ltype == "subject_callout":
        return 0.055
    if ltype == "lottie_animation":
        sz = float(c.get("size_px", 150))
        return (sz * sz) / max(1.0, float(w * h))
    w_px = float(c.get("width_px", 460))
    est_h = 260.0 if ltype in ("infographic_panel", "vector_math_diagram", "anatomy_reveal", "teardown_cutaway") else 170.0
    return min(0.24, (w_px * est_h) / max(1.0, float(w * h)))


def check_overlay_clutter_caps(comp: dict[str, Any]) -> list[dict[str, Any]]:
    """Enforce hard frame-budget (<= 25% area) and <= 1 widget on shots < 3.0s."""
    issues: list[dict[str, Any]] = []
    meta = comp.get("meta") or {}
    w = int(meta.get("width") or 1920)
    h = int(meta.get("height") or 1080)
    shots = (comp.get("timeline") or {}).get("shots", [])
    layers = (comp.get("motion_graphics") or {}).get("layers", [])
    non_end = [
        l for l in layers
        if str(l.get("type") or "") in WIDGET_OVERLAY_TYPES and str(l.get("type") or "") != "end_card"
    ]
    sample_ts = sorted({float(l.get("start_s", 0.0)) + 0.05 for l in non_end} | {
        0.5 * (float(l.get("start_s", 0.0)) + float(l.get("end_s", 0.0))) for l in non_end
    })
    for ts in sample_ts:
        active_lyrs = [l for l in non_end if float(l.get("start_s", 0.0)) <= ts <= float(l.get("end_s", 0.0))]
        area = sum(_estimate_layer_area_fraction(l, w, h) for l in active_lyrs)
        if area > 0.25 + 1e-4:
            issues.append({
                "check": "overlay_area_budget_exceeded",
                "time_s": round(ts, 2),
                "severity": "fail",
                "detail": f"Active non-end-card overlays occupy {area * 100:.1f}% (> 25.0% cap) at t={ts:.2f}s.",
            })
            break
    for sh in shots:
        sdur = float(sh.get("timeline_end_s", 0.0)) - float(sh.get("timeline_start_s", 0.0))
        if 0.1 < sdur < 3.0:
            s0 = float(sh["timeline_start_s"]) + 0.05
            s1 = float(sh["timeline_end_s"]) - 0.05
            active_w = [
                l for l in non_end
                if min(float(l.get("end_s", 0.0)), s1) - max(float(l.get("start_s", 0.0)), s0) > 0.10
            ]
            if len(active_w) > 1:
                issues.append({
                    "check": "short_shot_widget_cap",
                    "time_s": round(float(sh["timeline_start_s"]), 2),
                    "severity": "fail",
                    "detail": f"Shot '{sh.get('id')}' ({sdur:.2f}s < 3.0s) has {len(active_w)} graphic widgets (max 1).",
                })
    return issues


def validate_revision_candidate(
    initial_comp: dict[str, Any],
    revised_comp: dict[str, Any],
    *,
    initial_bp: dict[str, Any] | None = None,
    revised_bp: dict[str, Any] | None = None,
    analyses: list[Any] | None = None,
    user_prompt: str = "",
) -> dict[str, Any]:
    """Hard deterministic Critic Veto before accepting a Qwen Vision revised blueprint/composition."""
    title_issues = check_primary_title_overlaps(revised_comp)
    bleed_issues = check_overlay_shot_bounds(revised_comp)
    contrast_issues = check_wcag_aa_contrast(revised_comp, bp=revised_bp)
    causal_rev = check_causal_stage_order(revised_comp, analyses=analyses, user_prompt=user_prompt)
    causal_init = check_causal_stage_order(initial_comp, analyses=analyses, user_prompt=user_prompt)

    causal_regressed = bool(causal_rev) and (len(causal_rev) >= len(causal_init))
    hard_issues = (
        title_issues + bleed_issues + contrast_issues + editorial_overlay_issues(revised_comp)
        + check_overlay_clutter_caps(revised_comp) + (causal_rev if causal_regressed else [])
    )
    reasons = [it["detail"] for it in hard_issues]
    return {
        "accepted": len(hard_issues) == 0,
        "rejected": len(hard_issues) > 0,
        "reasons": reasons,
        "checks": {
            "primary_title_overlaps": title_issues,
            "overlay_shot_bleeds": bleed_issues,
            "wcag_aa_contrast": contrast_issues,
            "causal_stage_order": causal_rev,
        },
    }


def _score_critic_report(rep: CriticReport | None) -> tuple[int, int, int, float]:
    """Higher tuple is better: (technical_passed, -fail_count, -warning_count, -flicker)."""
    if rep is None:
        return (1, 0, 0, 0.0)
    fails = sum(1 for x in rep.objective_issues if x.get("severity") == "fail")
    warns = sum(1 for x in rep.objective_issues if x.get("severity") != "fail")
    return (1 if rep.technical_passed else 0, -fails, -warns, -float(rep.temporal_flicker_p90))


def select_better_candidate(
    initial_comp: dict[str, Any],
    revised_comp: dict[str, Any],
    *,
    critic_v1: CriticReport | None = None,
    critic_v2: CriticReport | None = None,
    initial_bp: dict[str, Any] | None = None,
    revised_bp: dict[str, Any] | None = None,
    analyses: list[Any] | None = None,
    user_prompt: str = "",
) -> tuple[str, dict[str, Any]]:
    """Retain the better candidate between initial and revised productions."""
    veto = validate_revision_candidate(
        initial_comp,
        revised_comp,
        initial_bp=initial_bp,
        revised_bp=revised_bp,
        analyses=analyses,
        user_prompt=user_prompt,
    )
    if veto["rejected"]:
        return "initial", veto

    if critic_v1 is not None and critic_v2 is not None:
        if _score_critic_report(critic_v2) < _score_critic_report(critic_v1):
            veto["accepted"] = False
            veto["rejected"] = True
            veto["reasons"].append("Revised render scored lower on objective technical/craft metrics than initial render.")
            return "initial", veto

    return "revised", veto


@dataclass
class CriticReport:
    mp4_path: str
    contact_sheet_path: str
    technical_passed: bool
    creative_ready: bool
    resolution: str
    fps: str
    duration_s: float
    integrated_lufs: float
    true_peak_dbtp: float
    temporal_flicker_p90: float
    black_frame_fraction: float
    objective_issues: list[dict[str, Any]] = field(default_factory=list)
    vision_findings: list[dict[str, Any]] = field(default_factory=list)
    vision_summary: str = ""
    revision_instructions: list[str] = field(default_factory=list)
    critic_provider: str = "objective_only"
    critic_stats: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mp4_path": self.mp4_path,
            "contact_sheet_path": self.contact_sheet_path,
            "technical_passed": self.technical_passed,
            "creative_ready": self.creative_ready,
            "resolution": self.resolution,
            "fps": self.fps,
            "duration_s": self.duration_s,
            "integrated_lufs": self.integrated_lufs,
            "true_peak_dbtp": self.true_peak_dbtp,
            "temporal_flicker_p90": self.temporal_flicker_p90,
            "black_frame_fraction": self.black_frame_fraction,
            "objective_issues": self.objective_issues,
            "vision_findings": self.vision_findings,
            "vision_summary": self.vision_summary,
            "revision_instructions": self.revision_instructions,
            "critic_provider": self.critic_provider,
            "critic_stats": self.critic_stats,
        }


def should_early_exit_v1(critic: CriticReport, user_feedback: str = "", *,
                         render_metrics: dict | None = None, composition: dict | None = None) -> bool:
    """Return True when v1 passes all objective/WCAG/copy checks and has zero high/medium blocking flaws."""
    if str(user_feedback or "").strip():
        return False
    if not critic.technical_passed:
        return False
    if render_metrics is not None:
        if not critic.critic_provider.startswith("local_qwen"):
            return False
        from .editorial_graphics import PLACED_TYPES
        required = {l["id"] for l in (composition or {}).get("motion_graphics", {}).get("layers", [])
                    if l["type"] in PLACED_TYPES | {"end_card", "monumental_behind"}}
        verified = {check["layer"] for check in render_metrics.get("rendered_pixel_checks", [])
                    if check.get("passed") or (check.get("fallback") or {}).get("passed")}
        if not required <= verified:
            return False
    if any(str(x.get("severity") or "") == "fail" for x in (critic.objective_issues or [])):
        return False
    blocking = [
        vf for vf in (critic.vision_findings or [])
        if str(vf.get("severity") or "medium").lower() in ("high", "medium")
    ]
    return len(blocking) == 0 and len(critic.objective_issues or []) == 0


def _probe_and_measure_audio(mp4_path: str) -> dict[str, Any]:
    ffprobe = resolve_ffprobe()
    ffmpeg = resolve_ffmpeg()
    probe_raw = subprocess.check_output(
        [ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", mp4_path],
        timeout=30,
        **SAFE_SUBPROCESS_KWARGS,
    ).decode("utf-8", errors="replace")
    info = json.loads(probe_raw)
    dur = float(info["format"]["duration"])
    vstream = next(s for s in info["streams"] if s["codec_type"] == "video")
    astream = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)

    lufs = -70.0
    tp = -70.0
    if astream:
        proc = subprocess.run(
            [ffmpeg, "-i", mp4_path, "-af", "loudnorm=I=-14:TP=-1.5:LRA=9:print_format=json", "-f", "null", "-"],
            capture_output=True, text=True, timeout=45, **SAFE_SUBPROCESS_KWARGS,
        )
        m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr, re.S)
        if m:
            lj = json.loads(m.group(0))
            try:
                lufs = float(lj.get("input_i", -70.0))
                tp = float(lj.get("input_tp", -70.0))
            except (TypeError, ValueError):
                pass
    return {
        "duration_s": round(dur, 3),
        "resolution": f"{vstream['width']}x{vstream['height']}",
        "fps": str(vstream.get("r_frame_rate") or "24/1"),
        "has_audio": astream is not None,
        "integrated_lufs": round(lufs, 2),
        "true_peak_dbtp": round(tp, 2),
    }


def _build_contact_sheet_and_temporal(mp4_path: str, sheet_path: Path, comp: dict[str, Any]) -> dict[str, Any]:
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(mp4_path)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
    n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    dur = max(0.5, n_frames / max(1.0, fps))
    sample_indices = [min(max(0, n_frames - 1), int(round((i + 0.35) / 9.0 * max(1, n_frames - 1)))) for i in range(9)]

    tiles: list[np.ndarray] = []
    lumas: list[float] = []
    black_cnt = 0
    idx = 0
    sample_set = set(sample_indices)
    sampled_map: dict[int, np.ndarray] = {}

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % 2 == 0:
            small = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (96, 54), interpolation=cv2.INTER_AREA)
            m = float(small.mean() / 255.0)
            lumas.append(m)
            if m < 0.035:
                black_cnt += 1
        if idx in sample_set:
            t_s = idx / max(1.0, fps)
            tile = cv2.resize(frame, (640, 360), interpolation=cv2.INTER_AREA)
            cv2.rectangle(tile, (0, 0), (148, 26), (10, 12, 16), -1)
            cv2.putText(tile, f"t={t_s:.2f}s", (10, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (240, 220, 165), 1, cv2.LINE_AA)
            sampled_map[idx] = tile
        idx += 1
    cap.release()

    for s_idx in sample_indices:
        if s_idx in sampled_map:
            tiles.append(sampled_map[s_idx])
    while len(tiles) < 9:
        tiles.append(np.zeros((360, 640, 3), dtype=np.uint8))

    grid = np.vstack([np.hstack(tiles[r * 3:(r + 1) * 3]) for r in range(3)])
    sheet_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(sheet_path), grid, [int(cv2.IMWRITE_JPEG_QUALITY), 90])

    flicker_p90 = 0.0
    if len(lumas) >= 4:
        d2 = np.abs(np.diff(np.array(lumas, dtype=np.float32), n=2))
        flicker_p90 = float(np.percentile(d2, 90))
    black_frac = black_cnt / max(1, len(lumas))
    return {
        "frame_count": idx,
        "duration_s": round(dur, 2),
        "temporal_flicker_p90": round(flicker_p90, 4),
        "black_frame_fraction": round(black_frac, 4),
    }


def _check_layer_overlaps(comp: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    layers = comp.get("motion_graphics", {}).get("layers", [])
    shots = comp.get("timeline", {}).get("shots", [])
    # Check simultaneous foreground card/title collisions
    fg = [
        l for l in layers
        if l.get("z_layer") == "foreground_overlay"
        and l.get("type") not in ("threejs_shader", "caption_track")
    ]
    for i in range(len(fg)):
        for j in range(i + 1, len(fg)):
            a, b = fg[i], fg[j]
            ov_start = max(float(a["start_s"]), float(b["start_s"]))
            ov_end = min(float(a["end_s"]), float(b["end_s"]))
            if ov_end - ov_start > 0.4:
                issues.append({
                    "check": "simultaneous_foreground_layers",
                    "time_s": round(ov_start, 2),
                    "severity": "warning",
                    "detail": f"Layers '{a['id']}' ({a['type']}) and '{b['id']}' ({b['type']}) overlap for {ov_end - ov_start:.2f}s.",
                })
    # Check ultra-short shots
    for sh in shots:
        dur = float(sh["timeline_end_s"]) - float(sh["timeline_start_s"])
        if dur < 0.7:
            issues.append({
                "check": "shot_too_short",
                "time_s": round(float(sh["timeline_start_s"]), 2),
                "severity": "fail",
                "detail": f"Shot '{sh['id']}' is {dur:.2f}s (<0.7s minimum).",
            })
    issues.extend(check_primary_title_overlaps(comp))
    issues.extend(check_overlay_shot_bounds(comp))
    issues.extend(check_wcag_aa_contrast(comp))
    issues.extend(editorial_overlay_issues(comp))
    issues.extend(check_overlay_clutter_caps(comp))
    return issues


def inspect_media_metrics_only(
    mp4_path: str | Path,
    comp: dict[str, Any],
    sheet_path: str | Path,
    *,
    expected_min_dialogue_s: float = 0.0,
) -> dict[str, Any]:
    """Run probe, LUFS/true-peak, contact sheet & temporal checks cleanly without loading Qwen."""
    mp4_str = str(mp4_path)
    sheet_p = Path(sheet_path)
    meta = _probe_and_measure_audio(mp4_str)
    temp = _build_contact_sheet_and_temporal(mp4_str, sheet_p, comp)
    issues = _check_layer_overlaps(comp)
    for craft in lint_composition_craft(comp):
        issues.append({
            "check": craft["rule"],
            "time_s": 0.0,
            "severity": craft["severity"],
            "detail": craft["detail"],
        })
    lufs = meta["integrated_lufs"]
    tp = meta["true_peak_dbtp"]
    if not meta["has_audio"] or lufs < -24.0 or lufs > -10.5:
        issues.append({
            "check": "audio_loudness",
            "time_s": 0.0,
            "severity": "fail",
            "detail": f"Integrated loudness {lufs} LUFS outside target [-18, -12] LUFS.",
        })
    if tp > -0.3:
        issues.append({
            "check": "true_peak_clipping",
            "time_s": 0.0,
            "severity": "fail",
            "detail": f"True peak {tp} dBTP exceeds -0.3 dBTP safety limit.",
        })
    if temp["temporal_flicker_p90"] > 0.08:
        issues.append({
            "check": "temporal_flicker",
            "time_s": 0.0,
            "severity": "warning",
            "detail": f"Temporal luminance flicker p90={temp['temporal_flicker_p90']:.4f}.",
        })
    if temp["black_frame_fraction"] > 0.12:
        issues.append({
            "check": "excessive_black_frames",
            "time_s": 0.0,
            "severity": "fail",
            "detail": f"Black frame fraction {temp['black_frame_fraction']:.3f} > 0.12.",
        })
    if expected_min_dialogue_s > 0.0 and meta["duration_s"] < expected_min_dialogue_s * 0.65:
        issues.append({
            "check": "dialogue_narrative_truncated",
            "time_s": 0.0,
            "severity": "fail",
            "detail": f"Duration {meta['duration_s']}s truncated below narrative floor {expected_min_dialogue_s * 0.65:.1f}s.",
        })
    import cv2

    img_full = cv2.imread(str(sheet_p))
    q_sheet_p = sheet_p.with_name(sheet_p.stem + "_qwen.jpg")
    if img_full is not None:
        img_small = cv2.resize(img_full, (768, 432), interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(q_sheet_p), img_small, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    return {
        "meta": meta,
        "temp": temp,
        "issues": issues,
        "q_sheet_path": str(q_sheet_p) if q_sheet_p.is_file() else str(sheet_p),
    }


def evaluate_pro_production(
    mp4_path: str | Path,
    comp: dict[str, Any],
    sheet_path: str | Path,
    *,
    expected_min_dialogue_s: float = 0.0,
    use_qwen_vision: bool = True,
    precomputed_metrics: Optional[dict[str, Any]] = None,
) -> CriticReport:
    """Critically evaluate complete rendered video with objective checks + Qwen3.5-4B Vision review."""
    mp4_str = str(mp4_path)
    sheet_p = Path(sheet_path)
    if precomputed_metrics is not None:
        meta = precomputed_metrics["meta"]
        temp = precomputed_metrics["temp"]
        issues = list(precomputed_metrics["issues"])
        q_sheet_p = Path(precomputed_metrics["q_sheet_path"])
    else:
        res = inspect_media_metrics_only(
            mp4_str, comp, sheet_p, expected_min_dialogue_s=expected_min_dialogue_s,
        )
        meta = res["meta"]
        temp = res["temp"]
        issues = res["issues"]
        q_sheet_p = Path(res["q_sheet_path"])
    lufs = meta["integrated_lufs"]
    tp = meta["true_peak_dbtp"]
    tech_ok = not any(x["severity"] == "fail" for x in issues)

    vision_findings: list[dict[str, Any]] = []
    vision_summary = ""
    rev_instructions: list[str] = [x["detail"] for x in issues]
    critic_provider = "objective_only"
    critic_stats: dict[str, Any] = {}

    if use_qwen_vision and q_sheet_p.is_file():
        schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "summary": {"type": "string", "maxLength": 140},
                "creative_ready": {"type": "boolean"},
                "findings": {
                    "type": "array",
                    "minItems": 0,
                    "maxItems": 3,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "time_s": {"type": "number", "minimum": 0, "maximum": 180},
                            "severity": {"type": "string", "enum": ["high", "medium", "low"]},
                            "area": {"type": "string", "enum": ["typography_contrast", "safe_zone_overlap", "color_consistency", "vfx_compositing", "pacing_story", "audio_mix"]},
                            "flaw": {"type": "string", "maxLength": 110},
                            "fix": {"type": "string", "maxLength": 110},
                        },
                        "required": ["time_s", "severity", "area", "flaw", "fix"],
                    },
                },
            },
            "required": ["summary", "creative_ready", "findings"],
        }
        compact_layers = [
            {"id": l["id"], "type": l["type"], "t": [l["start_s"], l["end_s"]], "z": l["z_layer"]}
            for l in comp.get("motion_graphics", {}).get("layers", [])[:12]
        ]
        prompt = (
            "Senior editor/VFX critic reviewing a 3x3 1080p contact sheet (timestamps top-left).\n"
            "Flag ONLY genuine high/medium blocking flaws (text contrast/overlap, matte bleed, color mismatch, pacing defect). "
            "If legibility, framing, color, and pacing look solid, set creative_ready=true and findings=[].\n"
            f"Title: {comp.get('meta', {}).get('title', '')} ({comp.get('meta', {}).get('production_type', '')}, {meta['duration_s']}s, {meta['integrated_lufs']} LUFS)\n"
            f"Layers: {json.dumps(compact_layers, separators=(',', ':'))}\n"
            f"Objective: {json.dumps(issues, separators=(',', ':'))}"
        )
        try:
            from leafray_stack.autonomous.local_inference import run_qwen_vision_json
            parsed, stats = run_qwen_vision_json(
                q_sheet_p.read_bytes(),
                prompt,
                schema,
                max_tokens=280,
                context=2048,
                image_max_tokens=256,
                timeout=180,
            )
            critic_stats = dict(stats)
            critic_provider = f"local_qwen_4b ({stats.get('model', 'Qwen3.5-4B')})"
            vision_summary = str(parsed.get("summary") or "")
            vision_findings = list(parsed.get("findings") or [])
            for vf in vision_findings:
                sev = str(vf.get("severity") or "medium").upper()
                rev_instructions.append(f"[{vf.get('time_s')}s {sev} {vf.get('area')}] {vf.get('flaw')} -> FIX: {vf.get('fix')}")
            blocking = [vf for vf in vision_findings if str(vf.get("severity") or "medium").lower() in ("high", "medium")]
            creative_ready = (bool(parsed.get("creative_ready", False)) or not blocking) and tech_ok and len(issues) == 0
        except Exception as exc:
            critic_provider = f"vision_error:{type(exc).__name__}"
            creative_ready = tech_ok and len(issues) == 0
    else:
        creative_ready = tech_ok and len(issues) == 0

    return CriticReport(
        mp4_path=mp4_str,
        contact_sheet_path=str(sheet_p),
        technical_passed=tech_ok,
        creative_ready=creative_ready,
        resolution=meta["resolution"],
        fps=meta["fps"],
        duration_s=meta["duration_s"],
        integrated_lufs=lufs,
        true_peak_dbtp=tp,
        temporal_flicker_p90=temp["temporal_flicker_p90"],
        black_frame_fraction=temp["black_frame_fraction"],
        objective_issues=issues,
        vision_findings=vision_findings,
        vision_summary=vision_summary,
        revision_instructions=rev_instructions,
        critic_provider=critic_provider,
        critic_stats=critic_stats,
    )


def local_overlay_contrast(frame_bgr, box, ink, accent, *, large=False, surface_dark="#111318"):
    """Test local sRGB pixels and return a WCAG-compliant polarity or scrim."""
    import numpy as np

    h, w = frame_bgr.shape[:2]
    x1, y1, x2, y2 = box
    pixels = frame_bgr[int(y1*h):max(int(y1*h)+1, int(y2*h)),
                       int(x1*w):max(int(x1*w)+1, int(x2*w)), ::-1].astype(np.float32) / 255

    def luminance(rgb):
        linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
        return linear @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)

    minimum = 3.0 if large else 4.5

    def ratio(background, foreground):
        fg = wcag_relative_luminance(foreground)
        return float(np.min((np.maximum(background, fg) + 0.05) / (np.minimum(background, fg) + 0.05)))

    luma = luminance(pixels)
    original = min(ratio(luma, ink), ratio(luma, accent))
    candidates = [(ink, accent, "palette"), ("#101216", "#101216", "dark_ink"), ("#ffffff", "#ffffff", "light_ink")]
    for text, highlight, mode in candidates:
        value = min(ratio(luma, text), ratio(luma, highlight))
        if value >= minimum:
            return {"ink": text, "accent": highlight, "mode": mode, "scrim_alpha": 0,
                    "ratio": round(value, 4), "original_ratio": round(original, 4), "minimum": minimum}

    surface = np.array(_parse_hex_rgb(surface_dark) or (0, 0, 0), dtype=np.float32)
    for opacity in (0.55, 0.65, 0.75, 0.85, 0.94, 1.0):
        bg = luminance(pixels * (1-opacity) + surface * opacity)
        highlight = accent if ratio(bg, accent) >= minimum else "#ffffff"
        value = min(ratio(bg, "#ffffff"), ratio(bg, highlight))
        if value >= minimum:
            return {"ink": "#ffffff", "accent": highlight, "mode": "scrim", "scrim": surface_dark,
                    "scrim_alpha": opacity, "ratio": round(value, 4),
                    "original_ratio": round(original, 4), "minimum": minimum}
    raise ValueError("Design token dark surface cannot provide WCAG AA contrast")


def editorial_overlay_issues(comp):
    from .editorial_graphics import box_overlaps, validate_copy

    layers = comp.get("motion_graphics", {}).get("layers", [])
    issues = []
    if "copy_glossary" in comp:
        issues.extend({"check": "copy_gate", "severity": "fail", "time_s": 0,
                       "detail": f"{row['layer']} {row['detail']}"}
                      for row in validate_copy(layers, comp["copy_glossary"]))
    for layer in layers:
        content = layer.get("content", {})
        box = content.get("editorial_box")
        if box and any(box_overlaps(box, mark) for mark in content.get("occupied_boxes", [])):
            issues.append({"check": "source_text_overlap", "severity": "fail", "time_s": layer["start_s"],
                           "detail": f"{layer['id']} intersects an occupied source region"})
        contrast = content.get("local_contrast")
        if isinstance(contrast, dict) and contrast["ratio"] < contrast["minimum"]:
            issues.append({"check": "local_frame_contrast", "severity": "fail", "time_s": layer["start_s"],
                           "detail": f"{layer['id']} is below the local WCAG AA threshold"})
    return issues


if __name__ == "__main__":
    import sys as _sys
    cfg = json.loads(Path(_sys.argv[1]).read_text(encoding="utf-8"))
    comp_d = json.loads(Path(cfg["comp_path"]).read_text(encoding="utf-8"))
    res = inspect_media_metrics_only(
        cfg["mp4_path"], comp_d, cfg["sheet_path"],
        expected_min_dialogue_s=float(cfg.get("expected_min_dialogue_s", 0.0)),
    )
    Path(cfg["out_json"]).write_text(json.dumps(res, indent=2), encoding="utf-8")
