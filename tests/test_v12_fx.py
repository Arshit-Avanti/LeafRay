import unittest
from types import SimpleNamespace

from leafray_stack.autonomous.cards import compose_effect
from leafray_stack.autonomous.creative_programmer import CreativeAuthorSpec, validate_generated_html_js
from leafray_stack.autonomous.semantic_direction import apply_direction, brief


class RevealTests(unittest.TestCase):
    def test_text_is_data(self):
        spec = CreativeAuthorSpec(component_id="test", headline="</script><script>",
                                  creative_brief="Boundary test")
        source, _ = compose_effect("fx-forge", spec)
        self.assertEqual(source.count("</script>"), 1)
        self.assertEqual(validate_generated_html_js(source), (True, []))
        with self.assertRaises(ValueError):
            compose_effect("fx-windfall", spec)
        with self.assertRaises(ValueError):
            compose_effect("../test", spec)

    def test_timed_reveal_budget(self):
        plan = SimpleNamespace(aspect_ratio="16:9", audio=SimpleNamespace(), planning_notes=[])
        clip = SimpleNamespace(asset_kind="video", duration_ms=12500, asset_id="asset-"+"7"*32, cuts_ms=[])
        words = [dict(text="₹499", start=s, end=s+.42) for s in (2, 6, 10)]
        style = dict(lengths=[4], clear_zone="bottom_right", palette=["#ffee88"])
        critique = dict(state="evaluated", recommended_refinement="remove_distracting_effects",
                        observations=[{"timestamp_s":2.5}])
        prompt = brief(words, style, "Money rain for a jackpot", critique=critique)
        apply_direction(plan, SimpleNamespace(clips=[clip]), prompt, None)
        self.assertEqual([(m.cue_ms, m.registry_id) for m in plan.motion_layers],
                         [(2000, "lb-callout"), (6000, "fx-windfall"), (10000, "lb-price")])
