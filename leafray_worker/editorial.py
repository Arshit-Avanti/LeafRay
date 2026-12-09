"""Editorial selection over measured shot and audio evidence."""

from dataclasses import dataclass
from math import floor
from typing import Iterable

from .footage import FootageAnalysis, Shot

FPS = 30
MAX_EXCERPTS = 12


@dataclass(frozen=True)
class Excerpt:
    asset_id: str
    position: int
    shot: Shot
    first_ms: int
    last_ms: int
    score: float
    reason: str
    duplicate: bool = False

    @property
    def frames(self) -> int:
        return max(0, (self.last_ms - self.first_ms) * FPS // 1000)


def _score(shot: Shot, motion_priority: float) -> float:
    q = shot.quality
    return (
        min(q.sharpness_laplacian / 45, 1.0) * 0.55
        + min(q.contrast_p90_p10 / 0.65, 1.0) * 0.35
        - 1.5 * q.black_frame_fraction
        - 1.25 * q.blank_frame_fraction
        - 0.6 * abs(q.luminance_p50 - 0.45)
        - 0.25 * max(q.dark_fraction, q.bright_fraction)
        + motion_priority * min(shot.motion.normalized_pixel_change / 0.12, 1.0)
    )


def _continuity(report: FootageAnalysis, frames: int, end_ms: int) -> tuple[int, int, str]:
    start_ms = report.coverage.start_us // 1000
    activity = next((region for region in report.audio.regions if region.kind == "activity"
                     and region.end_us - region.start_us >= 300_000), None)
    reason = "continuity"
    if activity is not None and 700 <= activity.start_us // 1000 - start_ms <= 8000:
        start_ms = activity.start_us // 1000 - 180
        reason = "audio_activity_boundary"
    target = min(end_ms, start_ms + round(frames * 1000 / FPS))
    silence = [
        (region.start_us // 1000 + 80) for region in report.audio.regions
        if region.kind == "silence" and region.end_us - region.start_us >= 220_000
        and max(start_ms + 1000, target - 1200) <= region.start_us // 1000 + 80 <= target - 120
    ]
    if silence:
        target = max(silence)
        reason = "audio_activity_boundary"
    return start_ms, target, reason


def continuity_excerpt(
    asset_id: str, position: int, report: FootageAnalysis, source_end_ms: int, budget: int
) -> Excerpt | None:
    visual = report.visual
    if visual is None or not visual.shots or budget <= 0:
        return None
    first, end, reason = _continuity(report, budget, source_end_ms)
    if end - first < 1000 / FPS:
        first = report.coverage.start_us // 1000
        end = min(source_end_ms, first + round(budget * 1000 / FPS))
    shot = next((shot for shot in visual.shots if shot.start_us <= first * 1000 < shot.end_us), visual.shots[0])
    choice = Excerpt(asset_id, position, shot, first, end, _score(shot, 0), reason)
    return choice if choice.frames else None


def montage_excerpts(
    asset_id: str, position: int, report: FootageAnalysis, source_end_ms: int,
    target_frames: int, motion_priority: float, *, still: bool = False,
) -> list[Excerpt]:
    visual = report.visual
    if visual is None or not visual.shots:
        return []
    if still:
        return [Excerpt(
            asset_id, position, visual.shots[0], 0, min(4000, round(target_frames * 1000 / FPS)),
            _score(visual.shots[0], 0), "still",
        )]
    duplicates = {match.shot for match in visual.similarities if match.kind == "near_duplicate"}
    usable = [
        shot for shot in visual.shots
        if shot.quality.black_frame_fraction < 0.60 and shot.quality.blank_frame_fraction < 0.65
        and shot.duration_us >= 330_000
    ]
    choices = [
        Excerpt(asset_id, position, shot, (shot.start_us + 999) // 1000,
                min(source_end_ms, shot.end_us // 1000), _score(shot, motion_priority),
                "motion_and_quality" if motion_priority > 0.2 else "visual_quality",
                shot.index in duplicates)
        for shot in (usable or visual.shots)
    ]
    return [choice for choice in choices if choice.frames]


def choose_montage(
    groups: Iterable[list[Excerpt]], budget: int, hold: int, *, maximum: int = MAX_EXCERPTS
) -> list[tuple[Excerpt, int]]:
    """Represent usable sources, then spend remaining time on distinct measured shots."""
    pools = [group for group in groups if group]
    if not pools or budget <= 0:
        return []
    best = [max(group, key=lambda c: (not c.duplicate, c.score, -c.first_ms)) for group in pools]
    # Intentional dark footage can still be produced when there is no stronger alternative.
    strong = [choice for choice in best if choice.score >= -0.45]
    if strong:
        best = strong
    allowed = {choice.asset_id for choice in best}
    primary = min(maximum, len(best), budget)
    best = sorted(best, key=lambda c: (-c.score, c.position))[:primary]
    primary_hold = max(1, min(hold, budget // len(best)))
    selected = [(choice, min(primary_hold, choice.frames)) for choice in best]
    budget -= sum(frames for _, frames in selected)
    used = {(choice.asset_id, choice.shot.index) for choice, _ in selected}
    extras = sorted(
        (choice for group in pools for choice in group if choice.asset_id in allowed
         and not choice.duplicate and choice.score >= -0.45 and choice.frames >= 12
         and (choice.asset_id, choice.shot.index) not in used),
        key=lambda c: (-c.score, c.position, c.first_ms),
    )
    for choice in extras[:max(0, maximum - len(selected))]:
        if budget < 12:
            break
        frames = min(hold, choice.frames, budget)
        selected.append((choice, frames))
        budget -= frames
    return sorted(selected, key=lambda item: (item[0].position, item[0].first_ms))


def audio_gain(report: FootageAnalysis) -> float:
    """Estimate bounded trim gain from measured source RMS and sample peak."""
    rms, peak = report.audio.rms_dbfs, report.audio.peak_dbfs
    if rms is None or peak is None or rms < -55:
        return 1.0
    db = max(-8.0, min(8.0, -22.0 - rms, -3.0 - peak))
    return round(10 ** (db / 20), 4)
