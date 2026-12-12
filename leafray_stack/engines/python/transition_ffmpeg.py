"""Area B: Parameterized FFmpeg transition builders (cinematic, directional, shape, luma, camera, split)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TransitionSpec:
    transition_id: str
    capability_id: str
    category: str
    ffmpeg_kind: str
    default_duration_ms: int
    min_ms: int
    max_ms: int
    description: str


TRANSITION_CATALOG: dict[str, TransitionSpec] = {
    "trans.dissolve": TransitionSpec("trans.dissolve", "cap.at.cross_dissolve_standard", "editorial", "dissolve", 350, 150, 1500, "Smooth optical cross-dissolve"),
    "trans.dip_black": TransitionSpec("trans.dip_black", "cap.at.dip_to_black_editorial", "editorial", "fadeblack", 500, 200, 1800, "Act break dip through rich black"),
    "trans.dip_white": TransitionSpec("trans.dip_white", "cap.at.dip_to_white_flash", "camera", "fadewhite", 320, 140, 1000, "Bright flash dip cut"),
    "trans.smooth_left": TransitionSpec("trans.smooth_left", "cap.at.smooth_directional_push", "camera", "smoothleft", 320, 150, 900, "Eased directional pan push left"),
    "trans.smooth_right": TransitionSpec("trans.smooth_right", "cap.at.smooth_directional_push", "camera", "smoothright", 320, 150, 900, "Eased directional pan push right"),
    "trans.smooth_up": TransitionSpec("trans.smooth_up", "cap.at.smooth_vertical_push", "camera", "smoothup", 320, 150, 900, "Smooth vertical tilt reveal"),
    "trans.wipe_left": TransitionSpec("trans.wipe_left", "cap.at.clean_editorial_wipe", "editorial", "wipeleft", 350, 180, 1200, "Clean geometric horizontal wipe"),
    "trans.wipe_diag": TransitionSpec("trans.wipe_diag", "cap.at.diagonal_shutter_wipe", "shape", "diagtl", 380, 180, 1200, "Diagonal shutter reveal"),
    "trans.iris_open": TransitionSpec("trans.iris_open", "cap.at.shape_iris_circle_reveal", "shape", "circleopen", 480, 200, 1400, "Circular iris aperture reveal"),
    "trans.radial_clock": TransitionSpec("trans.radial_clock", "cap.at.radial_clock_wipe", "shape", "radial", 450, 200, 1400, "Radial clock sweep transition"),
    "trans.squeeze_h": TransitionSpec("trans.squeeze_h", "cap.at.squeeze_curtain_split", "perspective", "squeezeh", 360, 180, 1000, "Split curtain horizontal squeeze"),
    "trans.zoom_in": TransitionSpec("trans.zoom_in", "cap.at.optical_zoom_transition", "camera", "zoomin", 340, 150, 900, "Optical push zoom-in transition"),
    "trans.pixelize": TransitionSpec("trans.pixelize", "cap.at.digital_mosaic_dissolve", "stylized", "pixelize", 320, 150, 900, "Structured digital mosaic transition"),
}


def build_xfade_filter(
    clip_a_dur_s: float,
    clip_b_dur_s: float,
    transition_id: str = "trans.dissolve",
    duration_ms: int | None = None,
    *,
    with_audio: bool = True,
) -> dict[str, Any]:
    """Compile two pre-normalized streams [v0][v1] and [a0][a1] using exact offset math."""
    spec = TRANSITION_CATALOG.get(transition_id, TRANSITION_CATALOG["trans.dissolve"])
    d_ms = spec.default_duration_ms if duration_ms is None else max(spec.min_ms, min(spec.max_ms, int(duration_ms)))
    dur_s = min(d_ms / 1000.0, min(clip_a_dur_s, clip_b_dur_s) * 0.45)
    offset_s = max(0.0, clip_a_dur_s - dur_s)
    v_filter = f"[0:v]fps=30,settb=1/30[v0n];[1:v]fps=30,settb=1/30[v1n];[v0n][v1n]xfade=transition={spec.ffmpeg_kind}:duration={dur_s:.4f}:offset={offset_s:.4f}[vout]"
    if with_audio:
        a_filter = f";[0:a][1:a]acrossfade=d={dur_s:.4f}:c1=tri:c2=tri[aout]"
    else:
        a_filter = ""
    return {
        "transition_id": spec.transition_id,
        "capability_id": spec.capability_id,
        "filter_complex": v_filter + a_filter,
        "duration_s": round(dur_s, 4),
        "offset_s": round(offset_s, 4),
        "expected_total_s": round(clip_a_dur_s + clip_b_dur_s - dur_s, 4),
    }


def build_whip_pan_filter(clip_a_dur_s: float, clip_b_dur_s: float, *, duration_s: float = 0.28, direction: str = "left") -> dict[str, Any]:
    """Directional motion blur smear combined with high-velocity slide xfade."""
    dur = max(0.16, min(0.55, duration_s))
    offset = max(0.0, clip_a_dur_s - dur)
    blur_tail_start = max(0.0, offset - 0.08)
    kind = "smoothleft" if direction == "left" else "smoothright"
    fc = (
        f"[0:v]fps=30,settb=1/30,boxblur=luma_radius=12:luma_power=2:enable='gte(t,{blur_tail_start:.3f})'[v0w];"
        f"[1:v]fps=30,settb=1/30,boxblur=luma_radius=12:luma_power=2:enable='lte(t,{dur + 0.08:.3f})'[v1w];"
        f"[v0w][v1w]xfade=transition={kind}:duration={dur:.4f}:offset={offset:.4f}[vout]"
    )
    return {
        "transition_id": "trans.whip_pan_camera",
        "capability_id": "cap.at.whip_pan_camera_blur",
        "filter_complex": fc,
        "expected_total_s": round(clip_a_dur_s + clip_b_dur_s - dur, 4),
    }
