"""Authoritative LeafRay 11-template registry, independent niche taxonomy, and creative intent schema."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

AspectChoice = Literal["16:9", "9:16", "1:1"]
QualityPreset = Literal["preview", "standard", "high"]
MemeModeChoice = Literal["off", "subtle", "creator_viral", "user_vault_only"]
MemeSourceChoice = Literal["builtin_safe", "public_memes", "user_vault"]
MemeStyleChoice = Literal["global", "indian_desi", "gaming_sports", "reaction_only"]
SfxPackChoice = Literal["off", "editorial", "creator_meme", "cinematic"]
SfxIntensityChoice = Literal["low", "medium", "high"]
MusicBedModeChoice = Literal["auto_cc0", "off", "custom"]
VisualArchetypeChoice = Literal[
    "auto",
    "swiss_minimalist_coffee",  # legacy saved project ID
    "swiss_minimalist_editorial",
    "quiet_editorial_a24",
    "high_contrast_luxury_aesop",
    "punchy_kinetic_reels",
    "car_spatial_vfx",
]

ShortLabel = Annotated[str, Field(min_length=1, max_length=120)]
ShortNotes = Annotated[str, Field(max_length=500)]


class StrictTemplateModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class CreativeChoicesModel(StrictTemplateModel):
    """Typed desktop & worker contract mirroring leafray_stack.pro_studio.creative_contracts.CreativeChoices."""

    meme_mode: MemeModeChoice = "off"
    meme_sources: list[MemeSourceChoice] = Field(default_factory=list, max_length=3)
    meme_style: MemeStyleChoice = "global"
    sfx_pack: SfxPackChoice = "editorial"
    sfx_intensity: SfxIntensityChoice = "medium"
    music_bed_mode: MusicBedModeChoice = "auto_cc0"
    custom_music_path: str | None = Field(default=None, max_length=1024)
    allow_non_commercial_memes: bool = False
    original_audio_pct: int | None = Field(default=None, ge=0, le=100)
    end_card_mode: Literal["auto", "off", "on"] = "auto"

    @model_validator(mode="after")
    def validate_custom_music(self):
        if self.music_bed_mode == "custom" and not (self.custom_music_path or "").strip():
            raise ValueError("Custom music requires a path")
        return self


class CreativeIntent(StrictTemplateModel):
    """Persisted project creative direction intent (independent of autonomous execution)."""

    prompt: str = Field(default="", max_length=600)
    niche: str = Field(default="General Creator", min_length=1, max_length=120)
    sub_niche: str = Field(default="", max_length=120)
    template_id: str = Field(default="ai-auto-director", min_length=1, max_length=64)
    audience: str = Field(default="", max_length=240)
    objective: str = Field(default="", max_length=240)
    platform: str = Field(default="YouTube", min_length=1, max_length=80)
    brand_name: str = Field(default="", max_length=120)
    brand_accent_hex: str = Field(default="#2DD4BF", pattern=r"^#[0-9a-fA-F]{6}$")
    brand_constraints: list[ShortLabel] = Field(default_factory=list, max_length=12)
    target_duration_seconds: int = Field(default=30, ge=3, le=300)
    aspect_ratio: AspectChoice = "16:9"
    render_quality_preset: QualityPreset = "standard"
    improvement_notes: str = Field(default="", max_length=600)
    voiceover_text: str = Field(default="", max_length=600)
    denoise_dialogue: bool = False
    enable_depth_parallax: bool = False
    asr_backend: Literal["auto", "faster_whisper", "sherpa_onnx", "whisper_cpp"] = "auto"
    llm_backend: Literal["llama_cpp", "openvino_genai"] = "llama_cpp"
    creative_choices: CreativeChoicesModel = Field(default_factory=CreativeChoicesModel)
    bollywood_sounds: bool = False
    visual_archetype: VisualArchetypeChoice = "auto"


class TemplateDefinition(StrictTemplateModel):
    schema_version: str = "1.0"
    template_id: str
    revision: int = 1
    name: str
    category: str
    tagline: str
    description: str
    default_aspect_ratio: AspectChoice
    recommended_aspect_ratios: list[AspectChoice]
    target_duration_range_s: tuple[int, int]
    shot_length_range_s: tuple[float, float]
    goals: list[str]
    required_beats: list[str]
    avoid: list[str]
    visual_language: dict[str, str]
    audio_policy: dict[str, str]
    execution_status: Literal["intent_and_profile_ready"] = "intent_and_profile_ready"
    execution_note: str = (
        "Saves template policy and configures timeline output profile; "
        "autonomous AI scene assembly remains a planned Stage 02+ capability."
    )


TEMPLATE_CATALOG: tuple[TemplateDefinition, ...] = (
    TemplateDefinition(
        template_id="ai-auto-director",
        name="AI Auto Director",
        category="Adaptive",
        tagline="Balanced story arc inferred from intent, coverage, and measured rhythm",
        description="Selects pacing and editorial structure from your brief, detected shots, and audio activity. Produces a coherent beginning, development, and resolution.",
        default_aspect_ratio="16:9",
        recommended_aspect_ratios=["16:9", "9:16", "1:1"],
        target_duration_range_s=(15, 90),
        shot_length_range_s=(1.2, 4.5),
        goals=["Coherent narrative arc", "Balanced visual-audio momentum", "Clean transitions"],
        required_beats=["Opening establisher", "Core development", "Clear closing beat"],
        avoid=["Abrupt dead air", "Redundant back-to-back shots", "Unmotivated transitions"],
        visual_language={"framing": "Subject-centered adaptive", "grade": "Neutral balanced SDR", "captions": "Contextual"},
        audio_policy={"dialogue_priority": "High", "music_ducking": "-14 dB under speech", "loudness_target": "-14 LUFS"},
    ),
    TemplateDefinition(
        template_id="viral-shorts",
        name="Viral Shorts",
        category="Short-Form",
        tagline="Fast vertical hook, punchy beats, and mobile-safe framing",
        description="Prioritizes an early 1.5-3.0 s visual or verbal hook, 9:16 subject framing, readable safe zones, and tight cuts around peaks.",
        default_aspect_ratio="9:16",
        recommended_aspect_ratios=["9:16", "1:1"],
        target_duration_range_s=(15, 45),
        shot_length_range_s=(0.5, 2.5),
        goals=["Immediate hook in first 2 s", "Zero dead frames", "High retention pacing"],
        required_beats=["Pattern-interrupt hook", "Rapid escalation", "Punchline or takeaway"],
        avoid=["Slow fades at start", "Static 6s+ holds without motion", "Edge-cropped subjects"],
        visual_language={"framing": "9:16 vertical crop-safe", "grade": "Crisp high-clarity contrast", "captions": "Bold center-lower safe"},
        audio_policy={"dialogue_priority": "Lead", "music_ducking": "-16 dB under speech", "loudness_target": "-13 LUFS"},
    ),
    TemplateDefinition(
        template_id="cinematic",
        name="Cinematic",
        category="Story & Cinema",
        tagline="Intentional camera movement, breathing room, and restrained mood",
        description="Preserves graceful motion, longer establishing beats, subtle dissolves, and continuous atmospheric sound design.",
        default_aspect_ratio="16:9",
        recommended_aspect_ratios=["16:9"],
        target_duration_range_s=(30, 180),
        shot_length_range_s=(2.5, 7.5),
        goals=["Preserve camera motion", "Atmospheric continuity", "Restrained visual polish"],
        required_beats=["Atmospheric opener", "Rhythmic visual progression", "Lingering closing frame"],
        avoid=["Hyper-rapid jump cuts", "Harsh wipes", "Over-compressed audio"],
        visual_language={"framing": "16:9 widescreen balance", "grade": "Filmic controlled highlights", "captions": "Minimal subtle"},
        audio_policy={"dialogue_priority": "Balanced with ambience", "music_ducking": "-10 dB", "loudness_target": "-16 LUFS"},
    ),
    TemplateDefinition(
        template_id="commercial-ads",
        name="Commercial Ads",
        category="Brand & Growth",
        tagline="Product value, visual proof, brand lockup, and explicit CTA",
        description="Surfaces verified product benefits, supporting close-ups, brand palette discipline, and a clear call to action without inventing claims.",
        default_aspect_ratio="16:9",
        recommended_aspect_ratios=["16:9", "9:16", "1:1"],
        target_duration_range_s=(15, 45),
        shot_length_range_s=(0.8, 3.0),
        goals=["Benefit clarity within 5 s", "Brand consistency", "Explicit CTA ending"],
        required_beats=["Problem or promise hook", "Proof shots", "Brand & CTA end-card"],
        avoid=["Unverified product claims", "Buried product visuals", "Cluttered overlays"],
        visual_language={"framing": "Product-first clean margin", "grade": "True-to-product clean color", "captions": "Brand headline + CTA"},
        audio_policy={"dialogue_priority": "Crisp voiceover", "music_ducking": "-15 dB", "loudness_target": "-14 LUFS"},
    ),
    TemplateDefinition(
        template_id="restaurant-food",
        name="Restaurant & Food",
        category="Brand & Growth",
        tagline="Appetizing texture, plating warmth, and venue atmosphere",
        description="Highlights culinary craft, plating details, pour/steam motion, and dining ambiance while protecting natural appetizing color.",
        default_aspect_ratio="9:16",
        recommended_aspect_ratios=["9:16", "16:9", "1:1"],
        target_duration_range_s=(15, 45),
        shot_length_range_s=(1.0, 3.2),
        goals=["Highlight texture & motion", "Preserve warm natural color", "Never invent menu facts"],
        required_beats=["Hero dish reveal", "Preparation/texture close-up", "Venue & invite"],
        avoid=["Desaturated or green color casts", "Invented ingredients/prices", "Shaky wide fillers"],
        visual_language={"framing": "Close-up macro & 45-deg hero", "grade": "Warm appetizing natural", "captions": "Clean dish/location tags"},
        audio_policy={"dialogue_priority": "Warm ambience + VO", "music_ducking": "-12 dB", "loudness_target": "-14 LUFS"},
    ),
    TemplateDefinition(
        template_id="podcast",
        name="Podcast",
        category="Knowledge & Fact",
        tagline="Speaker cadence, clean dialogue bus, and clip-ready structure",
        description="Centers on spoken clarity, natural speaker pacing, chapter markers, and optional highlight excerpts for multi-platform sharing.",
        default_aspect_ratio="16:9",
        recommended_aspect_ratios=["16:9", "9:16"],
        target_duration_range_s=(30, 300),
        shot_length_range_s=(2.0, 12.0),
        goals=["Dialogue intelligibility", "Natural conversational cadence", "Highlight clip readiness"],
        required_beats=["Core question or thesis", "Substantive exchange", "Memorable takeaway"],
        avoid=["Cutting mid-syllable", "Music overpowering speech", "Distracting transitions"],
        visual_language={"framing": "Speaker-safe headroom", "grade": "Clean studio neutral", "captions": "Word-clear dialogue safe"},
        audio_policy={"dialogue_priority": "Strict speech lead", "music_ducking": "-20 dB", "loudness_target": "-16 LUFS"},
    ),
    TemplateDefinition(
        template_id="personal-branding",
        name="Personal Branding",
        category="Brand & Growth",
        tagline="Authentic voice, identity cues, and recurring signature graphics",
        description="Builds audience trust around creator voice, consistent visual identity, and signature lower-thirds without synthetic hype.",
        default_aspect_ratio="9:16",
        recommended_aspect_ratios=["9:16", "16:9"],
        target_duration_range_s=(25, 90),
        shot_length_range_s=(1.5, 5.0),
        goals=["Distinct creator presence", "Consistent identity cues", "Trustworthy direct delivery"],
        required_beats=["Direct thesis statement", "Lived proof / B-roll", "Signature sign-off"],
        avoid=["Generic stock feel", "Over-processed skin tones", "Inconsistent type styles"],
        visual_language={"framing": "Eye-line conversational", "grade": "Natural flattering skin", "captions": "Brand-accented clean"},
        audio_policy={"dialogue_priority": "Present vocal warmth", "music_ducking": "-16 dB", "loudness_target": "-14 LUFS"},
    ),
    TemplateDefinition(
        template_id="educational",
        name="Educational",
        category="Knowledge & Fact",
        tagline="Clear chapters, visual alignment, and digestible pacing",
        description="Aligns visual examples, labels, and structured explanations with spoken beats so complex ideas remain effortless to follow.",
        default_aspect_ratio="16:9",
        recommended_aspect_ratios=["16:9", "1:1"],
        target_duration_range_s=(45, 240),
        shot_length_range_s=(2.0, 8.0),
        goals=["Step-by-step clarity", "Visual-to-explanation sync", "Readable pacing"],
        required_beats=["Learning objective", "Guided demonstration", "Concise recap"],
        avoid=["Rushing dense concepts", "Unreadable dense text", "Visuals contradicting narration"],
        visual_language={"framing": "Diagram & subject breathing space", "grade": "High legibility neutral", "captions": "Key term callouts"},
        audio_policy={"dialogue_priority": "Articulate narration", "music_ducking": "-18 dB", "loudness_target": "-16 LUFS"},
    ),
    TemplateDefinition(
        template_id="documentary",
        name="Documentary",
        category="Story & Cinema",
        tagline="Chronology, verified attribution, and evidence-led storytelling",
        description="Respects real chronology, environmental context, contributor attribution, and measured observational pacing.",
        default_aspect_ratio="16:9",
        recommended_aspect_ratios=["16:9"],
        target_duration_range_s=(60, 300),
        shot_length_range_s=(2.5, 9.0),
        goals=["Factual visual context", "Respectful attribution", "Emotional truth without manipulation"],
        required_beats=["Grounded scene setting", "Subject perspective", "Reflective synthesis"],
        avoid=["Fabricated chronology", "Sensationalized quick cuts", "Stripping ambient context"],
        visual_language={"framing": "Observational & contextual", "grade": "Honest archival/natural", "captions": "Lower-third attribution"},
        audio_policy={"dialogue_priority": "Subject voice + room tone", "music_ducking": "-14 dB", "loudness_target": "-16 LUFS"},
    ),
    TemplateDefinition(
        template_id="high-energy-motion",
        name="High-Energy Motion",
        category="Short-Form",
        tagline="Beat-locked cuts and kinetic rhythm with safety bounds",
        description="Uses rhythmic audio onsets for kinetic cut timing while enforcing intensity and accessibility caps against strobing.",
        default_aspect_ratio="9:16",
        recommended_aspect_ratios=["9:16", "16:9", "1:1"],
        target_duration_range_s=(12, 45),
        shot_length_range_s=(0.4, 2.0),
        goals=["Beat-synchronized impact", "Dynamic kinetic momentum", "Photosensitivity-safe intensity"],
        required_beats=["Beat drop opener", "Escalating montage", "Clean hard-stop finale"],
        avoid=["Unsafe flash/strobe rates", "Off-beat cuts", "Soft/blurry hero frames"],
        visual_language={"framing": "Dynamic motion-centric", "grade": "Punchy crisp contrast", "captions": "Kinetic beat-synced"},
        audio_policy={"dialogue_priority": "Transient & beat forward", "music_ducking": "-10 dB", "loudness_target": "-13 LUFS"},
    ),
    TemplateDefinition(
        template_id="custom-video-generation",
        name="Custom Video Generation",
        category="Procedural",
        tagline="Storyboard and composite assembly from supplied media and rules",
        description="Builds a deterministic storyboard plan from your supplied clips, aspect rules, and custom prompt constraints with capability-gated generation fallbacks.",
        default_aspect_ratio="16:9",
        recommended_aspect_ratios=["16:9", "9:16", "1:1"],
        target_duration_range_s=(10, 180),
        shot_length_range_s=(1.0, 6.0),
        goals=["Strict brief adherence", "Modular asset assembly", "Transparent capability boundaries"],
        required_beats=["Brief-defined opener", "Custom sequence blocks", "Configured ending"],
        avoid=["Undisclosed synthetic fabrication", "Unsupported codec profiles", "Unbounded layer graphs"],
        visual_language={"framing": "Rule-driven canvas", "grade": "Brief-defined SDR", "captions": "Optional custom"},
        audio_policy={"dialogue_priority": "Configurable mix", "music_ducking": "-14 dB", "loudness_target": "-14 LUFS"},
    ),
)

TEMPLATE_BY_ID: dict[str, TemplateDefinition] = {t.template_id: t for t in TEMPLATE_CATALOG}

# Independent Niche & Sub-Niche taxonomy (orthogonally combinable with any of the 11 templates).
NICHE_CATALOG: dict[str, list[str]] = {
    "General Creator": ["Daily Vlog", "Storytime", "Behind the Scenes", "Challenge"],
    "Food & Hospitality": ["Fine Dining", "Street Food", "Cafe & Coffee", "Recipe Walkthrough", "Cloud Kitchen"],
    "Tech & SaaS": ["Product Demo", "App Walkthrough", "Hardware Review", "Developer Tutorial", "AI Workflow"],
    "Education & Coaching": ["Concept Explainer", "Course Module", "Study Tips", "Language Learning"],
    "Fitness & Wellness": ["Workout Routine", "Nutrition Guide", "Mindfulness", "Mobility"],
    "Real Estate & Architecture": ["Property Tour", "Interior Design", "Commercial Space", "Neighborhood Guide"],
    "E-Commerce & Retail": ["Product Launch", "Unboxing", "Comparison", "Customer Testimonial"],
    "Travel & Culture": ["City Guide", "Hotel Showcase", "Cultural Essay", "Road Trip"],
    "Podcast & Media": ["Founder Interview", "Roundtable", "Solo Commentary", "News Breakdown"],
    "Arts & Craft": ["Studio Process", "Photography", "Music Session", "Design Breakdown"],
}


def get_template_catalog_payload() -> dict:
    """Return serializable template catalog and independent niche taxonomy."""
    return {
        "templates": [t.model_dump(mode="json") for t in TEMPLATE_CATALOG],
        "niches": NICHE_CATALOG,
    }
