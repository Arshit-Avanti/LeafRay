"""Explainable measurements over normalized RGB frames and original presentation times."""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from math import hypot
from statistics import mean, median, pstdev

from .footage import (
    Finding, Motion, Region, Representative, SalientRegion, Scene, Shot, SimilarShot,
    TimeRange, Transition, VisualEvidence, VisualQuality,
)

WIDTH, HEIGHT = 96, 64
FRAME_BYTES = WIDTH * HEIGHT * 3
GRID_WIDTH, GRID_HEIGHT = 16, 8


@dataclass
class Features:
    pts: int
    rgb: bytes
    grid: bytes
    luma: bytes
    average_rgb: tuple[float, float, float]
    quantiles: tuple[float, float, float]
    brightness: float
    dark: float
    bright: float
    sharpness: float
    saliency: SalientRegion | None
    dark_region: Region | None
    bright_region: Region | None
    dark_edge: bool


def _box(cells):
    if not cells:
        return None
    xs, ys = zip(*cells)
    return Region(x=min(xs) / GRID_WIDTH, y=min(ys) / GRID_HEIGHT,
                  width=(max(xs) - min(xs) + 1) / GRID_WIDTH,
                  height=(max(ys) - min(ys) + 1) / GRID_HEIGHT)


def describe(pts: int, rgb: bytes) -> Features:
    luma = bytes((54 * r + 183 * g + 19 * b) >> 8 for r, g, b in zip(rgb[::3], rgb[1::3], rgb[2::3]))
    histogram = Counter(luma)
    count = len(luma)
    cumulative = 0
    quantiles = []
    for value in range(256):
        cumulative += histogram[value]
        while len(quantiles) < 3 and cumulative >= count * (0.1, 0.5, 0.9)[len(quantiles)]:
            quantiles.append(value / 255)
    sharpness = pstdev(
        4 * luma[p] - luma[p - 1] - luma[p + 1] - luma[p - WIDTH] - luma[p + WIDTH]
        for y in range(1, HEIGHT - 1, 2) for x in range(1, WIDTH - 1, 2)
        for p in (y * WIDTH + x,)
    )
    grid = bytearray()
    light = bytearray()
    for y in range(0, HEIGHT, 8):
        for x in range(0, WIDTH, 6):
            indices = [(y + dy) * WIDTH + x + dx for dy in (1, 3, 5, 7) for dx in (1, 3, 5)]
            grid.extend(sum(rgb[p * 3 + c] for p in indices) // len(indices) for c in range(3))
            light.append(sum(luma[p] for p in indices) // len(indices))
    center = median(light)
    contrast = [abs(v - center) for v in light]
    saliency = None
    if max(contrast) >= 32:
        tagged = {(i % GRID_WIDTH, i // GRID_WIDTH) for i, v in enumerate(contrast)
                  if v >= max(26, max(contrast) * 0.62)}
        components = []
        while tagged:
            stack = [min(tagged)]
            tagged.remove(stack[0])
            component = []
            while stack:
                x, y = stack.pop()
                component.append((x, y))
                for neighbor in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if neighbor in tagged:
                        tagged.remove(neighbor)
                        stack.append(neighbor)
            components.append(component)
        primary = max(components, key=lambda group: sum(contrast[x + GRID_WIDTH * y] for x, y in group))
        box = _box(primary)
        prominence = sum(contrast[x + GRID_WIDTH * y] for x, y in primary) / max(1, sum(contrast))
        if prominence >= 0.13 and box.width * box.height <= 0.70:
            saliency = SalientRegion(
                box=box, prominence=prominence, confidence=min(0.78, prominence + 0.22),
                center_offset=hypot(box.x + box.width / 2 - 0.5, box.y + box.height / 2 - 0.5) / 0.708,
            )
    dark_cells = [(i % GRID_WIDTH, i // GRID_WIDTH) for i, v in enumerate(light) if v <= 20]
    bright_cells = [(i % GRID_WIDTH, i // GRID_WIDTH) for i, v in enumerate(light) if v >= 235]
    left = [light[y * GRID_WIDTH + x] for y in range(GRID_HEIGHT) for x in range(3)]
    right = [light[y * GRID_WIDTH + x] for y in range(GRID_HEIGHT) for x in range(GRID_WIDTH - 3, GRID_WIDTH)]
    inner = [v for i, v in enumerate(light) if 4 <= i % GRID_WIDTH <= 11]
    return Features(
        pts, rgb, bytes(grid), bytes(light), tuple(mean(grid[c::3]) for c in range(3)), tuple(quantiles),
        sum(luma) / (count * 255), sum(histogram[v] for v in range(21)) / count,
        sum(histogram[v] for v in range(235, 256)) / count, sharpness, saliency,
        _box(dark_cells), _box(bright_cells),
        (max(left) <= 20 or max(right) <= 20) and median(inner) >= 60,
    )


def distance(a: Features, b: Features) -> float:
    return sum(abs(x - y) for x, y in zip(a.grid, b.grid)) / (len(a.grid) * 255)


def _transitions(frames, coverage):
    deltas = [0.0] + [distance(a, b) for a, b in zip(frames, frames[1:])]
    events = {}
    ignored = set()
    for i in range(1, len(frames) - 1):
        if deltas[i] >= 0.20 and deltas[i + 1] >= 0.20 and distance(frames[i - 1], frames[i + 1]) <= 0.07:
            if frames[i + 1].pts - frames[i - 1].pts <= 450_000:
                ignored.update((i, i + 1))
    for i in range(1, len(frames)):
        a, b = frames[i - 1], frames[i]
        color_change = sum(abs(x - y) for x, y in zip(a.average_rgb, b.average_rgb)) / 765
        contrast_change = abs(a.quantiles[2] - a.quantiles[0] - b.quantiles[2] + b.quantiles[0])
        isolated_change = i + 1 < len(deltas) and max(deltas[i - 1], deltas[i + 1]) < deltas[i] * 0.28
        if i not in ignored and (deltas[i] >= 0.30 or (
            deltas[i] >= 0.15 and (max(color_change, contrast_change) >= 0.13 or isolated_change)
        )):
            events[i] = Transition(kind="hard_cut", boundary_us=b.pts, start_us=a.pts,
                                   end_us=min(coverage.end_us, b.pts + 1),
                                   confidence=min(0.98, 0.66 + deltas[i]), visual_change=deltas[i])

    start = 1
    while start < len(frames):
        if start in events or start in ignored or not 0.022 <= deltas[start] < 0.18:
            start += 1
            continue
        end = start
        while (end + 1 < len(frames) and end + 1 not in events and end + 1 not in ignored
               and 0.022 <= deltas[end + 1] < 0.18
               and frames[end + 1].pts - frames[start - 1].pts <= 1_600_000):
            end += 1
        a, b = frames[start - 1], frames[end]
        net = distance(a, b)
        path = sum(deltas[start:end + 1])
        color_change = sum(abs(x - y) for x, y in zip(a.average_rgb, b.average_rgb)) / 765
        if end - start >= 2 and b.pts - a.pts >= 280_000 and net >= 0.15 and net / path >= 0.77 and color_change >= 0.10:
            mid = (start + end) // 2
            events[mid] = Transition(kind="gradual", boundary_us=frames[mid].pts, start_us=a.pts,
                                     end_us=min(coverage.end_us, b.pts + 1),
                                     confidence=min(0.86, 0.45 + net), visual_change=net)
        start = end + 1
    return events


def _translation(a, b):
    """Require agreement across separated regions to infer global translation."""
    w = GRID_WIDTH
    tiles = [(range(x, x + 4), range(y, y + 2)) for x in (2, 6, 10) for y in (2, 4)]
    votes = []
    for xs, ys in tiles:
        original = [a[y * w + x] for y in ys for x in xs]
        if max(original) - min(original) < 24:
            continue
        errors = sorted(
            (sum(abs(src - b[(y + dy) * w + x + dx])
                 for src, (x, y) in zip(original, ((x, y) for y in ys for x in xs))), dx, dy)
            for dx in range(-2, 3) for dy in range(-2, 3)
        )
        best, dx, dy = errors[0]
        if errors[1][0] - best >= 12 and best <= 220:
            votes.append((dx, dy))
    if len(votes) >= 3:
        (dx, dy), count = Counter(votes).most_common(1)[0]
        if count >= 3 and count / len(votes) >= 0.6:
            return dx / w, dy / GRID_HEIGHT, count / len(tiles)
    return None


def _region_position(frame):
    region = frame.saliency.box
    return region.x + region.width / 2, region.y + region.height / 2


def _motion(frames):
    changes, shifts, prominence_shifts = [], [], []
    for a, b in zip(frames, frames[1:]):
        change = distance(a, b)
        changes.append(change)
        elapsed = (b.pts - a.pts) / 1_000_000
        if 0.014 <= change < 0.22 and elapsed <= 0.65:
            shift = _translation(a.luma, b.luma)
            if shift is not None:
                shifts.append((shift[0] / elapsed, shift[1] / elapsed, shift[2]))
        if a.saliency and b.saliency and elapsed <= 0.65:
            ax, ay = _region_position(a)
            bx, by = _region_position(b)
            prominence_shifts.append(hypot(bx - ax, by - ay) / elapsed)
    avg = mean(changes) if changes else 0.0
    motion = Motion(
        normalized_pixel_change=avg,
        classification="insufficient_samples" if not changes else "dynamic" if avg >= 0.024 else "static",
        classification_confidence=min(0.93, 0.24 + min(0.48, len(changes) / 12)
                                      + min(0.21, 7 * abs(avg - 0.024))) if changes else 0.0,
        translation_samples=len(shifts),
        translation_x_per_second=median(s[0] for s in shifts) if shifts else None,
        translation_y_per_second=median(s[1] for s in shifts) if shifts else None,
        translation_agreement=mean(s[2] for s in shifts) if shifts else None,
        saliency_displacement_per_second=median(prominence_shifts) if prominence_shifts else None,
    )
    vectors = [(x, y) for x, y, _ in shifts if hypot(x, y) >= 0.07]
    shake = sum(ax * bx + ay * by < -0.003 for (ax, ay), (bx, by) in zip(vectors, vectors[1:]))
    return motion, shake >= 2 and shake >= len(vectors) / 2


def _freeze_ranges(frames, end_us):
    start = 0
    for i in range(1, len(frames) + 1):
        if i == len(frames) or frames[i].rgb != frames[i - 1].rgb:
            if i - start >= 4 and frames[i - 1].pts - frames[start].pts >= 650_000:
                yield frames[start].pts, frames[i].pts if i < len(frames) else end_us
            start = i


def _blank(frame):
    return all(max(frame.grid[c::3]) - min(frame.grid[c::3]) <= 10 for c in range(3))


def _describe_shot(frames, index, end_us, last):
    start_us = frames[0].pts
    q10, q50, q90 = [median(f.quantiles[i] for f in frames) for i in range(3)]
    sharpness = median(f.sharpness for f in frames)
    black = mean(f.brightness <= 0.03 and f.dark >= 0.98 for f in frames)
    blank = mean(_blank(f) for f in frames)
    quality = VisualQuality(
        luminance_mean=mean(f.brightness for f in frames), luminance_p10=q10, luminance_p50=q50,
        luminance_p90=q90, contrast_p90_p10=q90 - q10,
        dark_fraction=mean(f.dark for f in frames), bright_fraction=mean(f.bright for f in frames),
        black_frame_fraction=black, blank_frame_fraction=blank, sharpness_laplacian=sharpness,
        color_variation=mean(pstdev(f.average_rgb[c] for f in frames) for c in range(3)) / 255,
    )
    motion, shake = _motion(frames)
    mid = (start_us + end_us) / 2
    representative = max(frames, key=lambda f: (
        min(1, f.sharpness / 26) + (f.quantiles[2] - f.quantiles[0])
        - f.dark * 0.6 - f.bright * 0.4 - abs(f.pts - mid) / (end_us - start_us),
        -f.pts,
    ))
    shot = Shot(
        index=index, start_us=start_us, end_us=end_us, duration_us=end_us - start_us,
        sampled_frames=len(frames), previous_shot=index - 1 if index else None,
        next_shot=None if last else index + 1, quality=quality, motion=motion,
        representative=Representative(pts_us=representative.pts, frame_sha256=sha256(representative.rgb).hexdigest(),
                                      saliency=representative.saliency, dark_region=representative.dark_region,
                                      bright_region=representative.bright_region),
    )
    findings = []
    for condition, kind, confidence, basis in (
        (sharpness < 7 and quality.contrast_p90_p10 > 0.12, "possible_soft_focus", 0.55, "low_laplacian_spread"),
        (quality.dark_fraction >= 0.60, "dark_tone", 0.92, "dark_pixel_fraction"),
        (quality.bright_fraction >= 0.60, "bright_tone", 0.92, "bright_pixel_fraction"),
        (shake, "possible_camera_shake", 0.55, "global_translation_reversals"),
        (mean(f.dark_edge for f in frames) >= 0.75, "possible_edge_obstruction", 0.45, "persistent_dark_side_band"),
        (black >= 0.80 or blank >= 0.90, "review_quality", 0.72, "predominantly_black_or_blank"),
        (sharpness >= 16 and quality.contrast_p90_p10 >= 0.22 and black < 0.10,
         "candidate_detail", 0.55, "visible_contrast_and_edges"),
    ):
        if condition:
            findings.append(Finding(start_us=start_us, end_us=end_us, kind=kind, confidence=confidence, basis=basis))
    for kind, condition in (
        ("black", lambda f: f.brightness <= 0.03 and f.dark >= 0.98),
        ("blank", _blank),
    ):
        first = None
        for i, frame in enumerate(frames):
            matched = condition(frame)
            if matched:
                first = frame.pts if first is None else first
                if i != len(frames) - 1:
                    continue
            if first is not None:
                finish = end_us if matched else frame.pts
                findings.append(Finding(start_us=first, end_us=finish, kind=kind,
                                        confidence=0.85, basis="sampled_luminance_and_color"))
                first = None
    for a, b in _freeze_ranges(frames, end_us):
        findings.append(Finding(start_us=a, end_us=b, kind="possible_freeze", confidence=0.75,
                                basis="identical_sampled_pixels"))
    return shot, representative, findings


def _assemble_shots(groups, coverage):
    shots, representatives, findings = [], [], []
    for i, group in enumerate(groups):
        last = i == len(groups) - 1
        end_us = coverage.end_us if last else groups[i + 1][0].pts
        shot, rep, flags = _describe_shot(group, i, end_us, last)
        shots.append(shot)
        representatives.append(rep)
        findings.extend(flags)
    return shots, representatives, findings


def _similarity(shots, representatives, groups):
    anchors = [tuple(group[(len(group) - 1) * fraction // 4] for fraction in (0, 1, 2, 3, 4))
               for group in groups]
    matches = []
    for index, frame in enumerate(representatives[1:], 1):
        # Filter on channel means before the spatial comparison and limit prior candidates.
        candidates = sorted(
            (sum(abs(x - y) for x, y in zip(rep.average_rgb, frame.average_rgb)), i)
            for i, rep in enumerate(representatives[:index])
        )[:24]
        scores = [(distance(frame, representatives[i]), i) for color_distance, i in candidates if color_distance <= 75]
        if not scores:
            continue
        score, earlier = min(scores)
        if score <= 0.13:
            duration_match = min(shots[index].duration_us, shots[earlier].duration_us) / max(
                shots[index].duration_us, shots[earlier].duration_us
            )
            sequence = mean(distance(a, b) for a, b in zip(anchors[index], anchors[earlier]))
            kind = "near_duplicate" if max(score, sequence) <= 0.04 and duration_match >= 0.55 else "similar"
            matches.append(SimilarShot(shot=index, earlier_shot=earlier,
                                       similarity=1 - (score + sequence) / 2, kind=kind))
    return matches


def _scenes(shots, reps, events):
    scene_starts = [0]
    for i, event in enumerate(events, 1):
        if event.kind == "gradual" or (event.visual_change >= 0.33 and distance(reps[i - 1], reps[i]) >= 0.27):
            scene_starts.append(i)
    return [Scene(first_shot=start, last_shot=finish - 1, start_us=shots[start].start_us,
                  end_us=shots[finish - 1].end_us, confidence=0.60 if len(scene_starts) > 1 else 0.48)
            for start, finish in zip(scene_starts, [*scene_starts[1:], len(shots)])]


def assemble(frames, coverage: TimeRange, interval_us: int, source_size, decoded_end_us):
    transitions = _transitions(frames, coverage)
    boundaries = [0, *sorted(transitions), len(frames)]
    groups = [frames[a:b] for a, b in zip(boundaries, boundaries[1:])]
    shots, representatives, findings = _assemble_shots(groups, coverage)
    similarity = _similarity(shots, representatives, groups)
    for match in similarity:
        if match.kind == "near_duplicate":
            shot = shots[match.shot]
            findings.append(Finding(start_us=shot.start_us, end_us=shot.end_us, kind="possible_redundancy",
                                    confidence=min(0.80, match.similarity), basis="matched_spatial_samples_and_duration"))
    events = [transitions[i] for i in boundaries[1:-1]]
    return VisualEvidence(
        sample_interval_us=interval_us, sample_pts_us=[f.pts for f in frames], decoded_end_us=decoded_end_us,
        source_width=source_size[0], source_height=source_size[1], shots=shots,
        scenes=_scenes(shots, representatives, events), transitions=events, similarities=similarity,
        findings=sorted(findings, key=lambda f: (f.start_us, f.kind)),
    ), representatives
