"""Conservative, local speech edits. Preserve source text alongside display text."""
from __future__ import annotations

from array import array
import io
from bisect import bisect_left, bisect_right
import math
import re
import unicodedata
import wave

from .transcript_edit import normalize_words, transcript_program


def align_words(words, wav_bytes=None, glossary=None):
    """Nudge a boundary only to a nearby voiced/silent edge in mono PCM16."""
    words = normalize_words(words)
    edges = []
    if wav_bytes:
        with wave.open(io.BytesIO(wav_bytes)) as stream:
            if stream.getsampwidth() != 2 or stream.getnchannels() != 1 or stream.getnframes() > stream.getframerate()*600:
                raise ValueError("Expected short mono PCM16")
            rate = stream.getframerate()
            samples = array("h", stream.readframes(stream.getnframes()))
        hop = max(1, rate//100)
        levels = [max(map(abs, samples[i:i+hop])) for i in range(0, len(samples), hop)]
        floor = max(90, min(900, sorted(levels)[len(levels)//10]*3)) if levels else 90
        voiced = False
        for i, level in enumerate(levels):
            if (level > floor) != voiced:
                voiced = not voiced
                edges.append((i*hop/rate, voiced))
    result = []
    for i, word in enumerate(words):
        lo = result[-1]["end"] if result else 0
        hi = words[i+1]["start"] if i+1 < len(words) else math.inf
        start = max(lo, word["start"])
        end = min(hi, word["end"])
        if hi <= start:
            raise ValueError("Ambiguous simultaneous speech")
        nearby = edges[bisect_left(edges, (start-.08, False)):bisect_right(edges, (end+.08, True))]
        for t, onset in nearby:
            if t < start-.08:
                continue
            if t > end+.08:
                break
            if onset and lo <= t < end-.06 and abs(t-word["start"]) <= .06:
                start = t
                break
        ends = [t for t, onset in nearby if not onset and start+.06 <= t <= hi and abs(t-word["end"]) <= .06]
        if ends:
            end = min(ends, key=lambda t: abs(t-word["end"]))
        if round(end,3) <= round(start,3):
            raise ValueError("Empty speech interval")
        source = word["text"]
        key = source.rstrip(".,!?।")
        display = (glossary or {}).get(key, key) + source[len(key):]
        result.append(dict(text=display, original=source, start=round(start, 3), end=round(end, 3)))
    return result


def token(text):
    return "".join(c for c in text.casefold() if unicodedata.category(c)[0] in "LMN")


def semantic_cut(asset_id, frame_count, words, *, protected=(), width=1920, height=1080):
    """Single-speaker take. An ambiguous proposal never authorizes itself."""
    words = normalize_words(words)
    if any(a["end"] > b["start"] for a,b in zip(words,words[1:])):
        raise ValueError("Overlapping speech requires review")
    if words[-1]["end"] > frame_count/30 + .034:
        raise ValueError("Transcript exceeds footage")
    spans = []
    for i, w in enumerate(words):
        if i == 0 or w["start"]-words[i-1]["end"] > .62 or re.search(r"[.!?।]$", words[i-1]["text"]):
            spans.append([])
        spans[-1].append(w)
    phrases = [[token(w["text"]) for w in span] for span in spans]
    guards = list(protected)
    for i, phrase in enumerate(phrases):
        if re.search(r"\b(wait for it|guess what|punchline|pause for laughs|drum roll)\b|रुको|ज़रा ठहर", " ".join(phrase)):
            guards.append((spans[i][0]["start"], spans[min(i+1,len(spans)-1)][-1]["end"]))
    removals = []
    def remove(start, end, kind):
        if end-start < .07 or any(a < end and b > start for a, b in guards):
            return
        removals.append((max(0, round(start*30)), min(frame_count, round(end*30)), kind))

    for i, (span, phrase) in enumerate(zip(spans, phrases)):
        a, b = span[0]["start"], span[-1]["end"]
        nxt = spans[i+1][0]["start"] if i+1 < len(spans) else frame_count/30
        following = phrases[i+1] if i+1 < len(spans) else []
        prev = spans[i-1][-1]["end"] if i else 0
        reason = None
        if " ".join(phrase) in ("mic check one two", "cut that out", "camera rolling", "माइक चेक", "sound check"):
            reason = "production aside"
        elif nxt-b < 3 and len(phrase) >= 4 and phrase == following and not span[-1]["text"].endswith(("!", "?")):
            reason = "duplicate take"
        elif (nxt-b < 3 and 3 <= len(phrase) < len(following) and following[:len(phrase)] == phrase
              and not re.search(r"[.!?।]$", span[-1]["text"])):
            reason = "unfinished restart"
        if reason:
            remove(max(prev, a-.08) if i else 0, max(b, nxt-.08), reason)
        else:
            for left, right in zip(span, span[1:]):
                key = token(left["text"])
                if (key in {"i","we","the","a","uh","um","मैं","हम","तो"} and key == token(right["text"])
                        and right["start"]-left["start"] < .42 and not left["text"].endswith(",")):
                    remove(left["start"], right["start"], "stutter")
            if nxt-b > 1.15 and i+1 < len(spans) and not span[-1]["text"].endswith(("?", "!", "…")):
                remove(b+.26, nxt-.16, "dead air")
    merged = []
    for a, b, kind in sorted(removals):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(b, merged[-1][1])
            merged[-1][2].append(kind)
        else:
            merged.append([a, b, [kind]])
    if sum(b-a for a,b,_ in merged) >= frame_count*.6:
        raise ValueError("Excessive removal requires review")
    decisions = [dict(id=str(i), reasons=kinds, cut=dict(start=a/30, end=b/30))
                 for i,(a,b,kinds) in enumerate(merged)]
    program = transcript_program(asset_id, frame_count, decisions, [c["id"] for c in decisions], width, height)
    mapped = []
    for word in words:
        mid = (word["start"]+word["end"])*15
        if any(a <= mid < b for a,b,_ in merged):
            continue
        shift = sum(b-a for a,b,_ in merged if b <= mid)/30
        first = max([word["start"]]+[b/30 for _,b,_ in merged if b <= mid])
        last = min([word["end"], frame_count/30]+[a/30 for a,_,_ in merged if a > mid])
        mapped.append(dict(text=word["text"], source_start=word["start"],
                           start=round(first-shift, 3), end=round(last-shift, 3)))
    return program, decisions, mapped
