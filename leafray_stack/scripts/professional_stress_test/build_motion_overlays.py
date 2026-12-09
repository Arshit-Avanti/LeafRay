"""Stage D — Build 8 aspect-adaptive luxury HyperFrames/GSAP/D3/Three.js/SVG overlays
and render deterministic transparent yuva420p VP9 alpha WebM layers for both 16:9 and 9:16.
Uses verified OpenCV LK feature tracks from analysis/lk_motion_tracks.json.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

WORKTREE = Path(r"D:\LeafRayData\worktrees\leafray-ag02")
VENDOR_SRC = WORKTREE / "leafray_stack" / "engines" / "web" / "motion" / "spatial_turntable_plate" / "vendor"
HYPERFRAMES_CMD = r"D:\LeafRayData\ag02\node_stack\node_modules\.bin\hyperframes.cmd"
CDP_RUNNER = WORKTREE / "leafray_stack" / "engines" / "web" / "render_motion_component.mjs"

ROOT = Path(r"D:\LeafRayData\ag02\professional_stress_test")
MOTION_DIR = ROOT / "motion"
OVERLAY_OUT = ROOT / "work" / "overlays"
TMP_ROOT = Path(r"D:\LeafRayData\temp\stress_overlay_frames")
TRACKS_PATH = ROOT / "analysis" / "lk_motion_tracks.json"


def _copy_vendor(comp_dir: Path, *, include_three: bool = False) -> None:
    vdir = comp_dir / "vendor"
    fdir = vdir / "fonts"
    fdir.mkdir(parents=True, exist_ok=True)
    for js in ["gsap.min.js", "d3.min.js"] + (["three.module.js", "three.core.js"] if include_three else []):
        shutil.copy2(VENDOR_SRC / js, vdir / js)
    for ttf in ["InstrumentSerif-Regular.ttf", "InstrumentSerif-Italic.ttf", "Inter-Variable.ttf", "JetBrainsMono-Variable.ttf"]:
        shutil.copy2(VENDOR_SRC / "fonts" / ttf, fdir / ttf)


def _font_faces() -> str:
    return """
    @font-face { font-family: 'Instrument Serif'; src: url('./vendor/fonts/InstrumentSerif-Regular.ttf') format('truetype'); font-weight: 400; font-style: normal; }
    @font-face { font-family: 'Instrument Serif'; src: url('./vendor/fonts/InstrumentSerif-Italic.ttf') format('truetype'); font-weight: 400; font-style: italic; }
    @font-face { font-family: 'Inter'; src: url('./vendor/fonts/Inter-Variable.ttf') format('truetype'); font-weight: 300 700; }
    @font-face { font-family: 'JetBrains Mono'; src: url('./vendor/fonts/JetBrainsMono-Variable.ttf') format('truetype'); font-weight: 400 600; }
    """


def build_all_html() -> list[tuple[str, bool]]:
    tracks = json.loads(TRACKS_PATH.read_text(encoding="utf-8"))
    built: list[tuple[str, bool]] = []

    specs = [
        ("kavir_opening_16x9", 1920, 1080, False),
        ("kavir_opening_9x16", 1080, 1920, False),
        ("kavir_tracked_16x9", 1920, 1080, False),
        ("kavir_tracked_9x16", 1080, 1920, False),
        ("kavir_mantra_16x9", 1920, 1080, False),
        ("kavir_mantra_9x16", 1080, 1920, False),
        ("kavir_endplate_16x9", 1920, 1080, True),
        ("kavir_endplate_9x16", 1080, 1920, True),
    ]

    for name, w, h, webgl in specs:
        cdir = MOTION_DIR / name
        cdir.mkdir(parents=True, exist_ok=True)
        _copy_vendor(cdir, include_three=webgl)
        is_portrait = h > w

        if name.startswith("kavir_opening"):
            top_pad = "240px" if is_portrait else "112px"
            title_sz = "114px" if is_portrait else "116px"
            metric_js = "'92°C'" if is_portrait else "`${ml} ml`"
            html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8" />
<style>{_font_faces()}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body, #root {{ width: {w}px; height: {h}px; background: transparent; overflow: hidden; font-family: 'Inter', sans-serif; }}
.scrim-top {{ position: absolute; inset: 0 0 auto 0; height: 42%; background: linear-gradient(180deg, rgba(10,10,12,0.58) 0%, rgba(10,10,12,0.0) 100%); }}
.hero {{ position: absolute; left: 0; right: 0; top: {top_pad}; display: flex; flex-direction: column; align-items: center; text-align: center; }}
.crest {{ width: 42px; height: 42px; margin-bottom: 18px; }}
.eyebrow {{ font-family: 'JetBrains Mono', monospace; font-size: 13px; letter-spacing: 0.34em; color: #DFB574; text-shadow: 0 2px 14px rgba(0,0,0,0.7); margin-bottom: 14px; }}
.mask {{ overflow: hidden; padding-bottom: 6px; }}
.brand {{ font-family: 'Instrument Serif', serif; font-size: {title_sz}; line-height: 0.96; letter-spacing: 0.14em; color: #F7F3EC; text-shadow: 0 10px 36px rgba(0,0,0,0.72); }}
.rule {{ width: 76px; height: 1px; background: linear-gradient(90deg, transparent, #DFB574, transparent); margin: 18px 0 14px; transform-origin: center; }}
.sub {{ font-family: 'Instrument Serif', serif; font-style: italic; font-size: 27px; color: rgba(247,243,236,0.90); text-shadow: 0 4px 18px rgba(0,0,0,0.72); }}
</style></head><body>
<div id="root" data-composition-id="root" data-width="{w}" data-height="{h}" data-duration="4.20" data-fps="30">
  <div class="scrim-top" id="scrim"></div>
  <div class="hero">
    <svg class="crest" viewBox="0 0 48 48" fill="none">
      <ellipse cx="24" cy="24" rx="13" ry="19" stroke="#DFB574" stroke-width="1.5" transform="rotate(-18 24 24)" id="bean-ring" stroke-dasharray="110" stroke-dashoffset="110"/>
      <path d="M18 10 C22 20, 26 28, 30 38" stroke="#DFB574" stroke-width="1.4" id="bean-seam" stroke-dasharray="36" stroke-dashoffset="36"/>
    </svg>
    <div class="eyebrow" id="eye">SINGLE ORIGIN · EST. 1998</div>
    <div class="mask"><div class="brand" id="brand">KAVIR</div></div>
    <div class="rule" id="rule"></div>
    <div class="sub" id="sub">Highland Arabica · Chikmagalur</div>
  </div>
</div>
<script src="./vendor/gsap.min.js"></script>
<script>
const tl = gsap.timeline({{ paused: true }});
tl.fromTo('#scrim', {{ opacity: 0 }}, {{ opacity: 1, duration: 0.55 }}, 0)
  .to('#bean-ring', {{ strokeDashoffset: 0, duration: 1.05, ease: 'power2.out' }}, 0.15)
  .to('#bean-seam', {{ strokeDashoffset: 0, duration: 0.70, ease: 'power2.out' }}, 0.45)
  .fromTo('#eye', {{ opacity: 0, y: 10 }}, {{ opacity: 1, y: 0, duration: 0.55, ease: 'power3.out' }}, 0.40)
  .fromTo('#brand', {{ y: '108%' }}, {{ y: '0%', duration: 0.78, ease: 'power3.out' }}, 0.55)
  .fromTo('#rule', {{ scaleX: 0, opacity: 0 }}, {{ scaleX: 1, opacity: 1, duration: 0.55, ease: 'power2.inOut' }}, 0.85)
  .fromTo('#sub', {{ opacity: 0, y: 10 }}, {{ opacity: 1, y: 0, duration: 0.55, ease: 'power2.out' }}, 1.00)
  .to(['#scrim', '.hero'], {{ opacity: 0, y: -12, duration: 0.55, ease: 'power2.in' }}, 3.55);
window.__timelines = {{ root: tl }};
</script></body></html>"""

        elif name.startswith("kavir_tracked"):
            # OpenCV Lucas-Kanade real tracked extraction telemetry + D3 hairline curve (clean dark veil pill, zero overlap)
            pts = tracks["bloom_pour_7488720"]["points"] if is_portrait else tracks["espresso_basket_7487671"]["points"]
            anchor_pts_json = json.dumps(pts)
            offset_x = 88 if is_portrait else -435
            offset_y = -135 if is_portrait else -15
            label_title = "92°C · SLOW BLOOM" if is_portrait else "9.0 BAR · EXTRACTION"
            label_sub = "18.5 g Whole Bean · Pour" if is_portrait else "Tigre Crema · 28s Pull"
            metric_js = "'92°C'" if is_portrait else "`${ml} ml`"
            html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8" />
<style>{_font_faces()}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body, #root {{ width: {w}px; height: {h}px; background: transparent; overflow: hidden; font-family: 'Inter', sans-serif; }}
#hud-svg {{ position: absolute; inset: 0; width: {w}px; height: {h}px; }}
#card {{ position: absolute; width: 300px; pointer-events: none; opacity: 0; background: rgba(11,11,14,0.68); border-left: 2px solid #E4B978; border-radius: 0 8px 8px 0; padding: 10px 16px 38px; }}
.tag {{ font-family: 'JetBrains Mono', monospace; font-size: 13px; letter-spacing: 0.16em; color: #E4B978; }}
.val {{ font-family: 'Instrument Serif', serif; font-size: 34px; color: #FAF6EE; line-height: 1.06; margin: 3px 0; }}
.meta {{ font-family: 'Inter', sans-serif; font-size: 14px; color: rgba(247,242,233,0.90); }}
</style></head><body>
<div id="root" data-composition-id="root" data-width="{w}" data-height="{h}" data-duration="4.60" data-fps="30">
  <svg id="hud-svg" viewBox="0 0 {w} {h}"></svg>
  <div id="card">
    <div class="tag">{label_title}</div>
    <div class="val" id="metric-num">210 ml · 00.0 s</div>
    <div class="meta">{label_sub}</div>
  </div>
</div>
<script src="./vendor/d3.min.js"></script><script src="./vendor/gsap.min.js"></script>
<script>
const PTS = {anchor_pts_json};
const W = {w}, H = {h};
const svg = d3.select('#hud-svg');
const dot = svg.append('circle').attr('r', 5.5).attr('fill', '#E4B978').attr('opacity', 0);
const halo = svg.append('circle').attr('r', 16).attr('fill', 'none').attr('stroke', '#E4B978').attr('stroke-width', 1.2).attr('opacity', 0);
const line = svg.append('path').attr('fill', 'none').attr('stroke', 'rgba(228,185,120,0.88)').attr('stroke-width', 1.4).attr('opacity', 0);
const curveG = svg.append('g').attr('opacity', 0);
const curvePts = [[0,22],[28,20],[60,14],[96,5],[132,9],[168,11]];
const curveLine = d3.line().curve(d3.curveCatmullRom);
curveG.append('path').attr('d', curveLine(curvePts)).attr('fill', 'none').attr('stroke', '#E4B978').attr('stroke-width', 1.8);

function sampleLK(u) {{
  const f = Math.max(0, Math.min(PTS.length - 1, u * (PTS.length - 1)));
  const i = Math.min(PTS.length - 2, Math.floor(f));
  const t = f - i;
  const x = (PTS[i][0] * (1 - t) + PTS[i+1][0] * t) * W;
  const y = (PTS[i][1] * (1 - t) + PTS[i+1][1] * t) * H;
  return [x, y];
}}

const card = document.getElementById('card');
const metricEl = document.getElementById('metric-num');
const state = {{ t: 0 }};
const tl = gsap.timeline({{ paused: true }});
tl.to(state, {{
  t: 4.60, duration: 4.60, ease: 'none',
  onUpdate: () => {{
    const sec = state.t;
    const u = sec / 4.60;
    const [ax, ay] = sampleLK(u);
    const tx = Math.min(W - 336, Math.max(56, ax + {offset_x}));
    const ty = Math.min(H - 220, Math.max(200, ay + {offset_y}));
    const vis = sec < 0.45 ? sec / 0.45 : (sec > 3.95 ? Math.max(0, (4.60 - sec) / 0.65) : 1);
    dot.attr('cx', ax).attr('cy', ay).attr('opacity', vis);
    halo.attr('cx', ax).attr('cy', ay).attr('r', 12 + 5 * Math.sin(sec * 3.5)).attr('opacity', vis * 0.65);
    const joinX = { 'tx' if is_portrait else 'tx + 300' };
    const elbowX = { 'tx - 16' if is_portrait else 'tx + 318' };
    line.attr('d', `M ${{ax}},${{ay}} L ${{elbowX}},${{ty + 28}} L ${{joinX}},${{ty + 28}}`).attr('opacity', vis * 0.9);
    card.style.left = `${{tx}}px`;
    card.style.top = `${{ty - 8}}px`;
    card.style.opacity = vis;
    curveG.attr('transform', `translate(${{tx + 16}}, ${{ty + 76}})`).attr('opacity', vis * 0.92);
    const pullSec = (u * 28.0).toFixed(1).padStart(4, '0');
    const ml = Math.round(36 + u * 18);
    metricEl.textContent = {metric_js} + ` · ${{pullSec}}s`;
  }}
}}, 0);
window.__timelines = {{ root: tl }};
</script></body></html>"""

        elif name.startswith("kavir_mantra"):
            # Masked kinetic editorial typography synced smoothly over Shot 7 pressing/crema
            pos_css = "left: 72px; right: 140px; bottom: 290px;" if is_portrait else "left: 88px; bottom: 96px; max-width: 720px;"
            h_sz = "58px" if is_portrait else "66px"
            metric_js = "'92°C'" if is_portrait else "`${ml} ml`"
            html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8" />
<style>{_font_faces()}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body, #root {{ width: {w}px; height: {h}px; background: transparent; overflow: hidden; font-family: 'Inter', sans-serif; }}
.scrim-bot {{ position: absolute; inset: auto 0 0 0; height: 38%; background: linear-gradient(0deg, rgba(10,10,12,0.68) 0%, rgba(10,10,12,0) 100%); }}
.stage {{ position: absolute; {pos_css} }}
.mask {{ overflow: hidden; }}
.l1 {{ font-family: 'Instrument Serif', serif; font-style: italic; font-size: {h_sz}; line-height: 1.04; color: #DFB574; text-shadow: 0 6px 24px rgba(0,0,0,0.75); }}
.l2 {{ font-family: 'Inter', sans-serif; font-weight: 600; font-size: { '34px' if is_portrait else '40px' }; letter-spacing: -0.02em; color: #F7F3EC; text-shadow: 0 6px 24px rgba(0,0,0,0.75); margin-top: 4px; }}
.bar {{ height: 1.5px; width: 240px; background: linear-gradient(90deg, #DFB574, transparent); margin: 14px 0 10px; transform-origin: left; }}
.note {{ font-family: 'JetBrains Mono', monospace; font-size: 13px; letter-spacing: 0.16em; color: rgba(240,235,226,0.85); text-shadow: 0 2px 12px rgba(0,0,0,0.8); }}
</style></head><body>
<div id="root" data-composition-id="root" data-width="{w}" data-height="{h}" data-duration="3.80" data-fps="30">
  <div class="scrim-bot" id="scrim"></div>
  <div class="stage">
    <div class="mask"><div class="l1" id="l1">Roasted slow.</div></div>
    <div class="mask"><div class="l2" id="l2">Poured for the first sip.</div></div>
    <div class="bar" id="bar"></div>
    <div class="note" id="note">SMALL-BATCH BURR GRIND · ZERO SHORTCUTS</div>
  </div>
</div>
<script src="./vendor/gsap.min.js"></script>
<script>
const tl = gsap.timeline({{ paused: true }});
tl.fromTo('#scrim', {{ opacity: 0 }}, {{ opacity: 1, duration: 0.45 }}, 0)
  .fromTo('#l1', {{ y: '108%' }}, {{ y: '0%', duration: 0.62, ease: 'power3.out' }}, 0.18)
  .fromTo('#l2', {{ y: '108%' }}, {{ y: '0%', duration: 0.62, ease: 'power3.out' }}, 0.34)
  .fromTo('#bar', {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.52, ease: 'power2.out' }}, 0.56)
  .fromTo('#note', {{ opacity: 0, y: 8 }}, {{ opacity: 1, y: 0, duration: 0.45 }}, 0.68)
  .to(['#scrim', '.stage'], {{ opacity: 0, duration: 0.48, ease: 'power2.in' }}, 3.22);
window.__timelines = {{ root: tl }};
</script></body></html>"""

        else:
            # Closing luxury Three.js metallic orbital halo + Brand Reveal positioned cleanly in lower-safe area
            # Wait: 16:9 has latte cup right-center -> typography crisp on left margin + Three.js subtle orbital halo centered behind lockup!
            # 9:16 has latte cup middle -> crisp typography locked below cup bottom safe zone (bottom: 210px)
            lockup_css = "left: 72px; right: 72px; bottom: 195px; text-align: center; align-items: center;" if is_portrait else "left: 88px; bottom: 88px; max-width: 620px; text-align: left; align-items: flex-start;"
            scrim_css = "inset: auto 0 0 0; height: 50%; background: linear-gradient(0deg, rgba(9,9,11,0.92) 0%, rgba(9,9,11,0.52) 55%, rgba(9,9,11,0) 100%);" if is_portrait else "inset: 0; background: linear-gradient(72deg, rgba(9,9,11,0.90) 0%, rgba(9,9,11,0.54) 44%, rgba(9,9,11,0) 76%);"
            cam_x = "0" if is_portrait else "-1.85"
            cam_y = "-1.35" if is_portrait else "-0.86"
            html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8" />
<style>{_font_faces()}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body, #root {{ width: {w}px; height: {h}px; background: transparent; overflow: hidden; font-family: 'Inter', sans-serif; }}
#gl-canvas {{ position: absolute; inset: 0; width: {w}px; height: {h}px; }}
.scrim-bot {{ position: absolute; {scrim_css} }}
.lockup {{ position: absolute; display: flex; flex-direction: column; {lockup_css} }}
.kicker {{ font-family: 'JetBrains Mono', monospace; font-size: 13px; letter-spacing: 0.28em; color: #DFB574; margin-bottom: 10px; text-shadow: 0 2px 12px rgba(0,0,0,0.8); }}
.mask {{ overflow: hidden; padding-bottom: 4px; }}
.title {{ font-family: 'Instrument Serif', serif; font-size: { '78px' if is_portrait else '86px' }; line-height: 0.98; color: #F7F3EC; text-shadow: 0 8px 30px rgba(0,0,0,0.78); }}
.sub {{ font-family: 'Instrument Serif', serif; font-style: italic; font-size: { '30px' if is_portrait else '32px' }; color: rgba(242,236,226,0.92); margin-top: 8px; text-shadow: 0 4px 18px rgba(0,0,0,0.78); }}
.cta {{ margin-top: 18px; padding: 9px 20px; border: 1px solid rgba(223,181,116,0.68); border-radius: 999px; font-family: 'JetBrains Mono', monospace; font-size: 12px; letter-spacing: 0.22em; color: #F7F3EC; background: rgba(14,14,17,0.48); }}
</style></head><body>
<div id="root" data-composition-id="root" data-width="{w}" data-height="{h}" data-duration="5.38" data-fps="30">
  <div class="scrim-bot" id="scrim"></div>
  <canvas id="gl-canvas" width="{w}" height="{h}"></canvas>
  <div class="lockup">
    <div class="kicker" id="kicker">KAVIR ROASTERY · EST. 1998</div>
    <div class="mask"><div class="title" id="title">Taste the Craft.</div></div>
    <div class="sub" id="sub">Single-Origin Highland Espresso</div>
    <div class="cta" id="cta">FRESHLY ROASTED WEEKLY</div>
  </div>
</div>
<script type="importmap">{{ "imports": {{ "three": "./vendor/three.module.js" }} }}</script>
<script type="module">
import * as THREE from 'three';
const canvas = document.getElementById('gl-canvas');
const renderer = new THREE.WebGLRenderer({{ canvas, alpha: true, antialias: true, preserveDrawingBuffer: true }});
renderer.setSize({w}, {h}, false);
renderer.setClearColor(0x000000, 0);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.1;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(34, {w} / {h}, 0.1, 100);
camera.position.set(0, 0, 7.6);
scene.add(new THREE.AmbientLight(0xffe9c8, 0.75));
const key = new THREE.DirectionalLight(0xffdfb0, 2.2); key.position.set(4, 5, 5); scene.add(key);
const mat = new THREE.MeshStandardMaterial({{ color: 0xdfb574, metalness: 0.90, roughness: 0.20, transparent: true, opacity: 0.72 }});
const ring1 = new THREE.Mesh(new THREE.TorusGeometry(1.18, 0.012, 24, 160), mat);
ring1.position.set({cam_x}, {cam_y}, 0);
ring1.rotation.set(1.12, 0.28, 0.15);
scene.add(ring1);
window.__renderGl = (sec) => {{
  ring1.rotation.z = 0.15 + sec * 0.28;
  mat.opacity = Math.min(0.68, sec * 0.65) * (sec > 4.6 ? Math.max(0.05, (5.38 - sec) / 0.78) : 1.0);
  renderer.render(scene, camera);
}};
window.__renderGl(0);
</script>
<script src="./vendor/gsap.min.js"></script>
<script>
const st = {{ t: 0 }};
const tl = gsap.timeline({{ paused: true }});
tl.to(st, {{ t: 5.38, duration: 5.38, ease: 'none', onUpdate: () => window.__renderGl && window.__renderGl(st.t) }}, 0)
  .fromTo('#scrim', {{ opacity: 0 }}, {{ opacity: 1, duration: 0.7 }}, 0.1)
  .fromTo('#kicker', {{ opacity: 0, y: 10 }}, {{ opacity: 1, y: 0, duration: 0.55, ease: 'power3.out' }}, 0.45)
  .fromTo('#title', {{ y: '108%' }}, {{ y: '0%', duration: 0.75, ease: 'power3.out' }}, 0.62)
  .fromTo('#sub', {{ opacity: 0, y: 10 }}, {{ opacity: 1, y: 0, duration: 0.55, ease: 'power2.out' }}, 0.90)
  .fromTo('#cta', {{ opacity: 0, scale: 0.94 }}, {{ opacity: 1, scale: 1, duration: 0.50, ease: 'power2.out' }}, 1.15);
window.__timelines = {{ root: tl }};
</script></body></html>"""

        (cdir / "index.html").write_text(html, encoding="utf-8")
        built.append((name, webgl))
    return built


def lint_and_render(built: list[tuple[str, bool]]) -> dict[str, str]:
    OVERLAY_OUT.mkdir(parents=True, exist_ok=True)
    outputs: dict[str, str] = {}
    for name, webgl in built:
        cdir = MOTION_DIR / name
        lres = subprocess.run([HYPERFRAMES_CMD, "lint", str(cdir)], capture_output=True, text=True)
        if lres.returncode != 0:
            raise RuntimeError(f"HyperFrames lint failed for {name}: {lres.stdout}\n{lres.stderr}")
        out_webm = OVERLAY_OUT / f"{name}_alpha.webm"
        tmp_dir = TMP_ROOT / name
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
        print(f"[OVERLAY] Rendering {name} (webgl={webgl})...", flush=True)
        rres = subprocess.run(
            ["node", str(CDP_RUNNER), "--cli", str(cdir), str(out_webm), str(tmp_dir), "webgl" if webgl else "cpu"],
            capture_output=True, text=True, check=True,
        )
        print(f"  -> {rres.stdout.strip()}")
        shutil.rmtree(tmp_dir, ignore_errors=True)
        outputs[name] = str(out_webm)
    return outputs


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=[])
    args = ap.parse_args()
    built = build_all_html()
    if args.only:
        built = [(n, w) for n, w in built if any(n.startswith(p) for p in args.only)]
    out_map = lint_and_render(built)
    (ROOT / "analysis" / "overlays_manifest.json").write_text(json.dumps(out_map, indent=2), encoding="utf-8")
    print("OVERLAYS_COMPLETE:", len(built))
