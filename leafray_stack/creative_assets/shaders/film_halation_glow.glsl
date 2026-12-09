// SPDX-License-Identifier: MIT
// LeafRay Original Procedural Post-FX Shader: Highlight Halation & Optical Bloom
// Simulates gentle warm red-amber film halation above specular threshold.

uniform float threshold;    // range [0.55, 0.95], default 0.76
uniform float intensity;    // range [0.0, 0.65], default 0.22
uniform vec2 texelSize;     // (1.0 / width, 1.0 / height)

vec4 effect(sampler2D tex, vec2 uv) {
    vec4 base = texture2D(tex, uv);
    vec3 glow = vec3(0.0);
    float weightSum = 0.0;
    for (int x = -2; x <= 2; x++) {
        for (int y = -2; y <= 2; y++) {
            float w = exp(-0.35 * float(x * x + y * y));
            vec2 offset = vec2(float(x), float(y)) * texelSize * 3.0;
            vec3 s = texture2D(tex, clamp(uv + offset, vec2(0.0), vec2(1.0))).rgb;
            float hi = max(0.0, max(s.r, max(s.g, s.b)) - threshold);
            glow += s * hi * w;
            weightSum += w;
        }
    }
    vec3 halation = (glow / max(weightSum, 1e-4)) * vec3(1.18, 0.86, 0.72);
    return vec4(clamp(base.rgb + halation * intensity, 0.0, 1.0), base.a);
}
