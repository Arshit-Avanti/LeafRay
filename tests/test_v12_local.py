import json
import os
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from leafray_stack.autonomous import local_inference as local
from leafray_stack.autonomous.multi_engine_executor import _accent_plates
from leafray_stack.autonomous.semantic_direction import spoken_values


class LocalChecks(unittest.TestCase):
    def test_segment_reuse_requires_unchanged_inputs_and_output(self):
        from pathlib import Path
        from leafray_stack.autonomous.multi_engine_executor import _file_digest, _prior_segment, _segment_key
        with tempfile.TemporaryDirectory() as folder:
            src, out, lut = (Path(folder)/name for name in ('source', 'render', 'grade'))
            for item in (src, out, lut):
                item.write_bytes(item.name.encode())
            cmd = ['ffmpeg', '-i', src, '-t', '2', out]
            key = _segment_key(cmd, lut)
            prior = [NS(render_key=key, rendered_path=out, render_digest=_file_digest(out))]
            self.assertEqual(_prior_segment(prior, _segment_key(cmd[:-1]+['other'], lut)), out)
            self.assertNotEqual(key, _segment_key(cmd[:-2]+['3', out], lut))
            for item in (src, lut):
                item.write_bytes(b'changed')
                self.assertNotEqual(key, _segment_key(cmd, lut))
                item.write_bytes(item.name.encode())
            out.write_bytes(b'changed')
            self.assertIsNone(_prior_segment(prior, key))

    def test_pause_anchors_only_on_isolated_phrases(self):
        import io
        import wave
        words = [dict(text=text, start=i, end=i+1) for i,text in enumerate(['A','small','pause.'])]
        for quiet, expected in [(True, 2), (False, 3)]:
            buf = io.BytesIO()
            with wave.open(buf, 'wb') as stream:
                stream.setparams((1, 2, 16000, 0, 'NONE', ''))
                stream.writeframes(b'\x00\x10'*32000 + (b'\x00\x00' if quiet else b'\x00\x10')*16000)
            adjusted = local.anchor_phrases(words, buf.getvalue())
            self.assertEqual(adjusted[-1]['end'], expected)
            self.assertEqual(words[-1]['end'], 3)
            self.assertEqual(adjusted[0]['end'], adjusted[1]['start'])

    def test_local_preserves_action(self):
        from leafray_stack.autonomous.semantic_direction import brief, apply_direction
        style = dict(lengths=[4], clear_zone='top_left', palette=['#aaaaaa'])
        clip = NS(asset_kind='video', duration_ms=12000, asset_id='asset-'+'a'*32, cuts_ms=[4000])
        for copy, request, expected in [('Hello', 'natural', []), ('72%', 'natural', ['lb-metric']),
                                        ('72%', 'full-screen score', ['stat-ring'])]:
            plan = NS(aspect_ratio='16:9', audio=NS())
            prompt = brief([dict(text=copy, start=3, end=4)], style, 'Local dialogue '+request)
            self.assertTrue(apply_direction(plan, NS(clips=[clip]), prompt, None))
            self.assertEqual([m.registry_id for m in plan.motion_layers], expected)
            self.assertEqual(sum(x.out_ms-x.in_ms for x in plan.shots), 12000)
            self.assertTrue(plan.audio.preserve_original_audio)

    def test_resource_gate(self):
        with patch.object(local, "available_memory_bytes", return_value=2**31):
            with self.assertRaises(MemoryError), local._slot("llama"):
                self.fail("Insufficient RAM")
        with self.assertRaises(ValueError):
            local.transcribe(b"", "en --url")

    def test_observations(self):
        words = [dict(text="72", start=0, end=.25), dict(text="percent.", start=.26, end=.6),
                 dict(text="499", start=1.3, end=1.7), dict(text="rupees.", start=1.8, end=2)]
        clip = NS(samples=[dict(ms=1700, motion=3)], cuts_ms=[600, 1400],
                  audio_telemetry=NS(onset_times_ms=[100, 1800]))
        self.assertEqual([(b.caption,b.ms) for b in spoken_values(words)], [("72%",0),("₹499",1300)])
        a,b = local.speech_windows(words, clip)
        self.assertEqual((a["pause_ms"], a["cuts_ms"], a["peak_motion_ms"]), (700, [], None))
        self.assertEqual((b["cuts_ms"], b["peak_motion_ms"], b["onsets_ms"]), ([1400],1700,[1800]))

    def test_sound_reuse(self):
        cues = [NS(start_ms=950, duration_ms=800)]
        plates = [NS(start_ms=ms, duration_ms=2100) for ms in (1000, 3000)]
        for _ in range(2):
            _accent_plates(plates, cues, {"chime": local.ROOT})
        self.assertEqual([c.start_ms for c in cues], [950,3000])
        self.assertEqual(cues[-1].kind, "chime")

    @unittest.skipUnless(os.getenv("LEAFRAY_V12_ASR") == "1", "Requires synthetic master")
    def test_cv_to_dialogue(self):
        from leafray_stack.autonomous.footage_intelligence import analyze_project_footage
        root = local.ROOT.parent/"v11/race-6w7tzbee"
        job = json.loads((root/"proof.json").read_bytes())["final"]["job_id"]
        path = root/"data/projects/synthetic-race/outputs"/(job+".mp4")
        scratch = local.ROOT / tempfile.mkdtemp(dir=local.ROOT)
        report = analyze_project_footage(assets=[dict(asset_id="asset-"+"5"*32, asset_kind="video",
                    path=str(path), duration_seconds=43, has_audio=True)], scratch_dir=scratch,
                    local_dialogue=True)
        prompt, evidence = local.direct_dialogue(report, scratch/"sampled_frames",
                                                 "Local dialogue Metallic price reveal.")
        (scratch/"receipt.json").write_text(json.dumps(dict(prompt=prompt, evidence=evidence)))
        print(scratch, evidence["seconds"], evidence["peak_commit_mib"], len(evidence["windows"]))
        self.assertIn("72%", prompt)
        self.assertIn("₹499", prompt)
