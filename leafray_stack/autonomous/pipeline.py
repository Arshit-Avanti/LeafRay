"""End-to-End Autonomous Production Pipeline Coordinator.

Bridges ``WorkerBridge`` IPC (secure import, revisioned TimelineRepository, AppContainer
h264_qsv/libx264 master encoding, SHA-256 export) with ``leafray_stack.autonomous``
intelligence and multi-engine execution modules.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .ai_provider import AIProviderConfig, AIProviderHub
from .evaluator import EvaluationReport, apply_bounded_refinement, evaluate_rendered_video
from .footage_intelligence import FootageIntelligenceReport, analyze_project_footage
from .multi_engine_executor import ExecutionArtifacts, execute_autonomous_plan
from .research_director import AutonomousProductionPlan, plan_creative_production
from .resource_catalog import ResourceCatalog


@dataclass
class AutonomousPipelineResult:
    project_id: str
    timeline_id: str
    timeline_revision: int
    artifact: dict[str, Any]
    artifact_path: str
    footage_report: FootageIntelligenceReport
    production_plan: AutonomousProductionPlan
    execution_artifacts: ExecutionArtifacts
    evaluation: EvaluationReport
    refinement_applied: bool = False
    decisions_log: list[str] = field(default_factory=list)


def _assemble_and_render_in_worker(
    *,
    bridge: Any,
    project_id: str,
    plan: AutonomousProductionPlan,
    exec_art: ExecutionArtifacts,
    render_mode: str,
    progress_cb: Callable[[str, str], None] | None = None,
) -> tuple[str, int, dict[str, Any], str]:
    """Import engine-rendered segments & mastered audio through WorkerBridge IPC and render."""
    if progress_cb:
        progress_cb("render", "Importing mastered segments into AppContainer worker...")

    imported_segments: list[tuple[dict[str, Any], Any]] = []
    for prep in exec_art.prepared_clips:
        imp = bridge.call_sync(
            "media_import",
            {"project_id": project_id, "source_path": str(prep.rendered_path)},
        )["asset"]
        imported_segments.append((imp, prep))

    imported_audio: dict[str, Any] | None = None
    if exec_art.mastered_audio_path and exec_art.mastered_audio_path.is_file():
        imported_audio = bridge.call_sync(
            "media_import",
            {"project_id": project_id, "source_path": str(exec_art.mastered_audio_path)},
        )["asset"]

    tl_name = f"Autonomous · {plan.niche[:32]} ({plan.aspect_ratio})"
    tl = bridge.call_sync(
        "timeline_create",
        {"project_id": project_id, "name": tl_name, "aspect_ratio": plan.aspect_ratio, "fps": 30},
    )["timeline"]

    prev_dur = 0
    for idx, (asset, prep) in enumerate(imported_segments):
        safe_dur = min(prep.duration_ms, int(round(float(asset.get("duration_seconds", 1.0)) * 1000.0)))
        safe_dur = max(600, safe_dur)
        t_kind = prep.transition_in
        if t_kind not in ("hard_cut", "fade", "fadeblack", "fadewhite", "wipeleft", "wiperight", "slideleft", "slideright", "smoothleft", "smoothright"):
            t_kind = "fade"
        t_ms = prep.transition_ms
        if idx == 0 or t_ms >= safe_dur - 250 or t_ms >= prev_dur - 250:
            t_kind, t_ms = "hard_cut", 0
        params: dict[str, Any] = {
            "project_id": project_id,
            "timeline_id": tl["timeline_id"],
            "expected_revision": tl["revision"],
            "asset_id": asset["asset_id"],
            "in_ms": 0,
            "out_ms": safe_dur,
            "scale_mode": "fill",
            "muted": True,
        }
        if t_kind != "hard_cut" and t_ms > 0:
            params["transition_kind"] = t_kind
            params["transition_ms"] = t_ms
        tl = bridge.call_sync("timeline_add_clip", params)["timeline"]
        prev_dur = safe_dur

    if imported_audio is not None:
        aud_ms = min(tl["total_duration_ms"], int(round(float(imported_audio.get("duration_seconds", 1.0)) * 1000.0)))
        if aud_ms > 200:
            tl = bridge.call_sync(
                "timeline_add_clip",
                {
                    "project_id": project_id,
                    "timeline_id": tl["timeline_id"],
                    "expected_revision": tl["revision"],
                    "asset_id": imported_audio["asset_id"],
                    "audio_track": True,
                    "in_ms": 0,
                    "out_ms": aud_ms,
                    "volume": 1.0,
                },
            )["timeline"]

    if progress_cb:
        progress_cb("render", f"Encoding {render_mode} master via QSV / CPU inside AppContainer...")

    job = bridge.call_sync(
        "timeline_render",
        {
            "project_id": project_id,
            "timeline_id": tl["timeline_id"],
            "mode": render_mode,
            "revision": tl["revision"],
        },
    )["job"]
    jid = job["job_id"]
    while True:
        cur = bridge.call_sync("job_get", {"project_id": project_id, "job_id": jid})["job"]
        st = cur["status"]
        if st == "succeeded":
            art_id = (cur.get("result") or {}).get("artifact_id")
            arts = bridge.call_sync("artifact_list", {"project_id": project_id}).get("artifacts", [])
            art = next((a for a in arts if a["artifact_id"] == art_id), arts[0] if arts else None)
            if not art:
                raise RuntimeError("Worker finished without artifact registration.")
            src = bridge.call_sync(
                "artifact_preview_path",
                {"project_id": project_id, "artifact_id": art["artifact_id"]},
            )
            return tl["timeline_id"], int(tl["revision"]), art, str(src["path"])
        if st in ("failed", "cancelled", "interrupted"):
            raise RuntimeError(cur.get("error_message") or f"Worker render {st}.")
        __import__("time").sleep(0.35)


def run_autonomous_production(
    *,
    bridge: Any,
    project_id: str,
    assets: list[dict[str, Any]],
    intent: dict[str, Any],
    data_root: Path,
    progress_cb: Callable[[str, str], None] | None = None,
    ai_config: AIProviderConfig | None = None,
) -> AutonomousPipelineResult:
    """Run full autonomous production end-to-end against an active WorkerBridge session."""
    scratch = data_root / "temp" / "autonomous_work" / project_id
    scratch.mkdir(parents=True, exist_ok=True)
    ai_hub = AIProviderHub(ai_config)
    catalog = ResourceCatalog()
    decisions: list[str] = []

    # Map worker asset records cleanly to local file paths via existing media store convention
    enriched_assets: list[dict[str, Any]] = []
    proj_dir = data_root / "projects" / project_id
    for a in assets:
        rel = a.get("relative_path") or ""
        p = (proj_dir / rel) if rel else Path(a.get("path") or "")
        enriched_assets.append({**a, "path": str(p)})

    # Stage 02: Footage Intelligence (CV + Multimodal Flash)
    if progress_cb:
        progress_cb("footage_intel", "Analyzing motion, cuts, exposure, and keyframes...")
    footage_rep = analyze_project_footage(
        assets=enriched_assets,
        scratch_dir=scratch / "pass_0_intel",
        ai_hub=ai_hub,
        user_prompt=str(intent.get("prompt") or ""),
    )
    decisions.append(
        f"Footage Intelligence ({footage_rep.vision_provider}/{footage_rep.vision_model}): "
        f"domain='{footage_rep.detected_subject_domain}', raw={footage_rep.total_raw_video_ms / 1000:.1f}s."
    )

    # Stage 03–04: Niche Intelligence & AI Creative Director
    if progress_cb:
        progress_cb("niche_intel", "Inferring niche, audience mood, and creative direction...")
    target_dur = intent.get("target_duration_seconds")
    # If desktop user kept default untouched prompt "Use this raw footage and edit the video.", let director pick natural arc length unless user set short target
    dur_override = int(target_dur) if isinstance(target_dur, int) and target_dur != 30 else None
    plan = plan_creative_production(
        report=footage_rep,
        catalog=catalog,
        ai_hub=ai_hub,
        aspect_ratio=str(intent.get("aspect_ratio") or footage_rep.dominant_aspect_ratio),
        template_id=str(intent.get("template_id") or "ai-auto-director"),
        user_prompt=str(intent.get("prompt") or ""),
        target_duration_s=dur_override,
    )
    decisions.append(
        f"AI Director ({plan.director_provider}/{plan.director_model}): "
        f"{plan.niche} · {len(plan.shots)} shots ({plan.target_duration_s:.1f}s), "
        f"LUT={plan.color.lut_filename}, motion_gfx={plan.motion_graphics.enabled}."
    )

    # Stage 05–08: Multi-Engine Execution (Beats, Color/LUT, Vulkan wgpu check, GSAP overlay, -14 LUFS)
    render_mode = "preview" if intent.get("render_quality_preset") == "preview" else "final"
    if progress_cb:
        progress_cb("vfx_audio_cap", "Executing multi-engine color, beat sync, VFX, and EBU R128 mastering...")
    exec_art = execute_autonomous_plan(
        plan=plan,
        report=footage_rep,
        catalog=catalog,
        work_dir=scratch / "pass_0_exec",
        high_res=(render_mode != "preview"),
    )
    decisions.append(
        f"Multi-Engine Execution ({', '.join(exec_art.engines_executed)}): "
        f"audio={exec_art.audio_lufs_report.get('final_lufs')} LUFS / {exec_art.audio_lufs_report.get('peak_dbtp')} dBTP."
    )

    # Stage 10 (Candidate 0): Authoritative Worker Render
    tl_id, tl_rev, art, art_path = _assemble_and_render_in_worker(
        bridge=bridge,
        project_id=project_id,
        plan=plan,
        exec_art=exec_art,
        render_mode=render_mode,
        progress_cb=progress_cb,
    )

    # Stage 09: Autonomous Quality Evaluation & Bounded 1-Pass Refinement
    if progress_cb:
        progress_cb("qc", "Inspecting rendered frames, decode integrity, and loudness...")
    eval_rep = evaluate_rendered_video(
        video_path=Path(art_path),
        plan=plan,
        work_dir=scratch / "pass_0_qc",
        ai_hub=ai_hub,
        beats_s=exec_art.beats_used_s,
    )
    decisions.append(
        f"QC Pass 1 ({eval_rep.evaluator_provider}): score={eval_rep.overall_score}/100, "
        f"rec={eval_rep.recommended_refinement}."
    )

    refined_applied = False
    refined_plan, should_refine = apply_bounded_refinement(plan, eval_rep)
    if should_refine:
        if progress_cb:
            progress_cb("qc", "Applying bounded refinement and re-rendering master...")
        exec_art2 = execute_autonomous_plan(
            plan=refined_plan,
            report=footage_rep,
            catalog=catalog,
            work_dir=scratch / "pass_1_exec",
            high_res=(render_mode != "preview"),
        )
        tl_id2, tl_rev2, art2, art_path2 = _assemble_and_render_in_worker(
            bridge=bridge,
            project_id=project_id,
            plan=refined_plan,
            exec_art=exec_art2,
            render_mode=render_mode,
            progress_cb=progress_cb,
        )
        eval_rep2 = evaluate_rendered_video(
            video_path=Path(art_path2),
            plan=refined_plan,
            work_dir=scratch / "pass_1_qc",
            ai_hub=ai_hub,
            beats_s=exec_art2.beats_used_s,
        )
        if eval_rep2.technical_passed and (eval_rep2.overall_score >= eval_rep.overall_score or not eval_rep.technical_passed):
            plan, exec_art, tl_id, tl_rev, art, art_path, eval_rep = (
                refined_plan, exec_art2, tl_id2, tl_rev2, art2, art_path2, eval_rep2
            )
            refined_applied = True
            decisions.append(f"Refinement accepted: QC Pass 2 score={eval_rep2.overall_score}/100.")
        else:
            decisions.append(f"Refinement skipped after comparison (Pass 1 kept: {eval_rep.overall_score} vs {eval_rep2.overall_score}).")

    if ai_hub.event_log:
        ai_summary = ", ".join(f"{e['task_kind']}=>{e['provider']}:{e['model']}({e['ok']})" for e in ai_hub.event_log)
        decisions.append(f"AI Telemetry: {ai_summary}")

    return AutonomousPipelineResult(
        project_id=project_id,
        timeline_id=tl_id,
        timeline_revision=tl_rev,
        artifact=art,
        artifact_path=art_path,
        footage_report=footage_rep,
        production_plan=plan,
        execution_artifacts=exec_art,
        evaluation=eval_rep,
        refinement_applied=refined_applied,
        decisions_log=decisions,
    )
