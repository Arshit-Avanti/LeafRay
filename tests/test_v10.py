"""Offline regression tests for V10 production adapters."""
import csv
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from leafray_stack.autonomous.cards import CARDS, EXTRA, ROOT, compose_card
from leafray_stack.autonomous.multi_engine_executor import _snap_durations_to_beats
from leafray_stack.autonomous import provider_audit
from leafray_stack.autonomous.transcript_edit import find_retakes, frame_grid, normalize_words, transcript_program
from leafray_worker.production_creative import ProductionCreativeRouter


class ProductionAdapters(unittest.TestCase):
    def test_allowlist_and_copy(self):
        with (ROOT/"inventory.csv").open(encoding="utf8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len({r["source"] for r in rows}), 406)
        self.assertEqual({r["adapter"] for r in rows} - {"disabled"}, set(CARDS) - {"banner"} - set(EXTRA))
        spec = SimpleNamespace(width=640, height=360, duration_s=2, fps=12, headline="</script><img>",
                               subline="Title", accent_hex="#112233")
        for name in set(CARDS) - set(EXTRA):
            html, engine = compose_card(name, spec)
            self.assertIn(name, engine)
            self.assertNotIn("</script><img>", html)
            self.assertNotIn("fonts.googleapis.com", html)
        with self.assertRaises(ValueError):
            compose_card("../unknown", spec)

    def test_transfer_gates(self):
        with patch.object(provider_audit, "read_gemini_credential") as key:
            for plan, transfer in [(True, False), (False, True), (True, True)]:
                with self.assertRaises(PermissionError):
                    provider_audit.test_groq_audio(synthetic_clip=b"unapproved", free_plan_confirmed=plan,
                                                  transfer_authorized=transfer)
            key.assert_not_called()

    def test_beats(self):
        measured = [.01, .51, 1.01, 1.51, 2.01, 2.51]
        self.assertEqual(frame_grid(measured), [0, .5, 1, 1.5, 2, 2.5])
        irregular = [.01, .45, 1.1, 1.5, 2.1]
        self.assertEqual(frame_grid(irregular), irregular)
        shot = SimpleNamespace(in_ms=0, out_ms=2100, speed_factor=1, transition_ms=0, transition_in="cut")
        self.assertEqual(_snap_durations_to_beats(SimpleNamespace(shots=[shot, shot]), measured), [2000, 2100])

    def test_reviewed_retake(self):
        tokens = "आज हम video editing सीखेंगे और फिर music add करेंगे".split()
        words = [{"word": word, "start": offset+i*.7, "end": offset+i*.7+.55}
                 for offset in (0, 8) for i, word in enumerate(tokens)]
        self.assertEqual([w["text"] for w in normalize_words(words)], tokens*2)
        with self.assertRaises(ValueError):
            normalize_words(words[::-1])
        proposals = find_retakes(words, Path(r"D:\LeafRayData\temp"))
        choice = next(p for p in proposals if p["type"] == "retake")
        asset = "asset-" + "a"*32
        full = transcript_program(asset, 480, proposals, [])
        self.assertEqual(full.video_tracks[0].clips[0].frame_count, 480)
        cut = transcript_program(asset, 480, proposals, [choice["id"]])
        frames = sum(c.frame_count for c in cut.video_tracks[0].clips)
        self.assertLess(frames, 480)
        self.assertEqual(frames*1600, sum(c.sample_count for c in cut.audio_tracks[0].clips))
        with self.assertRaises(ValueError):
            transcript_program(asset, 360, proposals, ["missing"])

    def test_bounded_alternative(self):
        router = ProductionCreativeRouter(Path.cwd(), source_hashes={"a": "1"*64})
        first, second = router._clients
        args = dict(task_kind="registry_direction", prompt="test", schema={"type": "object", "required": ["key"]})
        with patch.object(first, "complete", return_value={}) as a, \
             patch.object(second, "complete", return_value={"key": True}) as b:
            self.assertTrue(router.request_structured(**args).ok)
            self.assertIn("every required field", b.call_args.args[0][0]["content"])
            self.assertFalse(router.request_structured(**args).ok)
            self.assertEqual((a.call_count, b.call_count), (1, 1))

    def test_no_retry_after_exhaustion(self):
        router = ProductionCreativeRouter(Path.cwd(), source_hashes={"a": "1"*64})
        first, second = router._clients

        def invalid(*args, **kwargs):
            first.units = 19500
            return {}

        with patch.object(first, "complete", side_effect=invalid), patch.object(second, "complete") as b:
            result = router.request_structured(task_kind="registry_direction", prompt="test",
                                               schema={"type": "object", "required": ["key"]})
            self.assertFalse(result.ok)
            self.assertEqual(result.error_detail, "production_token_budget")
            b.assert_not_called()
