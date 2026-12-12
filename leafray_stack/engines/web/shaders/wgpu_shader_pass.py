"""Real WGSL / WebGPU offscreen compute shader pass using wgpu 0.33 (Vulkan/DX12)."""

from __future__ import annotations

import struct
from typing import Any

import numpy as np
import wgpu

WGSL_FILMIC_POST = """
struct Params {
    width: u32,
    height: u32,
    grain_amp: f32,
    aberration_px: f32,
    halation_strength: f32,
    vignette_strength: f32,
    time_s: f32,
    _pad: f32,
};

@group(0) @binding(0) var<uniform> params: Params;
@group(0) @binding(1) var<storage, read> src_buf: array<u32>;
@group(0) @binding(2) var<storage, read_write> dst_buf: array<u32>;

fn unpack_rgba(v: u32) -> vec4<f32> {
    return vec4<f32>(
        f32(v & 255u) / 255.0,
        f32((v >> 8u) & 255u) / 255.0,
        f32((v >> 16u) & 255u) / 255.0,
        f32((v >> 24u) & 255u) / 255.0
    );
}

fn pack_rgba(c: vec4<f32>) -> u32 {
    let cl = clamp(c, vec4<f32>(0.0), vec4<f32>(1.0));
    return (u32(cl.r * 255.0 + 0.5)) |
           (u32(cl.g * 255.0 + 0.5) << 8u) |
           (u32(cl.b * 255.0 + 0.5) << 16u) |
           (u32(cl.a * 255.0 + 0.5) << 24u);
}

fn sample_clamped(ix: i32, iy: i32) -> vec4<f32> {
    let x = u32(clamp(ix, 0, i32(params.width) - 1));
    let y = u32(clamp(iy, 0, i32(params.height) - 1));
    return unpack_rgba(src_buf[y * params.width + x]);
}

fn hash12(p: vec2<f32>) -> f32 {
    var p3 = fract(vec3<f32>(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

@compute @workgroup_size(16, 16)
fn main(@builtin(global_invocation_id) gid: vec3<u32>) {
    if (gid.x >= params.width || gid.y >= params.height) {
        return;
    }
    let ix = i32(gid.x);
    let iy = i32(gid.y);
    let uv = vec2<f32>(f32(gid.x) / f32(params.width), f32(gid.y) / f32(params.height));
    let off = uv - vec2<f32>(0.5, 0.5);
    let r2 = dot(off, off);

    // Chromatic aberration radially outward
    let shift = i32(round(params.aberration_px * length(off) * 2.0));
    let base = sample_clamped(ix, iy);
    let r_col = sample_clamped(ix + shift, iy).r;
    let b_col = sample_clamped(ix - shift, iy).b;
    var col = vec3<f32>(r_col, base.g, b_col);

    // Warm 5-tap highlight halation bleed
    var glow = vec3<f32>(0.0);
    for (var dy: i32 = -2; dy <= 2; dy++) {
        for (var dx: i32 = -2; dx <= 2; dx++) {
            let s = sample_clamped(ix + dx * 3, iy + dy * 3).rgb;
            let lum = dot(s, vec3<f32>(0.2126, 0.7152, 0.0722));
            let mask = smoothstep(0.72, 0.98, lum);
            glow += s * mask * vec3<f32>(1.1, 0.55, 0.2);
        }
    }
    glow /= 25.0;
    col = 1.0 - (1.0 - col) * (1.0 - clamp(glow * params.halation_strength, vec3<f32>(0.0), vec3<f32>(0.85)));

    // Organic fine film grain + lens vignette
    let n = (hash12(vec2<f32>(f32(gid.x), f32(gid.y)) + params.time_s * 60.0) - 0.5) * params.grain_amp;
    let vig = 1.0 - smoothstep(0.22, 0.75, r2) * params.vignette_strength;
    col = clamp((col + vec3<f32>(n)) * vig, vec3<f32>(0.0), vec3<f32>(1.0));

    dst_buf[gid.y * params.width + gid.x] = pack_rgba(vec4<f32>(col, base.a));
}
"""


def run_custom_wgsl_compute(
    rgba_uint8: np.ndarray,
    wgsl_code: str,
    *,
    p0: float = 0.25,
    p1: float = 0.25,
    p2: float = 0.25,
    p3: float = 0.25,
    time_s: float = 0.5,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Compile and execute an arbitrary validated WGSL compute shader on Vulkan/WebGPU."""
    return _dispatch_wgsl_kernel(
        rgba_uint8,
        wgsl_code=wgsl_code,
        param_bytes=struct.pack("<IIfffff4x", rgba_uint8.shape[1], rgba_uint8.shape[0], p0, p1, p2, p3, time_s),
    )


def _dispatch_wgsl_kernel(
    rgba_uint8: np.ndarray,
    *,
    wgsl_code: str,
    param_bytes: bytes,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Execute WGSL compute shader on GPU/software adapter over RGBA uint8 image."""
    h, w, c = rgba_uint8.shape
    if c != 4:
        raise ValueError("Expected HxWx4 RGBA uint8 image")
    adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
    device = adapter.request_device_sync()

    flat_u32 = np.ascontiguousarray(rgba_uint8).view(np.uint32).reshape(-1)
    n_bytes = flat_u32.nbytes

    buf_params = device.create_buffer_with_data(data=param_bytes, usage=wgpu.BufferUsage.UNIFORM)
    buf_src = device.create_buffer_with_data(data=flat_u32, usage=wgpu.BufferUsage.STORAGE)
    buf_dst = device.create_buffer(size=n_bytes, usage=wgpu.BufferUsage.STORAGE | wgpu.BufferUsage.COPY_SRC)
    buf_read = device.create_buffer(size=n_bytes, usage=wgpu.BufferUsage.MAP_READ | wgpu.BufferUsage.COPY_DST)

    shader = device.create_shader_module(code=wgsl_code)
    bgl = device.create_bind_group_layout(entries=[
        {"binding": 0, "visibility": wgpu.ShaderStage.COMPUTE, "buffer": {"type": wgpu.BufferBindingType.uniform}},
        {"binding": 1, "visibility": wgpu.ShaderStage.COMPUTE, "buffer": {"type": wgpu.BufferBindingType.read_only_storage}},
        {"binding": 2, "visibility": wgpu.ShaderStage.COMPUTE, "buffer": {"type": wgpu.BufferBindingType.storage}},
    ])
    bg = device.create_bind_group(layout=bgl, entries=[
        {"binding": 0, "resource": {"buffer": buf_params, "offset": 0, "size": len(param_bytes)}},
        {"binding": 1, "resource": {"buffer": buf_src, "offset": 0, "size": n_bytes}},
        {"binding": 2, "resource": {"buffer": buf_dst, "offset": 0, "size": n_bytes}},
    ])
    pipeline = device.create_compute_pipeline(
        layout=device.create_pipeline_layout(bind_group_layouts=[bgl]),
        compute={"module": shader, "entry_point": "main"},
    )
    enc = device.create_command_encoder()
    pass_c = enc.begin_compute_pass()
    pass_c.set_pipeline(pipeline)
    pass_c.set_bind_group(0, bg)
    pass_c.dispatch_workgroups((w + 15) // 16, (h + 15) // 16, 1)
    pass_c.end()
    enc.copy_buffer_to_buffer(buf_dst, 0, buf_read, 0, n_bytes)
    device.queue.submit([enc.finish()])

    buf_read.map_sync(wgpu.MapMode.READ)
    out = np.frombuffer(buf_read.read_mapped(), dtype=np.uint8).reshape(h, w, 4).copy()
    buf_read.unmap()
    info = dict(adapter.info)
    return out, {"adapter": info.get("device", "unknown"), "backend": info.get("backend_type", "wgpu")}


def run_wgsl_filmic_pass(
    rgba_uint8: np.ndarray,
    *,
    grain_amp: float = 0.035,
    aberration_px: float = 2.0,
    halation_strength: float = 0.28,
    vignette_strength: float = 0.22,
    time_s: float = 0.5,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Execute WGSL compute filmic optical pass on Vulkan/WebGPU adapter."""
    h, w, _ = rgba_uint8.shape
    param_bytes = struct.pack("<IIfffff4x", w, h, grain_amp, aberration_px, halation_strength, vignette_strength, time_s)
    return _dispatch_wgsl_kernel(rgba_uint8, wgsl_code=WGSL_FILMIC_POST, param_bytes=param_bytes)
