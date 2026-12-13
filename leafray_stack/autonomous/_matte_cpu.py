"""Private pipe worker. Input is packed pixels from the approved decoder only."""
from pathlib import Path
import struct
import sys
import time


def scene_change(previous, current):
    """Catch unannounced cuts, including similar hues with different layouts."""
    import cv2

    def proxy(rgb):
        return cv2.resize(rgb, (80, 45), interpolation=cv2.INTER_AREA)

    def histogram(rgb):
        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
        return cv2.calcHist([hsv], [0, 1], None, [24, 16], [0, 180, 0, 256])

    a, b = proxy(previous), proxy(current)
    change = cv2.absdiff(a, b).mean()
    return change >= 68 or (change >= 22 and cv2.compareHist(
        histogram(a), histogram(b), cv2.HISTCMP_BHATTACHARYYA) >= .42)


def refine_edges(mask, rgb):
    """Small local linear luminance guide, confined to uncertain silhouette pixels."""
    import cv2
    import numpy as np

    guide = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255

    def mean(image):
        return cv2.blur(image, (5, 5))

    luma, alpha = mean(guide), mean(mask)
    covariance = mean(guide * mask) - luma * alpha
    slope = covariance / (mean(guide * guide) - luma * luma + .0025)
    estimate = mean(slope) * guide + mean(alpha - slope * luma)
    # Bounded pull toward an image edge. Do not invent foreground outside support.
    weight = 4 * mask * (1 - mask)
    return np.clip(mask + weight * np.clip(estimate - mask, -.15, .15), 0., 1.)


def stabilize(mask, previous):
    """Reject an entire effect window on ambiguity or inconsistent motion."""
    import cv2
    import numpy as np

    if not np.isfinite(mask).all() or mask.min() < 0 or mask.max() > 1:
        raise ValueError
    core = mask > .5
    area = core.mean()
    if not .035 < area < .88 or np.mean((mask > .2) & (mask < .8)) > min(.16, area * .5):
        raise ValueError
    n, labels, regions, centers = cv2.connectedComponentsWithStats(core.astype(np.uint8))
    main = regions[1:, cv2.CC_STAT_AREA].argmax() + 1
    if regions[main, cv2.CC_STAT_AREA] < .9 * core.sum():
        raise ValueError
    # Suppress isolated false positives before they can become bright rim lights.
    support = cv2.GaussianBlur((labels == main).astype(np.float32), (0, 0), max(1., mask.shape[0]/150))
    mask = np.where(support > .001, mask, 0.)
    core = mask > .5
    center = centers[main]
    overlap = 1.
    if previous is not None:
        old, origin = previous
        delta = center - origin
        if np.linalg.norm(delta / mask.shape[::-1]) > .085:
            raise ValueError
        aligned = cv2.warpAffine(old, np.float32([[1, 0, delta[0]], [0, 1, delta[1]]]),
                                 mask.shape[::-1])
        prior = aligned > .5
        overlap = float((prior & core).sum() / (prior | core).sum())
        # A small but locally severe occlusion (e.g. a hand over the face)
        # can pass global IoU. Reject a lost/added solid patch as well.
        disagreement = ((aligned > .85) & (mask < .15)) | ((aligned < .15) & (mask > .85))
        radius = max(2, round(mask.shape[0] * .045))
        if overlap < .82 or cv2.distanceTransform(
                disagreement.astype(np.uint8), cv2.DIST_L2, 3).max() > radius:
            raise ValueError
        # Blend only where current evidence agrees to avoid trails around moving hands.
        mask = np.where(abs(aligned - mask) < .25, .7 * mask + .3 * aligned, mask)
    return mask, center, overlap


def rim_light(base, mask, color, phase):
    """Highlight the moving silhouette, keeping the subject core and front plate clear."""
    import cv2
    import numpy as np

    h, w = mask.shape
    fine = cv2.GaussianBlur(mask, (0, 0), max(.9, h / 150))
    wide = cv2.GaussianBlur(mask, (0, 0), h / 28)
    # A travelling specular accent over a softer rim. No random state or optical flow drift.
    y, x = np.ogrid[:h, :w]
    band = np.exp(-((y/h + .16*x/w - (1.45*phase-.15))/.16)**2)
    strength = np.sin(np.pi*phase)**.65 if 0 < phase < 1 else 0
    edge = (1-mask)*(1.45*fine + .85*wide) + mask*.55*(1-fine)
    light = np.clip(edge*(.75+band)*strength, 0, 1).astype(np.float32)[..., None]
    tint = np.asarray(color, np.float32)/255
    shaded = base*(1-.36*strength*(1-mask[..., None]))
    return shaded + (255-shaded)*light*tint


def composite(rgb, mask, back, front, rim=None, phase=.5):
    import cv2
    import numpy as np

    base = rgb.astype(np.float32)
    for index, (layer, visible) in enumerate(((back, 1 - mask[..., None]), (front, 1))):
        if index == 1 and rim is not None:
            base = rim_light(base, mask, rim, phase)
        if layer is not None:
            opacity = layer[..., 3:] / np.float32(255) * visible
            base += (layer[..., :3] - base) * opacity
            if index == 0:
                # Only visible, premultiplied VFX light can spill onto the inner rim.
                spill = cv2.GaussianBlur(layer[..., :3] * opacity, (0, 0), max(1., len(mask)/120))
                edge = mask - cv2.erode(mask, np.ones((5, 5), np.uint8))
                base += (1 - base / 255) * spill * edge[..., None] * .28
    return np.rint(np.clip(base, 0, 255)).astype(np.uint8)


def main():
    source = sys.stdin.buffer
    w, h, count, bg, fg, glow, color, cuts = struct.unpack('<HHB???3sQ', source.read(19))
    weights = source.read(250177)
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / '.venv' / 'matte'))
    import cv2
    import numpy as np
    import mediapipe as mp

    cv2.setNumThreads(1)
    if mp.__version__ != '0.10.35':
        raise RuntimeError

    def read(channels):
        return np.frombuffer(source.read(count*h*w*channels), np.uint8).reshape(count,h,w,channels)

    frames = read(3)
    back = read(4) if bg else [None] * count
    front = read(4) if fg else [None] * count
    prior = None
    worst = 1.
    elapsed = 0.
    opts = mp.tasks.vision.ImageSegmenterOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=weights,
                                         delegate=mp.tasks.BaseOptions.Delegate.CPU))
    with mp.tasks.vision.ImageSegmenter.create_from_options(opts) as engine:
        for index, (rgb, under, over) in enumerate(zip(frames, back, front)):
            if cuts & (1 << index):
                prior = None
            elif index and scene_change(frames[index - 1], rgb):
                # Never let an effect span an unexpected cut or switch its subject.
                return 3
            frame = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            start = time.perf_counter()
            result = engine.segment(frame)
            elapsed += time.perf_counter() - start
            raw = result.confidence_masks[0].numpy_view().reshape(h, w).copy()
            try:
                mask, center, iou = stabilize(raw, prior)
            except ValueError:
                return 3
            prior = mask, center
            mask = refine_edges(mask, rgb)
            worst = min(worst, iou)
            sys.stdout.buffer.write(np.rint(mask * 255).astype(np.uint8).tobytes())
            if bg or fg or glow:
                phase = index/(count-1) if count > 1 else .5
                output = composite(rgb, mask, under, over, tuple(color) if glow else None, phase)
                sys.stdout.buffer.write(output.tobytes())
    sys.stdout.buffer.write(struct.pack('<dd', worst, elapsed))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
