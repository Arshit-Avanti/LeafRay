"""Tests for Lock 2: Offline CC0 SFX, DSP Synth, Music Beds, Public/User Memes, Sound Mixing & Desktop UI/IPC."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
import wave

REPO_ROOT = Path(__file__).resolve().parents[1]
AG02_PY = Path(r"D:\LeafRayData\ag02\py_env\Scripts\python.exe")
STAGE00C_PY = Path(r"D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe")
TEMP_BASE = Path(r"D:\LeafRayData\temp")

HAS_DSP = all(importlib.util.find_spec(m) is not None for m in ("numpy", "scipy", "soundfile"))
HAS_QT = importlib.util.find_spec("PySide6") is not None


class PublicMemeFetcherTests(unittest.TestCase):
    def test_parse_imgflip_memegen_and_offline_fallback(self):
        from leafray_stack.pro_studio.public_meme_fetcher import (
            ensure_builtin_memes,
            load_cached_public_memes,
            memegen_escape,
            parse_imgflip_memes,
            parse_memegen_templates,
            scan_user_meme_vault,
            sync_public_memes,
        )

        imgflip_sample = {
            "success": True,
            "data": {
                "memes": [
                    {
                        "id": "181913649",
                        "name": "Drake Hotline Bling",
                        "url": "https://i.imgflip.com/30b1gx.jpg",
                        "width": 1200,
                        "height": 1200,
                        "box_count": 2,
                        "captions": 1200000,
                    },
                    {
                        "id": "112126428",
                        "name": "Distracted Boyfriend Shock",
                        "url": "https://i.imgflip.com/1ur9b0.gif",
                        "width": 800,
                        "height": 533,
                        "box_count": 3,
                        "captions": 950000,
                    },
                ]
            },
        }
        memegen_sample = [
            {
                "id": "fry",
                "name": "Futurama Fry",
                "lines": 2,
                "blank": "https://api.memegen.link/images/fry.png",
                "keywords": ["skeptical", "fail"],
                "example": {"url": "https://api.memegen.link/images/fry/not_sure/if_good.png"},
            }
        ]

        parsed_if = parse_imgflip_memes(imgflip_sample)
        self.assertEqual(len(parsed_if), 2)
        self.assertIn("comparison", parsed_if[0]["tags"])
        self.assertTrue(parsed_if[1]["is_animated"])
        self.assertEqual(parsed_if[0]["license_tier"], "CREATOR_MEME")

        parsed_mg = parse_memegen_templates(memegen_sample)
        self.assertEqual(len(parsed_mg), 1)
        self.assertIn("fail", parsed_mg[0]["tags"])
        self.assertEqual(memegen_escape("What?! 100% - Wait_here"), "What~q!_100~p_--_Wait__here")

        TEMP_BASE.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="lr_meme_test_", dir=TEMP_BASE) as td:
            assets_root = Path(td) / "assets"
            builtin = ensure_builtin_memes(assets_root)
            self.assertGreaterEqual(len(builtin), 8)
            self.assertTrue(all(it["license_tier"] == "COMMERCIAL_SAFE" for it in builtin))
            self.assertTrue(all(Path(it["path"]).is_file() for it in builtin))

            # User vault scan with green_screen, cutaways, indian_desi, sfx
            (assets_root / "user_memes" / "green_screen").mkdir(parents=True, exist_ok=True)
            (assets_root / "user_memes" / "indian_desi").mkdir(parents=True, exist_ok=True)
            (assets_root / "user_memes" / "green_screen" / "hero_react.png").write_bytes(
                Path(builtin[0]["path"]).read_bytes()
            )
            (assets_root / "user_memes" / "indian_desi" / "chai_twist.gif").write_bytes(b"GIF89a" + b"\x00" * 300)
            vault = scan_user_meme_vault(assets_root)
            self.assertEqual(len(vault), 2)
            self.assertTrue(all(v["license_tier"] == "CREATOR_MEME" for v in vault))
            gs = next(v for v in vault if "hero_react" in v["asset_id"])
            self.assertEqual(gs["format_hint"], "green_screen")

            # Seed cache via mocked HTTP then verify offline fallback
            fake_png = Path(builtin[0]["path"]).read_bytes()
            with patch("leafray_stack.pro_studio.public_meme_fetcher._http_get_json") as m_json, \
                 patch("leafray_stack.pro_studio.public_meme_fetcher._http_get_bytes", return_value=fake_png):
                m_json.side_effect = [imgflip_sample, imgflip_sample, memegen_sample]
                sync_res = sync_public_memes(assets_root, max_download=5, include_gifs=True)
            self.assertFalse(sync_res["offline_fallback"])
            self.assertGreaterEqual(sync_res["cached_media_count"], 2)
            for item in load_cached_public_memes(assets_root):
                self.assertTrue(Path(item["path"]).resolve().is_relative_to(assets_root.resolve()))

            # Offline fallback raises no error and retains cached memes
            with patch(
                "leafray_stack.pro_studio.public_meme_fetcher._http_get_json",
                side_effect=urllib.error.URLError("offline"),
            ):
                off_res = sync_public_memes(assets_root, max_download=5)
            self.assertTrue(off_res["offline_fallback"])
            self.assertGreaterEqual(len(load_cached_public_memes(assets_root)), 2)

    def test_myinstants_html_parser_and_live_bollywood_cache(self):
        from leafray_stack.pro_studio.public_meme_fetcher import (
            load_bollywood_sounds,
            load_bollywood_visuals,
            parse_myinstants_html,
        )

        fixture_html = """
        <div class="instants">
          <div class="instant">
            <div class="circle small-button-background"></div>
            <button class="small-button" onclick="play('/media/sounds/paisa-hi-paisa.mp3', 'loader-1', 'paisa-hi-paisa-hoga-123')"></button>
            <a href="/en/instant/paisa-hi-paisa-hoga-123/" class="instant-link link-secondary">Paisa hi paisa hoga</a>
          </div>
          <div class="instant">
            <button class="small-button" onclick="play('/media/sounds/ruko-jara.mp3', 'loader-2', 'ruko-jara-456')"></button>
            <a href="/en/instant/ruko-jara-456/" class="instant-link">Ruko jara sabar karo</a>
          </div>
        </div>
        """
        parsed = parse_myinstants_html(fixture_html)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["title"], "Paisa hi paisa hoga")
        self.assertEqual(parsed[0]["mp3_url"], "https://www.myinstants.com/media/sounds/paisa-hi-paisa.mp3")
        self.assertEqual(parsed[0]["slug"], "paisa-hi-paisa-hoga-123")
        self.assertEqual(parsed[1]["title"], "Ruko jara sabar karo")

        # Verify live D:\LeafRayData\assets\bollywood_memes_cache\ contents
        sounds = load_bollywood_sounds()
        visuals = load_bollywood_visuals()
        self.assertGreaterEqual(len(sounds), 10)
        self.assertGreaterEqual(len(visuals), 5)
        paisa = next((s for s in sounds if "paisa" in s.get("title", "").lower() or "paisa" in s.get("query", "").lower()), None)
        self.assertIsNotNone(paisa, "Missing cached 'paisa hi paisa hoga' Bollywood WAV")
        self.assertTrue(Path(paisa["path"]).is_file())
        self.assertGreater(float(paisa["duration_s"]), 0.5)
        self.assertLessEqual(float(paisa["duration_s"]), 4.5)
        self.assertEqual(paisa["license_tier"], "CREATOR_MEME")
        with wave.open(paisa["path"], "rb") as wf:
            self.assertEqual(wf.getframerate(), 48000)
            self.assertEqual(wf.getnchannels(), 2)
            self.assertEqual(wf.getsampwidth(), 2)


class MemeEngineContractTests(unittest.TestCase):
    def test_commercial_guard_cooldown_budget_and_four_formats(self):
        from leafray_stack.pro_studio.creative_contracts import AudioEvent, CreativeChoices, MemeInsert
        from leafray_stack.pro_studio.meme_engine import plan_memes_with_report
        from leafray_stack.pro_studio.public_meme_fetcher import ensure_builtin_memes

        TEMP_BASE.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="lr_mplan_", dir=TEMP_BASE) as td:
            assets_root = Path(td) / "assets"
            builtin = ensure_builtin_memes(assets_root)
            sample_png = Path(builtin[0]["path"]).read_bytes()
            (assets_root / "user_memes" / "green_screen").mkdir(parents=True, exist_ok=True)
            (assets_root / "user_memes" / "cutaways").mkdir(parents=True, exist_ok=True)
            (assets_root / "user_memes" / "green_screen" / "gs_react.png").write_bytes(sample_png)
            (assets_root / "user_memes" / "cutaways" / "cut_react.png").write_bytes(sample_png)

            shots = [
                {"id": "s0", "timeline_start_s": 0.0, "timeline_end_s": 6.5, "camera": {"focus_xy": [0.5, 0.45]}},
                {"id": "s1", "timeline_start_s": 6.5, "timeline_end_s": 14.0, "camera": {"focus_xy": [0.5, 0.45]}},
                {"id": "s2", "timeline_start_s": 14.0, "timeline_end_s": 22.0, "camera": {"focus_xy": [0.5, 0.45]}},
                {"id": "s3", "timeline_start_s": 22.0, "timeline_end_s": 30.0, "camera": {"focus_xy": [0.5, 0.45]}},
            ]
            words = [
                {"word": "Wait", "start": 7.2, "end": 7.6},
                {"word": "seriously?!", "start": 13.0, "end": 13.6},
                {"word": "actually", "start": 19.5, "end": 19.9},
            ]
            peaks = [3.2, 11.4, 18.8, 25.2]

            # 1. Commercial template blocks CREATOR_MEME by default
            comm_choices = CreativeChoices(
                meme_mode="user_vault_only",
                meme_sources=["user_vault"],
                allow_non_commercial_memes=False,
            )
            blocked_res = plan_memes_with_report(
                comm_choices,
                timeline_duration_s=30.0,
                shots=shots,
                transcript_words=words,
                audio_peaks_s=peaks,
                template_id="commercial-ads",
                assets_root=assets_root,
            )
            self.assertEqual(blocked_res.inserts, [])
            self.assertGreater(blocked_res.blocked_creator_memes, 0)
            self.assertTrue(any("Commercial guard" in w for w in blocked_res.warnings))

            # 2. Subtle mode on commercial template with builtin_safe + user_vault keeps only COMMERCIAL_SAFE
            subtle_comm = CreativeChoices(
                meme_mode="subtle",
                meme_sources=["builtin_safe", "user_vault"],
                allow_non_commercial_memes=False,
            )
            safe_res = plan_memes_with_report(
                subtle_comm,
                timeline_duration_s=30.0,
                shots=shots,
                transcript_words=words,
                audio_peaks_s=peaks,
                template_id="restaurant-food",
                assets_root=assets_root,
            )
            self.assertGreaterEqual(len(safe_res.inserts), 1)
            self.assertLessEqual(len(safe_res.inserts), 2)
            self.assertTrue(all(ins.license_tier == "COMMERCIAL_SAFE" for ins in safe_res.inserts))

            # 3. Creator viral mode on non-commercial template allows CREATOR_MEME + enforces >=5s cooldown & <=25% budget
            viral_choices = CreativeChoices(
                meme_mode="creator_viral",
                meme_sources=["builtin_safe", "user_vault"],
                sfx_pack="creator_meme",
                sfx_intensity="high",
                allow_non_commercial_memes=False,
            )
            viral_res = plan_memes_with_report(
                viral_choices,
                timeline_duration_s=30.0,
                shots=shots,
                transcript_words=words,
                audio_peaks_s=peaks,
                template_id="viral-shorts",
                assets_root=assets_root,
            )
            self.assertGreaterEqual(len(viral_res.inserts), 2)
            for idx in range(1, len(viral_res.inserts)):
                gap = viral_res.inserts[idx].start_sec - viral_res.inserts[idx - 1].start_sec
                self.assertGreaterEqual(gap, 5.0)
            total_meme_dur = sum(ins.duration_sec for ins in viral_res.inserts)
            self.assertLessEqual(total_meme_dur, 30.0 * 0.25 + 1e-6)
            for ins in viral_res.inserts:
                self.assertIsInstance(ins, MemeInsert)
                self.assertLess(ins.start_sec, 30.0 - 2.2)
                if ins.mode == "cutaway":
                    self.assertGreaterEqual(ins.duration_sec, 0.8)
                    self.assertLessEqual(ins.duration_sec, 1.8)
                if ins.mode == "green_screen":
                    dist = ((ins.position[0] - 0.5) ** 2 + (ins.position[1] - 0.45) ** 2) ** 0.5
                    self.assertGreater(dist, 0.25)
            for ev in viral_res.audio_events:
                self.assertIsInstance(ev, AudioEvent)

    def test_bollywood_intent_matching_cooldown_and_commercial_guard(self):
        from leafray_stack.pro_studio.creative_contracts import CreativeChoices
        from leafray_stack.pro_studio.meme_engine import plan_memes_with_report

        shots = [
            {"id": "s0", "timeline_start_s": 0.0, "timeline_end_s": 7.0},
            {"id": "s1", "timeline_start_s": 7.0, "timeline_end_s": 15.0},
            {"id": "s2", "timeline_start_s": 15.0, "timeline_end_s": 24.0},
        ]
        # 1. Money/discount brief selects paisa hi paisa for audio-only Bollywood drops
        choices_ind = CreativeChoices(meme_mode="off", meme_style="indian_desi", sfx_pack="creator_meme")
        res = plan_memes_with_report(
            choices_ind,
            timeline_duration_s=24.0,
            shots=shots,
            audio_peaks_s=[2.5, 9.5, 17.5],
            user_prompt="Massive 50% discount sale profit and rich cash offer!",
            template_id="viral-shorts",
            bollywood_sounds=True,
        )
        self.assertEqual(res.inserts, [])
        self.assertGreaterEqual(len(res.audio_events), 2)
        self.assertTrue(all(ev.category == "bollywood_meme_audio" for ev in res.audio_events))
        self.assertIn("paisa", res.audio_events[0].asset_id.lower())
        for idx in range(1, len(res.audio_events)):
            self.assertGreaterEqual(res.audio_events[idx].time_sec - res.audio_events[idx - 1].time_sec, 6.0)

        # 2. Explicit dialogue selection works even on a commercial template.
        blocked_res = plan_memes_with_report(
            choices_ind,
            timeline_duration_s=24.0,
            shots=shots,
            user_prompt="50% discount offer",
            template_id="commercial-ads",
            bollywood_sounds=True,
        )
        self.assertGreaterEqual(len(blocked_res.audio_events), 1)
        self.assertEqual(blocked_res.blocked_creator_memes, 0)

        allowed_comm = CreativeChoices(
            meme_mode="off", meme_style="indian_desi", allow_non_commercial_memes=True,
        )
        ok_comm = plan_memes_with_report(
            allowed_comm,
            timeline_duration_s=24.0,
            shots=shots,
            user_prompt="50% discount offer",
            template_id="commercial-ads",
            bollywood_sounds=True,
        )
        self.assertGreaterEqual(len(ok_comm.audio_events), 1)


class OfflineLibraryAndSoundMixingTests(unittest.TestCase):
    def test_offline_sfx_library_and_sound_engine_mixing(self):
        if not HAS_DSP:
            self.assertTrue(AG02_PY.is_file(), f"Missing {AG02_PY}")
            proc = subprocess.run(
                [str(AG02_PY), "-E", "-s", "-B", "-m", "unittest", "tests.test_memes_and_sfx.OfflineLibraryAndSoundMixingTests"],
                cwd=REPO_ROOT, capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stdout + "\n" + proc.stderr)
            return

        import numpy as np
        import soundfile as sf
        from leafray_stack.pro_studio.creative_contracts import CreativeChoices, MemeInsert
        from leafray_stack.pro_studio.sfx_library import (
            MUSIC_BED_SPECS,
            SYNTH_SFX_SPECS,
            ensure_offline_sfx_and_beds,
            get_vault_counts,
            load_asset_catalog,
            select_music_bed,
            synthesize_studio_sfx,
        )
        from leafray_stack.pro_studio.sound_engine import SR, build_audio_events, render_master_audio

        # Verify canonical D:\LeafRayData\assets\ catalog & WAV quality
        counts = get_vault_counts()
        self.assertGreaterEqual(counts["synth_sfx_count"], 17)
        self.assertGreaterEqual(counts["music_beds_count"], 5)
        self.assertGreaterEqual(counts["cc0_sfx_count"], 40)

        cat = load_asset_catalog()
        for entry in (cat.get("sfx_cc0") or [])[:15] + (cat.get("sfx_synth") or []):
            p = Path(entry["path"])
            self.assertTrue(p.is_file(), f"Missing WAV {p}")
            with wave.open(str(p), "rb") as wf:
                self.assertEqual(wf.getframerate(), 48000)
                self.assertEqual(wf.getnchannels(), 2)
                self.assertEqual(wf.getsampwidth(), 2)
            data, _ = sf.read(str(p), always_2d=True, dtype="float64")
            peak = float(np.max(np.abs(data)))
            self.assertLessEqual(peak, 0.99, f"Clipping in {p}")
            self.assertGreater(peak, 0.40, f"Too quiet in {p}")
            # Onset trim check: signal starts within first 15 ms
            first_20ms = float(np.max(np.abs(data[: int(0.02 * SR)])))
            self.assertGreater(first_20ms, 1e-3, f"Leading silence lag in {p}")

        # Verify all 17 studio synth SFX generate cleanly without clipping
        for sfx_id in SYNTH_SFX_SPECS:
            arr = synthesize_studio_sfx(sfx_id)
            self.assertEqual(arr.ndim, 2)
            self.assertEqual(arr.shape[1], 2)
            self.assertLessEqual(float(np.max(np.abs(arr))), 0.99)

        # Verify all 5 music beds exist and select_music_bed routes moods cleanly
        for bed_id in MUSIC_BED_SPECS:
            picked = select_music_bed(bed_id, mode="auto_cc0")
            self.assertIsNotNone(picked)
            self.assertEqual(picked["asset_id"], bed_id)
            self.assertTrue(Path(picked["path"]).is_file())

        # Verify build_audio_events + render_master_audio with ducking + smooth end fade-out
        choices = CreativeChoices(
            meme_mode="subtle",
            meme_sources=["builtin_safe"],
            sfx_pack="creator_meme",
            sfx_intensity="medium",
            music_bed_mode="auto_cc0",
        )
        shots = [
            {"id": "s0", "timeline_start_s": 0.0, "timeline_end_s": 2.5, "transition_in": {"type": "cut"}},
            {"id": "s1", "timeline_start_s": 2.5, "timeline_end_s": 5.5, "transition_in": {"type": "whip_pan_blur"}},
        ]
        layers = [
            {"id": "l0", "type": "kinetic_title", "start_s": 0.4, "end_s": 2.0},
            {"id": "ec", "type": "end_card", "start_s": 4.2, "end_s": 5.5},
        ]
        memes = [
            MemeInsert(
                insert_id="m0", mode="freeze_zoom", start_sec=1.6, duration_sec=1.0,
                caption_text="PLOT TWIST", sfx_asset_id="creator_vine_boom", license_tier="COMMERCIAL_SAFE",
            )
        ]
        events = build_audio_events(choices, duration_s=5.5, shots=shots, layers=layers, meme_inserts=memes)
        self.assertGreaterEqual(len(events), 4)
        self.assertTrue(any(e.category == "end_chime" for e in events))
        self.assertTrue(any(e.category == "meme_sfx" for e in events))

        with tempfile.TemporaryDirectory(prefix="lr_mix_", dir=TEMP_BASE) as td:
            td_p = Path(td)
            dlg_wav = td_p / "dlg.wav"
            t_dlg = np.arange(int(1.2 * SR), dtype=np.float64) / SR
            dlg_sig = np.sin(2 * np.pi * 220.0 * t_dlg) * 0.45
            sf.write(str(dlg_wav), np.column_stack([dlg_sig, dlg_sig]), SR, subtype="PCM_16")

            out_wav = td_p / "master.wav"
            render_master_audio(
                {
                    "master_lufs": -14.0,
                    "creative_choices": choices.to_dict(),
                    "music_bed": {"style": "cafe_lofi", "gain_db": -11.0, "end_fade_ms": 500.0},
                    "dialogue_processing": {"enabled": True, "ducking_db": -11.0},
                    "shots": shots,
                    "layers": layers,
                    "meme_inserts": [m.to_dict() for m in memes],
                    "audio_events": [e.to_dict() for e in events],
                },
                5.5,
                [{"wav_path": str(dlg_wav), "timeline_start_s": 0.5, "gain_db": 0.0}],
                str(out_wav),
            )
            self.assertTrue(out_wav.is_file())
            mixed, m_sr = sf.read(str(out_wav), always_2d=True, dtype="float64")
            self.assertEqual(m_sr, SR)
            self.assertLessEqual(float(np.max(np.abs(mixed))), 0.96)

            # Verify smooth fade-out at tail (music only render)
            music_only_wav = td_p / "music_only.wav"
            render_master_audio(
                {
                    "master_lufs": -14.0,
                    "creative_choices": CreativeChoices(sfx_pack="off", music_bed_mode="auto_cc0").to_dict(),
                    "music_bed": {"style": "high_energy_pulse", "gain_db": -10.0, "end_fade_ms": 500.0},
                },
                4.0,
                [],
                str(music_only_wav),
            )
            m_only, _ = sf.read(str(music_only_wav), always_2d=True, dtype="float64")
            mid_rms = float(np.sqrt(np.mean(m_only[SR : 2 * SR] ** 2)))
            tail_rms = float(np.sqrt(np.mean(m_only[-int(0.05 * SR) :] ** 2)))
            self.assertGreater(mid_rms, 0.02)
            self.assertLess(tail_rms, mid_rms * 0.20, "Music tail did not fade out smoothly")

            # Verify Bollywood -14 dB music ducking + speech gap avoidance
            from leafray_stack.pro_studio.public_meme_fetcher import load_bollywood_sounds
            from leafray_stack.pro_studio.sound_engine import apply_bollywood_music_ducking

            test_music = np.ones((4 * SR, 2), dtype=np.float64) * 0.4
            ducked = apply_bollywood_music_ducking(test_music, [(1.0, 2.5)], duck_db=-14.0, attack_ms=120.0, release_ms=250.0)
            pre_rms = float(np.sqrt(np.mean(ducked[: int(0.5 * SR)] ** 2)))
            mid_duck_rms = float(np.sqrt(np.mean(ducked[int(1.2 * SR) : int(2.2 * SR)] ** 2)))
            self.assertLess(mid_duck_rms, pre_rms * 0.25, "Music must duck by ~-14 dB during Bollywood clip")

            bolly_sounds = load_bollywood_sounds()
            paisa = next(s for s in bolly_sounds if "paisa" in s.get("query", "").lower())
            bolly_mix_wav = td_p / "bolly_mix.wav"
            render_master_audio(
                {
                    "master_lufs": -14.0,
                    "creative_choices": CreativeChoices(sfx_pack="off", music_bed_mode="auto_cc0").to_dict(),
                    "music_bed": {"style": "upbeat_commercial", "gain_db": -10.0, "end_fade_ms": 500.0},
                    "audio_events": [
                        {
                            "event_id": "b0",
                            "time_sec": 0.6,
                            "duration_sec": min(2.2, float(paisa["duration_s"])),
                            "category": "bollywood_meme_audio",
                            "asset_id": paisa["asset_id"],
                            "gain_db": -7.5,
                            "duck_dialogue": True,
                            "trigger_reason": "test_bollywood_mix",
                        }
                    ],
                },
                5.0,
                [{"wav_path": str(dlg_wav), "timeline_start_s": 0.2, "gain_db": 0.0}],
                str(bolly_mix_wav),
            )
            b_mix, _ = sf.read(str(bolly_mix_wav), always_2d=True, dtype="float64")
            self.assertLessEqual(float(np.max(np.abs(b_mix))), 0.96)


class DesktopUiAndIpcRoundTripTests(unittest.TestCase):
    def test_ui_choices_sqlite_ipc_and_settings_vault_roundtrip(self):
        code = r"""
import json
import os
from pathlib import Path
import sys
import traceback
from PySide6.QtWidgets import QApplication
from leafray_desktop.bridge import WorkerBridge
from leafray_desktop.main_window import MainWindow
from leafray_worker.production import ProductionRequest
from leafray_worker.templates import CreativeIntent

root, report = map(Path, sys.argv[1:])
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
app = QApplication([])
bridge = WorkerBridge(root)
try:
    bridge.start()
    win = MainWindow(data_root=root)

    # Set all Memes & SFX controls in UnifiedStudioView
    sv = win._studio_view
    sv._meme_style_combo.setCurrentIndex(0)
    sv._bollywood_sounds_chk.setChecked(False)
    sv._meme_mode_combo.setCurrentIndex(sv._meme_mode_combo.findData("creator_viral"))
    sv._meme_style_combo.setCurrentIndex(sv._meme_style_combo.findData("indian_desi"))
    sv._meme_src_builtin_chk.setChecked(True)
    sv._meme_src_public_chk.setChecked(True)
    sv._meme_src_vault_chk.setChecked(True)
    sv._allow_non_commercial_memes_chk.setChecked(True)
    sv._sfx_pack_combo.setCurrentIndex(sv._sfx_pack_combo.findData("creator_meme"))
    sv._sfx_intensity_combo.setCurrentIndex(sv._sfx_intensity_combo.findData("high"))
    sv._music_bed_combo.setCurrentIndex(sv._music_bed_combo.findData("off"))
    sv._original_audio_combo.setCurrentIndex(sv._original_audio_combo.findData(60))
    sv._end_card_combo.setCurrentIndex(sv._end_card_combo.findData("off"))

    intent_dict = sv.collect_intent()
    validated = CreativeIntent.model_validate(intent_dict)
    cc = validated.creative_choices
    assert cc.meme_mode == "creator_viral"
    assert cc.meme_style == "indian_desi"
    assert set(cc.meme_sources) == {"builtin_safe", "public_memes", "user_vault"}
    assert cc.allow_non_commercial_memes is True
    assert cc.sfx_pack == "creator_meme"
    assert cc.sfx_intensity == "high"
    assert cc.music_bed_mode == "off"
    assert cc.original_audio_pct == 60
    assert cc.end_card_mode == "off"
    assert validated.bollywood_sounds is True
    assert "Bollywood" in sv._meme_style_combo.currentText()

    # Persist via Named Pipe IPC -> SQLite -> project_get round-trip
    bridge.call_sync("project_create", {"project_id": "lock2-ipc", "name": "Lock 2 Test"})
    bridge.call_sync("project_save_brief", {"project_id": "lock2-ipc", "intent": intent_dict})
    loaded = bridge.call_sync("project_get", {"project_id": "lock2-ipc"})["creative_intent"]
    assert loaded["creative_choices"]["meme_mode"] == "creator_viral"
    assert loaded["creative_choices"]["meme_style"] == "indian_desi"
    assert loaded["creative_choices"]["sfx_pack"] == "creator_meme"
    assert loaded["creative_choices"]["sfx_intensity"] == "high"
    assert loaded["creative_choices"]["music_bed_mode"] == "off"
    assert loaded["creative_choices"]["allow_non_commercial_memes"] is True
    assert loaded["creative_choices"]["original_audio_pct"] == 60
    assert loaded["creative_choices"]["end_card_mode"] == "off"
    assert loaded["bollywood_sounds"] is True

    # Reload into StudioView & verify UI controls match
    sv2 = win._studio_view
    sv2._meme_mode_combo.setCurrentIndex(0)
    sv2._bollywood_sounds_chk.setChecked(False)
    sv2.load_project_state("lock2-ipc", "Lock 2 Test", loaded, [])
    recollected = sv2.collect_intent()
    assert recollected["creative_choices"] == loaded["creative_choices"]
    assert recollected["bollywood_sounds"] is True

    # Validate ProductionRequest plumbing
    req = ProductionRequest(asset_ids=["asset-" + "a" * 32], intent=validated)
    assert req.intent.creative_choices.sfx_pack == "creator_meme"
    assert req.intent.bollywood_sounds is True

    # Verify SettingsView vault IPC query + live Bollywood search IPC
    vault_res = bridge.call_sync("asset_vault_status", {})
    vault = vault_res["vault"]
    win._settings_view.update_vault_status(vault)
    assert "CC0 SFX:" in win._settings_view._vault_counts_lbl.text()
    assert "Bollywood Meme Sounds:" in win._settings_view._vault_counts_lbl.text()
    assert "Bollywood Visual Templates:" in win._settings_view._vault_counts_lbl.text()

    search_res = bridge.call_sync("bollywood_sound_search", {"query": "paisa hi paisa hoga", "limit": 3})
    assert search_res["query"] == "paisa hi paisa hoga"
    assert isinstance(search_res["results"], list)

    win._poll_timer.stop()
    win._toast_timer.stop()
    win._bridge.stop()
    win.close()
    report.write_text("ok", encoding="utf-8")
except Exception:
    report.write_text(traceback.format_exc(), encoding="utf-8")
finally:
    bridge.stop()
"""
        runner = STAGE00C_PY if STAGE00C_PY.is_file() else Path(sys.executable)
        TEMP_BASE.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="lr_ui_ipc_", dir=TEMP_BASE) as td:
            scratch = Path(td)
            report = scratch / "ui_ipc.txt"
            proc = subprocess.run(
                [str(runner), "-E", "-s", "-B", "-c", code, str(scratch / "data"), str(report)],
                cwd=REPO_ROOT,
                env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "TEMP": str(scratch), "TMP": str(scratch)},
                capture_output=True, text=True, timeout=60,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            rep_txt = report.read_text(encoding="utf-8") if report.is_file() else ""
            self.assertEqual(proc.returncode, 0, msg=f"stderr={proc.stderr}\nreport={rep_txt}")
            self.assertEqual(rep_txt, "ok")


if __name__ == "__main__":
    unittest.main()
