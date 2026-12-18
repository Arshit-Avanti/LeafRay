"""Local copy, typography, placement and timing rules for Pro Studio."""

from __future__ import annotations

from functools import lru_cache
import gzip
from math import ceil, floor
from pathlib import Path
import re


PLACED_TYPES = {
    "kinetic_title", "glass_card", "emphasis_card", "infographic_panel", "chapter_badge",
    "lower_third", "vector_math_diagram", "anatomy_reveal", "teardown_cutaway",
    "lip_sync_overlay", "custom_svg_diagram", "fascia_network",
}
EDITORIAL_OVERLAY_TYPES = frozenset({
    "kinetic_title", "glass_card", "monumental_behind", "caption_track", "chapter_badge",
    "lower_third", "emphasis_card", "end_card", "infographic_panel", "threejs_shader",
    "threejs_3d_object", "webgl_fluid", "quarks_vfx", "spark_splat", "anatomy_reveal",
    "teardown_cutaway", "vector_math_diagram", "lottie_animation", "lip_sync_overlay",
    "art_style_overlay", "custom_svg_diagram", "custom_html_overlay",
})
SPORTS_OVERLAY_TYPES = EDITORIAL_OVERLAY_TYPES | {"ground_telemetry", "subject_callout", "fascia_network"}
TEMPLATE_OVERLAY_ALLOWLIST = {
    template: EDITORIAL_OVERLAY_TYPES
    for template in ("commercial-ads", "restaurant-food", "cinematic", "documentary", "podcast")
}
TEMPLATE_OVERLAY_ALLOWLIST["high-energy-motion"] = SPORTS_OVERLAY_TYPES


def template_allows_overlay(template_id, kind, production_type=""):
    allowed = TEMPLATE_OVERLAY_ALLOWLIST.get(template_id)
    if allowed is None:
        allowed = EDITORIAL_OVERLAY_TYPES if production_type == "commercial" else SPORTS_OVERLAY_TYPES
    return kind in allowed

ARCHETYPES = {
    "kinetic_title": "masked_baseline_slide", "end_card": "tracking_settle",
    "emphasis_card": "transient_punch", "glass_card": "odometer_counter",
    "infographic_panel": "odometer_counter", "caption_track": "active_word_spring_highlight",
    "monumental_behind": "occluded_monumental_type", "chapter_badge": "tracking_settle",
}
COPY_FIELDS = {
    "headline": 6, "brand": 5, "tagline": 8, "monogram": 1, "eyebrow": 4, "kicker": 4,
    "subtitle": 10, "subtext": 10, "detail": 10, "desc": 10, "title": 6, "label": 6,
    "caption": 10, "footnote": 8, "metric": 3, "static_value": 3, "text": 6,
    "name": 5, "role": 5, "code": 1, "value_text": 3, "lines": 6, "emphasis_words": 1,
}
LATIN_WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+(?:['’][A-Za-zÀ-ÖØ-öø-ÿ]+)*")
CORRECTIONS = {"roised": "roasted", "rissing": "rising"}
DOMAIN_WORDS = set("leafray crema microfoam pourover speciality diaeresis telemetry kinematic sil ofl rpm bpm lufs kg ft lb lbs fps px ui sfx gsap qwen vfx ss ml oz ms".split())


@lru_cache(maxsize=1)
def _dictionary():
    path = Path(__file__).with_name("vendor") / "cmudict-words.txt.gz"
    with gzip.open(path, "rt", encoding="utf-8") as file:
        return frozenset(file.read().splitlines())


def copy_glossary(brief):
    """Accept explicit names/terminology in the operator's brief."""
    allowed = set(word.lower().replace("’", "'") for word in LATIN_WORD.findall(brief))
    return sorted(DOMAIN_WORDS | (allowed - CORRECTIONS.keys()))


def _valid_word(word, allowed):
    word = word.lower().replace("’", "'")
    return word not in CORRECTIONS and (
        word in allowed or word in _dictionary() or word.removesuffix("'s") in _dictionary()
    )


def _copy_values(content):
    for key, value in content.items():
        if key in COPY_FIELDS:
            yield content, key, value
        elif key in ("bars", "nodes", "points") and isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    yield from _copy_values(item)


def _copy_issues(key, value, allowed):
    parts = value if isinstance(value, list) else [value]
    max_lines = 2 if key == "lines" else 6 if key == "emphasis_words" else 1
    issues = []
    if len(parts) > max_lines:
        issues.append(f"{key}: too many lines or keywords")
    for part in parts:
        if not isinstance(part, str):
            continue
        if len(part.split()) > COPY_FIELDS[key] or "\n" in part or len(part) > 76:
            issues.append(f"{key}: copy cap exceeded")
        if key in ("monogram", "code") and re.fullmatch(r"[A-Za-z0-9-]{1,5}", part):
            continue
        for match in LATIN_WORD.finditer(part):
            word = match.group()
            if match.start() > 0 and part[match.start()-1].isdigit() and word.lower() in {"k", "m", "x", "s", "th", "st", "nd", "rd"}:
                continue
            if not _valid_word(word, allowed):
                issues.append(f"{key}: unrecognized word {word!r}")
    return issues


def validate_copy(layers, glossary):
    allowed = set(glossary) | DOMAIN_WORDS
    return [
        {"layer": layer["id"], "detail": issue}
        for layer in layers
        for _, key, value in _copy_values(layer.get("content", {}))
        for issue in _copy_issues(key, value, allowed)
    ]


def enforce_copy(layers, glossary):
    """Repair known errors, truncate long copy and suppress unverified fields."""
    for layer in layers:
        for parent, key, value in list(_copy_values(layer.get("content", {}))):
            def repair(part):
                if not isinstance(part, str):
                    return part
                def correction(match):
                    word = match.group()
                    fixed = CORRECTIONS.get(word.lower(), word)
                    return fixed.upper() if word.isupper() else fixed.capitalize() if word.istitle() else fixed
                part = LATIN_WORD.sub(correction, part)
                words = part.split()[:COPY_FIELDS[key]]
                while len(" ".join(words)) > 76:
                    words.pop()
                clean = " ".join(words)
                return clean if not _copy_issues(key, clean, glossary) else ""

            if isinstance(value, list):
                parent[key] = [clean for part in value[:2 if key == "lines" else 6] if (clean := repair(part))]
            else:
                parent[key] = repair(value)


def design_tokens(palette, family, requested_display, easing, *, template_id=""):
    template_families = {
        "commercial-ads": "commercial", "restaurant-food": "craft", "cinematic": "luxury",
        "high-energy-motion": "action", "viral-shorts": "kinetic", "educational": "data",
        "podcast": "dialogue", "documentary": "editorial", "personal-branding": "editorial",
    }
    family = template_families.get(template_id, family.casefold())
    if any(tag in family for tag in ("sport", "fitness", "vfx_cinematic", "action")):
        display, body = "Barlow Condensed", "Inter"
    elif any(tag in family for tag in ("tech", "kinetic", "hud", "data")):
        display, body = "Syne", "JetBrains Mono"
    elif any(tag in family for tag in ("commercial", "luxury", "craft", "coffee", "fashion")):
        display, body = ("Instrument Serif" if requested_display == "Instrument Serif" else "Cormorant Garamond"), "Inter"
    else:
        display, body = "Instrument Serif", "Inter"
    return {
        "primary": palette["primary"], "accent": palette["accent"], "surface_dark": "#111318",
        "surface_light": "#f7f2ea", "radius_px": 16, "stroke_px": 1, "shadow": "0 14px 36px #0007",
        "grid_px": 8, "easing": easing, "display_font": display, "body_font": body,
        "mono_font": "JetBrains Mono", "script_fallback": "Noto Sans Devanagari",
        "numeric_variant": "tabular-nums",
    }


def kinetic_timing(word_count, available_frames, fps, *, line_count=1, extra_word_frames=0):
    hold = ceil((0.9 + 0.25 * word_count) * fps)
    stagger = ceil(0.2 * fps)
    line_delay = (max(1, line_count) - 1) * stagger + extra_word_frames
    # Choose frame pairs whose exit is 65–75% of the entrance.
    for entrance in range(ceil(0.42 * fps), 2, -1):
        exit_frames = round(entrance * 0.7)
        if 0.65 <= exit_frames / entrance <= 0.75 and hold + line_delay + entrance + exit_frames <= available_frames:
            return {"hold_frames": hold, "enter_frames": entrance, "exit_frames": exit_frames,
                    "stagger_frames": stagger, "line_delay_frames": line_delay}
    return None


def ensure_closing_card(layers, concept, duration_s, fps):
    """Repair legacy commercial timelines and hold a single opaque card to EOF."""
    end = round(duration_s * fps) / fps
    existing = next((layer for layer in reversed(layers) if layer["type"] == "end_card"), None)
    duration = 1.5
    if existing is not None:
        duration = float(existing["end_s"]) - float(existing["start_s"])
    frames = min(floor(1.6 * fps), max(ceil(1.2 * fps), round(duration * fps)))
    duration = min(end, frames / fps)
    if existing is None:
        existing = {"id": "required_brand_end_card", "type": "end_card", "content": {}}
    content = dict(existing.get("content") or {})
    brand = content.get("brand") or concept.get("brand_or_subject") or "LEAFRAY"
    content.update(brand=brand, monogram=content.get("monogram") or "".join(
        word[0] for word in str(brand).split()[:2]), tagline=content.get("tagline") or "")
    content.pop("timing", None)
    closing = {**existing, "content": content, "start_s": end - duration, "end_s": end,
               "z_layer": "foreground_overlay"}
    return [layer for layer in layers if layer["type"] != "end_card"] + [closing]


def schedule_kinetic_layers(layers, shots, fps):
    scheduled = []
    rejected = []
    focal_end = 0
    focal_start = -ceil(0.2 * fps)
    for layer in sorted(layers, key=lambda item: item["start_s"]):
        kind = layer["type"]
        if kind not in ARCHETYPES:
            scheduled.append(layer)
            continue
        content = layer["content"]
        content["archetype"] = ARCHETYPES[kind]
        if kind == "caption_track":
            scheduled.append(layer)
            continue
        if kind == "end_card":
            # A brand resolution holds through the final output frame.
            finish = floor(layer["end_s"] * fps + 1e-6)
            start = max(0, min(ceil(layer["start_s"] * fps - 1e-6), finish - ceil(1.2 * fps)))
            layer["start_s"], layer["end_s"] = start / fps, finish / fps
            content.pop("timing", None)
            scheduled.append(layer)
            focal_end = finish
            continue
        midpoint = (layer["start_s"] + layer["end_s"]) * 0.5
        owner = next((shot for shot in reversed(shots) if shot["timeline_start_s"] <= midpoint < shot["timeline_end_s"]), None)
        end_card_start = min((l["start_s"] for l in layers if l["type"] == "end_card"), default=float("inf"))
        hi = float(owner["timeline_end_s"]) if owner else layer["end_s"]
        if kind != "end_card":
            hi = min(hi - 0.15, end_card_start)
        start = max(ceil(layer["start_s"] * fps - 1e-6), focal_end, focal_start + ceil(0.2 * fps))
        end = floor(min(hi, layer["end_s"]) * fps + 1e-6)

        def count_words():
            return sum(len(text.split()) for _, key, value in _copy_values(content)
                       if key not in ("code", "monogram")
                       for text in (value if isinstance(value, list) else [value]) if isinstance(text, str))

        while True:
            word_count = count_words()
            lines = content.get("lines", [])
            line_options = {"line_count": len(lines),
                            "extra_word_frames": max((len(line.split()) - 1 for line in lines), default=0)}
            minimum = kinetic_timing(word_count, end - start, fps, **line_options)
            if not minimum:
                minimum = kinetic_timing(word_count, floor(hi * fps) - start, fps, **line_options)
            if not minimum and kind == "end_card" and owner and not content.get("tagline"):
                earliest = max(ceil((owner["timeline_start_s"] + 1.15) * fps), focal_end,
                               focal_start + ceil(0.2 * fps))
                minimum = kinetic_timing(word_count, end - earliest, fps, **line_options)
                if minimum:
                    required = sum(minimum[k] for k in ("hold_frames", "enter_frames", "exit_frames", "line_delay_frames"))
                    start = end - required
            if minimum:
                required = sum(minimum[key] for key in ("hold_frames", "enter_frames", "exit_frames", "line_delay_frames"))
                end = max(end, start + required)
                break
            optional = next((key for key in ("subtitle", "tagline", "subtext", "desc", "detail", "eyebrow", "kicker", "footnote") if content.get(key)), None)
            if optional is None:
                break
            content.pop(optional)
        if not minimum or not word_count:
            rejected.append({"layer": layer["id"], "reason": "copy_or_readable_hold"})
            continue
        layer["start_s"], layer["end_s"] = start / fps, end / fps
        content["timing"] = minimum
        focal_start, focal_end = start, end
        scheduled.append(layer)
    return scheduled, rejected


def overlay_regions(width, height, *, vertical_inset=0.0):
    portrait = height > width
    x1, y1, x2, y2 = (0.055, 0.10, 0.83, 0.79) if portrait else (0.055, 0.07, 0.945, 0.93)
    y1, y2 = max(y1, vertical_inset), min(y2, 1 - vertical_inset)
    if y2 - y1 < 0.18:
        return {}
    box_w = (x2 - x1) * (0.69 if portrait else 0.52)
    box_h = min((y2 - y1) / 2, 0.23 if portrait else 0.31)
    return {
        "top_left": [x1, y1, x1 + box_w, y1 + box_h],
        "top_right": [x2 - box_w, y1, x2, y1 + box_h],
        "bottom_left": [x1, y2 - box_h, x1 + box_w, y2],
        "bottom_right": [x2 - box_w, y2 - box_h, x2, y2],
        "middle_left": [x1, (y1+y2-box_h)/2, x1+box_w, (y1+y2+box_h)/2],
        "middle_right": [x2-box_w, (y1+y2-box_h)/2, x2, (y1+y2+box_h)/2],
    }


def box_overlaps(a, b):
    return min(a[2], b[2]) - max(a[0], b[0]) > 0.002 and min(a[3], b[3]) - max(a[1], b[1]) > 0.002


def choose_overlay_zone(preferred, boxes, width, height, *, vertical_inset=0.0):
    zones = overlay_regions(width, height, vertical_inset=vertical_inset)
    preferred = {"left": "top_left", "right": "top_right"}.get(preferred, preferred)
    clear = [zone for zone, rect in zones.items() if not any(box_overlaps(rect, box) for box in boxes)]
    if not clear:
        return None, None
    chosen = preferred if preferred in clear else clear[0]
    return chosen, zones[chosen]


def choose_compact_overlay_zone(preferred, boxes, width, height, *, vertical_inset=0.0):
    """Find a smaller OCR-safe box when full-size editorial zones are occupied."""
    regions = overlay_regions(width, height, vertical_inset=vertical_inset)
    ordered = sorted(regions, key=lambda name: name != preferred)
    for name in ordered:
        x1, y1, x2, y2 = regions[name]
        reduced_width = (x2 - x1) * 0.7
        reduced_height = (y2 - y1) * 0.55
        left = x2 - reduced_width if "right" in name else x1
        top = y2 - reduced_height if "bottom" in name else y1
        box = [left, top, left + reduced_width, top + reduced_height]
        if not any(box_overlaps(box, occupied) for occupied in boxes):
            return name, box
    # Search the whole title-safe area for a readable compact card, including
    # top-center space overlooked by the six left/right editorial zones.
    x_min, x_max = 0.055, 0.83 if height > width else 0.945
    y_min, y_max = max(0.07, vertical_inset), min(0.93, 1 - vertical_inset)
    bw, bh = 0.27 if height > width else 0.23, 0.10
    candidates = []
    if y_max - y_min >= bh:
        for row in range(7):
            for col in range(7):
                left = x_min + (x_max - x_min - bw) * col / 6
                top = y_min + (y_max - y_min - bh) * row / 6
                box = [left, top, left + bw, top + bh]
                if not any(box_overlaps(box, occupied) for occupied in boxes):
                    candidates.append(box)
    if candidates:
        target = regions.get(preferred, regions.get("top_left", [x_min, y_min, x_max, y_max]))
        best = min(candidates, key=lambda box: abs(box[0] - target[0]) + abs(box[1] - target[1]))
        return preferred or "top_left", best
    return None, None


# Rendered pixel checks operate on decoded BGRA, independent of browser telemetry.
def rendered_pixel_stats(plate, *, end_card=False, compact_card=True, expected_chars=0):
    import cv2

    if plate is None or plate.ndim != 3 or plate.shape[2] != 4:
        return {"passed": False, "opaque_pixel_ratio": 0.0}
    alpha = cv2.extractChannel(plate, 3)
    opaque = cv2.compare(alpha, 240 if end_card else 128, cv2.CMP_GE)
    ratio = cv2.countNonZero(opaque) / alpha.size
    bx, by, bw, bh = cv2.boundingRect(opaque)
    if not bw or not bh:
        return {"passed": False, "opaque_pixel_ratio": ratio, "bright_pixel_ratio": 0.0,
                "card_area_ratio": 0.0, "collapsed_glyphs": False}
    # Restrict expensive glyph analysis to the occupied region.
    crop = plate[by:by+bh, bx:bx+bw]
    mask = opaque[by:by+bh, bx:bx+bw]
    step = max(1, ceil(max(bw, bh) / 640))
    if step > 1:
        crop = crop[::step, ::step]
        mask = mask[::step, ::step]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGRA2GRAY)
    visible_gray = cv2.bitwise_and(gray, gray, mask=mask)
    card_area = bw * bh / alpha.size
    bright = cv2.countNonZero(cv2.compare(visible_gray, 180, cv2.CMP_GT)) / gray.size * card_area
    dead_space = compact_card and not end_card and card_area > 0.2 and bright < card_area * 0.1
    collapsed = False
    if expected_chars >= 3 and bw and bh:
        # Look at connected bright components at bounded working resolution.
        count, _, components, _ = cv2.connectedComponentsWithStats(
            cv2.compare(visible_gray, 150, cv2.CMP_GT), connectivity=8)
        glyph_components = sum(1 for component in components[1:count]
                               if component[cv2.CC_STAT_AREA] >= 3)
        collapsed = glyph_components < 2
    passed = ratio >= (0.95 if end_card else 0.001) and bright >= 0.00015 and not dead_space and not collapsed
    return {"passed": passed, "opaque_pixel_ratio": ratio, "bright_pixel_ratio": bright,
            "card_area_ratio": card_area, "collapsed_glyphs": collapsed}


def editorial_fallback_plate(layer, design, width, height, concept):
    from PIL import Image, ImageDraw, ImageFont
    import numpy as np
    import cv2

    palette = design.get("palette", {})
    content = layer.get("content", {})
    end_card = layer["type"] == "end_card"
    lines = ([content.get("brand") or concept.get("brand_or_subject"), content.get("tagline")]
             if end_card else [content.get("label"), content.get("headline"), *(content.get("lines") or []),
                               content.get("name"), content.get("title"), content.get("metric"),
                               content.get("desc"), content.get("subtitle"), content.get("text")])
    lines = [str(line).strip() for line in lines if line and str(line).strip()]
    if not lines:
        lines = [concept.get("brand_or_subject") or "LEAFRAY"]
    image = Image.new("RGBA", (width, height), "#111318" if end_card else (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    font_path = Path(r"C:\Windows\Fonts\segoeuib.ttf")
    max_width = int(width * (0.84 if end_card else 0.44))
    if not end_card and content.get("editorial_box"):
        box = content["editorial_box"]
        max_width = min(max_width, max(60, int((box[2] - box[0]) * width) - 48))
    size = max(24, int(height * (0.085 if end_card else 0.045)))
    while True:
        font = ImageFont.truetype(str(font_path), size)
        text_width = max(draw.textlength(line, font=font) for line in lines)
        if (text_width <= max_width and size * 1.35 * len(lines) <= height * 0.24) or size <= 16:
            break
        size -= 2
    pad = max(12, size // 2)
    line_height = int(size * 1.35)
    card_width = int(text_width) + pad * 2
    card_height = line_height * len(lines) + pad * 2
    if end_card:
        x, y = (width - card_width) // 2, (height - card_height) // 2
    else:
        box = content.get("editorial_box", [0.06, 0.08, 0.5, 0.4])
        x = min(width - card_width - pad, max(pad, int(box[0] * width)))
        y = min(height - card_height - pad, max(pad, int(box[1] * height)))
        draw.rounded_rectangle((x, y, x + card_width, y + card_height), radius=pad,
                               fill="#111318", outline=palette.get("accent", "#e0a964"), width=2)
    for i, line in enumerate(lines):
        tx = x + (card_width - draw.textlength(line, font=font)) / 2 if end_card else x + pad
        draw.text((tx, y + pad + i * line_height), line, font=font, fill="#ffffff")
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGBA2BGRA)


def verify_editorial_plate(plate, layer, design, width, height, concept):
    """Validate an editorial BGRA plate and regenerate visible copy if needed."""
    end_card = layer["type"] == "end_card"
    stats = rendered_pixel_stats(plate, end_card=end_card,
                                 compact_card=layer["type"] in {"chapter_badge", "glass_card", "emphasis_card", "lower_third"})
    if stats["passed"]:
        return stats, None
    fallback = editorial_fallback_plate(layer, design, width, height, concept)
    checked = rendered_pixel_stats(fallback, end_card=end_card)
    if not checked["passed"]:
        raise RuntimeError(f"Editorial fallback failed pixel gate: {layer.get('id', layer['type'])}")
    return {**stats, "fallback": checked}, fallback


if __name__ == "__main__":
    import json
    import sys

    composition = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    problems = validate_copy(composition.get("motion_graphics", {}).get("layers", []),
                             composition.get("copy_glossary", []))
    if problems:
        sys.exit("Pro Studio copy gate: " + "; ".join(f"{row['layer']} {row['detail']}" for row in problems))
