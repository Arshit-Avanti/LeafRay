"""LEAFRAY Pro Studio — Manim & Motion-Canvas Inspired Mathematical/Vector Diagram Builder.

Generates deterministic SVG path data for parametric curves, coordinate axes,
Lissajous harmonics, trajectory vectors, and spline flow diagrams rendered
frame-accurately via GSAP stroke-dashoffset draw-on inside web_renderer.mjs.
"""

from __future__ import annotations

import math
from typing import Any


def build_parametric_svg_spec(
    *,
    kind: str = "velocity_curve",
    title: str = "KINEMATIC VECTOR",
    kicker: str = "MATHEMATICAL ANALYSIS",
    caption: str = "",
    points: list[tuple[float, float]] | None = None,
    width: int = 440,
    height: int = 210,
    tokens: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Produce a Manim/Motion-Canvas vector diagram payload for `vector_math_diagram` layers."""
    pad_x, pad_y = 32, 24
    inner_w = width - pad_x * 2
    inner_h = height - pad_y * 2

    if points and len(points) >= 2:
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(ys), max(ys)
        dx = max(1e-5, xmax - xmin)
        dy = max(1e-5, ymax - ymin)
        coords = [
            (pad_x + ((x - xmin) / dx) * inner_w, pad_y + (1.0 - (y - ymin) / dy) * inner_h)
            for x, y in points
        ]
    elif kind == "lissajous":
        coords = [
            (
                width * 0.5 + math.sin(3 * t + math.pi * 0.25) * (inner_w * 0.42),
                height * 0.5 + math.sin(2 * t) * (inner_h * 0.42),
            )
            for t in [i * 2.0 * math.pi / 96.0 for i in range(97)]
        ]
    elif kind == "damped_spring":
        coords = []
        for i in range(80):
            u = i / 79.0
            val = 0.5 - 0.46 * math.exp(-3.4 * u) * math.cos(u * 4.5 * math.pi)
            coords.append((pad_x + u * inner_w, pad_y + (1.0 - val) * inner_h))
    else:
        # Smooth velocity / S-curve trajectory
        coords = []
        for i in range(64):
            u = i / 63.0
            val = math.sin(u * math.pi) ** 1.4
            coords.append((pad_x + u * inner_w, pad_y + (1.0 - val) * inner_h))

    d_main = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    axis_x = f"M {pad_x},{height - pad_y} L {width - pad_x},{height - pad_y}"
    axis_y = f"M {pad_x},{height - pad_y} L {pad_x},{pad_y}"
    peak = min(coords, key=lambda pt: pt[1])

    tok = dict(tokens or {})
    return {
        "kicker": kicker,
        "title": title,
        "caption": caption,
        "width_px": width + 50,
        "svg_width": width,
        "svg_height": height,
        "paths": [axis_x, axis_y, d_main],
        "nodes": [
            {"x": round(coords[0][0], 1), "y": round(coords[0][1], 1), "label": "START"},
            {"x": round(peak[0], 1), "y": round(peak[1], 1), "label": "PEAK"},
            {"x": round(coords[-1][0], 1), "y": round(coords[-1][1], 1), "label": "END"},
        ],
        **({"tokens": {k: tok[k] for k in ("primary", "accent", "surface_dark", "surface_light", "radius_px", "stroke_px", "mono_font", "display_font", "body_font") if k in tok}} if tok else {}),
    }
