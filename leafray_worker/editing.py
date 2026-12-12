"""Structured edit proposals shared by local operators and future planners."""

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field, ValidationError

from .analysis_store import AnalysisStore
from .compiler import compile_render_plan
from .composition import (
    AssetId, CompositionModel, CompositionSpec, EffectSpec, Frame, Identifier, Layer, MAX_SECONDS,
    Sample, SoundClip, SoundTrack, SourceFrame, SourceSample, SubComposition, TransitionInSpec, VisualClip,
)
from .composition_render import MAX_ACTIVE_LAYERS, MAX_GRAPH_CHARS, MAX_INPUTS, MEMORY_BUDGET
from .errors import WorkerError, WorkerFailure, audit_event
from .footage import AnalysisId, TimeRange, shot_evidence_id

ShortText = Annotated[str, Field(min_length=1, max_length=240)]


class TimelineReference(CompositionModel):
    project_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,39}$")]
    timeline_id: Annotated[str, Field(pattern=r"^tl-[0-9a-f]{16}$")]
    revision: Annotated[int, Field(ge=1)]
    spec_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class FootageEvidence(CompositionModel):
    evidence_id: Identifier
    asset_id: AssetId
    start_us: Annotated[int, Field(ge=0, le=86_400_000_000)]
    end_us: Annotated[int, Field(gt=0, le=86_400_000_000)]
    summary: ShortText


class CreativeBrief(CompositionModel):
    prompt: Annotated[str, Field(min_length=1, max_length=500)]
    niche: ShortText
    sub_niche: ShortText | None = None
    template_id: Identifier | None = None
    audience: ShortText
    objective: ShortText
    platform: ShortText
    brand_constraints: list[ShortText] = Field(default_factory=list, max_length=16)


class PlanningAsset(CompositionModel):
    asset_id: AssetId
    kind: Literal["video", "audio", "image"]
    has_video: bool
    has_audio: bool
    duration_us: int


class EditingCapabilities(CompositionModel):
    operations: list[str]
    animated_properties: list[str]
    max_inputs: int = MAX_INPUTS
    max_seconds: int = MAX_SECONDS
    max_active_layers: int = MAX_ACTIVE_LAYERS
    max_graph_characters: int = MAX_GRAPH_CHARS
    memory_budget_bytes: int = MEMORY_BUDGET
    max_output_pixels: int = 1920 * 1080


class PlanningAnalysis(CompositionModel):
    analysis_id: AnalysisId
    asset_id: AssetId
    source_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    coverage: TimeRange
    engine_version: str
    limitations: list[str]


class PlanningContext(CompositionModel):
    schema_version: Literal["1.0"] = "1.0"
    timeline: TimelineReference
    current: CompositionSpec
    brief: CreativeBrief
    assets: list[PlanningAsset]
    evidence: list[FootageEvidence] = Field(default_factory=list, max_length=128)
    footage_analyses: list[PlanningAnalysis] = Field(default_factory=list, max_length=8)
    capabilities: EditingCapabilities


class SetLayer(CompositionModel):
    op: Literal["set_layer"]
    track_id: Identifier
    index: Annotated[int, Field(ge=0, lt=12)]
    visible: bool = True


class SetSoundTrack(CompositionModel):
    op: Literal["set_sound_track"]
    track_id: Identifier
    index: Annotated[int, Field(ge=0, lt=8)]
    muted: bool = False


class PutVisual(CompositionModel):
    op: Literal["put_visual"]
    track_id: Identifier
    clip: VisualClip


class PutSound(CompositionModel):
    op: Literal["put_sound"]
    track_id: Identifier
    clip: SoundClip


class RemoveClip(CompositionModel):
    op: Literal["remove_clip"]
    clip_id: Identifier


class SplitClip(CompositionModel):
    op: Literal["split_clip"]
    clip_id: Identifier
    new_clip_id: Identifier
    offset: Annotated[int, Field(gt=0, le=MAX_SECONDS * 48_000)]


class TrimVisual(CompositionModel):
    op: Literal["trim_visual"]
    clip_id: Identifier
    source_frame: SourceFrame
    frame_count: Annotated[Frame, Field(gt=0)]


class MoveVisual(CompositionModel):
    op: Literal["move_visual"]
    clip_id: Identifier
    start_frame: Frame


class TrimSound(CompositionModel):
    op: Literal["trim_sound"]
    clip_id: Identifier
    source_sample: SourceSample
    sample_count: Annotated[Sample, Field(gt=0)]


class MoveSound(CompositionModel):
    op: Literal["move_sound"]
    clip_id: Identifier
    start_sample: Sample


class SetEffects(CompositionModel):
    op: Literal["set_effects"]
    clip_id: Identifier
    effects: list[EffectSpec] = Field(default_factory=list, max_length=12)


class SetTransition(CompositionModel):
    op: Literal["set_transition"]
    clip_id: Identifier
    transition_in: TransitionInSpec | None = None


class PutSubComposition(CompositionModel):
    op: Literal["put_sub_composition"]
    sub_composition: SubComposition


class RestoreRevision(CompositionModel):
    op: Literal["restore_revision"]
    revision: Annotated[int, Field(ge=1)]


EditOperation = Annotated[
    SetLayer | SetSoundTrack | PutVisual | PutSound | RemoveClip | SplitClip | TrimVisual
    | MoveVisual | TrimSound | MoveSound | SetEffects | SetTransition | PutSubComposition | RestoreRevision,
    Field(discriminator="op"),
]
OPERATIONS = [
    "set_layer", "set_sound_track", "put_visual", "put_sound", "remove_clip", "split_clip",
    "trim_visual", "move_visual", "trim_sound", "move_sound", "set_effects", "set_transition",
    "put_sub_composition", "restore_revision",
]


class ProposalProvenance(CompositionModel):
    source: Literal["operator", "deterministic_local", "planner"]
    producer_id: Identifier
    producer_version: Identifier


class EditProposal(CompositionModel):
    schema_version: Literal["1.0"] = "1.0"
    proposal_id: Identifier
    base: TimelineReference
    provenance: ProposalProvenance
    rationale: ShortText
    evidence_ids: list[Identifier] = Field(default_factory=list, max_length=32)
    operations: list[EditOperation] = Field(min_length=1, max_length=64)


class EditDiagnostic(CompositionModel):
    code: str
    operation_index: int | None = None


class EditValidation(CompositionModel):
    schema_version: Literal["1.0"] = "1.0"
    candidate: CompositionSpec | None = None
    diagnostics: list[EditDiagnostic] = Field(default_factory=list)


def _find_clip(spec, clip_id):
    for track in [*spec.video_tracks, *spec.audio_tracks]:
        for index, clip in enumerate(track.clips):
            if clip.clip_id == clip_id:
                return track, index, clip
    raise WorkerError(WorkerFailure.NOT_FOUND)


def _edit(spec: CompositionSpec, op: EditOperation) -> None:
    if isinstance(op, PutSubComposition):
        spec.sub_compositions[op.sub_composition.comp_id] = op.sub_composition
        return
    if isinstance(op, (SetLayer, SetSoundTrack)):
        visual = isinstance(op, SetLayer)
        tracks = spec.video_tracks if visual else spec.audio_tracks
        old = next((t for t in tracks if t.track_id == op.track_id), None)
        if old is not None:
            tracks.remove(old)
        if op.index > len(tracks):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        if visual:
            tracks.insert(op.index, Layer(track_id=op.track_id, visible=op.visible, clips=old.clips if old else []))
        else:
            tracks.insert(op.index, SoundTrack(track_id=op.track_id, muted=op.muted, clips=old.clips if old else []))
        return
    if isinstance(op, (PutVisual, PutSound)):
        tracks = spec.video_tracks if isinstance(op, PutVisual) else spec.audio_tracks
        dest = next((t for t in tracks if t.track_id == op.track_id), None)
        if dest is None:
            raise WorkerError(WorkerFailure.NOT_FOUND)
        for track in tracks:
            for index, clip in enumerate(track.clips):
                if clip.clip_id == op.clip.clip_id:
                    if track is dest:
                        dest.clips[index] = op.clip
                        return
                    del track.clips[index]
                    break
        dest.clips.append(op.clip)
        return

    track, index, clip = _find_clip(spec, op.clip_id)
    if isinstance(op, RemoveClip):
        del track.clips[index]
    elif isinstance(op, SplitClip):
        count_field = "frame_count" if isinstance(clip, VisualClip) else "sample_count"
        start_field = "start_frame" if isinstance(clip, VisualClip) else "start_sample"
        source_field = "source_frame" if isinstance(clip, VisualClip) else "source_sample"
        count = getattr(clip, count_field)
        if op.offset >= count:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        changes = {
            count_field: count - op.offset,
            start_field: getattr(clip, start_field) + op.offset,
            source_field: getattr(clip, source_field) + op.offset,
            "clip_id": op.new_clip_id,
        }
        if isinstance(clip, VisualClip):
            changes["animation_offset"] = clip.animation_offset + op.offset
            if clip.graphic is not None:
                changes["source_frame"] = 0
        track.clips[index:index + 1] = [
            clip.model_copy(update={count_field: op.offset}), clip.model_copy(update=changes),
        ]
    elif isinstance(op, TrimVisual) and isinstance(clip, VisualClip):
        track.clips[index] = clip.model_copy(update={
            "source_frame": op.source_frame if clip.graphic is None else 0, "frame_count": op.frame_count,
            "animation_offset": clip.animation_offset + op.source_frame - clip.source_frame,
        })
    elif isinstance(op, MoveVisual) and isinstance(clip, VisualClip):
        track.clips[index] = clip.model_copy(update={"start_frame": op.start_frame})
    elif isinstance(op, TrimSound) and isinstance(clip, SoundClip):
        track.clips[index] = clip.model_copy(update={"source_sample": op.source_sample, "sample_count": op.sample_count})
    elif isinstance(op, MoveSound) and isinstance(clip, SoundClip):
        track.clips[index] = clip.model_copy(update={"start_sample": op.start_sample})
    elif isinstance(op, SetEffects) and isinstance(clip, VisualClip):
        track.clips[index] = clip.model_copy(update={"effects": op.effects})
    elif isinstance(op, SetTransition) and isinstance(clip, VisualClip):
        track.clips[index] = clip.model_copy(update={"transition_in": op.transition_in})
    else:
        raise WorkerError(WorkerFailure.INVALID_INPUT)


class EditService:
    def __init__(self, timelines, permissions):
        self.timelines = timelines
        self.permissions = permissions

    def context(self, reference: TimelineReference, brief: CreativeBrief, evidence=(), *, grant_id, token,
                analysis_ids=()):
        ref = TimelineReference.model_validate(reference)
        with self.timelines.db.read_connection() as conn:
            self._authorize(conn, ref, grant_id, token, "project:read")
            tl = self._base(conn, ref, historical=True)
            rows = conn.execute(
                "SELECT * FROM media_assets WHERE project_id=? ORDER BY asset_id", (ref.project_id,),
            )
            assets = [
                PlanningAsset(asset_id=r["asset_id"], kind=r["asset_kind"], has_video=bool(r["has_video"]),
                              has_audio=bool(r["has_audio"]), duration_us=round(r["duration_seconds"] * 1_000_000))
                for r in rows
            ]
            checked, analyses = self._planning_evidence(conn, ref.project_id, evidence, analysis_ids)
        by_id = {asset.asset_id: asset for asset in assets}
        if any(item.asset_id not in by_id or item.end_us > by_id[item.asset_id].duration_us
               for item in checked):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        try:
            return PlanningContext(
                timeline=ref, current=CompositionSpec.model_validate(tl["spec"]), brief=brief, assets=assets,
                evidence=checked, footage_analyses=analyses, capabilities=EditingCapabilities(
                    operations=OPERATIONS, animated_properties=["position", "scale", "rotation", "opacity", "blur", "exposure"],
                ),
            )
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None

    def _authorize(self, conn, ref, grant_id, token, scope):
        return self.permissions.authorize_in_conn(
            conn, grant_id=grant_id, token=token, project_id=ref.project_id, required_scope=scope,
        )

    def _base(self, conn, ref, *, historical=False):
        tl = self.timelines.get_in_conn(conn, ref.project_id, ref.timeline_id, ref.revision if historical else None)
        if tl["revision"] != ref.revision or tl["spec_sha256"] != ref.spec_sha256:
            raise WorkerError(WorkerFailure.REVISION_CONFLICT)
        return tl

    @staticmethod
    def _read_evidence(evidence):
        if not isinstance(evidence, (list, tuple)) or len(evidence) > 128:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        try:
            items = [FootageEvidence.model_validate(item) for item in evidence]
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        if (len({item.evidence_id for item in items}) != len(items)
                or any(item.start_us >= item.end_us for item in items)):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        return items

    def _planning_evidence(self, conn, project_id, evidence, analysis_ids):
        items = self._read_evidence(evidence)
        if not isinstance(analysis_ids, (tuple, list)) or len(analysis_ids) > 8 or any(
            not isinstance(value, str) for value in analysis_ids
        ) or len(set(analysis_ids)) != len(analysis_ids):
            raise WorkerError(WorkerFailure.INVALID_INPUT)

        references = []
        candidates = []
        for analysis_id in analysis_ids:
            report = AnalysisStore.get_in_conn(conn, project_id, analysis_id)
            row = conn.execute("SELECT duration_seconds FROM media_assets WHERE project_id=? AND asset_id=?",
                               (project_id, report.asset_id)).fetchone()
            edit_end = round(row["duration_seconds"] * 1_000_000) if row else 0
            references.append(PlanningAnalysis(
                analysis_id=analysis_id, asset_id=report.asset_id, source_sha256=report.source_sha256,
                coverage=report.coverage, engine_version=report.engine_version, limitations=report.limitations,
            ))
            if report.visual and report.asset_duration_us > 1:
                for shot in report.visual.shots:
                    end = min(shot.end_us, edit_end)
                    if shot.start_us >= end:
                        continue
                    q, m = shot.quality, shot.motion
                    summary = (f"Shot {shot.index + 1}. Sampled pixel change {m.normalized_pixel_change:.3f}. "
                               f"Dark pixels {q.dark_fraction:.0%}, bright pixels {q.bright_fraction:.0%}. "
                               f"Laplacian spread {q.sharpness_laplacian:.1f}. "
                               f"Representative PTS {shot.representative.pts_us} us.")
                    candidates.append(FootageEvidence(
                        evidence_id=shot_evidence_id(analysis_id, shot.index), asset_id=report.asset_id,
                        start_us=shot.start_us, end_us=end, summary=summary,
                    ))
            elif report.audio.analyzed_samples_per_channel and report.coverage.start_us < edit_end:
                candidates.append(FootageEvidence(
                    evidence_id=shot_evidence_id(analysis_id, 0), asset_id=report.asset_id,
                    start_us=report.coverage.start_us, end_us=min(report.coverage.end_us, edit_end),
                    summary=f"Audio RMS {report.audio.rms_dbfs:.1f} dBFS, peak {report.audio.peak_dbfs:.1f} dBFS.",
                ))
        available = 128 - len(items)
        if len(candidates) > available:
            candidates = [candidates[i * len(candidates) // available] for i in range(available)]
        return self._read_evidence([*items, *candidates]), references

    def _candidate(self, conn, proposal, evidence):
        try:
            ref = proposal.base
            tl = self._base(conn, ref)
            spec = CompositionSpec.model_validate(tl["spec"])
            items = self._read_evidence(evidence)
            if not set(proposal.evidence_ids).issubset(item.evidence_id for item in items):
                raise WorkerError(WorkerFailure.INVALID_INPUT)
        except (WorkerError, ValidationError) as exc:
            return EditValidation(diagnostics=[EditDiagnostic(code=_code(exc))])
        for index, op in enumerate(proposal.operations):
            try:
                if isinstance(op, RestoreRevision):
                    if len(proposal.operations) != 1 or op.revision >= ref.revision:
                        raise WorkerError(WorkerFailure.INVALID_INPUT)
                    old = self.timelines.get_in_conn(conn, ref.project_id, ref.timeline_id, op.revision)
                    spec = CompositionSpec.model_validate(old["spec"])
                else:
                    _edit(spec, op)
                spec = CompositionSpec.model_validate(spec.model_dump())
            except (WorkerError, ValidationError) as exc:
                return EditValidation(diagnostics=[EditDiagnostic(code=_code(exc), operation_index=index)])
        try:
            self.timelines._validate_assets_in_conn(conn, ref.project_id, spec)
            rows = {
                row["asset_id"]: dict(row) | {"import_path": row["relative_path"] or row["asset_id"]}
                for row in conn.execute("SELECT * FROM media_assets WHERE project_id=?", (ref.project_id,))
            }
            if any(item.asset_id not in rows
                   or item.end_us > round(rows[item.asset_id]["duration_seconds"] * 1_000_000)
                   for item in items):
                raise WorkerError(WorkerFailure.INVALID_INPUT)
            if spec.frame_count:
                compile_render_plan(spec, rows, mode="final", encoder="libx264")
        except WorkerError as exc:
            return EditValidation(diagnostics=[EditDiagnostic(code=exc.failure.name)])
        return EditValidation(candidate=spec)

    def validate(self, proposal, *, grant_id, token, evidence=(), analysis_ids=()):
        try:
            checked = EditProposal.model_validate(proposal)
        except ValidationError:
            return EditValidation(diagnostics=[EditDiagnostic(code="INVALID_INPUT")])
        with self.timelines.db.read_connection() as conn:
            self._authorize(conn, checked.base, grant_id, token, "project:read")
            try:
                items, _ = self._planning_evidence(conn, checked.base.project_id, evidence, analysis_ids)
            except WorkerError as exc:
                return EditValidation(diagnostics=[EditDiagnostic(code=exc.failure.name)])
            return self._candidate(conn, checked, items)

    def apply(self, proposal, *, grant_id, token, evidence=(), analysis_ids=()):
        try:
            checked = EditProposal.model_validate(proposal)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        ref = checked.base
        with self.timelines.db.write_transaction() as conn:
            actor = self._authorize(conn, ref, grant_id, token, "timeline:edit")
            evidence, _ = self._planning_evidence(conn, ref.project_id, evidence, analysis_ids)
            payload = {
                "proposal": checked.model_dump(mode="json"),
                "evidence": [item.model_dump(mode="json") for item in sorted(evidence, key=lambda item: item.evidence_id)],
            }
            digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            prior = conn.execute(
                "SELECT p.* FROM timeline_proposals p JOIN timelines t USING(timeline_id) "
                "WHERE t.project_id=? AND p.timeline_id=? AND p.proposal_id=?",
                (ref.project_id, ref.timeline_id, checked.proposal_id),
            ).fetchone()
            if prior is not None:
                if prior["request_sha256"] != digest:
                    raise WorkerError(WorkerFailure.IDEMPOTENCY_CONFLICT)
                return self.timelines.get_in_conn(conn, ref.project_id, ref.timeline_id, prior["revision"])
            result = self._candidate(conn, checked, evidence)
            if result.candidate is None:
                raise WorkerError(WorkerFailure[result.diagnostics[0].code])
            revision = self.timelines.update_in_conn(
                conn, ref.project_id, ref.timeline_id, ref.revision, result.candidate,
                f"Proposal {checked.proposal_id}", actor,
            )
            conn.execute(
                "INSERT INTO timeline_proposals VALUES (?,?,?,?,?)",
                (ref.timeline_id, checked.proposal_id, digest, checked.provenance.model_dump_json(), revision["revision"]),
            )
        audit_event("timeline_proposal_applied")
        return revision


def _code(exc):
    return exc.failure.name if isinstance(exc, WorkerError) else "INVALID_INPUT"
