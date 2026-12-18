"""Subprocess entrypoint for executing LEAFRAY Pro Studio inside PY_ENV_PYTHON."""

from __future__ import annotations

import inspect
import json
import os
from pathlib import Path
import sys

from leafray_stack.autonomous.local_inference import wait_for_inference_slot
from leafray_stack.runtime_paths import configure_runtime_paths

from .pro_director import run_pro_studio_workflow


def main() -> int:
    configure_runtime_paths()
    if len(sys.argv) < 2:
        print("Usage: python -B -m leafray_stack.pro_studio.worker_runner <config.json>", file=sys.stderr)
        return 2
    cfg_path = Path(sys.argv[1]).resolve()
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    creative_choices = cfg.get("creative_choices") or {}
    if creative_choices:
        os.environ["LEAFRAY_CREATIVE_CHOICES_JSON"] = json.dumps(creative_choices)
    if cfg.get("bollywood_sounds"):
        os.environ["LEAFRAY_BOLLYWOOD_SOUNDS"] = "1"
    else:
        os.environ.pop("LEAFRAY_BOLLYWOOD_SOUNDS", None)
    extra_kwargs = {}
    sig_params = inspect.signature(run_pro_studio_workflow).parameters
    if "creative_choices" in sig_params:
        extra_kwargs["creative_choices"] = creative_choices
    if "visual_archetype" in sig_params:
        extra_kwargs["visual_archetype"] = str(cfg.get("visual_archetype", "auto") or "auto")
    with wait_for_inference_slot(300):
        report = run_pro_studio_workflow(
            benchmark_id=str(cfg["benchmark_id"]),
            source_paths=[Path(p) for p in cfg["source_paths"]],
            user_prompt=str(cfg["user_prompt"]),
            out_dir=Path(cfg["out_dir"]),
            width=int(cfg.get("width", 1920)),
            height=int(cfg.get("height", 1080)),
            prefer_qsv=bool(cfg.get("prefer_qsv", True)),
            user_feedback=str(cfg.get("user_feedback", "")),
            template_id=str(cfg.get("template_id", "")),
            voiceover_text=str(cfg.get("voiceover_text", "")),
            denoise_dialogue=bool(cfg.get("denoise_dialogue", False)),
            enable_depth_parallax=bool(cfg.get("enable_depth_parallax", False)),
            asr_backend=str(cfg.get("asr_backend", "auto") or "auto"),
            llm_backend=str(cfg.get("llm_backend", "llama_cpp") or "llama_cpp"),
            **extra_kwargs,
        )
    out_report = Path(cfg["report_path"])
    out_report.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("PRO_STUDIO_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
