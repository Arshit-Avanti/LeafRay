"""Local YouTube delivery draft tied to one verified final video."""

from base64 import b64encode
from hashlib import sha256
from io import BytesIO
from math import isfinite
from pathlib import Path
import re

from .decoder import run_codec
from .errors import WorkerError, WorkerFailure
from .local_files import fingerprint, locked_reader
from .media_store import _demux_input_flags

_SAMPLE_WIDTH = 96
_SAMPLE_HEIGHT = 54
_MAX_JPEG = 512 * 1024


def _frame_score(luma: bytes) -> float:
    """Prefer well exposed, sharp frames over fades or otherwise flat samples."""
    average = sum(luma) / len(luma)
    clipped = sum(value < 20 or value > 242 for value in luma) / len(luma)
    edges = sum(abs(luma[i] - luma[i - 1]) for i in range(1, len(luma)) if i % _SAMPLE_WIDTH)
    return edges / len(luma) - abs(average - 125) / 9 - clipped * 20


async def _decode_frame(source, seconds: float, *, draft: bool) -> bytes:
    output = BytesIO()
    image = "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1"
    limit = _SAMPLE_WIDTH * _SAMPLE_HEIGHT if draft else _MAX_JPEG
    await run_codec("ffmpeg", [
        "-hide_banner", "-nostdin", "-loglevel", "error", "-threads", "1", "-filter_threads", "1",
        "-ss", f"{seconds:.3f}", *_demux_input_flags("mov"),
        "-map", "0:v:0", "-an", "-sn", "-dn", "-frames:v", "1",
        "-vf", f"scale={_SAMPLE_WIDTH}:{_SAMPLE_HEIGHT},format=gray" if draft else image,
        *(["-c:v", "rawvideo", "-f", "rawvideo"] if draft else ["-c:v", "mjpeg", "-q:v", "4", "-f", "mjpeg"]),
        "-threads", "1", "pipe:1",
    ], source, output, limit=limit, timeout=12)
    return output.getvalue()


def _thumbnail_direction(luma: bytes, seconds: float) -> str:
    quietest = None
    for top, vertical in ((0, "upper"), (_SAMPLE_HEIGHT // 2, "lower")):
        for left, horizontal in ((0, "left"), (_SAMPLE_WIDTH // 2, "right")):
            pixels = [
                luma[row * _SAMPLE_WIDTH + column]
                for row in range(top + 2, top + _SAMPLE_HEIGHT // 2 - 2)
                for column in range(left + 2, left + _SAMPLE_WIDTH // 2 - 2)
            ]
            mean = sum(pixels) / len(pixels)
            variation = sum(abs(value - mean) for value in pixels) / len(pixels)
            candidate = (variation, mean, f"{vertical} {horizontal}")
            if quietest is None or candidate[0] < quietest[0]:
                quietest = candidate
    _, mean, area = quietest
    ink = "white with a dark backing" if mean < 135 else "charcoal with a light backing"
    return (
        f"Start with the final-video frame at {seconds:.2f} s. Keep the subject and the original lighting. "
        f"If the {area} area is clear of the subject, place a short headline there in bold {ink}. "
        "Let the subject remain the strongest visual element and reuse one accent color from the video. "
        "Keep the title legible at a small size and avoid adding people, products, or claims absent from the video."
    )


def _chapters(spec: dict, plan: dict, duration: float) -> list[str]:
    """Derive chapter positions from rendered cuts, never source timestamps."""
    tracks = spec.get("video_tracks") or []
    shots = plan.get("storyboard")
    if duration < 30 or not tracks or not isinstance(shots, list):
        return []
    base = next((track for track in tracks if track["track_id"] == "base"), None)
    if not base or len(base["clips"]) != len(shots):
        return []
    rate = spec["output"]["frame_rate"]
    labels = {"establish": "Overview", "detail": "Details", "hero": "Highlight", "resolve": "Closing"}
    chapters = ["00:00 Opening"]
    last = 0
    for clip, shot in zip(base["clips"], shots):
        if not isinstance(shot, dict) or not clip.get("asset_id") or shot.get("asset_id") != clip["asset_id"]:
            return []
        seconds = clip["start_frame"] * rate["denominator"] // rate["numerator"]
        name = labels.get(str(shot.get("role")))
        if (name and seconds - last >= 10 and duration - seconds >= 10
                and not any(entry.endswith(" " + name) for entry in chapters)):
            chapters.append(f"{seconds // 60:02d}:{seconds % 60:02d} {name}")
            last = seconds
    return chapters if len(chapters) >= 3 else []


def _metadata(title: str, plan: dict, duration: float, thumbnail_direction: str, spec: dict) -> dict:
    title = " ".join(title.split())[:100] or "LeafRay video"
    chapters = _chapters(spec, plan, duration)
    topic = plan.get("sub_niche")
    audience = "Check that the opening answers the question suggested by the title."
    if (plan.get("ai_reasoning_active") is True and str(plan.get("vision_provider")).startswith("openrouter")
            and isinstance(topic, str) and re.fullmatch(r"[\w ,&'-]{4,85}", topic)):
        if title.casefold() in {"landscape video", "vertical video", "leafray video", "untitled"}:
            title = topic.strip() or title
        insight = plan.get("target_audience_insight")
        if isinstance(insight, str) and insight.strip():
            audience = " ".join(insight.split())[:260]
    niche = plan.get("niche")
    if not isinstance(niche, str) or len(niche) > 60 or not re.fullmatch(r"[\w -]+", niche):
        niche = ""
    # Only use niche terms if the title already supports them. Analyst output is unverified.
    tags = list(dict.fromkeys(
        word.casefold() for word in re.findall(r"\b[^\W_][^\W_'-]{2,18}\b", title, re.UNICODE)
        if word.casefold() not in {"and", "the", "with", "for", "from", "video", "project"}
    ))[:8]
    if niche and len(tags) < 8 and set(niche.casefold().split()) <= set(tags):
        tags.append(niche.casefold())
    heading = title.rstrip(".!?")
    description = f"{heading}.\n\nEdited video · {round(duration)} seconds."
    output = spec.get("output", {})
    portrait = output.get("height", 0) > output.get("width", 0)
    positioning = "Lead with the strongest visual in the mobile preview." if portrait else (
        "Use the full width to show the subject in context."
    )
    if chapters:
        description += "\n\n" + "\n".join(chapters)
    return {
        "title": title, "description": description, "tags": tags,
        "hashtags": ["#" + item for item in tags[:3] if item.isalnum()],
        "chapters": chapters, "audience": audience, "positioning": positioning, "visibility": "private",
        "thumbnail_concept": thumbnail_direction,
    }


async def prepare_delivery(worker, project_id: str, artifact_id: str) -> dict:
    resolved = worker.media.resolve_artifact_path(project_id, artifact_id)
    artifact = resolved["artifact"]
    job = worker.scheduler.get_job(artifact["job_id"])
    result = job["result"] or {}
    if (job["status"] != "succeeded" or result.get("mode") != "final"
            or result.get("artifact_id") != artifact_id or artifact["kind"] != "timeline_final"):
        raise WorkerError(WorkerFailure.INVALID_INPUT)
    duration = float(result.get("total_duration_ms", 0)) / 1000
    if not isfinite(duration) or duration <= 0:
        raise WorkerError(WorkerFailure.INVALID_INPUT)

    timeline = worker.timelines.get_timeline(project_id, result["timeline_id"], result["timeline_revision"])
    if timeline["spec_sha256"] != result["timeline_spec_sha256"]:
        raise WorkerError(WorkerFailure.DENIED)
    samples = [round(duration * fraction, 3) for fraction in (0.10, 0.32, 0.54, 0.76)]
    with locked_reader(Path(resolved["path"])) as source:
        if fingerprint(source) != artifact["sha256"]:
            raise WorkerError(WorkerFailure.DENIED)
        candidates = []
        for timestamp in samples:
            pixels = await _decode_frame(source, timestamp, draft=True)
            if len(pixels) == _SAMPLE_WIDTH * _SAMPLE_HEIGHT:
                candidates.append((_frame_score(pixels), timestamp, pixels))
        if not candidates:
            raise WorkerError(WorkerFailure.TASK_FAILED)
        _, chosen, chosen_pixels = max(candidates, key=lambda sample: sample[0])
        jpeg = await _decode_frame(source, chosen, draft=False)
    if not jpeg.startswith(b"\xff\xd8\xff") or not jpeg.endswith(b"\xff\xd9"):
        raise WorkerError(WorkerFailure.TASK_FAILED)

    project = worker.repo.get_project(project_id)
    return {
        "artifact_id": artifact_id, "video_sha256": artifact["sha256"],
        "thumbnail_jpeg": b64encode(jpeg).decode("ascii"),
        "thumbnail_sha256": sha256(jpeg).hexdigest(), "thumbnail_time_ms": round(chosen * 1000),
        "metadata": _metadata(
            project["name"], result.get("production_plan") or {}, duration, _thumbnail_direction(chosen_pixels, chosen),
            timeline["spec"],
        ),
    }
