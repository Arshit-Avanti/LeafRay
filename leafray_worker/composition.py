"""Frame- and sample-addressed composition contract, independent of FFmpeg."""

from fractions import Fraction
import math
from math import ceil, gcd
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from .color_look import ColorLook

SAMPLE_RATE = 48_000
MAX_SECONDS = 300
MAX_FRAMES = MAX_SECONDS * 60
MAX_SAMPLES = MAX_SECONDS * SAMPLE_RATE
MAX_SOURCE_SECONDS = 1800
Identifier = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,48}$")]
AssetId = Annotated[str, Field(pattern=r"^asset-[0-9a-f]{32}$")]
Frame = Annotated[int, Field(ge=0, le=MAX_FRAMES)]
Sample = Annotated[int, Field(ge=0, le=MAX_SAMPLES)]
SourceFrame = Annotated[int, Field(ge=0, le=MAX_SOURCE_SECONDS * 60)]
SourceSample = Annotated[int, Field(ge=0, le=MAX_SOURCE_SECONDS * SAMPLE_RATE)]
Coordinate = Annotated[float, Field(ge=-2, le=3)]
Scale = Annotated[float, Field(ge=0.05, le=2)]
Angle = Annotated[float, Field(ge=-3600, le=3600)]
Unit = Annotated[float, Field(ge=0, le=1)]
Interpolation = Literal[
    "hold",
    "linear",
    "ease_in",
    "ease_out",
    "ease_in_out",
    "spring_overshoot",
    "cubic_bezier",
]
BlendMode = Literal["normal", "screen", "multiply", "overlay", "addition", "darken", "lighten"]


class CompositionModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class FrameRate(CompositionModel):
    numerator: int = Field(default=30, ge=1, le=60000)
    denominator: int = Field(default=1, ge=1, le=1001)

    @model_validator(mode="after")
    def check_rate(self):
        if not 12 <= self.value <= 60 or gcd(self.numerator, self.denominator) != 1:
            raise ValueError("Frame rate must be reduced and between 12 and 60 fps")
        return self

    @property
    def value(self) -> Fraction:
        return Fraction(self.numerator, self.denominator)


class Canvas(CompositionModel):
    width: int = Field(default=1920, ge=64, le=1920)
    height: int = Field(default=1080, ge=64, le=1920)
    frame_rate: FrameRate = Field(default_factory=FrameRate)
    background: str = Field(default="000000", pattern=r"^[0-9a-fA-F]{6}$")
    prefer_qsv: bool = True
    color_look: ColorLook | None = Field(default=None, exclude_if=lambda value: value is None)
    master_gain_db: Annotated[float, Field(ge=-12.0, le=12.0)] = Field(
        default=0.0, exclude_if=lambda value: value == 0.0
    )

    @model_validator(mode="after")
    def check_geometry(self):
        if self.width % 2 or self.height % 2 or self.width * self.height > 1920 * 1080:
            raise ValueError("Canvas requires even dimensions within Full HD pixel budget")
        return self


BezierTuple = Annotated[
    tuple[float, float, float, float],
    BeforeValidator(
        lambda v: tuple(float(x) for x in v)
        if isinstance(v, (list, tuple)) and len(v) == 4 and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in v)
        else v
    ),
]


class Keyframe(CompositionModel):
    frame: SourceFrame
    interpolation: Interpolation = "linear"
    bezier: BezierTuple | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def check_bezier(self):
        if self.bezier is not None:
            x0, y0, x1, y1 = self.bezier
            if not (0.0 <= x0 <= 1.0 and 0.0 <= x1 <= 1.0 and -1.0 <= y0 <= 2.0 and -1.0 <= y1 <= 2.0):
                raise ValueError("Cubic bezier control points out of bounds")
        return self


class PositionKey(Keyframe):
    x: Coordinate
    y: Coordinate


class ScaleKey(Keyframe):
    value: Scale


class RotationKey(Keyframe):
    value: Angle


class OpacityKey(Keyframe):
    value: Unit


class ScalarKey(Keyframe):
    value: Annotated[float, Field(ge=0.0, le=32.0)]


class SignedKey(Keyframe):
    value: Annotated[float, Field(ge=-1.0, le=1.0)]


class Animation(CompositionModel):
    position: list[PositionKey] = Field(default_factory=list, max_length=128)
    scale: list[ScaleKey] = Field(default_factory=list, max_length=128)
    rotation: list[RotationKey] = Field(default_factory=list, max_length=128)
    opacity: list[OpacityKey] = Field(default_factory=list, max_length=128)
    blur: list[ScalarKey] = Field(default_factory=list, max_length=128, exclude_if=lambda value: not value)
    exposure: list[SignedKey] = Field(default_factory=list, max_length=128, exclude_if=lambda value: not value)

    @model_validator(mode="after")
    def check_order(self):
        for keys in (self.position, self.scale, self.rotation, self.opacity, self.blur, self.exposure):
            if any(left.frame >= right.frame for left, right in zip(keys, keys[1:])):
                raise ValueError("Keyframes must have strictly increasing frame addresses")
        return self


class SourceCrop(CompositionModel):
    x: Unit = 0.0
    y: Unit = 0.0
    width: Unit = 1.0
    height: Unit = 1.0

    @model_validator(mode="after")
    def check_region(self):
        if min(self.width, self.height) < 0.01 or self.x + self.width > 1 or self.y + self.height > 1:
            raise ValueError("Crop must fit inside the oriented source")
        return self


class Transform(CompositionModel):
    x: Coordinate = 0.5
    y: Coordinate = 0.5
    box_width: Annotated[float, Field(ge=0.05, le=1)] = 1.0
    box_height: Annotated[float, Field(ge=0.05, le=1)] = 1.0
    anchor_x: Unit = 0.5
    anchor_y: Unit = 0.5
    scale: Scale = 1.0
    rotation: Angle = 0.0
    opacity: Unit = 1.0
    fit: Literal["fit", "fill", "stretch"] = "fit"
    crop: SourceCrop | None = None
    brightness: Annotated[float, Field(ge=-0.25, le=0.25)] = 0.0
    contrast: Annotated[float, Field(ge=0.85, le=1.25)] = 1.0
    saturation: Annotated[float, Field(ge=0.70, le=1.35)] = 1.0
    sharpen: Annotated[float, Field(ge=0.0, le=0.60)] = 0.0


class Graphic(CompositionModel):
    """A generated, local 2D procedural graphic source with no external path or executable expression."""
    shape: Literal[
        "rectangle",
        "ellipse",
        "vignette",
        "letterbox",
        "rounded_rect",
        "ring",
        "gradient_scrim",
        "split_divider",
        "border_frame",
    ]
    fill: str = Field(pattern=r"^[0-9a-fA-F]{6}$")
    fill2: str | None = Field(
        default=None, pattern=r"^[0-9a-fA-F]{6}$", exclude_if=lambda value: value is None
    )
    corner_radius: Unit = Field(default=0.0, exclude_if=lambda value: value == 0.0)
    thickness: Unit = Field(default=0.08, exclude_if=lambda value: value == 0.08)
    opacity2: Unit = Field(default=0.0, exclude_if=lambda value: value == 0.0)


class EffectSpec(CompositionModel):
    """Validated temporal effect or LUT stage attached to a visual clip."""
    kind: Literal[
        "lut3d",
        "color_balance",
        "halation",
        "grain",
        "chromatic_aberration",
        "vignette",
        "blur",
        "sharpen",
        "lens_distortion",
        "speed_ramp",
        "freeze_hold",
    ]
    intensity: Annotated[float, Field(ge=0.0, le=2.0)] = 0.5
    start_frame: Frame = 0
    end_frame: Frame | None = Field(default=None, exclude_if=lambda value: value is None)
    params: dict[
        Identifier,
        Annotated[float, Field(ge=-10.0, le=10.0)] | Annotated[str, Field(pattern=r"^[a-zA-Z0-9_.:/-]{1,64}$")],
    ] = Field(
        default_factory=dict, max_length=8, exclude_if=lambda value: not value
    )


class TransitionInSpec(CompositionModel):
    """Validated incoming transition between consecutive base-layer clips or clip entrance."""
    kind: Literal[
        "none",
        "fade",
        "fadeblack",
        "fadewhite",
        "wipeleft",
        "wiperight",
        "wipeup",
        "wipedown",
        "slideleft",
        "slideright",
        "smoothleft",
        "smoothright",
        "circlecrop",
        "rectcrop",
        "dissolve",
        "radial",
        "whip_pan_left",
        "whip_pan_right",
    ] = "none"
    duration_frames: Annotated[int, Field(ge=0, le=90)] = 0


class VisualClip(CompositionModel):
    clip_id: Identifier
    asset_id: AssetId | None = Field(default=None, exclude_if=lambda value: value is None)
    graphic: Graphic | None = Field(default=None, exclude_if=lambda value: value is None)
    sub_composition_id: Identifier | None = Field(default=None, exclude_if=lambda value: value is None)
    start_frame: Frame
    source_frame: SourceFrame = 0
    frame_count: Frame = Field(gt=0)
    animation_offset: int = Field(default=0, ge=-MAX_SOURCE_SECONDS * 60, le=MAX_SOURCE_SECONDS * 60)
    transform: Transform = Field(default_factory=Transform)
    animation: Animation = Field(default_factory=Animation)
    blend_mode: BlendMode = Field(default="normal", exclude_if=lambda value: value == "normal")
    effects: list[EffectSpec] = Field(default_factory=list, max_length=12, exclude_if=lambda value: not value)
    transition_in: TransitionInSpec | None = Field(default=None, exclude_if=lambda value: value is None)
    speed: Annotated[float, Field(ge=0.25, le=4.0)] = Field(default=1.0, exclude_if=lambda value: value == 1.0)

    @model_validator(mode="after")
    def check_source(self):
        active_sources = sum(
            item is not None for item in (self.asset_id, self.graphic, self.sub_composition_id)
        )
        if active_sources != 1:
            raise ValueError("Each visual clip requires exactly one asset, graphic, or sub_composition_id")
        if (self.graphic is not None or self.sub_composition_id is not None) and (
            self.source_frame or self.transform.crop is not None
        ):
            raise ValueError("Procedural graphics and nested compositions have no source range or crop")
        return self


class SubComposition(CompositionModel):
    """Reusable local nested composition resolved cleanly with cycle checks before render."""
    comp_id: Identifier
    width: int = Field(default=1920, ge=64, le=1920)
    height: int = Field(default=1080, ge=64, le=1920)
    clips: list[VisualClip] = Field(default_factory=list, min_length=1, max_length=24)

    @model_validator(mode="after")
    def check_dims(self):
        if self.width % 2 or self.height % 2 or self.width * self.height > 1920 * 1080:
            raise ValueError("SubComposition requires even dimensions within Full HD pixel budget")
        return self


class SoundClip(CompositionModel):
    clip_id: Identifier
    asset_id: AssetId
    start_sample: Sample
    source_sample: SourceSample = 0
    sample_count: Sample = Field(gt=0)
    volume: float = Field(default=1, ge=0, le=4)
    muted: bool = False
    fade_in_ms: Annotated[int, Field(ge=0, le=5000)] = Field(default=0, exclude_if=lambda value: value == 0)
    fade_out_ms: Annotated[int, Field(ge=0, le=5000)] = Field(default=0, exclude_if=lambda value: value == 0)
    bus_role: Literal["dialogue", "music", "sfx", "ambience"] = Field(
        default="dialogue", exclude_if=lambda value: value == "dialogue"
    )
    highpass_hz: Annotated[int, Field(ge=0, le=400)] = Field(default=0, exclude_if=lambda value: value == 0)
    duck_under_dialogue_db: Annotated[float, Field(ge=-18.0, le=0.0)] = Field(
        default=0.0, exclude_if=lambda value: value == 0.0
    )
    tempo: Annotated[float, Field(ge=0.5, le=2.0)] = Field(default=1.0, exclude_if=lambda value: value == 1.0)


class Layer(CompositionModel):
    track_id: Identifier
    visible: bool = True
    clips: list[VisualClip] = Field(default_factory=list, max_length=96)


class SoundTrack(CompositionModel):
    track_id: Identifier
    muted: bool = False
    clips: list[SoundClip] = Field(default_factory=list, max_length=96)


class CompositionSpec(CompositionModel):
    schema_version: Literal["2.0"] = "2.0"
    output: Canvas = Field(default_factory=Canvas)
    video_tracks: list[Layer] = Field(default_factory=list, max_length=12)
    audio_tracks: list[SoundTrack] = Field(default_factory=list, max_length=8)
    sub_compositions: dict[Identifier, SubComposition] = Field(
        default_factory=dict, max_length=16, exclude_if=lambda value: not value
    )
    metadata: dict[str, Any] = Field(default_factory=dict, exclude_if=lambda value: not value)

    @model_validator(mode="after")
    def check_structure(self):
        tracks = [*self.video_tracks, *self.audio_tracks]
        clips = [clip for track in tracks for clip in track.clips]
        if len({t.track_id for t in tracks}) != len(tracks):
            raise ValueError("Duplicate track ID")
        if len(clips) > 128 or len({c.clip_id for c in clips}) != len(clips):
            raise ValueError("Clip limit or duplicate clip ID")
        for key, sub in self.sub_compositions.items():
            if key != sub.comp_id:
                raise ValueError("SubComposition dictionary key must match comp_id")

        def _validate_sub_ref(cid: str, depth: int, visiting: set[str]) -> None:
            if cid not in self.sub_compositions:
                raise ValueError(f"Missing referenced sub_composition_id: {cid}")
            if cid in visiting or depth > 4:
                raise ValueError("SubComposition reference cycle or max depth exceeded")
            visiting.add(cid)
            for sc in self.sub_compositions[cid].clips:
                if sc.sub_composition_id is not None:
                    _validate_sub_ref(sc.sub_composition_id, depth + 1, visiting)
            visiting.remove(cid)

        for track in self.video_tracks:
            for vc in track.clips:
                if vc.sub_composition_id is not None:
                    _validate_sub_ref(vc.sub_composition_id, 1, set())
        if self.frame_count / self.output.frame_rate.value > MAX_SECONDS:
            raise ValueError("Composition exceeds maximum duration")
        return self

    def all_visual_clips(self) -> list[VisualClip]:
        out: list[VisualClip] = [c for t in self.video_tracks for c in t.clips]
        for sub in self.sub_compositions.values():
            out.extend(sub.clips)
        return out

    @property
    def frame_count(self) -> int:
        video_end = max((c.start_frame + c.frame_count for t in self.video_tracks for c in t.clips), default=0)
        audio_end = max((c.start_sample + c.sample_count for t in self.audio_tracks for c in t.clips), default=0)
        return max(video_end, ceil(audio_end * self.output.frame_rate.value / SAMPLE_RATE))

    @property
    def sample_count(self) -> int:
        return ceil(self.frame_count * SAMPLE_RATE / self.output.frame_rate.value)

    def total_duration_ms(self) -> int:
        return round(self.frame_count * 1000 / self.output.frame_rate.value)
