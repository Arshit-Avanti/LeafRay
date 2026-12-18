"""LEAFRAY Pro Studio — Signal-Triggered Meme Planner, License Guard & Cooldown Engine.

Consumes exact shared dataclasses from ``creative_contracts.py``:
- ``CreativeChoices``
- ``MemeInsert``
- ``AudioEvent``

Enforces:
- Honest ``license_tier`` tagging (``COMMERCIAL_SAFE`` vs ``CREATOR_MEME``)
- Commercial / Food / Corporate template guard blocking ``CREATOR_MEME`` unless explicitly allowed
- Real timeline signal triggers (scene cuts, speech pauses/punchlines, audio energy peaks, hook)
- Strict anti-spam cooldown (5.0–8.0 s) & timeline budget caps
- Face-avoidance safe positioning and synced comedic SFX ``AudioEvent`` emission
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import re
from typing import Any

from .creative_contracts import AudioEvent, CreativeChoices, MemeInsert
from .public_meme_fetcher import (
    ensure_builtin_memes,
    load_bollywood_sounds,
    load_bollywood_visuals,
    load_cached_public_memes,
    scan_user_meme_vault,
)
from .sfx_library import resolve_assets_root, select_sfx_for_pack

COMMERCIAL_TEMPLATES: frozenset[str] = frozenset({
    "commercial-ads",
    "restaurant-food",
    "personal-branding",
    "documentary",
    "educational",
})

COMMERCIAL_PRODUCTION_TYPES: frozenset[str] = frozenset({
    "commercial",
    "corporate",
    "food",
})

PUNCHLINE_WORDS: frozenset[str] = frozenset({
    "wait", "never", "always", "actually", "crazy", "insane", "twist", "secret",
    "seriously", "literally", "bro", "wow", "shocking", "mistake", "problem",
    "truth", "finally", "boom", "instant", "why", "what",
})

HYPE_WORDS: frozenset[str] = frozenset({
    "boss", "entry", "hype", "sigma", "power", "intense", "control", "kgf", "action",
})

BOLLYWOOD_MOOD_KEYWORDS: dict[str, tuple[str, ...]] = {
    "money_win": ("money", "price", "profit", "offer", "discount", "sale", "rich", "paisa", "cash", "business", "deal", "income", "crore", "lakh", "budget", "cheap", "free"),
    "shock_twist": ("shock", "reveal", "twist", "why", "what", "suspicious", "gadbad", "secret", "mystery", "crazy", "unexpected", "impossible", "wait"),
    "roast_fail": ("fail", "end", "over", "mistake", "problem", "roast", "bye", "khatam", "broken", "worst", "gone", "oof"),
    "patience_setup": ("wait", "hold", "setup", "patience", "ruko", "sabar", "slow", "step", "before", "coming"),
    "swag_comedy": ("style", "swag", "funny", "comedy", "enjoy", "maza", "baburao", "cool", "vibe", "fun", "amazing"),
    "hype_anger": ("boss", "entry", "hype", "sigma", "power", "intense", "control", "kgf", "angry", "beast"),
}

BOLLYWOOD_MIN_COOLDOWN_S = 6.0


def _score_bollywood_sound(
    sound: dict[str, Any],
    *,
    prompt_text: str,
    signal_kind: str,
    signal_tag: str,
    used_ids: set[str],
) -> tuple[int, int, int]:
    """Rank Bollywood dialogue sounds by prompt intent, keywords, signal mood, and freshness."""
    text = (prompt_text or "").lower()
    words = set(re.findall(r"[a-z0-9]+", text)) if text else set()
    mood = str(sound.get("mood_tag") or "general")
    kw_list = [str(k).lower() for k in (sound.get("keywords") or [])]
    title_low = str(sound.get("title") or "").lower()

    intent_hits = sum(2 for kw in BOLLYWOOD_MOOD_KEYWORDS.get(mood, ()) if kw in words or kw in text)
    direct_hits = sum(3 for kw in kw_list if kw in words or kw in text)
    if any(tok in text for tok in ("paisa", "money", "discount", "offer", "profit", "price", "sale", "cash")) and "paisa" in title_low:
        direct_hits += 8

    sig_bonus = 0
    if signal_tag == "win" and mood in ("money_win", "swag_comedy"):
        sig_bonus = 3
    elif signal_tag == "shock" and mood == "shock_twist":
        sig_bonus = 3
    elif signal_tag == "fail" and mood == "roast_fail":
        sig_bonus = 3
    elif signal_tag == "hype" and mood in ("hype_anger", "money_win"):
        sig_bonus = 3
    elif signal_kind in ("hook", "speech_pause") and mood == "patience_setup":
        sig_bonus = 2

    unused = 1 if sound.get("asset_id") not in used_ids else 0
    return (unused, intent_hits + direct_hits + sig_bonus, 1 if "paisa" in title_low else 0)


@dataclass
class MemePlanResult:
    inserts: list[MemeInsert]
    audio_events: list[AudioEvent]
    warnings: list[str]
    blocked_creator_memes: int
    candidates_considered: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "inserts": [m.to_dict() for m in self.inserts],
            "audio_events": [a.to_dict() for a in self.audio_events],
            "warnings": list(self.warnings),
            "blocked_creator_memes": self.blocked_creator_memes,
            "candidates_considered": self.candidates_considered,
        }


def is_commercial_context(template_id: str = "", production_type: str = "") -> bool:
    tid = (template_id or "").strip().lower()
    ptype = (production_type or "").strip().lower()
    return tid in COMMERCIAL_TEMPLATES or ptype in COMMERCIAL_PRODUCTION_TYPES


def coerce_creative_choices(raw: CreativeChoices | dict[str, Any] | None) -> CreativeChoices:
    if isinstance(raw, CreativeChoices):
        return raw
    if not isinstance(raw, dict):
        return CreativeChoices()
    allowed_fields = {
        "meme_mode", "meme_sources", "meme_style", "sfx_pack",
        "sfx_intensity", "music_bed_mode", "custom_music_path", "allow_non_commercial_memes", "original_audio_pct", "end_card_mode",
    }
    clean = {k: v for k, v in raw.items() if k in allowed_fields}
    if "meme_sources" in clean and isinstance(clean["meme_sources"], tuple):
        clean["meme_sources"] = list(clean["meme_sources"])
    if clean.get("music_bed_mode") == "custom" and not clean.get("custom_music_path"):
        clean["music_bed_mode"] = "auto_cc0"
    return CreativeChoices(**clean)


def _gather_candidate_pool(
    choices: CreativeChoices,
    *,
    template_id: str,
    production_type: str,
    assets_root: Path | None,
) -> tuple[list[dict[str, Any]], list[str], int]:
    """Gather eligible meme candidates with strict COMMERCIAL_SAFE vs CREATOR_MEME guard."""
    root = resolve_assets_root(assets_root)
    warnings: list[str] = []
    commercial = is_commercial_context(template_id, production_type)
    creator_allowed = (not commercial) or bool(choices.allow_non_commercial_memes)

    if choices.meme_mode == "user_vault_only":
        wanted_sources = ["user_vault"]
    else:
        wanted_sources = list(choices.meme_sources) if choices.meme_sources else ["builtin_safe"]

    raw_pool: list[dict[str, Any]] = []
    if "builtin_safe" in wanted_sources:
        raw_pool.extend(ensure_builtin_memes(root))
    if "public_memes" in wanted_sources:
        raw_pool.extend(load_cached_public_memes(root))
        if choices.meme_style == "indian_desi":
            raw_pool.extend(load_bollywood_visuals(root))
    if "user_vault" in wanted_sources:
        raw_pool.extend([u for u in scan_user_meme_vault(root) if not u.get("is_audio")])
    if choices.meme_style == "indian_desi" and "public_memes" not in wanted_sources and choices.meme_mode != "user_vault_only":
        raw_pool.extend(load_bollywood_visuals(root))

    eligible: list[dict[str, Any]] = []
    blocked = 0
    for item in raw_pool:
        tier = str(item.get("license_tier") or "CREATOR_MEME")
        if tier != "COMMERCIAL_SAFE" and not creator_allowed:
            blocked += 1
            continue
        eligible.append(item)

    if blocked > 0:
        warnings.append(
            f"Commercial guard blocked {blocked} CREATOR_MEME item(s) for template '{template_id or production_type}'. "
            "Enable allow_non_commercial_memes=True to include public/vault memes."
        )

    # Filter/rank by requested meme_style
    style = choices.meme_style
    if style != "global":
        styled = [it for it in eligible if style in (it.get("styles") or [])]
        if styled:
            eligible = styled + [it for it in eligible if it not in styled]

    return eligible, warnings, blocked


def _detect_trigger_signals(
    timeline_duration_s: float,
    shots: list[dict[str, Any]],
    analyses: list[Any] | None = None,
    transcript_words: list[dict[str, Any]] | None = None,
    audio_peaks_s: list[float] | None = None,
) -> list[dict[str, Any]]:
    """Collect ordered timeline moments (hook, scene cuts, speech pauses/punchlines, energy peaks)."""
    signals: list[dict[str, Any]] = []
    end_guard = max(1.0, timeline_duration_s - 2.3)

    # 1. Hook opportunity (~0.9s)
    if timeline_duration_s >= 6.0:
        signals.append({"time_s": 0.9, "kind": "hook", "tag": "hype", "score": 0.72})

    # 2. Scene cuts (from shot boundaries)
    for idx, sh in enumerate(shots):
        if idx == 0:
            continue
        t_cut = float(sh.get("timeline_start_s", 0.0))
        if 1.0 <= t_cut < end_guard:
            signals.append({"time_s": round(t_cut, 3), "kind": "scene_cut", "tag": "comparison", "score": 0.80})

    # 3. Audio energy peaks
    for pk in (audio_peaks_s or []):
        t_pk = float(pk)
        if 0.8 <= t_pk < end_guard:
            signals.append({"time_s": round(t_pk, 3), "kind": "audio_peak", "tag": "shock", "score": 0.90})

    # 4. Analysis pose/motion peaks & transcript words
    all_words = list(transcript_words or [])
    for a in (analyses or []):
        if isinstance(a, dict):
            pk = a.get("pose_peak_s")
            words = a.get("transcript_words") or []
        else:
            pk = getattr(a, "pose_peak_s", None)
            words = getattr(a, "transcript_words", None) or []
        if pk is not None and 0.8 <= float(pk) < end_guard:
            signals.append({"time_s": round(float(pk), 3), "kind": "action_peak", "tag": "win", "score": 0.86})
        if not transcript_words and words:
            all_words.extend(words)

    # 5. Speech pauses (>0.45s gap) & comedic/punchline words
    prev_end: float | None = None
    for w in all_words:
        if not isinstance(w, dict):
            continue
        w_start = float(w.get("start", w.get("start_s", 0.0)))
        w_end = float(w.get("end", w.get("end_s", w_start + 0.25)))
        txt = str(w.get("word", w.get("text", ""))).strip().lower().strip(".,!?\"'")
        if prev_end is not None and (w_start - prev_end) >= 0.45 and 1.2 <= prev_end < end_guard:
            signals.append({"time_s": round(prev_end + 0.08, 3), "kind": "speech_pause", "tag": "reaction", "score": 0.84})
        if (txt in PUNCHLINE_WORDS or "?" in str(w.get("word", "")) or "!" in str(w.get("word", ""))) and 1.0 <= w_end < end_guard:
            signals.append({"time_s": round(w_end + 0.05, 3), "kind": "punchline", "tag": "shock", "score": 0.88})
        prev_end = w_end

    # Deduplicate nearby signals (within 1.5s, keep highest score)
    signals.sort(key=lambda s: (-float(s["score"]), float(s["time_s"])))
    deduped: list[dict[str, Any]] = []
    for sig in signals:
        if any(abs(float(sig["time_s"]) - float(kept["time_s"])) < 1.5 for kept in deduped):
            continue
        deduped.append(sig)
    deduped.sort(key=lambda s: float(s["time_s"]))
    return deduped


def _choose_safe_position(
    time_s: float,
    mode: str,
    shots: list[dict[str, Any]],
    analyses: list[Any] | None = None,
) -> tuple[float, float]:
    """Choose normalized (x, y) coordinates avoiding detected faces and subjects."""
    if mode == "top_bar_caption":
        return (0.5, 0.14)
    if mode == "cutaway":
        return (0.5, 0.5)
    if mode == "freeze_zoom":
        return (0.5, 0.22)

    # green_screen overlay: avoid face center
    face_xy: tuple[float, float] | None = None
    for sh in shots:
        if float(sh.get("timeline_start_s", 0.0)) <= time_s <= float(sh.get("timeline_end_s", 9999.0)):
            cam = sh.get("camera") or {}
            if isinstance(cam.get("focus_xy"), (list, tuple)) and len(cam["focus_xy"]) == 2:
                face_xy = (float(cam["focus_xy"][0]), float(cam["focus_xy"][1]))
                break
    if face_xy is None and analyses:
        a0 = analyses[0]
        frac = a0.get("human_fraction", 0.0) if isinstance(a0, dict) else getattr(a0, "human_fraction", 0.0)
        if float(frac or 0.0) > 0.2:
            face_xy = (0.5, 0.42)

    corners = [(0.82, 0.20), (0.18, 0.20), (0.82, 0.78), (0.18, 0.78)]
    if face_xy is None:
        return corners[0]
    fx, fy = face_xy
    # Pick corner farthest from face center
    best = max(corners, key=lambda c: (c[0] - fx) ** 2 + (c[1] - fy) ** 2)
    return best


def _choose_meme_mode(candidate: dict[str, Any], signal_kind: str) -> tuple[str, float]:
    """Choose one of the 4 MemeInsert modes & bounded duration_sec."""
    hint = str(candidate.get("format_hint") or candidate.get("preferred_mode") or "")
    if hint in ("green_screen", "cutaway", "freeze_zoom", "top_bar_caption"):
        mode = hint
    elif signal_kind in ("audio_peak", "punchline", "action_peak"):
        mode = "freeze_zoom"
    elif signal_kind in ("scene_cut", "speech_pause"):
        mode = "cutaway"
    else:
        mode = "top_bar_caption"

    if mode == "cutaway":
        dur = 1.25
    elif mode == "freeze_zoom":
        dur = 1.10
    elif mode == "green_screen":
        dur = 1.60
    else:
        dur = 2.00
    return mode, dur


def _sfx_role_for_meme(mode: str, tags: list[str]) -> str:
    if mode == "freeze_zoom":
        return "meme_sting" if "shock" in tags else "meme_boom"
    if mode == "cutaway":
        return "meme_scratch" if "fail" in tags or "comparison" in tags else "meme_boing"
    if mode == "green_screen":
        return "meme_zap"
    return "meme_ding"


def plan_memes_with_report(
    choices: CreativeChoices | dict[str, Any] | None,
    *,
    timeline_duration_s: float,
    shots: list[dict[str, Any]] | None = None,
    analyses: list[Any] | None = None,
    transcript_words: list[dict[str, Any]] | None = None,
    audio_peaks_s: list[float] | None = None,
    template_id: str = "",
    production_type: str = "",
    user_prompt: str = "",
    bollywood_sounds: bool | None = None,
    assets_root: Path | str | None = None,
) -> MemePlanResult:
    """Plan signal-triggered, cooldown-guarded, license-checked MemeInsert[] & AudioEvent[]."""
    c = coerce_creative_choices(choices)
    bolly_active = bool(bollywood_sounds) if bollywood_sounds is not None else (c.meme_style == "indian_desi")
    if (c.meme_mode == "off" and not bolly_active) or timeline_duration_s <= 2.5:
        return MemePlanResult([], [], [], 0, 0)

    root = resolve_assets_root(assets_root)
    commercial = is_commercial_context(template_id, production_type)
    creator_allowed = (not commercial) or bool(c.allow_non_commercial_memes)
    shots_list = list(shots or [])
    signals = _detect_trigger_signals(
        timeline_duration_s,
        shots_list,
        analyses=analyses,
        transcript_words=transcript_words,
        audio_peaks_s=audio_peaks_s,
    )
    if not signals:
        if bollywood_sounds is True and timeline_duration_s >= 4.0:
            signals = [{"time_s": 0.5, "kind": "hook", "tag": "reaction", "score": 0.6}]
        else:
            return MemePlanResult([], [], [], 0, 0)

    prompt_ctx = " ".join(
        [
            str(user_prompt or ""),
            " ".join(str(w.get("word", w.get("text", ""))) for w in (transcript_words or []) if isinstance(w, dict)),
        ]
    ).strip()

    bolly_pool = load_bollywood_sounds(root) if bolly_active else []
    bolly_blocked = 0
    if bolly_pool and not creator_allowed and bollywood_sounds is not True:
        bolly_blocked = len(bolly_pool)
        bolly_pool = []

    # Audio-only Bollywood dialogue drops when meme_mode == "off" and bollywood_sounds=True
    def audio_only_plan():
        warnings: list[str] = []
        if bolly_blocked > 0:
            warnings.append(
                f"Commercial guard blocked {bolly_blocked} CREATOR_MEME Bollywood sound(s) for template "
                f"'{template_id or production_type}'. Enable allow_non_commercial_memes=True to include them."
            )
            return MemePlanResult([], [], warnings, bolly_blocked, 0)
        if not bolly_pool:
            return MemePlanResult([], [], warnings, 0, 0)
        events: list[AudioEvent] = []
        used_bolly: set[str] = set()
        last_bolly_t = -999.0
        end_guard = max(1.0, timeline_duration_s - 2.2)
        gain_by_intensity = {"low": -13.0, "medium": -9.5, "high": -6.5}
        bolly_gain = gain_by_intensity.get(c.sfx_intensity, -9.5)
        for sig in signals:
            t_s = float(sig["time_s"])
            if t_s - last_bolly_t < BOLLYWOOD_MIN_COOLDOWN_S or t_s >= end_guard - 0.8:
                continue
            picked = max(
                bolly_pool,
                key=lambda s: _score_bollywood_sound(
                    s, prompt_text=prompt_ctx, signal_kind=str(sig["kind"]),
                    signal_tag=str(sig.get("tag") or "reaction"), used_ids=used_bolly,
                ),
            )
            dur_b = max(0.5, min(4.5, float(picked.get("duration_s") or 2.2), end_guard - t_s))
            events.append(
                AudioEvent(
                    event_id=f"bolly_sfx_{len(events):02d}",
                    time_sec=round(t_s, 3),
                    duration_sec=round(dur_b, 3),
                    category="bollywood_meme_audio",
                    asset_id=str(picked["asset_id"]),
                    gain_db=bolly_gain,
                    duck_dialogue=True,
                    trigger_reason=f"bollywood_{picked.get('mood_tag', 'dialogue')}_{sig['kind']}",
                )
            )
            used_bolly.add(str(picked["asset_id"]))
            last_bolly_t = t_s
            if len(events) >= max(1, min(4, int(timeline_duration_s // 8) or 1)):
                break
        return MemePlanResult([], events, warnings, bolly_blocked, len(bolly_pool))

    if c.meme_mode == "off":
        return audio_only_plan()

    pool, warnings, blocked = _gather_candidate_pool(
        c, template_id=template_id, production_type=production_type, assets_root=root,
    )
    if bolly_blocked > 0:
        blocked += bolly_blocked
        warnings.append(
            f"Commercial guard blocked {bolly_blocked} CREATOR_MEME Bollywood sound(s) for template '{template_id or production_type}'."
        )
    if not pool:
        if bolly_pool:
            audio_only = audio_only_plan()
            return MemePlanResult([], audio_only.audio_events, warnings + audio_only.warnings, blocked, len(bolly_pool))
        return MemePlanResult([], [], warnings, blocked, 0)

    # Anti-spam cooldown & budget discipline
    if c.meme_mode == "subtle":
        min_cooldown_s = 6.5
        max_count = max(1, min(6, int(math.floor(timeline_duration_s / 15.0)) or 1))
        if timeline_duration_s <= 32.0:
            max_count = min(max_count, 2)
        max_total_dur = min(timeline_duration_s * 0.16, max_count * 2.2)
    else:  # creator_viral | user_vault_only
        min_cooldown_s = 5.0
        max_total_dur = timeline_duration_s * 0.25
        max_count = max(1, int(math.floor(timeline_duration_s / min_cooldown_s)))

    end_guard = max(1.0, timeline_duration_s - 2.2)
    inserts: list[MemeInsert] = []
    audio_events: list[AudioEvent] = []
    used_asset_ids: set[str] = set()
    used_bolly_ids: set[str] = set()
    last_start_s = -999.0
    last_bolly_s = -999.0
    used_dur = 0.0

    # Pick SFX pack for meme audio events (use creator_meme unless SFX explicitly off)
    sfx_pack = "off" if c.sfx_pack == "off" else ("creator_meme" if c.sfx_pack in ("editorial", "creator_meme") else c.sfx_pack)
    gain_by_intensity = {"low": -15.0, "medium": -11.5, "high": -8.5}
    sfx_gain = gain_by_intensity.get(c.sfx_intensity, -11.5)

    for sig in signals:
        if len(inserts) >= max_count or used_dur >= max_total_dur:
            break
        t_s = float(sig["time_s"])
        if t_s - last_start_s < min_cooldown_s:
            continue
        if t_s >= end_guard - 0.8:
            continue

        # Score candidate matching signal tag and unused diversity
        sig_tag = str(sig.get("tag") or "reaction")
        ranked = sorted(
            pool,
            key=lambda it: (
                1 if it.get("asset_id") in used_asset_ids else 0,
                0 if (c.meme_style == "indian_desi" and it.get("source") == "bollywood_visuals") else 1,
                0 if sig_tag in (it.get("tags") or []) else 1,
                0 if it.get("format_hint") == "green_screen" else 1,
            ),
        )
        cand = ranked[0]
        mode, dur = _choose_meme_mode(cand, str(sig["kind"]))
        dur = min(dur, max(0.8 if mode == "cutaway" else 0.5, end_guard - t_s))
        if used_dur + dur > max_total_dur:
            rem = max_total_dur - used_dur
            if rem < (0.8 if mode == "cutaway" else 0.6):
                break
            dur = round(rem, 3)

        pos = _choose_safe_position(t_s, mode, shots_list, analyses=analyses)
        scale = 0.44 if mode == "green_screen" else (1.08 if mode == "freeze_zoom" else 1.0)
        caption = str(cand.get("caption_text") or cand.get("name") or "")[:64]
        asset_path = str(cand.get("path") or cand.get("local_path") or "")

        use_bolly_here = bool(bolly_pool) and (t_s - last_bolly_s >= BOLLYWOOD_MIN_COOLDOWN_S) and (sfx_pack != "off" or bolly_active)
        if use_bolly_here:
            picked_b = max(
                bolly_pool,
                key=lambda s: _score_bollywood_sound(
                    s, prompt_text=prompt_ctx, signal_kind=str(sig["kind"]),
                    signal_tag=sig_tag, used_ids=used_bolly_ids,
                ),
            )
            sfx_id = str(picked_b["asset_id"])
            sfx_dur = max(0.4, min(4.5, float(picked_b.get("duration_s") or 2.0), end_guard - t_s))
            ev_cat = "bollywood_meme_audio"
            ev_gain = sfx_gain + 2.0
            used_bolly_ids.add(sfx_id)
            last_bolly_s = t_s
        else:
            sfx_entry = select_sfx_for_pack(
                sfx_pack, _sfx_role_for_meme(mode, list(cand.get("tags") or [])), assets_root=root,
            ) if sfx_pack != "off" else None
            sfx_id = str(sfx_entry["asset_id"]) if sfx_entry else None
            sfx_dur = max(0.25, min(1.5, float((sfx_entry or {}).get("duration_s") or 0.7)))
            ev_cat = "meme_sfx"
            ev_gain = sfx_gain

        tier = "COMMERCIAL_SAFE" if cand.get("license_tier") == "COMMERCIAL_SAFE" else "CREATOR_MEME"
        ins = MemeInsert(
            insert_id=f"meme_{len(inserts):02d}",
            mode=mode,  # type: ignore[arg-type]
            start_sec=round(t_s, 3),
            duration_sec=round(dur, 3),
            asset_path=asset_path,
            caption_text=caption,
            position=pos,
            scale=scale,
            chromakey_hex="#00ff00",
            sfx_asset_id=sfx_id,
            license_tier=tier,  # type: ignore[arg-type]
        )
        inserts.append(ins)
        if sfx_id:
            audio_events.append(
                AudioEvent(
                    event_id=f"meme_sfx_{len(audio_events):02d}",
                    time_sec=round(t_s, 3),
                    duration_sec=round(sfx_dur, 3),
                    category=ev_cat,
                    asset_id=sfx_id,
                    gain_db=ev_gain,
                    duck_dialogue=True,
                    trigger_reason=f"meme_{mode}_{sig['kind']}",
                )
            )
        used_asset_ids.add(str(cand.get("asset_id") or asset_path))
        last_start_s = t_s
        used_dur += dur

    if bolly_pool and not any(event.category == "bollywood_meme_audio" for event in audio_events):
        audio_events.extend(audio_only_plan().audio_events)
    return MemePlanResult(
        inserts=inserts,
        audio_events=audio_events,
        warnings=warnings,
        blocked_creator_memes=blocked,
        candidates_considered=len(pool),
    )


def plan_memes(
    choices: CreativeChoices | dict[str, Any] | None,
    *,
    timeline_duration_s: float,
    shots: list[dict[str, Any]] | None = None,
    analyses: list[Any] | None = None,
    transcript_words: list[dict[str, Any]] | None = None,
    audio_peaks_s: list[float] | None = None,
    template_id: str = "",
    production_type: str = "",
    user_prompt: str = "",
    bollywood_sounds: bool | None = None,
    assets_root: Path | str | None = None,
) -> list[MemeInsert]:
    """Convenience wrapper returning just ``list[MemeInsert]``."""
    return plan_memes_with_report(
        choices,
        timeline_duration_s=timeline_duration_s,
        shots=shots,
        analyses=analyses,
        transcript_words=transcript_words,
        audio_peaks_s=audio_peaks_s,
        template_id=template_id,
        production_type=production_type,
        user_prompt=user_prompt,
        bollywood_sounds=bollywood_sounds,
        assets_root=assets_root,
    ).inserts
