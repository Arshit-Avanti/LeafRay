"""Area C: Reusable parameterized FFmpeg VFX, camera motion, stabilization & compositing filters."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def vfx_halation_film_glow(intensity: float = 0.26, blur_sigma: float = 14.0) -> str:
    """35mm warm highlight halation via downscaled highlight bleed and soft screen blend."""
    op = max(0.05, min(0.65, intensity))
    sig = max(2.0, min(16.0, blur_sigma * 0.5))
    return (
        f"format=gbrp,split=2[h_base][h_hi];"
        f"[h_hi]scale=w='max(64,trunc(iw/4)*2)':h='max(64,trunc(ih/4)*2)',format=rgb24,"
        f"lutrgb=r='if(gt(val,185),val,0)':g='if(gt(val,205),val*0.65,0)':b='if(gt(val,225),val*0.25,0)',"
        f"gblur=sigma={sig:.1f}[h_glow_sm];"
        f"[h_glow_sm][h_base]scale2ref=flags=bilinear[h_glow][h_base_s];"
        f"[h_base_s]format=gbrp[h_b24];"
        f"[h_glow]format=gbrp[h_g24];"
        f"[h_b24][h_g24]blend=all_mode=screen:all_opacity={op:.3f}"
    )


def vfx_film_grain_organic(strength: int = 10) -> str:
    """Fine filmic grain texture (uniform+temporal noise clamped cleanly)."""
    s = max(2, min(28, int(strength)))
    return f"noise=alls={s}:allf=t+u"


def vfx_chromatic_aberration(px_shift: int = 3) -> str:
    """Subtle optical lateral chromatic fringing via channel horizontal shift."""
    p = max(1, min(12, int(px_shift)))
    return f"rgbashift=rh={p}:bh=-{p}:edge=smear"


def vfx_lens_distortion(k1: float = -0.14, k2: float = 0.04) -> str:
    """Optical barrel/pincushion geometry distortion or wide-angle correction."""
    c1 = max(-0.5, min(0.5, k1))
    c2 = max(-0.3, min(0.3, k2))
    return f"lenscorrection=cx=0.5:cy=0.5:k1={c1:.3f}:k2={c2:.3f}"


def vfx_optical_motion_blur(frames: int = 3) -> str:
    """Frame-accumulation temporal optical motion blur."""
    n = max(2, min(7, int(frames)))
    weights = " ".join(["1"] * n)
    return f"tmix=frames={n}:weights='{weights}'"


def vfx_light_leak_warm_flare(opacity: float = 0.24) -> str:
    """Subtle sweeping warm off-axis organic light leak flare rendered at fast flare resolution."""
    op = max(0.05, min(0.55, opacity))
    return (
        f"format=gbrp,split=2[ll_base][ll_ref];"
        f"[ll_ref]scale=240:135,format=rgb24,"
        f"geq=r='clip(255*(1-X/W)*0.95*abs(sin(T*0.9+0.3)),0,255)':"
        f"g='clip(165*(1-X/W)*abs(sin(T*0.9+0.3)),0,255)':"
        f"b='clip(55*(1-Y/H)*abs(sin(T*0.9+0.3)),0,255)'[ll_flare_sm];"
        f"[ll_flare_sm][ll_base]scale2ref=flags=bilinear[ll_flare][ll_base_s];"
        f"[ll_base_s]format=gbrp[ll_b24];"
        f"[ll_flare]format=gbrp[ll_g24];"
        f"[ll_b24][ll_g24]blend=all_mode=screen:all_opacity={op:.3f}"
    )


def vfx_ken_burns_push(width: int, height: int, *, duration_s: float = 4.0, fps: int = 30, zoom_end: float = 1.12) -> str:
    """Smooth eased camera push-in crop+scale expression (zero zoompan jitter)."""
    total_f = max(2, int(round(duration_s * fps)))
    ze = max(1.02, min(1.35, zoom_end))
    # Smoothstep t: u=n/N, e = u*u*(3-2*u)
    z_expr = f"(1+({ze-1.0:.4f})*(n/{total_f})*(n/{total_f})*(3-2*(n/{total_f})))"
    return (
        f"crop=w='max(16,2*round(iw/{z_expr}/2))':h='max(16,2*round(ih/{z_expr}/2))':"
        f"x='(iw-ow)/2':y='(ih-oh)/2',scale={width}:{height}:flags=lanczos,setsar=1"
    )


def vfx_handheld_micro_drift(width: int, height: int, *, amplitude_px: int = 8) -> str:
    """Natural organic handheld camera breathing inside 4% overscan border."""
    amp = max(2, min(20, int(amplitude_px)))
    cw = width - 2 * amp - 4
    ch = height - 2 * amp - 4
    cw -= cw % 2
    ch -= ch % 2
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
        f"crop=w={cw}:h={ch}:x='{amp}+round({amp}*sin(2.1*t))':y='{amp}+round({amp*0.7:.1f}*cos(1.6*t))',"
        f"scale={width}:{height}:flags=lanczos,setsar=1"
    )


def vfx_split_screen_two_up(width: int, height: int, *, vertical_stack: bool = False, gap_px: int = 8) -> str:
    """Compose two inputs [0:v][1:v] cleanly into split screen with crisp center divider."""
    if vertical_stack:
        slot_h = (height - gap_px) // 2
        slot_h -= slot_h % 2
        return (
            f"color=c=#0d1117:s={width}x{height}:r=30[bg];"
            f"[0:v]scale={width}:{slot_h}:force_original_aspect_ratio=increase,crop={width}:{slot_h}[vtop];"
            f"[1:v]scale={width}:{slot_h}:force_original_aspect_ratio=increase,crop={width}:{slot_h}[vbot];"
            f"[bg][vtop]overlay=0:0[v1];[v1][vbot]overlay=0:{slot_h + gap_px}[vsplit]"
        )
    slot_w = (width - gap_px) // 2
    slot_w -= slot_w % 2
    return (
        f"color=c=#0d1117:s={width}x{height}:r=30[bg];"
        f"[0:v]scale={slot_w}:{height}:force_original_aspect_ratio=increase,crop={slot_w}:{height}[vl];"
        f"[1:v]scale={slot_w}:{height}:force_original_aspect_ratio=increase,crop={slot_w}:{height}[vr];"
        f"[bg][vl]overlay=0:0[v1];[v1][vr]overlay={slot_w + gap_px}:0[vsplit]"
    )


def vfx_pip_rounded_overlay(canvas_w: int, canvas_h: int, *, pip_w: int = 340, pip_h: int = 440, corner_r: int = 28, margin: int = 44) -> str:
    """Composite secondary [1:v] camera PiP cleanly with anti-aliased rounded corners atop [0:v]."""
    pw = pip_w - (pip_w % 2)
    ph = pip_h - (pip_h % 2)
    r = max(8, min(min(pw, ph) // 2, corner_r))
    alpha_expr = (
        f"if(gt(abs(X-W/2),W/2-{r})*gt(abs(Y-H/2),H/2-{r}),"
        f"if(lte(hypot(abs(X-W/2)-(W/2-{r}),abs(Y-H/2)-(H/2-{r})),{r}),255,0),255)"
    )
    x_pos = canvas_w - pw - margin
    y_pos = canvas_h - ph - margin
    return (
        f"[0:v]scale={canvas_w}:{canvas_h}:force_original_aspect_ratio=increase,crop={canvas_w}:{canvas_h}[vmain];"
        f"[1:v]scale={pw}:{ph}:force_original_aspect_ratio=increase,crop={pw}:{ph},format=yuva420p,"
        f"geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':a='{alpha_expr}'[vpip];"
        f"[vmain][vpip]overlay=x={x_pos}:y={y_pos}:shortest=1[vout]"
    )


def vfx_vidstab_two_pass_args(trf_file: Path, *, shakiness: int = 6, smoothing: int = 12) -> tuple[str, str]:
    """Return pass-1 vidstabdetect and pass-2 vidstabtransform filters."""
    safe_trf = str(trf_file).replace("\\", "/").replace(":", "\\:")
    pass1 = f"vidstabdetect=shakiness={shakiness}:accuracy=15:result='{safe_trf}'"
    pass2 = f"vidstabtransform=input='{safe_trf}':smoothing={smoothing}:optzoom=1:interpol=bicubic,unsharp=5:5:0.5:3:3:0.3"
    return pass1, pass2


def vfx_letterbox_cinemascope(width: int, height: int, *, target_ratio: float = 2.39) -> str:
    """Apply clean architectural letterbox matte for widescreen cinema aspect feel."""
    active_h = int(round(width / target_ratio)) // 2 * 2
    bar_h = max(0, (height - active_h) // 2)
    if bar_h <= 2:
        return "null"
    return f"drawbox=x=0:y=0:w={width}:h={bar_h}:color=black:t=fill,drawbox=x=0:y={height - bar_h}:w={width}:h={bar_h}:color=black:t=fill"


VFX_REGISTRY: dict[str, dict[str, Any]] = {
    "vfx.halation": {"capability_id": "cap.veac.halation_glow_35mm", "fn": "vfx_halation_film_glow"},
    "vfx.film_grain": {"capability_id": "cap.veac.film_grain_fine_35mm", "fn": "vfx_film_grain_organic"},
    "vfx.chromatic_aberration": {"capability_id": "cap.veac.chromatic_aberration_edge", "fn": "vfx_chromatic_aberration"},
    "vfx.lens_distortion": {"capability_id": "cap.veac.lens_distortion_barrel", "fn": "vfx_lens_distortion"},
    "vfx.motion_blur": {"capability_id": "cap.veac.optical_motion_blur_shutterspeed", "fn": "vfx_optical_motion_blur"},
    "vfx.light_leak": {"capability_id": "cap.veac.light_leak_warm_overlay", "fn": "vfx_light_leak_warm_flare"},
    "vfx.ken_burns": {"capability_id": "cap.tmas.ken_burns_smooth_keyframe_pan", "fn": "vfx_ken_burns_push"},
    "vfx.handheld_drift": {"capability_id": "cap.veac.handheld_micro_drift_motion", "fn": "vfx_handheld_micro_drift"},
    "vfx.split_screen": {"capability_id": "cap.pcae.split_screen_two_up", "fn": "vfx_split_screen_two_up"},
    "vfx.pip_rounded": {"capability_id": "cap.pcae.picture_in_picture_corner", "fn": "vfx_pip_rounded_overlay"},
    "vfx.vidstab": {"capability_id": "cap.tmas.vidstab_two_pass_smooth", "fn": "vfx_vidstab_two_pass_args"},
    "vfx.cinemascope": {"capability_id": "cap.veac.cinemascope_239_letterbox", "fn": "vfx_letterbox_cinemascope"},
}
