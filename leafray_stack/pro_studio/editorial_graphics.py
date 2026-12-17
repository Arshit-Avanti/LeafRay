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


if __name__ == "__main__":
    import json
    import sys

    composition = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    problems = validate_copy(composition.get("motion_graphics", {}).get("layers", []),
                             composition.get("copy_glossary", []))
    if problems:
        sys.exit("Pro Studio copy gate: " + "; ".join(f"{row['layer']} {row['detail']}" for row in problems))
