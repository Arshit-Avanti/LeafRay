"""Versioned, strongly typed, extensible LeafRay timeline specification and repository."""

import hashlib
import json
import re
import secrets
from math import ceil, floor
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .color_look import ColorLook
from .db import Database, utc_now_iso
from .effects import Exposure
from .errors import WorkerError, WorkerFailure, audit_event
from .composition import CompositionSpec, SAMPLE_RATE

TIMELINE_SCHEMA_VERSION = "1.0"
ASPECT_PRESETS: dict[str, dict[str, tuple[int, int]]] = {
    "16:9": {"final": (1920, 1080), "preview": (960, 540)},
    "9:16": {"final": (1080, 1920), "preview": (540, 960)},
    "1:1": {"final": (1080, 1080), "preview": (540, 540)},
}

TRANSITION_KINDS = (
    "hard_cut",
    "fade",
    "fadeblack",
    "fadewhite",
    "wipeleft",
    "wiperight",
    "slideleft",
    "slideright",
    "smoothleft",
    "smoothright",
)


class StrictTimelineModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CropSpec(StrictTimelineModel):
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(ge=16, le=7680)
    height: int = Field(ge=16, le=4320)


class ClipTransform(StrictTimelineModel):
    crop: CropSpec | None = None
    scale_mode: Literal["fit", "fill", "stretch"] = "fit"
    x: int = Field(default=0, ge=-7680, le=7680)
    y: int = Field(default=0, ge=-4320, le=4320)
    width: int | None = Field(default=None, ge=16, le=3840)
    height: int | None = Field(default=None, ge=16, le=2160)
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)


class TransitionSpec(StrictTimelineModel):
    kind: Literal[
        "hard_cut",
        "fade",
        "fadeblack",
        "fadewhite",
        "wipeleft",
        "wiperight",
        "slideleft",
        "slideright",
        "smoothleft",
        "smoothright",
    ] = "hard_cut"
    duration_ms: int = Field(default=0, ge=0, le=5000)

    @model_validator(mode="after")
    def _check_transition(self) -> "TransitionSpec":
        if self.kind == "hard_cut" and self.duration_ms != 0:
            raise ValueError("hard_cut must have duration_ms=0")
        if self.kind != "hard_cut" and self.duration_ms <= 0:
            raise ValueError("crossfade transitions require duration_ms > 0")
        return self


class OutputProfile(StrictTimelineModel):
    aspect_ratio: Literal["16:9", "9:16", "1:1", "custom"] = "16:9"
    width: int = Field(default=1920, ge=64, le=3840)
    height: int = Field(default=1080, ge=64, le=2160)
    fps: int = Field(default=30, ge=12, le=60)
    video_bitrate: str = Field(default="5M", pattern=r"^[1-9][0-9]{0,3}[kKmM]$")
    audio_bitrate: str = Field(default="128k", pattern=r"^[1-9][0-9]{1,3}[kK]$")
    prefer_qsv: bool = True
    audio_finish: bool = False
    color_look: ColorLook | None = None

    @model_validator(mode="after")
    def _check_even_dimensions(self) -> "OutputProfile":
        if self.aspect_ratio in ASPECT_PRESETS:
            w, h = ASPECT_PRESETS[self.aspect_ratio]["final"]
            if (self.width, self.height) == (1920, 1080) and self.aspect_ratio != "16:9":
                self.width, self.height = w, h
        if self.width % 2 != 0 or self.height % 2 != 0:
            raise ValueError("Output width and height must be even integers")
        return self


class BaseClip(StrictTimelineModel):
    clip_id: str = Field(min_length=4, max_length=48, pattern=r"^clip-[a-zA-Z0-9_-]+$")
    asset_id: str = Field(pattern=r"^asset-[0-9a-f]{32}$")
    start_ms: int = Field(ge=0)
    in_ms: int = Field(default=0, ge=0)
    out_ms: int = Field(gt=0)
    volume: float = Field(default=1.0, ge=0.0, le=4.0)
    muted: bool = False
    fade_in_ms: int = Field(default=0, ge=0, le=10000)
    fade_out_ms: int = Field(default=0, ge=0, le=10000)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def duration_ms(self) -> int:
        return self.out_ms - self.in_ms

    @model_validator(mode="after")
    def _check_bounds(self) -> "BaseClip":
        if self.out_ms <= self.in_ms:
            raise ValueError("out_ms must exceed in_ms")
        if self.fade_in_ms + self.fade_out_ms > self.duration_ms:
            raise ValueError("audio fades exceed clip duration")
        return self


class VideoClip(BaseClip):
    transform: ClipTransform = Field(default_factory=ClipTransform)
    transition_in: TransitionSpec = Field(default_factory=TransitionSpec)
    exposure_correction: Exposure = "none"
    # Extension slots for Stage 02+ effects, keyframes, and motion graphics.
    effects: list[dict[str, Any]] = Field(default_factory=list, max_length=32)
    keyframes: list[dict[str, Any]] = Field(default_factory=list, max_length=64)


class AudioClip(BaseClip):
    effects: list[dict[str, Any]] = Field(default_factory=list, max_length=16)


class VideoTrack(StrictTimelineModel):
    track_id: str = Field(min_length=2, max_length=40, pattern=r"^[a-zA-Z0-9_-]+$")
    layer: int = Field(default=0, ge=0, le=16)
    clips: list[VideoClip] = Field(default_factory=list)
    # Extension slot for Stage 02+ animated captions.
    captions: list[dict[str, Any]] = Field(default_factory=list)


class AudioTrack(StrictTimelineModel):
    track_id: str = Field(min_length=2, max_length=40, pattern=r"^[a-zA-Z0-9_-]+$")
    clips: list[AudioClip] = Field(default_factory=list)


class TimelineSpec(StrictTimelineModel):
    schema_version: Literal["1.0"] = TIMELINE_SCHEMA_VERSION
    output: OutputProfile = Field(default_factory=OutputProfile)
    video_tracks: list[VideoTrack] = Field(default_factory=lambda: [VideoTrack(track_id="v1", layer=0)])
    audio_tracks: list[AudioTrack] = Field(default_factory=lambda: [AudioTrack(track_id="a1")])
    metadata: dict[str, Any] = Field(default_factory=dict)
    intro_accent: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{6}$")

    @model_validator(mode="after")
    def _check_tracks(self) -> "TimelineSpec":
        if not self.video_tracks:
            raise ValueError("At least one video track is required")
        seen_ids: set[str] = set()
        for track in self.video_tracks:
            ordered = sorted(track.clips, key=lambda c: (c.start_ms, c.clip_id))
            for idx, clip in enumerate(ordered):
                if clip.clip_id in seen_ids:
                    raise ValueError(f"Duplicate clip_id {clip.clip_id}")
                seen_ids.add(clip.clip_id)
                if idx > 0 and track.layer == 0:
                    prev = ordered[idx - 1]
                    prev_end = prev.start_ms + prev.duration_ms
                    if clip.transition_in.kind == "hard_cut" and clip.start_ms < prev_end:
                        raise ValueError("Base track hard-cut clips cannot overlap")
                    if clip.transition_in.kind != "hard_cut":
                        expected_start = prev_end - clip.transition_in.duration_ms
                        if expected_start < prev.start_ms or clip.start_ms != expected_start:
                            raise ValueError("Crossfade clip start_ms must equal prev_end - transition duration")
                        if clip.transition_in.duration_ms >= clip.duration_ms:
                            raise ValueError("Transition duration must be shorter than clip duration")
        for track in self.audio_tracks:
            for clip in track.clips:
                if clip.clip_id in seen_ids:
                    raise ValueError(f"Duplicate clip_id {clip.clip_id}")
                seen_ids.add(clip.clip_id)
        return self

    def total_duration_ms(self) -> int:
        ends = [0]
        for vt in self.video_tracks:
            for c in vt.clips:
                ends.append(c.start_ms + c.duration_ms)
        for at in self.audio_tracks:
            for c in at.clips:
                ends.append(c.start_ms + c.duration_ms)
        return max(ends)


def parse_timeline(data: dict) -> TimelineSpec | CompositionSpec:
    model = CompositionSpec if data.get("schema_version") == "2.0" else TimelineSpec
    try:
        return model.model_validate(data)
    except ValidationError:
        raise WorkerError(WorkerFailure.INVALID_INPUT) from None


def _legacy_spec(data: dict) -> TimelineSpec:
    spec = parse_timeline(data)
    if not isinstance(spec, TimelineSpec):
        raise WorkerError(WorkerFailure.INVALID_INPUT)
    return spec


def _spec_digest(spec: TimelineSpec | CompositionSpec) -> tuple[str, str]:
    data = spec.model_dump(mode="json")
    if isinstance(spec, TimelineSpec):
        if spec.intro_accent is None:
            del data["intro_accent"]
        if not spec.output.audio_finish:
            del data["output"]["audio_finish"]
        if spec.output.color_look is None:
            del data["output"]["color_look"]
        for track in data["video_tracks"]:
            for clip in track["clips"]:
                if clip["exposure_correction"] == "none":
                    del clip["exposure_correction"]
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return raw, hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _stream_duration(asset, kind: str) -> float:
    streams = asset.get("streams") if isinstance(asset, dict) else None
    if streams is None:
        streams = json.loads(asset["streams_json"])
    stream = next((s for s in streams if s.get("codec_type") == kind), {})
    try:
        duration = float(stream.get("duration", 0))
    except (TypeError, ValueError):
        duration = 0
    return duration if duration > 0 else asset["duration_seconds"]


class TimelineRepository:
    """Authoritative SQLite timeline repository with optimistic revision checks."""

    def __init__(self, db: Database):
        self.db = db

    def create_timeline(
        self,
        *,
        project_id: str,
        name: str,
        output_profile: OutputProfile | None = None,
        composition: CompositionSpec | None = None,
        actor: str = "operator",
        sequence: TimelineSpec | None = None,
        timeline_id: str | None = None,
    ) -> dict[str, Any]:
        if not name or len(name) > 120:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        if sum(value is not None for value in (composition, sequence, output_profile)) > 1:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        spec = composition or sequence or TimelineSpec(output=output_profile or OutputProfile())
        spec_json, spec_sha = _spec_digest(spec)
        timeline_id = timeline_id or f"tl-{secrets.token_hex(8)}"
        now = utc_now_iso()
        with self.db.write_transaction() as conn:
            project = conn.execute("SELECT status FROM projects WHERE project_id=?", (project_id,)).fetchone()
            if project is None:
                raise WorkerError(WorkerFailure.NOT_FOUND)
            if project["status"] == "read_only_fixture":
                raise WorkerError(WorkerFailure.DENIED)
            existing = conn.execute("SELECT 1 FROM timelines WHERE timeline_id=?", (timeline_id,)).fetchone()
            if existing is not None:
                pinned = self.get_in_conn(conn, project_id, timeline_id, 1)
                if pinned["spec_sha256"] != spec_sha:
                    raise WorkerError(WorkerFailure.REVISION_CONFLICT)
                return pinned
            self._validate_assets_in_conn(conn, project_id, spec)
            conn.execute(
                """
                INSERT INTO timelines (timeline_id, project_id, name, revision, spec_json, spec_sha256, created_at, updated_at)
                VALUES (?, ?, ?, 1, ?, ?, ?, ?)
                """,
                (timeline_id, project_id, name, spec_json, spec_sha, now, now),
            )
            conn.execute(
                """
                INSERT INTO timeline_revisions (timeline_id, revision, spec_json, spec_sha256, summary, actor, created_at)
                VALUES (?, 1, ?, ?, 'Timeline created', ?, ?)
                """,
                (timeline_id, spec_json, spec_sha, actor, now),
            )
        audit_event("timeline_created")
        return self.get_timeline(project_id, timeline_id, 1)

    def get_timeline(self, project_id: str, timeline_id: str, revision: int | None = None) -> dict[str, Any]:
        with self.db.read_connection() as conn:
            return self.get_in_conn(conn, project_id, timeline_id, revision)

    @staticmethod
    def get_in_conn(conn, project_id: str, timeline_id: str, revision: int | None = None) -> dict[str, Any]:
        row = conn.execute(
            "SELECT t.timeline_id,t.project_id,t.name,t.created_at,r.created_at AS updated_at,"
            "r.revision,r.spec_json,r.spec_sha256 FROM timelines t JOIN timeline_revisions r "
            "ON r.timeline_id=t.timeline_id AND r.revision=COALESCE(?,t.revision) "
            "WHERE t.timeline_id=? AND t.project_id=?",
            (revision, timeline_id, project_id),
        ).fetchone()
        if row is None:
            raise WorkerError(WorkerFailure.NOT_FOUND)
        if hashlib.sha256(row["spec_json"].encode("utf-8")).hexdigest() != row["spec_sha256"]:
            raise WorkerError(WorkerFailure.DENIED)
        spec = parse_timeline(json.loads(row["spec_json"]))
        return {
            "timeline_id": row["timeline_id"],
            "project_id": row["project_id"],
            "name": row["name"],
            "revision": int(row["revision"]),
            "spec_sha256": row["spec_sha256"],
            "total_duration_ms": spec.total_duration_ms(),
            "spec": spec.model_dump(mode="json"),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_timelines(self, project_id: str) -> list[dict[str, Any]]:
        with self.db.read_connection() as conn:
            rows = conn.execute(
                "SELECT timeline_id FROM timelines WHERE project_id=? ORDER BY created_at DESC",
                (project_id,),
            ).fetchall()
        return [self.get_timeline(project_id, r["timeline_id"]) for r in rows]

    def list_revisions(self, project_id: str, timeline_id: str) -> list[dict[str, Any]]:
        with self.db.read_connection() as conn:
            owner = conn.execute(
                "SELECT 1 FROM timelines WHERE timeline_id=? AND project_id=?",
                (timeline_id, project_id),
            ).fetchone()
            if owner is None:
                raise WorkerError(WorkerFailure.NOT_FOUND)
            rows = conn.execute(
                """
                SELECT revision, spec_sha256, summary, actor, created_at
                FROM timeline_revisions
                WHERE timeline_id=?
                ORDER BY revision DESC
                """,
                (timeline_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def _validate_assets_in_conn(conn, project_id: str, spec: TimelineSpec | CompositionSpec) -> None:
        asset_rows = {
            r["asset_id"]: r
            for r in conn.execute(
            "SELECT asset_id, asset_kind, has_video, has_audio, duration_seconds, streams_json "
            "FROM media_assets WHERE project_id=?",
                (project_id,),
            ).fetchall()
        }
        if isinstance(spec, CompositionSpec):
            for clip in spec.all_visual_clips():
                if clip.graphic is not None or clip.sub_composition_id is not None:
                    continue
                asset = asset_rows.get(clip.asset_id)
                if asset is None or not asset["has_video"]:
                    raise WorkerError(WorkerFailure.INVALID_INPUT)
                if asset["asset_kind"] != "image":
                    source_frames_needed = ceil(clip.frame_count * float(clip.speed))
                    source_end = clip.source_frame + source_frames_needed
                    if source_end > floor(_stream_duration(asset, "video") * spec.output.frame_rate.value + 0.5):
                        raise WorkerError(WorkerFailure.INVALID_INPUT)
            for track in spec.audio_tracks:
                for clip in track.clips:
                    asset = asset_rows.get(clip.asset_id)
                    audio_needed = ceil(clip.sample_count * float(clip.tempo))
                    if (asset is None or not asset["has_audio"]
                            or clip.source_sample + audio_needed > round(_stream_duration(asset, "audio") * SAMPLE_RATE)):
                        raise WorkerError(WorkerFailure.INVALID_INPUT)
            return
        for vt in spec.video_tracks:
            for vc in vt.clips:
                asset = asset_rows.get(vc.asset_id)
                if asset is None or not asset["has_video"]:
                    raise WorkerError(WorkerFailure.INVALID_INPUT)
                if asset["asset_kind"] != "image" and asset["duration_seconds"] > 0:
                    if vc.out_ms > int(round(asset["duration_seconds"] * 1000)) + 100:
                        raise WorkerError(WorkerFailure.INVALID_INPUT)
        for at in spec.audio_tracks:
            for ac in at.clips:
                asset = asset_rows.get(ac.asset_id)
                if asset is None or not asset["has_audio"]:
                    raise WorkerError(WorkerFailure.INVALID_INPUT)
                if asset["duration_seconds"] > 0 and ac.out_ms > int(round(asset["duration_seconds"] * 1000)) + 100:
                    raise WorkerError(WorkerFailure.INVALID_INPUT)

    def update_spec(
        self,
        *,
        project_id: str,
        timeline_id: str,
        expected_revision: int,
        spec: TimelineSpec | CompositionSpec,
        summary: str,
        actor: str = "operator",
    ) -> dict[str, Any]:
        if expected_revision < 1 or not summary or len(summary) > 240:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        with self.db.write_transaction() as conn:
            result = self.update_in_conn(conn, project_id, timeline_id, expected_revision, spec, summary, actor)
        audit_event("timeline_updated")
        return result

    def update_in_conn(self, conn, project_id, timeline_id, expected_revision, spec, summary, actor):
        row = conn.execute(
            "SELECT t.revision,p.status FROM timelines t JOIN projects p USING(project_id) "
            "WHERE t.timeline_id=? AND t.project_id=?", (timeline_id, project_id),
        ).fetchone()
        if row is None:
            raise WorkerError(WorkerFailure.NOT_FOUND)
        if row["status"] == "read_only_fixture":
            raise WorkerError(WorkerFailure.DENIED)
        if row["revision"] != expected_revision:
            raise WorkerError(WorkerFailure.REVISION_CONFLICT)
        self._validate_assets_in_conn(conn, project_id, spec)
        spec_json, spec_sha = _spec_digest(spec)
        now = utc_now_iso()
        revision = expected_revision + 1
        conn.execute(
            "UPDATE timelines SET revision=?, spec_json=?, spec_sha256=?, updated_at=? WHERE timeline_id=?",
            (revision, spec_json, spec_sha, now, timeline_id),
        )
        conn.execute(
            "INSERT INTO timeline_revisions (timeline_id,revision,spec_json,spec_sha256,summary,actor,created_at) "
            "VALUES (?,?,?,?,?,?,?)", (timeline_id, revision, spec_json, spec_sha, summary, actor, now),
        )
        return self.get_in_conn(conn, project_id, timeline_id, revision)

    def add_clip(
        self,
        *,
        project_id: str,
        timeline_id: str,
        expected_revision: int,
        asset_id: str,
        track_index: int = 0,
        start_ms: int | None = None,
        in_ms: int = 0,
        out_ms: int | None = None,
        transform: ClipTransform | None = None,
        transition_in: TransitionSpec | None = None,
        volume: float = 1.0,
        muted: bool = False,
        fade_in_ms: int = 0,
        fade_out_ms: int = 0,
        is_audio_track: bool = False,
        actor: str = "operator",
    ) -> dict[str, Any]:
        tl = self.get_timeline(project_id, timeline_id)
        if tl["revision"] != expected_revision:
            raise WorkerError(WorkerFailure.REVISION_CONFLICT)
        with self.db.read_connection() as conn:
            asset = conn.execute(
                "SELECT asset_kind, duration_seconds FROM media_assets WHERE asset_id=? AND project_id=?",
                (asset_id, project_id),
            ).fetchone()
            if asset is None:
                raise WorkerError(WorkerFailure.NOT_FOUND)
        default_dur_ms = 3000 if asset["asset_kind"] == "image" else max(1, int(round(asset["duration_seconds"] * 1000)))
        resolved_out = out_ms if out_ms is not None else default_dur_ms
        spec = _legacy_spec(tl["spec"])
        clip_id = f"clip-{secrets.token_hex(6)}"

        if is_audio_track:
            while len(spec.audio_tracks) <= track_index:
                spec.audio_tracks.append(AudioTrack(track_id=f"a{len(spec.audio_tracks) + 1}"))
            track = spec.audio_tracks[track_index]
            resolved_start = start_ms if start_ms is not None else max((c.start_ms + c.duration_ms for c in track.clips), default=0)
            track.clips.append(
                AudioClip(
                    clip_id=clip_id, asset_id=asset_id, start_ms=resolved_start,
                    in_ms=in_ms, out_ms=resolved_out, volume=volume, muted=muted,
                    fade_in_ms=fade_in_ms, fade_out_ms=fade_out_ms,
                )
            )
        else:
            while len(spec.video_tracks) <= track_index:
                idx = len(spec.video_tracks)
                spec.video_tracks.append(VideoTrack(track_id=f"v{idx + 1}", layer=idx))
            track = spec.video_tracks[track_index]
            trans = transition_in or TransitionSpec()
            if start_ms is None:
                prev_end = max((c.start_ms + c.duration_ms for c in track.clips), default=0)
                resolved_start = max(0, prev_end - trans.duration_ms) if track.layer == 0 and track.clips else prev_end
            else:
                resolved_start = start_ms
            track.clips.append(
                VideoClip(
                    clip_id=clip_id, asset_id=asset_id, start_ms=resolved_start,
                    in_ms=in_ms, out_ms=resolved_out,
                    transform=transform or ClipTransform(),
                    transition_in=trans,
                    volume=volume, muted=muted,
                    fade_in_ms=fade_in_ms, fade_out_ms=fade_out_ms,
                )
            )
            track.clips.sort(key=lambda c: (c.start_ms, c.clip_id))
        try:
            validated = TimelineSpec.model_validate(spec.model_dump(mode="json"))
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        return self.update_spec(
            project_id=project_id, timeline_id=timeline_id, expected_revision=expected_revision,
            spec=validated, summary=f"Add {clip_id}", actor=actor,
        )

    def trim_clip(
        self,
        *,
        project_id: str,
        timeline_id: str,
        expected_revision: int,
        clip_id: str,
        in_ms: int,
        out_ms: int,
        start_ms: int | None = None,
        actor: str = "operator",
    ) -> dict[str, Any]:
        tl = self.get_timeline(project_id, timeline_id)
        spec = _legacy_spec(tl["spec"])
        found = False
        for vt in spec.video_tracks:
            for idx, c in enumerate(vt.clips):
                if c.clip_id == clip_id:
                    found = True
                    old_end = c.start_ms + c.duration_ms
                    c.in_ms = in_ms
                    c.out_ms = out_ms
                    if start_ms is not None:
                        c.start_ms = start_ms
                    new_end = c.start_ms + c.duration_ms
                    delta = new_end - old_end
                    if vt.layer == 0 and delta != 0 and start_ms is None:
                        for follow in vt.clips[idx + 1 :]:
                            follow.start_ms = max(0, follow.start_ms + delta)
        for at in spec.audio_tracks:
            for c in at.clips:
                if c.clip_id == clip_id:
                    found = True
                    c.in_ms = in_ms
                    c.out_ms = out_ms
                    if start_ms is not None:
                        c.start_ms = start_ms
        if not found:
            raise WorkerError(WorkerFailure.NOT_FOUND)
        try:
            validated = TimelineSpec.model_validate(spec.model_dump(mode="json"))
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        return self.update_spec(
            project_id=project_id, timeline_id=timeline_id, expected_revision=expected_revision,
            spec=validated, summary=f"Trim {clip_id}", actor=actor,
        )

    def split_clip(
        self,
        *,
        project_id: str,
        timeline_id: str,
        expected_revision: int,
        clip_id: str,
        split_offset_ms: int,
        actor: str = "operator",
    ) -> dict[str, Any]:
        if split_offset_ms <= 0:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        tl = self.get_timeline(project_id, timeline_id)
        spec = _legacy_spec(tl["spec"])
        found = False
        for vt in spec.video_tracks:
            for idx, c in enumerate(vt.clips):
                if c.clip_id == clip_id:
                    if split_offset_ms >= c.duration_ms:
                        raise WorkerError(WorkerFailure.INVALID_INPUT)
                    split_src = c.in_ms + split_offset_ms
                    second = c.model_copy(deep=True)
                    second.clip_id = f"clip-{secrets.token_hex(6)}"
                    second.start_ms = c.start_ms + split_offset_ms
                    second.in_ms = split_src
                    second.transition_in = TransitionSpec()
                    second.fade_in_ms = 0
                    c.out_ms = split_src
                    c.fade_out_ms = 0
                    vt.clips.insert(idx + 1, second)
                    found = True
                    break
        if not found:
            raise WorkerError(WorkerFailure.NOT_FOUND)
        try:
            validated = TimelineSpec.model_validate(spec.model_dump(mode="json"))
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        return self.update_spec(
            project_id=project_id, timeline_id=timeline_id, expected_revision=expected_revision,
            spec=validated, summary=f"Split {clip_id}", actor=actor,
        )

    def reorder_clips(
        self,
        *,
        project_id: str,
        timeline_id: str,
        expected_revision: int,
        clip_ids: list[str],
        track_index: int = 0,
        actor: str = "operator",
    ) -> dict[str, Any]:
        tl = self.get_timeline(project_id, timeline_id)
        spec = _legacy_spec(tl["spec"])
        if track_index >= len(spec.video_tracks):
            raise WorkerError(WorkerFailure.NOT_FOUND)
        track = spec.video_tracks[track_index]
        by_id = {c.clip_id: c for c in track.clips}
        if len(clip_ids) != len(track.clips) or set(clip_ids) != set(by_id.keys()):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        reordered: list[VideoClip] = []
        cursor_ms = 0
        for idx, cid in enumerate(clip_ids):
            clip = by_id[cid].model_copy(deep=True)
            if idx == 0:
                clip.transition_in = TransitionSpec()
                clip.start_ms = 0
            else:
                if clip.transition_in.duration_ms >= clip.duration_ms:
                    clip.transition_in = TransitionSpec()
                clip.start_ms = max(0, cursor_ms - clip.transition_in.duration_ms)
            cursor_ms = clip.start_ms + clip.duration_ms
            reordered.append(clip)
        track.clips = reordered
        try:
            validated = TimelineSpec.model_validate(spec.model_dump(mode="json"))
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        return self.update_spec(
            project_id=project_id, timeline_id=timeline_id, expected_revision=expected_revision,
            spec=validated, summary="Reorder clips", actor=actor,
        )

    def set_transition(
        self,
        *,
        project_id: str,
        timeline_id: str,
        expected_revision: int,
        clip_id: str,
        kind: str,
        duration_ms: int,
        actor: str = "operator",
    ) -> dict[str, Any]:
        tl = self.get_timeline(project_id, timeline_id)
        spec = _legacy_spec(tl["spec"])
        new_trans = TransitionSpec(kind=kind, duration_ms=duration_ms)
        found = False
        for vt in spec.video_tracks:
            if vt.layer != 0:
                continue
            for idx, c in enumerate(vt.clips):
                if c.clip_id == clip_id:
                    if idx == 0 and kind != "hard_cut":
                        raise WorkerError(WorkerFailure.INVALID_INPUT)
                    old_dur = c.transition_in.duration_ms
                    c.transition_in = new_trans
                    delta = old_dur - new_trans.duration_ms
                    for follow in vt.clips[idx:]:
                        follow.start_ms = max(0, follow.start_ms + delta)
                    found = True
                    break
        if not found:
            raise WorkerError(WorkerFailure.NOT_FOUND)
        try:
            validated = TimelineSpec.model_validate(spec.model_dump(mode="json"))
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        return self.update_spec(
            project_id=project_id, timeline_id=timeline_id, expected_revision=expected_revision,
            spec=validated, summary=f"Set transition on {clip_id}", actor=actor,
        )
