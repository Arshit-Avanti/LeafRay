// SPDX-License-Identifier: MIT
// LeafRay Original Procedural Shader: Split-Panel Depth Parallax Wipe

uniform float gapWidth;     // range [0.0, 0.04], default 0.012
uniform float parallax;     // range [0.02, 0.35], default 0.16

vec4 transition(vec2 uv) {
    float p = smoothstep(0.0, 1.0, progress);
    float split = 0.5 * (1.0 - p);
    float distFromCenter = abs(uv.y - 0.5);
    if (distFromCenter > (0.5 - split)) {
        vec2 shifted = vec2(uv.x, clamp(uv.y + sign(uv.y - 0.5) * parallax * (1.0 - p), 0.0, 1.0));
        return getToColor(shifted);
    }
    if (abs(distFromCenter - (0.5 - split)) < gapWidth * (1.0 - p)) {
        return vec4(0.95, 0.97, 1.0, 1.0);
    }
    vec2 fromShift = vec2(clamp(uv.x - parallax * 0.35 * p, 0.0, 1.0), uv.y);
    return getFromColor(fromShift);
}
