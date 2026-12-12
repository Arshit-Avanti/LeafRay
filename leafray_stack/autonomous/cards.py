"""Approved, offline registry. Card IDs select code, text never supplies code."""
import html
import json
from pathlib import Path
import re

ROOT = Path(__file__).with_name("registry")
CARDS = {
    "badge": "feature or credential", "brace": "grouped concepts", "bracket": "technical focus",
    "bubble": "spoken aside", "checkmark": "verified completion", "dashed": "process",
    "flag": "milestone", "highlightbox": "key idea", "keycap": "keyboard shortcut",
    "pulse": "signal or rhythmic motion", "ribbon": "chapter", "underline": "emphasis",
    "banner": "news lower third",
}


def compose_card(name, spec):
    if name not in CARDS or spec.width < spec.height:
        raise ValueError("Unsupported card or canvas")
    if not re.fullmatch(r"#[a-fA-F0-9]{6}", spec.accent_hex):
        raise ValueError("Invalid accent")
    text = (ROOT / (name + ".html")).read_text(encoding="utf8")
    w, h, duration = spec.width, spec.height, spec.duration_s
    scale = min(w/1920, h/1080)
    headline = spec.headline.strip()[:26]
    detail = spec.subline.strip()[:54]
    if name == "banner":
        # JSON string literals inside script elements must not contain HTML delimiters.
        def literal(value):
            return json.dumps(value).replace("<", r"\u003c").replace(">", r"\u003e")
        text = text.replace('|| "Opening"', '|| '+literal(headline)).replace('|| "Chapter one"', '|| '+literal(detail))
        text = text.replace('data-duration="2.4"', f'data-duration="{duration}"')
        text = text.replace('data-width="1920" data-height="1080"', '')
        text = text.replace('data-width="1920"', f'data-width="{w}" data-fps="{spec.fps}"')
        text = text.replace('data-height="1080"', f'data-height="{h}"')
        text = text.replace('</head>', f'<style>body{{transform-origin:0 0;transform:scale({scale})}}</style></head>')
        return text, "hyperframes-registry:banner"

    css = (ROOT / "tokens.css").read_text(encoding="utf8")
    rgb = ", ".join(str(int(spec.accent_hex[i:i+2], 16)) for i in (1,3,5))
    css = css.replace("#37BDF8", spec.accent_hex).replace("55, 189, 248", rgb)
    text = text.replace("{{tokens}}", css)
    text = re.sub(r"\{\{(term|detail)\}\}", lambda m: html.escape(headline if m[1]=="term" else detail), text)
    key = re.search(r'data-composition-id="([^"]+)"', text)[1]
    text = text.replace('data-composition-id="'+key+'"', '')
    text = text.replace("<body>", f'<body style="margin:0;overflow:hidden"><div id="root" data-composition-id="root" '
                        f'data-width="{w}" data-height="{h}" data-duration="{duration}" data-fps="{spec.fps}" '
                        f'style="width:1920px;height:1080px;transform-origin:0 0;transform:scale({scale})">')
    text = text.replace("</body>", f"""</div><script>
    const card = window.__timelines["{key}"];
    const stage = document.getElementById("root");
    window.__timelines.root = {{seek(t) {{
      card.seek(Math.min(6.9, t * 4.1 / {duration}), false);
      stage.style.opacity = Math.max(0,Math.min(1,({duration}-t)/0.22));
    }}}};
    </script></body>""")
    return text, "herk:" + name


def select_graphic(plan, report, prompt, hub):
    """Select one reusable graphic only for a requested or planned callout."""
    from .research_director import MotionGraphicDecision
    from jsonschema import Draft202012Validator

    explicit = re.search(r"\b(?:reusable|registry|callout|lower third)\b", prompt, re.I)
    if re.search(r'(?im)^\s*(?:opening title|title)\s*:', prompt):
        return
    if (plan.aspect_ratio != "16:9" or not plan.shots or not hub
            or (not explicit and not any(x.style == "editorial_callout" for x in plan.motion_layers))
            or hub.requests_remaining <= 2):
        return
    subjects = {c.asset_id: c for c in report.clips}
    facts = [{"shot": i, "summary": subjects[s.asset_id].semantic_summary[:160],
              "motion": subjects[s.asset_id].camera_motion_class,
              "free_corner": subjects[s.asset_id].cleanest_overlay_zone,
              "role": s.role} for i, s in enumerate(plan.shots)]
    schema = {"type": "object", "additionalProperties": False, "properties": {
        "card": {"enum": list(CARDS) + ["none"]},
        "shot": {"type": "integer", "minimum": 0, "maximum": len(facts)-1},
        "title": {"type": "string", "minLength": 1, "maxLength": 26},
        "detail": {"type": "string", "maxLength": 54},
        "color": {"type": "string", "pattern": "^#[0-9A-Fa-f]{6}$"},
        "reason": {"type": "string", "minLength": 4, "maxLength": 160},
    }, "required": ["card", "shot", "title", "detail", "color", "reason"]}
    reply = hub.request_structured(
        task_kind="registry_direction", schema=schema, max_output_tokens=1600,
        prompt=("Choose a single reusable graphic for the named visual moment. Match the composition "
                "and subject, write concise accurate copy and pick a contrasting accent. No invented facts. "
                "Use none if inappropriate. " + json.dumps({"brief": prompt[:600], "options": CARDS,
                                                            "shots": facts}, ensure_ascii=False)))
    item = reply.payload
    if not (reply.ok and reply.is_real_ai and Draft202012Validator(schema).is_valid(item)):
        return
    if item["card"] == "none" or not item["title"].strip():
        return
    index = item["shot"]
    layer = MotionGraphicDecision(enabled=True, style="editorial_callout", registry_id=item["card"],
                                  headline=item["title"], subline=item["detail"], shot_index=index,
                                  placement="opening_beat" if index == 0 else "mid_callout",
                                  safe_zone=facts[index]["free_corner"], accent_hex=item["color"],
                                  rationale=item["reason"])
    plan.motion_layers = [layer] + [x for x in plan.motion_layers if x.placement != layer.placement][:2]
    plan.motion_graphics = layer
