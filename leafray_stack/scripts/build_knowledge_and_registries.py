"""Generate LeafRay AG-02 adaptive template policies and niche creative knowledge registries."""

from __future__ import annotations

import json
from pathlib import Path

MANIFEST_DIR = Path(__file__).resolve().parent.parent / "manifests"


TEMPLATES = [
    {
        "template_id": "ai-auto-director",
        "name": "AI Auto Director",
        "category": "Adaptive",
        "creative_philosophy": "Synthesizes pacing, transition weight, typography restraint, and color neutral-warmth directly from objective visual coverage, dialogue cadence, and user brief rather than imposing a fixed preset.",
        "storytelling_structure": ["Earned context opener (0-3s)", "Measured evidentiary progression", "Clean closing beat or takeaway"],
        "shot_selection_guidance": "Prefer stable, sharp frames with clear subject motion or audio speech presence; filter near-duplicate angles within 4 seconds.",
        "pacing_principles": {"target_cut_interval_s": [1.4, 4.2], "cut_triggers": ["speech_phrase_end", "action_peak", "beat_transient"]},
        "transition_logic": {"default": "hard_cut", "soft_scene_shift": "dissolve_300ms", "avoid_excess": "Limit stylized transitions to structural act changes."},
        "motion_graphics_guidance": "Minimal kinetic callouts or lower thirds keyed strictly to user instructions or verified topic labels.",
        "color_direction": {"default_lut": "lut.natural_cinematic_v1", "skin_safety": "mandatory", "exposure_policy": "evidence_led_clip_balance"},
        "typography_and_captions": {"caption_mode": "contextual_adaptive", "font_primary": "Segoe UI / Noto Sans / Nirmala Sans"},
        "sound_design": {"dialogue_priority": "high", "music_ducking_db": -14, "target_lufs": -14.0, "true_peak_ceiling_dbfs": -1.0},
        "appropriate_use_cases": ["General multi-clip projects", "Mixed talking-head plus B-roll", "Quick autonomous drafts"],
        "avoid_conditions": ["Inventing stats/claims", "Random whip-pans on slow talking head", "Dead air > 1.2 s without visual reveal"],
        "resource_requirements": {"engines": ["ffmpeg", "hyperframes", "gl-transitions"], "max_heavy_jobs": 1},
        "example_compositions": ["comp.hf_kinetic_typography_v1"],
        "quality_evaluation_criteria": ["Narrative arc coherence", "Shot variety without duplicates", "Clip-to-clip exposure continuity", "Dialogue intelligibility"]
    },
    {
        "template_id": "viral-shorts",
        "name": "Viral Shorts",
        "category": "Short-Form",
        "creative_philosophy": "Maximizes mobile 9:16 first-frame comprehension, clear kinetic emphasis, and sustained momentum without resorting to photosensitive strobing.",
        "storytelling_structure": ["Immediate 0-1.8s pattern-interrupt hook", "Rapid escalating proof beats", "Crisp punchline / CTA cutoff"],
        "shot_selection_guidance": "Prioritize tight subject-centered motion, expressive close-ups, and clean negative space for center-lower safe captions.",
        "pacing_principles": {"target_cut_interval_s": [0.6, 2.2], "cut_triggers": ["vocal_transient", "movement_peak", "caption_phrase_flip"]},
        "transition_logic": {"default": "hard_cut_on_action", "accent": "whip_pan_blur_180ms", "max_consecutive_fx": 2},
        "motion_graphics_guidance": "Bold 1-3 word kinetic pop callouts using GSAP overshoot ease; never obscure eyes or hands in upper/lower safe zone margins.",
        "color_direction": {"default_lut": "lut.high_energy_vivid_v1", "skin_safety": "high", "exposure_policy": "crisp_mobile_contrast"},
        "typography_and_captions": {"caption_mode": "word_highlight_kinetic", "safe_margin_pct": {"top": 14, "bottom": 22, "right": 14}},
        "sound_design": {"dialogue_priority": "lead", "sfx_accents": ["sfx.whoosh_clean_045s", "sfx.tactile_pop_014s"], "music_ducking_db": -16, "target_lufs": -13.0},
        "appropriate_use_cases": ["Instagram Reels", "YouTube Shorts", "Mobile-first stories and hooks"],
        "avoid_conditions": ["Slow 2s fade-ins", "Static wide shots > 4s without zoom/caption pulse", "Flash rates > 3 Hz"],
        "resource_requirements": {"engines": ["ffmpeg", "hyperframes", "gsap"], "max_heavy_jobs": 1},
        "example_compositions": ["comp.hf_kinetic_typography_v1", "comp.hf_hindi_hinglish_captions_v1"],
        "quality_evaluation_criteria": ["Hook clarity under 2 s", "Zero caption clipping in 9:16 UI zones", "Punchy transient timing"]
    },
    {
        "template_id": "cinematic",
        "name": "Cinematic",
        "category": "Story & Cinema",
        "creative_philosophy": "Honors camera intent, breathing space, acoustic continuity, and gentle highlight roll-off so motion feels purposeful rather than frantic.",
        "storytelling_structure": ["Atmospheric wide establisher", "Unrushed visual motif escalation", "Lingering emotional closing beat"],
        "shot_selection_guidance": "Select smooth dolly/pan/tilt takes with unbroken motion; discard jittery micro-clips.",
        "pacing_principles": {"target_cut_interval_s": [2.8, 7.5], "cut_triggers": ["camera_move_settle", "musical_bar_phrase"]},
        "transition_logic": {"default": "hard_cut", "act_change": "dissolve_450ms_or_luma_wipe", "forbid": ["harsh_glitches", "comedy_pops"]},
        "motion_graphics_guidance": "Restrained tracked typography or wide editorial title slate fading subtly over dark negative space.",
        "color_direction": {"default_lut": "lut.natural_cinematic_v1", "skin_safety": "high", "highlight_policy": "soft_film_shoulder"},
        "typography_and_captions": {"caption_mode": "minimal_editorial_optional", "tracking": "wide_0.12em"},
        "sound_design": {"dialogue_priority": "balanced_with_ambience", "music_ducking_db": -10, "target_lufs": -16.0, "sfx_accents": ["sfx.sub_impact_090s"]},
        "appropriate_use_cases": ["Short films", "Brand anthem spots", "Travel essays and slow visual stories"],
        "avoid_conditions": ["Rapid sub-second jump cuts", "Harsh neon subtitle boxes", "Aggressive compression pumping"],
        "resource_requirements": {"engines": ["ffmpeg", "hyperframes", "threejs"], "max_heavy_jobs": 1},
        "example_compositions": ["comp.hf_documentary_lowerthird_v1"],
        "quality_evaluation_criteria": ["Smooth visual flow", "Highlight detail retention", "Acoustic atmosphere continuity"]
    },
    {
        "template_id": "commercial-ads",
        "name": "Commercial Ads",
        "category": "Brand & Growth",
        "creative_philosophy": "Communicates tangible product benefit immediately, proves features through clean close-ups, enforces brand colors, and closes with a crisp CTA.",
        "storytelling_structure": ["Hook highlighting pain point or desire (0-2.5s)", "Tangible product hero & feature proof", "Brand lockup + explicit verified CTA"],
        "shot_selection_guidance": "Lead with sharpest hero product frame; pair macro detail shots with human usage context.",
        "pacing_principles": {"target_cut_interval_s": [0.9, 2.8], "cut_triggers": ["feature_benefit_beat", "action_match_cut"]},
        "transition_logic": {"default": "match_cut_or_whip", "product_reveal": "directional_luma_wipe"},
        "motion_graphics_guidance": "Glassmorphic benefit badges, procedural 3D rim-lit reveal card, clean brand logo lockup.",
        "color_direction": {"default_lut": "lut.product_true_color_v1", "product_color_accuracy": "strict_non_distorting"},
        "typography_and_captions": {"caption_mode": "benefit_headline_plus_cta", "contrast_ratio_min": 4.5},
        "sound_design": {"dialogue_priority": "crisp_vo_lead", "sfx_accents": ["sfx.sub_impact_090s", "sfx.whoosh_clean_045s", "sfx.callout_chime_065s"], "music_ducking_db": -15, "target_lufs": -14.0},
        "appropriate_use_cases": ["E-commerce launch ads", "SaaS hero promos", "Direct-to-consumer conversion videos"],
        "avoid_conditions": ["Unverified price/discount claims", "Tinting brand merchandise colors off-SKU", "Buried CTA"],
        "resource_requirements": {"engines": ["ffmpeg", "hyperframes", "threejs", "gsap"], "max_heavy_jobs": 1},
        "example_compositions": ["comp.hf_product_reveal_v1"],
        "quality_evaluation_criteria": ["First-3-second product clarity", "Accurate brand palette & product hue", "Clean CTA legibility"]
    },
    {
        "template_id": "restaurant-food",
        "name": "Restaurant & Food",
        "category": "Brand & Growth",
        "creative_philosophy": "Maximizes sensory appetite — steam, glaze, pour motion, texture macro — while rigorously protecting natural warm food color against green/cyan contamination.",
        "storytelling_structure": ["Sizzling/pouring hero hook", "Prep & texture macro Trio", "Plating reveal & cozy venue invite"],
        "shot_selection_guidance": "Favor macro sharp focus on food motion (slice, pour, steam) over blurry empty dining room pans.",
        "pacing_principles": {"target_cut_interval_s": [1.0, 3.0], "cut_triggers": ["pour_peak", "sizzle_transient", "music_beat"]},
        "transition_logic": {"default": "hard_cut", "plate_switch": "dissolve_250ms_or_split_parallax"},
        "motion_graphics_guidance": "Restrained serif/sans dish label tags only when name is verified by user brief.",
        "color_direction": {"default_lut": "lut.restaurant_appetizing_v1", "avoid_hue_shift": "never shift yellows/reds green"},
        "typography_and_captions": {"caption_mode": "warm_clean_dish_tags"},
        "sound_design": {"dialogue_priority": "foley_and_vo_warm", "sfx_accents": ["sfx.whoosh_clean_045s"], "music_ducking_db": -12, "target_lufs": -14.0},
        "appropriate_use_cases": ["Cafe/espresso reels", "Restaurant spotlights", "Chef recipe teasers"],
        "avoid_conditions": ["Inventing menu prices/ingredients", "Desaturated cold teal grading on cooked dishes"],
        "resource_requirements": {"engines": ["ffmpeg", "hyperframes"], "max_heavy_jobs": 1},
        "example_compositions": ["comp.hf_kinetic_typography_v1"],
        "quality_evaluation_criteria": ["Natural appetizing color", "Tactile shot progression", "Readable venue badge"]
    },
    {
        "template_id": "podcast",
        "name": "Podcast",
        "category": "Knowledge & Fact",
        "creative_philosophy": "Treats vocal clarity and conversational thought integrity as sacred; cuts reinforce argument flow rather than interrupting mid-syllable.",
        "storytelling_structure": ["Provocative question or thesis clip", "Substantive exchange & reaction beat", "Distilled takeaway ending"],
        "shot_selection_guidance": "Preserve speaker eye-line headroom; only tighten silence gaps cleanly without clipping breath naturalness.",
        "pacing_principles": {"target_cut_interval_s": [2.2, 11.0], "cut_triggers": ["speaker_turn", "sentence_boundary"]},
        "transition_logic": {"default": "hard_cut", "topic_chapter": "clean_lowerthird_bump"},
        "motion_graphics_guidance": "Clean speaker attribution lower-third on first appearance plus high-readability synced word captions.",
        "color_direction": {"default_lut": "lut.educational_legible_v1", "skin_safety": "maximum"},
        "typography_and_captions": {"caption_mode": "speaker_attributed_captions", "devanagari_supported": True},
        "sound_design": {"dialogue_priority": "strict_speech_lead", "highpass_hz": 75, "music_ducking_db": -20, "target_lufs": -16.0},
        "appropriate_use_cases": ["Long-form interviews", "Creator monologue clips", "Bilingual Hindi/Hinglish/English clip extractions"],
        "avoid_conditions": ["Cutting mid-word", "Music overpowering dialogue", "Distracting 3D spins during serious dialogue"],
        "resource_requirements": {"engines": ["ffmpeg", "libass", "hyperframes"], "max_heavy_jobs": 1},
        "example_compositions": ["comp.hf_hindi_hinglish_captions_v1", "comp.hf_documentary_lowerthird_v1"],
        "quality_evaluation_criteria": ["Speech intelligibility and de-rumble", "Zero mid-syllable cuts", "Accurate subtitle synchronization"]
    },
    {
        "template_id": "personal-branding",
        "name": "Personal Branding",
        "category": "Brand & Growth",
        "creative_philosophy": "Amplifies authentic creator authority using signature consistent typography, flattering natural skin tone, and purposeful B-roll proof.",
        "storytelling_structure": ["Direct-to-camera thesis hook", "Supporting work/life B-roll proof", "Signature closing identity"],
        "shot_selection_guidance": "Cut seamlessly between A-cam speaker and B-cam environment proof while maintaining voice continuity (J/L cuts).",
        "pacing_principles": {"target_cut_interval_s": [1.5, 4.5], "cut_triggers": ["argument_pivot", "broll_illustration"]},
        "transition_logic": {"default": "clean_j_or_l_cut", "section_shift": "split_panel_parallax"},
        "motion_graphics_guidance": "Recurring brand accent color rule, clean lower-third handle badge, dynamic key-concept popups.",
        "color_direction": {"default_lut": "lut.personal_brand_warmth_v1", "skin_safety": "strict"},
        "typography_and_captions": {"caption_mode": "brand_accent_word_highlight"},
        "sound_design": {"dialogue_priority": "warm_vocal_presence", "sfx_accents": ["sfx.tactile_pop_014s"], "music_ducking_db": -16, "target_lufs": -14.0},
        "appropriate_use_cases": ["Founder authority videos", "LinkedIn/Reels thought leadership", "Creator studio logs"],
        "avoid_conditions": ["Inconsistent typography sizes", "Stock-looking fake hype captions", "Over-processed skin tones"],
        "resource_requirements": {"engines": ["ffmpeg", "hyperframes", "gsap"], "max_heavy_jobs": 1},
        "example_compositions": ["comp.hf_kinetic_typography_v1", "comp.hf_documentary_lowerthird_v1"],
        "quality_evaluation_criteria": ["Cohesive personal visual identity", "Smooth J/L-cut continuity", "Healthy skin color fidelity"]
    },
    {
        "template_id": "educational",
        "name": "Educational",
        "category": "Knowledge & Fact",
        "creative_philosophy": "Optimizes cognitive clarity: every diagram, chart, or callout arrives in sync with the concept explained and leaves clear reading time.",
        "storytelling_structure": ["Clear learning question", "Structured numbered breakdown + visual diagram", "Memorable concise recap"],
        "shot_selection_guidance": "Give visual examples and charts generous breathing space so viewers can read data before cutting away.",
        "pacing_principles": {"target_cut_interval_s": [2.2, 8.0], "cut_triggers": ["concept_step_complete", "diagram_reveal"]},
        "transition_logic": {"default": "hard_cut", "step_advance": "directional_luma_wipe"},
        "motion_graphics_guidance": "Animated D3/HyperFrames charts, step indicator pills, crisp callout chimes on key terms.",
        "color_direction": {"default_lut": "lut.educational_legible_v1", "contrast_priority": "high_readability"},
        "typography_and_captions": {"caption_mode": "key_term_callouts_plus_subtitles"},
        "sound_design": {"dialogue_priority": "articulate_narration", "sfx_accents": ["sfx.callout_chime_065s"], "music_ducking_db": -18, "target_lufs": -16.0},
        "appropriate_use_cases": ["Course explainers", "Technical walkthroughs", "Data storytelling breakdowns"],
        "avoid_conditions": ["Rushing dense numbers off screen", "Overlays colliding with UI/whiteboard content"],
        "resource_requirements": {"engines": ["ffmpeg", "hyperframes", "d3", "gsap"], "max_heavy_jobs": 1},
        "example_compositions": ["comp.hf_documentary_lowerthird_v1"],
        "quality_evaluation_criteria": ["Zero visual-explanation lag", "Generous reading hold on charts", "Clean acoustic narration"]
    },
    {
        "template_id": "documentary",
        "name": "Documentary",
        "category": "Story & Cinema",
        "creative_philosophy": "Preserves factual chronology, environment acoustics, and human dignity; never distorts reality or fabricates contributor meaning.",
        "storytelling_structure": ["Grounded real-world scene establisher", "Verified perspective & archival/observational detail", "Measured reflective synthesis"],
        "shot_selection_guidance": "Protect real ambient moments, reaction expressions, and wide contextual framing; respect timeline order.",
        "pacing_principles": {"target_cut_interval_s": [2.8, 9.0], "cut_triggers": ["narrative_breath", "l_cut_ambience_lead"]},
        "transition_logic": {"default": "hard_cut", "time_passage": "dissolve_500ms"},
        "motion_graphics_guidance": "Minimal verified contributor lower-thirds (name, role, location) plus restrained date/map anchors.",
        "color_direction": {"default_lut": "lut.documentary_neutral_archive_v1", "skin_safety": "strict"},
        "typography_and_captions": {"caption_mode": "attribution_lowerthird_and_clean_subs"},
        "sound_design": {"dialogue_priority": "voice_plus_authentic_room_tone", "bed_option": "bed.warm_ambient_600s", "music_ducking_db": -14, "target_lufs": -16.0},
        "appropriate_use_cases": ["Mini-docs", "Founder/artisan profiles", "Field journalism stories"],
        "avoid_conditions": ["Fabricating chronological events", "Viral hyper-cuts", "Stripping ambient environmental context"],
        "resource_requirements": {"engines": ["ffmpeg", "hyperframes", "libass"], "max_heavy_jobs": 1},
        "example_compositions": ["comp.hf_documentary_lowerthird_v1"],
        "quality_evaluation_criteria": ["Factual chronological coherence", "Accurate attribution formatting", "Natural acoustic continuity"]
    },
    {
        "template_id": "high-energy-motion",
        "name": "High-Energy Motion",
        "category": "Short-Form",
        "creative_philosophy": "Drives visceral kinetic velocity synced cleanly to rhythmic transients while enforcing strict photosensitive safety caps (<= 3 flashes/s).",
        "storytelling_structure": ["Rhythmic riser into beat-drop opener", "Accelerating beat-locked montage", "Hard decisive impact finale"],
        "shot_selection_guidance": "Choose crisp dynamic motion angles; discard blurry static fillers.",
        "pacing_principles": {"target_cut_interval_s": [0.4, 1.8], "cut_triggers": ["audio_onset_transient", "whip_apex"]},
        "transition_logic": {"default": "whip_pan_or_chromatic_pulse", "safety_cap": "never exceed 3 luminosity spikes per second"},
        "motion_graphics_guidance": "Three.js / PixiJS particle accents + kinetic beat-locked GSAP typography overlays.",
        "color_direction": {"default_lut": "lut.high_energy_vivid_v1", "flash_luminance_guard": "mandatory"},
        "typography_and_captions": {"caption_mode": "beat_synced_kinetic_display"},
        "sound_design": {"dialogue_priority": "transient_and_beat_forward", "sfx_accents": ["sfx.kinetic_riser_180s", "sfx.sub_impact_090s", "sfx.whoosh_clean_045s"], "music_ducking_db": -10, "target_lufs": -13.0},
        "appropriate_use_cases": ["Sports sizzle reels", "Product hype launches", "Automotive & fitness teasers"],
        "avoid_conditions": ["Unsafe strobing/flashing", "Off-beat drifts", "Soft low-sharpness frames"],
        "resource_requirements": {"engines": ["ffmpeg", "hyperframes", "threejs", "pixijs", "gsap"], "max_heavy_jobs": 1},
        "example_compositions": ["comp.hf_procedural_3d_scene_v1", "comp.hf_kinetic_typography_v1"],
        "quality_evaluation_criteria": ["Beat-to-cut precision", "Photosensitive flash safety pass", "Smooth motion continuity"]
    },
    {
        "template_id": "custom-video-generation",
        "name": "Custom Video Generation",
        "category": "Procedural",
        "creative_philosophy": "Builds deterministic programmatic storyboards from supplied footage, procedural 3D scenes, animated typography, and SVG/canvas modules — transparently disclosing when external generative video models are offline.",
        "storytelling_structure": ["Brief-defined procedural opener", "Modular media + programmatic graphics blocks", "Configured outro lockup"],
        "shot_selection_guidance": "Combine available user assets with procedural HTML/Three.js motion scenes when footage coverage is sparse.",
        "pacing_principles": {"target_cut_interval_s": [1.2, 5.0], "cut_triggers": ["storyboard_scene_boundary"]},
        "transition_logic": {"default": "shader_or_dissolve_per_brief"},
        "motion_graphics_guidance": "Full HyperFrames / Three.js / PixiJS / GSAP procedural composition pipeline under strict HTML/JS sandbox isolation.",
        "color_direction": {"default_lut": "lut.corporate_clean_studio_v1", "custom_brief_override": True},
        "typography_and_captions": {"caption_mode": "brief_specified"},
        "sound_design": {"dialogue_priority": "configurable", "sfx_accents": ["sfx.whoosh_clean_045s", "sfx.callout_chime_065s"], "target_lufs": -14.0},
        "appropriate_use_cases": ["Programmatic motion explainers", "Hybrid media + procedural 3D sequences", "Storyboard generation without local diffusion"],
        "avoid_conditions": ["Claiming AI pixel diffusion occurred when offline", "Unbounded network/file access inside compositions"],
        "resource_requirements": {"engines": ["hyperframes", "threejs", "ffmpeg"], "max_heavy_jobs": 1},
        "example_compositions": ["comp.hf_procedural_3d_scene_v1", "comp.hf_product_reveal_v1"],
        "quality_evaluation_criteria": ["Strict brief fidelity", "Deterministic frame timing", "Capability disclosure honesty"]
    },
]


NICHES = [
    ("Restaurants", ["Fine Dining", "Casual Cafe", "Street Food", "Cloud Kitchen"], "Warm appetizing authenticity and venue atmosphere", "Sizzling pour/plating hook in <=1.5s", "lut.restaurant_appetizing_v1", ["Desaturating food or adding green shadows", "Inventing unlisted menu prices"]),
    ("Food & Culinary", ["Recipe Walkthrough", "Bakery & Pastry", "Specialty Coffee", "Beverage Brand"], "Sensory texture detail and tactile preparation rhythm", "Finished hero bite or swirl reveal first", "lut.restaurant_appetizing_v1", ["Static tripod wide shots through prep", "Masking real ingredient colors"]),
    ("Healthcare", ["Clinic Intro", "Preventive Care", "Physiotherapy", "Patient Education"], "Trustworthy, calm clarity and zero exaggerated medical promises", "Direct empathetic patient question or clear benefit", "lut.corporate_clean_studio_v1", ["Alarmist graphics", "Unverified clinical claims", "Aggressive hyper-cuts"]),
    ("Dental", ["Smile Makeover", "Clinic Hygiene Tour", "Aligners & Ortho", "Patient Story"], "Clean precision, calming warmth, and natural tooth/skin fidelity", "Bright clean consultation or smile detail", "lut.personal_brand_warmth_v1", ["Over-bleaching color distortion", "Intrusive transition gimmicks"]),
    ("Fashion", ["Lookbook", "Streetwear Drop", "Atelier Craft", "Accessory Spotlight"], "Editorial rhythm, fabric texture, and intentional movement matching", "Silhouette turn or garment texture macro", "lut.fashion_soft_film_v1", ["Altering true fabric colorcasts", "Cluttered explanatory text"]),
    ("Luxury", ["Fine Jewelry", "Luxury Hospitality", "Haute Horology", "Boutique Scent"], "Restrained poise, specular lighting roll-off, unhurried confidence", "Slow moody light pass across craftsmanship", "lut.luxury_warm_editorial_v1", ["Cheap pop sound effects", "Flashy neon subtitles", "Rushed pacing"]),
    ("Fitness", ["Strength Training", "HIIT Coaching", "Transformation Story", "Supplement Brand"], "Energetic form-clear movement synced cleanly to audio cadence", "Peak rep or focused athletic start", "lut.fitness_kinetic_punch_v1", ["Unsafe strobing", "Distorting natural skin tone redness"]),
    ("Sports", ["Match Highlights", "Athlete Profile", "Training Camp", "Gear Review"], "Impact timing, score/stat clarity, and directional whip-motion", "Peak play anticipation -> decisive strike", "lut.high_energy_vivid_v1", ["Cutting before ball/action resolution"]),
    ("Real Estate", ["Luxury Villa Tour", "Urban Apartment", "Commercial Space", "Neighborhood Guide"], "Spatial orientation, steady architectural verticals, sunlit realism", "Signature view or entryway reveal", "lut.travel_golden_hour_v1", ["Jarring speed ramps during shaky pans", "Warped vertical lines"]),
    ("Automotive", ["Car Launch", "Track Review", "Detailing Craft", "Motorcycle Tour"], "Mechanical precision, clean paint reflections, engine/road sound contrast", "Headlight wake / rolling shot profile", "lut.automotive_steel_crisp_v1", ["Muddying exhaust/foley under loud generic pop music"]),
    ("Technology & SaaS", ["Product UI Demo", "Hardware Unboxing", "Developer Tool", "AI Workflow"], "Clean screen legibility, snappy zoom-to-cursor emphasis, structured clarity", "Problem friction -> crisp 2s workflow win", "lut.corporate_clean_studio_v1", ["Compressing small UI text unreadable on 9:16"]),
    ("E-Commerce", ["SKU Hero Ad", "Unboxing Experience", "Before/After Proof", "UGC Testimonial"], "Rapid problem-solution legibility and strict true-to-SKU product color", "Immediate product-in-hand benefit frame", "lut.product_true_color_v1", ["Hiding the product behind giant titles", "Unverified efficacy badges"]),
    ("Personal Branding", ["Founder Story", "Creator Insights", "Behind the Scenes", "Authority Hook"], "Conversational directness, signature visual identity, J/L-cut continuity", "Strong contrarian or earned lesson line in <2s", "lut.personal_brand_warmth_v1", ["Robotic stiff cutting", "Inconsistent font weights"]),
    ("Education", ["Concept Explainer", "Exam Prep", "Language Tips", "Science Breakdown"], "Step-by-step comprehension, diagram sync, calm clean audio", "Curiosity question or crisp visual paradox", "lut.educational_legible_v1", ["Talking over unreadable fast-disappearing slides"]),
    ("Documentary", ["Social Issue", "Artisan Profile", "Historical Retrospective", "Expedition Log"], "Chronological honesty, observational patience, contributor attribution", "Grounded ambient frame with authentic voice", "lut.documentary_neutral_archive_v1", ["Inventing dramatic causality", "Overwriting ambient soundscape"]),
    ("Travel", ["City Guide", "Boutique Hotel", "Cultural Immersion", "Road Trip"], "Sense of place, textural environmental sound, golden daylight balance", "Iconic vista or street movement entry", "lut.travel_golden_hour_v1", ["Generic indistinguishable drone Montage with zero local sound"]),
    ("Weddings", ["Highlight Film", "Pre-Wedding Story", "Reception Teaser", "Vows Edit"], "Emotional vow audio prioritization, flattering soft skin roll-off, rhythmic warmth", "Spoken vow breath over candid detail", "lut.luxury_warm_editorial_v1", ["Harsh clipped whites on dresses", "Abrupt cut off mid-vow"]),
    ("Corporate", ["Brand Overview", "Annual Recap", "Recruitment Culture", "Executive Message"], "Polished brand compliance, clean data callouts, poised pacing", "Clear mission/impact framing", "lut.corporate_clean_studio_v1", ["Over-casual slang captions", "Mismatched slide fonts"]),
    ("Podcasts", ["Founder Interview", "Solo Deep Dive", "Hindi/Hinglish Talk", "News Debate"], "Intelligent multi-speaker rhythm, pristine dialogue bus, legible subtitles", "Most insightful or debated 2.5s quote upfront", "lut.educational_legible_v1", ["Cutting speaker breath abruptly", "Overshadowing speech with SFX"]),
    ("Commercial Advertising", ["Broadcast 30s Spot", "Performance Paid Social", "Brand Manifesto", "Retail Promo"], "Tight narrative discipline, product proof, memorable sonic/visual sign-off", "Visual hook + clear category cue", "lut.natural_cinematic_v1", ["Ambiguous CTA", "Unsubstantiated comparative claims"]),
]


def main() -> None:
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)

    templates_doc = {
        "schema_version": "1.0",
        "policy_contract": "Templates are adaptive creative policies combined orthogonally with niche and aspect ratio. Do not reduce templates to fixed timeline cut presets.",
        "count": len(TEMPLATES),
        "templates": TEMPLATES,
    }
    (MANIFEST_DIR / "adaptive_templates_registry.json").write_text(
        json.dumps(templates_doc, indent=2) + "\n", encoding="utf-8"
    )

    niche_records = []
    for name, subs, audience_exp, hook, lut_id, mistakes in NICHES:
        niche_records.append({
            "niche": name,
            "sub_niches": subs,
            "audience_expectations": audience_exp,
            "creative_objectives": [f"Serve {name} viewer intent clearly", "Respect true footage evidence without fabricated claims"],
            "opening_hook_strategies": [hook],
            "recommended_color_lut": lut_id,
            "recommended_transitions": ["Motivated hard cut on action", "Restrained act-break dissolve (<=350ms)"],
            "typography_principles": ["High legibility >=4.5:1 contrast", "Protect subject eyes and key product details"],
            "sound_design": {"dialogue_lead": True, "ambience_balance": "Preserve natural texture without clipping"},
            "editing_mistakes_to_avoid": mistakes,
            "platform_considerations": {"9:16": "Avoid TikTok/Reels right-hand icon column & bottom caption bar", "16:9": "Use generous rule-of-thirds negative space for titles"},
            "professional_acceptance_criteria": ["Subject clarity within 2 s", "Zero unmotivated effects", "LUFS & peak compliance"],
            "evidence_note": "Distinguishes technical safety norms (luminance/LUFS/contrast) from editorial taste guidance; zero virality guarantees."
        })

    niche_doc = {
        "schema_version": "1.0",
        "covered_niches_count": len(niche_records),
        "extensible_unknown_niche_protocol": {
            "description": "When user enters an unlisted niche (e.g. 'Marine Robotics' or 'Classical Tabla'), derive creative direction dynamically without requiring a hardcoded niche ID.",
            "derivation_inputs": ["user_prompt_keywords", "measured_audio_speech_vs_music_ratio", "measured_motion_intensity", "brand_profile_rules", "optional_authorized_ai_research"],
            "default_safe_fallbacks": {"color_lut": "lut.natural_cinematic_v1", "caption_style": "clean_high_contrast", "loudness_target_lufs": -14.0},
            "honesty_rule": "Never claim external trend statistics without verified retrieved sources; no virality promises."
        },
        "niches": niche_records,
    }
    (MANIFEST_DIR / "niche_creative_knowledge.json").write_text(
        json.dumps(niche_doc, indent=2) + "\n", encoding="utf-8"
    )
    print(f"WROTE templates={len(TEMPLATES)} niches={len(niche_records)}")


if __name__ == "__main__":
    main()
