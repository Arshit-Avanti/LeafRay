"""Test A — Live Read-Only Verification of Integrated LeafRay Worker Readiness
Attempts the exact assignment ('FROM CHAOS TO CREATION' custom motion design without stock footage)
against Codex's leafray_worker using an isolated temporary DB under D:\\LeafRayData\\temp\\ag02_test_a_probe.
Modifies ZERO files in Codex's active worktree.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import shutil
import sys

CODEX_WORKTREE = Path(r"C:\Users\Arshit Anand\.codex\worktrees\leafray-cx01\LeafRay")
sys.path.insert(0, str(CODEX_WORKTREE))

from leafray_worker.components import component_catalog
from leafray_worker.effects import render_capabilities
from leafray_worker.errors import WorkerError
from leafray_worker.production import ProductionRequest, submit_production
from leafray_worker.templates import CreativeIntent
from leafray_worker.worker import LeafRayWorker

OUT_JSON = Path(r"D:\LeafRayData\ag02\professional_motion_design_test\TEST_A_WORKER_PROBE.json")
OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
PROBE_ROOT = Path(r"D:\LeafRayData\temp\ag02_test_a_probe")
if PROBE_ROOT.exists():
    shutil.rmtree(PROBE_ROOT, ignore_errors=True)
PROBE_ROOT.mkdir(parents=True, exist_ok=True)


def run_probe() -> None:
    results = {
        "codex_worktree": str(CODEX_WORKTREE),
        "effects_render_capabilities": render_capabilities(),
        "component_catalog": component_catalog(),
        "empty_asset_custom_generation_attempt": None,
        "dummy_prompt_production_attempt": None,
    }

    worker = LeafRayWorker(data_root=PROBE_ROOT)
    worker.startup()
    try:
        (PROBE_ROOT / "proj").mkdir(parents=True, exist_ok=True)
        proj = worker.repo.create_project(project_id="test-a-motion", name="Test A Motion Design", workspace_root=PROBE_ROOT / "proj")
        pid = proj["project_id"]
        intent = CreativeIntent(
            prompt="FROM CHAOS TO CREATION — experimental 18s 3D motion design brand film for LEAFRAY",
            niche="motion-design",
            template_id="custom-video-generation",
            brand_name="LEAFRAY",
            platform="YouTube",
            target_duration_seconds=18,
            aspect_ratio="16:9",
        )
        # 1. Try submitting with 0 assets (pure procedural motion design from prompt, no stock footage)
        try:
            ProductionRequest(asset_ids=[], intent=intent)
            results["empty_asset_custom_generation_attempt"] = {"accepted": True}
        except Exception as exc:
            results["empty_asset_custom_generation_attempt"] = {
                "accepted": False,
                "error_type": type(exc).__name__,
                "error": str(exc)[:400],
            }

        # 2. Try submitting empty asset list via model_construct directly into worker submit_production
        try:
            fake_req = ProductionRequest.model_construct(
                asset_ids=[],
                intent=intent,
                prefer_qsv=True,
                creative_advice=None,
            )
            submit_production(worker, pid, fake_req, "probe-test-a")
            results["dummy_prompt_production_attempt"] = {"accepted": True}
        except WorkerError as we:
            results["dummy_prompt_production_attempt"] = {
                "accepted": False,
                "worker_failure": str(getattr(we, "failure", type(we).__name__)),
                "message": str(we),
            }
        except Exception as exc:
            results["dummy_prompt_production_attempt"] = {
                "accepted": False,
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
    finally:
        worker.shutdown_sync()

    OUT_JSON.write_text(json.dumps(results, indent=2), encoding="utf-8")
    shutil.rmtree(PROBE_ROOT, ignore_errors=True)
    print("TEST_A_PROBE_SAVED:", OUT_JSON)
    print("EMPTY_ASSET_RESULT:", results["empty_asset_custom_generation_attempt"])
    print("DUMMY_ASSET_RESULT:", results["dummy_prompt_production_attempt"])
    print("EXTERNAL_RENDERERS:", results["component_catalog"]["external_renderers"])


if __name__ == "__main__":
    run_probe()
