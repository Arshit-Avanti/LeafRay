"""LEAFRAY Pro Studio — Speech-Aware Narrative Editor & Caption Alignment Engine.

Uses Whisper word-level timestamps to:
- Clean obvious false-start stumbles / repeated takes / mic checks while preserving
  100% of the narrative meaning
- Map source word timestamps cleanly onto edited timeline coordinates (accounting
  for cuts and J/L-cut offsets)
- Group words into crisp 4-6 word broadcast caption phrases with emphasis tagging.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any, Callable

import numpy as np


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
    *, words_by_path: dict | None = None,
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
        source_words = all_words if words_by_path is None else [
            {"word": str(w.get("word") or w.get("text") or "").strip(),
             "start": float(w["start"]), "end": float(w["end"])}
            for w in words_by_path.get(cut.get("source_path"), [])
            if w.get("word") or w.get("text")
        ]
        for w in source_words:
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


_COLD_OPEN_RE = re.compile(
    r"\b(?:cold\s*open|flash[-\s]*forward|in\s+medias\s+res|teaser\s+open)\b",
    re.IGNORECASE,
)

_STAGE_TAG_MAP = {
    "prep": 0,
    "setup": 0,
    "process": 1,
    "action": 1,
    "climax": 2,
    "final_reveal": 3,
    "reveal": 3,
    "payoff": 3,
}


def is_cold_open_requested(user_prompt: str = "") -> bool:
    """Return True only when the creative brief explicitly asks for a cold-open / flash-forward hook."""
    return bool(_COLD_OPEN_RE.search(user_prompt or ""))


def classify_causal_stage(
    vision_summary: str = "",
    role: str = "",
    *,
    prefer_role: bool = False,
) -> int:
    """Classify a shot/clip into deterministic causal story order:
    0 = setup/prep -> 1 = process/action -> 2 = climax -> 3 = reveal/payoff.
    """
    vs = (vision_summary or "").lower()
    rl = (role or "").lower()

    def _from_role() -> int | None:
        if any(k in rl for k in ("final_reveal", "reveal", "payoff", "outro", "hero", "finish", "result")):
            return 3
        if any(k in rl for k in ("climax", "lockout", "peak", "impact", "apex")):
            return 2
        if any(k in rl for k in ("process", "action", "craft_detail", "drive", "squat", "work", "pour", "extract")):
            return 1
        if any(k in rl for k in ("prep", "setup", "approach", "intro", "start", "open")):
            return 0
        return None

    def _from_vision_tag() -> int | None:
        m = re.search(r"\[(prep|setup|process|action|climax|final_reveal|reveal|payoff)\]", vs)
        if m:
            return _STAGE_TAG_MAP.get(m.group(1), 1)
        return None

    def _from_vision_text() -> int | None:
        if any(k in vs for k in ("final_reveal", "finished", "latte art", "completed", "payoff", "reveal")):
            return 3
        if any(k in vs for k in ("climax", "lockout", "overhead", "peak")):
            return 2
        if any(k in vs for k in ("process", "pour", "extraction", "machine", "crema", "drive", "work")):
            return 1
        if any(k in vs for k in ("prep", "setup", "tamp", "grind", "approach", "raw")):
            return 0
        return None

    if prefer_role:
        for fn in (_from_role, _from_vision_tag, _from_vision_text):
            val = fn()
            if val is not None:
                return val
    else:
        for fn in (_from_vision_tag, _from_role, _from_vision_text):
            val = fn()
            if val is not None:
                return val
    return 1


def _shot_causal_stage(
    shot: dict[str, Any],
    clip_stage_lookup: dict[str, str] | None = None,
    *,
    prefer_role: bool = False,
) -> int:
    lookup = clip_stage_lookup or {}
    src_key = str(shot.get("source_path") or shot.get("clip") or "")
    vis = str(shot.get("vision_summary") or lookup.get(src_key) or lookup.get(str(shot.get("clip") or "")) or "")
    role = str(shot.get("role") or "")
    return classify_causal_stage(vis, role, prefer_role=prefer_role)


def count_causal_stage_regressions(
    shots: list[dict[str, Any]],
    clip_stage_lookup: dict[str, str] | None = None,
    *,
    user_prompt: str = "",
) -> int:
    """Count out-of-order stage inversions (e.g. reveal before process/prep).

    Allows shot 0 to be out-of-order ONLY if the brief explicitly requests a cold open
    and shot 0 duration is capped at <= 1.25s.
    """
    if len(shots) < 2:
        return 0
    distinct_sources = {str(s.get("source_path") or s.get("clip") or "") for s in shots}
    prefer_role = len(distinct_sources) <= 1
    stages = [_shot_causal_stage(s, clip_stage_lookup, prefer_role=prefer_role) for s in shots]

    start_idx = 0
    if is_cold_open_requested(user_prompt):
        s0_dur = float(shots[0].get("timeline_end_s", 0.0)) - float(shots[0].get("timeline_start_s", 0.0))
        if s0_dur <= 0.0:
            s0_dur = float(shots[0].get("source_out_s", 0.0)) - float(shots[0].get("source_in_s", 0.0))
        if s0_dur <= 1.25:
            start_idx = 1

    inversions = 0
    for i in range(start_idx, len(stages)):
        for j in range(i + 1, len(stages)):
            if stages[i] > stages[j]:
                inversions += 1
    return inversions


def enforce_causal_shot_order(
    shots: list[dict[str, Any]],
    clip_stage_lookup: dict[str, str] | None = None,
    *,
    user_prompt: str = "",
    max_cold_open_s: float = 1.2,
) -> tuple[list[dict[str, Any]], bool]:
    """Deterministically enforce setup/prep -> process/action -> climax -> reveal/payoff order.

    An out-of-order opening hook is allowed ONLY when the brief explicitly requests a cold open,
    and is capped at <= 1.2s.
    """
    if len(shots) < 2:
        return list(shots), False

    distinct_sources = {str(s.get("source_path") or s.get("clip") or "") for s in shots}
    prefer_role = len(distinct_sources) <= 1
    stages = [_shot_causal_stage(s, clip_stage_lookup, prefer_role=prefer_role) for s in shots]
    cold_open = is_cold_open_requested(user_prompt) and stages[0] > min(stages[1:])

    changed = False
    if cold_open:
        hook = dict(shots[0])
        s_in = float(hook.get("source_in_s", 0.0))
        s_out = float(hook.get("source_out_s", s_in + max_cold_open_s))
        if s_out - s_in > max_cold_open_s:
            hook["source_out_s"] = round(s_in + max_cold_open_s, 3)
            changed = True
        if "timeline_start_s" in hook and "timeline_end_s" in hook:
            tl_s = float(hook["timeline_start_s"])
            tl_e = float(hook["timeline_end_s"])
            if tl_e - tl_s > max_cold_open_s:
                hook["timeline_end_s"] = round(tl_s + max_cold_open_s, 3)
                changed = True
        tail_indexed = list(enumerate(shots[1:], start=1))
        tail_sorted = [
            item[1] for item in sorted(tail_indexed, key=lambda pair: (stages[pair[0]], pair[0]))
        ]
        if [id(x) for x in tail_sorted] != [id(x) for x in shots[1:]]:
            changed = True
        return [hook, *tail_sorted], changed

    indexed = list(enumerate(shots))
    ordered = [item[1] for item in sorted(indexed, key=lambda pair: (stages[pair[0]], pair[0]))]
    if [id(x) for x in ordered] != [id(x) for x in shots]:
        changed = True
    return ordered, changed


def trim_blurry_shot_edges(
    source_path: str | Path,
    source_in_s: float,
    source_out_s: float,
    *,
    edge_frames: int = 14,
    sharpness_drop_ratio: float = 0.40,
    min_duration_s: float = 0.80,
    fps_hint: float = 24.0,
    frame_sharpness_fn: Callable[[float], float] | None = None,
) -> tuple[float, float, dict[str, Any]]:
    """Compute Laplacian variance on the first and last 12-15 frames of a shot and trim
    contiguous edge frames whose sharpness drops >40% below the shot median.
    """
    edge_n = max(12, min(15, int(edge_frames)))
    s_in = float(source_in_s)
    s_out = float(source_out_s)
    span = s_out - s_in
    if span <= min_duration_s + 0.08:
        return round(s_in, 3), round(s_out, 3), {"trimmed": False, "reason": "near_min_duration"}

    first_vars: list[float] = []
    last_vars: list[float] = []
    mid_vars: list[float] = []
    fps = max(5.0, float(fps_hint))

    if frame_sharpness_fn is not None:
        total_f = max(2, int(round(span * fps)))
        n_edge = min(edge_n, max(1, total_f // 3))
        first_vars = [float(frame_sharpness_fn(s_in + i / fps)) for i in range(n_edge)]
        last_vars = [float(frame_sharpness_fn(s_out - (n_edge - i) / fps)) for i in range(n_edge)]
        mid_n = 7
        mid_vars = [
            float(frame_sharpness_fn(s_in + span * (0.2 + 0.6 * (k / max(1, mid_n - 1)))))
            for k in range(mid_n)
        ]
    else:
        src_p = Path(source_path)
        if not src_p.is_file():
            return round(s_in, 3), round(s_out, 3), {"trimmed": False, "reason": "source_not_file"}
        try:
            import cv2
        except ImportError:
            return round(s_in, 3), round(s_out, 3), {"trimmed": False, "reason": "cv2_unavailable"}

        cap = cv2.VideoCapture(str(src_p))
        try:
            cap_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            if 5.0 <= cap_fps <= 120.0:
                fps = cap_fps
            total_src_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            f_start = max(0, int(round(s_in * fps)))
            f_end = max(f_start + 2, int(round(s_out * fps)))
            if total_src_frames > 0:
                f_end = min(total_src_frames, f_end)
            shot_frames = f_end - f_start
            if shot_frames < 6:
                return round(s_in, 3), round(s_out, 3), {"trimmed": False, "reason": "too_few_frames"}

            n_edge = min(edge_n, max(2, shot_frames // 3))

            def _read_lap_var(frame_idx: int) -> float | None:
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
                ok, frame = cap.read()
                if not ok or frame is None:
                    return None
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                return float(cv2.Laplacian(gray, cv2.CV_64F).var())

            cap.set(cv2.CAP_PROP_POS_FRAMES, f_start)
            for _ in range(n_edge):
                ok, frame = cap.read()
                if not ok or frame is None:
                    break
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                first_vars.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))

            last_start = max(f_start + n_edge, f_end - n_edge)
            cap.set(cv2.CAP_PROP_POS_FRAMES, last_start)
            for _ in range(f_end - last_start):
                ok, frame = cap.read()
                if not ok or frame is None:
                    break
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                last_vars.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))

            mid_lo = f_start + n_edge
            mid_hi = max(mid_lo + 1, last_start)
            if mid_hi > mid_lo:
                for idx in np.linspace(mid_lo, mid_hi - 1, num=min(7, mid_hi - mid_lo), dtype=int):
                    val = _read_lap_var(int(idx))
                    if val is not None:
                        mid_vars.append(val)
        finally:
            cap.release()

    all_samples = first_vars + mid_vars + last_vars
    if len(all_samples) < 4:
        return round(s_in, 3), round(s_out, 3), {"trimmed": False, "reason": "insufficient_samples"}

    shot_median = float(np.median(all_samples))
    if shot_median <= 1e-6:
        return round(s_in, 3), round(s_out, 3), {"trimmed": False, "shot_median": shot_median, "reason": "flat_signal"}

    threshold = shot_median * (1.0 - float(sharpness_drop_ratio))
    trim_head = 0
    while trim_head < len(first_vars) and first_vars[trim_head] < threshold:
        trim_head += 1

    trim_tail = 0
    while trim_tail < len(last_vars) and last_vars[len(last_vars) - 1 - trim_tail] < threshold:
        trim_tail += 1

    head_s = trim_head / fps
    tail_s = trim_tail / fps
    # Guarantee trimmed shot remains >= min_duration_s
    max_removable = max(0.0, span - min_duration_s)
    if head_s + tail_s > max_removable:
        scale = max_removable / max(head_s + tail_s, 1e-6)
        head_s *= scale
        tail_s *= scale

    new_in = round(s_in + head_s, 3)
    new_out = round(max(new_in + min_duration_s, s_out - tail_s), 3)
    trimmed = (new_in - s_in) > 1e-3 or (s_out - new_out) > 1e-3
    return new_in, new_out, {
        "trimmed": trimmed,
        "shot_median": round(shot_median, 2),
        "threshold": round(threshold, 2),
        "trim_head_frames": trim_head,
        "trim_tail_frames": trim_tail,
        "trim_head_s": round(new_in - s_in, 3),
        "trim_tail_s": round(s_out - new_out, 3),
    }


def compute_music_bed_onsets(
    samples: np.ndarray,
    sr: int = 48000,
    *,
    target_sr: int = 22050,
    peak_height: float = 0.22,
    min_distance_s: float = 0.22,
) -> dict[str, Any]:
    """Compute a lightweight 22 kHz mono spectral-flux onset envelope via scipy.signal
    and return strong transient timestamps in seconds (no heavy ML models).
    """
    from math import gcd
    from scipy import signal

    arr = np.asarray(samples, dtype=np.float32)
    if arr.ndim == 2:
        mono = np.mean(arr, axis=1)
    else:
        mono = arr.ravel()
    if len(mono) < max(512, int(0.25 * sr)):
        return {"sample_rate": target_sr, "times_s": [], "envelope": [], "transients_s": []}

    if sr != target_sr and sr > 0:
        g = gcd(int(sr), int(target_sr))
        mono = signal.resample_poly(mono, int(target_sr) // g, int(sr) // g).astype(np.float32)

    rms = float(np.sqrt(np.mean(mono * mono)))
    if rms < 1e-5:
        return {"sample_rate": target_sr, "times_s": [], "envelope": [], "transients_s": []}
    mono = mono * (0.1 / max(rms, 1e-6))

    nperseg = 1024
    noverlap = 768
    hop = nperseg - noverlap
    _, times, zxx = signal.stft(mono, fs=target_sr, window="hann", nperseg=nperseg, noverlap=noverlap, boundary=None)
    if zxx.shape[1] < 4:
        return {"sample_rate": target_sr, "times_s": [], "envelope": [], "transients_s": []}

    log_mag = np.log1p(1000.0 * np.abs(zxx))
    diff = np.maximum(0.0, np.diff(log_mag, axis=1, prepend=log_mag[:, :1]))
    flux = np.sum(diff, axis=0).astype(np.float32)

    win_len = max(5, int(round(0.25 * target_sr / hop)))
    local_mean = signal.convolve(flux, np.ones(win_len, dtype=np.float32) / win_len, mode="same")
    env = np.maximum(0.0, flux - local_mean)
    norm_ref = float(np.percentile(env, 98)) if np.any(env > 0) else 1.0
    env_norm = np.clip(env / max(norm_ref, 1e-6), 0.0, 2.0)

    min_dist = max(1, int(round(min_distance_s * target_sr / hop)))
    peaks, _ = signal.find_peaks(
        env_norm,
        height=float(peak_height),
        prominence=float(peak_height) * 0.65,
        distance=min_dist,
    )
    transients = [round(float(times[p]), 3) for p in peaks]
    return {
        "sample_rate": target_sr,
        "times_s": [round(float(t), 3) for t in times],
        "envelope": [round(float(v), 4) for v in env_norm],
        "transients_s": transients,
    }


def snap_cuts_to_transients(
    shots: list[dict[str, Any]],
    transients_s: list[float],
    *,
    max_snap_s: float = 0.180,
    min_shot_dur_s: float = 0.80,
    clip_durations: dict[str, float] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Snap internal shot cut points within +/-180ms to the nearest strong musical transient."""
    if len(shots) < 2 or not transients_s:
        return shots, []

    out = [dict(s) for s in shots]
    snaps: list[dict[str, Any]] = []
    durs_map = clip_durations or {}

    for i in range(1, len(out)):
        prev_sh = out[i - 1]
        cur_sh = out[i]
        # Preserve speech-sync timing on dialogue shots carrying source audio
        prev_keep = bool((prev_sh.get("audio_offset") or {}).get("keep_source_audio"))
        cur_keep = bool((cur_sh.get("audio_offset") or {}).get("keep_source_audio"))
        if prev_keep and cur_keep:
            continue

        cut_t = float(cur_sh["timeline_start_s"])
        nearest = min(transients_s, key=lambda tr: abs(tr - cut_t))
        delta = nearest - cut_t
        if abs(delta) > max_snap_s or abs(delta) < 0.005:
            continue

        prev_dur = float(prev_sh["timeline_end_s"]) - float(prev_sh["timeline_start_s"])
        cur_dur = float(cur_sh["timeline_end_s"]) - float(cur_sh["timeline_start_s"])
        if prev_dur + delta < min_shot_dur_s or cur_dur - delta < min_shot_dur_s:
            continue

        new_prev_src_out = float(prev_sh["source_out_s"]) + delta
        prev_max_dur = durs_map.get(str(prev_sh.get("source_path") or ""))
        if prev_max_dur is not None and new_prev_src_out > prev_max_dur:
            continue
        if new_prev_src_out <= float(prev_sh["source_in_s"]) + 0.5:
            continue

        prev_sh["timeline_end_s"] = round(float(prev_sh["timeline_end_s"]) + delta, 3)
        prev_sh["source_out_s"] = round(new_prev_src_out, 3)
        cur_sh["timeline_start_s"] = round(cut_t + delta, 3)
        snaps.append({
            "cut_index": i,
            "original_cut_s": round(cut_t, 3),
            "snapped_cut_s": round(cut_t + delta, 3),
            "delta_ms": round(delta * 1000.0, 1),
        })
    return out, snaps


def rank_clip_windows(windows_by_alias: dict, limit: int = 3) -> dict:
    """Choose a compact shortlist with overlap and near-duplicate penalties."""
    from .moment_selection import ROLE_DURATION_S

    ranked = {}
    representatives = {alias: windows[0] for alias, windows in windows_by_alias.items() if windows}
    for alias, windows in windows_by_alias.items():
        chosen = []
        for window in windows:
            other_angles = [w for other, w in representatives.items() if other != alias]
            duplicate = any((window["hash"] ^ other["hash"]).bit_count() <= 8 for other in other_angles)
            row = {**window, "penalties": dict(window["penalties"])}
            row["signals"] = {**row["signals"], "novelty": 0.0 if duplicate else 1.0}
            if duplicate:
                row["score"] = round(row["score"] - 0.16, 4)
                row["penalties"]["near_duplicate_angle"] = 0.16
            span = row["out"] - row["in"]
            row["roles"] = [role for role, (lo, hi) in ROLE_DURATION_S.items() if lo <= span <= hi]
            chosen.append(row)
        shortlist = []
        for row in sorted(chosen, key=lambda w: -w["score"]):
            if any(min(row["out"], w["out"]) - max(row["in"], w["in"]) >
                   0.65 * min(row["out"] - row["in"], w["out"] - w["in"]) for w in shortlist):
                continue
            shortlist.append(row)
            if len(shortlist) == limit:
                break
        ranked[alias] = shortlist
    return ranked


from .camera_rig import optical_flow_vectors_match, plan_motivated_transitions

__all__ = [
    "normalize_token",
    "split_sentences_from_words",
    "detect_clean_dialogue_windows",
    "build_timeline_captions",
    "is_cold_open_requested",
    "classify_causal_stage",
    "count_causal_stage_regressions",
    "enforce_causal_shot_order",
    "trim_blurry_shot_edges",
    "compute_music_bed_onsets",
    "snap_cuts_to_transients",
    "rank_clip_windows",
    "optical_flow_vectors_match",
    "plan_motivated_transitions",
]
