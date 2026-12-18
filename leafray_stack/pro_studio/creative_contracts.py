"""Version 1 shared creative choices and timeline cues. Empty payloads preserve legacy behavior."""

from dataclasses import asdict, dataclass, field
from math import isfinite
from typing import Literal, Optional, ClassVar, get_args, get_origin, get_type_hints

CONTRACT_VERSION = 1


@dataclass
class CreativeChoices:
    schema_version: ClassVar[int] = CONTRACT_VERSION
    meme_mode: Literal["off", "subtle", "creator_viral", "user_vault_only"] = "off"
    meme_sources: list[Literal["builtin_safe", "public_memes", "user_vault"]] = field(default_factory=list)
    meme_style: Literal["global", "indian_desi", "gaming_sports", "reaction_only"] = "global"
    sfx_pack: Literal["off", "editorial", "creator_meme", "cinematic"] = "editorial"
    sfx_intensity: Literal["low", "medium", "high"] = "medium"
    music_bed_mode: Literal["auto_cc0", "off", "custom"] = "auto_cc0"
    custom_music_path: Optional[str] = None
    allow_non_commercial_memes: bool = False
    original_audio_pct: Optional[int] = None
    end_card_mode: Literal["auto", "off", "on"] = "auto"

    def __post_init__(self):
        for name, hint in get_type_hints(type(self)).items():
            if get_origin(hint) is Literal and getattr(self, name) not in get_args(hint):
                raise ValueError(f"Invalid {name}")
        if not isinstance(self.meme_sources, list) or any(source not in
                ("builtin_safe", "public_memes", "user_vault") for source in self.meme_sources):
            raise ValueError("Invalid meme_sources")
        if self.custom_music_path is not None and not isinstance(self.custom_music_path, str):
            raise ValueError("Invalid custom_music_path")
        if self.music_bed_mode == "custom" and not self.custom_music_path:
            raise ValueError("Custom music requires a path")
        if self.original_audio_pct is not None and (type(self.original_audio_pct) is not int or not 0 <= self.original_audio_pct <= 100):
            raise ValueError("Invalid original_audio_pct")
        if type(self.allow_non_commercial_memes) is not bool:
            raise ValueError("Invalid allow_non_commercial_memes")

    def to_dict(self):
        return asdict(self)


@dataclass
class AudioEvent:
    schema_version: ClassVar[int] = CONTRACT_VERSION
    event_id: str
    time_sec: float
    duration_sec: float
    category: str
    asset_id: str
    gain_db: float
    duck_dialogue: bool
    trigger_reason: str

    def __post_init__(self):
        if not all(isinstance(value, str) and value for value in
                   (self.event_id, self.category, self.asset_id, self.trigger_reason)):
            raise ValueError("Audio event IDs and reasons must be nonempty strings")
        if type(self.duck_dialogue) is not bool:
            raise ValueError("Invalid duck_dialogue")
        if not all(isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)
                   for value in (self.time_sec, self.duration_sec, self.gain_db)):
            raise ValueError("Audio event numbers must be finite")
        if self.time_sec < 0 or self.duration_sec <= 0:
            raise ValueError("Invalid audio event interval")

    def to_dict(self):
        return asdict(self)


@dataclass
class MemeInsert:
    schema_version: ClassVar[int] = CONTRACT_VERSION
    insert_id: str
    mode: Literal["green_screen", "cutaway", "freeze_zoom", "top_bar_caption"]
    start_sec: float
    duration_sec: float
    asset_path: str = ""
    caption_text: str = ""
    position: tuple[float, float] = (0.5, 0.5)
    scale: float = 1.0
    chromakey_hex: str = "#00ff00"
    sfx_asset_id: Optional[str] = None
    license_tier: Literal["COMMERCIAL_SAFE", "CREATOR_MEME"] = "COMMERCIAL_SAFE"

    def __post_init__(self):
        import re
        if not isinstance(self.insert_id, str) or not self.insert_id:
            raise ValueError("Invalid insert ID")
        if not isinstance(self.asset_path, str) or not isinstance(self.caption_text, str):
            raise ValueError("Invalid meme text or asset path")
        if self.mode in ("green_screen", "cutaway") and not self.asset_path:
            raise ValueError("Meme media path is required")
        if self.sfx_asset_id is not None and not isinstance(self.sfx_asset_id, str):
            raise ValueError("Invalid SFX asset ID")
        if self.mode not in ("green_screen", "cutaway", "freeze_zoom", "top_bar_caption"):
            raise ValueError("Invalid meme mode")
        if self.license_tier not in ("COMMERCIAL_SAFE", "CREATOR_MEME"):
            raise ValueError("Invalid license tier")
        if not all(isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)
                   for value in (self.start_sec, self.duration_sec, self.scale)):
            raise ValueError("Meme numbers must be finite")
        if self.start_sec < 0 or self.duration_sec <= 0 or not 0 < self.scale <= 4:
            raise ValueError("Invalid meme interval or scale")
        if not isinstance(self.position, (tuple, list)) or len(self.position) != 2 or not all(
            isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1
            for value in self.position
        ):
            raise ValueError("Invalid meme position")
        self.position = tuple(self.position)
        if not isinstance(self.chromakey_hex, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", self.chromakey_hex):
            raise ValueError("Invalid chromakey color")

    def to_dict(self):
        return asdict(self)
