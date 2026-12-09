// SPDX-License-Identifier: MIT
// LeafRay Original Procedural Shader: Directional Soft Luma Wipe
// Soft feathered transition driven by luminance of incoming or outgoing frame.

uniform float softness;   // feather width [0.02, 0.5], default 0.18
uniform float invert;     // 0.0 dark-first, 1.0 highlights-first

vec4 transition(vec2 uv) {
    vec4 fromColor = getFromColor(uv);
    vec4 toColor = getToColor(uv);
    float luma = dot(fromColor.rgb, vec3(0.2126, 0.7152, 0.0722));
    if (invert > 0.5) {
        luma = 1.0 - luma;
    }
    float threshold = progress * (1.0 + softness) - softness * 0.5;
    float alpha = smoothstep(threshold - softness, threshold + softness, luma);
    return mix(toColor, fromColor, clamp(alpha, 0.0, 1.0));
}
