"""Validated creative programs lowered by the authoritative V2 renderer."""

from typing import Literal

from pydantic import Field, model_validator

from .composition import CompositionModel, CompositionSpec, Identifier, SAMPLE_RATE


class ClipPurpose(CompositionModel):
    clip_id: Identifier
    purpose: str = Field(min_length=1, max_length=180)


class CompositionProgram(CompositionModel):
    schema_version: Literal["1.0"] = "1.0"
    composition: CompositionSpec
    decisions: list[ClipPurpose] = Field(min_length=1, max_length=48)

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
        return {
            clip.asset_id
            for track in (*self.composition.video_tracks, *self.composition.audio_tracks)
            for clip in track.clips if clip.asset_id is not None
        }

    def execution_record(self) -> dict:
        purposes = {d.clip_id: d.purpose for d in self.decisions}
        operations = []
        for track in self.composition.video_tracks:
            for clip in track.clips:
                operations.append({
                    "clip_id": clip.clip_id, "track_id": track.track_id, "purpose": purposes[clip.clip_id],
                    "operation": clip.graphic.shape if clip.graphic else "visual_excerpt",
                    "start_frame": clip.start_frame, "frame_count": clip.frame_count,
                    "keyframes": sum(len(keys) for keys in clip.animation.model_dump().values()),
                })
        for track in self.composition.audio_tracks:
            for clip in track.clips:
                operations.append({
                    "clip_id": clip.clip_id, "track_id": track.track_id, "purpose": purposes[clip.clip_id],
                    "operation": "mix_audio", "sample_rate": SAMPLE_RATE,
                    "start_sample": clip.start_sample, "sample_count": clip.sample_count,
                })
        return {"mode": "provided_program", "engine": "leafray-v2-ffmpeg", "operations": operations}


class ProductionAcceptance(CompositionModel):
    development: Literal["implemented"] = "implemented"
    functionality: Literal["validated_for_run"] = "validated_for_run"
    technical: Literal["valid_preview", "valid_production"]
    intelligence: Literal["degraded_local", "provided_program", "ai_driven"]
    creative: Literal["pending", "passed"] = "pending"
