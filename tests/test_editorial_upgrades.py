import unittest

import numpy as np

from leafray_stack.pro_studio.narrative_editor import (
    count_causal_stage_regressions,
    enforce_causal_shot_order,
)
from leafray_stack.pro_studio.pro_critic import check_primary_title_overlaps
from leafray_stack.pro_studio.pro_director import _enforce_graphics_discipline
from leafray_stack.pro_studio.vfx_effects import erode_text_occlusion_mask


class EditorialUpgradeTests(unittest.TestCase):
    def test_cafe_shots_follow_causal_order(self):
        stages = {"cup": "reveal", "tamp": "prep", "pour": "process"}
        shots = [{"clip": clip} for clip in stages]
        self.assertGreater(count_causal_stage_regressions(shots, stages), 0)
        ordered, changed = enforce_causal_shot_order(shots, stages)
        self.assertTrue(changed)
        self.assertEqual([shot["clip"] for shot in ordered], ["tamp", "pour", "cup"])
        self.assertEqual(count_causal_stage_regressions(ordered, stages), 0)

    def test_closing_card_keeps_final_shot_and_blocks_competing_title(self):
        layers = [
            {"id": "card", "type": "end_card", "start_s": 0, "end_s": 6, "content": {}},
            {"id": "title", "type": "kinetic_title", "start_s": 4.7, "end_s": 6, "content": {}},
        ]
        shots = [{"timeline_start_s": 0, "timeline_end_s": 6, "source_in_s": 0, "source_out_s": 6}]
        filtered = _enforce_graphics_discipline(layers, shots, 6, [])
        card = next(layer for layer in filtered if layer["id"] == "card")
        self.assertEqual((card["start_s"], card["end_s"]), (4.5, 6))
        self.assertEqual(check_primary_title_overlaps({"motion_graphics": {"layers": filtered}}), [])

    def test_text_occlusion_leaves_margin_around_subject(self):
        foreground = np.zeros((15, 15), dtype=np.float32)
        foreground[6:9, 6:9] = 1.0
        visible = erode_text_occlusion_mask(foreground, erode_px=2)
        self.assertEqual(visible[7, 7], 0.0)
        self.assertEqual(visible[7, 4], 0.0)
        self.assertEqual(visible[7, 3], 1.0)
