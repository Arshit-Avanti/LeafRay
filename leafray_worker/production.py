"""Durable local production graph and versioned editorial decisions."""

import asyncio
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
import json
from math import floor
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .color_look import LUT_PATH, RESTAURANT_LOOK, compatible_rec709
from .composition import AssetId
from .creative_advice import CreativeAdvice
from .editorial import FPS, MAX_EXCERPTS, audio_gain, choose_montage, continuity_excerpt, montage_excerpts
from .effects import Exposure
from .errors import WorkerError, WorkerFailure
from .footage import AnalysisId, FootageAnalysis
from .templates import CreativeIntent, TEMPLATE_BY_ID
from .production_program import CompositionProgram
from .timeline import (
    AudioClip, AudioTrack, ClipTransform, OutputProfile, TimelineRepository, TimelineSpec,
    TransitionSpec, VideoClip, VideoTrack, _stream_duration,
)

PRODUCTION_TASK = "production_render"
LEGACY_POLICY = "local-director-1"
FINISHING_POLICY = "local-director-2"
COMPARISON_POLICY = "local-director-3"
FRAME_GRID_POLICY = "local-director-4"
AI_AUTONOMOUS_POLICY = "ai-autonomous-5"
POLICY_VERSION = AI_AUTONOMOUS_POLICY
EVIDENCE_POLICIES = (COMPARISON_POLICY, FRAME_GRID_POLICY, AI_AUTONOMOUS_POLICY)
DirectorPolicy = Literal[
    "local-director-1", "local-director-2", "local-director-3", "local-director-4", "ai-autonomous-5"
]
MAX_ASSETS = 8

# Chronology-sensitive formats preserve the supplied asset order and continuous source excerpts.
CONTINUITY = frozenset({"podcast", "educational", "documentary", "personal-branding"})
MOTION = frozenset({"viral-shorts", "high-energy-motion", "restaurant-food"})
DISSOLVES = frozenset({"cinematic", "commercial-ads", "restaurant-food"})


class ProductionModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class ProductionRequest(ProductionModel):
    asset_ids: list[AssetId] = Field(max_length=MAX_ASSETS)
    intent: CreativeIntent
    prefer_qsv: bool = True
    approved_external_review: bool = Field(default=False, exclude_if=lambda value: not value)
    creative_advice: CreativeAdvice | None = None
    program: CompositionProgram | None = None

    @model_validator(mode="after")
    def validate_selection(self):
        if len(set(self.asset_ids)) != len(self.asset_ids) or self.intent.template_id not in TEMPLATE_BY_ID:
            raise ValueError("invalid production selection")
        if self.program is None and not self.asset_ids:
            raise ValueError("Local direction requires at least one source")
        if self.program is not None:
            canvas = self.program.composition.output
            aspect = {"16:9": Fraction(16, 9), "9:16": Fraction(9, 16), "1:1": Fraction(1)}[self.intent.aspect_ratio]
            if (self.creative_advice is not None or self.program.asset_ids() != set(self.asset_ids)
                    or Fraction(canvas.width, canvas.height) != aspect or canvas.prefer_qsv != self.prefer_qsv):
                raise ValueError("Program sources, output configuration, and advice must match the request")
            if self.intent.render_quality_preset == "high":
                raise ValueError("High export preset is not available for provided composition programs")
        return self


class ProductionPayload(ProductionRequest):
    source_hashes: dict[AssetId, str]
    policy_version: DirectorPolicy = LEGACY_POLICY


class AudioBridge(ProductionModel):
    kind: Literal["j_cut", "l_cut"]
    duration_ms: int = Field(ge=100, le=300)


class EditDecision(ProductionModel):
    asset_id: AssetId
    analysis_id: AnalysisId
    shot_index: int = Field(ge=0)
    source_in_ms: int = Field(ge=0)
    source_out_ms: int = Field(gt=0)
    transition_ms: int = Field(default=0, ge=0, le=300)
    framing: Literal["fit", "fill"] = "fit"
    exposure: Exposure = "none"
    reason: Literal["continuity", "motion_and_quality", "visual_quality", "still", "audio_activity_boundary"]
    audio_gain: float = Field(default=1.0, ge=0.35, le=2.6)
    narrative_position: Literal["opening", "development", "close"] | None = None
    transition_basis: Literal["direct_cut", "similar_luminance_and_low_motion"] | None = None
    audio_bridge_in: AudioBridge | None = None
    beat_out_us: int | None = Field(default=None, ge=0)


class EditorialPlan(ProductionModel):
    policy_version: DirectorPolicy = LEGACY_POLICY
    template_id: str
    concept: str
    creative_advice: CreativeAdvice
    instruction_source: Literal["template", "brief", "manual_advice", "brief_and_manual_advice"]
    storyboard: list[EditDecision] = Field(min_length=1, max_length=MAX_EXCERPTS)
    limitations: list[str]
    audio_bed_analysis_id: AnalysisId | None = None


def _new_production_policy(request: ProductionRequest) -> str:
    if POLICY_VERSION == AI_AUTONOMOUS_POLICY and request.program is None:
        from leafray_stack.engines.python import PY_ENV_PYTHON

        if not PY_ENV_PYTHON.is_file():
            return FRAME_GRID_POLICY
    return POLICY_VERSION


def submit_production(worker, project_id: str, request: ProductionRequest, request_id: str) -> dict:
    """Persist the source snapshot and all prerequisite jobs in one transaction."""
    # Bound and namespace the keys independently of caller input and argument order.
    key = "production:" + sha256(request_id.encode("ascii")).hexdigest()[:40]
    scheduler = worker.scheduler
    with worker.db.write_transaction() as conn:
        selected = {}
        for asset_id in request.asset_ids:
            row = conn.execute(
                "SELECT asset_kind, has_video, has_audio, sha256 FROM media_assets WHERE project_id=? AND asset_id=?",
                (project_id, asset_id),
            ).fetchone()
            if row is None:
                raise WorkerError(WorkerFailure.NOT_FOUND)
            selected[asset_id] = row

        visuals = [aid for aid, row in selected.items() if row["has_video"]]
        audio_only = [aid for aid, row in selected.items() if row["has_audio"] and not row["has_video"]]
        if request.program is not None:
            TimelineRepository._validate_assets_in_conn(conn, project_id, request.program.composition)
        elif not visuals or len(audio_only) > 1:
            raise WorkerError(WorkerFailure.INVALID_INPUT)

        prior = conn.execute(
            "SELECT j.payload_json FROM idempotency_records i JOIN jobs j USING(job_id) "
            "WHERE i.project_id=? AND i.idempotency_key=? AND j.task_type=?",
            (project_id, key, PRODUCTION_TASK),
        ).fetchone()
        version = (json.loads(prior["payload_json"]).get("policy_version", LEGACY_POLICY)
                   if prior else _new_production_policy(request))
        analysis_assets = visuals + (audio_only if version in EVIDENCE_POLICIES else [])
        analysis_ids = [
            scheduler.submit_job(
                _connection=conn, project_id=project_id, task_type="footage_analysis",
                payload={"asset_id": aid}, idempotency_key=f"{key}:{index}",
                timeout_seconds=160.0, max_attempts=2,
            )["job_id"]
            for index, aid in enumerate(analysis_assets)
        ]
        payload = ProductionPayload(
            **request.model_dump(), source_hashes={aid: row["sha256"] for aid, row in selected.items()},
            policy_version=version,
        )
        return scheduler.submit_job(
            _connection=conn, project_id=project_id, task_type=PRODUCTION_TASK,
            payload=payload.model_dump(mode="json", exclude={"program"} if payload.program is None else None),
            idempotency_key=key, depends_on=analysis_ids,
            timeout_seconds=4200.0 if (version == AI_AUTONOMOUS_POLICY and request.program is None) else 300.0,
            max_attempts=2,
        )


def production_status(worker, project_id: str, job_id: str | None = None) -> dict:
    with worker.db.read_connection() as conn:
        if job_id is None:
            latest = conn.execute(
                "SELECT job_id FROM jobs WHERE project_id=? AND task_type=? "
                "ORDER BY created_at DESC, rowid DESC LIMIT 1", (project_id, PRODUCTION_TASK),
            ).fetchone()
            if latest is None:
                return {"job": None}
            job_id = latest["job_id"]
        job = worker.scheduler._get_job_in_conn(conn, job_id, include_events=False)
        if job["project_id"] != project_id or job["task_type"] != PRODUCTION_TASK:
            raise WorkerError(WorkerFailure.NOT_FOUND)
        payload = conn.execute("SELECT payload_json FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        intent = json.loads(payload["payload_json"])["intent"]
        prerequisites = [
            worker.scheduler._get_job_in_conn(conn, dep_id, include_events=False)
            for dep_id in job["depends_on"]
        ]
        event = conn.execute(
            "SELECT message FROM job_events WHERE job_id=? AND event_type='progress' "
            "ORDER BY event_id DESC LIMIT 1", (job_id,),
        ).fetchone()
    analysis_progress = sum(j["progress"] for j in prerequisites) / len(prerequisites) if prerequisites else 1.0
    stage = event["message"].split(":", 1)[0] if event and job["status"] == "running" else None
    stage_detail = (
        event["message"].split(":", 1)[1]
        if event and ":" in event["message"] and job["status"] == "running"
        else None
    )
    if job["status"] == "succeeded":
        stage = "delivery"
    elif job["status"] in ("failed", "cancelled", "interrupted"):
        stage = job["status"]
    elif stage is None:
        stage = "footage_analysis" if analysis_progress < 1 else "waiting_for_render"
    return {
        "job": job, "stage": stage, "stage_detail": stage_detail,
        "progress": 0.45 * analysis_progress + 0.55 * job["progress"],
        "aspect_ratio": intent["aspect_ratio"],
        "mode": "preview" if intent["render_quality_preset"] == "preview" else "final",
        "analysis": [{"job_id": j["job_id"], "status": j["status"], "error_code": j["error_code"]}
                     for j in prerequisites],
    }


def _score(shot, template_id: str) -> float:
    q = shot.quality
    motion = shot.motion.normalized_pixel_change
    return (
        min(q.sharpness_laplacian / 1500, 1)
        + 0.8 * q.contrast_p90_p10
        - 2.0 * q.black_frame_fraction
        - q.blank_frame_fraction
        - 0.5 * abs(q.luminance_p50 - 0.49)
        + (2.0 * motion if template_id in MOTION else 0.2 * motion)
    )


def _frames_to_ms(frames: int) -> int:
    return round(frames * 1000 / FPS)


def _brief_advice(intent: CreativeIntent, manual_advice: CreativeAdvice | None):
    """Interpret the documented local controls and the optional typed advice."""

    advice = manual_advice or CreativeAdvice(pacing="template", transitions="template")
    brief = " ".join(intent.prompt.lower().split())
    local_overrides = {}
    if "fast pacing" in brief and "slow pacing" not in brief:
        local_overrides["pacing"] = "brisk"
    elif "slow pacing" in brief and "fast pacing" not in brief:
        local_overrides["pacing"] = "measured"
    if "hard cuts" in brief or "no transitions" in brief:
        local_overrides["transitions"] = "cuts_only"
    advice = CreativeAdvice.model_validate({**advice.model_dump(), **local_overrides})
    if local_overrides:
        source = "brief_and_manual_advice" if manual_advice else "brief"
    else:
        source = "manual_advice" if manual_advice else "template"
    return advice, source


_LIMITATIONS = (
    "classical_evidence_only", "only_documented_brief_phrases_interpreted",
    "semantic_understanding_unavailable", "transcription_unavailable",
    "generative_media_unavailable", "creative_quality_review_unavailable",
)


def _treatment(intent, report, shot, keep_continuity):
    width, height = report.visual.source_width, report.visual.source_height
    aspect = {"9:16": Fraction(9, 16), "16:9": Fraction(16, 9), "1:1": Fraction(1)}[intent.aspect_ratio]
    framing = "fill" if 0.90 <= Fraction(width, height) / aspect <= 1.10 else "fit"
    quality = shot.quality
    exposure = "none"
    if not keep_continuity and quality.black_frame_fraction < 0.05 and quality.blank_frame_fraction < 0.05:
        if 0.05 < quality.luminance_p50 < 0.21 and quality.dark_fraction > 0.55:
            exposure = "lift"
        elif quality.luminance_p50 > 0.78 and quality.bright_fraction > 0.55:
            exposure = "reduce"
    return framing, exposure


def direct(
    intent: CreativeIntent, assets: list[dict], evidence: dict[str, FootageAnalysis],
    manual_advice: CreativeAdvice | None = None,
) -> EditorialPlan:
    """Previous director, retained for resumable jobs created before policy version 2."""
    template = TEMPLATE_BY_ID[intent.template_id]
    advice, source = _brief_advice(intent, manual_advice)
    visuals = [a for a in assets if a["has_video"]]
    budget = intent.target_duration_seconds * FPS
    decisions: list[EditDecision] = []
    for idx, asset in enumerate(visuals):
        asset_id = asset["asset_id"]
        report = evidence[asset_id]
        still = asset["asset_kind"] == "image"
        keep_continuity = template.template_id in CONTINUITY or (
            asset["has_audio"] and template.template_id == "ai-auto-director"
        )
        remaining_count = len(visuals) - idx
        share = budget // remaining_count
        if still or not keep_continuity:
            multiplier = {"template": 1.0, "brisk": 0.68, "measured": 1.28}[advice.pacing]
            share = min(share, floor(template.shot_length_range_s[1] * multiplier * FPS))
        if still:
            share = min(share, 4 * FPS)
        if not report.visual or not report.visual.shots or share < 1:
            raise WorkerError(WorkerFailure.INVALID_INPUT)

        source_ms = 0
        shot = report.visual.shots[0]
        if not still and not keep_continuity:
            eligible = [s for s in report.visual.shots if s.duration_us >= min(400_000, share * 1000000 // FPS)]
            if eligible:
                shot = max(eligible, key=lambda s: (_score(s, template.template_id), -s.index))
            source_ms = (shot.start_us + 999) // 1000
        if not still:
            duration_ms = floor(_stream_duration(asset, "video") * 1000)
            end_ms = min(duration_ms, (report.coverage.end_us if keep_continuity else shot.end_us) // 1000)
            share = min(share, floor((end_ms - source_ms) * FPS / 1000))
            # The input can run below the output frame rate. Give fps at least one source frame.
            if share < 1:
                source_ms = 0
                share = min(1, floor(duration_ms * FPS / 1000))
        if share < 1:
            raise WorkerError(WorkerFailure.INVALID_INPUT)

        framing, exposure = _treatment(intent, report, shot, keep_continuity)

        transition_ms = 0
        if decisions and template.template_id in DISSOLVES and advice.transitions != "cuts_only":
            prev = decisions[-1]
            different_asset = prev.asset_id != asset_id
            if different_asset and min(share, (prev.source_out_ms - prev.source_in_ms) * FPS // 1000) >= 45:
                transition_ms = 300
        decisions.append(EditDecision(
            asset_id=asset_id, analysis_id=report.analysis_id, shot_index=shot.index,
            source_in_ms=source_ms, source_out_ms=source_ms + _frames_to_ms(share), transition_ms=transition_ms,
            framing=framing, exposure=exposure, reason=(
                "still" if still else "continuity" if keep_continuity else
                "motion_and_quality" if template.template_id in MOTION else "visual_quality"
            ),
        ))
        budget -= share
    return EditorialPlan(
        template_id=template.template_id, concept=template.tagline, storyboard=decisions,
        creative_advice=advice, instruction_source=source,
        limitations=list(_LIMITATIONS),
    )


def direct_v2(
    intent: CreativeIntent, assets: list[dict], evidence: dict[str, FootageAnalysis],
    manual_advice: CreativeAdvice | None = None,
    *, policy: DirectorPolicy = FINISHING_POLICY,
) -> EditorialPlan:
    """Make ordered edits from measured shot ranges and audio activity."""
    template = TEMPLATE_BY_ID[intent.template_id]
    advice, instruction_source = _brief_advice(intent, manual_advice)
    visuals = [asset for asset in assets if asset["has_video"]]
    budget = intent.target_duration_seconds * FPS
    has_activity = any(a["has_audio"] and evidence[a["asset_id"]].audio.regions for a in visuals)
    preserve = intent.template_id in CONTINUITY or (intent.template_id == "ai-auto-director" and has_activity)
    multiplier = {"template": 1.0, "brisk": 0.68, "measured": 1.28}[advice.pacing]
    hold = max(12, floor(min(6.0, template.shot_length_range_s[1] * multiplier) * FPS))
    selected = []
    groups = []
    seen_hashes = set()
    for index, asset in enumerate(visuals):
        aid = asset["asset_id"]
        report = evidence[aid]
        still = asset["asset_kind"] == "image"
        source_end = min(report.coverage.end_us // 1000, floor(_stream_duration(asset, "video") * 1000))
        if preserve and not still:
            share = budget // (len(visuals) - index)
            excerpt = continuity_excerpt(aid, index, report, source_end, share)
            if excerpt is not None:
                selected.append((excerpt, excerpt.frames))
                budget -= excerpt.frames
        else:
            source_hash = report.source_sha256
            if source_hash not in seen_hashes:
                groups.append(montage_excerpts(
                    aid, index, report, source_end, hold, 0.32 if intent.template_id in MOTION else 0.12,
                    still=still,
                ))
                seen_hashes.add(source_hash)
    selected += choose_montage(groups, budget, hold, maximum=MAX_EXCERPTS - len(selected))
    selected.sort(key=lambda item: (item[0].position, item[0].first_ms))
    if not selected:
        raise WorkerError(WorkerFailure.INVALID_INPUT)

    decisions = []
    previous_shot = None
    for index, (excerpt, frames) in enumerate(selected):
        shot = excerpt.shot
        report = evidence[excerpt.asset_id]
        framing, exposure = _treatment(intent, report, shot, preserve)
        duration = _frames_to_ms(frames)
        first_ms = excerpt.first_ms
        if policy in EVIDENCE_POLICIES and not preserve and excerpt.reason != "still":
            # Keep the measured representative image within the selected excerpt.
            first_ms = min(excerpt.last_ms - duration,
                           max(first_ms, shot.representative.pts_us // 1000 - duration // 2))
        transition = 0
        if previous_shot and decisions and advice.transitions != "cuts_only" and intent.template_id in DISSOLVES:
            previous = decisions[-1]
            if (
                previous.asset_id != excerpt.asset_id
                and min(duration, previous.source_out_ms - previous.source_in_ms) >= 1500
                and max(shot.motion.normalized_pixel_change, previous_shot.motion.normalized_pixel_change) < 0.035
                and abs(shot.quality.luminance_p50 - previous_shot.quality.luminance_p50) < 0.15
                and min(shot.quality.contrast_p90_p10, previous_shot.quality.contrast_p90_p10) >= 0.12
            ):
                transition = 200
        decisions.append(EditDecision(
            asset_id=excerpt.asset_id, analysis_id=report.analysis_id, shot_index=shot.index,
            source_in_ms=first_ms, source_out_ms=first_ms + duration, transition_ms=transition,
            framing=framing, exposure=exposure, reason=excerpt.reason, audio_gain=audio_gain(report),
            narrative_position="opening" if index == 0 else "close" if index == len(selected) - 1 else "development",
            transition_basis="similar_luminance_and_low_motion" if transition else "direct_cut",
        ))
        previous_shot = shot
    bed = None
    if policy in EVIDENCE_POLICIES:
        decisions = add_audio_bridges(decisions, assets, evidence)
        bed = next((evidence.get(a["asset_id"]) for a in assets if not a["has_video"]), None)
        if bed is not None and not preserve and not any(a["has_audio"] for a in visuals):
            decisions = align_cuts_to_audio(decisions, bed)
    return EditorialPlan(
        policy_version=policy, template_id=template.template_id, concept=template.tagline,
        audio_bed_analysis_id=bed.analysis_id if bed is not None else None,
        creative_advice=advice, instruction_source=instruction_source, storyboard=decisions,
        limitations=list(_LIMITATIONS),
    )


def add_audio_bridges(
    decisions: list[EditDecision], assets: list[dict], evidence: dict[str, FootageAnalysis],
) -> list[EditDecision]:
    """Adapt AG-02's J/L-cut recipes to verified, non-overlapping source-audio windows."""
    records = {a["asset_id"]: a for a in assets}
    revised = decisions.copy()
    for index, (left, right) in enumerate(zip(decisions, decisions[1:]), start=1):
        left_audio = records[left.asset_id]["has_audio"]
        right_audio = records[right.asset_id]["has_audio"]
        # A dissolve already has its own audio crossfade. Use split edits when exactly
        # one side supplies source audio, so unrelated voices cannot overlap.
        if right.transition_ms or left_audio == right_audio:
            continue
        outgoing = bool(left_audio)
        clip = left if outgoing else right
        neighbor = right if outgoing else left
        report = evidence[clip.asset_id]
        edge = clip.source_out_ms if outgoing else clip.source_in_ms
        available = (
            min(report.coverage.end_us // 1000, floor(_stream_duration(records[clip.asset_id], "audio") * 1000)) - edge
            if outgoing else edge - report.coverage.start_us // 1000
        )
        span = min(250, available, (neighbor.source_out_ms - neighbor.source_in_ms) // 3)
        if span < 100:
            continue
        start, end = ((edge, edge + span) if outgoing else (edge - span, edge))
        if any(r.kind == "activity" and r.start_us <= start * 1000 and r.end_us >= end * 1000
               for r in report.audio.regions):
            revised[index] = right.model_copy(update={"audio_bridge_in": AudioBridge(
                kind="l_cut" if outgoing else "j_cut", duration_ms=span,
            )})
    return revised


def align_cuts_to_audio(decisions: list[EditDecision], bed: FootageAnalysis) -> list[EditDecision]:
    """Place montage cuts on measured onsets, within five frames of the original cut."""
    audio = bed.audio
    if audio.rhythm_confidence is None or audio.rhythm_confidence < 0.70:
        return decisions
    revised = decisions.copy()
    cursor = 0
    onsets = [(pts, round(pts * FPS / 1_000_000)) for pts in audio.rhythm_onsets_us]
    for index, shot in enumerate(decisions[:-1]):
        cursor -= round(shot.transition_ms * FPS / 1000)
        duration = round((shot.source_out_ms - shot.source_in_ms) * FPS / 1000)
        target = cursor + duration
        if not decisions[index + 1].transition_ms:
            window_start = max(cursor + FPS, target - 5)
            feasible = [(pts, frame) for pts, frame in onsets if window_start <= frame <= target]
            if feasible:
                pts, frame = feasible[-1]
                duration = frame - cursor
                revised[index] = shot.model_copy(update={
                    "source_out_ms": shot.source_in_ms + _frames_to_ms(duration), "beat_out_us": pts,
                })
                target = frame
        cursor = target
    return revised


def split_source_audio(plan: EditorialPlan, clips: list[VideoClip]) -> AudioTrack:
    """Lower split edits to explicit audio clips on the same immutable timeline."""
    leads = {}
    tails = {}
    for index, shot in enumerate(plan.storyboard[1:], start=1):
        bridge = shot.audio_bridge_in
        if bridge is not None:
            if bridge.kind == "j_cut":
                leads[index] = bridge.duration_ms
            else:
                tails[index - 1] = bridge.duration_ms
    windows = []
    for index in sorted(leads.keys() | tails.keys()):
        clip = clips[index]
        lead = leads.get(index, 0)
        trail = tails.get(index, 0)
        # Carry the ordinary video crossfade on the clip's opposite boundary.
        fade_in = max(clip.fade_in_ms, clip.transition_in.duration_ms)
        fade_out = max(clip.fade_out_ms, clips[index + 1].transition_in.duration_ms
                       if index + 1 < len(clips) else 0)
        windows.append(AudioClip(
            clip_id=f"clip-production-split-{index}", asset_id=clip.asset_id,
            start_ms=clip.start_ms - lead, in_ms=clip.in_ms - lead, out_ms=clip.out_ms + trail,
            fade_in_ms=fade_in, fade_out_ms=fade_out, volume=clip.volume,
            metadata={"linked_video_clip": clip.clip_id},
        ))
        clips[index] = clip.model_copy(update={"muted": True})
    return AudioTrack(track_id="source-audio", clips=windows)


def build_sequence(payload: ProductionPayload, plan: EditorialPlan, assets: list[dict]) -> TimelineSpec:
    intent = payload.intent
    profiles = {"preview": ("5M", "128k"), "standard": ("5M", "128k"), "high": ("10M", "192k")}
    video_bitrate, audio_bitrate = profiles[intent.render_quality_preset]
    selected = {decision.asset_id for decision in plan.storyboard}
    look = (
        RESTAURANT_LOOK if plan.policy_version != LEGACY_POLICY and intent.template_id == "restaurant-food"
        and LUT_PATH.is_file() and compatible_rec709(a for a in assets if a["asset_id"] in selected)
        else None
    )
    output = OutputProfile(
        aspect_ratio=intent.aspect_ratio, fps=FPS, video_bitrate=video_bitrate,
        audio_bitrate=audio_bitrate, prefer_qsv=payload.prefer_qsv, audio_finish=True, color_look=look,
    )
    cursor = 0
    clips: list[VideoClip] = []
    for index, shot in enumerate(plan.storyboard):
        cursor -= shot.transition_ms
        duration = shot.source_out_ms - shot.source_in_ms
        clips.append(VideoClip(
            clip_id=f"clip-production-{index}", asset_id=shot.asset_id, start_ms=cursor,
            in_ms=shot.source_in_ms, out_ms=shot.source_out_ms,
            fade_in_ms=min(20, duration // 3), fade_out_ms=min(35, duration // 3), volume=shot.audio_gain,
            transform=ClipTransform(scale_mode=shot.framing),
            transition_in=TransitionSpec(kind="fade" if shot.transition_ms else "hard_cut",
                                         duration_ms=shot.transition_ms),
            exposure_correction=shot.exposure,
            metadata={"analysis_id": shot.analysis_id, "shot_index": shot.shot_index, "decision": shot.reason},
        ))
        cursor += duration

    external_audio = next((a for a in assets if a["has_audio"] and not a["has_video"]), None)
    audio: list[AudioClip] = []
    if external_audio is not None:
        duration = min(cursor, floor(_stream_duration(external_audio, "audio") * 1000))
        if duration > 0:
            audio.append(AudioClip(
                clip_id="clip-production-bed", asset_id=external_audio["asset_id"], start_ms=0,
                out_ms=duration, volume=0.22 if any(a["has_video"] and a["has_audio"] for a in assets) else 0.80,
                fade_in_ms=min(100, duration // 3), fade_out_ms=min(300, duration // 3),
            ))
    audio_tracks = [AudioTrack(track_id="a1", clips=audio)]
    split = split_source_audio(plan, clips)
    if split.clips:
        audio_tracks.append(split)
    return TimelineSpec(
        output=output, video_tracks=[VideoTrack(track_id="v1", clips=clips)],
        audio_tracks=audio_tracks,
        intro_accent=(
            intent.brand_accent_hex[1:] if cursor >= 1400
            and (plan.policy_version == LEGACY_POLICY or intent.brand_name.strip())
            and intent.template_id in ("viral-shorts", "high-energy-motion", "commercial-ads") else None
        ),
        metadata={"production_plan": plan.model_dump(
            mode="json", exclude_none=plan.policy_version in EVIDENCE_POLICIES,
            exclude=None if plan.policy_version in EVIDENCE_POLICIES else {
                "audio_bed_analysis_id": True, "storyboard": {"__all__": {"audio_bridge_in", "beat_out_us"}},
            },
        ), "template_id": intent.template_id},
    )


def production_timeline_id(job_id: str, *, simplified: bool = False) -> str:
    identifier = sha256(f"{job_id}:simplified".encode()).hexdigest()[:16] if simplified else job_id.removeprefix("job-")
    return f"tl-{identifier}"


def finishing_timeline_id(job_id: str) -> str:
    return "tl-" + sha256(f"{job_id}:compare-finishing".encode()).hexdigest()[:16]


def simplified_sequence(spec: TimelineSpec, reason: WorkerFailure | Literal["preview_black_intervals"]) -> TimelineSpec:
    data = spec.model_dump(mode="json")
    data["intro_accent"] = None
    strategy = "hard_cuts_without_intro_accent_or_grade" if spec.output.color_look else "hard_cuts_without_intro_accent"
    data["output"]["color_look"] = None
    data["metadata"]["preview_refinement"] = {"reason": reason.name if isinstance(reason, WorkerFailure) else reason, "strategy": strategy}
    cursor = 0
    shifts = {}
    for clip, decision in zip(data["video_tracks"][0]["clips"], data["metadata"]["production_plan"]["storyboard"], strict=True):
        shifts[clip["clip_id"]] = cursor - clip["start_ms"]
        clip["start_ms"] = cursor
        clip["transition_in"] = {"kind": "hard_cut", "duration_ms": 0}
        if decision["transition_ms"]:
            decision["transition_basis"] = "direct_cut"
        decision["transition_ms"] = 0
        if "beat_out_us" in decision and shifts[clip["clip_id"]]:
            decision.pop("beat_out_us")
        cursor += clip["out_ms"] - clip["in_ms"]
    for track in data["audio_tracks"]:
        for clip in track["clips"]:
            clip["start_ms"] += shifts.get(clip["metadata"].get("linked_video_clip"), 0)
    return TimelineSpec.model_validate(data)


def _black_seconds(preview: dict) -> float:
    return sum(end - start for start, end in preview["content_inspection"]["black_intervals_seconds"])


async def compare_preview_finishing(ctx, timelines, baseline: dict, baseline_preview: dict, actor: str):
    """Test one simpler finish against the baseline, using only measured output intervals."""
    baseline_black = _black_seconds(baseline_preview)
    if baseline_black < 0.25 or baseline_preview["content_inspection"]["intervals_capped"]:
        return baseline, baseline_preview, None
    spec = TimelineSpec.model_validate(baseline["spec"])
    if not (spec.intro_accent or spec.output.color_look or any(
        clip.transition_in.duration_ms for clip in spec.video_tracks[0].clips
    )):
        return baseline, baseline_preview, None

    candidate_id = finishing_timeline_id(ctx.job_id)
    try:
        candidate = timelines.get_timeline(ctx.project_id, candidate_id, 1)
    except WorkerError as exc:
        if exc.failure != WorkerFailure.NOT_FOUND:
            raise
        candidate = timelines.create_timeline(
            project_id=ctx.project_id, name=baseline["name"] + " (finishing alternative)",
            sequence=simplified_sequence(spec, "preview_black_intervals"), timeline_id=candidate_id, actor=actor,
        )

    evidence = {
        "strategy": "one_finishing_comparison",
        "original_timeline_id": baseline["timeline_id"], "alternative_timeline_id": candidate_id,
        "original_black_intervals_seconds": baseline_preview["content_inspection"]["black_intervals_seconds"],
        "original_preview_sha256": baseline_preview["sha256"],
        "selected_timeline_id": baseline["timeline_id"],
    }
    try:
        async with asyncio.timeout(35):
            alternative = await ctx.media_store.render_timeline(
                ctx, candidate_id, revision=1, spec_sha256=candidate["spec_sha256"], mode="preview", publish=False,
            )
    except TimeoutError:
        evidence["alternative_error"] = WorkerFailure.TASK_TIMEOUT.name
        return baseline, baseline_preview, evidence
    except WorkerError as exc:
        if exc.failure not in RECOVERABLE_PREVIEW_FAILURES:
            raise
        evidence["alternative_error"] = exc.failure.name
        return baseline, baseline_preview, evidence

    measured = alternative["content_inspection"]
    evidence.update(
        alternative_black_intervals_seconds=measured["black_intervals_seconds"],
        alternative_preview_sha256=alternative["sha256"],
        original_visual_changes=baseline_preview["content_inspection"].get("visual_changes", []),
        alternative_visual_changes=measured.get("visual_changes", []),
    )
    improved = (not measured["intervals_capped"] and not measured["possible_clipping"]
                and baseline_black - _black_seconds(alternative) >= 0.25)
    if improved and actor == FRAME_GRID_POLICY:
        evidence["decision"] = "preserve_valid_original_creative_evidence_incomplete"
    elif improved:  # Preserve policy 3 behavior for jobs already submitted.
        evidence["selected_timeline_id"] = candidate_id
        return candidate, alternative, evidence
    return baseline, baseline_preview, evidence


RECOVERABLE_PREVIEW_FAILURES = (WorkerFailure.INVALID_INPUT, WorkerFailure.TASK_FAILED, WorkerFailure.RESOURCE_BLOCKED)


def _master_preview(preview: dict, template_id: str) -> dict | None:
    metrics = preview["content_inspection"]
    measured = metrics.get("integrated_loudness_lufs")
    peak = metrics.get("true_peak_dbtp")
    if measured is None or peak is None:
        return None
    target = -16.0 if template_id in CONTINUITY else -14.0
    gain = round(max(-10.0, min(8.0, target - measured, -1.5 - peak)), 2)
    return {"target_lufs": target, "preview_lufs": measured, "preview_true_peak_dbtp": peak,
            "applied_gain_db": gain, "strategy": "preview_measured_bounded_gain"}


async def run_production(ctx, payload: ProductionPayload) -> dict:
    from .production_runtime import production_runtime

    with production_runtime():
        return await _run_production(ctx, payload)


async def _run_production(ctx, payload: ProductionPayload) -> dict:
    await ctx.report_progress(0.02, "creative_direction")
    assets = [ctx.media_store.get_asset(ctx.project_id, aid) for aid in payload.asset_ids]
    if any(a["sha256"] != payload.source_hashes.get(a["asset_id"]) for a in assets):
        raise WorkerError(WorkerFailure.REVISION_CONFLICT)
    db = ctx.media_store.db
    timeline_id = production_timeline_id(ctx.job_id)
    timelines = TimelineRepository(db)
    try:
        timeline = timelines.get_timeline(ctx.project_id, timeline_id, 1)
    except WorkerError as exc:
        if exc.failure != WorkerFailure.NOT_FOUND:
            raise
        timeline = None
    if payload.program is None and payload.policy_version == AI_AUTONOMOUS_POLICY:
        from .autonomous_bridge import run_autonomous_production

        evidence: dict = {}
        if timeline is None:
            with db.read_connection() as conn:
                rows = conn.execute(
                    "SELECT j.result_json FROM job_dependencies d JOIN jobs j ON j.job_id=d.depends_on_job_id "
                    "WHERE d.job_id=? AND j.project_id=? AND j.task_type='footage_analysis' AND j.status='succeeded'",
                    (ctx.job_id, ctx.project_id),
                ).fetchall()
            for row in rows:
                result = json.loads(row["result_json"])
                report = ctx.analysis_store.get(ctx.project_id, result["analysis_id"])
                if report.source_sha256 != payload.source_hashes.get(report.asset_id):
                    raise WorkerError(WorkerFailure.REVISION_CONFLICT)
                evidence[report.asset_id] = report
            if set(evidence) != {a["asset_id"] for a in assets if a["has_video"] or payload.policy_version in EVIDENCE_POLICIES}:
                raise WorkerError(WorkerFailure.DEPENDENCY_FAILED)
        return await run_autonomous_production(
            ctx,
            timelines,
            payload,
            assets,
            evidence,
            original_timeline_id=timeline_id,
            alternative_timeline_id=finishing_timeline_id(ctx.job_id),
            existing_timeline=timeline,
        )
    if timeline is None:
        with db.read_connection() as conn:
            rows = conn.execute(
                "SELECT j.result_json FROM job_dependencies d JOIN jobs j ON j.job_id=d.depends_on_job_id "
                "WHERE d.job_id=? AND j.project_id=? AND j.task_type='footage_analysis' AND j.status='succeeded'",
                (ctx.job_id, ctx.project_id),
            ).fetchall()
        evidence = {}
        for row in rows:
            result = json.loads(row["result_json"])
            report = ctx.analysis_store.get(ctx.project_id, result["analysis_id"])
            if report.source_sha256 != payload.source_hashes.get(report.asset_id):
                raise WorkerError(WorkerFailure.REVISION_CONFLICT)
            evidence[report.asset_id] = report
        if set(evidence) != {a["asset_id"] for a in assets if a["has_video"] or payload.policy_version in EVIDENCE_POLICIES}:
            raise WorkerError(WorkerFailure.DEPENDENCY_FAILED)

        if payload.program is not None:
            timelines.create_timeline(
                project_id=ctx.project_id, name="Composition program",
                composition=payload.program.composition, timeline_id=timeline_id, actor="provided-program",
            )
            timeline = timelines.get_timeline(ctx.project_id, timeline_id, 1)
        else:
            if payload.policy_version == LEGACY_POLICY:
                plan = direct(payload.intent, assets, evidence, payload.creative_advice)
            else:
                plan = direct_v2(payload.intent, assets, evidence, payload.creative_advice, policy=payload.policy_version)
            timeline = timelines.create_timeline(
                project_id=ctx.project_id, name=TEMPLATE_BY_ID[plan.template_id].name,
                sequence=build_sequence(payload, plan, assets), timeline_id=timeline_id, actor=payload.policy_version,
            )

    async def preview_progress(value: float, stage: str) -> None:
        await ctx.report_progress(0.10 + 0.25 * value, "rendering_preview:" + stage)

    async def refinement_progress(value: float, stage: str) -> None:
        await ctx.report_progress(0.35 + 0.10 * value, "refining_preview:" + stage)

    async def progress(value: float, stage: str) -> None:
        if stage == "checking_export":
            await ctx.report_progress(0.96, stage)
        else:
            start = 0.45 if refinement else 0.35
            await ctx.report_progress(start + (0.94 - start) * value, "rendering:" + stage)

    mode = "preview" if payload.intent.render_quality_preset == "preview" else "final"
    preview = None
    refinement = None
    if payload.program is not None:
        execution = payload.program.execution_record()
        if mode == "final":
            preview = await ctx.media_store.render_timeline(
                replace(ctx, report_progress=preview_progress), timeline_id, revision=1,
                spec_sha256=timeline["spec_sha256"], mode="preview", publish=False, production_execution=execution,
            )
        await ctx.report_progress(0.35, "rendering")
        return await ctx.media_store.render_timeline(
            replace(ctx, report_progress=progress), timeline_id, revision=1, spec_sha256=timeline["spec_sha256"],
            mode=mode, preview_evidence=preview, production_execution=execution,
        )
    if mode == "final":
        simplified_id = production_timeline_id(ctx.job_id, simplified=True)
        try:
            prior_refinement = timelines.get_timeline(ctx.project_id, simplified_id, 1)
        except WorkerError as exc:
            if exc.failure != WorkerFailure.NOT_FOUND:
                raise
            prior_refinement = None
        if prior_refinement is not None:
            timeline_id, timeline = simplified_id, prior_refinement

        await ctx.report_progress(0.10, "rendering_preview")
        preview_ctx = replace(ctx, report_progress=preview_progress)
        try:
            preview = await ctx.media_store.render_timeline(
                preview_ctx, timeline_id, revision=1, spec_sha256=timeline["spec_sha256"],
                mode="preview", publish=False,
            )
        except WorkerError as exc:
            spec = TimelineSpec.model_validate(timeline["spec"])
            has_optional_edit = spec.intro_accent is not None or spec.output.color_look is not None or any(
                clip.transition_in.duration_ms for clip in spec.video_tracks[0].clips
            )
            if prior_refinement is not None or not has_optional_edit or exc.failure not in RECOVERABLE_PREVIEW_FAILURES:
                raise
            timeline_id = simplified_id
            timeline = timelines.create_timeline(
                project_id=ctx.project_id, name=timeline["name"] + " (simplified)",
                sequence=simplified_sequence(spec, exc.failure), timeline_id=timeline_id, actor=payload.policy_version,
            )
            await ctx.report_progress(0.10, "refining_preview")
            preview = await ctx.media_store.render_timeline(
                preview_ctx, timeline_id, revision=1, spec_sha256=timeline["spec_sha256"],
                mode="preview", publish=False,
            )
        else:
            if payload.policy_version in EVIDENCE_POLICIES and prior_refinement is None:
                timeline, preview, refinement = await compare_preview_finishing(
                    replace(ctx, report_progress=refinement_progress),
                    timelines, timeline, preview, payload.policy_version,
                )
                timeline_id = timeline["timeline_id"]
    await ctx.report_progress(0.45 if refinement else 0.35, "rendering")
    mastering = _master_preview(preview, payload.intent.template_id) if preview and payload.policy_version != LEGACY_POLICY else None
    return await ctx.media_store.render_timeline(
        replace(ctx, report_progress=progress), timeline_id, revision=1,
        spec_sha256=timeline["spec_sha256"], mode=mode, preview_evidence=preview, audio_mastering=mastering,
        refinement_evidence=refinement,
    )

