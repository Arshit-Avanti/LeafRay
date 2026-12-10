"""Authoritative bridge connecting LeafRayWorker to the unified multi-engine AI stack."""

from __future__ import annotations

import asyncio
from dataclasses import replace
import hashlib
import json
from math import floor
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from typing import Any

from .errors import WorkerError, WorkerFailure
from .local_files import fingerprint, identity, locked_reader
from .production_program import ProductionAcceptance
from .timeline import (
    AudioClip,
    AudioTrack,
    ClipTransform,
    OutputProfile,
    TIMELINE_SCHEMA_VERSION,
    TRANSITION_KINDS,
    TimelineSpec,
    TransitionSpec,
    VideoClip,
    VideoTrack,
    _stream_duration,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from leafray_stack.autonomous.ai_provider import AIProviderConfig, AIProviderHub  # noqa: E402
from leafray_stack.autonomous.evaluator import apply_bounded_refinement, evaluate_rendered_video  # noqa: E402
from leafray_stack.autonomous.footage_intelligence import analyze_project_footage  # noqa: E402
from leafray_stack.autonomous.multi_engine_executor import execute_autonomous_plan  # noqa: E402
from leafray_stack.autonomous.research_director import plan_creative_production  # noqa: E402
from leafray_stack.autonomous.resource_catalog import ResourceCatalog  # noqa: E402

AI_AUTONOMOUS_POLICY = "ai-autonomous-5"
FPS = 30
_FRAME_MS = 1000 / FPS


def _snap_frames(ms: int, *, minimum: int = 1) -> int:
    return max(minimum, (max(0, int(ms)) * FPS + 500) // 1000)


def _ms_from_frames(frames: int) -> int:
    return round(frames * 1000 / FPS)


def build_ai_hub() -> AIProviderHub:
    """Create the policy-compliant AI provider hub (Antigravity preferred + Gemini 3.8 Flash only)."""
    offline_test = os.environ.get("LEAFRAY_TEST_OFFLINE_AI") == "1"
    return AIProviderHub(
        AIProviderConfig(
            agy_timeout_seconds=125,
            gemini_timeout_seconds=105,
            gemini_max_retries=2,
            max_requests_per_run=14,
            allow_agy_subprocess=not offline_test,
            allow_gemini_api=not offline_test,
        )
    )


def _build_director_prompt(payload) -> str:
    intent = payload.intent
    parts: list[str] = []
    if intent.prompt.strip():
        parts.append(intent.prompt.strip())
    if intent.objective.strip():
        parts.append(f"Objective: {intent.objective.strip()}")
    if intent.audience.strip():
        parts.append(f"Audience: {intent.audience.strip()}")
    if intent.platform.strip():
        parts.append(f"Platform: {intent.platform.strip()}")
    if intent.brand_name.strip():
        parts.append(f"Brand: {intent.brand_name.strip()} (accent {intent.brand_accent_hex})")
    if intent.brand_constraints:
        parts.append("Brand constraints: " + ", ".join(intent.brand_constraints))
    if intent.niche and intent.niche != "General Creator":
        parts.append(f"Niche hint: {intent.niche}" + (f" / {intent.sub_niche}" if intent.sub_niche else ""))
    return "\n".join(parts) or "Use this raw footage and edit the video cleanly."


def _check_not_cancelled(ctx) -> None:
    if ctx.cancel_event.is_set():
        raise WorkerError(WorkerFailure.CANCELLED)


def _verify_asset_hashes(
    db, project_id: str, project_dir: Path, assets: list[dict], source_hashes: dict[str, str], rel_fn
) -> list[dict[str, Any]]:
    verified: list[dict[str, Any]] = []
    with db.read_connection() as conn:
        ident_map = {
            r["asset_id"]: r["file_identity"]
            for r in conn.execute("SELECT asset_id, file_identity FROM media_assets WHERE project_id=?", (project_id,)).fetchall()
        }
    for asset in assets:
        aid = asset["asset_id"]
        rel_path = rel_fn(asset)
        src_path = project_dir / rel_path
        with locked_reader(src_path) as fh:
            if identity(fh) != ident_map.get(aid) or fingerprint(fh) != source_hashes.get(aid):
                raise WorkerError(WorkerFailure.REVISION_CONFLICT)
        verified.append(
            {
                "asset_id": aid,
                "path": str(src_path),
                "asset_kind": asset.get("asset_kind") or ("video" if asset["has_video"] else "audio"),
                "has_video": bool(asset["has_video"]),
                "has_audio": bool(asset["has_audio"]),
                "duration_seconds": float(asset["duration_seconds"]),
                "streams": asset["streams"],
            }
        )
    return verified


async def _materialize_plan_timeline(
    *,
    ctx,
    timelines,
    timeline_id: str,
    tag: str,
    plan,
    intel,
    catalog: ResourceCatalog,
    payload,
    source_assets: list[dict[str, Any]],
    evidence: dict[str, Any],
    mode: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run multi-engine executors, import validated stems, and build an immutable TimelineSpec."""
    exec_dir = ctx.temp_dir / f"exec_{tag}"
    artifacts = await asyncio.to_thread(
        execute_autonomous_plan,
        plan=plan,
        report=intel,
        catalog=catalog,
        work_dir=exec_dir,
        high_res=(mode == "final"),
    )
    _check_not_cancelled(ctx)

    imported_clips: list[tuple[Any, dict[str, Any]]] = []
    for seg in artifacts.prepared_clips:
        rec = await ctx.media_store.import_file(ctx.project_id, seg.rendered_path, internal_stem=True)
        imported_clips.append((seg, rec))
        _check_not_cancelled(ctx)

    if not imported_clips:
        raise WorkerError(WorkerFailure.TASK_FAILED)

    master_rec: dict[str, Any] | None = None
    if artifacts.mastered_audio_path is not None and artifacts.mastered_audio_path.is_file():
        master_rec = await ctx.media_store.import_file(
            ctx.project_id, artifacts.mastered_audio_path, internal_stem=True,
        )

    clips: list[VideoClip] = []
    cursor_ms = 0
    for idx, (seg, rec) in enumerate(imported_clips):
        imported_frames = max(6, floor(float(rec["duration_seconds"]) * FPS) - 1)
        desired_frames = max(6, _snap_frames(seg.duration_ms, minimum=6))
        clip_frames = min(imported_frames, desired_frames)
        duration_ms = _ms_from_frames(clip_frames)

        trans_kind = seg.transition_in if seg.transition_in in TRANSITION_KINDS else "hard_cut"
        trans_frames = _snap_frames(seg.transition_ms, minimum=6) if (idx > 0 and trans_kind != "hard_cut") else 0
        if idx == 0 or trans_kind == "hard_cut" or not clips:
            trans_kind, trans_ms = "hard_cut", 0
        else:
            prev_duration_ms = clips[-1].duration_ms
            trans_ms = _ms_from_frames(trans_frames)
            if trans_ms >= min(duration_ms, prev_duration_ms) - 240:
                trans_kind, trans_ms = "hard_cut", 0

        start_ms = cursor_ms - trans_ms
        clips.append(
            VideoClip(
                clip_id=f"clip-ai-{tag}-{idx}",
                asset_id=rec["asset_id"],
                start_ms=start_ms,
                in_ms=0,
                out_ms=duration_ms,
                muted=True,
                fade_in_ms=0,
                fade_out_ms=0,
                transform=ClipTransform(scale_mode="fill"),
                transition_in=TransitionSpec(kind=trans_kind, duration_ms=trans_ms),
                exposure_correction="none",
                metadata={"role": seg.role, "effects": seg.effects_applied, "source_asset_id": seg.asset_id},
            )
        )
        cursor_ms = start_ms + duration_ms

    total_frames = _snap_frames(cursor_ms, minimum=6)
    # Align total 30fps samples relative to 1024-sample AAC frames so encoder priming never exceeds 33.4ms frame-grid tolerance.
    while total_frames > 12 and (0 < (total_frames * (48000 // FPS)) % 1024 < 512):
        last = clips[-1]
        if last.duration_ms <= _ms_from_frames(7) or (last.transition_in.kind != "hard_cut" and last.duration_ms <= last.transition_in.duration_ms + _ms_from_frames(2)):
            break
        new_dur = _ms_from_frames(_snap_frames(last.duration_ms, minimum=7) - 1)
        clips[-1] = last.model_copy(update={"out_ms": last.in_ms + new_dur})
        cursor_ms = clips[-1].start_ms + clips[-1].duration_ms
        total_frames = _snap_frames(cursor_ms, minimum=6)
    total_ms = _ms_from_frames(total_frames)

    audio_tracks: list[AudioTrack] = []
    preserve_dialog = bool(intel.has_embedded_dialogue_or_audio and plan.audio.preserve_original_audio)
    source_by_id = {a["asset_id"]: a for a in source_assets}
    intel_by_id = {c.asset_id: c for c in intel.clips}

    master_lufs = float((artifacts.audio_lufs_report or {}).get("final_lufs", -70.0))
    has_active_bed = master_rec is not None and master_lufs > -60.0

    source_audio_clips: list[AudioClip] = []
    if preserve_dialog:
        audio_cursor_ms = 0
        for idx, (seg, _rec) in enumerate(imported_clips):
            if idx >= len(plan.shots):
                break
            shot = plan.shots[idx]
            src_asset = source_by_id.get(shot.asset_id)
            if src_asset and src_asset["has_audio"]:
                src_clip = intel_by_id.get(shot.asset_id)
                clip_dur_ms = clips[idx].duration_ms if idx < len(clips) else (shot.out_ms - shot.in_ms)
                max_src_ms = floor(_stream_duration(src_asset, "audio") * 1000) - 40
                in_ms = max(0, min(shot.in_ms, max(0, max_src_ms - 300)))
                out_ms = min(max_src_ms, in_ms + clip_dur_ms)
                if out_ms - in_ms >= 200 and (src_clip is None or src_clip.has_audio):
                    ev = evidence.get(shot.asset_id)
                    rms = getattr(getattr(ev, "audio", None), "rms_dbfs", None)
                    peak = getattr(getattr(ev, "audio", None), "peak_dbfs", None)
                    target_db = -19.0 if has_active_bed else -14.5
                    if rms is not None and rms > -55.0:
                        cap_db = (-2.0 - peak) if peak is not None else 12.0
                        db = max(-10.0, min(14.0, target_db - rms, cap_db))
                        vol = round(min(4.0, 10 ** (db / 20)), 4)
                    else:
                        vol = 0.72
                    fade = min(80, (out_ms - in_ms) // 4)
                    source_audio_clips.append(
                        AudioClip(
                            clip_id=f"clip-ai-{tag}-srca-{idx}",
                            asset_id=shot.asset_id,
                            start_ms=clips[idx].start_ms,
                            in_ms=in_ms,
                            out_ms=out_ms,
                            volume=vol,
                            fade_in_ms=fade,
                            fade_out_ms=fade,
                        )
                    )
            audio_cursor_ms = clips[idx].start_ms + clips[idx].duration_ms if idx < len(clips) else audio_cursor_ms

    bed_clips: list[AudioClip] = []
    if has_active_bed:
        max_audio_ms = floor(float(master_rec["duration_seconds"]) * 1000) - 20
        audio_out_ms = min(total_ms, max_audio_ms)
        if audio_out_ms >= 250:
            bed_clips.append(
                AudioClip(
                    clip_id=f"clip-ai-{tag}-master",
                    asset_id=master_rec["asset_id"],
                    start_ms=0,
                    in_ms=0,
                    out_ms=audio_out_ms,
                    volume=0.58 if source_audio_clips else 1.0,
                    fade_in_ms=0,
                    fade_out_ms=min(120, audio_out_ms // 5),
                )
            )
    audio_tracks.append(AudioTrack(track_id="a1", clips=bed_clips))
    if source_audio_clips:
        audio_tracks.append(AudioTrack(track_id="source-audio", clips=source_audio_clips))

    intent = payload.intent
    profiles = {"preview": ("5M", "128k"), "standard": ("6M", "160k"), "high": ("10M", "192k")}
    v_bitrate, a_bitrate = profiles[intent.render_quality_preset]
    output = OutputProfile(
        aspect_ratio=intent.aspect_ratio,
        fps=FPS,
        video_bitrate=v_bitrate,
        audio_bitrate=a_bitrate,
        prefer_qsv=payload.prefer_qsv,
        audio_finish=False,
        color_look=None,
    )

    prod_meta = {
        "policy_version": AI_AUTONOMOUS_POLICY,
        "template_id": intent.template_id,
        "instruction_source": "brief" if intent.prompt.strip() else "template",
        "niche": plan.niche,
        "sub_niche": plan.sub_niche,
        "concept": plan.creative_concept,
        "narrative_arc": plan.narrative_arc,
        "research_reference_principle": plan.research_reference_principle,
        "director_provider": plan.director_provider,
        "director_model": plan.director_model,
        "ai_reasoning_active": plan.ai_reasoning_active,
        "vision_provider": intel.vision_provider,
        "vision_model": intel.vision_model,
        "engines_executed": artifacts.engines_executed,
        "color_lut": plan.color.lut_filename,
        "audio_lufs": artifacts.audio_lufs_report,
        "audio_license_note": artifacts.audio_license_note,
        "motion_graphics": plan.motion_graphics.model_dump(mode="json"),
        "storyboard": [s.model_dump(mode="json") for s in plan.shots],
    }
    spec = TimelineSpec(
        schema_version=TIMELINE_SCHEMA_VERSION,
        output=output,
        video_tracks=[VideoTrack(track_id="v1", clips=clips)],
        audio_tracks=audio_tracks,
        metadata={"production_plan": prod_meta, "template_id": intent.template_id},
    )
    timeline = timelines.create_timeline(
        project_id=ctx.project_id,
        name=f"AI Director — {plan.niche[:48]}",
        sequence=spec,
        timeline_id=timeline_id,
        actor=AI_AUTONOMOUS_POLICY,
    )
    meta_bundle = {
        "artifacts": artifacts,
        "timeline": timeline,
        "total_ms": total_ms,
    }
    return timeline, meta_bundle


def _build_acceptance_and_eval(
    *,
    mode: str,
    intel,
    plan,
    artifacts,
    eval_report,
    refined_attempted: bool,
    refined_selected: bool,
    cand_a_score: int,
    cand_b_score: int | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    ai_ok = bool(plan.ai_reasoning_active)
    critic_ok = bool(eval_report.ai_artistic_critique_active and eval_report.technical_passed and eval_report.overall_score >= 65)
    acceptance = ProductionAcceptance(
        technical="valid_production" if mode == "final" else "valid_preview",
        intelligence="ai_driven" if ai_ok else "degraded_local",
        creative="passed" if (ai_ok and critic_ok) else "pending",
    ).model_dump(mode="json")
    creative_eval = {
        "state": "evaluated" if eval_report.ai_artistic_critique_active else "incomplete",
        "overall_score": eval_report.overall_score,
        "evaluator_provider": eval_report.evaluator_provider,
        "critique_summary": eval_report.critique_summary,
        "weaknesses": eval_report.weaknesses,
        "recommended_refinement": eval_report.recommended_refinement,
        "refinement_attempted": refined_attempted,
        "refinement_selected": refined_selected,
        "candidate_scores": {"original": cand_a_score, **({"refined": cand_b_score} if cand_b_score is not None else {})},
        "niche": plan.niche,
        "sub_niche": plan.sub_niche,
        "vision_provider": f"{intel.vision_provider} ({intel.vision_model})",
        "director_provider": f"{plan.director_provider} ({plan.director_model})",
        "engines_executed": artifacts.engines_executed,
        "audio_license_note": artifacts.audio_license_note,
        "evidence": [
            "technical_render_inspection",
            "rendered_visual_change_times",
            *(["multimodal_contact_sheet_critique"] if eval_report.ai_artistic_critique_active else []),
        ],
        "missing": [] if eval_report.ai_artistic_critique_active else ["multimodal_creative_review"],
    }
    return acceptance, creative_eval


async def _recover_existing_timeline(
    ctx,
    payload,
    existing_timeline: dict[str, Any],
    *,
    ai_hub: AIProviderHub,
    mode: str,
) -> dict[str, Any]:
    """Resume evaluation and final publish when an autonomous timeline already exists on job retry."""
    prod_meta = ((existing_timeline.get("spec") or {}).get("metadata") or {}).get("production_plan") or {}
    mg = prod_meta.get("motion_graphics") or {}
    recovered_plan = SimpleNamespace(
        niche=prod_meta.get("niche", "General Video"),
        sub_niche=prod_meta.get("sub_niche", "Commercial"),
        creative_concept=prod_meta.get("concept", "Recovered autonomous production"),
        director_provider=prod_meta.get("director_provider", "unknown"),
        director_model=prod_meta.get("director_model", "unknown"),
        ai_reasoning_active=bool(prod_meta.get("ai_reasoning_active", False)),
        motion_graphics=SimpleNamespace(
            safe_zone=mg.get("safe_zone", "bottom-left"),
            headline=mg.get("headline", "LeafRay"),
        ),
        audio=SimpleNamespace(target_lufs=-14.0),
    )
    recovered_intel = SimpleNamespace(
        vision_provider=prod_meta.get("vision_provider", "unknown"),
        vision_model=prod_meta.get("vision_model", "unknown"),
    )
    recovered_artifacts = SimpleNamespace(
        engines_executed=list(prod_meta.get("engines_executed") or []),
        audio_license_note=prod_meta.get("audio_license_note", "local"),
        audio_lufs_report=prod_meta.get("audio_lufs") or {},
    )

    async def preview_progress(value: float, stage: str) -> None:
        await ctx.report_progress(0.45 + 0.14 * value, "rendering_preview:" + stage)

    preview_a = await ctx.media_store.render_timeline(
        replace(ctx, report_progress=preview_progress),
        existing_timeline["timeline_id"],
        revision=1,
        spec_sha256=existing_timeline["spec_sha256"],
        mode="preview",
        publish=False,
        return_staged_path=True,
    )
    staged_a = Path(preview_a.pop("staged_path"))
    _check_not_cancelled(ctx)

    await ctx.report_progress(0.62, "evaluating_creative_output")
    eval_a = await asyncio.to_thread(
        evaluate_rendered_video,
        video_path=staged_a,
        plan=recovered_plan,
        work_dir=ctx.temp_dir / "eval_a",
        ai_hub=ai_hub,
    )
    _check_not_cancelled(ctx)

    acceptance, creative_eval = _build_acceptance_and_eval(
        mode=mode,
        intel=recovered_intel,
        plan=recovered_plan,
        artifacts=recovered_artifacts,
        eval_report=eval_a,
        refined_attempted=False,
        refined_selected=False,
        cand_a_score=eval_a.overall_score,
        cand_b_score=None,
    )
    master_rep = recovered_artifacts.audio_lufs_report
    audio_mastering = (
        {
            "strategy": "pyloudnorm_r128_librosa_beats",
            "target_lufs": -14.0,
            "final_lufs": master_rep.get("final_lufs"),
            "peak_dbtp": master_rep.get("peak_dbtp"),
            "applied_gain_db": 0.0,
            "license": recovered_artifacts.audio_license_note,
        }
        if master_rep
        else None
    )

    async def final_progress(value: float, stage: str) -> None:
        if stage == "checking_export":
            await ctx.report_progress(0.96, stage)
        else:
            await ctx.report_progress(0.80 + 0.14 * value, "rendering:" + stage)

    await ctx.report_progress(0.80, "rendering")
    return await ctx.media_store.render_timeline(
        replace(ctx, report_progress=final_progress),
        existing_timeline["timeline_id"],
        revision=1,
        spec_sha256=existing_timeline["spec_sha256"],
        mode=mode,
        publish=True,
        preview_evidence=preview_a if mode == "final" else None,
        audio_mastering=audio_mastering,
        refinement_evidence=None,
        ai_acceptance=acceptance,
        ai_creative_evaluation=creative_eval,
    )


async def run_autonomous_production(
    ctx,
    timelines,
    payload,
    assets: list[dict],
    evidence: dict,
    *,
    original_timeline_id: str,
    alternative_timeline_id: str,
    existing_timeline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute end-to-end multimodal intelligence, multi-engine execution, evaluation & re-edit."""
    t0 = time.monotonic()
    ai_hub = build_ai_hub()
    mode = "preview" if payload.intent.render_quality_preset == "preview" else "final"
    if existing_timeline is not None:
        return await _recover_existing_timeline(
            ctx,
            payload,
            existing_timeline,
            ai_hub=ai_hub,
            mode=mode,
        )

    project_dir = ctx.media_store.project(ctx.project_id)
    verified_inputs = await asyncio.to_thread(
        _verify_asset_hashes,
        ctx.media_store.db,
        ctx.project_id,
        project_dir,
        assets,
        payload.source_hashes,
        ctx.media_store._asset_relative_path,
    )
    _check_not_cancelled(ctx)

    prompt_text = _build_director_prompt(payload)

    await ctx.report_progress(0.08, "footage_analysis:ai_vision")
    intel = await asyncio.to_thread(
        analyze_project_footage,
        assets=verified_inputs,
        scratch_dir=ctx.temp_dir / "intel_scratch",
        ai_hub=ai_hub,
        user_prompt=prompt_text,
    )
    _check_not_cancelled(ctx)

    await ctx.report_progress(0.22, "planning_production")
    catalog = ResourceCatalog(cache_dir=ctx.temp_dir / "acquired")
    plan_a = await asyncio.to_thread(
        plan_creative_production,
        report=intel,
        catalog=catalog,
        ai_hub=ai_hub,
        aspect_ratio=payload.intent.aspect_ratio,
        template_id=payload.intent.template_id,
        user_prompt=prompt_text,
        target_duration_s=payload.intent.target_duration_seconds,
    )
    _check_not_cancelled(ctx)

    await ctx.report_progress(0.36, "rendering_preview:multi_engine")
    tl_a, bundle_a = await _materialize_plan_timeline(
        ctx=ctx,
        timelines=timelines,
        timeline_id=original_timeline_id,
        tag="cand_a",
        plan=plan_a,
        intel=intel,
        catalog=catalog,
        payload=payload,
        source_assets=verified_inputs,
        evidence=evidence,
        mode=mode,
    )

    async def preview_progress(value: float, stage: str) -> None:
        await ctx.report_progress(0.45 + 0.14 * value, "rendering_preview:" + stage)

    preview_a = await ctx.media_store.render_timeline(
        replace(ctx, report_progress=preview_progress),
        original_timeline_id,
        revision=1,
        spec_sha256=tl_a["spec_sha256"],
        mode="preview",
        publish=False,
        return_staged_path=True,
    )
    staged_a = Path(preview_a.pop("staged_path"))
    _check_not_cancelled(ctx)

    await ctx.report_progress(0.62, "evaluating_creative_output")
    eval_a = await asyncio.to_thread(
        evaluate_rendered_video,
        video_path=staged_a,
        plan=plan_a,
        work_dir=ctx.temp_dir / "eval_a",
        ai_hub=ai_hub,
    )
    _check_not_cancelled(ctx)

    selected_tl = tl_a
    selected_plan = plan_a
    selected_bundle = bundle_a
    selected_eval = eval_a
    selected_preview = preview_a
    refinement_evidence: dict[str, Any] | None = None
    refined_attempted = False
    refined_selected = False
    cand_b_score: int | None = None

    plan_b, should_refine = apply_bounded_refinement(plan_a, eval_a)
    if should_refine and (time.monotonic() - t0) < 280.0:
        refined_attempted = True
        await ctx.report_progress(0.68, "refining_preview:re_edit")
        try:
            tl_b, bundle_b = await _materialize_plan_timeline(
                ctx=ctx,
                timelines=timelines,
                timeline_id=alternative_timeline_id,
                tag="cand_b",
                plan=plan_b,
                intel=intel,
                catalog=catalog,
                payload=payload,
                source_assets=verified_inputs,
                evidence=evidence,
                mode=mode,
            )
            preview_b = await ctx.media_store.render_timeline(
                replace(ctx, report_progress=preview_progress),
                alternative_timeline_id,
                revision=1,
                spec_sha256=tl_b["spec_sha256"],
                mode="preview",
                publish=False,
                return_staged_path=True,
            )
            staged_b = Path(preview_b.pop("staged_path"))
            eval_b = await asyncio.to_thread(
                evaluate_rendered_video,
                video_path=staged_b,
                plan=plan_b,
                work_dir=ctx.temp_dir / "eval_b",
                ai_hub=ai_hub if (time.monotonic() - t0) < 380.0 and ai_hub.requests_remaining > 0 else None,
            )
            cand_b_score = eval_b.overall_score
            # Accept Candidate B strictly when it is technically valid and avoids regressions.
            no_regression = (
                eval_b.technical_passed
                and eval_b.black_frames_fraction <= eval_a.black_frames_fraction + 0.01
                and eval_b.frozen_gaps_count <= eval_a.frozen_gaps_count + 1
            )
            measurably_better = (
                (not eval_a.technical_passed and eval_b.technical_passed)
                or eval_b.overall_score > eval_a.overall_score
                or (eval_b.overall_score == eval_a.overall_score and eval_b.black_frames_fraction < eval_a.black_frames_fraction)
            )
            if no_regression and measurably_better:
                refined_selected = True
                selected_tl = tl_b
                selected_plan = plan_b
                selected_bundle = bundle_b
                selected_eval = eval_b
                selected_preview = preview_b
                decision = "selected_refined_reedit"
            else:
                decision = "preserved_original_no_improvement"

            refinement_evidence = {
                "original_timeline_id": original_timeline_id,
                "alternative_timeline_id": alternative_timeline_id,
                "selected_timeline_id": selected_tl["timeline_id"],
                "original_preview_sha256": preview_a["sha256"],
                "alternative_preview_sha256": preview_b["sha256"],
                "decision": decision,
                "refinement_trigger": eval_a.recommended_refinement,
                "scores": {"original": eval_a.overall_score, "refined": eval_b.overall_score},
            }
        except WorkerError:
            refinement_evidence = None

    await ctx.report_progress(0.80, "rendering")

    async def final_progress(value: float, stage: str) -> None:
        if stage == "checking_export":
            await ctx.report_progress(0.96, stage)
        else:
            await ctx.report_progress(0.80 + 0.14 * value, "rendering:" + stage)

    acceptance, creative_eval = _build_acceptance_and_eval(
        mode=mode,
        intel=intel,
        plan=selected_plan,
        artifacts=selected_bundle["artifacts"],
        eval_report=selected_eval,
        refined_attempted=refined_attempted,
        refined_selected=refined_selected,
        cand_a_score=eval_a.overall_score,
        cand_b_score=cand_b_score,
    )
    master_rep = selected_bundle["artifacts"].audio_lufs_report or {}
    audio_mastering = (
        {
            "strategy": "pyloudnorm_r128_librosa_beats",
            "target_lufs": selected_plan.audio.target_lufs,
            "final_lufs": master_rep.get("final_lufs"),
            "peak_dbtp": master_rep.get("peak_dbtp"),
            "applied_gain_db": 0.0,
            "license": selected_bundle["artifacts"].audio_license_note,
        }
        if master_rep
        else None
    )

    return await ctx.media_store.render_timeline(
        replace(ctx, report_progress=final_progress),
        selected_tl["timeline_id"],
        revision=1,
        spec_sha256=selected_tl["spec_sha256"],
        mode=mode,
        publish=True,
        preview_evidence=selected_preview if mode == "final" else None,
        audio_mastering=audio_mastering,
        refinement_evidence=refinement_evidence,
        ai_acceptance=acceptance,
        ai_creative_evaluation=creative_eval,
    )
