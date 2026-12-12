"""Multilingual caption timing builder, Devanagari/Latin font coverage audit, and ASS/SRT/VTT exporter."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from fontTools.ttLib import TTFont
import pysubs2


DEFAULT_DEVANAGARI_FONT_PATH = Path(r"C:\Windows\Fonts\Nirmala.ttc")
ASSETS_TYPO_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class WordCue:
    text: str
    start_ms: int
    end_ms: int
    speaker: str = "Host"
    emphasis: bool = False


def verify_font_coverage(text: str, font_path: Path = DEFAULT_DEVANAGARI_FONT_PATH) -> dict:
    """Verify every printable non-whitespace codepoint in text is present in the font cmap."""
    if not font_path.exists():
        return {"ok": False, "font": str(font_path), "missing_codepoints": ["FONT_MISSING"]}
    ttf = TTFont(str(font_path), fontNumber=0)
    cmap = ttf.getBestCmap() or {}
    missing = []
    for ch in text:
        if ch.isspace():
            continue
        if ord(ch) not in cmap:
            missing.append(f"U+{ord(ch):04X} ({ch})")
    ttf.close()
    return {"ok": len(missing) == 0, "font": font_path.name, "missing_codepoints": missing}


def sanitize_word_cues(cues: Iterable[WordCue], *, min_duration_ms: int = 180) -> list[WordCue]:
    """Enforce strictly monotonic non-overlapping caption slots."""
    ordered = sorted(cues, key=lambda c: (c.start_ms, c.end_ms))
    clean: list[WordCue] = []
    cursor = 0
    for cue in ordered:
        start = max(cue.start_ms, cursor)
        end = max(cue.end_ms, start + min_duration_ms)
        text = cue.text.strip()
        if not text:
            continue
        clean.append(WordCue(text=text, start_ms=start, end_ms=end, speaker=cue.speaker, emphasis=cue.emphasis))
        cursor = end
    return clean


def build_ass_karaoke(
    cues: list[WordCue],
    *,
    play_res_x: int = 1080,
    play_res_y: int = 1920,
    font_name: str = "Nirmala UI",
    font_size: int = 64,
    margin_v: int = 380,
    accent_bgr: str = "&H00F09B1D&",
) -> pysubs2.SSAFile:
    """Create readable ASS script with safe-margin placement and karaoke highlight timing."""
    subs = pysubs2.SSAFile()
    subs.info["Title"] = "LeafRay Bilingual Captions"
    subs.info["PlayResX"] = str(play_res_x)
    subs.info["PlayResY"] = str(play_res_y)
    subs.info["WrapStyle"] = "2"

    style = pysubs2.SSAStyle(
        fontname=font_name,
        fontsize=font_size,
        bold=True,
        primarycolor=pysubs2.Color(255, 255, 255, 0),
        secondarycolor=pysubs2.Color(29, 155, 240, 0),
        outlinecolor=pysubs2.Color(12, 18, 30, 10),
        backcolor=pysubs2.Color(12, 18, 30, 120),
        borderstyle=3,
        outline=14,
        shadow=0,
        alignment=2,
        marginl=96,
        marginr=96,
        marginv=margin_v,
    )
    subs.styles["LeafRayPill"] = style

    # Group into 3-word readable phrases so Devanagari matras never cramp
    clean = sanitize_word_cues(cues)
    for i in range(0, len(clean), 3):
        chunk = clean[i : i + 3]
        seg_start = chunk[0].start_ms
        seg_end = chunk[-1].end_ms
        parts = []
        for w in chunk:
            cs = max(1, (w.end_ms - w.start_ms) // 10)
            if w.emphasis:
                parts.append(f"{{\\kf{cs}\\c{accent_bgr}}}{w.text}{{\\c&H00FFFFFF&}}")
            else:
                parts.append(f"{{\\kf{cs}}}{w.text}")
        ev = pysubs2.SSAEvent(start=seg_start, end=seg_end, style="LeafRayPill", text=" ".join(parts))
        subs.events.append(ev)
    return subs


def main() -> None:
    sample_cues = [
        WordCue("AI", 200, 520, emphasis=True),
        WordCue("ऑटो", 520, 880),
        WordCue("डायरेक्टर", 880, 1380, emphasis=True),
        WordCue("—", 1380, 1560),
        WordCue("हर", 1560, 1840),
        WordCue("फ़्रेम", 1840, 2260, emphasis=True),
        WordCue("बनाए", 2260, 2660),
        WordCue("शानदार,", 2660, 3150, emphasis=True),
        WordCue("clean", 3150, 3480),
        WordCue("aur", 3480, 3720),
        WordCue("studio-ready.", 3720, 4200, emphasis=True),
    ]
    full_text = " ".join(c.text for c in sample_cues)
    cov = verify_font_coverage(full_text)
    subs = build_ass_karaoke(sample_cues)

    ass_path = ASSETS_TYPO_DIR / "sample_bilingual_hindi_hinglish.ass"
    srt_path = ASSETS_TYPO_DIR / "sample_bilingual_hindi_hinglish.srt"
    vtt_path = ASSETS_TYPO_DIR / "sample_bilingual_hindi_hinglish.vtt"
    meta_path = ASSETS_TYPO_DIR / "typography_verification.json"

    subs.save(str(ass_path), format_="ass")
    subs.save(str(srt_path), format_="srt")
    subs.save(str(vtt_path), format_="vtt")
    meta_path.write_text(
        json.dumps({"font_coverage": cov, "events": len(subs.events), "sample_line": full_text}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"TYPOGRAPHY OK cov={cov['ok']} events={len(subs.events)}")


if __name__ == "__main__":
    main()
