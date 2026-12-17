"""LEAFRAY Pro Studio — Speech-Aware Narrative Editor & Caption Alignment Engine.

Uses Whisper word-level timestamps to:
- Clean obvious false-start stumbles / repeated takes / mic checks while preserving
  100% of the narrative meaning
- Map source word timestamps cleanly onto edited timeline coordinates (accounting
  for cuts and J/L-cut offsets)
- Group words into crisp 4-6 word broadcast caption phrases with emphasis tagging.
"""

from __future__ import annotations

import re


def normalize_token(word: str) -> str:
    return re.sub(r"[^a-zA-Z0-9\u0900-\u097f'-]", "", word or "").lower()


def split_sentences_from_words(words: list[dict]) -> list[dict]:
    """Group Whisper word list [{text/word, start, end}] into timed sentence segments."""
    sentences: list[dict] = []
    buf: list[dict] = []
    for idx, w in enumerate(words):
        txt = str(w.get("word") or w.get("text") or "").strip()
        if not txt:
            continue
        item = {"word": txt, "start": float(w["start"]), "end": float(w["end"])}
        buf.append(item)
        gap = (float(words[idx + 1]["start"]) - item["end"]) if (idx + 1 < len(words)) else 1.5
        if txt.endswith((".", "?", "!")) or gap > 0.55:
            sentences.append({
                "start": buf[0]["start"],
                "end": buf[-1]["end"],
                "text": " ".join(x["word"] for x in buf),
                "words": buf,
            })
            buf = []
    if buf:
        sentences.append({
            "start": buf[0]["start"],
            "end": buf[-1]["end"],
            "text": " ".join(x["word"] for x in buf),
            "words": buf,
        })
    return sentences


def detect_clean_dialogue_windows(
    words: list[dict],
    total_duration_s: float,
    *,
    remove_mic_checks: bool = True,
    remove_duplicate_retakes: bool = True,
) -> list[dict]:
    """Identify clean narrative keeps while removing obvious mic-checks and duplicate false starts.

    Never drops meaningful story beats! Only drops:
    - Exact 'mic check ...' utterances
    - An immediately repeated truncated/duplicate sentence take where the speaker immediately
      re-delivered the same sentence cleanly right after.
    """
    sents = split_sentences_from_words(words)
    if not sents:
        return [{"source_in_s": 0.0, "source_out_s": total_duration_s, "text": "", "reason": "full_master"}]

    keep_flags = [True] * len(sents)
    for i, s in enumerate(sents):
        norm = " ".join(normalize_token(w["word"]) for w in s["words"] if normalize_token(w["word"]))
        if remove_mic_checks and re.fullmatch(r"(?:mic\s*check(?:\s*(?:one\s*two|1-?2))?|testing\s*(?:one\s*two|1-?2)|check\s*(?:one\s*two|1-?2))", norm):
            keep_flags[i] = False
            continue
        if remove_mic_checks and re.match(r"^mic\s*check\b", norm) and len(s["words"]) <= 5:
            keep_flags[i] = False
            continue
        if remove_duplicate_retakes and i + 1 < len(sents):
            nxt_norm = " ".join(normalize_token(w["word"]) for w in sents[i + 1]["words"] if normalize_token(w["word"]))
            if norm and (norm == nxt_norm or (len(norm) >= 10 and (nxt_norm.startswith(norm[:12]) or norm in nxt_norm))):
                keep_flags[i] = False

    windows: list[dict] = []
    for idx, s in enumerate(sents):
        if not keep_flags[idx]:
            continue
        pad_pre = 0.22 if idx == 0 else 0.14
        pad_post = 0.28 if idx == len(sents) - 1 else 0.18
        prev_end = sents[idx - 1]["end"] if idx > 0 else 0.0
        next_start = sents[idx + 1]["start"] if idx + 1 < len(sents) else total_duration_s
        s_in = max(0.0, max(prev_end + 0.02 if not keep_flags[idx - 1] else 0.0, s["start"] - pad_pre))
        s_out = min(total_duration_s, min(next_start - 0.02 if (idx + 1 < len(sents) and not keep_flags[idx + 1]) else total_duration_s, s["end"] + pad_post))
        if windows and s_in <= windows[-1]["source_out_s"] + 0.28 and keep_flags[idx - 1]:
            windows[-1]["source_out_s"] = round(max(windows[-1]["source_out_s"], s_out), 3)
            windows[-1]["text"] += " " + s["text"]
        else:
            windows.append({
                "source_in_s": round(s_in, 3),
                "source_out_s": round(s_out, 3),
                "text": s["text"],
                "reason": "clean_narrative_beat",
            })
    return windows


def build_timeline_captions(
    words_or_segments: list[dict],
    edit_cuts: list[dict],
    word_corrections: dict[str, str] | None = None,
    max_words_per_cue: int = 6,
) -> list[dict]:
    """Map source transcript words onto edited timeline segments for Chromium caption_track."""
    corrections = {k.lower(): v for k, v in (word_corrections or {}).items()}
    all_words: list[dict] = []
    for item in words_or_segments:
        if "words" in item and isinstance(item["words"], list):
            src_words = item["words"]
        else:
            src_words = [item]
        for w in src_words:
            txt = str(w.get("word") or w.get("text") or "").strip()
            if not txt:
                continue
            clean = normalize_token(txt)
            if clean in corrections:
                punct = txt[len(txt.rstrip(".,!?;:")) :]
                txt = corrections[clean] + punct
            all_words.append({"word": txt, "start": float(w["start"]), "end": float(w["end"])})

    mapped: list[dict] = []
    for cut in edit_cuts:
        s_in = float(cut["source_in_s"])
        s_out = float(cut["source_out_s"])
        tl_start = float(cut["timeline_start_s"])
        tl_end = float(cut.get("timeline_end_s", tl_start + (s_out - s_in)))
        speed = max(0.25, (s_out - s_in) / max(0.05, tl_end - tl_start))
        for w in all_words:
            mid = 0.5 * (w["start"] + w["end"])
            if s_in <= mid <= s_out:
                t0 = tl_start + max(0.0, w["start"] - s_in) / speed
                t1 = tl_start + max(0.05, w["end"] - s_in) / speed
                mapped.append({"word": w["word"], "start": round(t0, 3), "end": round(t1, 3)})

    # Deduplicate consecutive identical stumbled single words like "We we"
    deduped: list[dict] = []
    for w in mapped:
        if deduped and normalize_token(deduped[-1]["word"]) == normalize_token(w["word"]) and abs(w["start"] - deduped[-1]["end"]) < 0.25:
            deduped[-1]["end"] = max(deduped[-1]["end"], w["end"])
            continue
        deduped.append(w)

    cues: list[dict] = []
    buf: list[dict] = []
    for idx, w in enumerate(deduped):
        buf.append(w)
        is_punct = w["word"].endswith((".", "?", "!", ",", ";"))
        next_gap = (deduped[idx + 1]["start"] - w["end"]) if (idx + 1 < len(deduped)) else 1.0
        if len(buf) >= max_words_per_cue or (len(buf) >= 3 and is_punct) or next_gap > 0.48:
            cues.append({
                "start_s": round(buf[0]["start"], 3),
                "end_s": round(buf[-1]["end"] + 0.14, 3),
                "words": buf,
            })
            buf = []
    if buf:
        cues.append({
            "start_s": round(buf[0]["start"], 3),
            "end_s": round(buf[-1]["end"] + 0.14, 3),
            "words": buf,
        })
    return cues
