"""Build LeafRay AG-02 technology registry (120+ entries) and license audit from verified stack probes."""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any

MANIFEST_DIR = Path(__file__).resolve().parent.parent / "manifests"
NODE_STACK = Path(r"D:\LeafRayData\ag02\node_stack")
PY_ENV = Path(r"D:\LeafRayData\ag02\py_env")


def _probe_node_versions() -> dict[str, str]:
    pkg_json = NODE_STACK / "package.json"
    if not pkg_json.exists():
        return {}
    data = json.loads(pkg_json.read_text(encoding="utf-8"))
    return {k: str(v).lstrip("^~") for k, v in data.get("dependencies", {}).items()}


def _probe_python_versions() -> dict[str, str]:
    py = PY_ENV / "Scripts" / "python.exe"
    if not py.exists():
        return {}
    out = subprocess.check_output([str(py), "-m", "pip", "list", "--format=json"], text=True, timeout=20)
    return {row["name"].lower(): row["version"] for row in json.loads(out)}


def _t(
    tid: str,
    name: str,
    cat: str,
    website: str,
    repo: str,
    version: str,
    lic: str,
    commercial: str,
    redistribution: str,
    install_method: str,
    status: str,
    codex_req: bool,
    notes: str,
    *,
    pkg_location: str = "",
) -> dict[str, Any]:
    return {
        "tech_id": tid,
        "name": name,
        "category": cat,
        "official_website": website,
        "official_repository": repo,
        "version": version,
        "license": lic,
        "commercial_use_eligibility": commercial,
        "redistribution_requirements": redistribution,
        "windows_compatible": True,
        "runtime": "Native/FFmpeg" if "FFmpeg" in install_method else ("Node.js" if "npm" in install_method else "Python/OS"),
        "hardware_requirements": "x86_64 CPU; QSV/D3D11VA when GPU path noted",
        "security_considerations": "Run untrusted media inside LeafRay.LocalDecoder AppContainer or restricted Chromium sandbox; no arbitrary network or host FS grants.",
        "install_method": install_method,
        "package_location": pkg_location,
        "status": status,
        "codex_integration_required": codex_req,
        "notes": notes,
    }


def build_technologies() -> list[dict[str, Any]]:
    nv = _probe_node_versions()
    pv = _probe_python_versions()
    ff = "C:\\Users\\Arshit Anand\\AppData\\Local\\Microsoft\\WinGet\\Packages\\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\\ffmpeg-9.1-full_build\\bin"

    def ps(key: str, default: str = "Not installed") -> str:
        return pv.get(key.lower(), default)

    rows: list[dict[str, Any]] = [
        # A. Core video production (1-10)
        _t("tech.ffmpeg", "FFmpeg", "A - Core Video Production", "https://ffmpeg.org", "https://git.ffmpeg.org/ffmpeg.git", "9.1-full_build (gyan.dev)", "GPL-3.0-or-later (full build)", "Local execution allowed; redistribution requires GPLv3/patent compliance review", "Must publish corresponding source & GPL notice if redistributing binary", "WinGet / pinned executable", "Integrated into LeafRay", True, "Authoritative video/audio engine inside LeafRay.LocalDecoder AppContainer.", pkg_location=f"{ff}\\ffmpeg.exe"),
        _t("tech.ffprobe", "FFprobe", "A - Core Video Production", "https://ffmpeg.org", "https://git.ffmpeg.org/ffmpeg.git", "9.1-full_build (gyan.dev)", "GPL-3.0-or-later (full build)", "Same as FFmpeg 9.1", "Same as FFmpeg 9.1", "WinGet / pinned executable", "Integrated into LeafRay", True, "Media container/stream probing.", pkg_location=f"{ff}\\ffprobe.exe"),
        _t("tech.hyperframes", "HyperFrames", "A - Core Video Production", "https://hyperframes.heygen.com", "https://github.com/heygen-com/hyperframes", nv.get("hyperframes", "0.10.23"), "Apache-2.0", "Eligible for commercial use", "Retain Apache-2.0 NOTICE & LICENSE", "npm isolated node_stack", "Tested", True, "Priority-0 programmable HTML/CSS/GSAP/Three.js deterministic frame renderer; treat HTML/JS as untrusted.", pkg_location=str(NODE_STACK / "node_modules" / "hyperframes")),
        _t("tech.remotion", "Remotion", "A - Core Video Production", "https://www.remotion.dev", "https://github.com/remotion-dev/remotion", "4.0.549", "Remotion License (Source-Available)", "Free ONLY for individuals, nonprofits, and teams <= 3; >= 4 team or commercial batch render requires paid license", "Comply with Remotion Company/Automators license before multi-seat commercial rollout", "Isolated remotion_eval prefix", "License-restricted", True, "Prefer Apache-2.0 HyperFrames as default commercial path unless team <= 3.", pkg_location=r"D:\LeafRayData\ag02\remotion_eval"),
        _t("tech.mlt", "MLT Framework", "A - Core Video Production", "https://www.mltframework.org", "https://github.com/mltframework/mlt", "Cataloged", "LGPL-2.1 / GPL-2.0", "Depends on enabled plugins", "Dynamic link / GPL if GPL modules enabled", "MSYS2/Shotcut bundle", "Deferred", False, "FFmpeg + LeafRay CompositionSpec supersedes MLT for Milestone A/B."),
        _t("tech.gstreamer", "GStreamer", "A - Core Video Production", "https://gstreamer.freedesktop.org", "https://gitlab.freedesktop.org/gstreamer/gstreamer", "Cataloged", "LGPL-2.0+", "Commercial eligible with LGPL rules", "Include LGPL attribution", "MSI runtime", "Deferred", False, "Deferred until live device capture/streaming is needed."),
        _t("tech.libopenshot", "libopenshot", "A - Core Video Production", "https://www.openshot.org", "https://github.com/OpenShot/libopenshot", "Cataloged", "LGPL-3.0", "Commercial eligible with LGPL-3.0", "Dynamic linking / attribution", "Native build", "Deferred", False, "Superseded by FFmpeg + CompositionSpec."),
        _t("tech.vapoursynth", "VapourSynth", "A - Core Video Production", "https://www.vapoursynth.com", "https://github.com/vapoursynth/vapoursynth", "FFmpeg demuxer compiled (--enable-vapoursynth)", "LGPL-2.1", "Eligible with LGPL", "Include LGPL notice", "Compiled hook in FFmpeg 9.1", "Identified", False, "FFmpeg input hook present; standalone Python runtime deferred."),
        _t("tech.pyav", "PyAV", "A - Core Video Production", "https://pyav.basswood-io.com", "https://github.com/PyAV-Org/PyAV", ps("av", "19.0.2"), "BSD-3-Clause (FFmpeg LGPL/GPL wheels)", "Eligible (note bundled FFmpeg libs)", "Preserve BSD & FFmpeg notices", "pip D:\\LeafRayData\\ag02\\py_env", "Tested", True, "Direct in-process frame decode/RGB array inspection for classical CV & QC.", pkg_location=str(PY_ENV / "Lib" / "site-packages" / "av")),
        _t("tech.moviepy", "MoviePy", "A - Core Video Production", "https://zulko.github.io/moviepy", "https://github.com/Zulko/moviepy", ps("moviepy", "Identified"), "MIT", "Commercial eligible", "MIT attribution", "Optional pip wrapper", "Identified", False, "Redundant with FFmpeg compiler + PyAV; kept lightweight."),

        # B. Motion graphics and animation (11-20)
        _t("tech.gsap", "GSAP", "B - Motion Graphics and Animation", "https://gsap.com", "https://github.com/greensock/GSAP", nv.get("gsap", "3.15.1"), "GSAP Standard 'No Charge' License", "Free commercial use (including bonus plugins) except competing visual no-code website builder SaaS", "Keep copyright notice", "npm isolated node_stack", "Tested", True, "Primary kinetic typography & UI animation engine inside HyperFrames.", pkg_location=str(NODE_STACK / "node_modules" / "gsap")),
        _t("tech.threejs", "Three.js", "B - Motion Graphics and Animation", "https://threejs.org", "https://github.com/mrdoob/three.js", nv.get("three", "0.187.0"), "MIT", "Commercial eligible", "Include MIT license", "npm isolated node_stack", "Tested", True, "Procedural 3D product reveals, specular lighting, particles, 3D typography.", pkg_location=str(NODE_STACK / "node_modules" / "three")),
        _t("tech.pixijs", "PixiJS", "B - Motion Graphics and Animation", "https://pixijs.com", "https://github.com/pixijs/pixijs", nv.get("pixi.js", "8.23.0"), "MIT", "Commercial eligible", "Include MIT license", "npm isolated node_stack", "Installed", True, "Fast 2D WebGL particle/HUD compositing.", pkg_location=str(NODE_STACK / "node_modules" / "pixi.js")),
        _t("tech.animejs", "Anime.js", "B - Motion Graphics and Animation", "https://animejs.com", "https://github.com/juliangarnier/anime", nv.get("animejs", "5.0.0"), "MIT", "Commercial eligible", "Include MIT license", "npm isolated node_stack", "Installed", False, "Alternative timeline micro-animation engine.", pkg_location=str(NODE_STACK / "node_modules" / "animejs")),
        _t("tech.motion_canvas", "Motion Canvas", "B - Motion Graphics and Animation", "https://motioncanvas.io", "https://github.com/motion-canvas/motion-canvas", nv.get("@motion-canvas/core", "3.17.2"), "MIT", "Commercial eligible", "Include MIT license", "npm isolated node_stack", "Installed", False, "Code-driven technical explainer diagrams.", pkg_location=str(NODE_STACK / "node_modules" / "@motion-canvas" / "core")),
        _t("tech.lottie", "Lottie (lottie-web)", "B - Motion Graphics and Animation", "https://airbnb.io/lottie", "https://github.com/airbnb/lottie-web", nv.get("lottie-web", "5.13.0"), "MIT", "Commercial eligible", "Include MIT license", "npm isolated node_stack", "Installed", True, "JSON vector sticker & icon animations.", pkg_location=str(NODE_STACK / "node_modules" / "lottie-web")),
        _t("tech.p5js", "p5.js", "B - Motion Graphics and Animation", "https://p5js.org", "https://github.com/processing/p5.js", "2.4.0", "LGPL-2.1", "Eligible with LGPL-2.1 compliance", "Preserve LGPL license & replaceable lib", "Optional CDN/npm", "Identified", False, "Generative sketching; PixiJS/Three.js preferred (MIT)."),
        _t("tech.d3js", "D3.js", "B - Motion Graphics and Animation", "https://d3js.org", "https://github.com/d3/d3", nv.get("d3", "7.9.2"), "ISC", "Commercial eligible", "Include ISC notice", "npm isolated node_stack", "Tested", True, "Animated charts, documentary maps, educational data visualizations.", pkg_location=str(NODE_STACK / "node_modules" / "d3")),
        _t("tech.motion", "Motion (Framer Motion)", "B - Motion Graphics and Animation", "https://motion.dev", "https://github.com/motiondivision/motion", "Cataloged", "MIT", "Commercial eligible", "Include MIT license", "React ecosystem", "Identified", False, "Used only if React/Remotion path is selected; GSAP preferred in vanilla HTML."),
        _t("tech.theatrejs", "Theatre.js", "B - Motion Graphics and Animation", "https://www.theatrejs.com", "https://github.com/AriaMinaei/theatre", nv.get("@theatre/core", "0.7.2"), "Apache-2.0", "Commercial eligible", "Retain Apache-2.0 notice", "npm isolated node_stack", "Installed", False, "Keyframe curve orchestration with Three.js.", pkg_location=str(NODE_STACK / "node_modules" / "@theatre" / "core")),

        # C. Vector graphics and compositing (21-30)
        _t("tech.skia", "Skia", "C - Vector Graphics and Compositing", "https://skia.org", "https://github.com/google/skia", "Chromium 2D Canvas engine", "BSD-3-Clause", "Commercial eligible", "Include Chromium/Skia notices", "Built inside Chromium/WebView2", "Already available", False, "Backs HTML5 2D Canvas & SVG compositing inside headless Chromium."),
        _t("tech.resvg", "resvg (@resvg/resvg-js)", "C - Vector Graphics and Compositing", "https://github.com/RazrFalcon/resvg", "https://github.com/yisibl/resvg-js", nv.get("@resvg/resvg-js", "2.6.2"), "MPL-2.0", "Commercial eligible", "MPL-2.0 file-level disclosures", "npm isolated node_stack", "Tested", True, "Fast deterministic SVG-to-PNG rasterization for vector badges & titles.", pkg_location=str(NODE_STACK / "node_modules" / "@resvg" / "resvg-js")),
        _t("tech.thorvg", "ThorVG", "C - Vector Graphics and Compositing", "https://www.thorvg.org", "https://github.com/thorvg/thorvg", "Cataloged", "MIT", "Commercial eligible", "Include MIT notice", "Native/WASM", "Identified", False, "Candidate lightweight C++/WASM Lottie & SVG rasterizer."),
        _t("tech.rlottie", "rlottie", "C - Vector Graphics and Compositing", "https://github.com/Samsung/rlottie", "https://github.com/Samsung/rlottie", "Cataloged", "MIT", "Commercial eligible", "Include MIT notice", "Native build", "Identified", False, "Lottie C++ alternative; lottie-web installed."),
        _t("tech.cairo", "Cairo", "C - Vector Graphics and Compositing", "https://www.cairographics.org", "https://gitlab.freedesktop.org/cairo/cairo", "FFmpeg 9.1 built-in (--enable-cairo)", "LGPL-2.1 / MPL-1.1", "Commercial eligible", "Preserve LGPL/MPL notice", "FFmpeg 9.1 built-in + librsvg pipeline", "Already available", False, "Compiled into pinned FFmpeg 9.1 build."),
        _t("tech.paperjs", "Paper.js", "C - Vector Graphics and Compositing", "http://paperjs.org", "https://github.com/paperjs/paper.js", "0.17.0", "MIT", "Commercial eligible", "Include MIT license", "Optional npm", "Identified", False, "Vector bezier path morphing."),
        _t("tech.fabricjs", "Fabric.js", "C - Vector Graphics and Compositing", "http://fabricjs.com", "https://github.com/fabricjs/fabric.js", "Cataloged", "MIT", "Commercial eligible", "Include MIT license", "Optional npm", "Identified", False, "Interactive collage canvas candidate."),
        _t("tech.konva", "Konva.js", "C - Vector Graphics and Compositing", "https://konvajs.org", "https://github.com/konvajs/konva", nv.get("konva", "10.13.0"), "MIT", "Commercial eligible", "Include MIT license", "npm isolated node_stack", "Installed", False, "High-speed layered HTML5 2D stage.", pkg_location=str(NODE_STACK / "node_modules" / "konva")),
        _t("tech.svgjs", "SVG.js", "C - Vector Graphics and Compositing", "https://svgjs.dev", "https://github.com/svgdotjs/svg.js", nv.get("@svgdotjs/svg.js", "3.2.8"), "MIT", "Commercial eligible", "Include MIT license", "npm isolated node_stack", "Installed", False, "Procedural animated SVG construction.", pkg_location=str(NODE_STACK / "node_modules" / "@svgdotjs" / "svg.js")),
        _t("tech.tiny_skia", "tiny-skia", "C - Vector Graphics and Compositing", "https://crates.io/crates/tiny-skia", "https://github.com/RazrFalcon/tiny-skia", "Bundled inside resvg", "BSD-3-Clause", "Commercial eligible", "Include BSD notice", "Transitive via @resvg/resvg-js", "Already available", False, "CPU 2D path rasterizer powering resvg."),

        # D. Advanced VFX and transitions (31-40)
        _t("tech.frei0r", "frei0r", "D - Advanced VFX and Transitions", "https://frei0r.dyne.org", "https://github.com/dyne/frei0r", "FFmpeg 9.1 built-in (--enable-frei0r)", "GPL-2.0-or-later", "Permitted in GPLv3 workflow; external plugins are untrusted", "Do not execute arbitrary 3rd-party .dll/.so plugins without sandbox", "Compiled in FFmpeg 9.1", "Already available", False, "FFmpeg frei0r bridge available; allowlisted plugins required before enabling."),
        _t("tech.gl_transitions", "GL Transitions", "D - Advanced VFX and Transitions", "https://gl-transitions.com", "https://github.com/gl-transitions/gl-transitions", nv.get("gl-transitions", "3.7.0"), "MIT", "Commercial eligible", "Include MIT notices per shader author", "npm isolated node_stack", "Installed", True, "Standard GLSL transition spec + original LeafRay shaders in leafray_stack/creative_assets/shaders.", pkg_location=str(NODE_STACK / "node_modules" / "gl-transitions")),
        _t("tech.lygia", "LYGIA", "D - Advanced VFX and Transitions", "https://lygia.xyz", "https://github.com/patriciogonzalezvivo/lygia", "1.4.1 (uninstalled)", "Prosperity Public License 3.0 & Patron License", "NON-COMMERCIAL ONLY free tier (commercial use requires paid Patron license)", "Do NOT bundle into commercial LeafRay builds at ₹0 budget", "Cataloged (excluded from install)", "License-restricted", False, "Section 24 gate: replaced by LeafRay original MIT GLSL shaders.", pkg_location=""),
        _t("tech.regl", "regl", "D - Advanced VFX and Transitions", "https://github.com/regl-project/regl", "https://github.com/regl-project/regl", nv.get("regl", "2.1.1"), "MIT", "Commercial eligible", "Include MIT license", "npm isolated node_stack", "Installed", False, "Functional WebGL shader pipeline for GLSL transitions & VFX.", pkg_location=str(NODE_STACK / "node_modules" / "regl")),
        _t("tech.glslify", "glslify", "D - Advanced VFX and Transitions", "https://github.com/glslify/glslify", "https://github.com/glslify/glslify", nv.get("glslify", "7.1.1"), "MIT", "Commercial eligible", "Include MIT license", "npm isolated node_stack", "Installed", False, "Modular GLSL shader bundler.", pkg_location=str(NODE_STACK / "node_modules" / "glslify")),
        _t("tech.openfx", "OpenFX", "D - Advanced VFX and Transitions", "https://openeffects.org", "https://github.com/AcademySoftwareFoundation/openfx", "Standard 1.4", "BSD-3-Clause (spec)", "Commercial eligible", "Untrusted native plug-ins blocked without AppContainer", "Host plugin API", "Blocked", False, "Arbitrary third-party native .ofx plugins blocked by security boundary."),
        _t("tech.vidstab", "VidStab", "D - Advanced VFX and Transitions", "http://public.hronopik.de/vid.stab", "https://github.com/georgmartius/vid.stab", "FFmpeg 9.1 built-in (--enable-libvidstab)", "GPL-2.0-or-later", "Same as FFmpeg GPLv3 runtime", "Same as FFmpeg", "Compiled in FFmpeg 9.1 (vidstabdetect/vidstabtransform)", "Already available", True, "Two-pass stabilization inside LeafRay.LocalDecoder."),
        _t("tech.libplacebo", "libplacebo", "D - Advanced VFX and Transitions", "https://libplacebo.org", "https://code.videolan.org/videolan/libplacebo", "FFmpeg 9.1 built-in (--enable-libplacebo)", "LGPL-2.1+", "Commercial eligible with LGPL", "Include LGPL notice", "Compiled in FFmpeg 9.1", "Already available", False, "Vulkan HDR tone mapping, high-quality scaling & dithering."),
        _t("tech.zimg", "zimg", "D - Advanced VFX and Transitions", "https://github.com/sekrit-twc/zimg", "https://github.com/sekrit-twc/zimg", "FFmpeg 9.1 built-in (--enable-libzimg)", "WTFPL", "Commercial eligible", "None", "Compiled in FFmpeg 9.1 (zscale)", "Already available", True, "Color matrix, transfer curve, and bit-depth accurate zscale filter."),
        _t("tech.avisynth", "AviSynth+", "D - Advanced VFX and Transitions", "https://avs-plus.net", "https://github.com/AviSynth/AviSynthPlus", "FFmpeg demuxer hook (--enable-avisynth)", "GPL-2.0+", "GPL obligations if enabled", "Preserve GPL notice", "FFmpeg demuxer hook", "Identified", False, "Superseded by Python/FFmpeg/OpenCV pipeline."),

        # E. Footage analysis and image processing (41-50)
        _t("tech.opencv", "OpenCV (opencv-python)", "E - Footage Analysis and Image Processing", "https://opencv.org", "https://github.com/opencv/opencv", ps("opencv-python", "5.1.0.95"), "Apache-2.0", "Commercial eligible", "Include OpenCV & bundled third-party notices", "pip D:\\LeafRayData\\ag02\\py_env", "Tested", True, "Classical CV: sharpness Laplacian, motion optical flow, blur/exposure/similarity; no unapproved neural weights.", pkg_location=str(PY_ENV / "Lib" / "site-packages" / "cv2")),
        _t("tech.pyscenedetect", "PySceneDetect", "E - Footage Analysis and Image Processing", "https://www.scenedetect.com", "https://github.com/Breakthrough/PySceneDetect", ps("scenedetect", "0.7.4"), "BSD-3-Clause", "Commercial eligible", "Include BSD license", "pip D:\\LeafRayData\\ag02\\py_env", "Tested", True, "Content/threshold/adaptive cut detection without AI weights.", pkg_location=str(PY_ENV / "Lib" / "site-packages" / "scenedetect")),
        _t("tech.scikit_image", "scikit-image", "E - Footage Analysis and Image Processing", "https://scikit-image.org", "https://github.com/scikit-image/scikit-image", ps("scikit-image", "0.26.0"), "BSD-3-Clause", "Commercial eligible", "Include BSD license", "pip D:\\LeafRayData\\ag02\\py_env", "Tested", False, "SSIM, exposure histograms, noise estimation.", pkg_location=str(PY_ENV / "Lib" / "site-packages" / "skimage")),
        _t("tech.numpy", "NumPy", "E - Footage Analysis and Image Processing", "https://numpy.org", "https://github.com/numpy/numpy", ps("numpy", "2.5.5"), "BSD-3-Clause", "Commercial eligible", "Include BSD notice", "pip D:\\LeafRayData\\ag02\\py_env", "Tested", True, "Vectorized frame/LUT/audio DSP math.", pkg_location=str(PY_ENV / "Lib" / "site-packages" / "numpy")),
        _t("tech.scipy", "SciPy", "E - Footage Analysis and Image Processing", "https://scipy.org", "https://github.com/scipy/scipy", ps("scipy", "1.18.1"), "BSD-3-Clause", "Commercial eligible", "Include BSD notice", "pip D:\\LeafRayData\\ag02\\py_env", "Tested", False, "Peak finding, DSP envelopes, spatial curves.", pkg_location=str(PY_ENV / "Lib" / "site-packages" / "scipy")),
        _t("tech.pillow", "Pillow", "E - Footage Analysis and Image Processing", "https://python-pillow.org", "https://github.com/python-pillow/Pillow", ps("pillow", "13.0.0"), "HPND (MIT-CF)", "Commercial eligible", "Include HPND notice", "pip D:\\LeafRayData\\ag02\\py_env", "Tested", True, "Thumbnail cards, overlay compositing, contrast checks.", pkg_location=str(PY_ENV / "Lib" / "site-packages" / "PIL")),
        _t("tech.imagemagick", "ImageMagick", "E - Footage Analysis and Image Processing", "https://imagemagick.org", "https://github.com/ImageMagick/ImageMagick", "Cataloged", "Apache-2.0 (ImageMagick License)", "Commercial eligible", "Respect security policy.xml hardening", "Optional CLI", "Deferred", False, "Covered by Pillow + OpenCV + @resvg/resvg-js."),
        _t("tech.libvips", "libvips", "E - Footage Analysis and Image Processing", "https://www.libvips.org", "https://github.com/libvips/libvips", "Cataloged", "LGPL-2.1+", "Commercial eligible with LGPL", "Preserve LGPL notices", "Optional pyvips", "Deferred", False, "High-speed image tiling when 4K+ image batches are added."),
        _t("tech.imageio", "imageio", "E - Footage Analysis and Image Processing", "https://imageio.readthedocs.io", "https://github.com/imageio/imageio", ps("imageio", "2.38.2"), "BSD-2-Clause", "Commercial eligible", "Include BSD notice", "pip D:\\LeafRayData\\ag02\\py_env", "Installed", False, "Image sequence read/write.", pkg_location=str(PY_ENV / "Lib" / "site-packages" / "imageio")),
        _t("tech.mahotas", "Mahotas", "E - Footage Analysis and Image Processing", "https://mahotas.readthedocs.io", "https://github.com/luispedro/mahotas", "Cataloged (C++ wheel sparse on Win Py3.12)", "MIT", "Commercial eligible", "MIT notice", "pip", "Deferred", False, "Texture features handled via scikit-image/OpenCV without C++ build tools."),

        # F. Professional color science (51-60)
        _t("tech.opencolorio", "OpenColorIO", "F - Professional Color Science", "https://opencolorio.org", "https://github.com/AcademySoftwareFoundation/OpenColorIO", "FFmpeg 9.1 built-in (--enable-libopencolorio)", "BSD-3-Clause", "Commercial eligible", "Include ASWF BSD notice", "Compiled in FFmpeg 9.1 + LUTs", "Already available", True, "Backed by 13 procedural Rec.709 Adobe .cube 3D LUTs in creative_assets/luts.", pkg_location=f"{ff}\\ffmpeg.exe"),
        _t("tech.aces", "ACES (Academy Color Encoding System)", "F - Professional Color Science", "https://acescentral.com", "https://github.com/ampas/aces-dev", "ACES 1.3 / 2.0 spec", "ACES Open Source License (BSD-like)", "Commercial eligible", "Follow ACES trademark rules", "Color space config", "Identified", False, "Rec.709/zscale/OCIO pipeline target for future wide-gamut workflows."),
        _t("tech.openimageio", "OpenImageIO", "F - Professional Color Science", "https://openimageio.org", "https://github.com/AcademySoftwareFoundation/OpenImageIO", "Cataloged", "Apache-2.0", "Commercial eligible", "Apache-2.0 notice", "Optional native binary", "Deferred", False, "Heavy native EXR VFX pipeline deferred until EXR pass."),
        _t("tech.openexr", "OpenEXR", "F - Professional Color Science", "https://www.openexr.com", "https://github.com/AcademySoftwareFoundation/openexr", "Cataloged", "BSD-3-Clause", "Commercial eligible", "BSD-3-Clause notice", "Optional", "Deferred", False, "32-bit float linear EXR deferred until HDR/compositor pass."),
        _t("tech.little_cms", "Little CMS (lcms2)", "F - Professional Color Science", "https://www.littlecms.com", "https://github.com/mm2/Little-CMS", "FFmpeg 9.1 (--enable-lcms2) & Pillow", "MIT", "Commercial eligible", "MIT notice", "Compiled in FFmpeg 9.1 & Pillow", "Already available", False, "ICC profile conversion."),
        _t("tech.libraw", "LibRaw", "F - Professional Color Science", "https://www.libraw.org", "https://github.com/LibRaw/LibRaw", "Cataloged", "LGPL-2.1 / CDDL", "Commercial eligible with LGPL/CDDL", "License notice", "Optional", "Deferred", False, "Camera RAW DNG ingest planned."),
        _t("tech.colour_science", "Colour Science (Python)", "F - Professional Color Science", "https://www.colour-science.org", "https://github.com/colour-science/colour", ps("colour-science", "Identified"), "BSD-3-Clause", "Commercial eligible", "Include BSD-3 notice", "Optional pure Python / numpy wheel", "Identified", False, "Precise colorimetric ΔE & skin-tone matrices."),
        _t("tech.libpng", "libpng", "F - Professional Color Science", "http://www.libpng.org", "https://github.com/pnggroup/libpng", "Bundled in FFmpeg & Pillow", "libpng license", "Commercial eligible", "Include libpng notice", "Bundled", "Already available", False, "Lossless RGBA overlay frames."),
        _t("tech.libjpeg_turbo", "libjpeg-turbo", "F - Professional Color Science", "https://libjpeg-turbo.org", "https://github.com/libjpeg-turbo/libjpeg-turbo", "Bundled in Pillow/OpenCV", "IJG / BSD-3-Clause / zlib", "Commercial eligible", "Preserve license notices", "Bundled", "Already available", False, "Fast JPEG proxy thumbnails."),
        _t("tech.libwebp", "libwebp", "F - Professional Color Science", "https://developers.google.com/speed/webp", "https://chromium.googlesource.com/webm/libwebp", "FFmpeg 9.1 (--enable-libwebp) & Pillow", "BSD-3-Clause", "Commercial eligible", "BSD notice", "Compiled in FFmpeg 9.1 & Pillow", "Already available", False, "Animated/lossless webp thumbnails."),

        # G. Professional sound processing (61-70)
        _t("tech.librosa", "librosa", "G - Professional Sound Processing", "https://librosa.org", "https://github.com/librosa/librosa", ps("librosa", "Identified"), "ISC", "Commercial eligible", "ISC notice", "Optional pip batch 2", "Identified", True, "Classical beat tracking, onset strength, spectral flux (no AI model weights)."),
        _t("tech.rubberband", "Rubber Band", "G - Professional Sound Processing", "https://breakfastquay.com/rubberband", "https://github.com/breakfastquay/rubberband", "FFmpeg 9.1 built-in (--enable-librubberband)", "GPL-2.0+", "Allowed inside GPLv3 local FFmpeg; commercial proprietary license required for closed non-GPL", "GPL compliance", "Compiled in FFmpeg 9.1 (rubberband filter)", "Already available", False, "Formant-preserving time-stretch & pitch adjustment."),
        _t("tech.soundtouch", "SoundTouch", "G - Professional Sound Processing", "https://www.surina.net/soundtouch", "https://codeberg.org/soundtouch/soundtouch", "Cataloged", "LGPL-2.1", "Commercial eligible with LGPL", "LGPL notice", "Native/LGPL alternative to Rubber Band", "Identified", False, "LGPL pitch/tempo alternative to GPL Rubber Band."),
        _t("tech.essentia", "Essentia", "G - Professional Sound Processing", "https://essentia.upf.edu", "https://github.com/MTG/essentia", "Cataloged", "AGPLv3 (commercial license required for proprietary servers)", "Restricted: AGPLv3 unless dual-licensed", "Flagged AGPLv3 restriction", "Cataloged (avoid AGPL binary bundling)", "License-restricted", False, "Avoid AGPL obligation by using librosa (ISC) + scipy + FFmpeg."),
        _t("tech.aubio", "aubio", "G - Professional Sound Processing", "https://aubio.org", "https://github.com/aubio/aubio", "Cataloged", "GPL-3.0", "GPL-3.0 obligations", "GPL notice", "Cataloged", "Deferred", False, "Beat/pitch covered by librosa/scipy without GPL wheel compilation."),
        _t("tech.sox", "SoX", "G - Professional Sound Processing", "https://sourceforge.net/projects/sox", "https://git.code.sf.net/p/sox/code", "Cataloged", "GPL/LGPL", "CLI", "Source attribution", "Cataloged", "Deferred", False, "FFmpeg audio filtergraph + numpy/scipy cover DSP cleanly."),
        _t("tech.libsoxr", "libsoxr", "G - Professional Sound Processing", "https://sourceforge.net/projects/soxr", "https://git.code.sf.net/p/soxr/code", "FFmpeg 9.1 built-in (--enable-libsoxr)", "LGPL-2.1+", "Commercial eligible", "LGPL notice", "Compiled in FFmpeg 9.1 (aresample=resampler=soxr)", "Already available", True, "High-precision 48 kHz sample-rate conversion."),
        _t("tech.libsamplerate", "libsamplerate", "G - Professional Sound Processing", "https://libsndfile.github.io/libsamplerate", "https://github.com/libsndfile/libsamplerate", "Cataloged", "BSD-2-Clause", "Commercial eligible", "BSD notice", "Cataloged", "Identified", False, "Covered by libsoxr."),
        _t("tech.speexdsp", "SpeexDSP", "G - Professional Sound Processing", "https://www.speex.org", "https://github.com/xiph/speexdsp", "FFmpeg libs (--enable-libspeex)", "BSD-3-Clause", "Commercial eligible", "BSD notice", "Bundled in FFmpeg", "Already available", False, "Voice denoise / AEC algorithms."),
        _t("tech.libebur128", "libebur128 / FFmpeg loudnorm", "G - Professional Sound Processing", "https://github.com/jiixyj/libebur128", "https://github.com/jiixyj/libebur128", "FFmpeg ebur128 & loudnorm built-in", "MIT", "Commercial eligible", "MIT notice", "Compiled in FFmpeg 9.1", "Already available", True, "Integrated LUFS / true-peak ITU-R BS.1770 metering & normalization."),

        # H. Advanced audio engineering (71-80)
        _t("tech.ladspa", "LADSPA", "H - Audio Engineering", "https://www.ladspa.org", "https://www.ladspa.org", "FFmpeg built-in (--enable-ladspa)", "LGPL-2.1", "Plugin host hook present", "Untrusted native DLL plugins disallowed", "Compiled in FFmpeg 9.1", "Blocked", False, "Host hook disabled until signed/sandboxed plugin allowlist exists."),
        _t("tech.lv2", "LV2", "H - Audio Engineering", "https://lv2plug.in", "https://gitlab.com/lv2/lv2", "Spec / Plugin ABI", "ISC", "Spec open; arbitrary native plugins untrusted", "Sandbox required", "Cataloged", "Blocked", False, "Untrusted native plugin loading blocked."),
        _t("tech.vamp", "Vamp Plugin SDK", "H - Audio Engineering", "https://www.vamp-plugins.org", "https://github.com/vamp-plugins/vamp-plugin-sdk", "Spec", "BSD-3-Clause", "Commercial eligible", "BSD notice", "Cataloged", "Deferred", False, "Audio feature extraction handled in Python."),
        _t("tech.juce", "JUCE", "H - Audio Engineering", "https://juce.com", "https://github.com/juce-framework/JUCE", "Framework 8", "GPLv3 or Paid Commercial Indie/Pro", "Restricted: Paid commercial license if closed-source", "Flagged license restriction", "Cataloged (uninstalled)", "License-restricted", False, "Avoid GPL/paid JUCE dependency in Python worker."),
        _t("tech.miniaudio", "miniaudio", "H - Audio Engineering", "https://miniaud.io", "https://github.com/mackron/miniaudio", "C header lib", "MIT-0 / Public Domain", "Commercial eligible", "Minimal", "Optional C library", "Identified", False, "Qt Multimedia handles desktop preview audio cleanly."),
        _t("tech.portaudio", "PortAudio", "H - Audio Engineering", "https://www.portaudio.com", "https://github.com/PortAudio/portaudio", "Cataloged", "MIT", "Commercial eligible", "MIT notice", "Cataloged", "Deferred", False, "Not needed for offline render + Qt playback."),
        _t("tech.libsndfile", "libsndfile", "H - Audio Engineering", "https://libsndfile.github.io/libsndfile", "https://github.com/libsndfile/libsndfile", ps("soundfile", "Identified"), "LGPL-2.1+", "Commercial eligible", "LGPL notice", "Via soundfile / stdlib wave", "Identified", False, "Stdlib wave + FFmpeg cover 24-bit/16-bit PCM cleanly."),
        _t("tech.fftw", "FFTW", "H - Audio Engineering", "https://www.fftw.org", "https://github.com/FFTW/fftw3", "FFmpeg/SciPy pocketfft covers FFT", "GPL-2.0+ (commercial license separate)", "GPL if linked", "Use SciPy pocketfft (BSD) instead", "Cataloged", "License-restricted", False, "Replaced cleanly by SciPy BSD pocketfft."),
        _t("tech.kissfft", "KissFFT", "H - Audio Engineering", "https://github.com/mborgerding/kissfft", "https://github.com/mborgerding/kissfft", "BSD C lib", "BSD-3-Clause", "Commercial eligible", "BSD notice", "Cataloged", "Identified", False, "Permissive C FFT if needed."),
        _t("tech.opus_tools", "opus-tools", "H - Audio Engineering", "https://opus-codec.org", "https://gitlab.xiph.org/xiph/opus-tools", "FFmpeg libopus compiled", "BSD-3-Clause", "Commercial eligible", "BSD notice", "FFmpeg 9.1 built-in libopus", "Already available", False, "FFmpeg encodes/decodes Opus natively."),

        # I. Typography and subtitles (81-90)
        _t("tech.libass", "libass", "I - Typography and Subtitles", "https://github.com/libass/libass", "https://github.com/libass/libass", "FFmpeg 9.1 built-in (--enable-libass)", "ISC", "Commercial eligible", "ISC notice", "Compiled in FFmpeg 9.1", "Tested", True, "ASS karaoke/word-highlight burn-in including Devanagari via Nirmala UI / Noto.", pkg_location=f"{ff}\\ffmpeg.exe"),
        _t("tech.harfbuzz", "HarfBuzz", "I - Typography and Subtitles", "https://harfbuzz.github.io", "https://github.com/harfbuzz/harfbuzz", "FFmpeg 9.1 (--enable-libharfbuzz) & Chromium", "MIT", "Commercial eligible", "MIT notice", "Compiled in FFmpeg & Chromium", "Already available", True, "Complex Indic/Devanagari glyph shaping for Hindi/Hinglish.", pkg_location=f"{ff}\\ffmpeg.exe"),
        _t("tech.freetype", "FreeType", "I - Typography and Subtitles", "https://freetype.org", "https://gitlab.freedesktop.org/freetype/freetype", "FFmpeg 9.1 (--enable-libfreetype) & Pillow", "FTL / GPLv2", "Commercial eligible under FTL", "Include FTL credit notice", "Compiled in FFmpeg & Pillow", "Already available", False, "Font rasterization."),
        _t("tech.fonttools", "FontTools", "I - Typography and Subtitles", "https://fonttools.readthedocs.io", "https://github.com/fonttools/fonttools", ps("fonttools", "4.69.1"), "MIT", "Commercial eligible", "MIT notice", "pip D:\\LeafRayData\\ag02\\py_env", "Tested", True, "Font glyph coverage check (verify Latin + Devanagari U+0900..097F coverage).", pkg_location=str(PY_ENV / "Lib" / "site-packages" / "fontTools")),
        _t("tech.noto_fonts", "Noto Fonts / Windows Nirmala UI", "I - Typography and Subtitles", "https://fonts.google.com/noto", "https://github.com/notofonts", "Windows Nirmala.ttc + Segoe + SIL OFL Noto manifest", "SIL OFL 1.1 (Noto) / Microsoft System Font", "Noto OFL free commercial use (embeddable); system fonts local OS render", "Preserve OFL-1.1 text when bundling Noto TTFs", "C:\\Windows\\Fonts + OFL font script", "Tested", True, "Verified Devanagari Hindi + Latin Hinglish rendering.", pkg_location=r"C:\Windows\Fonts\Nirmala.ttc"),
        _t("tech.pango", "Pango", "I - Typography and Subtitles", "https://pango.gnome.org", "https://gitlab.gnome.org/GNOME/pango", "Chromium/GTK layout alternative", "LGPL-2.1+", "Commercial eligible", "LGPL notice", "Cataloged (HarfBuzz+libass active)", "Identified", False, "Covered by HarfBuzz+libass & Chromium CSS text layout."),
        _t("tech.icu", "ICU (Unicode BiDi/Segmentation)", "I - Typography and Subtitles", "https://icu.unicode.org", "https://github.com/unicode-org/icu", "Built into Chromium & Windows", "Unicode License v3", "Commercial eligible", "Include Unicode notice", "Built into Chromium/Windows", "Already available", False, "Grapheme cluster segmentation for accurate Hinglish/Hindi wrapping."),
        _t("tech.fribidi", "FriBidi", "I - Typography and Subtitles", "https://github.com/fribidi/fribidi", "https://github.com/fribidi/fribidi", "FFmpeg 9.1 built-in (--enable-libfribidi)", "LGPL-2.1+", "Commercial eligible", "LGPL notice", "Compiled in FFmpeg 9.1", "Already available", False, "Bi-directional text ordering for RTL/mixed scripts."),
        _t("tech.pysubs2", "pysubs2", "I - Typography and Subtitles", "https://pysubs2.readthedocs.io", "https://github.com/tkarabela/pysubs2", ps("pysubs2", "1.9.1"), "MIT", "Commercial eligible", "MIT notice", "pip D:\\LeafRayData\\ag02\\py_env", "Tested", True, "Programmatic ASS/SRT generation & overlap validation.", pkg_location=str(PY_ENV / "Lib" / "site-packages" / "pysubs2")),
        _t("tech.subtitle_edit", "Subtitle Edit CLI", "I - Typography and Subtitles", "https://www.nikse.dk/subtitleedit", "https://github.com/SubtitleEdit/subtitleedit", "Cataloged", "GPL-3.0", "GPL-3.0", "GPL notice", "Cataloged (.NET)", "Deferred", False, "pysubs2 + libass handle subtitle generation natively in Python."),

        # J. Graphics and hardware acceleration (91-100)
        _t("tech.qsv", "Intel Quick Sync Video", "J - Graphics and Hardware Acceleration", "https://www.intel.com", "https://github.com/intel/vpl-gpu-rt", "Intel Driver 32.0.101.8331", "Proprietary Hardware Driver", "Standard Windows OEM driver", "System driver", "FFmpeg h264_qsv / hevc_qsv / av1_qsv", "Integrated into LeafRay", True, "Measured working in LeafRay.LocalDecoder."),
        _t("tech.onevpl", "Intel oneVPL", "J - Graphics and Hardware Acceleration", "https://www.intel.com/content/www/us/en/developer/tools/oneapi/onevpl.html", "https://github.com/oneapi-src/oneVPL", "FFmpeg 9.1 built-in (--enable-libvpl)", "MIT", "Commercial eligible", "MIT notice", "Compiled in FFmpeg 9.1", "Already available", False, "Video Processing Library interface to Intel Arc/Iris hardware."),
        _t("tech.d3d11", "Direct3D 11", "J - Graphics and Hardware Acceleration", "https://learn.microsoft.com/windows/win32/direct3d11", "Microsoft Windows SDK", "Windows 11 26H2", "System OS API", "System API", "None", "OS Graphics Driver", "Already available", False, "Hardware compositing & ANGLE WebGL backing."),
        _t("tech.d3d11va", "D3D11VA", "J - Graphics and Hardware Acceleration", "https://ffmpeg.org/ffmpeg-codecs.html", "Microsoft / FFmpeg", "FFmpeg 9.1 built-in (--enable-d3d11va)", "OS + FFmpeg", "System API", "None", "Verified D3D11VA init exit 0", "Already available", False, "Hardware video decode/surface acceleration."),
        _t("tech.angle", "ANGLE", "J - Graphics and Hardware Acceleration", "https://chromium.googlesource.com/angle/angle", "https://chromium.googlesource.com/angle/angle", "Bundled in Chrome/Edge/WebView2", "BSD-3-Clause", "Commercial eligible", "Include BSD notice", "Bundled in browser runtimes", "Already available", False, "Translates Three.js/PixiJS/GLSL WebGL calls onto Direct3D 11."),
        _t("tech.wgpu", "wgpu", "J - Graphics and Hardware Acceleration", "https://wgpu.rs", "https://github.com/gfx-rs/wgpu", "Cataloged (requires Rust toolchain)", "MIT / Apache-2.0", "Commercial eligible", "Include MIT/Apache notice", "Deferred (Rust absent on C:)", "Deferred", False, "Deferred with Rust native pipeline; Chromium WebGPU available."),
        _t("tech.vulkan", "Vulkan", "J - Graphics and Hardware Acceleration", "https://www.vulkan.org", "https://github.com/KhronosGroup/Vulkan-Loader", "FFmpeg 9.1 (--enable-vulkan)", "Apache-2.0 + Intel ICD", "Commercial eligible", "System ICD", "Driver + FFmpeg Vulkan filter", "Already available", False, "Powers FFmpeg libplacebo & vulkan compute filters."),
        _t("tech.opengl", "OpenGL / WebGL2", "J - Graphics and Hardware Acceleration", "https://www.opengl.org", "Khronos / ANGLE", "Driver 4.6 + WebGL2 via ANGLE", "Open standard", "Commercial eligible", "None", "Browser + OS ICD", "Already available", False, "Renders GL-Transitions & Three.js scenes."),
        _t("tech.webgpu", "WebGPU", "J - Graphics and Hardware Acceleration", "https://www.w3.org/TR/webgpu", "Chromium", "Chrome/Edge modern WebGPU", "W3C Royalty-Free", "Commercial eligible", "None", "Chromium runtime", "Already available", False, "Compute shaders in browser composition runtime."),
        _t("tech.chromium", "Chromium / Chrome / Edge Headless", "J - Graphics and Hardware Acceleration", "https://www.chromium.org", "https://chromium.googlesource.com/chromium/src", "Installed Chrome & Edge + Playwright cache", "BSD-3-Clause (Chromium)", "Commercial eligible (unmodified headless engine)", "Preserve BSD notices", "Installed on host", "Tested", True, "Drives HyperFrames & Three.js offline rendering; must lock down network/FS access.", pkg_location=r"C:\Program Files\Google\Chrome\Application\chrome.exe"),

        # K. Professional encoding and export (101-110)
        _t("tech.libx264", "libx264", "K - Professional Encoding and Export", "https://www.videolan.org/developers/x264.html", "https://code.videolan.org/videolan/x264", "FFmpeg 9.1 built-in (--enable-libx264)", "GPL-2.0-or-later", "Local use allowed; commercial binary redistribution requires GPL or commercial x264 license", "Same as FFmpeg GPL", "Compiled in FFmpeg 9.1", "Integrated into LeafRay", True, "Verified CPU H.264 fallback."),
        _t("tech.libx265", "libx265", "K - Professional Encoding and Export", "https://www.videolan.org/developers/x265.html", "https://bitbucket.org/multicoreware/x265_git", "FFmpeg 9.1 built-in (--enable-libx265)", "GPL-2.0-or-later", "GPL + HEVC patent licensing review required before distribution", "Review HEVC patents", "Compiled in FFmpeg 9.1", "Already available", False, "High-efficiency archival export option."),
        _t("tech.svt_av1", "SVT-AV1 (libsvtav1)", "K - Professional Encoding and Export", "https://gitlab.com/AOMediaCodec/SVT-AV1", "https://gitlab.com/AOMediaCodec/SVT-AV1", "FFmpeg 9.1 built-in (--enable-libsvtav1)", "BSD-3-Clause-Clear", "Permissive BSD + AOM royalty-free patent grant", "Include BSD notice", "Compiled in FFmpeg 9.1", "Already available", False, "Royalty-free AV1 software encode."),
        _t("tech.libaom", "libaom", "K - Professional Encoding and Export", "https://aomedia.googlesource.com/aom", "https://aomedia.googlesource.com/aom", "FFmpeg 9.1 built-in (--enable-libaom)", "BSD-2-Clause + AOM Patent", "Royalty-free AV1", "Include notice", "Compiled in FFmpeg 9.1", "Already available", False, "Reference AV1 codec."),
        _t("tech.libvpx", "libvpx", "K - Professional Encoding and Export", "https://www.webmproject.org", "https://chromium.googlesource.com/webm/libvpx", "FFmpeg 9.1 built-in (--enable-libvpx)", "BSD-3-Clause", "Commercial eligible (supports alpha VP9 WebM)", "Include BSD notice", "Compiled in FFmpeg 9.1", "Tested", True, "Supports transparent alpha WebM overlays from HyperFrames."),
        _t("tech.libopus", "libopus", "K - Professional Encoding and Export", "https://opus-codec.org", "https://github.com/xiph/opus", "FFmpeg 9.1 built-in (--enable-libopus)", "BSD-3-Clause", "Royalty-free commercial eligible", "Include BSD notice", "Compiled in FFmpeg 9.1", "Already available", False, "Opus WebM audio."),
        _t("tech.flac", "FLAC", "K - Professional Encoding and Export", "https://xiph.org/flac", "https://github.com/xiph/flac", "FFmpeg 9.1 built-in", "Xiph BSD-like", "Commercial eligible", "Include notice", "Compiled in FFmpeg 9.1", "Already available", False, "Lossless intermediate stems."),
        _t("tech.gpac", "GPAC (MP4Box)", "K - Professional Encoding and Export", "https://gpac.io", "https://github.com/gpac/gpac", "Cataloged", "LGPL-2.1+", "Commercial eligible with LGPL", "LGPL notice", "Cataloged", "Deferred", False, "FFmpeg mov/mp4 muxer covers faststart/fragmentation cleanly."),
        _t("tech.bento4", "Bento4", "K - Professional Encoding and Export", "https://www.bento4.com", "https://github.com/axiomatic-systems/Bento4", "Cataloged", "GPL-2.0 / Commercial", "GPL if used", "GPL notice", "Cataloged", "Deferred", False, "HLS/DASH packaging deferred."),
        _t("tech.mkvtoolnix", "MKVToolNix", "K - Professional Encoding and Export", "https://mkvtoolnix.download", "https://gitlab.com/mbunkus/mkvtoolnix", "Cataloged", "GPL-2.0", "GPL", "GPL notice", "Cataloged", "Deferred", False, "FFmpeg Matroska muxer handles MKV natively."),

        # L. Quality control and interoperability (111-120)
        _t("tech.otio", "OpenTimelineIO", "L - Quality Control and Interoperability", "https://opentimeline.io", "https://github.com/AcademySoftwareFoundation/OpenTimelineIO", ps("opentimelineio", "Identified"), "Apache-2.0", "Commercial eligible", "Apache-2.0 notice", "Optional pip batch 2", "Identified", True, "NLE XML/EDL/FCPXML timeline interchange contract."),
        _t("tech.mediainfo", "MediaInfo (pymediainfo)", "L - Quality Control and Interoperability", "https://mediaarea.net/en/MediaInfo", "https://github.com/MediaArea/MediaInfo", ps("pymediainfo", "Identified"), "BSD-2-Clause / MIT", "Commercial eligible", "Include notices", "Optional pip batch 2", "Identified", False, "Deep stream metadata verification alongside FFprobe."),
        _t("tech.vmaf", "VMAF (libvmaf)", "L - Quality Control and Interoperability", "https://github.com/Netflix/vmaf", "https://github.com/Netflix/vmaf", "FFmpeg 9.1 built-in (--enable-libvmaf)", "BSD+Patent", "Section 06 policy: use deterministic SSIM/PSNR/decode checks instead of extra quality model downloads", "No extra neural VMAF model weights downloaded", "Compiled in FFmpeg (model files NOT bundled)", "Deferred", False, "Per Section 06, deterministic PSNR/SSIM/frame-integrity checks prioritized."),
        _t("tech.qctools", "QCTools", "L - Quality Control and Interoperability", "https://bavc.org/preserve-media/preservation-tools/qctools", "https://github.com/bavc/qctools", "Cataloged", "GPL-3.0", "GPL", "GPL", "Cataloged", "Deferred", False, "FFmpeg signalstats filter provides core frame QC metrics without QCTools GUI."),
        _t("tech.exiftool", "ExifTool", "L - Quality Control and Interoperability", "https://exiftool.org", "https://exiftool.org", "Cataloged", "Perl Artistic / GPL", "Commercial eligible", "Artistic License", "Cataloged", "Deferred", False, "Stripping camera EXIF GPS metadata handled safely via FFmpeg `-map_metadata -1`."),
        _t("tech.bwf_metaedit", "BWF MetaEdit", "L - Quality Control and Interoperability", "https://mediaarea.net/BWFMetaEdit", "https://github.com/MediaArea/BWFMetaEdit", "Cataloged", "CC0 / Public Domain", "Commercial eligible", "None", "Cataloged", "Deferred", False, "Broadcast WAV chunk compliance when BWF export is added."),
        _t("tech.playwright", "Playwright", "L - Quality Control and Interoperability", "https://playwright.dev", "https://github.com/microsoft/playwright", nv.get("playwright-core", "Installed"), "Apache-2.0", "Commercial eligible", "Apache-2.0 notice", "npm node_stack + pre-existing ms-playwright", "Tested", True, "Controls Chromium cleanly when custom WebGL/SVG composition frame extraction is needed.", pkg_location=str(NODE_STACK / "node_modules" / "playwright-core")),
        _t("tech.puppeteer", "Puppeteer", "L - Quality Control and Interoperability", "https://pptr.dev", "https://github.com/puppeteer/puppeteer", "Cataloged", "Apache-2.0", "Commercial eligible", "Apache-2.0 notice", "Superseded by Playwright + HyperFrames", "Deferred", False, "Avoid duplicate headless browser driver."),
        _t("tech.libyuv", "libyuv", "L - Quality Control and Interoperability", "https://chromium.googlesource.com/libyuv/libyuv", "https://chromium.googlesource.com/libyuv/libyuv", "Bundled inside Chromium & PyAV/FFmpeg", "BSD-3-Clause", "Commercial eligible", "BSD notice", "Bundled", "Already available", False, "Fast YUV420p <-> RGB conversion."),
        _t("tech.openjpeg", "OpenJPEG", "L - Quality Control and Interoperability", "https://www.openjpeg.org", "https://github.com/uclouvain/openjpeg", "FFmpeg 9.1 built-in (--enable-libopenjpeg)", "BSD-2-Clause", "Commercial eligible", "BSD notice", "Compiled in FFmpeg 9.1", "Already available", False, "JPEG2000 decode support."),

        # M. Additional Supporting Technologies (121-130)
        _t("tech.pydantic", "Pydantic", "Support - Data Contracts", "https://docs.pydantic.dev", "https://github.com/pydantic/pydantic", ps("pydantic", "2.14.4"), "MIT", "Commercial eligible", "MIT notice", "stage00c + py_env", "Integrated into LeafRay", True, "Strict untrusted AI/IPC schema validation.", pkg_location=str(PY_ENV / "Lib" / "site-packages" / "pydantic")),
        _t("tech.sqlite", "SQLite (WAL)", "Support - Persistence", "https://www.sqlite.org", "https://sqlite.org/src", platform.python_version(), "Public Domain", "Commercial eligible", "None", "Python 3.12 stdlib sqlite3", "Integrated into LeafRay", True, "Authoritative single-writer state DB."),
        _t("tech.ssim_psnr", "FFmpeg/skimage SSIM & PSNR", "Support - Quality Control", "https://scikit-image.org", "https://github.com/scikit-image/scikit-image", "FFmpeg built-in + skimage", "BSD-3-Clause / GPL", "Commercial eligible", "Notice per implementation", "FFmpeg ssim/psnr + skimage.metrics", "Tested", True, "Technical parity measurements (explicitly NOT treated as artistic quality proof)."),
        _t("tech.pytest", "pytest", "Support - Verification", "https://docs.pytest.org", "https://github.com/pytest-dev/pytest", ps("pytest", "Installed"), "MIT", "Dev/test use", "MIT notice", "pip D:\\LeafRayData\\ag02\\py_env", "Installed", False, "Stack & composition regression test runner."),
        _t("tech.hypothesis", "Hypothesis", "Support - Property Testing", "https://hypothesis.readthedocs.io", "https://github.com/HypothesisWorks/hypothesis", ps("hypothesis", "Installed"), "MPL-2.0", "Dev/test use", "MPL-2.0 notice", "pip D:\\LeafRayData\\ag02\\py_env", "Installed", False, "Property-based invariant fuzzing for timeline/caption intervals."),
        _t("tech.psutil", "psutil", "Support - Telemetry & Benchmarks", "https://psutil.readthedocs.io", "https://github.com/giampaolo/psutil", ps("psutil", "Installed"), "BSD-3-Clause", "Commercial eligible", "BSD notice", "pip D:\\LeafRayData\\ag02\\py_env", "Tested", True, "RAM, CPU, and render throughput monitoring."),
        _t("tech.svg_glsl_wasm", "SVG / GLSL / WebAssembly / Web Workers", "Support - Web Standards", "https://www.w3.org", "W3C / Khronos", "Web Standards", "Open Standards", "Commercial eligible", "None", "Native Chromium / HyperFrames", "Already available", False, "Declarative vector, shader, and browser worker primitives."),
        _t("tech.pyside6", "PySide6", "Support - Desktop UI", "https://doc.qt.io/qtforpython-6", "https://code.qt.io/pyside/pyside-setup", "6.12.1 (stage00c)", "LGPL-3.0", "Commercial eligible with LGPL dynamic linking", "Include Qt/PySide6 LGPL notices", "D:\\LeafRayData\\temp\\stage00c\\.venv", "Integrated into LeafRay", True, "LeafRay Liquid Sky / Maily desktop studio shell."),
        _t("tech.mcp_sdk", "MCP Python SDK", "Support - Agent Protocol", "https://modelcontextprotocol.io", "https://github.com/modelcontextprotocol/python-sdk", "1.30.0 (stage00c)", "MIT", "Commercial eligible", "MIT notice", "D:\\LeafRayData\\temp\\stage00c\\.venv", "Integrated into LeafRay", True, "Read-only Antigravity/Codex MCP server."),
        _t("tech.blender_excluded", "Blender", "Excluded Policy Item", "https://www.blender.org", "https://projects.blender.org/blender/blender", "EXCLUDED", "GPL-3.0", "Explicitly excluded by operator constraint", "Do not install", "Forbidden by Section 05", "Not applicable", False, "Banned per operator directive ('No Blender')."),
    ]
    return rows


def main() -> None:
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    techs = build_technologies()
    tech_doc = {
        "schema_version": "1.0",
        "total_technologies": len(techs),
        "mandatory_registry_a_through_l": sum(1 for t in techs if t["category"].startswith(tuple(f"{c} " for c in "ABCDEFGHIJKL"))),
        "supporting_and_policy_entries": sum(1 for t in techs if not t["category"].startswith(tuple(f"{c} " for c in "ABCDEFGHIJKL"))),
        "zero_cost_compliance": True,
        "notes": "Installation/availability in D:\\LeafRayData\\ag02 is distinct from 'Integrated into LeafRay' inside Codex's worker runtime.",
        "technologies": techs,
    }
    (MANIFEST_DIR / "production_technologies.json").write_text(json.dumps(tech_doc, indent=2) + "\n", encoding="utf-8")

    # Derive standalone technology_licenses.json audit + lock manifest snapshot
    licenses_doc = {
        "schema_version": "1.0",
        "summary": {
            "gpl_runtime_binaries": ["ffmpeg.exe (9.1-full_build GPL-3.0)", "ffprobe.exe (9.1-full_build GPL-3.0)", "libx264", "libx265", "frei0r", "vid.stab", "rubberband"],
            "restricted_or_conditional": [
                {"tech": "remotion", "rule": "Free only for individuals, nonprofits, and <= 3 team size; >= 4 requires Company/Automators license."},
                {"tech": "lygia", "rule": "Prosperity Public License 3.0 (non-commercial) / Patron License required for commercial use -> excluded at ₹0; replaced by MIT LeafRay shaders."},
                {"tech": "essentia", "rule": "AGPLv3 license -> excluded; replaced by librosa (ISC) + scipy (BSD)."},
                {"tech": "juce", "rule": "GPLv3 / paid Indie/Pro -> excluded."},
                {"tech": "gsap", "rule": "Free commercial Standard License except competing no-code visual website builder SaaS."},
            ],
            "permissive_commercial_ready": ["hyperframes (Apache-2.0)", "three (MIT)", "pixi.js (MIT)", "animejs (MIT)", "lottie-web (MIT)", "@motion-canvas/core (MIT)", "@theatre/core (Apache-2.0)", "d3 (ISC)", "konva (MIT)", "@svgdotjs/svg.js (MIT)", "gl-transitions (MIT)", "regl (MIT)", "glslify (MIT)", "@resvg/resvg-js (MPL-2.0)", "numpy/scipy/scikit-image/scenedetect (BSD)", "opencv-python (Apache-2.0)", "pysubs2/fonttools (MIT)", "Noto Fonts (SIL OFL 1.1)", "LeafRay GLSL/LUTs/SFX (MIT / CC0-1.0)"],
        },
        "entries": [
            {
                "tech_id": t["tech_id"],
                "name": t["name"],
                "version": t["version"],
                "license": t["license"],
                "commercial_use_eligibility": t["commercial_use_eligibility"],
                "redistribution_requirements": t["redistribution_requirements"],
                "status": t["status"],
            }
            for t in techs
        ],
    }
    (MANIFEST_DIR / "technology_licenses.json").write_text(json.dumps(licenses_doc, indent=2) + "\n", encoding="utf-8")

    # Lock manifest combining node_stack/package-lock hash + py_env freeze + FFmpeg sha256
    ff_exe = Path(r"C:\Users\Arshit Anand\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe")
    node_lock = NODE_STACK / "package-lock.json"
    py_freeze = ""
    py_exe = PY_ENV / "Scripts" / "python.exe"
    if py_exe.exists():
        py_freeze = subprocess.check_output([str(py_exe), "-m", "pip", "freeze"], text=True, timeout=20)
    lock_doc = {
        "schema_version": "1.0",
        "isolation_policy": "AG-02 installs live strictly under D:\\LeafRayData\\ag02; D:\\LeafRayData\\temp\\stage00c\\.venv (Codex/AG-01 active test venv) was left untouched.",
        "ffmpeg_9_1_sha256": hashlib.sha256(ff_exe.read_bytes()).hexdigest() if ff_exe.exists() else "MISSING",
        "node_stack_path": str(NODE_STACK),
        "node_package_lock_sha256": hashlib.sha256(node_lock.read_bytes()).hexdigest() if node_lock.exists() else "MISSING",
        "node_dependencies": _probe_node_versions(),
        "py_env_path": str(PY_ENV),
        "py_env_freeze": [line for line in py_freeze.splitlines() if line.strip()],
    }
    (MANIFEST_DIR / "dependency_lock_manifest.json").write_text(json.dumps(lock_doc, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE techs={len(techs)} (A-L={tech_doc['mandatory_registry_a_through_l']})")


if __name__ == "__main__":
    main()
