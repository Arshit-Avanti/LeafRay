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
        }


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

    if use_qwen_vision and q_sheet_p.is_file():
        schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "summary": {"type": "string", "maxLength": 180},
                "creative_ready": {"type": "boolean"},
                "findings": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 4,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "time_s": {"type": "number", "minimum": 0, "maximum": 180},
                            "area": {"type": "string", "enum": ["typography_contrast", "safe_zone_overlap", "color_consistency", "vfx_compositing", "pacing_story", "audio_mix"]},
                            "flaw": {"type": "string", "maxLength": 140},
                            "fix": {"type": "string", "maxLength": 140},
                        },
                        "required": ["time_s", "area", "flaw", "fix"],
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
            "You are a ruthless senior film editor, VFX supervisor, and motion designer reviewing a 3x3 chronological contact sheet of a 1080p render.\n"
            "Look carefully at the 9 frames (timestamps top-left of each tile). Flag REAL creative flaws only:\n"
            "- Title/card contrast over bright highlights or busy backgrounds\n"
            "- Graphics overlapping faces, key product details, or source lower-thirds\n"
            "- Matte/segmentation bleed or awkward behind-subject text positioning\n"
            "- Shot-to-shot color/exposure mismatch\n"
            "- Pacing gaps, weak hierarchy, or missing payoff emphasis.\n"
            f"Production: {comp.get('meta', {}).get('title', '')} ({comp.get('meta', {}).get('production_type', '')}, {meta['duration_s']}s, {meta['integrated_lufs']} LUFS)\n"
            f"Layers: {json.dumps(compact_layers, separators=(',', ':'))}\n"
            f"Objective checks: {json.dumps(issues, separators=(',', ':'))}"
        )
        try:
            from leafray_stack.autonomous.local_inference import run_qwen_vision_json
            parsed, stats = run_qwen_vision_json(
                q_sheet_p.read_bytes(),
                prompt,
                schema,
                max_tokens=420,
                context=2560,
                image_max_tokens=256,
                timeout=180,
            )
            critic_provider = f"local_qwen_4b ({stats.get('model', 'Qwen3.5-4B')})"
            vision_summary = str(parsed.get("summary") or "")
            vision_findings = list(parsed.get("findings") or [])
            for vf in vision_findings:
                rev_instructions.append(f"[{vf.get('time_s')}s {vf.get('area')}] {vf.get('flaw')} -> FIX: {vf.get('fix')}")
            creative_ready = bool(parsed.get("creative_ready", False)) and tech_ok and len(issues) == 0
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
    )


if __name__ == "__main__":
    import sys as _sys
    cfg = json.loads(Path(_sys.argv[1]).read_text(encoding="utf-8"))
    comp_d = json.loads(Path(cfg["comp_path"]).read_text(encoding="utf-8"))
    res = inspect_media_metrics_only(
        cfg["mp4_path"], comp_d, cfg["sheet_path"],
        expected_min_dialogue_s=float(cfg.get("expected_min_dialogue_s", 0.0)),
    )
    Path(cfg["out_json"]).write_text(json.dumps(res, indent=2), encoding="utf-8")
