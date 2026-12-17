"""Validated creative programs lowered by the authoritative V2 renderer."""

from typing import Any, Literal

from pydantic import Field, model_validator

from .composition import CompositionModel, CompositionSpec, Identifier, SAMPLE_RATE


class ClipPurpose(CompositionModel):
    clip_id: Identifier
    purpose: str = Field(min_length=1, max_length=180)


class CompositionProgram(CompositionModel):
    schema_version: Literal["1.0", "2.0"] = "1.0"
    composition: CompositionSpec
    decisions: list[ClipPurpose] = Field(min_length=1, max_length=128)
    creative_concept: str | None = Field(default=None, max_length=320, exclude_if=lambda value: value is None)
    components_executed: list[dict[str, Any]] = Field(
        default_factory=list, max_length=48, exclude_if=lambda value: not value
    )
    coordinated_events: list[dict[str, Any]] = Field(
        default_factory=list, max_length=64, exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def validate_program(self):
        spec = self.composition
        pictures = [clip for track in spec.video_tracks for clip in track.clips]
        sounds = [clip for track in spec.audio_tracks for clip in track.clips]
        if not pictures or any(not t.visible and t.clips for t in spec.video_tracks):
            raise ValueError("A program requires visible picture operations")
        if (any(t.muted and t.clips for t in spec.audio_tracks)
                or any(c.muted or c.volume == 0 for c in sounds)):
            raise ValueError("Disabled audio operations cannot be submitted as a production program")
        if len(self.decisions) != len(pictures) + len(sounds) or {d.clip_id for d in self.decisions} != {
            c.clip_id for c in (*pictures, *sounds)
        }:
            raise ValueError("Every operation must have exactly one purpose")
        return self

    def asset_ids(self) -> set[str]:
        ids = {
            clip.asset_id
            for track in (*self.composition.video_tracks, *self.composition.audio_tracks)
            for clip in track.clips if clip.asset_id is not None
        }
        for sub in self.composition.sub_compositions.values():
            for clip in sub.clips:
                if clip.asset_id is not None:
                    ids.add(clip.asset_id)
        return ids

    def execution_record(self) -> dict:
        purposes = {d.clip_id: d.purpose for d in self.decisions}
        operations = []
        for track in self.composition.video_tracks:
            for clip in track.clips:
                op_name = (
                    clip.graphic.shape if clip.graphic
                    else (f"subcomp:{clip.sub_composition_id}" if clip.sub_composition_id else "visual_excerpt")
                )
                operations.append({
                    "clip_id": clip.clip_id, "track_id": track.track_id, "purpose": purposes[clip.clip_id],
                    "operation": op_name,
                    "start_frame": clip.start_frame, "frame_count": clip.frame_count,
                    "keyframes": sum(len(keys) for keys in clip.animation.model_dump().values()),
                    **({"blend_mode": clip.blend_mode} if clip.blend_mode != "normal" else {}),
                    **({"effects": [e.kind for e in clip.effects]} if clip.effects else {}),
                    **({"transition_in": clip.transition_in.kind} if clip.transition_in else {}),
                })
        for track in self.composition.audio_tracks:
            for clip in track.clips:
                operations.append({
                    "clip_id": clip.clip_id, "track_id": track.track_id, "purpose": purposes[clip.clip_id],
                    "operation": f"mix_audio:{clip.bus_role}" if clip.bus_role != "dialogue" else "mix_audio",
                    "sample_rate": SAMPLE_RATE,
                    "start_sample": clip.start_sample, "sample_count": clip.sample_count,
                })
        rec: dict[str, Any] = {"mode": "provided_program", "engine": "leafray-v2-ffmpeg", "operations": operations}
        if self.creative_concept:
            rec["creative_concept"] = self.creative_concept
        if self.components_executed:
            rec["components_executed"] = list(self.components_executed)
        if self.coordinated_events:
            rec["coordinated_events"] = list(self.coordinated_events)
        if self.composition.sub_compositions:
            rec["sub_compositions"] = sorted(self.composition.sub_compositions.keys())
        return rec


class ProductionAcceptance(CompositionModel):
    development: Literal["implemented"] = "implemented"
    functionality: Literal["validated_for_run"] = "validated_for_run"
    technical: Literal["valid_preview", "valid_production"]
    intelligence: Literal["degraded_local", "provided_program", "ai_driven"]
    creative: Literal["pending", "passed", "rejected_weak"] = "pending"
    operator_acceptance: Literal["pending_operator_review", "accepted", "rejected"] = Field(
        default="pending_operator_review"
    )
    operator_authority_retained: bool = Field(default=True)
