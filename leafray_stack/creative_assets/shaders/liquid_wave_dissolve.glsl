// SPDX-License-Identifier: MIT
// LeafRay Original Procedural Shader: Organic Liquid Wave Dissolve

uniform float amplitude;    // range [0.01, 0.12], default 0.045
uniform float frequency;    // range [4.0, 24.0], default 11.0

vec4 transition(vec2 uv) {
    float envelope = sin(progress * 3.14159265);
    vec2 wave = vec2(
        sin(uv.y * frequency + progress * 6.28318) * amplitude * envelope,
        cos(uv.x * (frequency * 0.85) - progress * 6.28318) * amplitude * 0.65 * envelope
    );
    vec2 uvA = clamp(uv + wave, vec2(0.0), vec2(1.0));
    vec2 uvB = clamp(uv - wave * 0.85, vec2(0.0), vec2(1.0));
    float blend = smoothstep(0.15, 0.85, progress + wave.x * 2.0);
    return mix(getFromColor(uvA), getToColor(uvB), clamp(blend, 0.0, 1.0));
}
