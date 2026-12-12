"""Area A: Reusable professional editing recipes returning deterministic timing/filter contracts."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class AudioWindow:
    asset_id: str
    timeline_start_ms: int
    source_in_ms: int
    duration_ms: int
    fade_in_ms: int = 15
    fade_out_ms: int = 20
    gain: float = 1.0


@dataclass(frozen=True)
class VideoWindow:
    asset_id: str
    layer: int
    timeline_start_ms: int
    source_in_ms: int
    duration_ms: int
    zoom_scale: float = 1.0
    speed: float = 1.0
    freeze_hold_ms: int = 0
    note: str = ""


@dataclass(frozen=True)
class EditRecipeResult:
    recipe_id: str
    capability_id: str
    video_windows: list[VideoWindow]
    audio_windows: list[AudioWindow]
    cut_points_ms: list[int]
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def recipe_j_cut(
    outgoing_asset: str,
    incoming_asset: str,
    *,
    cut_ms: int,
    outgoing_in_ms: int,
    incoming_in_ms: int,
    incoming_dur_ms: int,
    lead_ms: int = 450,
) -> EditRecipeResult:
    """Bring incoming dialogue/ambience in before the visual cut (J-cut)."""
    lead = max(80, min(1500, int(lead_ms)))
    actual_lead = min(lead, max(0, cut_ms - 80))
    audio_in = max(0, incoming_in_ms - actual_lead)
    v = [
        VideoWindow(outgoing_asset, 0, 0, outgoing_in_ms, cut_ms),
        VideoWindow(incoming_asset, 0, cut_ms, incoming_in_ms, incoming_dur_ms),
    ]
    a = [
        AudioWindow(outgoing_asset, 0, outgoing_in_ms, max(80, cut_ms - actual_lead), fade_out_ms=60),
        AudioWindow(incoming_asset, cut_ms - actual_lead, audio_in, incoming_dur_ms + actual_lead, fade_in_ms=60),
    ]
    return EditRecipeResult("j_cut", "cap.pcae.j_cut_audio_lead", v, a, [cut_ms], {"audio_lead_ms": actual_lead})


def recipe_l_cut(
    outgoing_asset: str,
    incoming_asset: str,
    *,
    cut_ms: int,
    outgoing_in_ms: int,
    incoming_in_ms: int,
    incoming_dur_ms: int,
    trail_ms: int = 750,
    broll_gain: float = 0.28,
) -> EditRecipeResult:
    """Carry outgoing voice cleanly across the incoming B-roll visual (L-cut)."""
    trail = max(120, min(2500, int(trail_ms)))
    v = [
        VideoWindow(outgoing_asset, 0, 0, outgoing_in_ms, cut_ms),
        VideoWindow(incoming_asset, 0, cut_ms, incoming_in_ms, incoming_dur_ms),
    ]
    a = [
        AudioWindow(outgoing_asset, 0, outgoing_in_ms, cut_ms + trail, fade_out_ms=180, gain=1.0),
        AudioWindow(incoming_asset, cut_ms, incoming_in_ms, incoming_dur_ms, fade_in_ms=160, gain=broll_gain),
    ]
    return EditRecipeResult("l_cut", "cap.pcae.l_cut_audio_trail", v, a, [cut_ms], {"audio_trail_ms": trail})


def recipe_cut_on_action(motion_curve_ms_score: list[tuple[int, float]], *, target_ms: int, window_ms: int = 450) -> int:
    """Snap an edit splice to the peak kinetic frame inside target_ms +- window_ms."""
    candidates = [
        (ts, sc) for ts, sc in motion_curve_ms_score if abs(ts - target_ms) <= window_ms
    ]
    if not candidates:
        return target_ms
    best_ts, _ = max(candidates, key=lambda x: x[1])
    return int(best_ts)


def recipe_match_cut_geometry(
    clip_a_bbox: tuple[float, float, float, float],
    candidates_b: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Pick the shot whose normalized subject centroid/scale matches clip A geometry closest."""
    if not candidates_b:
        return None
    ax, ay, aw, ah = clip_a_bbox
    acx, acy = ax + aw * 0.5, ay + ah * 0.5
    a_area = aw * ah

    def dist(cand: dict[str, Any]) -> float:
        bx, by, bw, bh = cand.get("bbox", (0.25, 0.25, 0.5, 0.5))
        bcx, bcy = bx + bw * 0.5, by + bh * 0.5
        return ((acx - bcx) ** 2 + (acy - bcy) ** 2) ** 0.5 + abs(a_area - bw * bh)

    return min(candidates_b, key=dist)


def recipe_match_cut_motion(dx_dy_a: tuple[float, float], candidates_b: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Select next clip matching camera pan/motion vector direction (cosine similarity)."""
    if not candidates_b:
        return None
    ax, ay = dx_dy_a
    amag = (ax * ax + ay * ay) ** 0.5 + 1e-6

    def score(cand: dict[str, Any]) -> float:
        bx, by = cand.get("flow_vec", (0.0, 0.0))
        bmag = (bx * bx + by * by) ** 0.5 + 1e-6
        return (ax * bx + ay * by) / (amag * bmag)

    return max(candidates_b, key=score)


def recipe_beat_locked_montage(
    assets: list[str],
    beat_times_ms: list[int],
    *,
    min_clip_ms: int = 450,
    max_clip_ms: int = 2400,
    target_duration_ms: int = 8000,
) -> EditRecipeResult:
    """Snap sequential clip cuts directly onto measured audio beat transients."""
    beats = sorted({int(b) for b in beat_times_ms if 0 < int(b) <= target_duration_ms})
    cuts: list[int] = []
    last = 0
    for b in beats:
        if b - last >= min_clip_ms:
            cuts.append(b)
            last = b
    if not cuts or target_duration_ms - cuts[-1] >= min_clip_ms:
        cuts.append(target_duration_ms)

    windows: list[VideoWindow] = []
    prev = 0
    for i, c in enumerate(cuts):
        dur = min(max_clip_ms, c - prev)
        if dur >= 250:
            windows.append(VideoWindow(assets[i % len(assets)], 0, prev, 0, dur, note=f"beat_slot_{i}"))
        prev = prev + dur
    return EditRecipeResult(
        "beat_locked_montage", "cap.pcae.beat_locked_cut_quantizer", windows, [], cuts, {"beat_count": len(windows)}
    )


def recipe_broll_ducked_insert(
    aroll_asset: str,
    broll_asset: str,
    *,
    insert_at_ms: int,
    duration_ms: int,
    broll_source_in_ms: int = 0,
) -> EditRecipeResult:
    """Layer B-roll cutaway atop primary speaker without disturbing A-roll dialogue timing."""
    dur = max(400, min(8000, int(duration_ms)))
    v = [VideoWindow(broll_asset, 1, insert_at_ms, broll_source_in_ms, dur, note="broll_cutaway")]
    return EditRecipeResult("broll_insert", "cap.pcae.motivated_broll_overlay", v, [], [insert_at_ms, insert_at_ms + dur], {})


def recipe_speed_ramp_filter(
    *,
    in_s: float,
    out_s: float,
    hero_start_s: float,
    hero_end_s: float,
    approach_speed: float = 2.0,
    hero_speed: float = 0.5,
    exit_speed: float = 1.8,
) -> dict[str, Any]:
    """Generate piecewise FFmpeg trim+setpts speed ramp filter chain (fast approach -> hero slow -> fast exit)."""
    segments = []
    if hero_start_s > in_s + 0.05:
        segments.append((in_s, hero_start_s, max(0.25, min(4.0, approach_speed))))
    segments.append((hero_start_s, hero_end_s, max(0.25, min(4.0, hero_speed))))
    if out_s > hero_end_s + 0.05:
        segments.append((hero_end_s, out_s, max(0.25, min(4.0, exit_speed))))

    parts = []
    labels = []
    expected_dur = 0.0
    for idx, (s0, s1, spd) in enumerate(segments):
        lbl = f"sr{idx}"
        parts.append(f"[0:v]trim=start={s0:.3f}:end={s1:.3f},setpts=(PTS-STARTPTS)/{spd:.4f}[{lbl}]")
        labels.append(f"[{lbl}]")
        expected_dur += (s1 - s0) / spd
    parts.append(f"{''.join(labels)}concat=n={len(labels)}:v=1:a=0,fps=30[vspeed]")
    return {
        "capability_id": "cap.pcae.eased_speed_ramp_curve",
        "filter_complex": ";".join(parts),
        "expected_duration_s": round(expected_dur, 4),
        "segments": segments,
    }


def recipe_freeze_frame_filter(
    *,
    hold_at_s: float,
    hold_duration_s: float = 1.2,
    total_clip_s: float = 4.0,
) -> dict[str, Any]:
    """Hold a single crisp hero frame deterministically using FFmpeg tpad / split+loop+concat."""
    dur_h = max(0.3, min(4.0, hold_duration_s))
    part_a = f"[0:v]trim=start=0:end={hold_at_s:.3f},setpts=PTS-STARTPTS[vpre]"
    part_h = (
        f"[0:v]trim=start={hold_at_s:.3f}:end={hold_at_s + 0.04:.3f},"
        f"loop=loop=-1:size=1:start=0,trim=duration={dur_h:.3f},setpts=PTS-STARTPTS[vhold]"
    )
    if total_clip_s > hold_at_s + 0.08:
        part_b = f"[0:v]trim=start={hold_at_s:.3f}:end={total_clip_s:.3f},setpts=PTS-STARTPTS[vpost]"
        fc = f"{part_a};{part_h};{part_b};[vpre][vhold][vpost]concat=n=3:v=1:a=0,fps=30[vfreeze]"
    else:
        fc = f"{part_a};{part_h};[vpre][vhold]concat=n=2:v=1:a=0,fps=30[vfreeze]"
    return {
        "capability_id": "cap.pcae.freeze_frame_hold",
        "filter_complex": fc,
        "expected_duration_s": round(total_clip_s + dur_h, 4),
    }


def recipe_jump_cut_punch_in(width: int, height: int, *, punch_scale: float = 1.15) -> str:
    """Return bounded 15% center punch-in crop+scale FFmpeg filter to mask talking-head jump cuts."""
    s = max(1.06, min(1.30, punch_scale))
    cw = int(round(width / s)) // 2 * 2
    ch = int(round(height / s)) // 2 * 2
    cx = (width - cw) // 2
    cy = (height - ch) // 2
    return f"crop={cw}:{ch}:{cx}:{cy},scale={width}:{height}:flags=lanczos,setsar=1"


def recipe_deduplicate_takes(takes: list[dict[str, Any]], *, similarity_threshold: float = 0.90) -> list[dict[str, Any]]:
    """Collapse near-duplicate retakes using precomputed normalized perceptual signature & quality score."""
    kept: list[dict[str, Any]] = []
    for cand in sorted(takes, key=lambda t: t.get("quality_score", 0.0), reverse=True):
        sig = cand.get("signature", [])
        dup = False
        for k in kept:
            ks = k.get("signature", [])
            if sig and ks and len(sig) == len(ks):
                sim = 1.0 - sum(abs(a - b) for a, b in zip(sig, ks)) / max(1, len(sig))
                if sim >= similarity_threshold:
                    dup = True
                    break
        if not dup:
            kept.append(cand)
    return sorted(kept, key=lambda t: t.get("timeline_order", 0))
