"""Render approved components and verify distinct, visible, transparent motion plates."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from PySide6.QtGui import QImage
from leafray_stack.autonomous.creative_programmer import (
    CreativeAuthorSpec, author_and_verify_component, _resolve_node_exe,
)
from leafray_stack.autonomous.cards import CARDS, EXTRA, ROOT
from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS

CARDS = {key: value for key, value in CARDS.items() if key not in EXTRA}
OUT = Path(r"D:\LeafRayData\temp\v10\cards")


def render(name):
    spec = CreativeAuthorSpec(component_id="sample_"+name, creative_brief="Synthetic motion test",
                              width=640, height=360, duration_s=2.0, fps=12, headline="Creative rhythm",
                              subline="Color in motion", style_hints=[name])
    result = author_and_verify_component(spec, OUT/name, render_final=True)
    if not result.ok:
        raise ValueError((name, result.error[:120]))
    proof = dict(engine=result.engine, inspection=result.inspection,
                 sha256=sha256(result.artifact_path.read_bytes()).hexdigest())
    (OUT/name/"proof.json").write_text(json.dumps(proof))


def bounds(path):
    image = QImage(str(path)).convertToFormat(QImage.Format.Format_Alpha8)
    if image.isNull():
        raise ValueError(path)
    pixels = bytes(image.constBits())
    stride = image.bytesPerLine()
    rows = [pixels[y*stride:y*stride+image.width()] for y in range(image.height())]
    import re
    edges = [(y, m.start(), m.end()) for y, row in enumerate(rows)
             if (m := re.search(rb"[\x0b-\xff].*[\x0b-\xff]", row, re.S))]
    left, right = min(x for _, x, _ in edges), max(x for _, _, x in edges)
    top, bottom = edges[0][0], edges[-1][0]+1
    return dict(cx=(left+right)/2, cy=(top+bottom)/2, w=right-left, h=bottom-top, op=max(pixels)/255)


def verify():
    pairs, hashes = [], set()
    for name in CARDS:
        prefix = "sample_" + name
        proof = json.loads((OUT/name/"proof.json").read_text())
        stream = proof["inspection"]["ffprobe"]["streams"][0]
        frames = OUT/name/(prefix+"_frames")
        digest = sha256((OUT/name/(prefix+".webm")).read_bytes()).hexdigest()
        if stream["tags"]["alpha_mode"] != "1" or digest != proof["sha256"]:
            raise ValueError(name)
        hashes.add(sha256((frames/"f_0012.png").read_bytes()).digest())
        pairs.append([bounds(frames/f"f_{i:04d}.png") for i in (12,13)])
    result = subprocess.run([_resolve_node_exe(), str(ROOT/"seam-metrics.mjs"), json.dumps(pairs)],
                            check=True, capture_output=True, timeout=5, **SAFE_SUBPROCESS_KWARGS)
    metrics = dict(zip(CARDS, json.loads(result.stdout), strict=True))
    if len(hashes) != len(CARDS) or not all(m["visible"] for m in metrics.values()):
        raise ValueError(metrics)
    (OUT/"metrics.json").write_text(json.dumps(metrics, indent=2))
    print(len(metrics), "distinct visible alpha plates")


if __name__ == "__main__":
    if "--verify-only" not in sys.argv:
        OUT.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(render, CARDS))
    verify()
