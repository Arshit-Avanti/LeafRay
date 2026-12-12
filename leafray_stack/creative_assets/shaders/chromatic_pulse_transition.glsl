// SPDX-License-Identifier: MIT
// LeafRay Original Procedural Shader: Chromatic Optical Zoom Pulse Transition
// Restrained radial lens pull with clamped RGB dispersion (no strobing).

uniform float zoomAmount;       // range [0.05, 0.5], default 0.24
uniform float chromaOffset;     // range [0.0, 0.03], default 0.012

vec4 transition(vec2 uv) {
    vec2 centered = uv - 0.5;
    float bell = sin(progress * 3.14159265);
    float zoom = 1.0 - bell * zoomAmount;
    vec2 zoomedUv = centered * zoom + 0.5;
    vec2 radial = normalize(centered + vec2(1e-5)) * chromaOffset * bell;

    float rFrom = getFromColor(clamp(zoomedUv + radial, vec2(0.0), vec2(1.0))).r;
    float gFrom = getFromColor(clamp(zoomedUv, vec2(0.0), vec2(1.0))).g;
    float bFrom = getFromColor(clamp(zoomedUv - radial, vec2(0.0), vec2(1.0))).b;

    float rTo = getToColor(clamp(zoomedUv - radial, vec2(0.0), vec2(1.0))).r;
    float gTo = getToColor(clamp(zoomedUv, vec2(0.0), vec2(1.0))).g;
    float bTo = getToColor(clamp(zoomedUv + radial, vec2(0.0), vec2(1.0))).b;

    vec4 cFrom = vec4(rFrom, gFrom, bFrom, 1.0);
    vec4 cTo = vec4(rTo, gTo, bTo, 1.0);
    return mix(cFrom, cTo, smoothstep(0.25, 0.75, progress));
}
