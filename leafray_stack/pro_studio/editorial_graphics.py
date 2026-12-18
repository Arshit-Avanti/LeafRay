"""Local copy, typography, placement and timing rules for Pro Studio."""

from __future__ import annotations

from functools import lru_cache
import gzip
import json
from math import ceil, floor
import os
from pathlib import Path
import re


ASSETS_FONTS_DIR = Path(os.environ.get("LEAFRAY_FONTS_DIR") or r"D:\LeafRayData\assets\fonts")
DESIGN_TOKENS_PATH = Path(__file__).with_name("design_tokens.json")

FONT_TTF_FILES = {
    ("Cormorant Garamond", 400, "normal"): "CormorantGaramond-Regular.ttf",
    ("Cormorant Garamond", 500, "normal"): "CormorantGaramond-Medium.ttf",
    ("Cormorant Garamond", 400, "italic"): "CormorantGaramond-Italic.ttf",
    ("IBM Plex Mono", 300, "normal"): "IBMPlexMono-Light.ttf",
    ("IBM Plex Mono", 400, "normal"): "IBMPlexMono-Regular.ttf",
    ("Inter", 400, "normal"): "Inter-Regular.ttf",
    ("Inter", 500, "normal"): "Inter-Medium.ttf",
    ("Inter", 600, "normal"): "Inter-SemiBold.ttf",
    ("Space Mono", 400, "normal"): "SpaceMono-Regular.ttf",
    ("Marcellus", 400, "normal"): "Marcellus-Regular.ttf",
    ("Work Sans", 300, "normal"): "WorkSans-Light.ttf",
    ("Work Sans", 400, "normal"): "WorkSans-Regular.ttf",
    ("Archivo", 700, "normal"): "Archivo-Bold.ttf",
    ("Archivo", 800, "normal"): "Archivo-ExtraBold.ttf",
}


@lru_cache(maxsize=1)
def load_studio_archetypes() -> dict:
    if DESIGN_TOKENS_PATH.is_file():
        return json.loads(DESIGN_TOKENS_PATH.read_text(encoding="utf-8"))
    return {"schemaVersion": 1, "templateDefaultMapping": {}, "archetypes": {}}


def resolve_local_font_path(family: str, weight: int = 400, style: str = "normal") -> Path | None:
    if not ASSETS_FONTS_DIR.is_dir():
        return None
    exact = FONT_TTF_FILES.get((family, weight, style))
    if exact and (ASSETS_FONTS_DIR / exact).is_file():
        return ASSETS_FONTS_DIR / exact
    for (fam, _w, st), fname in FONT_TTF_FILES.items():
        if fam.casefold() == family.casefold() and st == style and (ASSETS_FONTS_DIR / fname).is_file():
            return ASSETS_FONTS_DIR / fname
    for fname in FONT_TTF_FILES.values():
        cand = ASSETS_FONTS_DIR / fname
        if cand.is_file():
            return cand
    return None


def srgb_luma(hex_color: str) -> float:
    raw = str(hex_color or "").strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6:
        return 0.5
    try:
        r, g, b = int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
    except ValueError:
        return 0.5
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0


def clamp_lifted_hex(hex_color: str, *, dark_fallback: str = "#141312", light_fallback: str = "#F4F0EA") -> str:
    luma = srgb_luma(hex_color)
    if luma < 0.04:
        return dark_fallback
    if luma > 0.96:
        return light_fallback
    return hex_color


def resolve_studio_archetype(
    template_id: str = "",
    family: str = "",
    visual_archetype: str = "auto",
    prompt: str = "",
) -> dict:
    data = load_studio_archetypes()
    archetypes = data.get("archetypes", {})
    req = str(visual_archetype or "auto").strip()
    if req == "swiss_minimalist_coffee":
        req = "swiss_minimalist_editorial"  # legacy saved project ID
    if req in archetypes:
        return archetypes[req]
    mapping = data.get("templateDefaultMapping", {})
    if template_id and template_id != "ai-auto-director" and template_id in mapping:
        mapped = mapping[template_id]
        if mapped in archetypes:
            return archetypes[mapped]
    hint = f"{family} {prompt}".casefold()
    if any(k in hint for k in ("cinema", "documentary", "a24", "film", "editorial")):
        cand = "quiet_editorial_a24"
    elif any(k in hint for k in ("sport", "fitness", "vfx_cinematic", "action", "reel", "short", "kinetic", "hype")):
        cand = "punchy_kinetic_reels"
    elif any(k in hint for k in ("cafe", "food", "restaurant", "craft", "bakery", "roast", "beverage")):
        cand = "swiss_minimalist_editorial"
    elif any(k in hint for k in ("luxury", "aesop", "boutique", "fashion", "perfume", "commercial", "skincare")):
        cand = "high_contrast_luxury_aesop"
    else:
        cand = mapping.get(template_id, "swiss_minimalist_editorial")
    return archetypes.get(cand) or next(iter(archetypes.values()))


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
DOMAIN_WORDS = set("leafray speciality diaeresis telemetry kinematic sil ofl rpm bpm lufs kg ft lb lbs fps px ui sfx gsap qwen vfx ss ml oz ms".split())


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


def sanitize_overlay_text(text: str) -> str | None:
    if not isinstance(text, str) or re.search(r'[{}\[\]]|"\s*[:,]|\b(?:null|undefined|nan)\b', text, re.I):
        return None
    clean = text.strip()
    return clean if sum(ch.isalnum() for ch in clean) >= 2 else None


def sanitize_overlay_layers(layers):
    primary_fields = {"kinetic_title": "lines", "chapter_badge": "label", "end_card": "brand",
                      "monumental_behind": "text", "subject_callout": "label"}
    text_types = {"lower_third", "emphasis_card"}
    kept = []
    for layer in layers:
        populated = False
        for parent, key, value in _copy_values(layer.get("content", {})):
            if isinstance(value, list):
                parent[key] = [clean for part in value if (clean := sanitize_overlay_text(part))]
            else:
                parent[key] = sanitize_overlay_text(value) or ""
            populated |= bool(parent[key])
        kind = layer.get("type")
        if kind in primary_fields and not layer.get("content", {}).get(primary_fields[kind]):
            continue
        if populated or kind not in text_types:
            kept.append(layer)
    heroes = [layer for layer in kept if layer.get("type") == "monumental_behind"]
    for layer in list(kept):
        if layer.get("type") not in {"kinetic_title", "chapter_badge", "subject_callout"}:
            continue
        content = layer.get("content", {})
        label = content.get("label") or " ".join(content.get("lines") or [])
        if label and any(label.casefold().strip() == str(hero.get("content", {}).get("text", "")).casefold().strip()
                         and float(layer["start_s"]) < float(hero["end_s"])
                         and float(hero["start_s"]) < float(layer["end_s"]) for hero in heroes):
            kept.remove(layer)
    return kept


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
                if sanitize_overlay_text(part) is None:
                    return ""
                def correction(match):
                    word = match.group()
                    fixed = CORRECTIONS.get(word.lower(), word)
                    return fixed.upper() if word.isupper() else fixed.capitalize() if word.istitle() else fixed
                part = LATIN_WORD.sub(correction, part)
                words = part.split()[:COPY_FIELDS[key]]
                while len(" ".join(words)) > 76:
                    words.pop()
                clean = " ".join(words)
                return clean if sanitize_overlay_text(clean) and not _copy_issues(key, clean, glossary) else ""

            if isinstance(value, list):
                parent[key] = [clean for part in value[:2 if key == "lines" else 6] if (clean := repair(part))]
            else:
                parent[key] = repair(value)


REGISTERED_FONTS = {"Inter", "Work Sans", "Archivo", "Marcellus", "Cormorant Garamond", "IBM Plex Mono", "Space Mono", "JetBrains Mono", "Instrument Serif", "Syne", "Barlow Condensed"}
MONO_FONTS = {"IBM Plex Mono", "Space Mono", "JetBrains Mono"}


def normalize_design_fonts(composition):
    design = composition.get("design_system", {})
    for slot in ("tokens", "typography"):
        fonts = design.get(slot, {})
        for key, valid, default in (("display_font", REGISTERED_FONTS, "Inter"),
                                    ("body_font", REGISTERED_FONTS, "Inter"),
                                    ("mono_font", MONO_FONTS, "Space Mono")):
            if key in fonts and fonts[key] not in valid:
                fonts[key] = default


def design_tokens(palette, family, requested_display, easing, *, template_id="", visual_archetype="auto", prompt=""):
    arch = resolve_studio_archetype(
        template_id=template_id, family=family, visual_archetype=visual_archetype, prompt=prompt,
    )
    arch_pal = dict(arch.get("palette") or {})
    surface_dark = clamp_lifted_hex(
        arch_pal.get("matteBlack", "#141312"), dark_fallback="#141312", light_fallback="#F4F0EA"
    )
    surface_light = clamp_lifted_hex(
        arch_pal.get("warmPaperWhite") or arch_pal.get("warmParchment") or "#F4F0EA",
        dark_fallback="#141312", light_fallback="#F4F0EA",
    )
    primary = clamp_lifted_hex(palette.get("primary") or surface_dark, dark_fallback=surface_dark, light_fallback=surface_light)
    accent = clamp_lifted_hex(palette.get("accent") or arch_pal.get("accent") or "#3C6E71", dark_fallback=surface_dark, light_fallback=surface_light)
    brand_mark = dict(arch.get("brandMark") or {})
    subline = dict(arch.get("subline") or {})
    in_shot = dict(arch.get("inShotChapter") or {})
    safe_margins = dict(arch.get("safeMargins") or {})
    motion = dict(arch.get("motion") or {})
    end_card = dict(arch.get("endCard") or {})
    display_font = brand_mark.get("fontFamily") or "Inter"
    sub_font = subline.get("fontFamily") or "Space Mono"
    return {
        "archetype_id": arch.get("id", "swiss_minimalist_editorial"),
        "archetype_label": arch.get("label", "Swiss Minimalist Editorial"),
        "primary": primary,
        "accent": accent,
        "surface_dark": surface_dark,
        "surface_light": surface_light,
        "radius_px": 0,
        "stroke_px": 1,
        "shadow": "none",
        "grid_px": 8,
        "easing": motion.get("easing") or easing,
        "display_font": display_font,
        "body_font": display_font if "Mono" in sub_font else sub_font,
        "mono_font": sub_font if "Mono" in sub_font else (in_shot.get("fontFamily") if "Mono" in str(in_shot.get("fontFamily", "")) else "Space Mono"),
        "script_fallback": "Noto Sans Devanagari",
        "numeric_variant": "tabular-nums",
        "maxFontFamilies": int(arch.get("maxFontFamilies", 2)),
        "brandMark": brand_mark,
        "subline": subline,
        "inShotChapter": in_shot,
        "safeMargins": safe_margins,
        "palette": arch_pal,
        "motion": motion,
        "endCard": end_card,
        "ffmpegFiltergraph": str(arch.get("ffmpegFiltergraph") or ""),
    }


def _wcag_ratio(hex_a: str, hex_b: str) -> float:
    def rel_lum(hex_c: str) -> float:
        raw = str(hex_c or "#141312").strip().lstrip("#")
        if len(raw) == 3:
            raw = "".join(c * 2 for c in raw)
        if len(raw) != 6:
            return 0.05
        vals = []
        for idx in (0, 2, 4):
            s = int(raw[idx:idx + 2], 16) / 255.0
            vals.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
        return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]

    la, lb = rel_lum(hex_a), rel_lum(hex_b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def lint_scene(scene_spec: dict, tokens: dict | None = None, *, mutate: bool = True) -> dict:
    """Enforce the 10-rule Anti-AI-Slop visual linter before rendering."""
    spec = scene_spec if mutate else json.loads(json.dumps(scene_spec))
    design = spec.setdefault("design_system", {})
    tok = dict(tokens or design.get("tokens") or {})
    pal = dict(design.get("palette") or {})
    arch_pal = dict(tok.get("palette") or {})
    dark_lifted = clamp_lifted_hex(
        tok.get("surface_dark") or arch_pal.get("matteBlack") or "#141312",
        dark_fallback="#141312", light_fallback="#F4F0EA",
    )
    light_lifted = clamp_lifted_hex(
        tok.get("surface_light") or arch_pal.get("warmPaperWhite") or arch_pal.get("warmParchment") or "#F4F0EA",
        dark_fallback="#141312", light_fallback="#F4F0EA",
    )
    violations: list[dict] = []
    clamped: list[dict] = []
    layers = spec.get("motion_graphics", {}).get("layers", [])

    def record(rule: str, layer_id: str, detail: str, *, severity: str = "clamped"):
        entry = {"rule": rule, "layer_id": layer_id, "severity": severity, "detail": detail}
        clamped.append(entry)
        if severity == "rejected":
            violations.append(entry)

    # Rule 1 (no-slop-fx): Ban text-shadow blur glow, neon halos, metallic gradients, 3D bevels, sparkles, crests
    for key in ("textShadow", "text_shadow", "textGlow", "neonHalo", "metallicGradient", "bevel3d"):
        if tok.get(key):
            tok.pop(key, None)
            record("no-slop-fx", "design_tokens", f"Stripped banned slop effect token '{key}'.")
    if tok.get("shadow") not in (None, "", "none"):
        tok["shadow"] = "none"
        record("no-slop-fx", "design_tokens", "Stripped CSS box-shadow glow on editorial tokens.")
    for lyr in layers:
        c = lyr.setdefault("content", {})
        lid = str(lyr.get("id") or lyr.get("type"))
        for bad_k in ("textShadow", "text_shadow", "textGlow", "neonHalo", "metallicGradient", "bevel3d", "sparkles", "lensFlare", "filigree"):
            if c.get(bad_k):
                c.pop(bad_k, None)
                record("no-slop-fx", lid, f"Stripped slop fx '{bad_k}'.")
        if c.get("show_rings"):
            c["show_rings"] = False
            record("no-slop-fx", lid, "Disabled ornamental diamond/rings on end card.")
        if lyr.get("type") == "end_card" and c.get("monogram"):
            c.pop("monogram", None)
            record("max-frame-density", lid, "Removed diamond crest monogram from end card (max 3 elements).")

    # Rule 2 (no-web-ui-chrome): Ban borderRadius > 2px, backdrop-filter, floating corner pills, stray dots
    if (tok.get("radius_px") or 0) > 2:
        tok["radius_px"] = 0
        record("no-web-ui-chrome", "design_tokens", "Clamped radius_px > 2px to 0px.")
    for lyr in layers:
        c = lyr.setdefault("content", {})
        lid = str(lyr.get("id") or lyr.get("type"))
        if float(c.get("borderRadius") or c.get("radius_px") or 0) > 2:
            c["borderRadius"] = 0
            c["radius_px"] = 0
            record("no-web-ui-chrome", lid, "Clamped rounded-rectangle borderRadius > 2px to 0px.")
        if c.get("backdropFilter") or c.get("backdrop_filter"):
            c.pop("backdropFilter", None)
            c.pop("backdrop_filter", None)
            record("no-web-ui-chrome", lid, "Stripped frosted backdrop-filter pill chrome.")
        if c.get("showDot"):
            c["showDot"] = False
            record("no-web-ui-chrome", lid, "Stripped decorative status dot artifact.")
        if lyr.get("type") == "chapter_badge":
            cstyle = str(c.get("containerStyle") or (tok.get("inShotChapter") or {}).get("containerStyle") or "none")
            if cstyle not in ("none", "hairline_rule"):
                c["containerStyle"] = "none"
                record("no-web-ui-chrome", lid, f"Replaced '{cstyle}' badge box with bare editorial text.")

    # Rule 3 (no-clipped-bw): Ban pure #000000 (luma < 0.04) and #FFFFFF (luma > 0.96)
    for store_name, store in (("design_tokens", tok), ("palette", pal)):
        for ck in ("primary", "surface", "surface_dark", "surface_light", "ink", "matteBlack", "warmPaperWhite", "warmParchment"):
            val = store.get(ck)
            if isinstance(val, str) and val.startswith("#"):
                luma = srgb_luma(val)
                if luma < 0.04 or luma > 0.96:
                    fixed = dark_lifted if luma < 0.04 else light_lifted
                    store[ck] = fixed
                    record("no-clipped-bw", store_name, f"Clamped clipped color {ck}={val} (luma={luma:.3f}) -> {fixed}.")
    for lyr in layers:
        c = lyr.get("content", {})
        lc = c.get("local_contrast")
        if isinstance(lc, dict):
            for ck in ("ink", "scrim", "accent"):
                val = lc.get(ck)
                if isinstance(val, str) and val.startswith("#"):
                    luma = srgb_luma(val)
                    if luma < 0.04 or luma > 0.96:
                        fixed = dark_lifted if luma < 0.04 else light_lifted
                        lc[ck] = fixed
                        record("no-clipped-bw", str(lyr.get("id")), f"Clamped local_contrast.{ck}={val} -> {fixed}.")

    # Rule 4 (no-muddy-radials): Ban CSS radial-gradient() backgrounds on end cards & intertitles
    for lyr in layers:
        c = lyr.get("content", {})
        lid = str(lyr.get("id") or lyr.get("type"))
        for bg_k in ("background", "bg", "scrim"):
            v = str(c.get(bg_k) or "")
            if "radial-gradient(" in v.lower():
                c[bg_k] = dark_lifted
                record("no-muddy-radials", lid, f"Replaced radial-gradient() in '{bg_k}' with flat matte plate.")
    if "radial-gradient(" in str(tok.get("background", "")).lower():
        tok["background"] = dark_lifted
        record("no-muddy-radials", "design_tokens", "Stripped radial-gradient() from design tokens.")

    # Rule 5 (safe-margins): Enforce >= 6.5% X (125px) and >= 7.5% Y (81px) margins on 1920x1080
    sm = tok.get("safeMargins") or {}
    min_x = max(0.065, float(sm.get("marginXPct", 6.5)) / 100.0)
    min_y = max(0.075, float(sm.get("marginYPct", 7.5)) / 100.0)
    meta = spec.get("meta", {})
    portrait = meta.get("height", 1080) > meta.get("width", 1920)
    left, top, right, bottom = (120/1080, 288/1920, 192/1080, 672/1920) if portrait else (min_x, min_y, min_x, min_y)
    for lyr in layers:
        c = lyr.get("content", {})
        lid = str(lyr.get("id") or lyr.get("type"))
        box = c.get("editorial_box")
        if isinstance(box, list) and len(box) == 4 and lyr.get("type") not in ("end_card", "monumental_behind"):
            x1, y1, x2, y2 = [float(v) for v in box]
            nx1, ny1 = min(1-right-0.05, max(left, x1)), min(1-bottom-0.04, max(top, y1))
            nx2, ny2 = min(1.0 - right, x2), min(1.0 - bottom, y2)
            if nx2 <= nx1 + 0.05:
                nx2 = min(1.0 - right, nx1 + 0.22)
            if ny2 <= ny1 + 0.04:
                ny2 = min(1.0 - bottom, ny1 + 0.12)
            if [nx1, ny1, nx2, ny2] != [x1, y1, x2, y2]:
                c["editorial_box"] = [round(nx1, 4), round(ny1, 4), round(nx2, 4), round(ny2, 4)]
                record("safe-margins", lid, f"Clamped editorial_box inside safe margins ({min_x:.3f}, {min_y:.3f}).")

    # Rule 6 (max-frame-density): Max 2 font families per project, >= 70% negative space, <= 3 elements on end card
    typo = design.get("typography") or {}
    fams = [f for f in dict.fromkeys([
        typo.get("display_font") or tok.get("display_font"),
        typo.get("body_font") or tok.get("body_font"),
        typo.get("mono_font") or tok.get("mono_font"),
    ]) if f]
    if len(fams) > 2:
        display_family = typo.get("display_font") or tok.get("display_font") or "Inter"
        tok["body_font"] = display_family
        typo["body_font"] = display_family
        record("max-frame-density", "design_tokens", "Unified display and body families.")
    neg_pct = float(sm.get("minNegativeSpacePct", 72))
    if neg_pct < 70:
        sm["minNegativeSpacePct"] = 70
        record("max-frame-density", "safeMargins", "Clamped minNegativeSpacePct to >= 70%.")

    # Rule 7 (wcag-legibility): >= 4.5:1 for sublines/chapters, >= 3.0:1 for display >= 48px
    for lyr in layers:
        c = lyr.get("content", {})
        lc = c.get("local_contrast")
        if isinstance(lc, dict) and lc.get("ink"):
            min_ratio = 3.0 if (lyr.get("type") == "kinetic_title" and not c.get("subtitle")) else 4.5
            bg = lc.get("scrim") or dark_lifted
            ratio = _wcag_ratio(lc["ink"], bg)
            if ratio < min_ratio:
                lc["ink"] = light_lifted if _wcag_ratio(light_lifted, bg) >= _wcag_ratio(dark_lifted, bg) else dark_lifted
                lc["ratio"] = round(_wcag_ratio(lc["ink"], bg), 4)
                record("wcag-legibility", str(lyr.get("id")), f"Adjusted ink contrast to {lc['ratio']}:1 (>= {min_ratio}:1).")

    # Rule 8 (no-canva-bounce): Ban overshoot bezier (y2>1 or y1<0), elastic/bounce presets, 3D flips, zoom>1.05, translate>32px, duration outside 650-2000ms
    motion = tok.setdefault("motion", {})
    ease_str = str(tok.get("easing") or motion.get("easing") or "")
    m_bez = re.match(r"cubic-bezier\(\s*([-.\d]+)\s*,\s*([-.\d]+)\s*,\s*([-.\d]+)\s*,\s*([-.\d]+)\s*\)", ease_str)
    if m_bez:
        y1, y2 = float(m_bez.group(2)), float(m_bez.group(4))
        if y1 < 0.0 or y2 > 1.0:
            safe_ez = "cubic-bezier(0.16, 1.0, 0.3, 1.0)"
            tok["easing"] = safe_ez
            motion["easing"] = safe_ez
            record("no-canva-bounce", "motion", f"Clamped overshoot bezier ({y1}, {y2}) -> {safe_ez}.")
    elif any(bad in ease_str.lower() for bad in ("bounce", "elastic", "back", "overshoot")):
        tok["easing"] = "cubic-bezier(0.16, 1.0, 0.3, 1.0)"
        motion["easing"] = tok["easing"]
        record("no-canva-bounce", "motion", f"Replaced banned preset '{ease_str}' with smooth settle.")
    dur_ms = int(motion.get("durationMs", 1400))
    if dur_ms < 650 or dur_ms > 2000:
        motion["durationMs"] = max(650, min(2000, dur_ms))
        record("no-canva-bounce", "motion", f"Clamped motion.durationMs {dur_ms} -> {motion['durationMs']}.")
    in_shot_m = motion.get("inShot") if isinstance(motion.get("inShot"), dict) else {}
    if float(in_shot_m.get("risePx") or 0) > 32:
        in_shot_m["risePx"] = 32
        record("no-canva-bounce", "motion.inShot", "Clamped risePx > 32px to 32px.")
    if float(in_shot_m.get("scaleFrom") or 1.0) > 1.05:
        in_shot_m["scaleFrom"] = 1.05
        record("no-canva-bounce", "motion.inShot", "Clamped scaleFrom > 1.05x to 1.05x.")
    ec_m = motion.get("endCard") if isinstance(motion.get("endCard"), dict) else {}
    if float(ec_m.get("scaleFrom") or 1.0) > 1.05:
        ec_m["scaleFrom"] = 1.05
        record("no-canva-bounce", "motion.endCard", "Clamped endCard scaleFrom > 1.05x to 1.05x.")
    for lyr in layers:
        c = lyr.get("content", {})
        if c.get("rotateX") or c.get("rotateY"):
            c.pop("rotateX", None)
            c.pop("rotateY", None)
            record("no-canva-bounce", str(lyr.get("id")), "Removed banned 3D flip rotation.")

    # Rule 9 (hierarchy-ratio): brandMark / subline >= 3.0 and uppercase <= 24px tracking >= 0.08em
    bm = tok.get("brandMark") or {}
    sl = tok.get("subline") or {}
    bm_px = float(bm.get("fontSizePx") or 68)
    sl_px = float(sl.get("fontSizePx") or 17)
    if sl_px > 0 and (bm_px / sl_px) < 3.0:
        sl["fontSizePx"] = max(14, int(bm_px // 3.0))
        sl["scaleRatio"] = round(bm_px / sl["fontSizePx"], 2)
        record("hierarchy-ratio", "subline", f"Adjusted subline fontSizePx so ratio >= 3.0x ({sl['scaleRatio']}x).")
    for section_name in ("subline", "inShotChapter"):
        sec = tok.get(section_name)
        if isinstance(sec, dict) and str(sec.get("textTransform", "")).lower() == "uppercase" and float(sec.get("fontSizePx") or 18) <= 24:
            if float(sec.get("letterSpacingEm") or 0.0) < 0.08:
                sec["letterSpacingEm"] = 0.08
                record("hierarchy-ratio", section_name, "Clamped uppercase small-text tracking to >= 0.08em.")

    # Rule 10 (filmic-finish-guard): Ensure post-composite grain + gradfun anti-banding dither configured
    fg = str(tok.get("ffmpegFiltergraph") or "")
    if fg and ("noise=" not in fg or "gradfun=" not in fg):
        if "noise=" not in fg:
            fg = (fg + "," if fg else "") + "noise=c0s=3:c1s=1:c2s=1:allf=t+u"
        if "gradfun=" not in fg:
            fg = (fg + "," if fg else "") + "gradfun=strength=1.0:radius=16"
        tok["ffmpegFiltergraph"] = fg
        record("filmic-finish-guard", "design_tokens", "Appended post-composite noise + gradfun filtergraph.")

    design["tokens"] = tok
    normalize_design_fonts(spec)
    if pal:
        design["palette"] = pal
    return {
        "passed": len(violations) == 0,
        "rules_checked": 10,
        "violations": violations,
        "clamped": clamped,
    }


def ground_chapter_copy(
    label: str,
    vision_summary: str = "",
    role: str = "",
    shot_idx: int = 0,
    brief: str = "",
) -> str:
    """Only retain chapter wording grounded in the scout or the user brief."""
    clean = sanitize_overlay_text(label)
    if not clean:
        return ""
    ignored = {"the", "and", "of", "to", "in", "for", "or", "is", "on", "an", "with"}
    context_words = {word.casefold() for word in re.findall(r"[^\W_]+", f"{vision_summary} {brief}") if len(word) >= 2} - ignored
    label_words = {word.casefold() for word in re.findall(r"[^\W_]+", clean) if len(word) >= 2} - ignored
    return clean if not context_words or context_words & label_words else ""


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
    brand = sanitize_overlay_text(content.get("brand") or concept.get("brand_or_subject")) or ""
    if not brand:
        return [layer for layer in layers if layer["type"] != "end_card"]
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
    x1, y1, x2, y2 = (120/1080, 288/1920, 1-192/1080, 1-672/1920) if portrait else (0.065, 0.075, 0.935, 0.925)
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
    x_min, x_max = 0.065, 0.83 if height > width else 0.935
    y_min, y_max = max(0.075, vertical_inset), min(0.925, 1 - vertical_inset)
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
def rendered_pixel_stats(plate, *, end_card=False, compact_card=True, expected_chars=0, transparent_end_card=False):
    import cv2

    if plate is None or plate.ndim != 3 or plate.shape[2] != 4:
        return {"passed": False, "opaque_pixel_ratio": 0.0}
    alpha = cv2.extractChannel(plate, 3)
    opaque = cv2.compare(alpha, 240 if (end_card and not transparent_end_card) else 128, cv2.CMP_GE)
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
    min_ratio = 0.95 if (end_card and not transparent_end_card) else 0.00025
    passed = ratio >= min_ratio and bright >= 0.00015 and not dead_space and not collapsed
    return {"passed": passed, "opaque_pixel_ratio": ratio, "bright_pixel_ratio": bright,
            "card_area_ratio": card_area, "collapsed_glyphs": collapsed}


def editorial_fallback_plate(layer, design, width, height, concept):
    from PIL import Image, ImageDraw, ImageFont
    import numpy as np
    import cv2

    tokens = design.get("tokens") or {}
    palette = design.get("palette", {})
    content = layer.get("content", {})
    end_card = layer["type"] == "end_card"
    transparent_ec = end_card and (tokens.get("endCard") or {}).get("plateMode") == "footage_hold"
    dark_bg = clamp_lifted_hex(tokens.get("surface_dark") or palette.get("primary") or "#141312",
                               dark_fallback="#141312", light_fallback="#F4F0EA")
    ink_fg = clamp_lifted_hex(tokens.get("surface_light") or palette.get("ink") or "#F4F0EA",
                              dark_fallback="#141312", light_fallback="#F4F0EA")
    lines = ([content.get("brand") or concept.get("brand_or_subject"), content.get("tagline")]
             if end_card else [content.get("label"), content.get("headline"), *(content.get("lines") or []),
                               content.get("name"), content.get("title"), content.get("metric"),
                               content.get("desc"), content.get("subtitle"), content.get("text")])
    lines = [clean for line in lines if (clean := sanitize_overlay_text(line))]
    image = Image.new("RGBA", (width, height), dark_bg if (end_card and not transparent_ec) else (0, 0, 0, 0))
    if not lines:
        return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGBA2BGRA)
    draw = ImageDraw.Draw(image)
    bm = tokens.get("brandMark") or {}
    req_family = str(bm.get("fontFamily") or tokens.get("display_font") or "Inter")
    req_weight = int(bm.get("fontWeight") or (500 if req_family == "Inter" else 400))
    font_path = resolve_local_font_path(req_family, req_weight, "normal") or Path(r"C:\Windows\Fonts\segoeuib.ttf")
    max_width = int(width * (0.80 if end_card else 0.44))
    if not end_card and content.get("editorial_box"):
        box = content["editorial_box"]
        max_width = min(max_width, max(60, int((box[2] - box[0]) * width) - 48))
    size = max(24, int(height * (0.070 if end_card else 0.032)))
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
        portrait = height > width
        margin_x = max(pad, int(width * (120/1080 if portrait else 0.065)))
        margin_y = max(pad, int(height * (288/1920 if portrait else 0.075)))
        right = int(width * (192/1080 if portrait else 0.065))
        bottom = int(height * (672/1920 if portrait else 0.075))
        box = content.get("editorial_box", [0.075, 0.08, 0.5, 0.4])
        x = max(margin_x, min(width - card_width - right, int(box[0] * width)))
        y = max(margin_y, min(height - card_height - bottom, int(box[1] * height)))
        # Bare typography with a fine editorial rule.
        draw.line((x + pad, y + card_height - 2, x + card_width - pad, y + card_height - 2),
                  fill=ink_fg, width=1)
    for i, line in enumerate(lines):
        tx = x + (card_width - draw.textlength(line, font=font)) / 2 if end_card else x + pad
        draw.text((tx, y + pad + i * line_height), line, font=font, fill=ink_fg)
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGBA2BGRA)


def verify_editorial_plate(plate, layer, design, width, height, concept):
    """Validate an editorial BGRA plate and regenerate visible copy if needed."""
    end_card = layer["type"] == "end_card"
    tokens = (design or {}).get("tokens") or {}
    transparent_ec = end_card and (tokens.get("endCard") or {}).get("plateMode") == "footage_hold"
    stats = rendered_pixel_stats(plate, end_card=end_card, transparent_end_card=transparent_ec,
                                 compact_card=layer["type"] in {"chapter_badge", "glass_card", "emphasis_card", "lower_third"})
    if stats["passed"]:
        return stats, None
    fallback = editorial_fallback_plate(layer, design, width, height, concept)
    checked = rendered_pixel_stats(fallback, end_card=end_card, transparent_end_card=transparent_ec)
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
