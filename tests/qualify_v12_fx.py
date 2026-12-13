"""Offline synthetic Chromium, shader, random-access and VP9 alpha qualification."""
import json
from pathlib import Path
import tempfile
import time
import threading

import psutil
from PIL import Image

from leafray_stack.autonomous.cards import EFFECTS
from leafray_stack.autonomous.creative_programmer import CreativeAuthorSpec, author_and_verify_component


def qualify():
    out = Path(tempfile.mkdtemp(prefix="v12-fx-", dir=r"D:\LeafRayData\temp"))
    print(out, flush=True)
    proc = psutil.Process()
    stop = threading.Event()
    peaks = []

    def sample():
        while not stop.wait(.1):
            total = 0
            for child in [proc, *proc.children(recursive=True)]:
                try:
                    total += child.memory_info().rss
                except psutil.Error:
                    pass
            peaks.append(total)

    threading.Thread(target=sample, daemon=True).start()
    results = {}
    for name, title, color in zip(EFFECTS, ["FINAL", "RUSH", "₹499"], ["#ffc455", "#19cafe", "#fec853"], strict=True):
        spec = CreativeAuthorSpec(component_id=name, creative_brief="Synthetic rendering test",
                                  width=960, height=540, duration_s=2, fps=12, safe_zone="center",
                                  headline=title, accent_hex=color, style_hints=[name])
        start = time.monotonic()
        peaks.clear()
        r = author_and_verify_component(spec, out)
        print(name, r.ok, r.error, flush=True)
        assert r.ok and name in r.engine
        probe = r.inspection["probe"]
        assert probe["repeatSeek"] and .002 < probe["midAlphaFraction"] < .65
        stream = r.inspection["ffprobe"]["streams"][0]
        assert stream["codec_name"] == "vp9" and stream["tags"]["alpha_mode"] == "1"
        frames = sorted((out/(name+"_frames")).glob("*.png"))
        assert len(frames) == 24
        with Image.open(frames[8]) as a, Image.open(frames[16]) as b:
            assert a.tobytes() != b.tobytes() and a.getchannel("A").getextrema() == (0, 255)
        results[name] = dict(seconds=round(time.monotonic()-start, 3), peak_tree_rss_bytes=max(peaks),
                             sha=r.source_sha256, inspection=r.inspection)
        (out/"report.json").write_text(json.dumps(results, indent=2), encoding="utf8")
    stop.set()


if __name__ == "__main__":
    qualify()
