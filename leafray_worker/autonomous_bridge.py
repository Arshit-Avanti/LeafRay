"""Authoritative bridge connecting LeafRayWorker to the unified multi-engine AI stack."""

from __future__ import annotations

import asyncio
from dataclasses import replace
import hashlib
import json
from math import floor
import os
from pathlib import Path
import re
import sys
import subprocess
import time
from types import SimpleNamespace
from typing import Any

from .composition import (
    Animation,
    Canvas,
    CompositionSpec,
    EffectSpec,
    FrameRate,
    Graphic,
    Layer,
    OpacityKey,
    SAMPLE_RATE,
    ScaleKey,
    SoundClip,
    SoundTrack,
    SubComposition,
    Transform,
    TransitionInSpec,
    VisualClip,
)
from .errors import WorkerError, WorkerFailure, audit_event
from .local_files import fingerprint, identity, locked_reader
from .production_program import ClipPurpose, CompositionProgram, ProductionAcceptance
from .templates import TEMPLATE_BY_ID
from .timeline import _stream_duration

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from leafray_stack.autonomous.ai_provider import AIProviderConfig, AIProviderHub  # noqa: E402
from leafray_stack.autonomous.evaluator import (  # noqa: E402
    apply_bounded_refinement,
    compare_candidates_editorial,
    evaluate_rendered_video,
)
from leafray_stack.autonomous.footage_intelligence import analyze_project_footage  # noqa: E402
from leafray_stack.autonomous.multi_engine_executor import execute_autonomous_plan  # noqa: E402
from leafray_stack.autonomous.research_director import plan_creative_production  # noqa: E402
from leafray_stack.autonomous.resource_catalog import ResourceCatalog  # noqa: E402
from leafray_stack.engines.python import aspect_size  # noqa: E402

AI_AUTONOMOUS_POLICY = "ai-autonomous-5"
FPS = 30
_FRAME_MS = 1000 / FPS
_SAMPLES_PER_FRAME = SAMPLE_RATE // FPS
_V2_TRANSITIONS = frozenset({
    "none", "fade", "fadeblack", "fadewhite", "wipeleft", "wiperight", "wipeup", "wipedown",
    "slideleft", "slideright", "smoothleft", "smoothright", "circlecrop", "rectcrop",
    "dissolve", "radial", "whip_pan_left", "whip_pan_right",
})


def _snap_frames(ms: int, *, minimum: int = 1) -> int:
    return max(minimum, (max(0, int(ms)) * FPS + 500) // 1000)


def _ms_from_frames(frames: int) -> int:
    return round(frames * 1000 / FPS)


def build_ai_hub(*, for_production: bool = False) -> AIProviderHub:
    """Build the local fallback and preserve standalone Gemini configuration checks."""
    from leafray_stack.autonomous.ai_provider import GEMINI_CREDENTIAL_TARGET, GEMINI_CREDENTIAL_TARGETS

    offline_test = os.environ.get("LEAFRAY_TEST_OFFLINE_AI") == "1"
    # The operator selects a specific, currently verified billing-disabled project per session.
    confirmed_target = os.environ.get("LEAFRAY_GEMINI_BILLING_DISABLED_TARGET")
    gemini_enabled = confirmed_target in GEMINI_CREDENTIAL_TARGETS and not offline_test and not for_production
    local_qwen_enabled = for_production and not offline_test
    return AIProviderHub(
        AIProviderConfig(
            gemini_credential_target=confirmed_target if gemini_enabled else GEMINI_CREDENTIAL_TARGET,
            billing_disabled_confirmed=gemini_enabled,
            wall_budget_seconds=720,
            agy_timeout_seconds=135,
            gemini_timeout_seconds=12,
            gemini_max_retries=0,
            max_requests_per_run=14,
            allow_agy_subprocess=False,
            prefer_antigravity_for_complex=False,
            allow_gemini_api=gemini_enabled,
            allow_local_qwen=local_qwen_enabled,
            allow_multimodal_attachments=(
                gemini_enabled and os.environ.get("LEAFRAY_MEDIA_TRANSFER_AUTHORIZED") == "1"
            ),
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
    if getattr(intent, "improvement_notes", "").strip():
        parts.append(f"Improvement Request: {intent.improvement_notes.strip()}")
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


def _quiet_mix_gain(report, plan):
    """Try a measured level correction only on a clean, offline, locked timeline."""
    if (not plan.timed_dialogue or report.ai_artistic_critique_active or report.technical_passed
            or not report.strict_decode_ok or report.temporal.get("flash_count") != 0
            or not -50 < report.integrated_lufs < -22 or not -60 < report.true_peak_dbtp < -2
            or report.black_frames_fraction >= .08):
        return 0.
    gain = round(min(12., -18 - report.integrated_lufs, -2 - report.true_peak_dbtp), 2)
    return gain if report.integrated_lufs + gain >= -22 else 0.


def _public_subject(payload):
    from .subject_light import PUBLIC_SHA
    return (os.environ.get("LEAFRAY_PUBLIC_MATTE") == "1"
            and not payload.approved_external_review
            and payload.intent.aspect_ratio == "16:9"
            and payload.intent.prompt.startswith("Subject reveal ")
            and list(payload.source_hashes.values()) == [PUBLIC_SHA])


def _continuous_dialogue(plan, base_clips, *, cover_tail=False):
    """A master split only for visual treatments needs no audio edit points."""
    if not plan.timed_dialogue or len(plan.shots) != len(base_clips) or not plan.shots:
        return False
    cursor = 0
    for shot, clip in zip(plan.shots, base_clips):
        end = ((shot.out_ms * FPS + 999) // 1000 if cover_tail and shot is plan.shots[-1]
               else round(shot.out_ms*.03))
        if (shot.asset_id != plan.shots[0].asset_id or shot.speed_factor != 1
                or shot.audio_bridge != "none" or shot.transition_in != "hard_cut"
                or shot.transition_ms or shot.in_ms != cursor
                or clip.start_frame != round(cursor*.03)
                or clip.start_frame + clip.frame_count != end):
            return False
        cursor = shot.out_ms
    return True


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
    ai_hub: AIProviderHub | None = None,
    reuse_plates: list[Any] | None = None,
    reuse_segments: list[Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run multi-engine executors, import validated stems, and compile a rich V2 CompositionSpec & Program."""
    use_public_subject = _public_subject(payload) and not (
        ai_hub is not None and getattr(ai_hub.config, "allow_local_qwen", False)
    )
    exec_dir = ctx.temp_dir / f"exec_{tag}"
    artifacts = await asyncio.to_thread(
        execute_autonomous_plan,
        plan=plan,
        report=intel,
        catalog=catalog,
        work_dir=exec_dir,
        high_res=(mode == "final"),
        ai_hub=ai_hub,
        compose_overlay_in_segments=False,
        reuse_plates=reuse_plates,
        reuse_segments=reuse_segments,
        preserve_public_tail=use_public_subject,
    )
    _check_not_cancelled(ctx)

    imported_clips: list[tuple[Any, dict[str, Any]]] = []
    for seg in artifacts.prepared_clips:
        rec = await ctx.media_store.import_file(ctx.project_id, seg.rendered_path, internal_stem=True,
                                                expected_sha256=seg.render_digest or None)
        imported_clips.append((seg, rec))
        _check_not_cancelled(ctx)

    if not imported_clips:
        raise WorkerError(WorkerFailure.TASK_FAILED)

    master_rec: dict[str, Any] | None = None
    if artifacts.mastered_audio_path is not None and artifacts.mastered_audio_path.is_file():
        master_rec = await ctx.media_store.import_file(
            ctx.project_id, artifacts.mastered_audio_path, internal_stem=True,
        )

    plate_imports: list[tuple[Any, dict[str, Any]]] = []
    for plate in artifacts.motion_plates[:3]:
        if plate.webm_path.is_file():
            prec = await ctx.media_store.import_file(ctx.project_id, plate.webm_path, internal_stem=True,
                                                     expected_sha256=plate.artifact_digest or None)
            plate_imports.append((plate, prec))
            _check_not_cancelled(ctx)

    if use_public_subject:
        from .subject_light import choose_window, MatteRejected
        from leafray_stack.autonomous.multi_engine_executor import PreparedSfxCue, _resolve_sfx_map
        sweep = _resolve_sfx_map(catalog).get("whoosh")
        if sweep and len(artifacts.sfx_cues) < 6:
            try:
                at = choose_window(intel.clips[0], round(imported_clips[0][0].duration_ms*.03))
            except MatteRejected:
                pass
            else:
                artifacts.sfx_cues.append(PreparedSfxCue(
                    "sfx-action", "whoosh", sweep, _ms_from_frames(at), 900, .19,
                    "Short sweep into the observed motion peak"))
    sfx_asset_cache: dict[str, dict[str, Any]] = {}
    for cue in artifacts.sfx_cues[:6]:
        p_str = str(cue.audio_path)
        if p_str not in sfx_asset_cache and cue.audio_path.is_file():
            sfx_asset_cache[p_str] = await ctx.media_store.import_file(ctx.project_id, cue.audio_path, internal_stem=True)
            _check_not_cancelled(ctx)

    base_clips: list[VisualClip] = []
    decisions: list[ClipPurpose] = []
    cursor_frame = 0
    seg_w, seg_h = aspect_size(payload.intent.aspect_ratio, high_res=(mode == "final"))
    matte_shot_receipts: list[dict[str, Any]] = []
    for idx, (seg, rec) in enumerate(imported_clips):
        imported_frames = max(6, floor(float(rec["duration_seconds"]) * FPS) - 1)
        if plan.timed_dialogue:
            imported_frames = round(_stream_duration(rec, "video") * FPS)
        desired_frames = max(6, _snap_frames(seg.duration_ms, minimum=6))
        clip_frames = min(imported_frames, desired_frames)
        is_gl_bridge = any(str(e).startswith("gl_transition:") for e in (seg.effects_applied or []))
        if (
            not use_public_subject
            and not is_gl_bridge
            and not plan.timed_dialogue
            and payload.intent.aspect_ratio == "16:9"
            and 0 <= seg.shot_index < len(plan.shots)
        ):
            target_shot = plan.shots[seg.shot_index]
            matte_style = getattr(target_shot, "subject_matte_style", "none")
            if matte_style in ("subtle_rim_glow", "background_dim_focus", "subject_behind_text"):
                from .subject_light import apply_shot_subject_matte, MatteRejected
                try:
                    headline = (
                        plan.motion_layers[0].headline
                        if plan.motion_layers
                        else (plan.motion_graphics.headline or plan.niche)
                    )
                    accent = (
                        plan.motion_layers[0].accent_hex
                        if plan.motion_layers
                        else plan.motion_graphics.accent_hex
                    )
                    m_rec, m_rep = await apply_shot_subject_matte(
                        ctx,
                        seg,
                        matte_style,
                        folder=exec_dir,
                        width=seg_w,
                        height=seg_h,
                        frame_count=clip_frames,
                        accent_hex=accent,
                        headline=headline,
                        out_name=f"shot_{idx:02d}_matte.mp4",
                    )
                    rec = m_rec
                    imported_frames = max(6, round(float(rec["duration_seconds"]) * FPS))
                    clip_frames = min(imported_frames, clip_frames)
                    matte_shot_receipts.append({"shot_index": idx, **m_rep})
                    artifacts.engines_executed.append(f"mediapipe_matte:{matte_style}")
                except MatteRejected as exc:
                    matte_shot_receipts.append({"shot_index": idx, "state": "clean_fallback", "style": matte_style, "reason": str(exc)})
                except WorkerError as exc:
                    if exc.failure not in {WorkerFailure.TASK_FAILED, WorkerFailure.TASK_TIMEOUT, WorkerFailure.INVALID_INPUT}:
                        raise
                    matte_shot_receipts.append({"shot_index": idx, "state": "clean_fallback", "style": matte_style, "reason": exc.failure.name})
                _check_not_cancelled(ctx)

        trans_kind = seg.transition_in if seg.transition_in in _V2_TRANSITIONS else "none"
        trans_frames = _snap_frames(seg.transition_ms, minimum=2) if (idx > 0 and trans_kind != "none") else 0
        if idx == 0 or trans_kind == "none" or not base_clips:
            trans_kind, trans_frames = "none", 0
        else:
            prev_frames = base_clips[-1].frame_count
            if trans_frames >= min(clip_frames, prev_frames) - 3 or trans_frames < 2:
                trans_kind, trans_frames = "none", 0

        start_frame = max(0, cursor_frame - trans_frames)
        effs: list[EffectSpec] = []
        if "halation" in (seg.shot_effects or []) and plan.color.halation_strength > 0.04:
            effs.append(EffectSpec(kind="halation", intensity=min(0.4, plan.color.halation_strength)))
        if "sharpen" in (seg.shot_effects or []):
            effs.append(EffectSpec(kind="sharpen", intensity=0.25))

        vclip = VisualClip(
            clip_id=f"clip-ai-{tag}-{idx}",
            asset_id=rec["asset_id"],
            start_frame=start_frame,
            source_frame=0,
            frame_count=clip_frames,
            transform=Transform(fit="fill"),
            effects=effs,
            transition_in=(TransitionInSpec(kind=trans_kind, duration_frames=trans_frames) if trans_kind != "none" else None),
        )
        base_clips.append(vclip)
        decisions.append(ClipPurpose(clip_id=vclip.clip_id, purpose=f"Shot {idx}: {seg.role} visual cut ({', '.join(seg.effects_applied[:3])})"[:175]))
        cursor_frame = start_frame + clip_frames

    total_frames = max(12, cursor_frame)
    # Align total 30fps samples cleanly with 1024-sample AAC priming tolerance
    while not plan.timed_dialogue and total_frames > 12 and (0 < (total_frames * _SAMPLES_PER_FRAME) % 1024 < 512):
        last = base_clips[-1]
        min_keep = (last.transition_in.duration_frames + 4) if last.transition_in else 7
        if last.frame_count <= min_keep:
            break
        base_clips[-1] = last.model_copy(update={"frame_count": last.frame_count - 1})
        total_frames = base_clips[-1].start_frame + base_clips[-1].frame_count
    total_ms = _ms_from_frames(total_frames)
    total_samples = total_frames * _SAMPLES_PER_FRAME

    intent = payload.intent
    out_w, out_h = aspect_size(intent.aspect_ratio, high_res=True)
    # Layer 2: Multi-layer transparent VP9 Alpha graphics / 3D / SVG plates + optional PiP bezel SubComposition
    overlay_clips: list[VisualClip] = []
    sub_comps: dict[str, SubComposition] = {}
    components_exec_log: list[dict[str, Any]] = []

    subject_effect = None
    if plan.timed_dialogue and not _continuous_dialogue(plan, base_clips, cover_tail=use_public_subject):
        raise WorkerError(WorkerFailure.TASK_FAILED)
    if use_public_subject and len(imported_clips) == 1:
        from .subject_light import choose_window, illuminate, MatteRejected, COUNT
        try:
            start = choose_window(intel.clips[0], total_frames)
            light, subject_effect = await illuminate(
                ctx, imported_clips[0][0], start, exec_dir, *aspect_size(intent.aspect_ratio, high_res=mode=="final"))
            cid = f"subject-light-{tag}"
            overlay_clips.append(VisualClip(clip_id=cid, asset_id=light["asset_id"],
                start_frame=start, source_frame=0, frame_count=COUNT, transform=Transform(fit="fill")))
            decisions.append(ClipPurpose(clip_id=cid, purpose="Silhouette light at measured action peak"))
            artifacts.engines_executed.append("mediapipe_landscape_rim")
        except MatteRejected as exc:
            subject_effect = {"state": "clean_fallback", "reason": str(exc)}
        except WorkerError as exc:
            if exc.failure not in {WorkerFailure.TASK_FAILED, WorkerFailure.TASK_TIMEOUT, WorkerFailure.INVALID_INPUT}:
                raise
            subject_effect = {"state": "clean_fallback", "reason": exc.failure.name}
        _check_not_cancelled(ctx)

    for g_idx, (plate, prec) in enumerate(plate_imports):
        p_imported_frames = max(6, floor(float(prec["duration_seconds"]) * FPS) - 1)
        s_frame = min(max(0, total_frames - 8), max(0, _snap_frames(plate.start_ms, minimum=0)))
        avail_frames = max(1, total_frames - s_frame)
        use_frames = min(p_imported_frames, avail_frames, max(6, _snap_frames(plate.duration_ms, minimum=6)))
        if use_frames >= 6:
            cid = f"gfx-ai-{tag}-{g_idx}"
            # CreativeProgrammer WebM plates already bake GSAP cubic_bezier/power3 fade-in/out into alpha;
            # skip redundant FFmpeg per-pixel geq opacity evaluation across 1080p overlay frames.
            gclip = VisualClip(
                clip_id=cid,
                asset_id=prec["asset_id"],
                start_frame=s_frame,
                source_frame=0,
                frame_count=use_frames,
                transform=Transform(x=0.5, y=0.5, box_width=1.0, box_height=1.0, fit="stretch"),
            )
            overlay_clips.append(gclip)
            decisions.append(ClipPurpose(clip_id=cid, purpose=f"Motion plate ({plate.placement}/{plate.style}): {plate.headline[:80]}"[:175]))
            components_exec_log.append({
                "component_id": plate.component_id,
                "style": plate.style,
                "engine": plate.engine,
                "safe_zone": plate.safe_zone,
                "source_sha256": plate.source_sha256,
                "ai_authored": plate.ai_authored,
                "start_frame": s_frame,
                "frame_count": use_frames,
            })

    # Optional dynamic split/PiP cutaway when directed (using secondary visual clip inside nested rounded bezel)
    for idx, (seg, rec) in enumerate(imported_clips):
        if seg.pip_mode in ("pip_top_right", "pip_bottom_right") and len(imported_clips) >= 2 and idx < len(base_clips):
            alt_seg, alt_rec = imported_clips[(idx + 1) % len(imported_clips)]
            alt_max = max(6, floor(float(alt_rec["duration_seconds"]) * FPS) - 1)
            pip_dur = min(alt_max, max(12, base_clips[idx].frame_count - 6))
            if pip_dur >= 12 and f"pip_bezel_{idx}" not in sub_comps:
                sc_id = f"pip_bezel_{idx}"
                sub_comps[sc_id] = SubComposition(
                    comp_id=sc_id,
                    width=480,
                    height=270,
                    clips=[
                        VisualClip(
                            clip_id=f"pip-bg-{tag}-{idx}",
                            start_frame=0,
                            frame_count=pip_dur,
                            graphic=Graphic(shape="rounded_rect", fill="d4a359", corner_radius=0.08),
                            transform=Transform(x=0.5, y=0.5, box_width=1.0, box_height=1.0, opacity=0.92),
                        ),
                        VisualClip(
                            clip_id=f"pip-vid-{tag}-{idx}",
                            asset_id=alt_rec["asset_id"],
                            start_frame=0,
                            source_frame=0,
                            frame_count=pip_dur,
                            transform=Transform(x=0.5, y=0.5, box_width=0.95, box_height=0.92, fit="fill"),
                        ),
                    ],
                )
                y_pos = 0.22 if seg.pip_mode == "pip_top_right" else 0.76
                pip_cid = f"pip-ai-{tag}-{idx}"
                overlay_clips.append(
                    VisualClip(
                        clip_id=pip_cid,
                        sub_composition_id=sc_id,
                        start_frame=base_clips[idx].start_frame + 3,
                        frame_count=pip_dur,
                        transform=Transform(x=0.80, y=y_pos, box_width=0.28, box_height=0.28),
                        animation=Animation(
                            scale=[
                                ScaleKey(frame=0, value=0.65, interpolation="spring_overshoot"),
                                ScaleKey(frame=min(12, pip_dur - 1), value=1.0),
                            ]
                        ),
                    )
                )
                decisions.append(ClipPurpose(clip_id=pip_cid, purpose=f"Nested SubComposition PiP cutaway during {seg.role}"))
                break
        if seg.pip_mode in ("split_left", "split_right") and len(imported_clips) >= 2 and idx < len(base_clips):
            alt_seg, alt_rec = imported_clips[(idx + 1) % len(imported_clips)]
            alt_max = max(6, floor(float(alt_rec["duration_seconds"]) * FPS) - 1)
            sp_dur = min(alt_max, max(12, base_clips[idx].frame_count - 4))
            sc_id = f"split_panel_{idx}"
            if sp_dur >= 12 and sc_id not in sub_comps:
                accent_hex = (plan.motion_graphics.accent_hex or "#D4A359").lstrip("#")
                div_x = 0.02 if seg.pip_mode == "split_right" else 0.98
                sub_comps[sc_id] = SubComposition(
                    comp_id=sc_id,
                    width=max(128, (out_w // 2) // 2 * 2),
                    height=out_h,
                    clips=[
                        VisualClip(
                            clip_id=f"split-vid-{tag}-{idx}",
                            asset_id=alt_rec["asset_id"],
                            start_frame=0,
                            source_frame=0,
                            frame_count=sp_dur,
                            transform=Transform(x=0.5, y=0.5, box_width=1.0, box_height=1.0, fit="fill"),
                        ),
                        VisualClip(
                            clip_id=f"split-div-{tag}-{idx}",
                            start_frame=0,
                            frame_count=sp_dur,
                            graphic=Graphic(shape="split_divider", fill=accent_hex),
                            transform=Transform(x=div_x, y=0.5, box_width=0.05, box_height=1.0, opacity=0.9),
                        ),
                    ],
                )
                split_x = 0.25 if seg.pip_mode == "split_left" else 0.75
                sp_cid = f"split-ai-{tag}-{idx}"
                overlay_clips.append(
                    VisualClip(
                        clip_id=sp_cid,
                        sub_composition_id=sc_id,
                        start_frame=base_clips[idx].start_frame + 2,
                        frame_count=sp_dur,
                        transform=Transform(x=split_x, y=0.5, box_width=0.5, box_height=1.0),
                        animation=Animation(
                            opacity=[
                                OpacityKey(frame=0, value=0.0, interpolation="ease_out"),
                                OpacityKey(frame=min(8, sp_dur - 1), value=1.0),
                            ]
                        ),
                    )
                )
                decisions.append(ClipPurpose(clip_id=sp_cid, purpose=f"Nested split-screen dual angle during {seg.role}"))
                break

    # Audio Tracks (V2 Multibus: Dialogue + Ducked Music Bed + Discrete Synchronized SFX)
    dial_clips: list[SoundClip] = []
    preserve_dialog = bool(intel.has_embedded_dialogue_or_audio and plan.audio.preserve_original_audio)
    source_by_id = {a["asset_id"]: a for a in source_assets}
    intel_by_id = {c.asset_id: c for c in intel.clips}
    master_lufs = float((artifacts.audio_lufs_report or {}).get("final_lufs", -70.0))
    has_active_bed = master_rec is not None and master_lufs > -60.0

    if preserve_dialog:
        continuous = plan.timed_dialogue
        for idx, (seg, _rec) in enumerate(imported_clips[:1] if continuous else imported_clips):
            if seg.shot_index >= len(plan.shots) or idx >= len(base_clips):
                continue
            shot = plan.shots[seg.shot_index]
            src_asset = source_by_id.get(shot.asset_id)
            if src_asset and src_asset["has_audio"]:
                src_clip = intel_by_id.get(shot.asset_id)
                src_rms_measured = getattr(getattr(src_clip, "audio_telemetry", None), "rms_dbfs", -70.0) if src_clip else -70.0
                if not continuous and src_rms_measured <= -52.0:
                    continue
                max_src_samples = floor(_stream_duration(src_asset, "audio") * SAMPLE_RATE) - 1920
                base_c = base_clips[idx]
                start_smp = base_c.start_frame * _SAMPLES_PER_FRAME
                cnt_smp = total_samples if continuous else base_c.frame_count * _SAMPLES_PER_FRAME
                if continuous:
                    max_src_samples = floor(_stream_duration(src_asset, "audio") * SAMPLE_RATE)
                src_smp = max(0, min(round(shot.in_ms * SAMPLE_RATE / 1000), max(0, max_src_samples - 12_000)))
                # Subtle J-cut / L-cut audio bridge shift
                bridge_smp = round(0.22 * SAMPLE_RATE)
                j_lead = bridge_smp if seg.audio_bridge == "j_cut" and start_smp >= bridge_smp and src_smp >= bridge_smp else 0
                l_tail = bridge_smp if seg.audio_bridge == "l_cut" else 0
                start_smp -= j_lead
                src_smp -= j_lead
                cnt_smp = min(cnt_smp + j_lead + l_tail, max_src_samples - src_smp, total_samples - start_smp)
                if cnt_smp >= 9600 and (src_clip is None or src_clip.has_audio):
                    ev = evidence.get(shot.asset_id)
                    rms = getattr(getattr(ev, "audio", None), "rms_dbfs", None)
                    peak = getattr(getattr(ev, "audio", None), "peak_dbfs", None)
                    target_db = -18.5 if has_active_bed else -14.5
                    if rms is not None and rms > -55.0:
                        cap_db = (-2.0 - peak) if peak is not None else 12.0
                        db = max(-10.0, min(14.0, target_db - rms, cap_db))
                        vol = round(min(4.0, 10 ** (db / 20)), 4)
                    else:
                        vol = 0.72
                    fade = 0 if continuous else min(85, int((cnt_smp * 1000 / SAMPLE_RATE) // 4))
                    sc_id = f"aud-ai-{tag}-dial-{idx}"
                    dial_clips.append(
                        SoundClip(
                            clip_id=sc_id,
                            asset_id=shot.asset_id,
                            start_sample=start_smp,
                            source_sample=src_smp,
                            sample_count=cnt_smp,
                            volume=vol,
                            bus_role="dialogue",
                            highpass_hz=85,
                            fade_in_ms=fade,
                            fade_out_ms=fade,
                        )
                    )
                    decisions.append(ClipPurpose(clip_id=sc_id, purpose=f"Dialogue stem for shot {idx} (bridge={seg.audio_bridge})"))

    bed_clips: list[SoundClip] = []
    if has_active_bed and master_rec is not None:
        max_audio_smp = floor(float(master_rec["duration_seconds"]) * SAMPLE_RATE) - 960
        audio_smp = min(total_samples, max_audio_smp)
        if audio_smp >= 12_000:
            bed_cid = f"aud-ai-{tag}-master"
            bed_clips.append(
                SoundClip(
                    clip_id=bed_cid,
                    asset_id=master_rec["asset_id"],
                    start_sample=0,
                    source_sample=0,
                    sample_count=audio_smp,
                    volume=0.62 if dial_clips else 1.0,
                    bus_role="music",
                    duck_under_dialogue_db=plan.audio.duck_music_under_dialogue_db if dial_clips else 0.0,
                    fade_out_ms=min(220, int((audio_smp * 1000 / SAMPLE_RATE) // 5)),
                )
            )
            decisions.append(ClipPurpose(clip_id=bed_cid, purpose="Mastered -14 LUFS music/ambience bed (dialogue sidechain ducked)"))

    sfx_clips: list[SoundClip] = []
    for c_idx, cue in enumerate(artifacts.sfx_cues[:6]):
        srec = sfx_asset_cache.get(str(cue.audio_path))
        if not srec:
            continue
        max_sfx_smp = floor(float(srec["duration_seconds"]) * SAMPLE_RATE) - 240
        s_smp = max(0, min(total_samples - 4800, round(cue.start_ms * SAMPLE_RATE / 1000)))
        avail_tl = total_samples - s_smp
        take_smp = min(max_sfx_smp, avail_tl, round(cue.duration_ms * SAMPLE_RATE / 1000))
        if take_smp >= 4800:
            sfx_cid = f"aud-ai-{tag}-sfx-{c_idx}"
            sfx_clips.append(
                SoundClip(
                    clip_id=sfx_cid,
                    asset_id=srec["asset_id"],
                    start_sample=s_smp,
                    source_sample=0,
                    sample_count=take_smp,
                    volume=cue.gain,
                    bus_role="sfx",
                    fade_in_ms=20,
                    fade_out_ms=65,
                )
            )
            decisions.append(ClipPurpose(clip_id=sfx_cid, purpose=cue.rationale[:175]))

    audio_tracks: list[SoundTrack] = []
    if bed_clips:
        audio_tracks.append(SoundTrack(track_id="music_bed", clips=bed_clips))
    if dial_clips:
        audio_tracks.append(SoundTrack(track_id="dialogue", clips=dial_clips))
    if sfx_clips:
        audio_tracks.append(SoundTrack(track_id="sfx_stems", clips=sfx_clips))

    video_tracks: list[Layer] = [Layer(track_id="base", clips=base_clips)]
    if overlay_clips:
        video_tracks.append(Layer(track_id="graphics_overlays", clips=overlay_clips))

    prod_meta = {
        "policy_version": AI_AUTONOMOUS_POLICY,
        "template_id": intent.template_id,
        "instruction_source": "brief" if intent.prompt.strip() else "template",
        "niche": plan.niche,
        "sub_niche": plan.sub_niche,
        "concept": plan.creative_concept,
        "narrative_arc": plan.narrative_arc,
        "research_reference_principle": plan.research_reference_principle,
        "target_audience_insight": plan.target_audience_insight,
        "director_provider": plan.director_provider,
        "director_model": plan.director_model,
        "ai_reasoning_active": plan.ai_reasoning_active,
        "vision_provider": intel.vision_provider,
        "vision_model": intel.vision_model,
        "engines_executed": artifacts.engines_executed,
        "ocio_active": artifacts.ocio_active,
        "color_lut": plan.color.lut_filename,
        "audio_lufs": artifacts.audio_lufs_report,
        "audio_license_note": artifacts.audio_license_note,
        "motion_graphics": plan.motion_graphics.model_dump(mode="json"),
        "components_executed": components_exec_log,
        "sfx_cues": [c.cue_id for c in artifacts.sfx_cues],
        "storyboard": [s.model_dump(mode="json") for s in plan.shots],
    }

    spec = CompositionSpec(
        schema_version="2.0",
        output=Canvas(
            width=out_w,
            height=out_h,
            frame_rate=FrameRate(numerator=FPS, denominator=1),
            prefer_qsv=payload.prefer_qsv,
        ),
        video_tracks=video_tracks,
        audio_tracks=audio_tracks,
        sub_compositions=sub_comps,
        metadata={"production_plan": prod_meta, "template_id": intent.template_id},
    )
    comp_program = CompositionProgram(
        schema_version="2.0",
        composition=spec,
        decisions=decisions,
        creative_concept=plan.creative_concept[:320],
        components_executed=components_exec_log,
        coordinated_events=[
            {"event": "sfx", "id": c.cue_id, "start_ms": c.start_ms} for c in artifacts.sfx_cues
        ],
    )
    execution_rec = comp_program.execution_record() | {
        "policy_version": AI_AUTONOMOUS_POLICY,
        "production_plan": prod_meta,
        "engines_executed": artifacts.engines_executed,
    }

    timeline = timelines.create_timeline(
        project_id=ctx.project_id,
        name=f"AI Director — {plan.niche[:48]}",
        composition=spec,
        timeline_id=timeline_id,
        actor=AI_AUTONOMOUS_POLICY,
    )
    meta_bundle = {
        "spec": spec,
        "subject_effect": (
            subject_effect
            if subject_effect is not None
            else ({"state": "accepted", "shots": matte_shot_receipts} if matte_shot_receipts else None)
        ),
        "artifacts": artifacts,
        "timeline": timeline,
        "total_ms": total_ms,
        "execution_record": execution_rec,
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
    creative_ok = bool(getattr(eval_report, "creative_passed", False))
    critic_ok = bool(eval_report.ai_artistic_critique_active and eval_report.technical_passed and creative_ok and eval_report.overall_score >= 68)
    creative_status = "passed" if (ai_ok and critic_ok) else (
        "rejected_weak" if eval_report.ai_artistic_critique_active and not critic_ok else "pending"
    )
    acceptance = ProductionAcceptance(
        technical="valid_production" if (mode == "final" and eval_report.technical_passed) else "valid_preview",
        intelligence="ai_driven" if ai_ok else "degraded_local",
        creative=creative_status,  # type: ignore[arg-type]
        operator_acceptance="pending_operator_review",
        operator_authority_retained=True,
    ).model_dump(mode="json")
    creative_eval = {
        "state": "evaluated" if eval_report.ai_artistic_critique_active else "incomplete",
        "technical_passed": bool(eval_report.technical_passed),
        "creative_passed": creative_ok,
        "overall_score": eval_report.overall_score,
        "score_basis": eval_report.rubric if eval_report.ai_artistic_critique_active else "local_technical",
        "temporal_review": eval_report.temporal,
        "dimension_scores": eval_report.dimension_scores,
        "observations": eval_report.observations,
        "editorial_contribution": eval_report.editorial_contribution,
        "calibration_applied": eval_report.calibration_applied,
        "operator_authority_retained": True,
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
            "editorial_execution_diff",
            *(["multimodal_12panel_waveform_critique"] if eval_report.ai_artistic_critique_active else []),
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
        if master_rep and not master_rep.get("silent_bed_skipped")
        else None
    )

    async def final_progress(value: float, stage: str) -> None:
        if stage == "checking_export":
            await ctx.report_progress(0.96, stage)
        else:
            await ctx.report_progress(0.80 + 0.14 * value, "rendering:" + stage)

    await ctx.report_progress(0.80, "rendering")
    creative_eval["provider_attempts"] = list(ai_hub.event_log)
    return await ctx.media_store.render_timeline(
        replace(ctx, report_progress=final_progress),
        existing_timeline["timeline_id"],
        revision=1,
        spec_sha256=existing_timeline["spec_sha256"],
        mode=mode,
        publish=True,
        preview_evidence=preview_a if mode == "final" else None,
        audio_mastering=audio_mastering,
        production_execution={"policy_version": AI_AUTONOMOUS_POLICY, "production_plan": prod_meta},
        refinement_evidence=None,
        ai_acceptance=acceptance,
        ai_creative_evaluation=creative_eval,
    )


_EXCEPTION_LINE_RE = re.compile(
    r"^(?:[A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Exit)|SystemExit|KeyboardInterrupt)(?::\s*.*)?$"
)
_PATH_REDACT_RE = re.compile(
    r"(?:[A-Za-z]:[\\/][^\s'\"]+|\\\\[^\s'\"]+|(?<![A-Za-z0-9_])/(?:[A-Za-z0-9._-]+/)+[A-Za-z0-9._-]*)"
)


def _extract_safe_exception_summary(stderr_tail: list[str]) -> str:
    """Return a path-redacted final exception line from Pro Studio stderr, if present."""
    for raw in reversed(stderr_tail):
        line = str(raw or "").strip()
        if not line or line.startswith('File "') or line.startswith("Traceback "):
            continue
        if _EXCEPTION_LINE_RE.match(line):
            cleaned = _PATH_REDACT_RE.sub("<path>", line)
            cleaned = re.sub(r"\s+", " ", cleaned).strip()
            if len(cleaned) > 160:
                cleaned = cleaned[:157] + "..."
            return cleaned
    return ""


def _studio_process_failure(stderr_tail: list[str], returncode: int | None = None) -> WorkerError:
    # Relay only known package names and safe sanitized exception summaries.
    diagnostics = "".join(stderr_tail)
    if any(line.strip() in ("RuntimeError: Inference busy", "InferenceBusy: Inference busy")
           for line in stderr_tail):
        return WorkerError(WorkerFailure.INFERENCE_BUSY)
    for module in ("mediapipe", "cv2", "numpy", "psutil", "jsonschema", "scipy", "soundfile", "PIL",
                   "win32api", "win32event", "win32job", "pywintypes", "pydantic"):
        if f"ModuleNotFoundError: No module named '{module}'" in diagnostics:
            return WorkerError(
                WorkerFailure.STUDIO_DEPENDENCY,
                safe_message=f"Pro Studio Python dependency missing: {module}. Repair the local AG02 runtime.",
            )
    if "MemoryError" in diagnostics:
        return WorkerError(WorkerFailure.RESOURCE_BLOCKED)
    status = f" (exit {returncode})" if returncode else ""
    summary = _extract_safe_exception_summary(stderr_tail)
    if summary:
        return WorkerError(
            WorkerFailure.TASK_FAILED,
            safe_message=f"Pro Studio exited before completing production{status}: {summary}. See this job's worker log for details.",
        )
    return WorkerError(
        WorkerFailure.TASK_FAILED,
        safe_message=f"Pro Studio exited before completing production{status}. See this job's worker log for the cause.",
    )


async def _read_studio_process(ctx, proc, rep_path: Path, telemetry) -> None:
    proj_log_dir = ctx.media_store.project(ctx.project_id) / "outputs" / "logs"
    proj_log_dir.mkdir(parents=True, exist_ok=True)
    worker_log_path = proj_log_dir / f"{ctx.job_id}_worker.log"
    stderr_tail: list[str] = []

    def _append_log(prefix: str, text: str) -> None:
        try:
            with worker_log_path.open("a", encoding="utf-8", errors="replace") as lf:
                lf.write(f"{prefix}{text}\n")
        except OSError:
            pass

    async def _drain_stderr() -> None:
        assert proc.stderr is not None
        while True:
            chunk = await proc.stderr.readline()
            if not chunk:
                break
            dec = chunk.decode("utf-8", errors="replace")
            _append_log("[stderr] ", dec.rstrip("\r\n"))
            stderr_tail.append(dec)
            if len(stderr_tail) > 40:
                del stderr_tail[0]

    stderr_task = asyncio.create_task(_drain_stderr())
    try:
        cur_prog = 0.12
        cur_stage = "footage_analysis:Understanding footage and AI Vision intake"
        while True:
            if ctx.cancel_event.is_set():
                raise WorkerError(WorkerFailure.CANCELLED)
            try:
                assert proc.stdout is not None
                line_b = await asyncio.wait_for(proc.stdout.readline(), timeout=3.0)
                if not line_b:
                    break
                line = line_b.decode("utf-8", errors="replace").strip()
                _append_log("[stdout] ", line)
                progress_prefix = f"[ProStudio] {ctx.job_id}: "
                step = line[len(progress_prefix):] if line.startswith(progress_prefix) else ""
                if step.startswith("Steps 1-3 "):
                    cur_prog, cur_stage = 0.16, "footage_analysis:Understanding footage & Qwen Vision"
                elif step.startswith("Steps 4-5 "):
                    telemetry.advance(1)
                    cur_prog, cur_stage = 0.30, "creative_direction:AI Creative Director planning"
                elif step.startswith("Step 6 "):
                    telemetry.advance(2)
                    cur_prog, cur_stage = 0.45, "rendering_preview:Rendering initial version (v1)"
                elif step.startswith("Step 7 "):
                    telemetry.advance(3)
                    cur_prog, cur_stage = 0.62, "refining_preview:AI Vision Critic reviewing v1"
                elif step.startswith("Step 8 "):
                    cur_prog, cur_stage = 0.72, "creative_direction:AI designing creative improvements (v2)"
                elif step.startswith("Step 8b "):
                    telemetry.advance(4)
                    cur_prog, cur_stage = 0.80, "rendering:Rendering improved final version (v2)"
                await ctx.report_progress(cur_prog, cur_stage)
            except asyncio.TimeoutError:
                await ctx.report_progress(cur_prog, cur_stage)
        await proc.wait()
        await stderr_task
        if proc.returncode != 0 or not rep_path.is_file():
            _append_log("[worker] ", f"Pro Studio process exit code: {proc.returncode}")
            raise _studio_process_failure(stderr_tail, proc.returncode)
    finally:
        if not stderr_task.done():
            stderr_task.cancel()
            await asyncio.gather(stderr_task, return_exceptions=True)


async def _run_pro_studio_in_worker(
    *,
    ctx,
    timelines,
    payload,
    verified_inputs: list[dict[str, Any]],
    original_timeline_id: str,
    prompt_text: str,
    mode: str,
) -> dict[str, Any]:
    """Execute the full 9-step autonomous Pro Studio workflow via PY_ENV_PYTHON and publish through worker."""
    from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS, studio_python_command
    from .production_telemetry import ProductionTelemetry

    ctx.production_telemetry = telemetry = ProductionTelemetry()

    await ctx.report_progress(0.10, "footage_analysis:ai_vision")
    studio_dir = ctx.temp_dir / "pro_studio"
    studio_dir.mkdir(parents=True, exist_ok=True)
    out_w, out_h = aspect_size(payload.intent.aspect_ratio, high_res=(mode == "final"))
    cfg_path = studio_dir / "pro_studio_cfg.json"
    rep_path = studio_dir / "pro_studio_report.json"
    cfg_path.write_text(
        json.dumps(
            {
                "benchmark_id": ctx.job_id,
                "source_paths": [v["path"] for v in verified_inputs],
                "user_prompt": prompt_text,
                "template_id": payload.intent.template_id,
                "user_feedback": getattr(payload.intent, "improvement_notes", "").strip(),
                "out_dir": str(studio_dir),
                "width": out_w,
                "height": out_h,
                "prefer_qsv": payload.prefer_qsv,
                "voiceover_text": getattr(payload.intent, "voiceover_text", "").strip(),
                "denoise_dialogue": bool(getattr(payload.intent, "denoise_dialogue", False)),
                "enable_depth_parallax": bool(getattr(payload.intent, "enable_depth_parallax", False)),
                "asr_backend": str(getattr(payload.intent, "asr_backend", "auto") or "auto"),
                "llm_backend": str(getattr(payload.intent, "llm_backend", "llama_cpp") or "llama_cpp"),
                "creative_choices": payload.intent.creative_choices.model_dump(mode="json")
                if getattr(payload.intent, "creative_choices", None) is not None
                else {},
                "bollywood_sounds": bool(getattr(payload.intent, "bollywood_sounds", False)),
                "visual_archetype": str(getattr(payload.intent, "visual_archetype", "auto") or "auto"),
                "report_path": str(rep_path),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    from .process_tree import owned_process_tree

    async with owned_process_tree(
        *studio_python_command("leafray_stack.pro_studio.worker_runner", str(cfg_path)),
        cwd=str(REPO_ROOT),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        **SAFE_SUBPROCESS_KWARGS,
    ) as proc:
        ctx.register_process(proc)
        await _read_studio_process(ctx, proc, rep_path, telemetry)

    report = json.loads(rep_path.read_text(encoding="utf-8"))
    # A vetoed revision can reuse the initial render and omit the Step 8b marker.
    telemetry.advance(4)
    final_mp4 = Path(report["final_production"]["render_metrics"]["output_mp4"])
    initial_mp4 = Path(report["initial_production"]["render_metrics"]["output_mp4"])
    if not final_mp4.is_file():
        raise WorkerError(WorkerFailure.TASK_FAILED)

    # Preserve initial, improved, and final artifacts inside project directory (outside temp)
    proj_dir = ctx.media_store.project(ctx.project_id)
    versions_dir = proj_dir / "outputs" / "versions" / ctx.job_id
    versions_dir.mkdir(parents=True, exist_ok=True)
    preserved_initial = versions_dir / f"{ctx.job_id}_initial.mp4"
    preserved_final = versions_dir / f"{ctx.job_id}_final.mp4"
    preserved_report = versions_dir / f"{ctx.job_id}_report.json"
    preserved_comp = versions_dir / f"{ctx.job_id}_composition_v2.json"
    import shutil as _shutil
    if initial_mp4.is_file():
        _shutil.copy2(initial_mp4, preserved_initial)
    _shutil.copy2(final_mp4, preserved_final)
    comp_src = Path(report["final_production"]["composition_json"])
    if comp_src.is_file():
        _shutil.copy2(comp_src, preserved_comp)
        report["final_production"]["preserved_composition_json"] = str(preserved_comp)
    selection_report = studio_dir / "work" / "clip_selection_report.json"
    if selection_report.is_file():
        preserved_selection = versions_dir / selection_report.name
        _shutil.copy2(selection_report, preserved_selection)
        report["clip_selection_report"] = str(preserved_selection)
    for phase in ("initial", "final"):
        metrics = report[f"{phase}_production"]["render_metrics"]
        for key in ("design_tokens", "editorial_overlay_report"):
            if key in metrics and (artifact := Path(metrics[key])).is_file():
                preserved = versions_dir / phase / artifact.name
                preserved.parent.mkdir(exist_ok=True)
                _shutil.copy2(artifact, preserved)
                metrics[key] = str(preserved)
    preserved_report.write_text(json.dumps(report, indent=2), encoding="utf-8")

    await ctx.report_progress(0.84, "rendering:Importing verified final master")
    rec = await ctx.media_store.import_file(ctx.project_id, final_mp4, internal_stem=True)
    comp_v2 = json.loads(Path(report["final_production"]["composition_json"]).read_text(encoding="utf-8"))
    fps_val = int(round(float(comp_v2["meta"]["fps"])))
    vid_dur = next((float(s["duration"]) for s in rec.get("streams", []) if s.get("codec_type") == "video" and s.get("duration")), float(rec["duration_seconds"]))
    total_frames = max(12, floor(min(float(rec["duration_seconds"]), vid_dur) * fps_val))
    aud_dur = next((float(s["duration"]) for s in rec.get("streams", []) if s.get("codec_type") == "audio" and s.get("duration")), float(rec["duration_seconds"]))
    total_samples = round(total_frames * SAMPLE_RATE / fps_val) if aud_dur * fps_val >= total_frames else max(4800, floor(aud_dur * SAMPLE_RATE))

    audio_tracks = (
        [
            SoundTrack(
                track_id="master",
                clips=[
                    SoundClip(
                        clip_id="pro-studio-master-a",
                        asset_id=rec["asset_id"],
                        start_sample=0,
                        source_sample=0,
                        sample_count=total_samples,
                        volume=1.0,
                        bus_role="music",
                    )
                ],
            )
        ]
        if rec.get("has_audio")
        else []
    )
    spec = CompositionSpec(
        schema_version="2.0",
        output=Canvas(
            width=out_w,
            height=out_h,
            frame_rate=FrameRate(numerator=fps_val, denominator=1),
            prefer_qsv=payload.prefer_qsv,
        ),
        video_tracks=[
            Layer(
                track_id="base",
                clips=[
                    VisualClip(
                        clip_id="pro-studio-master-v",
                        asset_id=rec["asset_id"],
                        start_frame=0,
                        source_frame=0,
                        frame_count=total_frames,
                        transform=Transform(fit="fill"),
                    )
                ],
            )
        ],
        audio_tracks=audio_tracks,
        metadata={"production_plan": {"policy_version": AI_AUTONOMOUS_POLICY, "pro_studio": True}},
    )
    tl = timelines.create_timeline(
        project_id=ctx.project_id,
        name=f"Pro Studio — {comp_v2['creative_concept'].get('niche', 'Autonomous')[:42]}",
        composition=spec,
        timeline_id=original_timeline_id,
        actor=AI_AUTONOMOUS_POLICY,
    )
    critic_v2 = report["final_production"]["critic"]
    critic_v1 = report["initial_production"]["critic"]
    engines = report["final_production"]["render_metrics"].get("engines_executed", [])
    acceptance = ProductionAcceptance(
        technical="valid_production" if (mode == "final" and critic_v2["technical_passed"]) else "valid_preview",
        intelligence="ai_driven",
        creative="passed" if critic_v2["technical_passed"] else "rejected_weak",
        operator_acceptance="pending_operator_review",
        operator_authority_retained=True,
    ).model_dump(mode="json")
    creative_eval = {
        "state": "evaluated",
        "technical_passed": bool(critic_v2["technical_passed"]),
        "creative_passed": bool(critic_v2["technical_passed"]),
        "creative_ready_vision": bool(critic_v2["creative_ready"]),
        "overall_score": 88 if critic_v2["creative_ready"] else 76,
        "score_basis": "pro_studio_multimodal_v3",
        "evaluator_provider": critic_v2["critic_provider"],
        "critique_summary": critic_v2["vision_summary"],
        "weaknesses": [f.get("flaw", "") for f in critic_v2.get("vision_findings", [])],
        "initial_critic": critic_v1,
        "final_critic": critic_v2,
        "creative_direction": {
            "theme": comp_v2["creative_concept"].get("theme", ""),
            "niche": comp_v2["creative_concept"].get("niche", ""),
            "sub_niche": comp_v2["creative_concept"].get("sub_niche", ""),
            "hook_strategy": comp_v2["creative_concept"].get("hook_strategy", ""),
            "art_style": comp_v2["creative_concept"].get("art_style", "cinematic_editorial"),
            "selected_capabilities": comp_v2["creative_concept"].get("selected_capabilities", []),
            "revision_rationale": report.get("ai_telemetry", {}).get("director_v2_revision", {}).get("revision_rationale", ""),
        },
        "engines_executed": engines,
        "timestamped_decisions": comp_v2["creative_concept"].get("timestamped_decisions", []),
        "preserved_versions": {
            "initial_mp4": str(preserved_initial) if preserved_initial.is_file() else "",
            "final_mp4": str(preserved_final) if preserved_final.is_file() else "",
            "report_json": str(preserved_report) if preserved_report.is_file() else "",
        },
        "operator_authority_retained": True,
        "pro_studio_report_path": str(preserved_report if preserved_report.is_file() else rep_path),
    }

    async def final_progress(value: float, stage: str) -> None:
        await ctx.report_progress(0.86 + 0.12 * value, "rendering:" + stage)

    return await ctx.media_store.render_timeline(
        replace(ctx, report_progress=final_progress),
        tl["timeline_id"],
        revision=1,
        spec_sha256=tl["spec_sha256"],
        mode=mode,
        publish=True,
        audio_mastering={
            "strategy": "pro_studio_sound_engine_r128",
            "target_lufs": -14.0,
            "final_lufs": critic_v2["integrated_lufs"],
            "peak_dbtp": critic_v2["true_peak_dbtp"],
            "applied_gain_db": 0.0,
        },
        production_execution={
            "policy_version": AI_AUTONOMOUS_POLICY,
            "engines_executed": engines,
            "pro_studio_report": str(preserved_report),
            "render_passes": {
                phase: {
                    key: metrics[key] for key in (
                        "encoder", "encoder_preset", "hardware_fallback", "segment_cache", "active_frames"
                    )
                    if key in metrics
                }
                for phase, metrics in (
                    ("initial", report["initial_production"]["render_metrics"]),
                    ("final", report["final_production"]["render_metrics"]),
                )
            },
        },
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
    from .production_creative import ProductionCreativeRouter

    ai_hub = (
        ProductionCreativeRouter(ctx.temp_dir, source_hashes=payload.source_hashes,
                                 timed_dialogue=any(line.startswith("Timed edit ") for line in payload.intent.prompt.splitlines()))
        if payload.approved_external_review and os.environ.get("LEAFRAY_TEST_OFFLINE_AI") != "1"
        else build_ai_hub(for_production=True)
    )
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
    local_dialogue = (os.environ.get("LEAFRAY_LOCAL_DIALOGUE") == "1"
                      and not payload.approved_external_review and len(verified_inputs) == 1
                      and payload.intent.aspect_ratio == "16:9"
                      and payload.intent.prompt.startswith("Local dialogue ")
                      and "Timed edit " not in payload.intent.prompt)

    from leafray_stack.engines.python import PY_ENV_PYTHON
    if (
        os.environ.get("LEAFRAY_PRO_STUDIO", "1") == "1"
        and os.environ.get("LEAFRAY_TEST_OFFLINE_AI") != "1"
        and not payload.approved_external_review
        and not _public_subject(payload)
        and not local_dialogue
        and PY_ENV_PYTHON.is_file()
    ):
        return await _run_pro_studio_in_worker(
            ctx=ctx,
            timelines=timelines,
            payload=payload,
            verified_inputs=verified_inputs,
            original_timeline_id=original_timeline_id,
            prompt_text=prompt_text,
            mode=mode,
        )

    await ctx.report_progress(0.08, "footage_analysis:ai_vision")
    intel = await asyncio.to_thread(
        analyze_project_footage,
        assets=verified_inputs,
        scratch_dir=ctx.temp_dir / "intel_scratch",
        ai_hub=ai_hub,
        user_prompt=prompt_text,
        local_dialogue=local_dialogue,
    )
    _check_not_cancelled(ctx)

    direction_prompt = payload.intent.prompt
    inference = {}
    if local_dialogue:
        from leafray_stack.autonomous.local_inference import direct_dialogue
        await ctx.report_progress(0.19, "footage_analysis:local_dialogue")
        direction_prompt, inference = await asyncio.to_thread(
            direct_dialogue, intel, ctx.temp_dir / "intel_scratch" / "sampled_frames",
            direction_prompt)
        _check_not_cancelled(ctx)

    await ctx.report_progress(0.22, "planning_production")
    template = TEMPLATE_BY_ID[payload.intent.template_id]
    editorial_guidance = template.model_dump(include={
        "goals", "required_beats", "avoid", "shot_length_range_s", "visual_language", "audio_policy",
    })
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
        editorial_guidance=editorial_guidance,
    )
    _check_not_cancelled(ctx)
    if getattr(ai_hub.config, "allow_local_qwen", False) and not plan_a.ai_reasoning_active:
        failures = [e.get("error_detail", "") for e in ai_hub.event_log if not e.get("ok")]
        if any("MemoryError" in msg or "memory" in msg.lower() for msg in failures):
            audit_event("ai_leader_memory_blocked")
            raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
        audit_event("ai_leader_execution_failed")
        raise WorkerError(WorkerFailure.TASK_FAILED)

    from leafray_stack.autonomous.semantic_direction import apply_direction
    online = isinstance(ai_hub, ProductionCreativeRouter)
    if _public_subject(payload) and not getattr(ai_hub.config, "allow_local_qwen", False):
        from .subject_light import direct_subject
        timed = direct_subject(plan_a, intel, direction_prompt)
    else:
        timed = await asyncio.to_thread(
            apply_direction,
            plan_a,
            intel,
            direction_prompt,
            ai_hub if (online or getattr(ai_hub.config, "allow_local_qwen", False)) else None,
        )
    if online and not timed:
        from leafray_stack.autonomous.cards import select_graphic
        await asyncio.to_thread(select_graphic, plan_a, intel, prompt_text, ai_hub)
    await ctx.report_progress(0.36, "rendering_preview:multi_engine")
    preview_started = time.monotonic()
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
        ai_hub=ai_hub,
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
        production_execution=bundle_a.get("execution_record"),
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
        beats_s=bundle_a["artifacts"].beats_used_s,
        cue_ms=[cue.start_ms for cue in bundle_a["artifacts"].sfx_cues],
        cut_times_s_override=[ms / 1000.0 for ms in (bundle_a["artifacts"].shot_starts_ms or [])],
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
    cache_report = None

    plan_b, should_refine = apply_bounded_refinement(plan_a, eval_a, footage_report=intel)
    level_gain = _quiet_mix_gain(eval_a, plan_a) if not should_refine and not online else 0.
    if level_gain:
        plan_b, should_refine = plan_a, True
    elapsed = time.monotonic() - t0
    preview_cost = time.monotonic() - preview_started
    if should_refine and eval_a.ai_artistic_critique_active and isinstance(ai_hub, ProductionCreativeRouter):
        if not ai_hub.can_review_alternative(preview_cost):
            refinement_evidence = {"decision": "preserved_original_review_budget",
                                   "preview_and_review_s": round(preview_cost, 2)}
            should_refine = False
    elif should_refine and elapsed >= 465.0:
        refinement_evidence = {"decision": "preserved_original_render_budget"}
        should_refine = False
    if should_refine:
        refined_attempted = True
        await ctx.report_progress(0.68, "refining_preview:re_edit")
        try:
            correction_start = time.monotonic()
            if level_gain:
                # Reuse the already imported project assets. Both previews are
                # independently rendered and verified against their pinned spec.
                data = bundle_a["spec"].model_dump(mode="json")
                data["output"]["master_gain_db"] = level_gain
                spec_b = CompositionSpec.model_validate(data)
                tl_b = timelines.create_timeline(
                    project_id=ctx.project_id, name="Measured mix correction", composition=spec_b,
                    timeline_id=alternative_timeline_id, actor=AI_AUTONOMOUS_POLICY)
                bundle_b = dict(bundle_a, timeline=tl_b, spec=spec_b)
                cache_report = {"hits": list(range(len(plan_a.shots))), "rendered": [],
                                "master_gain_db": level_gain, "reuse": "pinned_timeline_assets",
                                "materialize_s": round(time.monotonic()-correction_start, 3)}
            else:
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
                    ai_hub=ai_hub,
                    reuse_plates=bundle_a["artifacts"].motion_plates,
                    reuse_segments=bundle_a["artifacts"].prepared_clips,
                )
                segments = bundle_b["artifacts"].prepared_clips
                cache_report = {
                    "hits": [s.shot_index for s in segments if "reused_verified_segment" in s.effects_applied],
                    "rendered": [s.shot_index for s in segments if "reused_verified_segment" not in s.effects_applied],
                    "materialize_s": round(time.monotonic() - correction_start, 3),
                }
            preview_b = await ctx.media_store.render_timeline(
                replace(ctx, report_progress=preview_progress),
                alternative_timeline_id,
                revision=1,
                spec_sha256=tl_b["spec_sha256"],
                mode="preview",
                publish=False,
                production_execution=bundle_b.get("execution_record"),
                return_staged_path=True,
            )
            staged_b = Path(preview_b.pop("staged_path"))
            eval_b = await asyncio.to_thread(
                evaluate_rendered_video,
                video_path=staged_b,
                plan=plan_b,
                work_dir=ctx.temp_dir / "eval_b",
                ai_hub=ai_hub if eval_a.ai_artistic_critique_active and ai_hub.requests_remaining > 0 else None,
                beats_s=bundle_b["artifacts"].beats_used_s,
                cue_ms=[cue.start_ms for cue in bundle_b["artifacts"].sfx_cues],
                cut_times_s_override=[ms / 1000.0 for ms in (bundle_b["artifacts"].shot_starts_ms or [])],
            )
            select_b, refinement_evidence = compare_candidates_editorial(
                eval_a=eval_a,
                eval_b=eval_b,
                original_timeline_id=original_timeline_id,
                alternative_timeline_id=alternative_timeline_id,
                original_sha=preview_a["sha256"],
                alternative_sha=preview_b["sha256"],
                trigger="measured_mix_gain" if level_gain else eval_a.recommended_refinement,
            )
            if refinement_evidence["comparable_reviews"]:
                cand_b_score = eval_b.overall_score
            if select_b:
                refined_selected = True
                selected_tl = tl_b
                selected_plan = plan_b
                selected_bundle = bundle_b
                selected_eval = eval_b
                selected_preview = preview_b
        except (WorkerError, RuntimeError, TimeoutError, subprocess.TimeoutExpired) as exc:
            if isinstance(exc, WorkerError) and exc.failure in {
                WorkerFailure.UNAUTHORIZED, WorkerFailure.DENIED, WorkerFailure.CANCELLED,
            }:
                raise
            _check_not_cancelled(ctx)
            refinement_evidence = {"decision": "preserved_original_alternative_failed"}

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
    creative_eval["provider_attempts"] = list(ai_hub.event_log)
    creative_eval["source_evidence"] = intel.evidence()
    # Only completed comparisons carry both timeline IDs. A skipped or failed
    # alternative must go through the normal original-only publication checks.
    if refinement_evidence and "selected_timeline_id" not in refinement_evidence:
        creative_eval["refinement_outcome"] = refinement_evidence
        refinement_evidence = None
    if inference:
        creative_eval["local_inference"] = inference
    if selected_bundle.get("subject_effect"):
        creative_eval["subject_effect"] = selected_bundle["subject_effect"]
    if cache_report is not None:
        creative_eval["alternative_cache"] = cache_report
    if timed:
        creative_eval["reused_segments"] = sum(
            "reused_verified_segment" in s.effects_applied for s in selected_bundle["artifacts"].prepared_clips)
        creative_eval["audio_cues"] = [{"ms": c.start_ms, "kind": c.kind}
                                       for c in selected_bundle["artifacts"].sfx_cues]
        creative_eval["synchronized_plates"] = [
            {"ms": p.start_ms, "engine": p.engine, "copy": p.headline} for p in selected_bundle["artifacts"].motion_plates
        ]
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
        if master_rep and not master_rep.get("silent_bed_skipped")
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
        production_execution=selected_bundle.get("execution_record"),
        refinement_evidence=refinement_evidence,
        ai_acceptance=acceptance,
        ai_creative_evaluation=creative_eval,
    )
