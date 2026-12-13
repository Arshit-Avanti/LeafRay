import io
import json
from types import SimpleNamespace
import unittest
import wave

from jsonschema import Draft202012Validator

from leafray_stack.autonomous.cards import EXTRA, ROOT, compose_card
from leafray_stack.autonomous.creative_programmer import CreativeAuthorSpec, validate_generated_html_js
from leafray_stack.autonomous.evaluator import _eval_schema, apply_bounded_refinement
from leafray_stack.autonomous.research_director import AutonomousProductionPlan, ShotPlan
from leafray_stack.autonomous.semantic_direction import apply_direction, brief
from leafray_stack.autonomous.speech_edit import align_words, semantic_cut

ASSET = "asset-"+"1"*32


def spoken(phrases):
    return [dict(text=t, start=s+i*.3, end=s+i*.3+.29)
            for s,line in phrases for i,t in enumerate(line.split())]


class SpeechProduction(unittest.TestCase):
    def test_pause_and_emphasis(self):
        words = spoken([(0,"Wait for it."),(3,"Really really close."),(4.5,"We we won.")])
        program, edits, mapped = semantic_cut(ASSET,240,words)
        self.assertEqual([x["reasons"] for x in edits],[["stutter"]])
        self.assertEqual(mapped[3]["start"],3)
        self.assertEqual(mapped[4]["text"],"really")
        self.assertEqual(sum(c.frame_count for c in program.video_tracks[0].clips),231)

    def test_takes_and_protection(self):
        words = spoken([(0,"We tried the"),(2,"We tried the plane."),(4,"We tried the plane."),
                        (6,"Mic check one two."),(8,"Time to launch."),(12,"It works."),(13,"That was the whole story."),(15,"Time for another test.")])
        _, edits, mapped = semantic_cut(ASSET,510,words)
        self.assertEqual({k for e in edits for k in e["reasons"]},
                         {"unfinished restart","duplicate take","production aside","dead air"})
        self.assertEqual(sum(w["text"]=="plane." for w in mapped),1)
        self.assertFalse(semantic_cut(ASSET,510,words,protected=[(0,17)])[1])

    def test_hindi_boundary(self):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as f:
            f.setparams((1,2,8000,0,"NONE",""))
            f.writeframes(bytes(1600)+b"\x20\x10"*1600+bytes(8000))
        aligned = align_words([dict(word="वीडियो",start=.07,end=.34),dict(word="है",start=.45,end=.65)],
                              buf.getvalue(),{"वीडियो":"video"})
        self.assertEqual((aligned[0]["start"],aligned[0]["end"]),(.1,.3))
        self.assertEqual((aligned[0]["text"],aligned[0]["original"],aligned[1]["text"]),("video","वीडियो","है"))

    def test_sync(self):
        words = spoken([(1,"First test the wings."),(5,"seventy two percent"),(10,"four hundred and ninety nine rupees")])
        prompt = brief(words, dict(lengths=[3,4],clear_zone="bottom_left",palette=["#112233"]), "Fly")
        plan = SimpleNamespace(aspect_ratio="16:9",audio=SimpleNamespace())
        report = SimpleNamespace(clips=[SimpleNamespace(asset_kind="video",duration_ms=16000,asset_id=ASSET,cuts_ms=[3200])])
        self.assertTrue(apply_direction(plan,report,prompt,None))
        self.assertEqual([(m.cue_ms,m.headline) for m in plan.motion_layers],
                         [(1000,"first test the wings"),(5000,"72%"),(10000,"₹499")])
        self.assertEqual(sum(s.out_ms-s.in_ms for s in plan.shots),16000)
        self.assertFalse(plan.audio.beat_sync_cuts)

    def test_critic_compacts_obscuring_graphic(self):
        plan = AutonomousProductionPlan(niche="sports",sub_niche="race",creative_concept="race",
            narrative_arc="flight",target_duration_s=16,aspect_ratio="16:9",
            shots=[ShotPlan(asset_id=ASSET,role="hook",in_ms=0,out_ms=16000)])
        report = SimpleNamespace(clips=[SimpleNamespace(asset_kind="video",duration_ms=16000,asset_id=ASSET,cuts_ms=[])])
        words = spoken([(5,"seventy two percent")])
        style = dict(lengths=[3],clear_zone="bottom_left",palette=["#112233"])
        apply_direction(plan,report,brief(words,style,"Race"),None)
        review = SimpleNamespace(recommended_refinement="remove_distracting_effects",
                                 ai_artistic_critique_active=True,observations=[{"timestamp_s":6.8}])
        better, changed = apply_bounded_refinement(plan, review)
        self.assertTrue(changed)
        self.assertEqual(plan.motion_graphics.registry_id,"stat-ring")
        self.assertEqual(better.motion_graphics.registry_id,"lb-metric")
        self.assertEqual(better.shots,plan.shots)
        self.assertEqual(better.motion_graphics.cue_ms,5000)
        critique = dict(state="evaluated",observations=review.observations,
                        recommended_refinement=review.recommended_refinement)
        apply_direction(plan,report,brief(words,style,"Race",critique=critique),None)
        self.assertEqual(plan.motion_graphics.registry_id,"lb-metric")

    def test_batch_proofs(self):
        report = json.loads((ROOT/"batch-review.json").read_text())
        self.assertEqual(len(report),394)
        self.assertGreaterEqual(len(EXTRA),50)
        self.assertEqual(len({v["midpoint"] for v in EXTRA.values()}),len(EXTRA))
        for name, proof in EXTRA.items():
            self.assertEqual(report[proof["source"]],name)
            spec = CreativeAuthorSpec(component_id="test",creative_brief="fixture",
                headline={"stat-timer":"00:30","stat-counterpill":"40","stat-ring":"50%","lb-price":"₹25"}.get(name,"Air race"),
                subline="A|B|C" if name=="overview-orgchart" else "Drone")
            html,_ = compose_card(name,spec)
            self.assertNotIn("{{",html,name)
            self.assertTrue(validate_generated_html_js(html)[0],name)

    def test_review_time_reserve(self):
        from pathlib import Path
        from unittest.mock import patch
        from leafray_worker.production_creative import ProductionCreativeRouter
        with patch("leafray_worker.production_creative.time.monotonic", return_value=0):
            regular = ProductionCreativeRouter(Path.cwd())
            speech = ProductionCreativeRouter(Path.cwd(),timed_dialogue=True)
        with patch("leafray_worker.production_creative.time.monotonic",return_value=620):
            self.assertEqual(regular._remaining_seconds(),0)
            self.assertEqual(speech._remaining_seconds(),280)
            self.assertEqual(speech.requests_remaining,regular.requests_remaining)

    def test_critic_requires_evidence(self):
        schema = Draft202012Validator(_eval_schema(40))
        valid = dict(score=75,second=15.3,finding="Title covers plane",fix="reposition_overlay_safe_zone")
        self.assertTrue(schema.is_valid(valid))
        for item in ({},dict(valid,second=49),dict(valid,fix="erase"),dict(valid,score=120)):
            self.assertFalse(schema.is_valid(item))
