"""Compile time-coded dialogue highlights and reference metrics into Studio operations."""
import json
import re
from pydantic import BaseModel, Field, ConfigDict, model_validator
from typing import Literal

from .cards import CARDS, EFFECTS
from .research_director import MotionGraphicDecision, ShotPlan
from .speech_edit import token


class Beat(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    ms: int = Field(ge=0, le=120000)
    kind: Literal["explain", "suspense", "reaction", "score", "price", "title", "timer"]
    caption: str = Field(alias="copy", min_length=1, max_length=26)


    @model_validator(mode="after")
    def validate_value(self):
        pattern = {"score":r"(?:100|[1-9]\d?)%", "price":r"[₹$£€]\d{1,6}",
                   "timer":r"\d{1,2}:[0-5]\d"}.get(self.kind)
        if not self.caption.strip() or (pattern and not re.fullmatch(pattern,self.caption)):
            raise ValueError("Invalid timed display value")
        return self


class Direction(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    clear_at: int | None = Field(default=None, ge=0, le=120000)
    rhythm: list[float] = Field(min_length=1, max_length=12)
    zone: Literal["bottom_left","bottom_right","top_left","top_right","center_lower"]
    color: str = Field(pattern=r"^#[a-fA-F0-9]{6}$")
    beats: list[Beat] = Field(min_length=1, max_length=8)


class LocalDirection(Direction):
    # A valid transcript may have no useful graphic cues.
    beats: list[Beat] = Field(max_length=2048)


def spoken_values(words):
    """Recognize simple numeric phrases without replacing words in the transcript."""
    small = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    values = {k:i for i,k in enumerate(small)}
    values.update({k:10*i for i,k in enumerate("zero ten twenty thirty forty fifty sixty seventy eighty ninety".split())})
    for i,w in enumerate(words):
        unit = token(w["text"])
        if unit not in {"percent","rupees","प्रतिशत","रुपये"}:
            continue
        # Whisper commonly emits digits and the spoken unit separately.
        if i and re.fullmatch(r"[1-9][0-9]{0,5}", words[i-1]["text"]):
            digits = words[i-1]["text"]
            ms = round(words[i-1]["start"]*1000)
            if unit in ("rupees", "रुपये"):
                yield Beat(ms=ms, kind="price", copy="₹"+digits)
            elif int(digits) <= 100:
                yield Beat(ms=ms, kind="score", copy=digits+"%")
            continue
        start = i
        while start and i-start < 6 and token(words[start-1]["text"]) in {*values,"hundred","and"}:
            start -= 1
        keys = [token(x["text"]) for x in words[start:i]]
        if keys and keys[0] == "and":
            keys.pop(0)
            start += 1
        total = 0
        if len(keys)>=2 and keys[1]=="hundred" and 0 < values.get(keys[0],0) < 10:
            total = 100*values[keys[0]]
            keys = keys[2:]
            if keys and keys[0]=="and":
                keys.pop(0)
        if len(keys)==2 and values.get(keys[0],0)>=20 and 0<values.get(keys[1],0)<10:
            total += values[keys[0]]+values[keys[1]]
        elif len(keys)==1 and keys[0] in values:
            total += values[keys[0]]
        elif keys:
            continue
        if total and unit in ("rupees","रुपये"):
            yield Beat(ms=round(words[start]["start"]*1000),kind="price",copy=f"₹{total}")
        elif 0 < total <= 100:
            yield Beat(ms=round(words[start]["start"]*1000),kind="score",copy=f"{total}%")


def brief(words, style, title, *, critique=None):
    """Only selected timestamped phrases enter the operator's Studio brief."""
    events = list(spoken_values(words))
    keys = [token(w["text"]) for w in words]
    for i, word in enumerate(words):
        phrase = " ".join(keys[i:i+10])
        key = keys[i]
        event = None
        if phrase.startswith(("wait for it", "रुको", "guess what")):
            event = ("suspense", "Wait for it")
        elif key in {"really","wow","अरे","वाह"} and (not i or keys[i-1] != key):
            event = ("reaction", word["text"])
        elif key in {"first","पहले","step","how"}:
            parts = keys[i:i+5]
            while len(" ".join(parts)) > 26 or (parts and parts[-1] in {"the", "a", "and", "to"}):
                parts.pop()
            if parts:
                event = ("explain", " ".join(parts))
        elif re.fullmatch(r"[1-9]\d?%|100%", word["text"].strip(".,।")):
            event = ("score", word["text"].strip(".,।"))
        elif re.fullmatch(r"[₹$£€]\d{1,6}", word["text"].strip(".,।")):
            event = ("price", word["text"].strip(".,।"))
        elif re.fullmatch(r"\d{1,2}:[0-5]\d", word["text"]):
            event = ("timer", word["text"])
        if event:
            events.append(Beat(ms=round(word["start"]*1000), kind=event[0], copy=event[1]))
    schema = LocalDirection if title.startswith("Local dialogue ") and words else Direction
    if schema is LocalDirection:
        # Keep the complete local event list through shot planning. The operator
        # prompt and hosted Direction envelope retain their original limits.
        events.sort(key=lambda b: b.ms)
    direction = schema(rhythm=style["lengths"][:12], zone=style["clear_zone"],
                          color=(style["palette"] or ["#47EAC4"])[0], beats=events if schema is LocalDirection else events[:8])
    if (critique and critique.get("state") == "evaluated" and critique.get("observations")
            and critique.get("recommended_refinement") in {"remove_distracting_effects","reposition_or_upgrade_graphics"}):
        at = round(critique["observations"][0]["timestamp_s"] * 1000)
        if any(b.ms <= at <= b.ms+2400 for b in direction.beats):
            direction.clear_at = at
    text = title + "\nTimed edit " + direction.model_dump_json(by_alias=True)
    if schema is Direction and len(text) > 600:
        raise ValueError("Shorten the brief or select fewer dialogue events")
    return text


def apply_direction(plan, report, prompt, hub):
    match = re.search(r"(?m)^Timed edit (.+)$", prompt)
    if not match:
        return False
    schema = LocalDirection if prompt.startswith("Local dialogue ") else Direction
    direction = schema.model_validate_json(match[1])
    videos = [c for c in report.clips if c.asset_kind == "video"]
    if len(videos) != 1 or plan.aspect_ratio != "16:9":
        raise ValueError("Timed edits require one landscape dialogue master")
    clip = videos[0]
    end = clip.duration_ms
    beats = sorted(direction.beats, key=lambda b:b.ms)
    if end > 120000 or end < 2000 or (beats and beats[-1].ms >= end):
        raise ValueError("Event outside dialogue master")
    options = {"score":["stat-ring","lb-metric"], "price":["lb-price","lb-callout"],
               "explain":["lb-infocard","lb-pointer","section-kinetic","lb-callout"],
               "suspense":["section-reveal-mask","lb-callout"], "reaction":["bubble","lb-quote"],
               "title":["section-kinetic","section-pill"], "timer":["stat-timer","lb-callout"]}
    options = {k:[n for n in names if n in CARDS] for k,names in options.items()}
    priority = sorted(range(len(beats)), key=lambda i:beats[i].kind not in ("price","score","timer","explain"))
    if schema is LocalDirection:
        # Prefer the payoff over another repeated setup. Do not cover a
        # reaction during high motion with a large explanatory graphic.
        def editorial_priority(i):
            event = beats[i]
            numeric = event.kind in ("price", "score", "timer")
            nearby = [sample["motion"] for sample in getattr(clip, "samples", ())
                      if abs(sample["ms"] - event.ms) < 450]
            busy = max(nearby, default=0)
            return (0 if numeric else 1 if event.kind == "explain" else 2,
                    -event.ms if numeric else busy, event.ms)
        priority.sort(key=editorial_priority)
    chosen = []
    for i in priority:
        if (end-beats[i].ms >= 2000 and all(abs(beats[i].ms-beats[j].ms)>=2600 for j in chosen)
                and len(chosen)<3):
            chosen.append(i)
    chosen.sort()
    # Reserve large kinetic reveals for one short, grounded beat. Keep the
    # compact fallback independent per timestamp, including repeated values.
    choices = {}
    intent = prompt[:match.start()]
    for i in chosen:
        beat = beats[i]
        choices[i] = options[beat.kind].copy()
        # Preserve visible action during a spoken score unless a takeover was requested.
        if (beat.kind == "score" and intent.startswith("Local dialogue ")
                and not re.search(r"full[ -]?screen (score|ring)|score takeover", intent, re.I)):
            choices[i] = [n for n in ("lb-metric", "lb-chipstat") if n in CARDS] or choices[i]
        if len(beat.caption) <= 10 and beat.kind in ("title", "price", "reaction", "suspense"):
            choices[i].append("fx-forge")
            if beat.kind in ("title", "reaction", "suspense"):
                choices[i].append("fx-portal")
            if beat.kind == "price":
                choices[i].append("fx-windfall")
            requested = {"fx-windfall": r"money rain|cash prize|jackpot",
                         "fx-portal": r"energy portal|lightning|vortex",
                         "fx-forge": r"metallic|chrome|extruded"}
            for effect, pattern in requested.items():
                if effect in choices[i] and re.search(pattern, intent, re.I):
                    choices[i].insert(0, choices[i].pop(choices[i].index(effect)))
                    break
    # A validated prior critic can request an unobstructed shot. Never alter spoken values.
    for i in chosen:
        beat = beats[i]
        if direction.clear_at is not None and beat.ms <= direction.clear_at <= beat.ms+2400:
            choices[i] = ["lb-metric","lb-chipstat"] if beat.kind=="score" else ["lb-callout","lb-pointer"]
    design = {}
    if hub and chosen and hub.requests_remaining > 2:
        props = {}
        for i in chosen:
            props[str(i)] = {"type":"object","additionalProperties":False,"required":["card","label","accent"],
                "properties":{"card":{"enum":choices[i]},
                              "label":{"type":"string","minLength":1,"maxLength":36},
                              "accent":{"type":"string","pattern":"^#[0-9a-fA-F]{6}$"}}}
        schema = {"type":"object","properties":props,"required":list(props),"additionalProperties":False}
        result = hub.request_structured(task_kind="registry_direction", schema=schema, max_output_tokens=2200,
            prompt="Design each numbered timed graphic. Match footage and dialogue. Use a concise factual label "
                   "and a contrasting accent. Keep motion visible. For currency or scores give a descriptive label, never repeat the number. "
                   "Use at most one fx effect and only if the scene needs a dramatic reveal. "
                   + json.dumps({"effects": EFFECTS, "observed":clip.semantic_summary, "motion":clip.camera_motion_class,
                                 "style":direction.model_dump(exclude={"beats"}),
                                 "events":{i:beats[i].model_dump() for i in chosen}}, ensure_ascii=False))
        if result.ok and result.is_real_ai:
            design = result.payload
    # Only change framing at a measured scene boundary or speech event. Preserve every source frame.
    boundaries = [0]
    targets = sorted(set(clip.cuts_ms + [b.ms for b in beats]))
    # Keep a reaction or suspense hold independent of graphic placement.
    critical = [b.ms for b in beats if b.kind in ("reaction","suspense")]
    while len(boundaries) < 24:
        desired = boundaries[-1]+max(1800,min(7000,round(direction.rhythm[(len(boundaries)-1)%len(direction.rhythm)]*1000)))
        cuts = [t for t in targets if boundaries[-1]+1600 <= t <= end-1600]
        if not cuts:
            break
        near = min(cuts,key=lambda t:abs(t-desired))
        near = min([near]+[t for t in critical if t in cuts and t <= near+1300])
        boundaries.append(round(round(near*.03)*1000/30))
    shots = []
    for i,(a,b) in enumerate(zip(boundaries,boundaries[1:]+[end])):
        beat = next((e for e in beats if a-17 <= e.ms < b-17),None)
        kind = beat.kind if beat else ""
        role = "hook" if i==0 else "resolve" if b==end else "hero" if kind in ("price","score") else "detail"
        # Avoid a digital push on top of a moving camera. A short reaction
        # breathes without a zoom that would snap back before the punchline.
        zoom = {"reaction":1.12,"suspense":1.07,"explain":1.045}.get(kind,1)
        if getattr(clip, "camera_motion_class", "") in {"pan", "tilt", "handheld", "dynamic"} or (
                kind == "reaction" and b-a < 2100):
            zoom = 1
        shots.append(ShotPlan(asset_id=clip.asset_id,role=role,in_ms=a,out_ms=b,
            narrative_act={"hook":"opening","hero":"climax","resolve":"resolution"}.get(role,"development"),
            push_in_zoom=zoom,
            sfx_cue={"suspense":"riser","reaction":"pop","price":"chime"}.get(kind,"none"),
            rationale=f"{kind or 'scene'} at {a} ms, dialogue continuity and reference rhythm"))
    layers = []
    for k,i in enumerate(chosen):
        beat = beats[i]
        look = design.get(str(i),{})
        index = max(j for j,t in enumerate(boundaries) if t<=beat.ms+17)
        label = look.get("label",beat.kind.title())
        if token(label) and (token(label) in token(beat.caption) or token(beat.caption) in token(label)):
            label = ""
        card = look.get("card", choices[i][0])
        if card not in choices[i] or (card in EFFECTS and any(l.registry_id in EFFECTS for l in layers)):
            card = next(c for c in choices[i] if c in CARDS)
        if not look and (card in EFFECTS or (intent.startswith("Local dialogue ") and beat.kind == "explain")):
            label = ""
        layers.append(MotionGraphicDecision(enabled=True, registry_id=card,
            style="editorial_callout", shot_index=index, cue_ms=beat.ms, headline=beat.caption,
            placement=["opening_beat","mid_callout","climax_accent"][k], safe_zone=direction.zone,
            subline=label, accent_hex=look.get("accent",direction.color),
            rationale=("AI" if look else "Local")+" design at transcript "+str(beat.ms)+" ms"))
    plan.shots, plan.motion_layers = shots, layers
    plan.motion_graphics = layers[0] if layers else MotionGraphicDecision()
    plan.audio.beat_sync_cuts = False
    plan.audio.preserve_original_audio = True
    plan.audio.use_contextual_foley = True
    plan.audio.use_licensed_music = False
    plan.target_duration_s = end/1000
    plan.timed_dialogue = True
    if direction.clear_at is not None:
        plan.planning_notes.append(f"Preserve action at {direction.clear_at} ms with a compact overlay.")
    plan.research_reference_principle = "Reference lengths in seconds "+str(direction.rhythm)
    return True
