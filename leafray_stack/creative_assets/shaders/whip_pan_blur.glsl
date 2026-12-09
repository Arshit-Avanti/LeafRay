// SPDX-License-Identifier: MIT
// LeafRay Original Procedural Shader: Whip-Pan Directional Motion Blur Transition
// Compatible with gl-transitions / WebGL / headless Chromium CanvasPipeline.

uniform float angle;      // radians, default 0.0 (horizontal whip); range [-3.14159, 3.14159]
uniform float strength;   // blur intensity; range [0.05, 0.85], default 0.35

vec4 transition(vec2 uv) {
    vec2 dir = vec2(cos(angle), sin(angle));
    float peak = sin(progress * 3.14159265);
    float shift = (progress - 0.5) * 1.15;
    vec4 acc = vec4(0.0);
    const int SAMPLES = 12;
    for (int i = 0; i < SAMPLES; i++) {
        float t = (float(i) / float(SAMPLES - 1)) - 0.5;
        vec2 sampleUv = uv + dir * (t * strength * peak + shift * 0.25);
        vec2 clamped = clamp(sampleUv, vec2(0.001), vec2(0.999));
        vec4 c = mix(getFromColor(clamped), getToColor(clamped), smoothstep(0.32, 0.68, progress));
        acc += c;
    }
    return acc / float(SAMPLES);
}
