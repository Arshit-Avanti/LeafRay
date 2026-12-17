"""Verified Zero-Cost Creative Resource Intelligence & Safe Acquirer.

Fixes LUT metadata mapping to match all 13 verified CC0 .cube files actually present
on disk, indexes local fonts/shaders/audio assets, and provides a security-verified
allowlisted HTTPS acquirer for public creative resources at ₹0 expenditure.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Any
import urllib.parse
import urllib.request

STACK_ROOT = Path(__file__).resolve().parents[1]
CREATIVE_ASSETS_ROOT = STACK_ROOT / "creative_assets"
LUTS_DIR = CREATIVE_ASSETS_ROOT / "luts"
FONTS_DIR = STACK_ROOT / "engines" / "web" / "motion" / "editorial_callout" / "vendor" / "fonts"
SHADERS_DIR = STACK_ROOT / "engines" / "web" / "shaders"
AUDIO_STRESS_DIR = Path(r"D:\LeafRayData\ag02\professional_stress_test\sources_extra\audio")
AUDIO_CX01_DIR = Path(r"D:\LeafRayData\temp\cx01-camera-acceptance-20261209\sources")
AUDIO_SCORES_DIR = Path(r"D:\LeafRayData\ag02\renders\scores")
AUDIO_BM01_DIR = Path(r"D:\LeafRayData\production_evolution\benchmark_001\raw")
AUDIO_BUNDLED_DIR = CREATIVE_ASSETS_ROOT / "audio"

ALLOWLISTED_RESOURCE_HOSTS = frozenset({
    "commons.wikimedia.org",
    "upload.wikimedia.org",
    "raw.githubusercontent.com",
    "cdn.jsdelivr.net",
})


@dataclass(frozen=True)
class LutResource:
    filename: str
    path: Path
    mood_tags: tuple[str, ...]
    warmth: str  # "warm" | "neutral" | "cool"
    contrast: str  # "soft" | "balanced" | "punchy"
    skin_safe: bool = True
    license: str = "CC0-1.0 (LeafRay bundled procedural LUT)"


@dataclass(frozen=True)
class LicensedAudioResource:
    resource_id: str
    path: Path
    kind: str  # "music" | "ambience" | "foley"
    mood_tags: tuple[str, ...]
    license: str
    attribution_note: str = ""


@dataclass(frozen=True)
class FontResource:
    family: str
    filename: str
    path: Path
    style_tags: tuple[str, ...]
    scripts: tuple[str, ...]
    license: str = "SIL Open Font License 1.1"


# Exact 1:1 verified metadata for the 13 .cube LUTs present in leafray_stack/creative_assets/luts/
_LUT_METADATA: dict[str, tuple[tuple[str, ...], str, str, bool]] = {
    "natural_cinematic_v1.cube": (("natural", "cinematic", "balanced", "story", "general", "organic"), "neutral", "balanced", True),
    "restaurant_appetizing_v1.cube": (("restaurant", "food", "coffee", "cafe", "espresso", "warm", "culinary", "beverage"), "warm", "balanced", True),
    "luxury_warm_editorial_v1.cube": (("luxury", "editorial", "warm", "gold", "commercial", "refined", "craft"), "warm", "balanced", True),
    "corporate_clean_studio_v1.cube": (("corporate", "clean", "studio", "minimal", "office", "neutral"), "neutral", "balanced", True),
    "documentary_neutral_archive_v1.cube": (("documentary", "neutral", "matte", "archive", "interview", "real"), "neutral", "soft", True),
    "fashion_soft_film_v1.cube": (("fashion", "film", "soft", "editorial", "portrait", "pastel"), "warm", "soft", True),
    "fitness_kinetic_punch_v1.cube": (("fitness", "sports", "kinetic", "punch", "action", "dynamic"), "cool", "punchy", False),
    "high_energy_vivid_v1.cube": (("energetic", "vivid", "viral", "shorts", "bold", "vibrant"), "warm", "punchy", True),
    "personal_brand_warmth_v1.cube": (("personal", "brand", "talking", "podcast", "skin", "warm"), "warm", "soft", True),
    "product_true_color_v1.cube": (("product", "accurate", "true", "commercial", "unbiased", "ecommerce"), "neutral", "balanced", True),
    "travel_golden_hour_v1.cube": (("travel", "golden", "sunset", "outdoor", "lifestyle", "warm"), "warm", "balanced", True),
    "educational_legible_v1.cube": (("educational", "tutorial", "clear", "bright", "explainer"), "neutral", "soft", True),
    "automotive_steel_crisp_v1.cube": (("automotive", "steel", "tech", "metal", "crisp", "cool"), "cool", "punchy", False),
}

_FONT_CATALOG_META: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {
    "InstrumentSerif-Regular.ttf": ("Instrument Serif", ("editorial", "luxury", "serif", "cinematic"), ("latin",)),
    "InstrumentSerif-Italic.ttf": ("Instrument Serif Italic", ("editorial", "poetic", "serif", "accent"), ("latin",)),
    "Inter-Variable.ttf": ("Inter", ("clean", "modern", "sans", "body", "corporate"), ("latin",)),
    "JetBrainsMono-Variable.ttf": ("JetBrains Mono", ("tech", "mono", "eyebrow", "telemetry", "minimal"), ("latin",)),
    "CormorantGaramond-SemiBold.ttf": ("Cormorant Garamond", ("fine-dining", "heritage", "serif", "luxury"), ("latin",)),
    "Syne-Variable.ttf": ("Syne", ("kinetic", "bold", "avant-garde", "motion"), ("latin",)),
    "BarlowCondensed-ExtraBoldItalic.ttf": ("Barlow Condensed", ("sports", "fitness", "punchy", "headline"), ("latin",)),
    "NotoSansDevanagari-Regular.ttf": ("Noto Sans Devanagari", ("hindi", "devanagari", "multilingual"), ("devanagari",)),
}


class ResourceCatalog:
    """Indexes verified CC0/CC-BY/OFL local assets and enforces safe ₹0 acquisition."""

    def __init__(self, luts_dir: Path | None = None, cache_dir: Path | None = None):
        self.luts_dir = luts_dir or LUTS_DIR
        self.cache_dir = cache_dir or Path(r"D:\LeafRayData\ag02\acquired_resources")

    def list_luts(self) -> list[LutResource]:
        if not self.luts_dir.is_dir():
            return []
        items: list[LutResource] = []
        for p in sorted(self.luts_dir.glob("*.cube")):
            tags, warmth, contrast, skin_safe = _LUT_METADATA.get(
                p.name, (("general", "balanced"), "neutral", "balanced", True)
            )
            items.append(
                LutResource(
                    filename=p.name,
                    path=p,
                    mood_tags=tags,
                    warmth=warmth,
                    contrast=contrast,
                    skin_safe=skin_safe,
                )
            )
        return items

    def select_lut(self, mood_keywords: list[str], preferred_name: str | None = None) -> LutResource | None:
        luts = self.list_luts()
        if not luts:
            return None
        if preferred_name:
            for item in luts:
                if item.filename == preferred_name:
                    return item
        kw = {tok.lower().strip() for raw in mood_keywords if raw for tok in str(raw).replace("-", " ").replace("_", " ").split()}

        def score(item: LutResource) -> tuple[int, int]:
            hits = sum(2 if t in kw else (1 if any(t in k or k in t for k in kw) else 0) for t in item.mood_tags)
            default_tiebreak = 1 if item.filename == "natural_cinematic_v1.cube" else 0
            return (hits, default_tiebreak)

        return max(luts, key=score)

    def list_fonts(self) -> list[FontResource]:
        if not FONTS_DIR.is_dir():
            return []
        out: list[FontResource] = []
        for p in sorted(FONTS_DIR.glob("*.ttf")):
            fam, tags, scripts = _FONT_CATALOG_META.get(p.name, (p.stem, ("general",), ("latin",)))
            out.append(FontResource(family=fam, filename=p.name, path=p, style_tags=tags, scripts=scripts))
        return out

    def select_font(self, style_tags: list[str], script: str = "latin") -> FontResource | None:
        fonts = [f for f in self.list_fonts() if script in f.scripts]
        if not fonts:
            fonts = self.list_fonts()
        if not fonts:
            return None
        kw = {s.lower().strip() for s in style_tags if s}
        return max(
            fonts,
            key=lambda f: (
                sum(1 for t in f.style_tags if t in kw),
                1 if f.filename == "InstrumentSerif-Regular.ttf" else 0,
            ),
        )

    def list_audio_beds(self) -> list[LicensedAudioResource]:
        candidates = [
            LicensedAudioResource(
                resource_id="score_b_sports",
                path=AUDIO_SCORES_DIR / "score_b_sports.wav",
                kind="music",
                mood_tags=("sports", "fitness", "athletic", "workout", "kettlebell", "power", "energetic", "kinetic", "punch", "dynamic"),
                license="CC0-1.0 (LeafRay procedural studio score)",
            ),
            LicensedAudioResource(
                resource_id="score_a_luxury",
                path=AUDIO_SCORES_DIR / "score_a_luxury.wav",
                kind="music",
                mood_tags=("luxury", "editorial", "warm", "watch", "studio", "craft", "refined"),
                license="CC0-1.0 (LeafRay procedural studio score)",
            ),
            LicensedAudioResource(
                resource_id="score_c_kinetic_type",
                path=AUDIO_SCORES_DIR / "score_c_kinetic_type.wav",
                kind="music",
                mood_tags=("kinetic", "typography", "tech", "fast", "brisk", "sharp", "product"),
                license="CC0-1.0 (LeafRay procedural studio score)",
            ),
            LicensedAudioResource(
                resource_id="score_d_restaurant",
                path=AUDIO_SCORES_DIR / "score_d_restaurant.wav",
                kind="music",
                mood_tags=("restaurant", "cafe", "coffee", "food", "culinary", "espresso", "organic"),
                license="CC0-1.0 (LeafRay procedural studio score)",
            ),
            LicensedAudioResource(
                resource_id="score_e_documentary",
                path=AUDIO_SCORES_DIR / "score_e_documentary.wav",
                kind="music",
                mood_tags=("documentary", "story", "dialogue", "interview", "calm", "narrative", "reflection"),
                license="CC0-1.0 (LeafRay procedural studio score)",
            ),
            LicensedAudioResource(
                resource_id="music_warm_sunset_acoustic",
                path=AUDIO_STRESS_DIR / "warm_sunset_music_48k.wav",
                kind="music",
                mood_tags=("warm", "calm", "lifestyle", "food", "editorial", "commercial", "travel", "coffee", "cafe"),
                license="CC-BY-4.0 (Alex-Productions / verified AG-02)",
                attribution_note="Music: Warm Sunset (CC BY 4.0)",
            ),
            LicensedAudioResource(
                resource_id="ambience_warm_room_pad",
                path=AUDIO_BUNDLED_DIR / "warm_ambient_600s.wav",
                kind="ambience",
                mood_tags=("warm", "ambient", "soft", "pad", "documentary", "editorial", "calm"),
                license="CC0-1.0 (LeafRay bundled audio)",
            ),
            LicensedAudioResource(
                resource_id="ambience_cafe_room_tone",
                path=AUDIO_BM01_DIR / "cafe-room-tone.wav",
                kind="ambience",
                mood_tags=("cafe", "room", "ambient", "minimal", "quiet", "coffee"),
                license="CC0 / Public Domain (verified benchmark_001)",
            ),
            LicensedAudioResource(
                resource_id="ambience_cafe_room_tone_legacy",
                path=AUDIO_CX01_DIR / "cafe-room-tone.wav",
                kind="ambience",
                mood_tags=("cafe", "room", "ambient", "minimal", "quiet", "coffee"),
                license="CC0 / Public Domain (verified cx01 acceptance)",
            ),
            LicensedAudioResource(
                resource_id="foley_espresso_machine",
                path=AUDIO_STRESS_DIR / "espresso_machine_pd.ogg",
                kind="foley",
                mood_tags=("espresso", "coffee", "barista", "steam", "cafe"),
                license="CC0 / Public Domain",
            ),
            LicensedAudioResource(
                resource_id="foley_coffee_grinder",
                path=AUDIO_STRESS_DIR / "coffee_grinder_pd.ogg",
                kind="foley",
                mood_tags=("coffee", "grinder", "beans", "roast"),
                license="CC0 / Public Domain",
            ),
            LicensedAudioResource(
                resource_id="foley_coffee_roaster",
                path=AUDIO_STRESS_DIR / "coffee_roaster_ccby4.ogg",
                kind="foley",
                mood_tags=("roast", "coffee", "craft", "warm"),
                license="CC-BY-4.0",
            ),
        ]
        return [c for c in candidates if c.path.is_file()]

    def match_audio_bed(
        self,
        *,
        mood_tags: list[str],
        prefer_music: bool = True,
        exclude_paths: set[str] | None = None,
        preferred_id: str = "",
    ) -> LicensedAudioResource | None:
        avail = self.list_audio_beds()
        excluded = {str(Path(p).resolve()) for p in (exclude_paths or set())}
        pool = [a for a in avail if str(a.path.resolve()) not in excluded]
        if not pool:
            pool = avail
        if not pool:
            return None
        if preferred_id:
            for item in pool:
                if item.resource_id == preferred_id:
                    return item
        kw = {tok.lower().strip() for raw in mood_keywords_norm(mood_tags) for tok in raw.split()}

        def score(item: LicensedAudioResource) -> tuple[int, int]:
            kind_bonus = 3 if (prefer_music and item.kind == "music") else (2 if item.kind == "ambience" else 0)
            tag_hits = sum(1 for t in item.mood_tags if any(t in k or k in t for k in kw))
            return (kind_bonus + tag_hits * 3, 1 if item.path.suffix == ".wav" else 0)

        return max(pool, key=score)

    def acquire_verified_resource(
        self,
        *,
        url: str,
        filename: str,
        expected_license: str,
        allowed_extensions: tuple[str, ...] = (".cube", ".glsl", ".wgsl", ".ttf", ".wav", ".ogg"),
        max_bytes: int = 8 * 1024 * 1024,
    ) -> dict[str, Any]:
        """Safely fetch & SHA-256 catalog a verified CC0/CC-BY/MIT resource over allowlisted HTTPS."""
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in ALLOWLISTED_RESOURCE_HOSTS:
            raise ValueError(f"Host {parsed.hostname!r} not in strict ₹0 permissive resource allowlist.")
        if any(bad in expected_license.lower() for bad in ("agpl", "proprietary", "commercial-paid")):
            raise ValueError(f"License {expected_license!r} violates ₹0 commercial-compatible policy.")
        safe_name = Path(filename).name
        if not safe_name.lower().endswith(allowed_extensions):
            raise ValueError(f"Extension not allowed for {safe_name!r}.")

        self.cache_dir.mkdir(parents=True, exist_ok=True)
        dest = self.cache_dir / safe_name
        req = urllib.request.Request(url, headers={"User-Agent": "LeafRay-ResourceCheck/1.0"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = resp.read(max_bytes + 1)
        if len(data) > max_bytes or not data:
            raise ValueError("Resource exceeded max byte ceiling or was empty.")
        dest.write_bytes(data)
        sha = hashlib.sha256(data).hexdigest()
        receipt = {
            "url": url,
            "path": str(dest),
            "sha256": sha,
            "size_bytes": len(data),
            "license": expected_license,
        }
        (dest.with_suffix(dest.suffix + ".provenance.json")).write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        return receipt

    def summary_for_director(self) -> dict[str, Any]:
        return {
            "available_luts": [
                {"filename": l.filename, "warmth": l.warmth, "contrast": l.contrast, "skin_safe": l.skin_safe, "tags": list(l.mood_tags)}
                for l in self.list_luts()
            ],
            "available_fonts": [
                {"family": f.family, "filename": f.filename, "styles": list(f.style_tags), "scripts": list(f.scripts)}
                for f in self.list_fonts()
            ],
            "available_audio_beds": [
                {"resource_id": a.resource_id, "kind": a.kind, "tags": list(a.mood_tags), "license": a.license}
                for a in self.list_audio_beds()
            ],
        }


def mood_keywords_norm(tags: list[str]) -> list[str]:
    return [str(t).lower().replace("-", " ").replace("_", " ").strip() for t in tags if t]
