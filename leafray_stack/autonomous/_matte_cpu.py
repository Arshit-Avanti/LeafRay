"""Private pipe worker. Input is packed pixels from the approved decoder only."""
from pathlib import Path
import struct
import sys
import time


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
    n, _, regions, centers = cv2.connectedComponentsWithStats(core.astype(np.uint8))
    main = regions[1:, cv2.CC_STAT_AREA].argmax() + 1
    if regions[main, cv2.CC_STAT_AREA] < .9 * core.sum():
        raise ValueError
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
        if overlap < .82:
            raise ValueError
        # Blend only where current evidence agrees to avoid trails around moving hands.
        mask = np.where(abs(aligned - mask) < .25, .7 * mask + .3 * aligned, mask)
    return mask, center, overlap


def composite(rgb, mask, back, front):
    import numpy as np

    base = rgb.astype(np.float32)
    for layer, visible in ((back, 1 - mask[..., None]), (front, 1)):
        if layer is not None:
            opacity = layer[..., 3:] / np.float32(255) * visible
            base += (layer[..., :3] - base) * opacity
    return np.rint(base).astype(np.uint8)


def main():
    source = sys.stdin.buffer
    w, h, count, bg, fg = struct.unpack('<HHB??', source.read(7))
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
        for rgb, under, over in zip(frames, back, front):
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
            worst = min(worst, iou)
            sys.stdout.buffer.write(np.rint(mask * 255).astype(np.uint8).tobytes())
            if bg or fg:
                sys.stdout.buffer.write(composite(rgb, mask, under, over).tobytes())
    sys.stdout.buffer.write(struct.pack('<dd', worst, elapsed))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
