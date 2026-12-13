"""Run math under ag02 Python and opt-in isolated probe under worker Python."""
import os
from pathlib import Path
import unittest

from leafray_stack.autonomous.matting import MatteRejected, segment
from leafray_stack.autonomous._matte_cpu import composite, stabilize

try:
    import numpy as np
    import cv2
except ImportError:
    np = None


class MatteLimits(unittest.TestCase):
    def test_invalid_buffers(self):
        for args in [(b'', 640, 360), (b'bad', 640, 360), (b'', 900, 400),
                     (bytes(128*72*3*61), 128, 72), (bytes(128*72*3), 128, 72, b'bad')]:
            with self.assertRaises(MatteRejected):
                segment(*args)

    @unittest.skipUnless(os.getenv('LEAFRAY_V12_MATTE') == '1', 'Requires prepared public fixture')
    def test_cpu(self):
        root = Path(r'D:\LeafRayData\temp\v12-matte')
        rgb = (root / 'rgb').read_bytes()
        behind = (root / 'bg').read_bytes()
        result = segment(rgb, 640, 360, behind)
        print(result.metrics)
        self.assertEqual(len(result.alpha), 640*360*4)
        self.assertEqual(result.metrics['min_aligned_iou'], 1)
        self.assertNotEqual(result.rgb, rgb)
        self.assertGreater(result.alpha[110*640+270], 250)
        self.assertLess(result.alpha[110*640+50], 5)
        with self.assertRaisesRegex(MatteRejected, 'UNSTABLE'):
            segment(rgb[:640*360*3] + bytes(640*360*3), 640, 360)


@unittest.skipIf(np is None, 'Requires ag02 NumPy and OpenCV')
class MatteMath(unittest.TestCase):
    def setUp(self):
        self.mask = np.zeros((72, 128), np.float32)
        self.mask[10:60, 35:85] = 1

    def test_motion(self):
        noisy = self.mask.copy()
        noisy[20:23, 109:112] = .8
        prior = stabilize(noisy, None)[:2]
        np.testing.assert_array_equal(prior[0], self.mask)
        moved = np.roll(self.mask, 5, axis=1)
        smoothed, _, iou = stabilize(moved, prior)
        self.assertEqual(iou, 1.)
        np.testing.assert_array_equal(smoothed, moved)

    def test_reject_jump_drift_uncertainty(self):
        prior = stabilize(self.mask, None)[:2]
        for mask in [np.roll(self.mask, 20, axis=1), self.mask * .6, self.mask * 0,
                     self.mask * float('nan'), np.ones_like(self.mask),
                     np.pad(self.mask[20:51, :], ((20,21), (0,0)))]:
            with self.assertRaises(ValueError):
                stabilize(mask, prior)

    def test_light_tracks_subject_and_respects_front(self):
        base = np.full((72, 128, 3), 100, np.uint8)
        color = (0, 160, 255)
        frame = composite(base, self.mask, None, None, color)
        self.assertGreater(frame[33, 34, 2], 100)
        np.testing.assert_array_equal(frame[33, 54], base[33, 54])
        moved = composite(base, np.roll(self.mask, 5, axis=1), None, None, color)
        self.assertGreater(moved[33, 39, 2], moved[33, 34, 2])
        front = np.zeros((72, 128, 4), np.uint8)
        front[33, 34, 3] = 255
        self.assertEqual(composite(base, self.mask, None, front, color)[33, 34, 2], 0)
        for phase in (0, 1):
            np.testing.assert_array_equal(composite(base, self.mask, None, None, color, phase), base)

    def test_layer_order(self):
        base = np.full((72, 128, 3), 128, np.uint8)
        back = np.full((72, 128, 4), 255, np.uint8)
        front = np.zeros_like(back)
        front[29, 48, 3] = 255
        output = composite(base, self.mask, back, front)
        self.assertEqual(output[29, 48, 0], 0)
        self.assertEqual(output[30, 48, 0], 128)
        self.assertEqual(output[0, 0, 0], 255)
