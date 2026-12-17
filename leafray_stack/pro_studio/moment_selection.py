"""Bounded, local source measurements and editorial window ranking."""

from __future__ import annotations

from bisect import bisect_left
from math import ceil
from statistics import mean, median


ROLE_DURATION_S = {"prep": (1.2, 3.2), "process": (1.5, 4.2), "climax": (0.8, 3.0), "reveal": (2.0, 4.8)}


def occupancy_boxes(gray):
    """Locate rows of glyph-like strokes without recognizing their text."""
    import cv2

    height, width = gray.shape
    edges = cv2.Canny(gray, 65, 155)
    joined = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (9, 3)))
    contours, _ = cv2.findContours(joined, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if w < 16 or not 5 <= h <= height * 0.18 or w < h * 1.25:
            continue
        density = cv2.countNonZero(edges[y:y+h, x:x+w]) / (w * h)
        if 0.10 <= density <= 0.55:
            boxes.append([round(value, 4) for value in (x / width, y / height, (x+w) / width, (y+h) / height)])
    return sorted(boxes)[:48]


def measure_frame(gray, previous, t, dt):
    import cv2
    import numpy as np

    sharp = float(cv2.Laplacian(gray, cv2.CV_32F).var())
    clipped = float(np.mean((gray < 8) | (gray > 247)))
    flare = float(np.mean(np.clip((gray.astype(np.float32) - 205.0) / 50.0, 0.0, 1.0)))
    tiny = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    bits = np.packbits(tiny[:, 1:] > tiny[:, :-1]).tobytes()
    motion = 0.0
    vx = 0.0
    vy = 0.0
    radial_div = 0.0
    cut = False
    if previous is not None:
        delta = cv2.absdiff(gray, previous)
        delta_mean = float(delta.mean())
        cut = delta_mean > 34 and float(np.mean(delta > 35)) > 0.52
        if not cut and delta_mean > 10:
            histograms = [cv2.calcHist([image], [0], None, [32], [0, 256]) for image in (previous, gray)]
            cut = cv2.compareHist(*histograms, cv2.HISTCMP_BHATTACHARYYA) > 0.82
        points = None if cut else cv2.goodFeaturesToTrack(previous, 64, 0.025, 6)
        if points is not None:
            moved, status, _ = cv2.calcOpticalFlowPyrLK(previous, gray, points, None)
            if moved is not None and np.any(status):
                mask = status.astype(bool).ravel()
                pts = points.reshape(-1, 2)[mask]
                vectors = (moved.reshape(-1, 2)[mask] - pts)
                inv_dt = 1.0 / max(dt, 0.01)
                motion = float(np.percentile(np.linalg.norm(vectors, axis=1), 80)) * inv_dt
                vx = float(np.median(vectors[:, 0])) * inv_dt
                vy = float(np.median(vectors[:, 1])) * inv_dt
                hh, ww = gray.shape[:2]
                rel = pts - np.array([ww * 0.5, hh * 0.5], dtype=np.float32)
                rel_norm = np.linalg.norm(rel, axis=1) + 1e-4
                vec_norm = np.linalg.norm(vectors, axis=1)
                valid = vec_norm > 0.15
                if np.any(valid):
                    dots = np.sum((vectors[valid] / vec_norm[valid, None]) * (rel[valid] / rel_norm[valid, None]), axis=1)
                    radial_div = float(np.median(dots))
    return {"t": t, "sharp": sharp, "clipped": clipped, "flare": round(flare, 4),
            "flow": motion, "vx": round(vx, 3), "vy": round(vy, 3), "radial_div": round(radial_div, 4),
            "pose": 0.0, "cut": cut, "hash": int.from_bytes(bits, "big"), "occupied": occupancy_boxes(gray)}


def word_spans(words):
    return sorted((float(w["start"]), float(w["end"])) for w in words
                  if w.get("start") is not None and w.get("end") is not None and w["end"] > w["start"])


def resolve_word_edges(start, end, spans):
    """Expand endpoints to include complete words even in overlapped ASR spans."""
    for a, b in reversed(spans):
        if a < start < b:
            start = a
    for a, b in spans:
        if a < end < b:
            end = b
    return start, end


def cuts_words(start, end, spans):
    return any(a + 0.001 < edge < b - 0.001 for a, b in spans for edge in (start, end))


def score_windows(samples, duration, words, audio_levels, source_aspect, target_aspect, *, atmospheric=False, face=None):
    """Score scene-local windows with speech-safe endpoints and compact evidence."""
    if not samples or duration <= 0:
        return []
    spans = word_spans(words)
    pauses = [(b + c) / 2 for (_, b), (c, _) in zip(spans, spans[1:]) if c - b >= 0.18]
    cuts = sorted({0.0, duration, *(s["t"] for s in samples if s["cut"] and 0 < s["t"] < duration)})
    times = [s["t"] for s in samples]
    results = {}
    retained = min(source_aspect / target_aspect, target_aspect / source_aspect)
    crop = 0.55 + 0.45 * retained
    if face and abs(face[0 if source_aspect > target_aspect else 1] - 0.5) > retained * 0.48:
        crop *= 0.5

    for lo, hi in zip(cuts, cuts[1:]):
        scene = samples[bisect_left(times, lo):bisect_left(times, hi)]
        if not scene:
            continue
        boundaries = {lo, hi, *(p for p in pauses if lo < p < hi)}
        if hi - lo > 4.8:
            boundaries.update(lo + n * 1.5 for n in range(1, ceil((hi - lo) / 1.5)))
        for peak in sorted(scene, key=lambda s: s["flow"] + s["pose"], reverse=True)[:6]:
            boundaries.update((max(lo, peak["t"] - 1.25), min(hi, peak["t"] + 1.25)))
        safe = set()
        for boundary in boundaries:
            containing = next(((a, b) for a, b in spans if a < boundary < b), None)
            safe.update(containing or (boundary,))
        safe = sorted(t for t in safe if lo <= t <= hi)
        for i, start in enumerate(safe):
            for j in range(i + 1, bisect_left(safe, start + 4.801)):
                end = safe[j]
                if end - start < min(duration, 0.78) or cuts_words(start, end, spans):
                    continue
                frames = samples[bisect_left(times, start):bisect_left(times, end)]
                if not frames:
                    continue
                shot_hash = frames[len(frames)//2]["hash"]
                sharpness = median(s["sharp"] for s in frames)
                exposure = mean(s["clipped"] for s in frames)
                flow = max(s["flow"] for s in frames)
                pose = max(s["pose"] for s in frames)
                occupied = mean(sum((x2-x1)*(y2-y1) for x1,y1,x2,y2 in s["occupied"]) for s in frames)
                levels = audio_levels[int(start * 4):ceil(end * 4)]
                silent = bool(levels) and max(levels) < 0.004
                speech_integrity = 1.0 if spans or silent else None
                speech = sum(max(0, min(end,b) - max(start,a)) for a,b in spans) / (end-start)
                penalties = {}
                if sharpness < 35 and flow > 10:
                    penalties["severe_motion_blur"] = 0.22
                if exposure > 0.28:
                    penalties["clipped_exposure"] = 0.28 * exposure
                if occupied > 0.04:
                    penalties["heavy_baked_in_text"] = min(0.28, occupied * 2)
                if silent and not atmospheric:
                    penalties["dead_silence"] = 0.12
                signals = {"sharpness": min(1, sharpness / 280), "exposure": 1-exposure,
                           "lk_motion": min(1, flow / 65), "pose_velocity": min(1, pose / 180),
                           "speech_integrity": speech_integrity, "speech_coverage": min(1, speech), "crop_fit": crop}
                score = (0.24 * signals["sharpness"] + 0.20 * signals["exposure"] + 0.17 * signals["lk_motion"]
                         + 0.10 * signals["pose_velocity"] + 0.12 * crop + 0.08 * signals["speech_coverage"]
                         + 0.04 * (speech_integrity or 0) + 0.05 * min(1, (end-start) / 2.5) - sum(penalties.values()))
                key = round(start, 3), round(end, 3)
                results[key] = {"in": key[0], "out": key[1], "score": round(score, 4), "hash": shot_hash,
                                "signals": {k: round(v, 4) if v is not None else None for k, v in signals.items()}, "penalties": penalties}
    return sorted(results.values(), key=lambda w: (-w["score"], w["in"], w["out"]))
