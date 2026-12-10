"""Bounded Dynamic Creative Component & Custom Capability Generator.

Supports AI-synthesized declarative WGSL optical shaders, keyframed GSAP/Three.js
programmable compositions, and reusable verified component persistence at ₹0
without evaluating arbitrary code strings or altering core backend source.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import subprocess
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from leafray_stack.engines.python import PY_ENV_PYTHON, SAFE_SUBPROCESS_KWARGS, resolve_ffprobe

from .ai_provider import AIProviderHub
from .composition_engine import CompositionProgram, KineticElement, render_programmable_element
from .creative_programmer import (
    CreativeArtifactResult,
    CreativeAuthorSpec,
    author_and_verify_component,
)

STACK_ROOT = Path(__file__).resolve().parents[1]
CUSTOM_STORE_DIR = Path(r"D:\LeafRayData\ag02\acquired_resources\custom_components")


class _StrictSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CustomOpticalSpec(_StrictSpec):
    name: str = Field(default="custom_filmic_optical", max_length=64)
    grain_amp: float = Field(default=0.022, ge=0.0, le=0.08)
    aberration_px: float = Field(default=1.4, ge=0.0, le=4.0)
    halation_strength: float = Field(default=0.14, ge=0.0, le=0.45)
    vignette_strength: float = Field(default=0.18, ge=0.0, le=0.45)


class CustomKineticSpec(_StrictSpec):
    name: str = Field(default="custom_editorial_typography", max_length=64)
    style: Literal["editorial_callout", "threejs_accent"] = "editorial_callout"
    width: int = Field(default=1920, ge=320, le=1920)
    height: int = Field(default=1080, ge=320, le=1920)
    fps: int = Field(default=30, ge=24, le=60)
    duration_s: float = Field(default=3.2, ge=1.5, le=6.0)
    safe_zone: Literal["bottom_left", "bottom_right", "top_left", "top_right", "center_lower"] = "bottom_left"
    eyebrow: str = Field(default="", max_length=48)
    headline: str = Field(default="", max_length=64)
    subline: str = Field(default="", max_length=96)
    accent_hex: str = Field(default="#E3B368", pattern=r"^#[0-9a-fA-F]{6}$")


@dataclass
class CustomCapabilityOutput:
    ok: bool
    kind: str
    engine: str
    output_path: Path | None
    metadata: dict[str, Any]
    error: str = ""


def _record_custom_component(spec_name: str, kind: str, engine: str, payload: dict[str, Any], out_path: Path) -> None:
    try:
        CUSTOM_STORE_DIR.mkdir(parents=True, exist_ok=True)
        sha = hashlib.sha256(out_path.read_bytes()).hexdigest()[:16]
        entry_path = CUSTOM_STORE_DIR / f"{spec_name}_{sha}.json"
        entry_path.write_text(
            json.dumps({"name": spec_name, "kind": kind, "engine": engine, "artifact_sha16": sha, "spec": payload}, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def execute_custom_kinetic(spec: CustomKineticSpec, work_dir: Path) -> CustomCapabilityOutput:
    """Compile and validate a dynamic GSAP / Three.js programmable overlay."""
    elem_kind = "threejs_orbit_crest" if spec.style == "threejs_accent" else "editorial_lockup"
    prog = CompositionProgram(
        width=spec.width,
        height=spec.height,
        fps=spec.fps,
        elements=[
            KineticElement(
                kind=elem_kind,
                eyebrow=spec.eyebrow,
                headline=spec.headline,
                subline=spec.subline,
                accent_hex=spec.accent_hex,
                safe_zone=spec.safe_zone,
                start_s=0.0,
                duration_s=spec.duration_s,
            )
        ],
    )
    res = render_programmable_element(prog, prog.elements[0], work_dir, name=spec.name)
    if not res.ok or res.alpha_webm_path is None:
        return CustomCapabilityOutput(False, "custom_kinetic", res.engine, None, {}, res.error)

    _record_custom_component(spec.name, "custom_kinetic", res.engine, spec.model_dump(mode="json"), res.alpha_webm_path)
    return CustomCapabilityOutput(
        ok=True,
        kind="custom_kinetic",
        engine=res.engine,
        output_path=res.alpha_webm_path,
        metadata={"probe": res.metadata.get("probe"), "safe_zone": spec.safe_zone, "spec": spec.model_dump(mode="json")},
    )


def execute_custom_authored(
    spec: CreativeAuthorSpec,
    work_dir: Path,
    *,
    ai_hub: AIProviderHub | None = None,
    render_final: bool = True,
) -> CreativeArtifactResult:
    """Author, statically verify, sandbox-compile, inspect, and persist a custom component."""
    return author_and_verify_component(spec, work_dir, ai_hub=ai_hub, render_final=render_final)


def execute_custom_optical(
    spec: CustomOpticalSpec,
    sample_png_in: Path,
    sample_png_out: Path,
) -> CustomCapabilityOutput:
    """Validate & execute a declarative CustomOpticalSpec on Vulkan wgpu WGSL."""
    code = f"""
import pathlib, sys
import numpy as np
from PIL import Image
sys.path.insert(0, {repr(str(STACK_ROOT.parent))})
from leafray_stack.engines.web.shaders.wgpu_shader_pass import run_wgsl_filmic_pass
img = np.array(Image.open({repr(str(sample_png_in))}).convert("RGBA"), dtype=np.uint8)
out, info = run_wgsl_filmic_pass(
    img,
    grain_amp={spec.grain_amp:.4f},
    aberration_px={spec.aberration_px:.3f},
    halation_strength={spec.halation_strength:.3f},
    vignette_strength={spec.vignette_strength:.3f},
    time_s=0.5,
)
Image.fromarray(out, mode="RGBA").save({repr(str(sample_png_out))})
print("WGSL_PASS_OK", info)
"""
    try:
        proc = subprocess.run([str(PY_ENV_PYTHON), "-B", "-c", code], capture_output=True, text=True, timeout=45, **SAFE_SUBPROCESS_KWARGS)
        if proc.returncode != 0 or not sample_png_out.is_file():
            return CustomCapabilityOutput(False, "custom_optical", "wgpu_vulkan_wgsl", None, {}, proc.stderr[:240])
        _record_custom_component(spec.name, "custom_optical", "wgpu_vulkan_wgsl", spec.model_dump(mode="json"), sample_png_out)
        return CustomCapabilityOutput(
            ok=True,
            kind="custom_optical",
            engine="wgpu_vulkan_wgsl",
            output_path=sample_png_out,
            metadata={"spec": spec.model_dump(mode="json")},
        )
    except Exception as exc:
        return CustomCapabilityOutput(False, "custom_optical", "wgpu_vulkan_wgsl", None, {}, str(exc)[:240])
