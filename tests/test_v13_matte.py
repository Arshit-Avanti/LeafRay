"""The optional integration case uses a translated public still, not human motion."""
import hashlib
import os
from pathlib import Path
import unittest

from leafray_stack.autonomous._matte_cpu import composite, refine_edges, scene_change, stabilize
from leafray_stack.autonomous.matting import MatteRejected, segment

try:
    import cv2
    import numpy as np
except ImportError:
    np = None


class MatteWindows(unittest.TestCase):
    def test_invalid_shot_boundaries(self):
        for cuts in [(0,), (3,), (1, 1), (2, 1), (True,), (1.,), [1]]:
            with self.assertRaisesRegex(MatteRejected, "CUTS"):
                segment(bytes(128*72*3*3), 128, 72, cuts=cuts)

    @unittest.skipUnless(os.getenv("LEAFRAY_V12_MATTE") == "1", "Needs V12 public portrait fixture")
    def test_translated_public_portrait(self):
        fixture = Path(r"D:\LeafRayData\temp\v12-matte\rgb").read_bytes()
        self.assertEqual(hashlib.sha256(fixture).hexdigest(),
                         "7151ff0ef966796389261fbb2db92e0dcda1cd5be6581b8b81c0450cb256b426")
        rgb = fixture[:640*360*3]

        def shift(dx):
            return b"".join(bytes(dx*3) + rgb[i:i+(640-dx)*3] for i in range(0, len(rgb), 1920))

        frames = b"".join(map(shift, (0, 4, 8, 12, 80, 84, 88)))
        result = segment(frames, 640, 360, rim_rgb=bytes([36, 202, 255]), cuts=(4,))
        print(result.metrics)
        self.assertEqual(result.metrics["shot_resets"], 1)
        self.assertGreater(result.metrics["min_aligned_iou"], .92)
        self.assertEqual(result.rgb[:len(rgb)], rgb)
        self.assertNotEqual(result.rgb, frames)
        self.assertEqual(result.rgb[-len(rgb):], frames[-len(rgb):])


@unittest.skipIf(np is None, "Requires AG02 NumPy and OpenCV")
class MatteEdges(unittest.TestCase):
    def setUp(self):
        self.mask = np.zeros((72, 128), np.float32)
        self.mask[10:60, 35:85] = 1
        self.frame = np.zeros((72, 128, 3), np.uint8)
        self.frame[self.mask > .5] = 240

    def test_shot_change(self):
        self.assertFalse(scene_change(self.frame, self.frame + 3))
        self.assertTrue(scene_change(self.frame, 255 - self.frame))
        self.assertTrue(scene_change(self.frame, np.roll(self.frame, 60, axis=1)))

    def test_local_occlusion(self):
        occluded = self.mask.copy()
        occluded[26:36, 55:65] = 0
        # 96% global overlap but a hole in the subject.
        with self.assertRaises(ValueError):
            stabilize(occluded, stabilize(self.mask, None)[:2])

    def test_guide_and_wrap(self):
        soft = self.mask.copy()
        soft[10:60, 34:36] = [.36, .64]
        refined = refine_edges(soft, self.frame)
        self.assertLess(refined[30, 34], soft[30, 34])
        self.assertGreater(refined[30, 35], soft[30, 35])
        self.assertEqual(refined[30, 33], 0)

        back = np.full((72, 128, 4), 255, np.uint8)
        base = self.frame // 4
        result = composite(base, self.mask, back, None)
        self.assertGreater(result[30, 35, 0], base[30, 35, 0])
        self.assertEqual(result[30, 50, 0], base[30, 50, 0])
        back[..., 3] = 0
        np.testing.assert_array_equal(composite(base, self.mask, back, None), base)
