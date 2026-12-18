"""Autonomous Creative Programmer for Sandboxed Custom Motions, Shaders, Typography & Procedural Scenes.

Allows LeafRay's AI director (or deterministic parametric synthesis fallback) to author new:
1. Interactive HTML/CSS/SVG/GSAP/Three.js/Anime.js/D3 HyperFrames motion scenes -> VP9 Alpha WebM
2. GLSL fragment transitions/effects executed & inspected in headless WebGL2 Chromium
3. WGSL WebGPU compute optical shaders compiled & executed on Vulkan `wgpu`

All generated source undergoes strict static AST/regex security validation, isolated sandbox
execution (zero network access, strict virtual vendor routing), runtime error/pixel inspection,
bounded 1-shot AI self-repair on compilation or visual defect, and SHA-256 cached persistence.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
import hashlib
import html
import json
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from leafray_stack.engines.python import (
    NODE_STACK_DIR,
    studio_python,
    SAFE_SUBPROCESS_KWARGS,
    STACK_ROOT,
    resolve_ffmpeg,
    resolve_ffprobe,
)
from leafray_stack.runtime_paths import browser_subprocess_env

from .ai_provider import AIProviderHub

COMPONENT_CACHE_DIR = Path(r"D:\LeafRayData\ag02\acquired_resources\custom_components")
RENDER_SCRIPT = STACK_ROOT / "engines" / "web" / "render_motion_component.mjs"
GL_TRANSITION_RUNNER = STACK_ROOT / "engines" / "web" / "shaders" / "gl_transition_runner.mjs"

ComponentKind = Literal[
    "html_motion_scene",
    "kinetic_typography",
    "threejs_scene",
    "svg_motion",
    "glsl_transition",
    "wgsl_compute",
]

_HTML_FORBIDDEN_PATTERNS: tuple[tuple[str, str], ...] = (
    ("external_url", r"(?i)\b(?:https?|wss?|ftp|file)://"),
    ("javascript_uri", r"(?i)\bjavascript:"),
    ("html_data_uri", r"(?i)data:text/html"),
    ("eval_call", r"\beval\s*\("),
    ("dynamic_function", r"\bnew\s+Function\b"),
    ("dynamic_import", r"\bimport\s*\("),
    ("commonjs_require", r"\brequire\s*\("),
    ("node_process_access", r"\b(?:child_process|process\.env|process\.exit|fs\.\w+)"),
    ("network_client", r"(?i)\b(?:fetch\s*\(|XMLHttpRequest\b|WebSocket\b|EventSource\b|sendBeacon\b)"),
    ("storage_or_cookie", r"\b(?:document\.cookie|localStorage|sessionStorage|indexedDB)\b"),
    ("popup_or_frame", r"(?i)(?:window\.open\s*\(|<(?:iframe|object|embed)\b)"),
    ("inline_event_handler", r"(?i)\bon(?:error|load|click|mouseover)\s*="),
    ("path_traversal", r"\.\.[\\/]"),
)

_SHADER_FORBIDDEN_PATTERNS: tuple[tuple[str, str], ...] = (
    ("include_directive", r"(?i)#\s*include\b"),
    ("infinite_while", r"(?i)\bwhile\s*\("),
    ("path_traversal", r"\.\.[\\/]"),
)


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreativeAuthorSpec(_StrictModel):
    component_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{2,48}$")
    kind: ComponentKind = "html_motion_scene"
    creative_brief: str = Field(min_length=4, max_length=400)
    width: int = Field(default=1920, ge=128, le=1920)
    height: int = Field(default=1080, ge=128, le=1920)
    fps: int = Field(default=30, ge=12, le=60)
    duration_s: float = Field(default=3.0, ge=0.5, le=8.0)
    accent_hex: str = Field(default="#E3B368", pattern=r"^#[0-9a-fA-F]{6}$")
    safe_zone: Literal["bottom_left", "bottom_right", "top_left", "top_right", "center_lower", "center"] = "bottom_left"
    eyebrow: str = Field(default="", max_length=64)
    headline: str = Field(default="", max_length=80)
    subline: str = Field(default="", max_length=120)
    anchor_xy: tuple[float, float] | None = None
    style_hints: list[str] = Field(default_factory=list, max_length=8)


@dataclass
class CreativeArtifactResult:
    ok: bool
    component_id: str
    kind: str
    engine: str
    source_sha256: str = ""
    artifact_path: Path | None = None
    source_code: str = ""
    ai_authored: bool = False
    self_repaired: bool = False
    inspection: dict[str, Any] = field(default_factory=dict)
    security_violations: list[str] = field(default_factory=list)
    error: str = ""


def _resolve_node_exe() -> str:
    cand = Path(r"C:\Program Files\nodejs\node.exe")
    return str(cand) if cand.is_file() else (shutil.which("node") or "node")


def validate_generated_html_js(html_src: str) -> tuple[bool, list[str]]:
    """Enforce zero-network, zero-eval, strict vendor-only rules on AI-generated HTML/JS scenes."""
    issues: list[str] = []
    if not html_src or len(html_src) > 32_000:
        return False, ["Source missing or exceeds 32KB limit"]
    for label, pattern in _HTML_FORBIDDEN_PATTERNS:
        if re.search(pattern, html_src):
            issues.append(f"forbidden:{label}")
    # Check script src / module imports strictly target ./vendor/...
    for match in re.finditer(r"""(?is)<script[^>]+src\s*=\s*['"]([^'"]+)['"]""", html_src):
        src = match.group(1).strip()
        if not src.startswith("./vendor/"):
            issues.append(f"untrusted_script_src:{src[:40]}")
    for match in re.finditer(r"""from\s+['"]([^'"]+)['"]""", html_src):
        mod = match.group(1).strip()
        if not mod.startswith("./vendor/"):
            issues.append(f"untrusted_esm_import:{mod[:40]}")
    if 'id="root"' not in html_src and "id='root'" not in html_src:
        issues.append("missing_root_element")
    if 'data-composition-id="root"' not in html_src and "data-composition-id='root'" not in html_src:
        issues.append("missing_data_composition_id")
    if "__timelines" not in html_src and "__hyperframesSeek" not in html_src:
        issues.append("missing_deterministic_seek_hook")
    return (len(issues) == 0), issues


def validate_generated_glsl(glsl_src: str, *, mode: Literal["transition", "effect"] = "transition") -> tuple[bool, list[str]]:
    issues: list[str] = []
    if not glsl_src or len(glsl_src) > 12_000:
        return False, ["Shader missing or exceeds 12KB limit"]
    for label, pattern in _SHADER_FORBIDDEN_PATTERNS:
        if re.search(pattern, glsl_src):
            issues.append(f"forbidden:{label}")
    if mode == "transition":
        if "vec4 transition(" not in glsl_src:
            issues.append("missing_transition_entrypoint")
        if "getFromColor" not in glsl_src or "getToColor" not in glsl_src:
            issues.append("missing_from_or_to_color")
    return (len(issues) == 0), issues


def validate_generated_wgsl(wgsl_src: str) -> tuple[bool, list[str]]:
    issues: list[str] = []
    if not wgsl_src or len(wgsl_src) > 16_000:
        return False, ["WGSL missing or exceeds 16KB limit"]
    for label, pattern in _SHADER_FORBIDDEN_PATTERNS:
        if re.search(pattern, wgsl_src):
            issues.append(f"forbidden:{label}")
    for req in ("@compute", "fn main", "src_buf", "dst_buf"):
        if req not in wgsl_src:
            issues.append(f"missing:{req}")
    return (len(issues) == 0), issues


def _synthesize_fallback_html(spec: CreativeAuthorSpec) -> tuple[str, str]:
    """Generate distinct, bespoke GSAP/SVG/Three.js/Anime HTML composition deterministically."""
    from .cards import CARDS, EFFECTS, compose_card, compose_effect
    if spec.style_hints and spec.style_hints[0] in EFFECTS and spec.width >= spec.height:
        return compose_effect(spec.style_hints[0], spec)
    if spec.style_hints and spec.style_hints[0] in CARDS and spec.width >= spec.height:
        return compose_card(spec.style_hints[0], spec)
    w, h, fps, dur = spec.width, spec.height, spec.fps, spec.duration_s
    is_portrait = h > w
    accent = html.escape(spec.accent_hex)
    eye = html.escape(spec.eyebrow.strip() or "FEATURED")
    head = html.escape(spec.headline.strip() or "LeafRay Autonomous")
    sub = html.escape(spec.subline.strip())
    out_t = max(0.6, dur - 0.5)

    if spec.kind == "threejs_scene":
        body = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8" />
<style>
  @font-face {{ font-family: 'Inter'; src: url('./vendor/fonts/Inter-Variable.ttf') format('truetype'); }}
  @font-face {{ font-family: 'JetBrains Mono'; src: url('./vendor/fonts/JetBrainsMono-Variable.ttf') format('truetype'); }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body, #root {{ width: {w}px; height: {h}px; background: transparent; overflow: hidden; font-family: 'Inter', sans-serif; }}
  #hud {{ position: absolute; left: {60 if not is_portrait else 44}px; bottom: {64 if not is_portrait else 140}px; display: flex; align-items: center; gap: 18px;
         padding: 14px 22px; background: rgba(11,13,18,0.62); border-left: 3px solid {accent}; backdrop-filter: blur(8px); }}
  .eyebrow {{ font-family: 'JetBrains Mono', monospace; font-size: 12px; letter-spacing: 0.2em; color: {accent}; text-transform: uppercase; }}
  .head {{ font-size: {38 if not is_portrait else 32}px; font-weight: 600; color: #FAF8F4; margin-top: 2px; }}
  .sub {{ font-size: 15px; color: rgba(250,248,244,0.82); margin-top: 4px; }}
</style></head>
<body>
  <div id="root" data-composition-id="root" data-width="{w}" data-height="{h}" data-duration="{dur:.2f}" data-fps="{fps}">
    <div id="hud">
      <canvas id="c3d" width="96" height="96" style="width:72px;height:72px;"></canvas>
      <div><div class="eyebrow">{eye}</div><div class="head">{head}</div><div class="sub">{sub}</div></div>
    </div>
  </div>
  <script src="./vendor/gsap.min.js"></script>
  <script type="module">
    import * as THREE from './vendor/three.module.js';
    const canvas = document.getElementById('c3d');
    const renderer = new THREE.WebGLRenderer({{ canvas, alpha: true, antialias: true }});
    renderer.setClearColor(0x000000, 0);
    const scene = new THREE.Scene();
    const cam = new THREE.PerspectiveCamera(34, 1, 0.1, 20);
    cam.position.set(0, 0.2, 3.6);
    const knot = new THREE.Mesh(
      new THREE.TorusKnotGeometry(0.62, 0.16, 72, 16),
      new THREE.MeshStandardMaterial({{ color: '{accent}', metalness: 0.78, roughness: 0.22 }})
    );
    const keyL = new THREE.DirectionalLight(0xffffff, 2.5);
    keyL.position.set(2.4, 3.0, 4.0);
    scene.add(keyL, new THREE.AmbientLight(0xffffff, 0.65), knot);
    const tl = gsap.timeline({{ paused: true }});
    tl.fromTo('#hud', {{ opacity: 0, x: -28 }}, {{ opacity: 1, x: 0, duration: 0.45, ease: 'power3.out' }}, 0.08)
      .to('#hud', {{ opacity: 0, y: 12, duration: 0.42, ease: 'power2.in' }}, {out_t:.2f});
    window.__timelines = {{
      root: {{
        seek: (sec) => {{
          tl.seek(sec, false);
          knot.rotation.x = 0.4 + sec * 1.1;
          knot.rotation.y = sec * 1.65;
          renderer.render(scene, cam);
        }}
      }}
    }};
    window.__hyperframesSeek = window.__timelines.root.seek;
    window.__timelines.root.seek(0);
  </script>
</body></html>"""
        return body, "chromium_cdp+threejs_webgl+gsap"

    if spec.kind == "svg_motion":
        align_y = int(h * (0.14 if "top" in spec.safe_zone else 0.76))
        align_x = int(w * (0.52 if "right" in spec.safe_zone else 0.06))
        box_w = int(w * 0.42)
        body = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8" />
<style>
  @font-face {{ font-family: 'Instrument Serif'; src: url('./vendor/fonts/InstrumentSerif-Regular.ttf') format('truetype'); }}
  @font-face {{ font-family: 'JetBrains Mono'; src: url('./vendor/fonts/JetBrainsMono-Variable.ttf') format('truetype'); }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body, #root {{ width: {w}px; height: {h}px; background: transparent; overflow: hidden; }}
  .wrap {{ position: absolute; left: {align_x}px; top: {align_y}px; width: {box_w}px; padding: 14px 20px; background: linear-gradient(90deg, rgba(10,12,16,0.72), rgba(10,12,16,0.12)); }}
  .eye {{ font-family: 'JetBrains Mono', monospace; font-size: 13px; letter-spacing: 0.22em; color: {accent}; }}
  .title {{ font-family: 'Instrument Serif', serif; font-size: {48 if not is_portrait else 38}px; color: #FAF8F4; line-height: 1.05; margin-top: 4px; }}
  .sub {{ font-family: 'JetBrains Mono', monospace; font-size: 13px; color: rgba(250,248,244,0.82); margin-top: 6px; }}
</style></head>
<body>
  <div id="root" data-composition-id="root" data-width="{w}" data-height="{h}" data-duration="{dur:.2f}" data-fps="{fps}">
    <div class="wrap" id="card">
      <svg id="accentArc" width="{box_w - 40}" height="12" viewBox="0 0 400 12" style="display:block;margin-bottom:8px;">
        <path id="strokePath" d="M 0 6 L 380 6" stroke="{accent}" stroke-width="2.5" fill="none" stroke-dasharray="380" stroke-dashoffset="380" />
        <circle id="dotNode" cx="384" cy="6" r="4" fill="{accent}" />
      </svg>
      <div class="eye" id="eye">{eye}</div>
      <div class="title" id="title">{head}</div>
      <div class="sub" id="sub">{sub}</div>
    </div>
  </div>
  <script src="./vendor/gsap.min.js"></script>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    tl.fromTo('#card', {{ opacity: 0, y: 18 }}, {{ opacity: 1, y: 0, duration: 0.4, ease: 'power3.out' }}, 0.05)
      .to('#strokePath', {{ strokeDashoffset: 0, duration: 0.55, ease: 'power2.out' }}, 0.12)
      .fromTo('#dotNode', {{ scale: 0, transformOrigin: 'center center' }}, {{ scale: 1, duration: 0.3, ease: 'back.out(2)' }}, 0.52)
      .fromTo('#title', {{ opacity: 0, x: -12 }}, {{ opacity: 1, x: 0, duration: 0.42, ease: 'power3.out' }}, 0.18)
      .to('#card', {{ opacity: 0, y: 10, duration: 0.42, ease: 'power2.in' }}, {out_t:.2f});
    window.__timelines = {{ root: {{ seek: (sec) => tl.seek(sec, false) }} }};
    window.__hyperframesSeek = window.__timelines.root.seek;
  </script>
</body></html>"""
        return body, "chromium_cdp+svg+gsap"

    # html_motion_scene or kinetic_typography using Anime.js + Fonts + GSAP
    justify = "flex-end" if "right" in spec.safe_zone else ("center" if "center" in spec.safe_zone else "flex-start")
    items = "flex-start" if "top" in spec.safe_zone else ("center" if spec.safe_zone == "center" else "flex-end")
    body = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8" />
<style>
  @font-face {{ font-family: 'BarlowCondensed'; src: url('./vendor/fonts/BarlowCondensed-ExtraBoldItalic.ttf') format('truetype'); }}
  @font-face {{ font-family: 'Syne'; src: url('./vendor/fonts/Syne-Variable.ttf') format('truetype'); font-weight: 400 800; }}
  @font-face {{ font-family: 'Inter'; src: url('./vendor/fonts/Inter-Variable.ttf') format('truetype'); }}
  @font-face {{ font-family: 'JetBrains Mono'; src: url('./vendor/fonts/JetBrainsMono-Variable.ttf') format('truetype'); }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body, #root {{ width: {w}px; height: {h}px; background: transparent; overflow: hidden; font-family: 'Inter', sans-serif; }}
  .stage {{ position: absolute; inset: 0; display: flex; align-items: {items}; justify-content: {justify}; padding: 56px 76px; }}
  .plate {{ padding: 16px 24px; border-left: 3px solid {accent}; border-top: 1px solid rgba(255,255,255,0.12); background: linear-gradient(95deg, rgba(10,13,18,0.82), rgba(10,13,18,0.48)); backdrop-filter: blur(8px); border-radius: 3px; box-shadow: 0 14px 36px rgba(0,0,0,0.42); max-width: {int(w * 0.56)}px; }}
  .eyebrow {{ font-family: 'JetBrains Mono', monospace; font-size: 12px; letter-spacing: 0.24em; color: {accent}; text-transform: uppercase; }}
  .headline {{ font-family: 'BarlowCondensed', 'Syne', sans-serif; font-weight: 700; font-size: {64 if not is_portrait else 48}px; letter-spacing: 0.03em; color: #FAF8F4; line-height: 1.02; margin-top: 4px; text-shadow: 0 3px 14px rgba(0,0,0,0.55); }}
  .subline {{ font-size: 15px; color: rgba(250,248,244,0.88); margin-top: 6px; }}
  .rule {{ width: 160px; height: 2px; margin-top: 9px; background: {accent}; transform-origin: left center; }}
</style></head>
<body>
  <div id="root" data-composition-id="root" data-width="{w}" data-height="{h}" data-duration="{dur:.2f}" data-fps="{fps}">
    <div class="stage">
      <div class="plate" id="plate">
        <div class="eyebrow" id="eye">{eye}</div>
        <div class="headline" id="head">{head}</div>
        <div class="rule" id="rule"></div>
        <div class="subline" id="sub">{sub}</div>
      </div>
    </div>
  </div>
  <script src="./vendor/gsap.min.js"></script>
  <script>
    const hEl = document.getElementById('head');
    const rawWords = (hEl.textContent || '').trim().split(/\\s+/).filter(Boolean);
    hEl.textContent = '';
    const words = rawWords.map((w, i) => {{
      const sp = document.createElement('span');
      sp.style.display = 'inline-block';
      sp.textContent = w + (i < rawWords.length - 1 ? '\u00A0' : '');
      hEl.appendChild(sp);
      return sp;
    }});
    const tl = gsap.timeline({{ paused: true }});
    tl.fromTo('#plate', {{ opacity: 0, clipPath: 'inset(0 100% 0 0)' }}, {{ opacity: 1, clipPath: 'inset(0 0% 0 0)', duration: 0.45, ease: 'power3.out' }}, 0.06)
      .fromTo('#rule', {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.42, ease: 'expo.out' }}, 0.20)
      .fromTo(words, {{ opacity: 0, yPercent: 55, rotation: -2 }},
        {{ opacity: 1, yPercent: 0, rotation: 0, stagger: {{amount: 0.22}}, duration: 0.34, ease: 'power3.out' }}, 0.12)
      .to('#plate', {{ opacity: 0, y: 10, duration: 0.42, ease: 'power2.in' }}, {out_t:.2f});
    window.__timelines = {{ root: {{ seek: (sec) => tl.seek(sec, false) }} }};
    window.__hyperframesSeek = window.__timelines.root.seek;
  </script>
</body></html>"""
    return body, "chromium_cdp+gsap+kinetic_typography"


def _synthesize_fallback_glsl(spec: CreativeAuthorSpec) -> str:
    return """vec4 transition(vec2 uv) {
  vec2 d = uv - vec2(0.5);
  float dist = length(d);
  float wave = sin(dist * 24.0 - progress * 8.0) * 0.018 * sin(progress * 3.14159);
  vec2 p = clamp(uv + normalize(d + vec2(1e-5)) * wave, 0.0, 1.0);
  float mask = smoothstep(progress - 0.14, progress + 0.14, uv.x * 0.72 + (1.0 - dist) * 0.28);
  return mix(getFromColor(p), getToColor(p), 1.0 - mask);
}"""


def _synthesize_fallback_wgsl(spec: CreativeAuthorSpec) -> str:
    return """struct Params {
    width: u32,
    height: u32,
    p0: f32,
    p1: f32,
    p2: f32,
    p3: f32,
    time_s: f32,
    _pad: f32,
};
@group(0) @binding(0) var<uniform> params: Params;
@group(0) @binding(1) var<storage, read> src_buf: array<u32>;
@group(0) @binding(2) var<storage, read_write> dst_buf: array<u32>;

@compute @workgroup_size(16, 16)
fn main(@builtin(global_invocation_id) gid: vec3<u32>) {
    if (gid.x >= params.width || gid.y >= params.height) { return; }
    let idx = gid.y * params.width + gid.x;
    let v = src_buf[idx];
    let r = f32(v & 255u) / 255.0;
    let g = f32((v >> 8u) & 255u) / 255.0;
    let b = f32((v >> 16u) & 255u) / 255.0;
    let a = (v >> 24u) & 255u;
    let uv = vec2<f32>(f32(gid.x) / f32(params.width), f32(gid.y) / f32(params.height)) - vec2<f32>(0.5, 0.5);
    let vig = 1.0 - dot(uv, uv) * clamp(params.p0, 0.0, 0.45);
    let warm = clamp(vec3<f32>(r * (1.0 + params.p1 * 0.08), g, b * (1.0 - params.p1 * 0.05)) * vig, vec3<f32>(0.0), vec3<f32>(1.0));
    dst_buf[idx] = u32(warm.r * 255.0 + 0.5) | (u32(warm.g * 255.0 + 0.5) << 8u) | (u32(warm.b * 255.0 + 0.5) << 16u) | (a << 24u);
}"""


def _save_verified_component(spec: CreativeAuthorSpec, code_str: str, engine: str, artifact_path: Path | None) -> str:
    sha = hashlib.sha256(code_str.encode("utf-8")).hexdigest()
    try:
        COMPONENT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        entry = COMPONENT_CACHE_DIR / f"{spec.component_id}_{sha[:12]}.json"
        entry.write_text(
            json.dumps(
                {
                    "component_id": spec.component_id,
                    "kind": spec.kind,
                    "engine": engine,
                    "source_sha256": sha,
                    "artifact_path": str(artifact_path) if artifact_path else None,
                    "spec": spec.model_dump(mode="json"),
                    "source_code": code_str,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    except Exception:
        pass
    return sha


def _ai_generate_source(
    spec: CreativeAuthorSpec,
    ai_hub: AIProviderHub,
    *,
    repair_error: str | None = None,
    previous_code: str | None = None,
) -> tuple[str | None, str]:
    kind_guidance = {
        "html_motion_scene": "Complete HTML5 document with <div id=\"root\" data-composition-id=\"root\" data-width=... data-height=... data-duration=... data-fps=...> and window.__timelines.root.seek(sec). Only use ./vendor/gsap.min.js, ./vendor/anime.umd.min.js, ./vendor/d3.min.js, ./vendor/svg.min.js, or ./vendor/fonts/*.ttf.",
        "kinetic_typography": "Complete HTML5 typographic lockup with local ./vendor/fonts/InstrumentSerif-Regular.ttf / Syne-Variable.ttf / Inter-Variable.ttf / JetBrainsMono-Variable.ttf + GSAP timeline registered on window.__timelines.root.seek(sec).",
        "threejs_scene": "Complete HTML5 scene using <script type=\"module\"> import * as THREE from './vendor/three.module.js' with transparent WebGLRenderer({canvas, alpha:true}), animated 3D object driven by window.__timelines.root.seek(sec).",
        "svg_motion": "Complete HTML5 SVG + GSAP stroke/shape motion scene with <div id=\"root\" data-composition-id=\"root\" ...> and window.__timelines.root.seek(sec).",
        "glsl_transition": "GLSL fragment body implementing vec4 transition(vec2 uv) using getFromColor(vec2), getToColor(vec2), progress (0..1), ratio.",
        "wgsl_compute": "WGSL @compute @workgroup_size(16,16) fn main(@builtin(global_invocation_id) gid: vec3<u32>) using Params, src_buf: array<u32>, dst_buf: array<u32>.",
    }[spec.kind]

    prompt = (
        f"Author an original, high-craft {spec.kind} creative component for cinema/editorial video production (no generic wireframe boxes!).\n"
        f"Requirements: {kind_guidance}\n"
        "Craft guidelines:\n"
        "- Respect `spec.safe_zone` cleanly with soft translucent backdrop scrims (`rgba(10,12,16,0.68)` + subtle gradient mask) behind legible typography.\n"
        "- Pair fine SVG vector geometry/registration ticks or Three.js sculpted metallic/glass accent geometry & particles with crisp staggered GSAP `tl.fromTo`/`tl.to` entrance + hold + graceful fade-out ending 0.45s before `duration_s`.\n"
        "- When `anchor_xy` is supplied, subtly tether a slim SVG pointer/reticle or glow accent without covering the center action.\n"
        "Security rules: NO external URLs (http/https/ws), NO eval/Function/fetch/require, ONLY ./vendor/* local assets.\n"
        "Deterministic seek requirement: expose BOTH `window.__timelines = { root: { seek: (sec) => tl.seek(sec, false) } }; window.__hyperframesSeek = window.__timelines.root.seek;` and keep total element opacity >= 0.75 at midpoint (`duration_s * 0.5`). Keep code concise (<180 lines).\n"
        f"Spec: {json.dumps(spec.model_dump(mode='json'))}\n"
    )
    if repair_error:
        prompt += (
            f"\nREPAIR NEEDED: Prior attempt failed validation/runtime check with:\n{repair_error[:300]}\n"
            f"Fix cleanly while keeping the creative concept intact.\nPrior code:\n{(previous_code or '')[:2500]}\n"
        )

    schema = {
        "type": "object",
        "properties": {
            "source_code": {"type": "string"},
            "technique_summary": {"type": "string"},
        },
        "required": ["source_code", "technique_summary"],
    }
    res = ai_hub.request_structured(
        task_kind=f"autonomous_program_{spec.kind}",
        prompt=prompt,
        schema=schema,
        prefer_antigravity=True,
        effort="low",
        escalation_effort="low",
        max_output_tokens=2800,
        temperature=0.3,
    )
    if not res.ok:
        return None, ""
    code = str(res.payload.get("source_code") or "").strip()
    return (code or None), f"{res.provider}/{res.model}"


def author_and_verify_component(
    spec: CreativeAuthorSpec,
    work_dir: Path,
    *,
    ai_hub: AIProviderHub | None = None,
    probe_frame_a: Path | None = None,
    probe_frame_b: Path | None = None,
    render_final: bool = True,
) -> CreativeArtifactResult:
    """Author, statically validate, sandbox-compile, visually inspect, and cache a creative component."""
    work_dir.mkdir(parents=True, exist_ok=True)
    ai_authored = False
    self_repaired = False
    code: str | None = None
    engine_tag = "deterministic"

    if ai_hub is not None and ai_hub.requests_remaining > 0:
        code, engine_tag = _ai_generate_source(spec, ai_hub)
        if code:
            ai_authored = True

    def _run_attempt(candidate: str) -> tuple[bool, CreativeArtifactResult]:
        if spec.kind in ("html_motion_scene", "kinetic_typography", "threejs_scene", "svg_motion"):
            ok_sec, issues = validate_generated_html_js(candidate)
            if not ok_sec:
                return False, CreativeArtifactResult(
                    False, spec.component_id, spec.kind, "static_security_gate",
                    security_violations=issues, error="; ".join(issues),
                )
            comp_dir = work_dir / f"{spec.component_id}_src"
            frames_dir = work_dir / f"{spec.component_id}_frames"
            out_webm = work_dir / f"{spec.component_id}.webm"
            comp_dir.mkdir(parents=True, exist_ok=True)
            (comp_dir / "index.html").write_text(candidate, encoding="utf-8")
            use_webgl = (spec.kind == "threejs_scene" or "WebGLRenderer" in candidate
                         or engine_tag.startswith("leafray:fx-"))

            # 1. Fast 2-frame CDP probe checking console errors + non-empty visible alpha
            probe_cmd = [
                _resolve_node_exe(), str(RENDER_SCRIPT), "--cli",
                str(comp_dir), str(out_webm), str(frames_dir), "probe",
            ]
            if use_webgl:
                probe_cmd.append("webgl")
            if engine_tag.startswith("leafray:fx-"):
                probe_cmd.append("repeat")
            pr = subprocess.run(probe_cmd, cwd=str(NODE_STACK_DIR), env=browser_subprocess_env(), capture_output=True, text=True, timeout=60, **SAFE_SUBPROCESS_KWARGS)
            if pr.returncode != 0:
                return False, CreativeArtifactResult(
                    False, spec.component_id, spec.kind, "chromium_cdp_probe",
                    error=f"CDP probe failed: {(pr.stderr or pr.stdout)[:260]}",
                )
            probe_json = json.loads(pr.stdout.strip().splitlines()[-1])
            alpha_frac = float(probe_json.get("midAlphaFraction") or 0.0)
            if alpha_frac < 0.002:
                return False, CreativeArtifactResult(
                    False, spec.component_id, spec.kind, "chromium_cdp_probe",
                    inspection=probe_json,
                    error=f"Rendered component invisible/empty at mid-frame (alpha_frac={alpha_frac:.4f})",
                )
            if not render_final:
                sha = _save_verified_component(spec, candidate, f"chromium_cdp+{spec.kind}", None)
                return True, CreativeArtifactResult(
                    True, spec.component_id, spec.kind, f"chromium_cdp+{spec.kind}+{engine_tag}",
                    source_sha256=sha, source_code=candidate,
                    ai_authored=ai_authored, self_repaired=self_repaired,
                    inspection={"probe": probe_json},
                )

            # 2. Full transparent VP9 Alpha WebM compile + FFprobe verification
            full_cmd = [_resolve_node_exe(), str(RENDER_SCRIPT), "--cli", str(comp_dir), str(out_webm), str(frames_dir)]
            if use_webgl:
                full_cmd.append("webgl")
            fr = subprocess.run(full_cmd, cwd=str(NODE_STACK_DIR), env=browser_subprocess_env(), capture_output=True, text=True, timeout=140, **SAFE_SUBPROCESS_KWARGS)
            if fr.returncode != 0 or not out_webm.is_file():
                return False, CreativeArtifactResult(
                    False, spec.component_id, spec.kind, "chromium_cdp_vp9",
                    error=f"VP9 encode failed: {(fr.stderr or fr.stdout)[:260]}",
                )
            ffprobe_meta = json.loads(
                subprocess.check_output(
                    [resolve_ffprobe(), "-v", "error", "-show_entries", "stream=width,height,codec_name:stream_tags=alpha_mode", "-of", "json", str(out_webm)],
                    **SAFE_SUBPROCESS_KWARGS,
                ).decode()
            )
            sha = _save_verified_component(spec, candidate, f"chromium_cdp+{spec.kind}", out_webm)
            return True, CreativeArtifactResult(
                True, spec.component_id, spec.kind, f"chromium_cdp+{spec.kind}+{engine_tag}",
                source_sha256=sha, artifact_path=out_webm, source_code=candidate,
                ai_authored=ai_authored, self_repaired=self_repaired,
                inspection={"probe": probe_json, "ffprobe": ffprobe_meta},
            )

        if spec.kind == "glsl_transition":
            ok_sec, issues = validate_generated_glsl(candidate, mode="transition")
            if not ok_sec:
                return False, CreativeArtifactResult(
                    False, spec.component_id, spec.kind, "static_security_gate",
                    security_violations=issues, error="; ".join(issues),
                )
            img_a = probe_frame_a
            img_b = probe_frame_b
            if img_a is None or not img_a.is_file() or img_b is None or not img_b.is_file():
                img_a = work_dir / f"{spec.component_id}_probe_a.png"
                img_b = work_dir / f"{spec.component_id}_probe_b.png"
                subprocess.run([resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0x1e3c72:s=128x72:d=0.1", "-frames:v", "1", str(img_a)], check=True, **SAFE_SUBPROCESS_KWARGS)
                subprocess.run([resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0xf59e0b:s=128x72:d=0.1", "-frames:v", "1", str(img_b)], check=True, **SAFE_SUBPROCESS_KWARGS)
            data_a = "data:image/png;base64," + base64.b64encode(img_a.read_bytes()).decode("ascii")
            data_b = "data:image/png;base64," + base64.b64encode(img_b.read_bytes()).decode("ascii")
            frag_wrapped = (
                "precision highp float; varying vec2 uv; uniform sampler2D from, to; uniform float progress; uniform float ratio;\n"
                "vec4 getFromColor(vec2 p){ return texture2D(from, vec2(p.x, 1.0 - p.y)); }\n"
                "vec4 getToColor(vec2 p){ return texture2D(to, vec2(p.x, 1.0 - p.y)); }\n"
                + candidate
                + "\nvoid main(){ gl_FragColor = transition(uv); }\n"
            )
            frames_dir = work_dir / f"{spec.component_id}_gl_frames"
            out_mp4 = work_dir / f"{spec.component_id}.mp4"
            node_code = (
                f"import {{ renderGlTransitionSequence }} from {json.dumps(GL_TRANSITION_RUNNER.as_uri())};\n"
                f"await renderGlTransitionSequence({{ frameADataUrl: {json.dumps(data_a)}, frameBDataUrl: {json.dumps(data_b)}, "
                f"customShaderSource: {json.dumps(frag_wrapped)}, outDir: {json.dumps(str(frames_dir))}, "
                f"width: {spec.width if render_final else 128}, height: {spec.height if render_final else 72}, "
                f"frameCount: {max(6, int(round(spec.duration_s * spec.fps))) if render_final else 3} }});\n"
            )
            mjs = work_dir / f"{spec.component_id}_gl.mjs"
            mjs.write_text(node_code, encoding="utf-8")
            proc = subprocess.run([_resolve_node_exe(), str(mjs)], cwd=str(NODE_STACK_DIR), env=browser_subprocess_env(), capture_output=True, text=True, timeout=60, **SAFE_SUBPROCESS_KWARGS)
            if proc.returncode != 0 or not (frames_dir / "frame_0000.png").is_file():
                return False, CreativeArtifactResult(
                    False, spec.component_id, spec.kind, "webgl2_glsl",
                    error=f"WebGL2 shader compile/render failed: {(proc.stderr or proc.stdout)[:260]}",
                )
            artifact: Path | None = None
            if render_final:
                subprocess.run(
                    [
                        resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
                        "-framerate", str(spec.fps), "-i", str(frames_dir / "frame_%04d.png"),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", str(out_mp4),
                    ],
                    check=True,
                    timeout=45,
                    **SAFE_SUBPROCESS_KWARGS,
                )
                artifact = out_mp4
            sha = _save_verified_component(spec, candidate, "webgl2_glsl", artifact)
            return True, CreativeArtifactResult(
                True, spec.component_id, spec.kind, f"webgl2_glsl+{engine_tag}",
                source_sha256=sha, artifact_path=artifact, source_code=candidate,
                ai_authored=ai_authored, self_repaired=self_repaired,
                inspection={"compiled": True, "frames_dir": str(frames_dir)},
            )

        # wgsl_compute
        ok_sec, issues = validate_generated_wgsl(candidate)
        if not ok_sec:
            return False, CreativeArtifactResult(
                False, spec.component_id, spec.kind, "static_security_gate",
                security_violations=issues, error="; ".join(issues),
            )
        probe_out_json = work_dir / f"{spec.component_id}_wgsl_probe.json"
        py_script = f"""
import json, pathlib, sys
import numpy as np
sys.path.insert(0, {repr(str(STACK_ROOT.parent))})
from leafray_stack.engines.web.shaders.wgpu_shader_pass import run_custom_wgsl_compute
y = np.linspace(40, 220, 64, dtype=np.uint8)
img = np.zeros((64, 64, 4), dtype=np.uint8)
img[:, :, 0] = y[:, None]
img[:, :, 1] = y[None, :]
img[:, :, 2] = 120
img[:, :, 3] = 255
out, info = run_custom_wgsl_compute(img, {repr(candidate)}, p0=0.25, p1=0.35, p2=0.2, p3=0.1, time_s=0.5)
pathlib.Path({repr(str(probe_out_json))}).write_text(json.dumps({{"info": info, "mean_rgb": [float(out[:,:,i].mean()) for i in range(3)], "std_rgb": float(out[:,:,:3].std())}}))
"""
        proc = subprocess.run(studio_python("-c", py_script), capture_output=True, text=True, timeout=45, **SAFE_SUBPROCESS_KWARGS)
        if proc.returncode != 0 or not probe_out_json.is_file():
            return False, CreativeArtifactResult(
                False, spec.component_id, spec.kind, "wgpu_vulkan_wgsl",
                error=f"WGSL compile/dispatch failed: {(proc.stderr or proc.stdout)[:260]}",
            )
        probe_meta = json.loads(probe_out_json.read_text(encoding="utf-8"))
        sha = _save_verified_component(spec, candidate, "wgpu_vulkan_wgsl", None)
        return True, CreativeArtifactResult(
            True, spec.component_id, spec.kind, f"wgpu_vulkan_wgsl+{engine_tag}",
            source_sha256=sha, artifact_path=None, source_code=candidate,
            ai_authored=ai_authored, self_repaired=self_repaired,
            inspection=probe_meta,
        )

    if code is not None:
        ok, res = _run_attempt(code)
        if ok:
            return res
        # One bounded AI self-repair attempt when AI-authored code hits validation/compile/alpha defect
        if ai_hub is not None and ai_hub.requests_remaining > 2 and (ai_hub._remaining_seconds() if hasattr(ai_hub, "_remaining_seconds") else 999.0) > 210:
            repaired_code, engine_tag = _ai_generate_source(spec, ai_hub, repair_error=res.error, previous_code=code)
            if repaired_code:
                self_repaired = True
                ok2, res2 = _run_attempt(repaired_code)
                if ok2:
                    return res2

    # Guaranteed safe deterministic parametric component if AI unavailable or both AI attempts failed
    ai_authored = False
    if spec.kind in ("html_motion_scene", "kinetic_typography", "threejs_scene", "svg_motion"):
        fb_code, engine_tag = _synthesize_fallback_html(spec)
    elif spec.kind == "glsl_transition":
        fb_code, engine_tag = _synthesize_fallback_glsl(spec), "webgl2_parametric"
    else:
        fb_code, engine_tag = _synthesize_fallback_wgsl(spec), "wgpu_parametric"
    _, fb_res = _run_attempt(fb_code)
    return fb_res
