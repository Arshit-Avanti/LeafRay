"""Durable local production graph and versioned editorial decisions."""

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
from .timeline import (
    AudioClip, AudioTrack, ClipTransform, OutputProfile, TimelineRepository, TimelineSpec,
    TransitionSpec, VideoClip, VideoTrack, _stream_duration,
)

PRODUCTION_TASK = "production_render"
LEGACY_POLICY = "local-director-1"
POLICY_VERSION = "local-director-2"
DirectorPolicy = Literal["local-director-1", "local-director-2"]
MAX_ASSETS = 8

# Chronology-sensitive formats preserve the supplied asset order and continuous source excerpts.
CONTINUITY = frozenset({"podcast", "educational", "documentary", "personal-branding"})
MOTION = frozenset({"viral-shorts", "high-energy-motion", "restaurant-food"})
DISSOLVES = frozenset({"cinematic", "commercial-ads", "restaurant-food"})


class ProductionModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class ProductionRequest(ProductionModel):
    asset_ids: list[AssetId] = Field(min_length=1, max_length=MAX_ASSETS)
    intent: CreativeIntent
    prefer_qsv: bool = True
    creative_advice: CreativeAdvice | None = None

    @model_validator(mode="after")
    def validate_selection(self):
        if len(set(self.asset_ids)) != len(self.asset_ids) or self.intent.template_id not in TEMPLATE_BY_ID:
            raise ValueError("invalid production selection")
        return self


class ProductionPayload(ProductionRequest):
    source_hashes: dict[AssetId, str]
    policy_version: DirectorPolicy = LEGACY_POLICY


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


class EditorialPlan(ProductionModel):
    policy_version: DirectorPolicy = LEGACY_POLICY
    template_id: str
    concept: str
    creative_advice: CreativeAdvice
    instruction_source: Literal["template", "brief", "manual_advice", "brief_and_manual_advice"]
    storyboard: list[EditDecision] = Field(min_length=1, max_length=MAX_EXCERPTS)
    limitations: list[str]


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
        audio_only = [row for row in selected.values() if row["has_audio"] and not row["has_video"]]
        if not visuals or len(audio_only) > 1:
            raise WorkerError(WorkerFailure.INVALID_INPUT)

        analysis_ids = [
            scheduler.submit_job(
                _connection=conn, project_id=project_id, task_type="footage_analysis",
                payload={"asset_id": aid}, idempotency_key=f"{key}:{index}",
                timeout_seconds=160.0, max_attempts=2,
            )["job_id"]
            for index, aid in enumerate(visuals)
        ]
        prior = conn.execute(
            "SELECT j.payload_json FROM idempotency_records i JOIN jobs j USING(job_id) "
            "WHERE i.project_id=? AND i.idempotency_key=? AND j.task_type=?",
            (project_id, key, PRODUCTION_TASK),
        ).fetchone()
        version = json.loads(prior["payload_json"]).get("policy_version", LEGACY_POLICY) if prior else POLICY_VERSION
        payload = ProductionPayload(
            **request.model_dump(), source_hashes={aid: row["sha256"] for aid, row in selected.items()},
            policy_version=version,
        )
        return scheduler.submit_job(
            _connection=conn, project_id=project_id, task_type=PRODUCTION_TASK,
            payload=payload.model_dump(mode="json"), idempotency_key=key, depends_on=analysis_ids,
            timeout_seconds=300.0, max_attempts=2,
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
    analysis_progress = sum(j["progress"] for j in prerequisites) / len(prerequisites)
    stage = event["message"].split(":", 1)[0] if event and job["status"] == "running" else None
    if job["status"] == "succeeded":
        stage = "delivery"
    elif job["status"] in ("failed", "cancelled", "interrupted"):
        stage = job["status"]
    elif stage is None:
        stage = "footage_analysis" if analysis_progress < 1 else "waiting_for_render"
    return {
        "job": job, "stage": stage, "progress": 0.45 * analysis_progress + 0.55 * job["progress"],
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
            source_in_ms=excerpt.first_ms, source_out_ms=excerpt.first_ms + duration, transition_ms=transition,
            framing=framing, exposure=exposure, reason=excerpt.reason, audio_gain=audio_gain(report),
            narrative_position="opening" if index == 0 else "close" if index == len(selected) - 1 else "development",
            transition_basis="similar_luminance_and_low_motion" if transition else "direct_cut",
        ))
        previous_shot = shot
    return EditorialPlan(
        policy_version=POLICY_VERSION, template_id=template.template_id, concept=template.tagline,
        creative_advice=advice, instruction_source=instruction_source, storyboard=decisions,
        limitations=list(_LIMITATIONS),
    )


def build_sequence(payload: ProductionPayload, plan: EditorialPlan, assets: list[dict]) -> TimelineSpec:
    intent = payload.intent
    profiles = {"preview": ("5M", "128k"), "standard": ("5M", "128k"), "high": ("10M", "192k")}
    video_bitrate, audio_bitrate = profiles[intent.render_quality_preset]
    selected = {decision.asset_id for decision in plan.storyboard}
    look = (
        RESTAURANT_LOOK if plan.policy_version == POLICY_VERSION and intent.template_id == "restaurant-food"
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
    return TimelineSpec(
        output=output, video_tracks=[VideoTrack(track_id="v1", clips=clips)],
        audio_tracks=[AudioTrack(track_id="a1", clips=audio)],
        intro_accent=(
            intent.brand_accent_hex[1:] if cursor >= 1400
            and (plan.policy_version == LEGACY_POLICY or intent.brand_name.strip())
            and intent.template_id in ("viral-shorts", "high-energy-motion", "commercial-ads") else None
        ),
        metadata={"production_plan": plan.model_dump(mode="json"), "template_id": intent.template_id},
    )


def production_timeline_id(job_id: str, *, simplified: bool = False) -> str:
    identifier = sha256(f"{job_id}:simplified".encode()).hexdigest()[:16] if simplified else job_id.removeprefix("job-")
    return f"tl-{identifier}"


def simplified_sequence(spec: TimelineSpec, reason: WorkerFailure) -> TimelineSpec:
    data = spec.model_dump(mode="json")
    data["intro_accent"] = None
    strategy = "hard_cuts_without_intro_accent_or_grade" if spec.output.color_look else "hard_cuts_without_intro_accent"
    data["output"]["color_look"] = None
    data["metadata"]["preview_refinement"] = {"reason": reason.name, "strategy": strategy}
    cursor = 0
    for clip, decision in zip(data["video_tracks"][0]["clips"], data["metadata"]["production_plan"]["storyboard"], strict=True):
        clip["start_ms"] = cursor
        clip["transition_in"] = {"kind": "hard_cut", "duration_ms": 0}
        decision["transition_ms"] = 0
        cursor += clip["out_ms"] - clip["in_ms"]
    return TimelineSpec.model_validate(data)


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
        if set(evidence) != {a["asset_id"] for a in assets if a["has_video"]}:
            raise WorkerError(WorkerFailure.DEPENDENCY_FAILED)

        director = direct if payload.policy_version == LEGACY_POLICY else direct_v2
        plan = director(payload.intent, assets, evidence, payload.creative_advice)
        timeline = timelines.create_timeline(
            project_id=ctx.project_id, name=TEMPLATE_BY_ID[plan.template_id].name,
            sequence=build_sequence(payload, plan, assets), timeline_id=timeline_id, actor=payload.policy_version,
        )

    async def preview_progress(value: float, stage: str) -> None:
        await ctx.report_progress(0.10 + 0.25 * value, "rendering_preview:" + stage)

    async def progress(value: float, stage: str) -> None:
        if stage == "checking_export":
            await ctx.report_progress(0.96, stage)
        else:
            await ctx.report_progress(0.35 + 0.59 * value, "rendering:" + stage)

    mode = "preview" if payload.intent.render_quality_preset == "preview" else "final"
    preview = None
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
            if prior_refinement is not None or not has_optional_edit or exc.failure not in (
                WorkerFailure.INVALID_INPUT, WorkerFailure.TASK_FAILED, WorkerFailure.RESOURCE_BLOCKED
            ):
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
    await ctx.report_progress(0.35, "rendering")
    mastering = _master_preview(preview, payload.intent.template_id) if preview and payload.policy_version == POLICY_VERSION else None
    return await ctx.media_store.render_timeline(
        replace(ctx, report_progress=progress), timeline_id, revision=1,
        spec_sha256=timeline["spec_sha256"], mode=mode, preview_evidence=preview, audio_mastering=mastering,
    )

