"""LEAFRAY Pro Studio — Unified AI-Controllable Video Production Engine.

Integrates V2 Studio's declarative composition architecture, WebGL2/Three.js/GSAP/GLSL
motion renderer, MediaPipe segmentation/pose/face tracking, perspective ground projection,
cinematic color grading, and procedural + dialogue audio mastering with V1 Pro Editing's
volumetric lighting, anamorphic streaks, trauma camera shake, shockwave displacement,
atmospheric particles, Lucas-Kanade optical flow tracking, and objective evaluation,
accelerated on Windows 11 via Intel D3D11 ANGLE WebGL2 and QSV/x264 encoding.
"""

from pathlib import Path
import site
import sys

_REPO_ROOT = Path(__file__).resolve().parents[2]
for _extra_site in (
    Path(r"D:\LeafRayData\temp\stage00c\.venv\Lib\site-packages"),
    Path(r"D:\LeafRayData\ag02\py_env\Lib\site-packages"),
    _REPO_ROOT / ".venv" / "matte",
):
    if _extra_site.is_dir() and str(_extra_site) not in sys.path:
        site.addsitedir(str(_extra_site))

__all__ = ["render_composition", "validate_composition"]


def __getattr__(name: str):
    if name in __all__:
        from . import composition_engine
        return getattr(composition_engine, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
