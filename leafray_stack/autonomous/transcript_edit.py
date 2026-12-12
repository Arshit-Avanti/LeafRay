"""Local editing of reviewed transcript ranges in the native timeline."""
from __future__ import annotations

import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unicodedata

from .cards import ROOT
from .creative_programmer import _resolve_node_exe
from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS


def normalize_words(words):
    result = []
    for word in words:
        text = unicodedata.normalize("NFC", word.get("word", word.get("text", ""))).strip()
        start, end = float(word["start"]), float(word["end"])
        if not text or not 0 <= start <= end or not math.isfinite(end):
            raise ValueError("Invalid transcript word")
        if result and start < result[-1]["start"]:
            raise ValueError("Unordered transcript")
        result.append({"text": text, "start": round(start, 3), "end": round(end, 3)})
    if not result or len(result) > 20000:
        raise ValueError("Empty or oversized transcript")
    return result


def find_retakes(words, scratch: Path):
    with TemporaryDirectory(dir=scratch) as temp:
        path = Path(temp) / "source.json"
        path.write_text(json.dumps({"words": normalize_words(words)}, ensure_ascii=False), encoding="utf8")
        subprocess.run([_resolve_node_exe(), str(ROOT/"find-cut-candidates.mjs"), str(path)],
                       timeout=15, check=True, capture_output=True, **SAFE_SUBPROCESS_KWARGS)
        return json.loads(path.with_name("source.cut-candidates.json").read_text(encoding="utf8"))["candidates"]


def transcript_program(asset_id, frame_count, candidates, approved_ids, width=1920, height=1080):
    """Convert reviewed proposals to a validated native 30 fps / 48 kHz timeline."""
    from leafray_worker.composition import CompositionSpec
    chosen = {item["id"]: item["cut"] for item in candidates if item["id"] in approved_ids}
    if set(chosen) != set(approved_ids):
        raise ValueError("Unknown proposal")
    cuts = sorted((round(c["start"]*30), round(c["end"]*30)) for c in chosen.values())
    cursor = source = 0
    video, audio = [], []
    for start, end in cuts + [(frame_count, frame_count)]:
        if not source <= start <= end <= frame_count:
            raise ValueError("Overlapping or out-of-bounds proposal")
        count = start-source
        if count:
            video.append(dict(clip_id=f"v{cursor}", asset_id=asset_id, start_frame=cursor,
                              source_frame=source, frame_count=count))
            audio.append(dict(clip_id=f"a{cursor}", asset_id=asset_id, start_sample=cursor*1600,
                              source_sample=source*1600, sample_count=count*1600))
            cursor += count
        source = end
    if not cursor:
        raise ValueError("Review would remove all footage")
    return CompositionSpec.model_validate({
        "output": {"width": width, "height": height, "frame_rate": {"numerator": 30, "denominator": 1}},
        "video_tracks": [{"track_id": "base", "clips": video}],
        "audio_tracks": [{"track_id": "speech", "clips": audio}],
    })


def frame_grid(beats):
    """Quantize steady detected pulses only. Keep measured timings on drift or tool failure."""
    if not 4 <= len(beats) <= 512:
        return beats
    period = (beats[-1] - beats[0]) / (len(beats) - 1)
    if not .24 <= period <= 1.5 or any(abs(b - beats[0] - i*period) > .035 for i, b in enumerate(beats)):
        return beats
    try:
        run = subprocess.run([_resolve_node_exe(), str(ROOT/"beatgrid.mjs"), "--period", str(period),
                              "--chapters", "scene:rest", "--fps", "30", "--phase", str(beats[0]),
                              "--frames-json", "--count", str(len(beats))], check=True, timeout=4,
                             capture_output=True, text=True, **SAFE_SUBPROCESS_KWARGS)
        frames = json.loads(run.stdout)
        if isinstance(frames, list) and len(frames) == len(beats) and all(type(n) is int for n in frames):
            return [n / 30 for n in frames]
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError):
        pass
    return beats
