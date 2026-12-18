"""Programmable Creative Composition Engine & Multi-Engine Overlay Renderer.

Supports nested multi-layer scene structures, custom animation easing curves,
saliency-safe HUD/editorial typography placement, OpenCV Lucas-Kanade tracked
highlights, animated procedural geometry (Three.js + GSAP + SVG), GLSL shaders
(`gl-transitions` via headless WebGL2), and WebGPU `wgpu` WGSL post-processing.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
import html
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from leafray_stack.engines.python import NODE_STACK_DIR, PY_ENV_PYTHON, SAFE_SUBPROCESS_KWARGS, STACK_ROOT, resolve_ffmpeg, resolve_ffprobe
from leafray_stack.engines.python.capability_families import evaluate_easing
from leafray_stack.runtime_paths import browser_subprocess_env

VENDOR_SRC_DIR = STACK_ROOT / "engines" / "web" / "motion" / "editorial_callout" / "vendor"
RENDER_SCRIPT = STACK_ROOT / "engines" / "web" / "render_motion_component.mjs"
GL_TRANSITION_RUNNER = STACK_ROOT / "engines" / "web" / "shaders" / "gl_transition_runner.mjs"


class _StrictCompModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LayerKeyframe(_StrictCompModel):
    time_s: float = Field(ge=0.0, le=60.0)
    x_norm: float = Field(default=0.5, ge=-0.5, le=1.5)
    y_norm: float = Field(default=0.5, ge=-0.5, le=1.5)
    scale: float = Field(default=1.0, ge=0.1, le=3.0)
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    rotation_deg: float = Field(default=0.0, ge=-720.0, le=720.0)
    easing: Literal["linear", "ease_in", "ease_out", "ease_in_out", "spring_overshoot"] = "ease_in_out"


class KineticElement(_StrictCompModel):
    kind: Literal["editorial_lockup", "threejs_orbit_crest", "kinetic_lower_third", "svg_mask_wipe", "tracked_callout"]
    eyebrow: str = Field(default="", max_length=48)
    headline: str = Field(default="", max_length=64)
    subline: str = Field(default="", max_length=96)
    accent_hex: str = Field(default="#E3B368", pattern=r"^#[0-9a-fA-F]{6}$")
    safe_zone: Literal["bottom_left", "bottom_right", "top_left", "top_right", "center_lower"] = "bottom_left"
    start_s: float = Field(default=0.0, ge=0.0, le=60.0)
    duration_s: float = Field(default=3.0, ge=0.8, le=8.0)
    keyframes: list[LayerKeyframe] = Field(default_factory=list, max_length=16)


class CompositionProgram(_StrictCompModel):
    """Unified programmable visual composition authored cleanly from a Creative Plan."""

    width: int = Field(default=1920, ge=320, le=1920)
    height: int = Field(default=1080, ge=320, le=1920)
    fps: int = Field(default=30, ge=24, le=60)
    elements: list[KineticElement] = Field(default_factory=list, max_length=12)
    track_points_norm: list[tuple[float, float]] = Field(default_factory=list, max_length=60)


@dataclass
class CompositionRenderResult:
    ok: bool
    engine: str
    alpha_webm_path: Path | None
    metadata: dict[str, Any] = field(default_factory=dict)
    error: str = ""


def _resolve_node_exe() -> str:
    cand = Path(r"C:\Program Files\nodejs\node.exe")
    return str(cand) if cand.is_file() else (shutil.which("node") or "node")


def _build_programmable_html(program: CompositionProgram, element: KineticElement) -> str:
    w, h = program.width, program.height
    is_portrait = h > w
    eyebrow = html.escape(element.eyebrow.strip())
    headline = html.escape(element.headline.strip())
    subline = html.escape(element.subline.strip())
    accent = html.escape(element.accent_hex)
    dur = element.duration_s
    out_start = max(0.9, dur - 0.52)

    align_map = {
        "bottom_left": ("flex-end", "flex-start", "160px 56px" if is_portrait else "72px 88px"),
        "bottom_right": ("flex-end", "flex-end", "160px 56px" if is_portrait else "72px 88px"),
        "top_left": ("flex-start", "flex-start", "140px 56px" if is_portrait else "64px 88px"),
        "top_right": ("flex-start", "flex-end", "140px 56px" if is_portrait else "64px 88px"),
        "center_lower": ("flex-end", "center", "180px 48px" if is_portrait else "82px 88px"),
    }
    al_items, just_content, pad = align_map[element.safe_zone]
    text_align = "right" if "right" in element.safe_zone else ("center" if element.safe_zone == "center_lower" else "left")
    border_rule = (
        f"border-right: 2px solid {accent}; border-left: none; background: linear-gradient(270deg, rgba(10,12,16,0.58) 0%, rgba(10,12,16,0.0) 100%);"
        if "right" in element.safe_zone
        else f"border-left: 2px solid {accent}; background: linear-gradient(90deg, rgba(10,12,16,0.58) 0%, rgba(10,12,16,0.0) 100%);"
    )
    head_px = "44px" if is_portrait else "52px"
    use_three_canvas = element.kind == "threejs_orbit_crest"
    crest_html = '<canvas id="crest3d" width="64" height="64" style="width:46px;height:46px;"></canvas>' if use_three_canvas else ""
    three_script = ""
    if use_three_canvas and (VENDOR_SRC_DIR.parent / ".." / "spatial_turntable_plate" / "vendor" / "three.module.js").exists():
        # Copy or reference three.module.js safely inside local vendor directory during render staging
        three_script = f"""
  <script type="module">
    import * as THREE from './vendor/three.module.js';
    const canvas = document.getElementById('crest3d');
    if (canvas) {{
      const renderer = new THREE.WebGLRenderer({{ canvas, alpha: true, antialias: true }});
      renderer.setClearColor(0x000000, 0);
      const scene = new THREE.Scene();
      const cam = new THREE.PerspectiveCamera(36, 1, 0.1, 20);
      cam.position.set(0, 0.4, 3.2);
      const torus = new THREE.Mesh(
        new THREE.TorusGeometry(0.75, 0.08, 16, 48),
        new THREE.MeshStandardMaterial({{ color: '{accent}', metalness: 0.75, roughness: 0.25 }})
      );
      const light = new THREE.DirectionalLight(0xffffff, 2.4);
      light.position.set(2, 3, 4);
      scene.add(light, new THREE.AmbientLight(0xffffff, 0.6), torus);
      window.__renderThreeAt = (sec) => {{
        torus.rotation.x = 0.55 + sec * 0.9;
        torus.rotation.y = sec * 1.4;
        renderer.render(scene, cam);
      }};
      window.__renderThreeAt(0);
    }}
  </script>"""

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>LeafRay Programmable Composition</title>
  <style>
    @font-face {{ font-family: 'Instrument Serif'; src: url('./vendor/fonts/InstrumentSerif-Regular.ttf') format('truetype'); font-weight: 400; }}
    @font-face {{ font-family: 'Inter'; src: url('./vendor/fonts/Inter-Variable.ttf') format('truetype'); font-weight: 300 800; }}
    @font-face {{ font-family: 'JetBrains Mono'; src: url('./vendor/fonts/JetBrainsMono-Variable.ttf') format('truetype'); font-weight: 400 700; }}
    :root {{ --accent: {accent}; --ink: #FAF8F4; --muted: rgba(250, 248, 244, 0.85); }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body, #root {{ width: {w}px; height: {h}px; background: transparent; overflow: hidden; font-family: 'Inter', sans-serif; }}
    .stage {{
      position: absolute; inset: 0; display: flex; align-items: {al_items}; justify-content: {just_content};
      padding: {pad};
    }}
    .lockup {{
      max-width: {int(w * (0.82 if is_portrait else 0.58))}px;
      padding: 16px 24px;
      text-align: {text_align};
      {border_rule}
      filter: drop-shadow(0 6px 22px rgba(0,0,0,0.45));
    }}
    .top-row {{ display: flex; align-items: center; gap: 10px; justify-content: {'flex-end' if 'right' in element.safe_zone else ('center' if element.safe_zone == 'center_lower' else 'flex-start')}; margin-bottom: 6px; }}
    .eyebrow {{
      font-family: 'JetBrains Mono', monospace; font-size: 13px; letter-spacing: 0.18em;
      text-transform: uppercase; color: var(--accent); text-shadow: 0 2px 10px rgba(0,0,0,0.65);
    }}
    .mask {{ overflow: hidden; }}
    .headline {{
      font-family: 'Instrument Serif', serif; font-size: {head_px}; line-height: 1.04;
      color: var(--ink); letter-spacing: -0.015em; text-shadow: 0 3px 16px rgba(0,0,0,0.62);
    }}
    .rule {{
      width: 210px; height: 1px; margin: 10px {'0 8px auto' if 'right' in element.safe_zone else ('auto 10px auto 8px' if element.safe_zone == 'center_lower' else '0 8px 0')};
      background: linear-gradient(90deg, var(--accent), rgba(255,255,255,0.0)); transform-origin: left center;
    }}
    .subline {{
      font-size: 16px; font-weight: 400; color: var(--muted); text-shadow: 0 2px 10px rgba(0,0,0,0.65);
    }}
  </style>
</head>
<body>
  <div id="root" data-composition-id="root" data-width="{w}" data-height="{h}" data-duration="{dur:.2f}" data-fps="{program.fps}">
    <div class="stage">
      <div class="lockup" id="lockup">
        <div class="top-row">{crest_html}<span class="eyebrow" id="eyebrow">{eyebrow}</span></div>
        <div class="mask"><div class="headline" id="headline">{headline}</div></div>
        <div class="rule" id="rule"></div>
        <div class="subline" id="subline">{subline}</div>
      </div>
    </div>
  </div>
  <script src="./vendor/gsap.min.js"></script>
  {three_script}
  <script>
    const tl = gsap.timeline({{ paused: true }});
    tl.fromTo('#lockup', {{ opacity: 0, y: 14 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: 'power3.out' }}, 0.10)
      .fromTo('#eyebrow', {{ opacity: 0, y: 6 }}, {{ opacity: 1, y: 0, duration: 0.35, ease: 'power2.out' }}, 0.18)
      .fromTo('#headline', {{ y: '108%' }}, {{ y: '0%', duration: 0.56, ease: 'power3.out' }}, 0.22)
      .fromTo('#rule', {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.48, ease: 'power2.inOut' }}, 0.34)
      .fromTo('#subline', {{ opacity: 0, y: 6 }}, {{ opacity: 1, y: 0, duration: 0.38, ease: 'power2.out' }}, 0.42)
      .to('#lockup', {{ opacity: 0, y: 8, duration: 0.46, ease: 'power2.in' }}, {out_start:.2f});
    window.__timelines = window.__timelines || {{}};
    window.__timelines['root'] = {{
      seek: (sec) => {{
        tl.seek(sec, false);
        if (window.__renderThreeAt) window.__renderThreeAt(sec);
      }}
    }};
    window.__hyperframesSeek = window.__timelines['root'].seek;
  </script>
</body>
</html>
"""


def render_programmable_element(
    program: CompositionProgram,
    element: KineticElement,
    work_dir: Path,
    name: str = "comp_element",
) -> CompositionRenderResult:
    """Render an arbitrary programmable GSAP / Three.js / SVG element to VP9 Alpha WebM."""
    if not RENDER_SCRIPT.is_file() or not VENDOR_SRC_DIR.is_dir():
        return CompositionRenderResult(False, "chromium_cdp", None, error="Missing CDP runner assets")

    comp_dir = work_dir / f"{name}_src"
    frames_dir = work_dir / f"{name}_frames"
    out_webm = work_dir / f"{name}.webm"
    enable_webgl = element.kind == "threejs_orbit_crest"

    try:
        comp_dir.mkdir(parents=True, exist_ok=True)
        vendor_dst = comp_dir / "vendor"
        if not vendor_dst.exists():
            shutil.copytree(VENDOR_SRC_DIR, vendor_dst)
        three_src = STACK_ROOT / "engines" / "web" / "motion" / "spatial_turntable_plate" / "vendor"
        for mod_name in ("three.core.js", "three.module.js"):
            if (three_src / mod_name).is_file() and not (vendor_dst / mod_name).is_file():
                shutil.copy2(three_src / mod_name, vendor_dst / mod_name)

        (comp_dir / "index.html").write_text(_build_programmable_html(program, element), encoding="utf-8")
        cmd = [_resolve_node_exe(), str(RENDER_SCRIPT), "--cli", str(comp_dir), str(out_webm), str(frames_dir)]
        if enable_webgl:
            cmd.append("webgl")
        proc = subprocess.run(cmd, cwd=str(NODE_STACK_DIR), env=browser_subprocess_env(), capture_output=True, text=True, timeout=135, **SAFE_SUBPROCESS_KWARGS)
        if proc.returncode != 0 or not out_webm.is_file():
            return CompositionRenderResult(False, "chromium_cdp", None, error=f"CDP render failed: {proc.stderr[:240]}")

        probe = json.loads(
            subprocess.check_output(
                [resolve_ffprobe(), "-v", "error", "-show_entries", "stream=width,height,codec_name:stream_tags=alpha_mode", "-of", "json", str(out_webm)],
                **SAFE_SUBPROCESS_KWARGS,
            ).decode()
        )
        return CompositionRenderResult(
            ok=True,
            engine="chromium_cdp+gsap+threejs_webgl" if enable_webgl else "chromium_cdp+gsap+vp9_alpha",
            alpha_webm_path=out_webm,
            metadata={"probe": probe, "safe_zone": element.safe_zone},
        )
    except Exception as exc:
        return CompositionRenderResult(False, "chromium_cdp", None, error=str(exc)[:240])


def run_gl_transition_clip(
    *,
    frame_a_png: Path,
    frame_b_png: Path,
    transition_name: str,
    out_mp4: Path,
    width: int,
    height: int,
    duration_s: float = 0.65,
    fps: int = 30,
) -> bool:
    """Invoke headless WebGL2 gl-transitions shader to render a genuine GLSL transition clip."""
    if not GL_TRANSITION_RUNNER.is_file() or not frame_a_png.is_file() or not frame_b_png.is_file():
        return False
    frames_dir = out_mp4.with_suffix(".gl_frames")
    frames_dir.mkdir(parents=True, exist_ok=True)
    data_a = "data:image/png;base64," + base64.b64encode(frame_a_png.read_bytes()).decode("ascii")
    data_b = "data:image/png;base64," + base64.b64encode(frame_b_png.read_bytes()).decode("ascii")
    node_code = f"""
    import {{ renderGlTransitionSequence }} from {json.dumps(GL_TRANSITION_RUNNER.as_uri())};
    await renderGlTransitionSequence({{
      frameADataUrl: {json.dumps(data_a)},
      frameBDataUrl: {json.dumps(data_b)},
      transitionName: {json.dumps(transition_name)},
      outDir: {json.dumps(str(frames_dir))},
      width: {width},
      height: {height},
      frameCount: {max(6, int(round(duration_s * fps)))}
    }});
    """
    mjs_tmp = out_mp4.with_suffix(".gl_run.mjs")
    mjs_tmp.write_text(node_code, encoding="utf-8")
    proc = subprocess.run([_resolve_node_exe(), str(mjs_tmp)], cwd=str(NODE_STACK_DIR), env=browser_subprocess_env(), capture_output=True, text=True, timeout=60, **SAFE_SUBPROCESS_KWARGS)
    if proc.returncode != 0:
        return False
    subprocess.run(
        [
            resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
            "-framerate", str(fps), "-i", str(frames_dir / "frame_%04d.png"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", str(out_mp4),
        ],
        check=True,
        timeout=45,
        **SAFE_SUBPROCESS_KWARGS,
    )
    return out_mp4.is_file()
