"""Offline qualification of pinned originals. No executable downloads or live registry scanning."""
import csv
import sys
from hashlib import sha256
import json
from pathlib import Path
import re

from leafray_stack.autonomous.cards import CARDS, EXTRA, ROOT
from leafray_stack.autonomous.creative_programmer import CreativeAuthorSpec, author_and_verify_component

BASE = Path(r"D:\LeafRayData\temp")
SOURCE = BASE/"v10/herk-edit-kit"
OUT = BASE/"v11/cards"
VALUES = {"overview-orgchart": "Flight test", "lb-comparemini": "Paper", "stat-counterpill": "128", "stat-ring": "72%", "stat-timer": "00:45", "lb-price": "₹499"}
CDN = "https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"


def localize(row):
    path = SOURCE/row["source"]
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != row["sha256"]:
        raise ValueError("digest")
    if (row["dependencies"] != "fonts.googleapis.com|gsap|tokens" or row["contract"] != "timeline"
            or path.parts[-4] != "02-kallaway"):
        raise ValueError("dependency or theme")
    name = path.stem[3:]
    t = raw.decode("utf8").replace(CDN, "./vendor/gsap.min.js")
    t = t.replace('<link rel="stylesheet" href="../../tokens.css" />', "<style>{{tokens}}</style>")
    t = t.replace(' xmlns="http://www.w3.org/2000/svg"', '')
    if "{{tokens}}" not in t or re.search(r"https?:|@import|Math.random|<img|<video|<audio|\.innerHTML|\.outerHTML", t, re.I):
        raise ValueError("active or remote dependency")
    slots = set(filter(None,row["editable_slots"].split("|")))
    if name == "stat-timer":
        t = t.replace(">minutes<", ">{{minutes}}<").replace(">seconds<", ">{{seconds}}<")
    if name == "lb-comparemini":
        for old,new in (("2.4x","{{term}}"), ("With AI",""), ("1.0x","{{detail}}"), ("Without AI",""), ("VS","{{versus}}")):
            t = t.replace(">"+old+"<", ">"+new+"<")
    if name in VALUES:
        t = t.replace('class="currency">$','class="currency">').replace('class="price-val">497','class="price-val">{{term}}')
        t = t.replace('class="per">/yr','class="per">').replace('data-pct="68"', 'data-pct="{{pct}}"')
    elif slots not in ({"term", "detail"}, {"headline", "kicker"}, {"name", "role"}) and name != "section-kinetic":
        raise ValueError("requires typed inputs")
    if name == "section-kinetic":
        for i, word in enumerate(["The", "Future", "Is", "Adaptive"]):
            t = t.replace(">"+word+"</span>", ">{{word%d}}</span>" % i)
        slots.remove("headline")
    for slot in slots:
        value = {"title":"", "root":"{{term}}","c1":"{{branch0}}", "c2":"{{branch1}}","c3":"{{branch2}}",
                 "c1_sub":"", "c2_sub":"", "c3_sub":"", "term": "{{term}}", "headline": "{{term}}", "name": "{{term}}", "stat": "{{term}}",
                 "detail": "{{detail}}", "role": "{{detail}}", "label": "{{detail}}",
                 "kicker": "" if name in VALUES else "{{detail}}", "source": ""}[slot]
        if name == "lb-price" and slot == "term":
            value = ""
        pat = r'(<(\w+)[^>]*data-slot="'+slot+r'"[^>]*>)(.*?)(</\2>)'
        if not re.search(pat, t, re.S) or re.search(r"<(?!/?em>)", re.search(pat,t,re.S)[3]):
            raise ValueError("nested slot")
        t = re.sub(pat, lambda m:m[1]+value+m[4], t, flags=re.S)
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    body = t.split("<body>")[1].split("<script")[0]
    if re.sub(r"<[^>]*>|\{\{\w+\}\}|\s|00|&ldquo;|&#8220;|&#8212;|[?#:]", "", body):
        raise ValueError("unbound illustration")
    if re.search(r"(?i)enrolled|tuition|learners|followers|academy|enrollment|certification|chapter 0|ais institute", t.split("<script")[-1]):
        raise ValueError("script illustration")
    t = t.replace("{{versus}}","VS").replace("{{minutes}}","minutes").replace("{{seconds}}","seconds")
    return name, "\n".join(line.rstrip() for line in t.splitlines()).strip()+"\n"


def qualify():
    OUT.mkdir(parents=True, exist_ok=True)
    incremental = "--additional" in sys.argv
    report = json.loads((ROOT/"batch-review.json").read_text()) if incremental else {}
    accepted = dict(EXTRA) if incremental else {}
    seen = {v["midpoint"] for v in accepted.values()}
    with (ROOT/"inventory.csv").open(encoding="utf8") as stream:
        rows = [r for r in csv.DictReader(stream) if r["adapter"] == "disabled"]
    if len(rows) != 394 or (SOURCE/"licenses/PIPELINE-USE-PERMISSION.txt").read_text().strip() != (ROOT/"PIPELINE-USE-PERMISSION.txt").read_text().strip():
        raise ValueError("Unverified grant or inventory")
    for row in sorted(rows, key=lambda r: (Path(r["source"]).stem[3:] not in VALUES, r["source"])):
        source = row["source"]
        if incremental and (Path(source).stem[3:] in accepted or Path(source).stem[3:] not in {"stat-timer","lb-comparemini","overview-orgchart"}):
            continue
        try:
            name, template = localize(row)
        except (ValueError, KeyError, IndexError) as exc:
            report[source] = str(exc)
            continue
        purpose = name.replace("-", " ").replace("lt ", "speaker ").replace("lb ", "label ")
        entry = dict(source=source, purpose=purpose, template=sha256(template.encode()).hexdigest())
        target = ROOT/(name+".html")
        if target.exists() and target.read_text(encoding="utf8") != template:
            raise ValueError("Revision conflict")
        if not target.exists():
            target.write_text(template, encoding="utf8")
        CARDS[name] = purpose
        EXTRA[name] = entry
        spec = CreativeAuthorSpec(component_id="demo", creative_brief="Round results", width=640, height=360,
                                  duration_s=2, fps=12, headline=VALUES.get(name, "Final round starts now"),
                                  subline={"overview-orgchart":"Build|Launch|Score","lb-comparemini":"Drone"}.get(name,"The last challenge"), style_hints=[name])
        folder = OUT/name
        result = author_and_verify_component(spec, folder, render_final=True)
        reason = result.error[:100] or "failed rendering"
        if result.ok and result.engine.endswith("herk:"+name):
            stream = result.inspection["ffprobe"]["streams"][0]
            frames = folder/"demo_frames"
            digest = sha256((frames/"f_0012.png").read_bytes()).hexdigest()
            if (stream["tags"].get("alpha_mode") == "1" and digest not in seen and
                    digest != sha256((frames/"f_0002.png").read_bytes()).hexdigest()):
                seen.add(digest)
                entry.update(midpoint=digest, rendered=sha256(result.artifact_path.read_bytes()).hexdigest())
                accepted[name] = entry
                report[source] = name
                print(len(accepted), name, flush=True)
                continue
            reason = "duplicate or static"
        report[source] = reason
        # No automatic promotion. Only verified manifest entries are available to Studio.
    (OUT/"report.json").write_text(json.dumps(report, indent=2))
    (OUT/"qualified.json").write_text(json.dumps(accepted, indent=2)+"\n")


if __name__ == "__main__":
    qualify()
