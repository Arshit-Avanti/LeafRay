"""Offline static inventory of the pinned Herk source, no HTML execution."""
from hashlib import sha256
import csv
from pathlib import Path
import re
import sys

from leafray_stack.autonomous.cards import CARDS, EXTRA


def inspect(root, output):
    cards = sorted(root.glob("style-library/0*/cards/*/*.html"))
    if len(cards) != 406:
        raise ValueError("Expected the 406-card Herk revision")
    with output.open("w", encoding="utf8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["source", "sha256", "editable_slots", "dependencies", "offline_as_published",
                         "contract", "license_review", "adapter"])
        for path in cards:
            raw = path.read_bytes()
            text = raw.decode("utf8")
            slots = sorted(set(re.findall(r'data-slot=["\x27]([^"\x27]+)', text)))
            deps = set()
            if "tokens.css" in text:
                deps.add("tokens")
                text += (path.parents[2] / "tokens.css").read_text(encoding="utf8")
            for token in ("gsap", "fonts.googleapis.com", "three.js", "SplitText", "Math.random"):
                if token.lower() in text.lower():
                    deps.add(token)
            if re.search(r'<(?:img|video|audio|image)\b|url\(\s*["\x27]?(?!data:|#)[^)]*\.(?:png|jpg|webp|woff2)', text, re.I):
                deps.add("asset-review")
            remote = re.search(r'https?://(?!www.w3.org/)', text)
            contract = "data-composition-id" in text and "__timelines" in text
            key = path.stem.removeprefix("t2-lb-")
            adapted = path.parts[-4] == "02-kallaway" and path.stem.startswith("t2-lb-") and key in CARDS and key not in EXTRA
            writer.writerow([path.relative_to(root).as_posix(), sha256(raw).hexdigest(), "|".join(slots),
                             "|".join(sorted(deps)), "no" if remote else "unverified",
                             "timeline" if contract else "missing",
                             "kit grant, external assets excluded" if adapted else "kit grant, dependencies unapproved",
                             key if adapted else "disabled"])


if __name__ == "__main__":
    inspect(Path(sys.argv[1]), Path(sys.argv[2]))
