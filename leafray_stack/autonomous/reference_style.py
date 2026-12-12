"""Derived measurements only. No copying reference frames or external transcription."""
import statistics
from collections import Counter

# MIT, Kevin Bahrabadi, open-edits 7fbd74651ea945711792b207e8a9f0a167f78132
# skills/reverse-engineer/scripts/study.py. See registry/OpenEdits-LICENSE.txt.
def shot_stats(cuts: list[float], dur: float) -> dict:
    edges = [0.0] + cuts + [dur]
    shots = [(edges[i], edges[i + 1]) for i in range(len(edges) - 1) if edges[i + 1] - edges[i] > 0.04]
    lens = [b - a for a, b in shots]
    srt = sorted(lens)
    pct = lambda p: srt[min(len(srt) - 1, int(p * (len(srt) - 1)))] if srt else 0
    longest = sorted(range(len(shots)), key=lambda i: -lens[i])[:5]
    return {
        "shots": len(shots), "cuts_per_min": round(len(cuts) / dur * 60, 1),
        "shot_len_median": round(statistics.median(lens), 2) if lens else 0,
        "shot_len_mean": round(statistics.mean(lens), 2) if lens else 0,
        "shot_len_p10": round(pct(0.1), 2), "shot_len_p90": round(pct(0.9), 2),
        "under_1s_pct": round(100 * sum(1 for x in lens if x < 1.0) / max(1, len(lens)), 1),
        "over_3s_pct": round(100 * sum(1 for x in lens if x > 3.0) / max(1, len(lens)), 1),
        "longest_shots": [{"start": round(shots[i][0], 2), "len": round(lens[i], 2)} for i in longest],
        "_shots": shots,
    }


def profile(clip):
    """Consume the existing SceneDetect, OpenCV and librosa ClipIntelligence."""
    duration = clip.duration_ms/1000
    if duration <= .04 or not clip.samples:
        raise ValueError("No usable reference evidence")
    rhythm = shot_stats(sorted({x/1000 for x in clip.cuts_ms if 0 < x < clip.duration_ms}), duration)
    shots = rhythm.pop("_shots")
    lengths = [round(b-a, 3) for a,b in shots]
    audio = clip.audio_telemetry
    levels = [item["rms_dbfs"] for item in audio.levels]
    zones = Counter(s["possible_type_zone"] for s in clip.samples if s.get("possible_type_zone"))
    acts = []
    for i, (a,b) in enumerate(shots):
        samples = [x for x in clip.samples if a <= x["ms"]/1000 < b]
        acts.append({"start": round(a,3), "role": "opening" if not i else "resolution" if i == len(shots)-1
                     else "action peak" if a <= clip.peak_action_ms/1000 < b else "development",
                     "motion": max((x["motion"] for x in samples),default=None)})
    return dict(version=1, rhythm=rhythm, lengths=lengths, pacing_std=round(statistics.pstdev(lengths),3),
                motion=clip.camera_motion_class, direction=clip.flow_direction, palette=clip.dominant_hex,
                warmth=clip.color_warmth_rb_diff, exposure=clip.exposure_luma, contrast=clip.contrast_std,
                type_zone_votes=dict(zones), clear_zone=clip.cleanest_overlay_zone,
                dynamics=dict(lufs=audio.integrated_lufs, peak=audio.peak_dbfs,
                              rms_range=max(levels)-min(levels) if levels else None,
                              onsets=audio.onset_times_ms), inferred_structure=acts,
                narrative=clip.narrative_beats)
