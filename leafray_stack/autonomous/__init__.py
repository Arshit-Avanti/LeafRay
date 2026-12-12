"""LeafRay Autonomous Production Engine Package (zero-cost multi-engine & AI orchestration).

Designed for clean integration with LeafRay Desktop (`leafray_desktop`) and future
Codex `leafray_worker` adoption without duplicating worker security/persistence boundaries.
"""

from .ai_provider import (
    GEMINI_PERMITTED_MODEL,
    AIProviderConfig,
    AIProviderHub,
    AIProviderResult,
    read_gemini_credential,
)
from .composition_engine import (
    CompositionProgram,
    CompositionRenderResult,
    KineticElement,
    LayerKeyframe,
    render_programmable_element,
    run_gl_transition_clip,
)
from .creative_programmer import (
    CreativeArtifactResult,
    CreativeAuthorSpec,
    author_and_verify_component,
    validate_generated_glsl,
    validate_generated_html_js,
    validate_generated_wgsl,
)
from .custom_capability import (
    CustomKineticSpec,
    CustomOpticalSpec,
    execute_custom_authored,
    execute_custom_kinetic,
    execute_custom_optical,
)
from .evaluator import EvaluationReport, compare_candidates_editorial, evaluate_rendered_video
from .footage_intelligence import ClipIntelligence, FootageIntelligenceReport, analyze_project_footage
from .multi_engine_executor import ExecutionArtifacts, execute_autonomous_plan
from .pipeline import AutonomousPipelineResult, run_autonomous_production
from .research_director import (
    AudioDirection,
    AutonomousProductionPlan,
    ColorDirection,
    MotionGraphicDecision,
    ShotPlan,
    plan_creative_production,
)
from .resource_catalog import FontResource, LicensedAudioResource, LutResource, ResourceCatalog

__all__ = [
    "AIProviderConfig",
    "AIProviderHub",
    "AIProviderResult",
    "AudioDirection",
    "AutonomousPipelineResult",
    "AutonomousProductionPlan",
    "ClipIntelligence",
    "ColorDirection",
    "CompositionProgram",
    "CompositionRenderResult",
    "CreativeArtifactResult",
    "CreativeAuthorSpec",
    "CustomKineticSpec",
    "CustomOpticalSpec",
    "EvaluationReport",
    "ExecutionArtifacts",
    "FontResource",
    "FootageIntelligenceReport",
    "GEMINI_PERMITTED_MODEL",
    "KineticElement",
    "LayerKeyframe",
    "LicensedAudioResource",
    "LutResource",
    "MotionGraphicDecision",
    "ResourceCatalog",
    "ShotPlan",
    "analyze_project_footage",
    "author_and_verify_component",
    "compare_candidates_editorial",
    "evaluate_rendered_video",
    "execute_autonomous_plan",
    "execute_custom_authored",
    "execute_custom_kinetic",
    "execute_custom_optical",
    "plan_creative_production",
    "read_gemini_credential",
    "render_programmable_element",
    "run_autonomous_production",
    "run_gl_transition_clip",
    "validate_generated_glsl",
    "validate_generated_html_js",
    "validate_generated_wgsl",
]
