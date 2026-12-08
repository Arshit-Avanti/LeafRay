"""Versioned, path-free evidence exchanged between the analysis worker and planners."""

from hashlib import sha256
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .composition import AssetId

ENGINE = "leafray-footage-1"
SCHEMA = "1.0"
MAX_WINDOW_US = 120_000_000
MAX_VIDEO_SAMPLES = 2200
Clock = Annotated[int, Field(ge=0, le=86_400_000_000)]
Unit = Annotated[float, Field(ge=0, le=1)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
AnalysisId = Annotated[str, Field(pattern=r"^fa-[0-9a-f]{32}$")]
ProjectId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,39}$")]
Label = Annotated[str, Field(min_length=1, max_length=96)]
Decibels = Annotated[float, Field(ge=-160, le=60)]
AnalysisSection = Literal["summary", "sample_pts_us", "shots", "scenes", "transitions", "similarities",
                          "findings", "audio_regions", "shot_alignment", "rhythm_onsets_us", "semantics"]


class EvidenceModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class TimeRange(EvidenceModel):
    start_us: Clock
    end_us: Clock

    @model_validator(mode="after")
    def ordered(self):
        if self.start_us >= self.end_us:
            raise ValueError("empty time range")
        return self


class AnalysisWindow(EvidenceModel):
    start_us: Clock = 0
    end_us: Clock | None = None
    sampling: Literal["standard", "detailed"] = "standard"

    @model_validator(mode="after")
    def ordered(self):
        if self.end_us is not None and not self.start_us < self.end_us <= self.start_us + MAX_WINDOW_US:
            raise ValueError("invalid analysis window")
        return self


class AnalysisRequest(AnalysisWindow):
    asset_id: AssetId


class Region(EvidenceModel):
    x: Unit
    y: Unit
    width: Annotated[float, Field(gt=0, le=1)]
    height: Annotated[float, Field(gt=0, le=1)]

    @model_validator(mode="after")
    def in_frame(self):
        if self.x + self.width > 1.0000001 or self.y + self.height > 1.0000001:
            raise ValueError("region outside image")
        return self


class SalientRegion(EvidenceModel):
    box: Region
    prominence: Unit
    confidence: Unit
    center_offset: Unit


class ModelIdentity(EvidenceModel):
    name: Label
    version: Label
    artifact_sha256: Digest
    license: Label


class SemanticObservation(TimeRange):
    kind: Literal["subject", "person", "face_region", "object", "shot_scale", "speech_activity", "transcript",
                  "speaker_segment", "beat", "niche_observation"]
    label: Annotated[str, Field(min_length=1, max_length=512)]
    confidence: Unit
    model: ModelIdentity
    box: Region | None = None


class FrameInput(EvidenceModel):
    pts_us: Clock
    width: Annotated[int, Field(gt=0, le=512)]
    height: Annotated[int, Field(gt=0, le=512)]
    rgb: Annotated[bytes, Field(max_length=512 * 512 * 3)]

    @model_validator(mode="after")
    def valid_pixels(self):
        if len(self.rgb) != self.width * self.height * 3:
            raise ValueError("invalid RGB frame")
        return self


class VisionProvider(Protocol):
    """Operator-installed local inference over bounded RGB. Identity participates in caching."""

    identity: ModelIdentity

    async def observe(self, frame: FrameInput, span: TimeRange) -> list[SemanticObservation]: ...


class Transition(TimeRange):
    kind: Literal["hard_cut", "gradual"]
    boundary_us: Clock
    confidence: Unit
    visual_change: Unit

    @model_validator(mode="after")
    def contains_boundary(self):
        if not self.start_us <= self.boundary_us < self.end_us:
            raise ValueError("boundary outside evidence range")
        return self


class VisualQuality(EvidenceModel):
    luminance_mean: Unit
    luminance_p10: Unit
    luminance_p50: Unit
    luminance_p90: Unit
    contrast_p90_p10: Unit
    dark_fraction: Unit
    bright_fraction: Unit
    black_frame_fraction: Unit
    blank_frame_fraction: Unit
    sharpness_laplacian: Annotated[float, Field(ge=0)]
    color_variation: Unit


class Motion(EvidenceModel):
    normalized_pixel_change: Unit
    classification: Literal["static", "dynamic", "insufficient_samples"]
    classification_confidence: Unit
    translation_samples: Annotated[int, Field(ge=0)]
    translation_x_per_second: float | None = None
    translation_y_per_second: float | None = None
    translation_agreement: Unit | None = None
    saliency_displacement_per_second: float | None = Field(default=None, ge=0)


class Finding(TimeRange):
    kind: Literal["possible_soft_focus", "dark_tone", "bright_tone", "black", "blank", "possible_freeze",
                  "possible_camera_shake", "possible_edge_obstruction", "review_quality", "candidate_detail",
                  "possible_redundancy"]
    confidence: Unit
    basis: Label


class Representative(EvidenceModel):
    pts_us: Clock
    frame_sha256: Digest
    saliency: SalientRegion | None = None
    dark_region: Region | None = None
    bright_region: Region | None = None


class Shot(TimeRange):
    index: Annotated[int, Field(ge=0)]
    duration_us: Clock
    sampled_frames: Annotated[int, Field(ge=1)]
    representative: Representative
    quality: VisualQuality
    motion: Motion
    previous_shot: int | None = Field(default=None, ge=0)
    next_shot: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def consistent(self):
        if self.duration_us != self.end_us - self.start_us or not (
            self.start_us <= self.representative.pts_us < self.end_us
        ):
            raise ValueError("inconsistent shot")
        return self


class Scene(TimeRange):
    first_shot: Annotated[int, Field(ge=0)]
    last_shot: Annotated[int, Field(ge=0)]
    confidence: Unit


class SimilarShot(EvidenceModel):
    shot: Annotated[int, Field(ge=1)]
    earlier_shot: Annotated[int, Field(ge=0)]
    similarity: Unit
    kind: Literal["near_duplicate", "similar"]


class VisualEvidence(EvidenceModel):
    sample_interval_us: Annotated[int, Field(gt=0)]
    sample_pts_us: list[Clock] = Field(max_length=MAX_VIDEO_SAMPLES)
    decoded_end_us: Clock | None = None
    source_width: Annotated[int, Field(gt=0)]
    source_height: Annotated[int, Field(gt=0)]
    shots: list[Shot] = Field(max_length=MAX_VIDEO_SAMPLES)
    scenes: list[Scene] = Field(max_length=MAX_VIDEO_SAMPLES)
    transitions: list[Transition] = Field(max_length=MAX_VIDEO_SAMPLES)
    similarities: list[SimilarShot] = Field(max_length=MAX_VIDEO_SAMPLES)
    findings: list[Finding] = Field(max_length=10 * MAX_VIDEO_SAMPLES)


class AudioRegion(TimeRange):
    kind: Literal["silence", "activity", "near_full_scale", "possible_noise_bed", "timestamp_gap",
                  "timestamp_overlap", "level_jump"]
    confidence: Unit | None = None


class ShotAudio(EvidenceModel):
    shot: Annotated[int, Field(ge=0)]
    active_fraction: Unit
    overlap_us: Clock
    silence_fraction: Unit


class AudioEvidence(EvidenceModel):
    stream_present: bool
    sample_rate: int | None = Field(default=None, gt=0)
    channels: int | None = Field(default=None, gt=0)
    analyzed_samples_per_channel: int = Field(default=0, ge=0)
    rms_dbfs: Decibels | None = None
    peak_dbfs: Decibels | None = None
    regions: list[AudioRegion] = Field(default_factory=list, max_length=24_000)
    rhythm_onsets_us: list[Clock] = Field(default_factory=list, max_length=2400)
    estimated_bpm: float | None = Field(default=None, gt=0)
    rhythm_confidence: Unit | None = None
    shot_alignment: list[ShotAudio] = Field(default_factory=list, max_length=MAX_VIDEO_SAMPLES)


class Provenance(EvidenceModel):
    codec_sha256: Digest
    probe_sha256: Digest
    configuration_sha256: Digest
    time_basis: Literal["container_relative_presentation_us"] = "container_relative_presentation_us"
    input_origin_us: Annotated[int, Field(ge=-86_400_000_000, le=86_400_000_000)]
    source: Literal["original"] = "original"
    vision_model: ModelIdentity | None = None
    vision_frames_attempted: Annotated[int, Field(ge=0, le=32)] = 0
    elapsed_seconds: float = Field(ge=0)
    peak_codec_job_memory_bytes: int = Field(ge=0)


class FootageAnalysis(EvidenceModel):
    schema_version: Literal["1.0"] = SCHEMA
    engine_version: Literal["leafray-footage-1"] = ENGINE
    analysis_id: AnalysisId
    project_id: ProjectId
    asset_id: AssetId
    source_sha256: Digest
    asset_duration_us: Clock
    coverage: TimeRange
    visual: VisualEvidence | None = None
    audio: AudioEvidence
    semantics: list[SemanticObservation] = Field(default_factory=list, max_length=4096)
    limitations: list[Literal["vision_model_unavailable", "vision_model_failed", "speech_model_unavailable",
                              "no_video_samples", "no_audio_samples", "representative_only_semantics",
                              "window_boundary", "heuristic_visual_interpretation",
                              "heuristic_audio_interpretation", "windowed_source_analysis",
                              "video_end_estimated"]] = Field(max_length=16)
    provenance: Provenance

    @model_validator(mode="after")
    def consistent(self):
        if self.coverage.end_us > self.asset_duration_us:
            raise ValueError("coverage exceeds asset")
        spans = [*self.semantics, *self.audio.regions]
        if self.visual:
            v = self.visual
            if not v.sample_pts_us or any(a >= b for a, b in zip(v.sample_pts_us, v.sample_pts_us[1:])):
                raise ValueError("invalid sample clock")
            if not self.coverage.start_us <= v.sample_pts_us[0] <= v.sample_pts_us[-1] < self.coverage.end_us:
                raise ValueError("sample outside coverage")
            if v.decoded_end_us is not None and not v.sample_pts_us[-1] < v.decoded_end_us <= self.coverage.end_us:
                raise ValueError("invalid visual extent")
            if (not v.shots or len(v.transitions) != len(v.shots) - 1
                    or sum(shot.sampled_frames for shot in v.shots) != len(v.sample_pts_us)
                    or v.shots[0].start_us != v.sample_pts_us[0] or v.shots[-1].end_us <= v.sample_pts_us[-1]
                    or (v.decoded_end_us is not None and v.shots[-1].end_us != v.decoded_end_us)):
                raise ValueError("invalid shot coverage")
            spans.extend([*v.shots, *v.scenes, *v.transitions, *v.findings])
            positions = set(v.sample_pts_us)
            for i, shot in enumerate(v.shots):
                if shot.index != i or shot.previous_shot != (i - 1 if i else None) or (
                    shot.next_shot != (i + 1 if i + 1 < len(v.shots) else None)
                ) or (i and (v.shots[i - 1].end_us != shot.start_us
                             or v.transitions[i - 1].boundary_us != shot.start_us)) or (
                    shot.representative.pts_us not in positions or shot.start_us not in positions
                ):
                    raise ValueError("invalid shot sequence")
            if any(r.earlier_shot >= r.shot or r.shot >= len(v.shots) for r in v.similarities):
                raise ValueError("invalid shot relationship")
            after = 0
            for r in v.scenes:
                if (r.first_shot != after or not r.first_shot <= r.last_shot < len(v.shots)
                        or v.shots[r.first_shot].start_us != r.start_us or v.shots[r.last_shot].end_us != r.end_us):
                    raise ValueError("invalid scene relationship")
                after = r.last_shot + 1
            if after != len(v.shots):
                raise ValueError("incomplete scene coverage")
            if self.audio.stream_present and [a.shot for a in self.audio.shot_alignment] != list(range(len(v.shots))):
                raise ValueError("invalid shot audio alignment")
        if any(s.start_us < self.coverage.start_us or s.end_us > self.coverage.end_us for s in spans):
            raise ValueError("evidence outside coverage")
        if any(s.model != self.provenance.vision_model for s in self.semantics):
            raise ValueError("semantic model mismatch")
        return self


def shot_evidence_id(analysis_id: str, shot_index: int) -> str:
    return "obs-" + sha256(f"{analysis_id}:{shot_index}".encode()).hexdigest()[:32]


def analysis_page(report: FootageAnalysis, section: AnalysisSection, offset: int, limit: int) -> dict:
    if section == "summary":
        return report.model_dump(mode="json", exclude={
            "semantics": True,
            "visual": {"sample_pts_us", "shots", "scenes", "transitions", "similarities", "findings"},
            "audio": {"regions", "shot_alignment", "rhythm_onsets_us"},
        })
    if section == "semantics":
        rows = report.semantics
        limit = min(limit, 8)  # Bound the JSON reply even with escaped Unicode labels.
    elif section in ("audio_regions", "shot_alignment", "rhythm_onsets_us"):
        rows = getattr(report.audio, "regions" if section == "audio_regions" else section)
    else:
        rows = getattr(report.visual, section, [])
    end = offset + limit
    return {"analysis_id": report.analysis_id, "section": section, "total": len(rows),
            "next_offset": end if end < len(rows) else None,
            "items": [row.model_dump(mode="json") if isinstance(row, EvidenceModel) else row
                      for row in rows[offset:end]]}
