"""One-command Codex verification & handoff smoke runner for all AG-02 isolated stacks.

Run safely with:
  & 'D:\\LeafRayData\\ag02\\py_env\\Scripts\\python.exe' -B leafray_stack\\contracts\\codex_smoke_runner.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

STACK_ROOT = Path(__file__).resolve().parents[1]
NODE_STACK = Path(r"D:\LeafRayData\ag02\node_stack")
FFMPEG_EXE = Path(
    r"C:\Users\Arshit Anand\AppData\Local\Microsoft\WinGet\Packages"
    r"\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe"
)


def main() -> int:
    results: dict[str, str] = {}

    # 1. Python multimedia packages
    for mod in (
        "cv2", "scenedetect", "skimage", "numpy", "scipy", "PIL", "av",
        "colour", "librosa", "soundfile", "soxr", "fontTools", "pysubs2",
        "opentimelineio", "pymediainfo", "PyOpenColorIO", "OpenEXR", "rawpy", "pyloudnorm", "wgpu",
    ):
        __import__(mod)
    results["python_env_imports"] = "OK (20 libraries verified)"

    # 2. TypeScript component contracts check
    tsc = NODE_STACK / "node_modules" / ".bin" / "tsc.cmd"
    subprocess.run([str(tsc), "-p", str(STACK_ROOT / "engines" / "web" / "tsconfig.json")], check=True)
    results["typescript_contracts"] = "OK (tsc --noEmit zero errors)"

    # 3. Node ESM require check for node_stack libraries
    node_exe = shutil.which("node") or "node"
    js_check = """
    const pkgs = ['gsap','three','pixi.js','animejs','lottie-web','@motion-canvas/core','@theatre/core','d3','konva','@svgdotjs/svg.js','@resvg/resvg-js','gl-transitions','regl','glslify','playwright-core','p5','@thorvg/lottie-player'];
    for (const p of pkgs) require.resolve(p, {paths:['D:/LeafRayData/ag02/node_stack/node_modules']});
    console.log('NODE_OK:' + pkgs.length);
    """
    out = subprocess.check_output([node_exe, "-e", js_check], text=True)
    results["node_stack_resolve"] = out.strip()

    # 4. FFmpeg 9.1 presence & HyperFrames CLI version
    hf = NODE_STACK / "node_modules" / ".bin" / "hyperframes.cmd"
    hf_ver = subprocess.check_output([str(hf), "--version"], text=True).strip()
    ff_ver = subprocess.check_output([str(FFMPEG_EXE), "-version"], text=True).splitlines()[0]
    results["hyperframes_cli"] = hf_ver
    results["ffmpeg_pinned"] = ff_ver

    # 5. Component contracts JSON parity check
    contracts = json.loads((STACK_ROOT / "contracts" / "hyperframes_components.json").read_text(encoding="utf-8"))
    for comp in contracts["components"]:
        html_p = STACK_ROOT / comp["entry_html"]
        if not html_p.is_file():
            raise FileNotFoundError(f"Missing component HTML: {html_p}")
    results["component_contracts"] = f"OK ({len(contracts['components'])} HTML components verified)"

    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
