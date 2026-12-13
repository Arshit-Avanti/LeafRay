"""Matched synthetic Studio benchmark with offline Whisper output."""
import json
import os
import unittest
import unittest.mock
from test_v11_studio import run_create
from leafray_stack.autonomous.local_inference import ROOT



@unittest.skipUnless(os.getenv("LEAFRAY_V12_STUDIO") == "1", "Requires synthetic V11 master and local models")
class LocalStudio(unittest.TestCase):
    def test_create(self):
        fixture = ROOT.parent / "v11/race-6w7tzbee"
        proof = json.loads((fixture/"proof.json").read_bytes())
        prompt = "Local dialogue Paper plane versus drone. Metallic price reveal. Keep the punchline."
        with unittest.mock.patch.dict(os.environ, {"LEAFRAY_LOCAL_DIALOGUE":"1", "LEAFRAY_V12_FREE_PROBE":"0"}):
            run_create(self, "v12", fixture, proof, prompt)
