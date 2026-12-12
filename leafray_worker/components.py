"""Worker-side production component contracts for reviewed runtimes and assets."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .color_look import LUT_CATALOG, LUT_SHA256, RESTAURANT_LOOK
from .effects import CAPABILITIES
from .errors import WorkerError, WorkerFailure
from .local_files import DATA_ROOT

AG02_RENDER_ROOT = Path(r"D:\LeafRayData\ag02\renders")


class ReviewedOverlay(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    component_id: str
    file_name: Literal["hf_documentary_lowerthird_alpha.webm"]
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    producer: Literal["hyperframes"]
    producer_version: Literal["0.10.23"]
    checkpoint: Literal["8c0435a"]
    engine: Literal["ffmpeg-vp9-alpha"] = "ffmpeg-vp9-alpha"
    output_contract: Literal["vp9-webm-alpha"] = "vp9-webm-alpha"


DOCUMENTARY_OVERLAY = ReviewedOverlay(
    component_id="ag02.fixture.documentary-alpha.v1",
    file_name="hf_documentary_lowerthird_alpha.webm",
    sha256="f58be042983d532d73ea3d595e4b72969b3d358a46e598082cc71097ad9415cc",
    producer="hyperframes", producer_version="0.10.23", checkpoint="8c0435a",
)


def component_catalog() -> dict:
    """Expose implementations and the status of the separate composition runtime."""
    capabilities = {
        "video.exposure": ["cap.ccac.exposure_lift_reduce_bounded"],
        "video.dissolve": ["cap.at.cross_dissolve_standard"],
        "video.intro_accent": ["cap.veac.brand_intro_accent_bar"],
        "audio.finish": ["cap.apas.audio_dynamics_compressor"],
    }
    ffmpeg = [
        {"component_id": item.capability_id, "engine": "ffmpeg", "runtime_version": "9.1",
         "capability_ids": capabilities[item.capability_id],
         "parameters": item.parameter_contract, "preview": True, "keyframes": item.keyframe_support,
         "media_kind": item.media_kind, "test_contract": item.validation}
        for item in CAPABILITIES
    ]
    return {
        "schema_version": 1,
        "ffmpeg_components": ffmpeg + [{
            "component_id": "audio.preview_mastering.v1", "engine": "ffmpeg-ebur128",
            "runtime_version": "9.1", "capability_ids": ["cap.apas.audio_loudnorm_ebur128"],
            "parameters": "Preview integrated loudness, true peak, target and bounded gain",
            "scope": "Constant gain after preview measurement and final QC",
        }],
        "reviewed_overlays": [{
            **DOCUMENTARY_OVERLAY.model_dump(mode="json"),
            "capability_ids": ["cap.veac.overlay_alpha_webm_vp9"],
            "scope": "technical_test_fixture",
            "parameters": "Timeline placement, in/out range and scale",
            "frame_timing": "Imported source clock with timeline CFR output",
            "aspects": ["9:16", "16:9"], "preview": True, "keyframes": False,
            "licensing": "AG-02 records Apache-2.0 for HyperFrames and separate asset licenses",
            "security": "Hash-pinned import, inherited file handles, AppContainer decode, no script execution",
            "failure_behavior": "Reject missing, changed or invalid media",
        }],
        "color_looks": [
            {
                "component_id": look_id,
                "engine": "ffmpeg-haldclut",
                "runtime_version": "9.1",
                "capability_ids": (
                    ["cap.ccac.lut_restaurant_appetizing"]
                    if look_id == RESTAURANT_LOOK
                    else ["cap.veac.lut_3d_trilinear_grade", "cap.ccac.lut_cube_sha256_verify"]
                ),
                "source_file": fname,
                "source_sha256": sha,
                "licensing": "CC0-1.0 per AG-02",
                "input": "Tagged limited-range Rec.709 video",
                "output": "Tagged limited-range Rec.709 video",
                "execution": "Validated RGB table passed as an inherited file handle",
            }
            for look_id, (fname, sha) in LUT_CATALOG.items()
        ],
        "composition_program": {
            "engine": "leafray-v2-ffmpeg", "schema_command": "production-program-schema",
            "entry_point": "produce --program", "scope": "operator_supplied_typed_program",
            "operations": ["visual_excerpt", "mix_audio", "rectangle", "ellipse", "vignette", "letterbox"],
            "animation": ["position", "scale", "rotation", "opacity"],
            "runtime": "AppContainer", "raw_code": False,
        },
        "external_renderers": [
            {
                "engine": "hyperframes",
                "runtime_version": "0.10.23",
                "state": "installed_external",
                "execution": "cli_lint_verified_isolated_cdp_used_for_motion",
            },
            {
                "engine": "leafray.autonomous_bridge",
                "policy": "ai-autonomous-5",
                "state": "integrated_worker_bridge",
                "execution": "Three.js + GSAP + WebGL2 gl-transitions + Vulkan wgpu WGSL + 13 CC0 LUTs + OpenCV + PySceneDetect + librosa + pyloudnorm -> AppContainer FFmpeg",
            },
        ],
    }


async def import_reviewed_overlay(media_store, project_id: str, component_id: str) -> dict:
    if component_id != DOCUMENTARY_OVERLAY.component_id:
        raise WorkerError(WorkerFailure.NOT_FOUND)
    if not media_store.project(project_id).is_relative_to(DATA_ROOT / "temp"):
        raise WorkerError(WorkerFailure.DENIED)
    manifest = DOCUMENTARY_OVERLAY
    return await media_store.import_file(
        project_id, AG02_RENDER_ROOT / manifest.file_name, expected_sha256=manifest.sha256,
    )
