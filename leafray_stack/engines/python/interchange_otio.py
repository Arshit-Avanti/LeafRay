"""Quality Control & NLE Interchange: OpenTimelineIO (OTIO) export/import and MediaInfo stream audit."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import opentimelineio as otio
from pymediainfo import MediaInfo


def export_recipes_to_otio(
    project_name: str,
    clips: list[dict[str, Any]],
    out_otio_path: Path,
    *,
    fps: float = 30.0,
) -> Path:
    """Convert LeafRay sequence windows into standard OpenTimelineIO (.otio) XML/JSON timeline."""
    tl = otio.schema.Timeline(name=project_name)
    vtrack = otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)
    for item in clips:
        in_frames = int(round((item.get("source_in_ms", 0) / 1000.0) * fps))
        dur_frames = max(1, int(round((item.get("duration_ms", 1000) / 1000.0) * fps)))
        rng = otio.opentime.TimeRange(
            start_time=otio.opentime.RationalTime(in_frames, fps),
            duration=otio.opentime.RationalTime(dur_frames, fps),
        )
        ref = otio.schema.ExternalReference(target_url=str(item.get("asset_id", "asset")))
        clip = otio.schema.Clip(name=str(item.get("note") or item["asset_id"]), media_reference=ref, source_range=rng)
        vtrack.append(clip)
    tl.tracks.append(vtrack)
    otio.adapters.write_to_file(tl, str(out_otio_path))
    return out_otio_path


def import_otio_cut_list(otio_path: Path) -> list[dict[str, Any]]:
    """Parse OpenTimelineIO tracks back into neutral clip millisecond spans for Codex worker."""
    tl = otio.adapters.read_from_file(str(otio_path))
    parsed: list[dict[str, Any]] = []
    for track in tl.tracks:
        for item in track:
            if isinstance(item, otio.schema.Clip):
                rng = item.trimmed_range()
                parsed.append({
                    "track": track.name,
                    "name": item.name,
                    "source_in_ms": int(round(rng.start_time.to_seconds() * 1000.0)),
                    "duration_ms": int(round(rng.duration.to_seconds() * 1000.0)),
                })
    return parsed


def inspect_mediainfo(media_path: Path) -> dict[str, Any]:
    """Secondary container/stream verification via MediaInfo."""
    mi = MediaInfo.parse(str(media_path))
    summary: dict[str, Any] = {"file": media_path.name, "tracks": []}
    for tr in mi.tracks:
        summary["tracks"].append({
            "kind": tr.track_type,
            "codec": tr.codec_id or tr.format,
            "width": tr.width,
            "height": tr.height,
            "duration_ms": tr.duration,
            "bit_rate": tr.bit_rate,
        })
    return summary
