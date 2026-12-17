"""Lower typed V2 composition operations to bounded, AppContainer-safe FFmpeg filter graphs."""

from __future__ import annotations

import json
from math import ceil, exp, hypot
from pathlib import Path
import subprocess

from .compiler import CompiledRenderPlan, RenderInput, _vp9_clip_with_possible_alpha
from .composition import (
    Animation,
    CompositionSpec,
    EffectSpec,
    Graphic,
    SAMPLE_RATE,
    SoundClip,
    Transform,
    VisualClip,
)
from .errors import WorkerError, WorkerFailure

MAX_INPUTS = 28
MAX_GRAPH_CHARS = 32_000
MEMORY_BUDGET = 2560 * 1024 ** 2
MAX_ACTIVE_LAYERS = 8


def number(value: float) -> str:
    return format(value, ".12g")


def _fit_cubic_bezier_poly(bezier: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    """Fit constrained degree-4 polynomial p(u) = c1*u + c2*u^2 + c3*u^3 + c4*u^4 with p(0)=0, p(1)=1."""
    x0, y0, x1, y1 = bezier
    # Sample exact Bezier B_x(t), B_y(t) and invert t(u) via bisection in pure Python.
    us: list[float] = []
    ys: list[float] = []
    for k in range(1, 20):
        u = k / 20.0
        lo, hi = 0.0, 1.0
        for _ in range(22):
            mid = 0.5 * (lo + hi)
            omt = 1.0 - mid
            bx = 3.0 * omt * omt * mid * x0 + 3.0 * omt * mid * mid * x1 + mid * mid * mid
            if bx < u:
                lo = mid
            else:
                hi = mid
        t = 0.5 * (lo + hi)
        omt = 1.0 - t
        by = 3.0 * omt * omt * t * y0 + 3.0 * omt * t * t * y1 + t * t * t
        us.append(u)
        ys.append(by)

    # Set c4 = 1 - (c1 + c2 + c3) so p(1) = 1 automatically. Basis: phi_j(u) = u^j - u^4 for j=1..3.
    ata = [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]
    aty = [0.0, 0.0, 0.0]
    for u, y in zip(us, ys):
        u4 = u ** 4
        b = [u - u4, u * u - u4, u * u * u - u4]
        rhs = y - u4
        for i in range(3):
            aty[i] += b[i] * rhs
            for j in range(3):
                ata[i][j] += b[i] * b[j]
    for i in range(3):
        ata[i][i] += 1e-6

    # Gaussian elimination for 3x3 system
    aug = [ata[i][:] + [aty[i]] for i in range(3)]
    for col in range(3):
        piv = max(range(col, 3), key=lambda r: abs(aug[r][col]))
        aug[col], aug[piv] = aug[piv], aug[col]
        denom = aug[col][col] or 1.0
        for j in range(col, 4):
            aug[col][j] /= denom
        for r in range(3):
            if r != col:
                factor = aug[r][col]
                for j in range(col, 4):
                    aug[r][j] -= factor * aug[col][j]
    c1, c2, c3 = aug[0][3], aug[1][3], aug[2][3]
    c4 = 1.0 - (c1 + c2 + c3)
    return (c1, c2, c3, c4)


def _ease_expr(interpolation: str, u: str, bezier: tuple[float, float, float, float] | None = None) -> str:
    if interpolation == "linear":
        return u
    if interpolation == "ease_in":
        return f"pow({u},2)"
    if interpolation == "ease_out":
        return f"(1-pow(1-{u},2))"
    if interpolation == "ease_in_out":
        return f"({u}*{u}*(3-2*{u}))"
    if interpolation == "spring_overshoot":
        return f"(1-(1-{u})*exp(-5*{u})*cos(2.6*PI*{u}))"
    if interpolation == "cubic_bezier":
        c1, c2, c3, c4 = _fit_cubic_bezier_poly(bezier or (0.22, 1.0, 0.36, 1.0))
        return (
            f"(({number(round(c1, 5))})*{u}+({number(round(c2, 5))})*pow({u},2)"
            f"+({number(round(c3, 5))})*pow({u},3)+({number(round(c4, 5))})*pow({u},4))"
        )
    return u


def curve(keys, prop: str, default: float, clock: str) -> str:
    """Evaluate outgoing easing on each segment with endpoint holds."""
    if not keys:
        return number(default)
    expression = number(getattr(keys[-1], prop))
    for left, right in reversed(list(zip(keys, keys[1:]))):
        start = getattr(left, prop)
        span = right.frame - left.frame
        if left.interpolation == "hold" or start == getattr(right, prop):
            segment = number(start)
        else:
            u = f"(({clock}-{left.frame})/{span})"
            eased = _ease_expr(left.interpolation, u, getattr(left, "bezier", None))
            segment = f"({number(start)}+({number(getattr(right, prop)-start)})*{eased})"
        expression = f"if(lt({clock},{right.frame}),{segment},{expression})"
    if len(keys) > 1:
        expression = f"if(lt({clock},{keys[0].frame}),{number(getattr(keys[0],prop))},{expression})"
    return expression


def _even(value: float) -> int:
    return max(2, 2 * round(value / 2))


def _hex_to_yuv_bytes(hex_rgb: str) -> tuple[int, int, int]:
    r = int(hex_rgb[0:2], 16)
    g = int(hex_rgb[2:4], 16)
    b = int(hex_rgb[4:6], 16)
    y = max(16, min(235, round(16 + (65.481 * r + 128.553 * g + 24.966 * b) / 255.0)))
    u = max(16, min(240, round(128 + (-37.797 * r - 74.203 * g + 112.0 * b) / 255.0)))
    v = max(16, min(240, round(128 + (112.0 * r - 93.786 * g - 18.214 * b) / 255.0)))
    return y, u, v


def _graphic_geq(g: Graphic) -> str | None:
    if g.shape == "rectangle":
        return None
    if g.shape == "ellipse":
        return (
            "geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':"
            "a='255*clip((1-sqrt(pow((2*X+1)/W-1,2)+pow((2*Y+1)/H-1,2)))*min(W,H)/2,0,1)'"
        )
    if g.shape == "vignette":
        return (
            "geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':"
            "a='255*clip(pow(sqrt(pow((2*X+1)/W-1,2)+pow((2*Y+1)/H-1,2))/1.25,2.2),0,1)'"
        )
    if g.shape == "letterbox":
        return (
            "geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':"
            "a='255*if(lt(Y,H*0.11)+gt(Y,H*0.89),1,0)'"
        )
    if g.shape == "rounded_rect":
        rad = max(0.02, min(0.49, g.corner_radius or 0.16))
        return (
            "geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':"
            f"a='255*clip(1-(hypot(max(0,abs(X-W/2)-(W/2-{number(rad)}*min(W,H))),"
            f"max(0,abs(Y-H/2)-(H/2-{number(rad)}*min(W,H))))-{number(rad)}*min(W,H)),0,1)'"
        )
    if g.shape == "ring":
        inner = max(0.25, min(0.96, 1.0 - (g.thickness or 0.14)))
        return (
            "geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':"
            f"a='255*clip((1-abs(sqrt(pow((2*X+1)/W-1,2)+pow((2*Y+1)/H-1,2))-{number((1.0 + inner) * 0.5)})"
            f"/{number(max(0.03, (1.0 - inner) * 0.5))})*min(W,H)/6,0,1)'"
        )
    if g.shape == "gradient_scrim":
        y2, u2, v2 = _hex_to_yuv_bytes(g.fill2 or g.fill)
        op2 = number(g.opacity2)
        return (
            f"geq=lum='lum(X,Y)+(({y2})-lum(X,Y))*Y/max(1,H-1)':"
            f"cb='cb(X,Y)+(({u2})-cb(X,Y))*Y/max(1,H-1)':"
            f"cr='cr(X,Y)+(({v2})-cr(X,Y))*Y/max(1,H-1)':"
            f"a='255*clip(1+(({op2})-1)*Y/max(1,H-1),0,1)'"
        )
    if g.shape == "split_divider":
        return (
            "geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':"
            "a='255*clip(1-abs(2*X-W)/max(2,W),0,1)'"
        )
    if g.shape == "border_frame":
        th = number(max(0.01, min(0.25, g.thickness or 0.04)))
        return (
            "geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':"
            f"a='255*if(lt(X,min(W,H)*{th})+gt(X,W-min(W,H)*{th})+lt(Y,min(W,H)*{th})+gt(Y,H-min(W,H)*{th}),1,0)'"
        )
    return None


def _flatten_layer_clips(spec: CompositionSpec) -> list[tuple[int, VisualClip]]:
    """Expand sub_composition_id references into parent canvas coordinates recursively."""
    resolved: list[tuple[int, VisualClip]] = []

    def _emit_clip(
        track_idx: int,
        clip: VisualClip,
        *,
        origin_frame: int,
        max_frames: int | None,
        parent_tf: Transform | None,
    ) -> None:
        if clip.sub_composition_id is None:
            out_start = origin_frame + clip.start_frame
            out_frames = clip.frame_count
            if max_frames is not None:
                rem = (origin_frame + max_frames) - out_start
                if rem <= 0:
                    return
                out_frames = min(out_frames, rem)
            tf = clip.transform
            if parent_tf is not None:
                tf = tf.model_copy(
                    update={
                        "x": max(-2.0, min(3.0, parent_tf.x + (tf.x - 0.5) * parent_tf.box_width * parent_tf.scale)),
                        "y": max(-2.0, min(3.0, parent_tf.y + (tf.y - 0.5) * parent_tf.box_height * parent_tf.scale)),
                        "box_width": max(0.05, min(1.0, tf.box_width * parent_tf.box_width * min(1.0, parent_tf.scale))),
                        "box_height": max(0.05, min(1.0, tf.box_height * parent_tf.box_height * min(1.0, parent_tf.scale))),
                        "opacity": max(0.0, min(1.0, tf.opacity * parent_tf.opacity)),
                        "rotation": max(-3600.0, min(3600.0, tf.rotation + parent_tf.rotation)),
                    }
                )
            resolved.append(
                (
                    track_idx,
                    clip.model_copy(
                        update={
                            "start_frame": out_start,
                            "frame_count": out_frames,
                            "transform": tf,
                        }
                    ),
                )
            )
            return

        sub = spec.sub_compositions[clip.sub_composition_id]
        sub_tf = clip.transform
        if parent_tf is not None:
            sub_tf = sub_tf.model_copy(
                update={
                    "x": max(-2.0, min(3.0, parent_tf.x + (sub_tf.x - 0.5) * parent_tf.box_width * parent_tf.scale)),
                    "y": max(-2.0, min(3.0, parent_tf.y + (sub_tf.y - 0.5) * parent_tf.box_height * parent_tf.scale)),
                    "box_width": max(0.05, min(1.0, sub_tf.box_width * parent_tf.box_width)),
                    "box_height": max(0.05, min(1.0, sub_tf.box_height * parent_tf.box_height)),
                    "opacity": max(0.0, min(1.0, sub_tf.opacity * parent_tf.opacity)),
                    "rotation": max(-3600.0, min(3600.0, sub_tf.rotation + parent_tf.rotation)),
                }
            )
        sub_max = clip.frame_count if max_frames is None else min(clip.frame_count, max_frames - clip.start_frame)
        if sub_max <= 0:
            return
        for child in sub.clips:
            _emit_clip(
                track_idx,
                child,
                origin_frame=origin_frame + clip.start_frame,
                max_frames=sub_max,
                parent_tf=sub_tf,
            )

    for track_idx, layer in enumerate(spec.video_tracks):
        if not layer.visible:
            continue
        for clip in layer.clips:
            _emit_clip(track_idx, clip, origin_frame=0, max_frames=None, parent_tf=None)
    return resolved


def _apply_clip_effects(
    chain: list[str],
    clip: VisualClip,
    *,
    is_alpha_source: bool,
    lut_input_label: str | None,
    filters: list[str],
    source_prefix: str,
    index: int,
) -> tuple[str, list[str]]:
    """Append bounded EffectSpec operations cleanly and update chain/source prefix."""
    split_idx = 0
    for eff in clip.effects:
        enable = ""
        if eff.start_frame > 0 or eff.end_frame is not None:
            ef = eff.end_frame if eff.end_frame is not None else clip.frame_count
            enable = f":enable='gte(n,{eff.start_frame})*lt(n,{ef})'"
        k = eff.kind
        amt = eff.intensity
        if k == "blur":
            chain.append(f"gblur=sigma={number(max(0.3, min(16.0, amt * 6.0)))}")
        elif k == "sharpen":
            chain.append(f"unsharp=5:5:{number(max(0.05, min(1.5, amt)))}:5:5:0.0{enable}")
        elif k == "color_balance":
            rs = number(max(-0.35, min(0.35, float(eff.params.get("rs", 0.0)))))
            gs = number(max(-0.35, min(0.35, float(eff.params.get("gs", 0.0)))))
            bs = number(max(-0.35, min(0.35, float(eff.params.get("bs", 0.0)))))
            chain.append(f"colorbalance=rs={rs}:gs={gs}:bs={bs}{enable}")
        elif k == "grain":
            strength = max(1, min(18, round(amt * 10)))
            chain.append(f"noise=alls={strength}:allf=t{enable}")
        elif k == "vignette":
            ang = number(max(0.15, min(0.85, amt * 0.55)))
            chain.append(f"vignette=angle={ang}")
        elif k == "chromatic_aberration":
            shift = max(1, min(8, round(amt * 3.0)))
            chain.extend(["format=rgba", f"rgbashift=rh={shift}:bh=-{shift}", "format=yuva444p"])
        elif k == "lens_distortion":
            k1 = number(max(-0.35, min(0.35, float(eff.params.get("k1", amt * 0.08)))))
            k2 = number(max(-0.2, min(0.2, float(eff.params.get("k2", 0.0)))))
            chain.append(f"lenscorrection=cx=0.5:cy=0.5:k1={k1}:k2={k2}")
        elif k == "freeze_hold":
            hold_f = max(1, min(90, round(amt * 15)))
            chain.append(f"tpad=stop_mode=clone:stop={hold_f}")
        elif k == "lut3d" and lut_input_label is not None:
            # lut3d only runs when verified Hald CLUT fd stream is attached safely by media_store
            chain.extend(["format=rgb48le"])
            pre_lbl = f"elut_pre_{index}_{split_idx}"
            post_lbl = f"elut_post_{index}_{split_idx}"
            split_idx += 1
            filters.append(f"{source_prefix}{','.join(chain)}[{pre_lbl}]")
            filters.append(f"[{pre_lbl}]{lut_input_label}haldclut=clut=first:interp=tetrahedral,format=yuva444p[{post_lbl}]")
            source_prefix = f"[{post_lbl}]"
            chain = []
        elif k == "halation" and not is_alpha_source:
            pre_lbl = f"ehal_pre_{index}_{split_idx}"
            hi_lbl = f"ehal_hi_{index}_{split_idx}"
            lo_lbl = f"ehal_lo_{index}_{split_idx}"
            post_lbl = f"ehal_post_{index}_{split_idx}"
            split_idx += 1
            op = number(max(0.08, min(0.55, amt * 0.38)))
            eff_chain = ",".join(chain) if chain else "null"
            filters.append(f"{source_prefix}{eff_chain}[{pre_lbl}]")
            filters.extend([
                f"[{pre_lbl}]format=gbrap,split[{lo_lbl}][{hi_lbl}]",
                f"[{hi_lbl}]eq=brightness=-0.42:contrast=1.55,gblur=sigma=8,format=gbrap[hb_{index}_{split_idx}]",
                f"[{lo_lbl}][hb_{index}_{split_idx}]blend=all_mode=screen:all_opacity={op}:shortest=1,format=yuva444p[{post_lbl}]",
            ])
            source_prefix = f"[{post_lbl}]"
            chain = []
    return source_prefix, chain


def _transition_entrance_chain(clip: VisualClip, width: int, height: int) -> list[str]:
    """Build smooth clip-level entrance curve when not handled via track-level xfade."""
    ti = clip.transition_in
    if ti is None or ti.kind == "none" or ti.duration_frames <= 0:
        return []
    d = min(ti.duration_frames, max(2, clip.frame_count // 2))
    if ti.kind in ("fade", "fadeblack", "fadewhite", "dissolve"):
        return [f"geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':a='alpha(X,Y)*clip(N/{d},0,1)'"]
    if ti.kind in ("wipeleft", "smoothleft", "slideleft", "whip_pan_left"):
        return [f"geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':a='alpha(X,Y)*clip(if(gte(N,{d}),1,(W*clip(N/{d},0,1)-X)/6),0,1)'"]
    if ti.kind in ("wiperight", "smoothright", "slideright", "whip_pan_right"):
        return [f"geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':a='alpha(X,Y)*clip(if(gte(N,{d}),1,(X-W*(1-clip(N/{d},0,1)))/6),0,1)'"]
    if ti.kind == "circlecrop":
        return [
            "geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':"
            f"a='alpha(X,Y)*clip(if(gte(N,{d}),1,(clip(N/{d},0,1)*1.45-sqrt(pow((2*X+1)/W-1,2)+pow((2*Y+1)/H-1,2)))*min(W,H)/12),0,1)'"
        ]
    return []


def _visual_filters(
    clip: VisualClip,
    record: dict | None,
    rate: str,
    timebase: str,
    width: int,
    height: int,
    source: str,
    index: int,
    *,
    lut_input_label: str | None = None,
    skip_entrance_transition: bool = False,
):
    t, a = clip.transform, clip.animation
    chain: list[str] = []
    filters: list[str] = []
    w, h = _even(width * t.box_width), _even(height * t.box_height)
    speed = float(clip.speed)
    for eff in clip.effects:
        if eff.kind == "speed_ramp" and "speed" in eff.params:
            try:
                speed = max(0.25, min(4.0, float(eff.params["speed"])))
            except Exception:
                pass

    if clip.graphic is not None:
        source = f"color=c=0x{clip.graphic.fill}:s={w}x{h}:r={rate},"
        source_frame = 0
    elif record["asset_kind"] == "image":
        chain.extend(["loop=loop=-1:size=1:start=0", f"settb={timebase}", "setpts=N"])
        source_frame = 0
    else:
        chain.append("setpts=PTS-STARTPTS")
        if abs(speed - 1.0) > 1e-4:
            if clip.source_frame > 0:
                chain.extend([f"fps=fps={rate}:round=near", f"trim=start_frame={clip.source_frame}", "setpts=PTS-STARTPTS"])
            chain.extend([f"setpts=(PTS-STARTPTS)/{number(speed)}", f"fps=fps={rate}:round=near"])
            source_frame = 0
        else:
            chain.append(f"fps=fps={rate}:round=near")
            source_frame = clip.source_frame

    chain.extend([
        f"trim=start_frame={source_frame}:end_frame={source_frame + clip.frame_count}",
        f"settb={timebase}",
        "setpts=N",
        "format=yuva444p",
    ])
    if t.crop is not None:
        c = t.crop
        chain.append(
            f"crop=w=max(1\\,floor(iw*{number(c.width)})):h=max(1\\,floor(ih*{number(c.height)}))"
            f":x=floor(iw*{number(c.x)}):y=floor(ih*{number(c.y)}):exact=1"
        )
    if clip.graphic is not None:
        g_expr = _graphic_geq(clip.graphic)
        if g_expr:
            chain.append(g_expr)
    elif t.fit == "fit":
        chain.extend([
            f"scale=w={w}:h={h}:force_original_aspect_ratio=decrease:reset_sar=1",
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black@0",
        ])
    elif t.fit == "fill":
        chain.extend([
            f"scale=w={w}:h={h}:force_original_aspect_ratio=increase:reset_sar=1",
            f"crop={w}:{h}",
        ])
    else:
        chain.extend([f"scale={w}:{h}", "setsar=1"])

    if clip.graphic is None:
        if a.exposure:
            exp_expr = curve(a.exposure, "value", t.brightness, f"(n+({clip.animation_offset}))")
            chain.append(
                f"eq=brightness='{exp_expr}':contrast={number(t.contrast)}:saturation={number(t.saturation)}:eval=frame"
            )
        elif t.brightness != 0.0 or t.contrast != 1.0 or t.saturation != 1.0:
            chain.append(
                f"eq=brightness={number(t.brightness)}:contrast={number(t.contrast)}:saturation={number(t.saturation)}"
            )
        if t.sharpen > 0.0:
            chain.append(f"unsharp=5:5:{number(t.sharpen)}:5:5:0.0")

    if clip.effects:
        is_alpha_src = bool(clip.graphic is not None or (record is not None and _vp9_clip_with_possible_alpha(record)))
        source, chain = _apply_clip_effects(
            chain,
            clip,
            is_alpha_source=is_alpha_src,
            lut_input_label=lut_input_label,
            filters=filters,
            source_prefix=source,
            index=index,
        )

    if a.blur:
        avg_blur = max((k.value for k in a.blur), default=0.0)
        if avg_blur > 0.1:
            chain.append(f"gblur=sigma={number(min(12.0, avg_blur))}")

    scale = curve(a.scale, "value", t.scale, f"(n+({clip.animation_offset}))")
    if scale != "1":
        chain.append(f"scale=w='max(2,2*round({w}*{scale}/2))':h='max(2,2*round({h}*{scale}/2))':eval=frame")
    rotation = curve(a.rotation, "value", t.rotation, f"(n+({clip.animation_offset}))")
    max_scale = max((key.value for key in a.scale), default=t.scale)
    stage_w, stage_h = _even(w * max_scale), _even(h * max_scale)
    if len(a.scale) > 1:
        filters.extend([
            f"{source}{','.join(chain)}[scaled{index}]",
            f"color=c=black@0:s={stage_w}x{stage_h}:r={rate},format=yuva444p,"
            f"trim=end_frame={clip.frame_count}[plate{index}]",
        ])
        source = f"[plate{index}][scaled{index}]"
        chain = [
            "overlay=x=(main_w-overlay_w)/2:y=(main_h-overlay_h)/2:format=yuv444:"
            "alpha=straight:shortest=1:eof_action=endall",
            "format=yuva444p",
        ]
    rotating = rotation != "0"
    if rotating:
        stage_w = stage_h = 2 * ceil(hypot(stage_w, stage_h) / 2) + 2
        chain.append(f"rotate=a='({rotation})*PI/180':ow={stage_w}:oh={stage_h}:c=black@0")

    if not skip_entrance_transition:
        chain.extend(_transition_entrance_chain(clip, stage_w, stage_h))

    opacity = curve(a.opacity, "value", t.opacity, f"(N+({clip.animation_offset}))")
    if len(a.opacity) > 1:
        chain.append(f"geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':a='clip(alpha(X,Y)*({opacity}),0,255)'")
    elif opacity != "1":
        chain.append(f"lut=a='clip(val*({opacity}),0,255)'")

    clock = f"(n-1-{clip.start_frame}+({clip.animation_offset}))"
    x, y = curve(a.position, "x", t.x, clock), curve(a.position, "y", t.y, clock)
    sx, sy = number(t.anchor_x - 0.5), number(t.anchor_y - 0.5)
    if sx != "0" or sy != "0":
        ss = curve(a.scale, "value", t.scale, clock)
        dx = f"(2*round({w}*({ss})/2)*({sx}))"
        dy = f"(2*round({h}*({ss})/2)*({sy}))"
        if rotating:
            angle = f"({curve(a.rotation, 'value', t.rotation, clock)})*PI/180"
            dx, dy = f"({dx}*cos({angle})-{dy}*sin({angle}))", f"({dx}*sin({angle})+{dy}*cos({angle}))"
    else:
        dx = dy = "0"

    chain.extend([f"settb={timebase}", f"setpts=N+{clip.start_frame}"])
    overlay = (
        f"overlay=x='round(({x})*{width}-overlay_w/2-({dx}))':"
        f"y='round(({y})*{height}-overlay_h/2-({dy}))':"
        f"enable='gte(n,{clip.start_frame})*lt(n,{clip.start_frame + clip.frame_count})':"
        "format=yuv444:alpha=straight:eof_action=pass:repeatlast=0"
    )
    filters.append(f"{source}{','.join(chain)}[clip{index}]")
    return filters, overlay, stage_w * stage_h


def _xfade_kind(kind: str) -> str:
    return {
        "whip_pan_left": "slideleft",
        "whip_pan_right": "slideright",
    }.get(kind, kind)


def _is_full_base_clip(clip: VisualClip) -> bool:
    t = clip.transform
    return (
        clip.graphic is None
        and clip.blend_mode == "normal"
        and abs(t.box_width - 1.0) < 1e-4
        and abs(t.box_height - 1.0) < 1e-4
        and abs(t.x - 0.5) < 1e-4
        and abs(t.y - 0.5) < 1e-4
        and abs(t.rotation) < 1e-4
        and not clip.animation.position
        and not clip.animation.rotation
    )


def compile_composition(
    spec: CompositionSpec,
    records: dict,
    *,
    mode: str,
    encoder: str,
    master_gain_db: float = 0.0,
    lut_path: Path | None = None,
) -> CompiledRenderPlan:
    out = spec.output
    frames = spec.frame_count
    if frames <= 0:
        raise WorkerError(WorkerFailure.INVALID_INPUT)
    width, height = out.width, out.height
    if mode == "preview":
        scale = min(1, 960 / max(width, height), 540 / min(width, height))
        width, height = _even(width * scale), _even(height * scale)
    fr = out.frame_rate
    rate = f"{fr.numerator}/{fr.denominator}"
    timebase = f"{fr.denominator}/{fr.numerator}"
    duration = number(float(frames / fr.value))
    inputs: dict[str, RenderInput] = {}
    vp9_visual_inputs: set[str] = set()

    def input_label(asset_id, stream):
        if asset_id not in inputs:
            if asset_id not in records:
                raise WorkerError(WorkerFailure.NOT_FOUND)
            row = records[asset_id]
            inputs[asset_id] = RenderInput(
                3 + len(inputs), asset_id, Path(row["import_path"]), row["container_format"], False,
            )
        return f"[{inputs[asset_id].fd_index - 3}:{stream}:0]"

    lut_label: str | None = None
    if lut_path is not None:
        lut_ri = RenderInput(3 + len(inputs), "__lut_hald__", lut_path, "ppm_pipe", False)
        inputs["__lut_hald__"] = lut_ri
        lut_label = f"[{lut_ri.fd_index - 3}:v:0]"

    # Align silent base track to whole 1024-sample AAC packets so fragmented MP4
    # encoder priming (+1024 samples) stays strictly within inspect_timeline_output's end_tol.
    base_samples = spec.sample_count if spec.sample_count < 2048 else (spec.sample_count // 1024) * 1024
    filters = [
        f"color=c=0x{out.background}:s={width}x{height}:r={rate},"
        f"format=yuv444p,trim=end_frame={frames},settb={timebase},setpts=N[v0]",
        f"anullsrc=r={SAMPLE_RATE}:cl=stereo,atrim=end_sample={base_samples}[a0]",
    ]

    flat_clips = _flatten_layer_clips(spec)
    # Identify track-0 adjacent clips eligible for xfade join
    track0_indices = [i for i, (t_idx, _) in enumerate(flat_clips) if t_idx == 0]
    xfade_pairs: dict[int, int] = {}
    for pos in range(1, len(track0_indices)):
        i_prev = track0_indices[pos - 1]
        i_curr = track0_indices[pos]
        c_prev = flat_clips[i_prev][1]
        c_curr = flat_clips[i_curr][1]
        if c_curr.transition_in and c_curr.transition_in.kind != "none" and c_curr.transition_in.duration_frames >= 2:
            overlap = (c_prev.start_frame + c_prev.frame_count) - c_curr.start_frame
            if (
                2 <= overlap <= c_curr.transition_in.duration_frames
                and _is_full_base_clip(c_prev)
                and _is_full_base_clip(c_curr)
                and overlap <= min(c_prev.frame_count, c_curr.frame_count) - 2
            ):
                xfade_pairs[i_curr] = i_prev

    clip_counter = 0
    v_stage = 0
    active: list[tuple[int, int, int]] = []
    # Track cumulative xfade chain label on base track when merging overlapping transitions
    xfade_pending_base: dict[int, tuple[str, int, int]] = {}  # clip_list_idx -> (label, chain_start_frame, chain_end_frame)

    for flat_idx, (track_idx, clip) in enumerate(flat_clips):
        source = ""
        record = None
        if clip.asset_id is not None:
            source = input_label(clip.asset_id, "v")
            record = records[clip.asset_id]
            if _vp9_clip_with_possible_alpha(record):
                vp9_visual_inputs.add(clip.asset_id)

        use_track_xfade = flat_idx in xfade_pairs or any(v == flat_idx for v in xfade_pairs.values())
        clip_filters, overlay, pixels = _visual_filters(
            clip,
            record,
            rate,
            timebase,
            width,
            height,
            source,
            clip_counter,
            lut_input_label=lut_label,
            skip_entrance_transition=(flat_idx in xfade_pairs),
        )
        filters.extend(clip_filters)

        if use_track_xfade and flat_idx in xfade_pairs and xfade_pairs[flat_idx] in xfade_pending_base:
            prev_idx = xfade_pairs[flat_idx]
            prev_lbl, seq_start, prev_end = xfade_pending_base.pop(prev_idx)
            overlap = prev_end - clip.start_frame
            dur_s = number(float(overlap / fr.value))
            offset_s = number(float((clip.start_frame - seq_start) / fr.value))
            xf_kind = _xfade_kind(clip.transition_in.kind)
            c_norm = f"xfn{clip_counter}"
            p_norm = f"xfp{clip_counter}"
            xf_out = f"xfo{clip_counter}"
            filters.extend([
                f"[{prev_lbl}]setpts=(N-{seq_start})*1,format=yuv444p,setpts=PTS-STARTPTS[{p_norm}]",
                f"[clip{clip_counter}]setpts=PTS-STARTPTS,format=yuv444p[{c_norm}]",
                f"[{p_norm}][{c_norm}]xfade=transition={xf_kind}:duration={dur_s}:offset={offset_s},format=yuva444p,"
                f"settb={timebase},setpts=N+{seq_start}[{xf_out}]",
            ])
            new_end = clip.start_frame + clip.frame_count
            if any(v == flat_idx for v in xfade_pairs.values()):
                xfade_pending_base[flat_idx] = (xf_out, seq_start, new_end)
            else:
                filters.append(
                    f"[v{v_stage}][{xf_out}]overlay=x=0:y=0:enable='gte(n,{seq_start})*lt(n,{new_end})':"
                    f"format=yuv444:alpha=straight:eof_action=pass:repeatlast=0[v{v_stage + 1}]"
                )
                v_stage += 1
        elif use_track_xfade and any(v == flat_idx for v in xfade_pairs.values()):
            xfade_pending_base[flat_idx] = (f"clip{clip_counter}", clip.start_frame, clip.start_frame + clip.frame_count)
        elif clip.blend_mode != "normal":
            c_canvas = f"bmc{clip_counter}"
            c_base = f"bmb{clip_counter}"
            c_top = f"bmt{clip_counter}"
            c_alpha = f"bma{clip_counter}"
            c_blend = f"bmf{clip_counter}"
            c_res = f"bmr{clip_counter}"
            pos_part = overlay.split("overlay=")[1].split(":enable=")[0]
            en_part = f"gte(n,{clip.start_frame})*lt(n,{clip.start_frame + clip.frame_count})"
            filters.extend([
                f"color=c=black@0:s={width}x{height}:r={rate},format=yuva444p,"
                f"trim=end_frame={frames},settb={timebase},setpts=N[bmbg{clip_counter}]",
                f"[bmbg{clip_counter}][clip{clip_counter}]overlay={pos_part}:enable='{en_part}':"
                f"format=yuv444:alpha=straight:eof_action=pass:repeatlast=0[{c_canvas}]",
                f"[{c_canvas}]split[bmc_rgb_{clip_counter}][bmc_alp_{clip_counter}]",
                f"[bmc_rgb_{clip_counter}]format=yuv444p[bmc_rgb_y_{clip_counter}]",
                f"[bmc_alp_{clip_counter}]alphaextract[{c_alpha}]",
                f"[v{v_stage}]split[{c_base}][{c_top}]",
                f"[{c_top}][bmc_rgb_y_{clip_counter}]blend=all_mode={clip.blend_mode}:all_opacity={number(clip.transform.opacity)}:shortest=1,format=yuva444p[{c_blend}]",
                f"[{c_blend}][{c_alpha}]alphamerge[{c_res}]",
                f"[{c_base}][{c_res}]overlay=x=0:y=0:enable='{en_part}':"
                f"format=yuv444:alpha=straight:eof_action=pass:repeatlast=0[v{v_stage + 1}]",
            ])
            v_stage += 1
        else:
            filters.append(f"[v{v_stage}][clip{clip_counter}]{overlay}[v{v_stage + 1}]")
            v_stage += 1

        clip_counter += 1
        active.extend([(clip.start_frame, 1, pixels), (clip.start_frame + clip.frame_count, -1, -pixels)])

    # Master canvas LUT if set on Canvas and not consumed per-clip
    v_tail = f"[v{v_stage}]"
    if lut_label is not None and not any(e.kind == "lut3d" for _, c in flat_clips for e in c.effects):
        filters.extend([
            f"{v_tail}scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb48le[v_lpre]",
            f"[v_lpre]{lut_label}haldclut=clut=first:interp=tetrahedral[v_lpost]",
            "[v_lpost]scale=out_color_matrix=bt709:in_range=pc:out_range=tv,format=yuv420p[vout]",
        ])
    else:
        filters.append(f"{v_tail}format=yuv420p[vout]")

    # Audio multibus graph with highpass, tempo, fades, and sidechain ducking
    dialogue_labels: list[str] = []
    ducked_bed_labels: list[str] = []
    direct_bed_labels: list[str] = []
    audio_index = 0
    audio_delay_bytes = 0
    for track in spec.audio_tracks:
        if track.muted:
            continue
        for clip in track.clips:
            if clip.muted or clip.volume == 0:
                continue
            source = input_label(clip.asset_id, "a")
            audio_delay_bytes += clip.start_sample * 8
            audio_index += 1
            lbl = f"[a{audio_index}]"
            achain = [
                f"{source}aresample={SAMPLE_RATE}",
                "aformat=sample_fmts=fltp:channel_layouts=stereo",
            ]
            if clip.highpass_hz > 0:
                achain.append(f"highpass=f={clip.highpass_hz}")
            if abs(clip.tempo - 1.0) > 1e-4:
                src_span = max(1, round(clip.sample_count * clip.tempo))
                achain.extend([
                    f"atrim=start_sample={clip.source_sample}:end_sample={clip.source_sample + src_span}",
                    "asetpts=N/SR/TB",
                    f"atempo={number(clip.tempo)}",
                    f"atrim=end_sample={clip.sample_count}",
                    "asetpts=N/SR/TB",
                ])
            else:
                achain.extend([
                    f"atrim=start_sample={clip.source_sample}:end_sample={clip.source_sample + clip.sample_count}",
                    "asetpts=N/SR/TB",
                ])
            clip_dur_s = clip.sample_count / float(SAMPLE_RATE)
            if clip.fade_in_ms > 0:
                achain.append(f"afade=t=in:st=0:d={number(min(clip_dur_s * 0.45, clip.fade_in_ms / 1000.0))}")
            if clip.fade_out_ms > 0:
                d_out = min(clip_dur_s * 0.45, clip.fade_out_ms / 1000.0)
                st_out = max(0.0, clip_dur_s - d_out)
                achain.append(f"afade=t=out:st={number(st_out)}:d={number(d_out)}")
            achain.extend([
                f"volume={number(clip.volume)}",
                f"adelay={clip.start_sample}S:all=1",
            ])
            filters.append(f"{','.join(achain)}{lbl}")
            if clip.bus_role == "dialogue":
                dialogue_labels.append(lbl)
            elif clip.duck_under_dialogue_db < 0.0 and clip.bus_role in ("music", "ambience"):
                ducked_bed_labels.append(lbl)
            else:
                direct_bed_labels.append(lbl)

    total_gain_db = master_gain_db + float(out.master_gain_db)
    gain_stage = f",volume={number(total_gain_db)}dB" if abs(total_gain_db) > 1e-3 else ""
    if audio_index:
        if dialogue_labels and ducked_bed_labels:
            if len(dialogue_labels) == 1:
                filters.append(f"{dialogue_labels[0]}asplit[adial_mix][adial_sc]")
            else:
                filters.append(
                    f"{''.join(dialogue_labels)}amix=inputs={len(dialogue_labels)}:duration=longest:normalize=0,asplit[adial_mix][adial_sc]"
                )
            if len(ducked_bed_labels) == 1:
                bed_in = ducked_bed_labels[0]
            else:
                filters.append(
                    f"{''.join(ducked_bed_labels)}amix=inputs={len(ducked_bed_labels)}:duration=longest:normalize=0[abed_raw]"
                )
                bed_in = "[abed_raw]"
            filters.append(
                f"{bed_in}[adial_sc]sidechaincompress=threshold=0.035:ratio=4.0:attack=40:release=300:makeup=1[abed_duck]"
            )
            mix_inputs = ["[a0]", "[adial_mix]", "[abed_duck]", *direct_bed_labels]
        else:
            mix_inputs = ["[a0]", *dialogue_labels, *ducked_bed_labels, *direct_bed_labels]
        filters.append(
            f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:normalize=0"
            f"{gain_stage},alimiter=limit=0.95:level=0:latency=1[aout]"
        )
    else:
        filters.append("[a0]anull[aout]")

    graph = ";".join(filters)
    count = pixels = 0
    peak_pixels = 0
    for _, delta, area in sorted(active):
        count += delta
        pixels += area
        if count > MAX_ACTIVE_LAYERS:
            raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
        peak_pixels = max(peak_pixels, pixels)

    decode_bytes = 0
    video_inputs = 0
    audio_only_inputs = 0
    for asset_id, row in records.items():
        if asset_id not in inputs:
            continue
        streams = row.get("streams")
        if streams is None:
            streams = json.loads(row.get("streams_json") or "[]")
        max_px = max(
            (int(s.get("width", 0)) * int(s.get("height", 0)) for s in streams if s.get("codec_type") == "video"),
            default=0,
        )
        if max_px > 0:
            video_inputs += 1
            decode_bytes += 12 * max_px
        else:
            audio_only_inputs += 1
    estimate = (
        160 * 1024 ** 2
        + 20 * 1024 ** 2 * video_inputs
        + 4 * 1024 ** 2 * audio_only_inputs
        + decode_bytes
        + audio_delay_bytes
        + 40 * (peak_pixels + width * height)
    )
    if len(inputs) > MAX_INPUTS or len(graph) > MAX_GRAPH_CHARS or estimate > MEMORY_BUDGET:
        raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)

    args = ["-hide_banner", "-nostdin", "-loglevel", "error", "-xerror", "-progress", "pipe:2"]
    in_threads = "1" if len(inputs) > 10 else "2"
    for ri in inputs.values():
        args.extend(["-threads", in_threads, "-protocol_whitelist", "fd", "-f", ri.demuxer])
        if ri.demuxer == "mov":
            args.extend(["-enable_drefs", "0", "-use_absolute_path", "0"])
        if ri.asset_id in vp9_visual_inputs:
            args.extend(["-c:v", "libvpx-vp9"])
        args.extend(["-fd", str(ri.fd_index), "-i", "fd:"])
    output_color = (
        ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
        if lut_path is not None else []
    )
    if lut_path is not None and encoder == "libx264":
        output_color.extend(["-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709"])
    fc_threads = "2" if (mode == "preview" or len(inputs) > 10) else "4"
    args.extend([
        "-filter_complex_threads", fc_threads, "-filter_complex", graph, "-map", "[vout]", "-map", "[aout]",
        "-map_metadata", "-1", "-map_chapters", "-1", "-c:v", encoder, "-threads:v", "2",
        "-pix_fmt", "nv12" if encoder == "h264_qsv" else "yuv420p",
        *output_color,
        "-preset", "medium" if encoder == "h264_qsv" else "veryfast",
        "-b:v", "1500k" if mode == "preview" else "6M",
        "-g", str(round(2 * fr.value)), "-c:a", "aac", "-b:a", "128k" if mode == "preview" else "192k",
        "-t", duration, "-movflags", "+frag_keyframe+delay_moov+default_base_moof", "-f", "mp4", "pipe:1",
    ])
    if len(subprocess.list2cmdline(args).encode("utf-16-le")) // 2 > 29_000:
        raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
    return CompiledRenderPlan(
        mode, encoder, width, height, float(fr.value), spec.total_duration_ms(), list(inputs.values()), args, estimate,
    )
