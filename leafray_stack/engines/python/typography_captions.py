"""Area G: Multilingual typography, ASS/SRT/VTT captions, Devanagari validation & HyperFrames cue export."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont
import pysubs2

try:
    from ...creative_assets.typography.caption_engine import (
        DEFAULT_DEVANAGARI_FONT_PATH,
        WordCue,
        build_ass_karaoke,
        sanitize_word_cues,
        verify_font_coverage,
    )
except ImportError:  # pragma: no cover - direct leafray_stack sys.path execution
    from creative_assets.typography.caption_engine import (
        DEFAULT_DEVANAGARI_FONT_PATH,
        WordCue,
        build_ass_karaoke,
        sanitize_word_cues,
        verify_font_coverage,
    )


def check_text_overflow_and_lines(text: str, *, max_chars_per_line: int = 34, max_lines: int = 2) -> dict[str, Any]:
    """Validate caption wrap budget without clipping words or Indic matras."""
    words = text.strip().split()
    lines: list[str] = []
    curr = ""
    for w in words:
        cand = f"{curr} {w}".strip()
        if len(cand) <= max_chars_per_line or not curr:
            curr = cand
        else:
            lines.append(curr)
            curr = w
    if curr:
        lines.append(curr)
    return {
        "fits": len(lines) <= max_lines,
        "line_count": len(lines),
        "lines": lines,
        "recommended_line_height": 1.42 if any("\u0900" <= ch <= "\u097F" for ch in text) else 1.24,
    }


def export_caption_bundle(
    cues: list[WordCue],
    out_dir: Path,
    *,
    basename: str = "captions",
    aspect_ratio: str = "9:16",
    accent_bgr: str = "&H00F09B1D&",
    font_path: Path = DEFAULT_DEVANAGARI_FONT_PATH,
) -> dict[str, Any]:
    """Emit monotonic ASS/SRT/VTT + HyperFrames word-cue JSON after verifying font glyph coverage."""
    clean = sanitize_word_cues(cues)
    all_text = " ".join(c.text for c in clean)
    cov = verify_font_coverage(all_text, font_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    w, h = (1080, 1920) if aspect_ratio == "9:16" else (1920, 1080)
    margin_v = 380 if aspect_ratio == "9:16" else 110
    font_size = 64 if aspect_ratio == "9:16" else 56

    subs = build_ass_karaoke(
        clean, play_res_x=w, play_res_y=h, font_size=font_size, margin_v=margin_v, accent_bgr=accent_bgr
    )
    ass_path = out_dir / f"{basename}.ass"
    srt_path = out_dir / f"{basename}.srt"
    vtt_path = out_dir / f"{basename}.vtt"
    json_path = out_dir / f"{basename}_cues.json"

    subs.save(str(ass_path))
    subs.save(str(srt_path))
    subs.save(str(vtt_path))
    json_path.write_text(
        json.dumps(
            [
                {
                    "text": c.text,
                    "start_ms": c.start_ms,
                    "end_ms": c.end_ms,
                    "emphasis": c.emphasis,
                }
                for c in clean
            ],
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return {
        "font_coverage": cov,
        "ass_path": str(ass_path),
        "srt_path": str(srt_path),
        "vtt_path": str(vtt_path),
        "json_path": str(json_path),
        "cue_count": len(clean),
        "duration_ms": clean[-1].end_ms if clean else 0,
    }


def build_libass_burn_filter(ass_path: Path, fonts_dir: Path | None = None) -> str:
    """Return FFmpeg libass filter string referencing local fonts directory (no system install needed)."""
    safe_ass = str(ass_path).replace("\\", "/").replace(":", "\\:")
    if fonts_dir is not None and fonts_dir.is_dir():
        safe_f = str(fonts_dir).replace("\\", "/").replace(":", "\\:")
        return f"ass=filename='{safe_ass}':fontsdir='{safe_f}'"
    return f"ass=filename='{safe_ass}'"
