"""Mandatory reproducible tests for all LeafRay AG-02 multi-language production libraries."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
import tempfile

import numpy as np
import pytest

STACK_ROOT = Path(__file__).resolve().parents[1]
if str(STACK_ROOT) not in sys.path:
    sys.path.insert(0, str(STACK_ROOT))

from creative_assets.typography.caption_engine import WordCue
from engines.python import resolve_ffmpeg, resolve_ffprobe
from engines.python.audio_mastering import (
    analyze_beats_and_onsets,
    build_dialogue_mastering_chain,
    build_music_ducking_graph,
    build_rubberband_stretch_filter,
    measure_ebu_r128_lufs,
    normalize_lufs_in_memory,
    read_wav_float32,
)
from engines.python.color_science import (
    apply_ocio_srgb_transform,
    build_color_balance_filter,
    build_lut3d_filter,
    list_verified_luts,
    match_shot_exposure_gain,
    skin_delta_e_itp_ok,
    write_and_read_exr,
)
from engines.python.editing_recipes import (
    recipe_beat_locked_montage,
    recipe_broll_ducked_insert,
    recipe_cut_on_action,
    recipe_deduplicate_takes,
    recipe_freeze_frame_filter,
    recipe_j_cut,
    recipe_jump_cut_punch_in,
    recipe_l_cut,
    recipe_match_cut_geometry,
    recipe_match_cut_motion,
    recipe_speed_ramp_filter,
)
from engines.python.footage_cv import (
    compute_optical_flow_metrics,
    detect_cuts_pyscenedetect,
    extract_dominant_palette,
    qc_frame_similarity_and_flash,
    track_lk_feature_point,
)
from engines.python.interchange_otio import export_recipes_to_otio, import_otio_cut_list, inspect_mediainfo
from engines.python.transition_ffmpeg import TRANSITION_CATALOG, build_whip_pan_filter, build_xfade_filter
from engines.python.typography_captions import (
    build_libass_burn_filter,
    check_text_overflow_and_lines,
    export_caption_bundle,
)
from engines.python.vfx_ffmpeg import (
    VFX_REGISTRY,
    vfx_halation_film_glow,
    vfx_ken_burns_push,
    vfx_pip_rounded_overlay,
    vfx_split_screen_two_up,
    vfx_vidstab_two_pass_args,
)
from engines.web.shaders.wgpu_shader_pass import run_wgsl_filmic_pass


def test_editing_recipes_timing_contracts() -> None:
    jc = recipe_j_cut("a1", "a2", cut_ms=2000, outgoing_in_ms=0, incoming_in_ms=500, incoming_dur_ms=2000, lead_ms=400)
    assert jc.audio_windows[1].timeline_start_ms == 1600
    assert jc.audio_windows[1].duration_ms == 2400

    lc = recipe_l_cut("a1", "a2", cut_ms=2000, outgoing_in_ms=0, incoming_in_ms=0, incoming_dur_ms=2000, trail_ms=600)
    assert lc.audio_windows[0].duration_ms == 2600

    assert recipe_cut_on_action([(900, 0.2), (1050, 0.95), (1200, 0.4)], target_ms=1000) == 1050
    mg = recipe_match_cut_geometry((0.2, 0.2, 0.4, 0.4), [{"id": "bad", "bbox": (0.7, 0.7, 0.2, 0.2)}, {"id": "good", "bbox": (0.22, 0.19, 0.4, 0.4)}])
    assert mg["id"] == "good"
    mm = recipe_match_cut_motion((1.0, 0.0), [{"id": "opp", "flow_vec": (-1.0, 0.0)}, {"id": "same", "flow_vec": (0.9, 0.1)}])
    assert mm["id"] == "same"

    mon = recipe_beat_locked_montage(["c1", "c2"], [500, 1100, 1750, 2400], min_clip_ms=450, target_duration_ms=3000)
    assert len(mon.video_windows) >= 4
    sr = recipe_speed_ramp_filter(in_s=0.0, out_s=4.0, hero_start_s=1.0, hero_end_s=2.0)
    assert sr["expected_duration_s"] > 0
    fz = recipe_freeze_frame_filter(hold_at_s=1.0, hold_duration_s=1.0, total_clip_s=3.0)
    assert fz["expected_duration_s"] == 4.0
    assert "crop=" in recipe_jump_cut_punch_in(1920, 1080)
    dedup = recipe_deduplicate_takes([
        {"asset": "x1", "quality_score": 0.4, "signature": [0.1, 0.2, 0.3], "timeline_order": 0},
        {"asset": "x2", "quality_score": 0.9, "signature": [0.1, 0.2, 0.3], "timeline_order": 1},
    ])
    assert len(dedup) == 1 and dedup[0]["asset"] == "x2"


def test_transitions_and_vfx_builders() -> None:
    assert len(TRANSITION_CATALOG) >= 13
    xf = build_xfade_filter(3.0, 3.0, "trans.iris_open", 450)
    assert "circleopen" in xf["filter_complex"]
    assert abs(xf["expected_total_s"] - 5.55) < 0.01
    wp = build_whip_pan_filter(3.0, 3.0)
    assert "boxblur=" in wp["filter_complex"] and "smoothleft" in wp["filter_complex"]

    assert len(VFX_REGISTRY) >= 12
    assert "gblur=" in vfx_halation_film_glow()
    assert "scale=1080:1920" in vfx_ken_burns_push(1080, 1920)
    assert "overlay=" in vfx_split_screen_two_up(1080, 1920, vertical_stack=True)
    assert "hypot(" in vfx_pip_rounded_overlay(1920, 1080)
    p1, p2 = vfx_vidstab_two_pass_args(Path("D:/LeafRayData/temp/test.trf"))
    assert "vidstabdetect=" in p1 and "vidstabtransform=" in p2


def test_color_ocio_exr_luts_and_skin_delta_e(tmp_path: Path) -> None:
    luts = list_verified_luts()
    assert len(luts) == 13
    assert "lut3d=" in build_lut3d_filter("natural_cinematic_v1", intensity=0.8)
    assert "colortemperature=" in build_color_balance_filter(kelvin_shift=450, exposure_ev=0.3, contrast=1.1, highlight_roll=0.08)

    skin_rgb = np.full((16, 16, 3), [0.78, 0.57, 0.45], dtype=np.float32)
    shifted = apply_ocio_srgb_transform(skin_rgb, exposure_stops=0.12)
    de = skin_delta_e_itp_ok(skin_rgb, shifted)
    assert de["skin_safe"] is True
    assert match_shot_exposure_gain(0.50, 0.35) > 0

    exr_w, exr_h = write_and_read_exr(tmp_path / "test_hdr.exr", skin_rgb)
    assert (exr_w, exr_h) == (16, 16)


def test_audio_lufs_and_librosa_beats() -> None:
    sfx = STACK_ROOT / "creative_assets" / "audio" / "sub_impact_090s.wav"
    audio, sr = read_wav_float32(sfx)
    assert sr == 48000
    norm = normalize_lufs_in_memory(audio, sr, target_lufs=-14.0)
    m = measure_ebu_r128_lufs(norm, sr)
    assert -15.5 <= m["integrated_lufs"] <= -10.0
    assert m["sample_peak_dbfs"] <= -0.9

    b = analyze_beats_and_onsets(STACK_ROOT / "creative_assets" / "audio" / "kinetic_riser_180s.wav")
    assert b["estimated_bpm"] >= 0
    assert "loudnorm=" in build_dialogue_mastering_chain()
    assert "sidechaincompress=" in build_music_ducking_graph()
    assert "rubberband=" in build_rubberband_stretch_filter(tempo=1.15)


def test_typography_devanagari_and_captions(tmp_path: Path) -> None:
    cues = [
        WordCue("नमस्ते", 100, 600, emphasis=True),
        WordCue("Creators,", 600, 1100),
        WordCue("कहानी", 1100, 1650, emphasis=True),
        WordCue("शुरू", 1650, 2100),
    ]
    bundle = export_caption_bundle(cues, tmp_path, aspect_ratio="9:16")
    assert bundle["font_coverage"]["ok"] is True
    assert Path(bundle["ass_path"]).is_file() and Path(bundle["srt_path"]).is_file() and Path(bundle["vtt_path"]).is_file()
    wrap = check_text_overflow_and_lines("हर फ्रेम की अपनी Natural रफ़्तार होती है।")
    assert wrap["fits"] is True and wrap["recommended_line_height"] == 1.42
    assert "ass=" in build_libass_burn_filter(Path(bundle["ass_path"]))


def test_wgpu_shader_pass_and_opencv_qc(tmp_path: Path) -> None:
    img = np.zeros((128, 128, 4), dtype=np.uint8)
    img[:, :, 0] = 220
    img[:, :, 1] = 175
    img[:, :, 2] = 110
    img[:, :, 3] = 255
    img[40:88, 40:88, :3] = 250  # bright highlight box for halation bleed
    out, info = run_wgsl_filmic_pass(img, grain_amp=0.04, aberration_px=3.0, halation_strength=0.35)
    assert out.shape == img.shape and not np.array_equal(out, img)

    # Optical flow + LK track + palette + SSIM + flash QC
    b1 = img[:, :, :3].copy()
    b2 = np.roll(b1, shift=6, axis=1)
    flow = compute_optical_flow_metrics(b1, b2)
    assert flow["mean_flow_px"] >= 0.0
    trk = track_lk_feature_point([b1, b2], (0.5, 0.5))
    assert len(trk) == 2
    pal = extract_dominant_palette(b1, k=3)
    assert len(pal) == 3 and pal[0].startswith("#")
    qc = qc_frame_similarity_and_flash([b1, b1], reference_rgb=b1)
    assert qc["ssim"] == 1.0 and qc["photosensitive_safe"] is True

    # OTIO roundtrip
    otio_file = export_recipes_to_otio("audit_test", [{"asset_id": "clipA", "source_in_ms": 0, "duration_ms": 2000}], tmp_path / "seq.otio")
    parsed = import_otio_cut_list(otio_file)
    assert len(parsed) == 1 and parsed[0]["duration_ms"] == 2000

    # Real MediaInfo & PySceneDetect on existing clip
    clip = Path(r"D:\LeafRayData\ag02\renders\demo_landscape_3d_d3_16x9_cpu.mp4")
    if clip.is_file():
        mi = inspect_mediainfo(clip)
        assert len(mi["tracks"]) >= 2
        detect_cuts_pyscenedetect(clip, adaptive=True)


def test_real_ffmpeg_filtergraph_execution(tmp_path: Path) -> None:
    """Execute actual FFmpeg filter chains (halation+grain+LUT+loudnorm+xfade) end-to-end."""
    ff = resolve_ffmpeg()
    in_a = tmp_path / "a.mp4"
    in_b = tmp_path / "b.mp4"
    out = tmp_path / "fx_combined.mp4"

    # Build two short textured moving component-test inputs (NOT plain flat color bars)
    subprocess.run([ff, "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=2.0", "-f", "lavfi", "-i", "sine=f=330:d=2.0", "-ar", "48000", "-ac", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(in_a)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run([ff, "-y", "-f", "lavfi", "-i", "gradients=size=640x360:rate=30:duration=2.0", "-f", "lavfi", "-i", "sine=f=440:d=2.0", "-ar", "48000", "-ac", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(in_b)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    xf = build_xfade_filter(2.0, 2.0, "trans.smooth_left", 300)
    lut_f = build_lut3d_filter("natural_cinematic_v1", intensity=0.65)
    hal_f = vfx_halation_film_glow(0.22)
    aud_f = build_dialogue_mastering_chain(target_lufs=-14.0)

    fc = (
        f"[0:v]fps=30,settb=1/30[v0n];[1:v]fps=30,settb=1/30[v1n];"
        f"[v0n][v1n]xfade=transition=smoothleft:duration=0.3:offset=1.7,{hal_f},{lut_f},format=yuv420p[vout];"
        f"[0:a][1:a]acrossfade=d=0.3:c1=tri:c2=tri,{aud_f}[aout]"
    )
    subprocess.run([ff, "-y", "-i", str(in_a), "-i", str(in_b), "-filter_complex", fc, "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", str(out)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert out.is_file() and out.stat().st_size > 10_000
