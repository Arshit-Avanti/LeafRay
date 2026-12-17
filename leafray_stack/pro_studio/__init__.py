"""LEAFRAY Pro Studio — Unified AI-Controllable Video Production Engine.

Integrates V2 Studio's declarative composition architecture, WebGL2/Three.js/GSAP/GLSL
motion renderer, MediaPipe segmentation/pose/face tracking, perspective ground projection,
cinematic color grading, and procedural + dialogue audio mastering with V1 Pro Editing's
volumetric lighting, anamorphic streaks, trauma camera shake, shockwave displacement,
atmospheric particles, Lucas-Kanade optical flow tracking, and objective evaluation,
accelerated on Windows 11 via Intel D3D11 ANGLE WebGL2 and QSV/x264 encoding.
"""

__all__ = ["render_composition", "validate_composition"]


def __getattr__(name: str):
    if name in __all__:
        from . import composition_engine
        return getattr(composition_engine, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
