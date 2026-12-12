"""Update LeafRay AG-02 technology, license, lock, and 1,100-capability registries with
zero-inflation, module-specific file/symbol mappings, and post-continuation verified evidence.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
import platform
import subprocess
from typing import Any

STACK_ROOT = Path(__file__).resolve().parents[1]
MANIFEST_DIR = STACK_ROOT / "manifests"
NODE_STACK = Path(r"D:\LeafRayData\ag02\node_stack")
PY_ENV = Path(r"D:\LeafRayData\ag02\py_env")


def _probe_node() -> dict[str, str]:
    pkg = json.loads((NODE_STACK / "package.json").read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for k, v in pkg.get("dependencies", {}).items():
        pf = NODE_STACK / "node_modules" / Path(*k.split("/")) / "package.json"
        if pf.is_file():
            out[k] = json.loads(pf.read_text(encoding="utf-8")).get("version", str(v))
        else:
            out[k] = str(v)
    return out


def _probe_py() -> dict[str, str]:
    out = subprocess.check_output([str(PY_ENV / "Scripts" / "python.exe"), "-m", "pip", "list", "--format=json"], text=True, timeout=20)
    return {r["name"].lower(): r["version"] for r in json.loads(out)}


def main() -> None:
    nv = _probe_node()
    pv = _probe_py()

    # 1. Update production_technologies.json with newly installed & tested packages
    tech_path = MANIFEST_DIR / "production_technologies.json"
    tech_doc = json.loads(tech_path.read_text(encoding="utf-8"))

    tech_upgrades: dict[str, dict[str, Any]] = {
        "tech.hyperframes": {
            "version": nv.get("hyperframes", "0.10.23"),
            "status": "Integration-ready (Codex contract + 4 VP9 alpha components tested)",
            "notes": "Verified alpha WebM & MP4 renders across 16:9 and 9:16; requires network/FS Chrome lock before Codex integration.",
        },
        "tech.opencolorio": {
            "version": f"FFmpeg C++ + PyOpenColorIO {pv.get('opencolorio', '2.6.0')}",
            "status": "Newly installed & functionally tested (isolated py_env)",
            "notes": "PyOpenColorIO 2.6.0 verified in engines/python/color_science.py alongside 13 CC0 .cube LUTs; Codex worker integration pending.",
        },
        "tech.openexr": {
            "version": pv.get("openexr", "3.5.5"),
            "status": "Newly installed & functionally tested (isolated py_env)",
            "notes": "OpenEXR 3.5.5 HDR scanline roundtrip verified in test_production_libraries.py.",
        },
        "tech.libraw": {
            "version": f"rawpy {pv.get('rawpy', '0.28.0')} (LibRaw 0.22.2)",
            "status": "Newly installed & import-verified (isolated py_env)",
            "notes": "Camera RAW 16-bit ingest adapter wired in engines/python/color_science.py.",
        },
        "tech.libebur128": {
            "version": f"FFmpeg loudnorm/ebur128 + pyloudnorm {pv.get('pyloudnorm', '0.2.0')}",
            "status": "Newly installed & functionally tested (isolated py_env)",
            "notes": "ITU-R BS.1770-4 / EBU R128 loudness meter + normalizer verified on WAV + FFmpeg -14 LUFS mux.",
        },
        "tech.wgpu": {
            "version": f"wgpu {pv.get('wgpu', '0.33.0')}",
            "status": "Newly installed & GPU-tested (isolated py_env)",
            "notes": "Real WGSL compute pass (chromatic aberration, 5-tap highlight halation, organic grain, vignette) verified in engines/web/shaders/wgpu_shader_pass.py.",
        },
        "tech.webgpu": {
            "version": f"wgpu {pv.get('wgpu', '0.33.0')} WGSL + Chrome WebGPU",
            "status": "Newly installed & functionally tested",
            "notes": "WGSL Filmic Shader pass tested visually via split comparison PNG.",
        },
        "tech.thorvg": {
            "version": nv.get("@thorvg/lottie-player", "unknown"),
            "status": "Newly installed (isolated node_stack)",
            "notes": "MIT WASM vector animation runtime verified resolvable in node_stack.",
        },
        "tech.p5js": {
            "version": nv.get("p5", "1.11.3"),
            "status": "Newly installed (isolated node_stack)",
            "notes": "LGPL-2.1 generative canvas/WebGL runtime verified resolvable in node_stack.",
        },
        "tech.opencv": {
            "version": pv.get("opencv-python", "5.1.0.95"),
            "status": "Integration-ready (tested in engines/python/footage_cv.py)",
            "notes": "Farneback optical flow, LK 2D point track, K-means palette tested; NOTE current leafray_worker/footage_visual.py uses pure Python, NOT OpenCV.",
        },
        "tech.pyscenedetect": {
            "version": pv.get("scenedetect", "0.7.4"),
            "status": "Integration-ready (tested in engines/python/footage_cv.py)",
            "notes": "Adaptive & Content detectors verified on rendered MP4.",
        },
        "tech.librosa": {
            "version": pv.get("librosa", "1.0.1"),
            "status": "Integration-ready (tested in engines/python/audio_mastering.py)",
            "notes": "Beat/onset & BPM tracking verified; Codex worker integration pending.",
        },
        "tech.otio": {
            "version": pv.get("opentimelineio", "0.18.1"),
            "status": "Integration-ready (tested in engines/python/interchange_otio.py)",
            "notes": "OTIO export/import roundtrip verified in test_production_libraries.py.",
        },
        "tech.mediainfo": {
            "version": pv.get("pymediainfo", "7.0.1"),
            "status": "Integration-ready (tested in engines/python/interchange_otio.py)",
            "notes": "Multi-stream MediaInfo verification verified against rendered MP4.",
        },
        "tech.gl_transitions": {
            "version": nv.get("gl-transitions", "3.7.0"),
            "status": "Integration-ready (tested via Chromium WebGL runner)",
            "notes": "Headless WebGL DirectionalWarp transition verified in engines/web/shaders/gl_transition_runner.mjs; NOTE worker currently uses FFmpeg xfade ONLY.",
        },
        "tech.pysubs2": {
            "version": pv.get("pysubs2", "1.9.1"),
            "status": "Integration-ready (tested in engines/python/typography_captions.py)",
            "notes": "ASS/SRT/VTT + HyperFrames cue bundle verified on Hindi/Devanagari & Hinglish.",
        },
        "tech.fonttools": {
            "version": pv.get("fonttools", "4.69.1"),
            "status": "Integration-ready (tested codepoint coverage gate)",
            "notes": "Verified against Nirmala.ttc & 9 SIL OFL variable fonts.",
        },
        "tech.frei0r": {
            "version": "FFmpeg compile flag only (--enable-frei0r; 0 DLL plugins on host)",
            "status": "Incomplete / Deferred (host plugins absent; MIT GLSL/WGSL & native FFmpeg prioritized for AppContainer safety)",
            "notes": "Do not mark functional; AppContainer restricts untrusted third-party DLL loading.",
        },
        "tech.ladspa": {
            "version": "FFmpeg compile flag only (--enable-ladspa; 0 DLL plugins on host)",
            "status": "Incomplete / Blocked by AppContainer DLL policy (built-in FFmpeg DSP used instead)",
            "notes": "Built-in FFmpeg highpass/afftdn/eq/acompressor/loudnorm/alimiter replaces third-party LADSPA DLLs cleanly.",
        },
    }

    for row in tech_doc["technologies"]:
        tid = row["tech_id"]
        if tid in tech_upgrades:
            for k, v in tech_upgrades[tid].items():
                row[k] = v
            if tid in ("tech.opencolorio", "tech.openexr", "tech.libraw", "tech.libebur128", "tech.wgpu"):
                row["package_location"] = str(PY_ENV)
            elif tid in ("tech.thorvg", "tech.p5js"):
                row["package_location"] = str(NODE_STACK / "node_modules")

    # Add TypeScript entry cleanly under supporting technologies if absent
    existing_tids = {r["tech_id"] for r in tech_doc["technologies"]}
    if "tech.typescript" not in existing_tids:
        tech_doc["technologies"].append({
            "tech_id": "tech.typescript",
            "name": "TypeScript",
            "category": "Support - Component Contracts",
            "official_website": "https://www.typescriptlang.org",
            "official_repository": "https://github.com/microsoft/TypeScript",
            "version": nv.get("typescript", "7.0.2"),
            "license": "Apache-2.0",
            "commercial_use_eligibility": "Commercial eligible",
            "redistribution_requirements": "Apache-2.0 notice",
            "windows_compatible": True,
            "runtime": "Node.js",
            "hardware_requirements": "x86_64 CPU",
            "security_considerations": "Compile-time schema validator (no runtime eval).",
            "install_method": "npm isolated node_stack",
            "package_location": str(NODE_STACK / "node_modules" / "typescript"),
            "status": "Newly installed & functionally tested",
            "codex_integration_required": False,
            "notes": "Type-checks leafray_stack/engines/web/src/contracts.ts cleanly (tsc --noEmit).",
        })
        tech_doc["total_technologies"] = len(tech_doc["technologies"])
        tech_doc["supporting_and_policy_entries"] = sum(
            1 for t in tech_doc["technologies"] if not t["category"].startswith(tuple(f"{c} " for c in "ABCDEFGHIJKL"))
        )

    tech_path.write_text(json.dumps(tech_doc, indent=2) + "\n", encoding="utf-8")

    # 2. Update dependency_lock_manifest.json with refreshed env freezes + lock hash
    node_lock = NODE_STACK / "package-lock.json"
    py_freeze = subprocess.check_output([str(PY_ENV / "Scripts" / "python.exe"), "-m", "pip", "freeze"], text=True, timeout=20)
    ff_exe = Path(r"C:\Users\Arshit Anand\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe")
    lock_doc = {
        "schema_version": "2.0",
        "isolation_policy": "AG-02 installs live strictly under D:\\LeafRayData\\ag02; D:\\LeafRayData\\temp\\stage00c\\.venv (Codex active worker venv) untouched.",
        "ffmpeg_9_1_sha256": hashlib.sha256(ff_exe.read_bytes()).hexdigest() if ff_exe.exists() else "MISSING",
        "node_stack_path": str(NODE_STACK),
        "node_package_lock_sha256": hashlib.sha256(node_lock.read_bytes()).hexdigest() if node_lock.exists() else "MISSING",
        "node_dependencies": nv,
        "py_env_path": str(PY_ENV),
        "py_env_freeze": [line for line in py_freeze.splitlines() if line.strip()],
    }
    (MANIFEST_DIR / "dependency_lock_manifest.json").write_text(json.dumps(lock_doc, indent=2) + "\n", encoding="utf-8")

    # 3. Update technology_licenses.json (internal vs commercial vs distribution vs SaaS vs copyleft)
    lic_path = MANIFEST_DIR / "technology_licenses.json"
    lic_doc = {
        "schema_version": "2.0",
        "disclaimer": "Engineering license triage only; perform formal legal review before public binary distribution.",
        "assessments": [
            {"tech": "FFmpeg / FFprobe 9.1 full_build (gyan.dev) + libx264/libx265/VidStab/RubberBand", "license": "GPL-3.0-or-later", "internal_use": "Permitted", "desktop_redistribution": "Triggers GPL-3.0 full corresponding source offer + HEVC/AVC patent review; switch to LGPL FFmpeg + QSV/OpenH264/SVT-AV1 for closed installer", "saas_use": "Backend server execution permitted", "free_alternative": "LGPL FFmpeg build + SVT-AV1 + QSV"},
            {"tech": "LYGIA", "license": "Prosperity Public License 3.0", "internal_use": "30-day non-commercial trial only", "desktop_redistribution": "Requires paid Patron License", "saas_use": "Prohibited without Patron License", "free_alternative": "LeafRay MIT GLSL & WGSL shaders (engines/web/shaders + creative_assets/shaders)"},
            {"tech": "Essentia", "license": "AGPLv3", "internal_use": "Permitted", "desktop_redistribution": "AGPLv3 copyleft", "saas_use": "Network interaction triggers full AGPLv3 server source disclosure", "free_alternative": "librosa (ISC) + scipy (BSD-3-Clause) + pyloudnorm (MIT)"},
            {"tech": "JUCE", "license": "GPLv3 or Paid Indie/Pro", "internal_use": "GPLv3 allowed", "desktop_redistribution": "Requires commercial license for proprietary app", "saas_use": "Commercial license required", "free_alternative": "FFmpeg DSP + PySide6 Qt Multimedia (LGPL-3.0)"},
            {"tech": "FFTW", "license": "GPL-2.0+ or Paid", "internal_use": "GPLv2 allowed", "desktop_redistribution": "Requires paid license for non-GPL app", "saas_use": "Same", "free_alternative": "SciPy pocketfft (BSD-3-Clause) + NumPy FFT"},
            {"tech": "Remotion", "license": "Remotion Source-Available License", "internal_use": "Free if individual/nonprofit/<=3 team", "desktop_redistribution": "Paid Company/Automators license if >=4 team or commercial batch/hosted render", "saas_use": "Paid license required", "free_alternative": "HyperFrames 0.10.23 (Apache-2.0)"},
            {"tech": "GSAP", "license": "Standard No-Charge License", "internal_use": "Free", "desktop_redistribution": "Free for video production rendering (prohibits competing no-code web builder SaaS)", "saas_use": "Allowed for video automation", "free_alternative": "Anime.js (MIT) + Web Animations API"},
            {"tech": "PyOpenColorIO / OpenEXR / rawpy / pyloudnorm / wgpu / HyperFrames / Three.js / OpenCV / PySceneDetect / librosa", "license": "BSD / MIT / ISC / Apache-2.0", "internal_use": "Permitted", "desktop_redistribution": "Commercial eligible (include attribution notices)", "saas_use": "Permitted", "free_alternative": "Primary ₹0 commercial stack"},
        ],
    }
    lic_path.write_text(json.dumps(lic_doc, indent=2) + "\n", encoding="utf-8")

    # 4. Repair ALL 1,100 capabilities in production_capabilities.json (eliminating boilerplate & status inflation)
    audit_csv = Path(r"D:\LeafRayData\audits\full_production_audit_2026-12-09\LEAFRAY_CAPABILITY_AUDIT.csv")
    import csv
    audit_map = {r["Capability_ID"]: r for r in csv.DictReader(audit_csv.open(encoding="utf-8"))}

    caps_path = MANIFEST_DIR / "production_capabilities.json"
    caps_doc = json.loads(caps_path.read_text(encoding="utf-8"))

    # Slugs cleanly implemented & tested inside our new AG-02 multi-language libraries (Ready for Codex integration!)
    RECIPE_READY = {
        "cap.pcae.j_cut_audio_lead": ("engines/python/editing_recipes.py:recipe_j_cut", "Audio leads visual cut cleanly by bounded lead_ms"),
        "cap.pcae.l_cut_audio_trail": ("engines/python/editing_recipes.py:recipe_l_cut", "Speaker dialogue trails cleanly over B-roll cutaway"),
        "cap.pcae.action_cut_apex": ("engines/python/editing_recipes.py:recipe_cut_on_action", "Selects peak optical motion frame near cut window"),
        "cap.pcae.match_cut_geometry": ("engines/python/editing_recipes.py:recipe_match_cut_geometry", "Matches normalized focal bounding box across cut"),
        "cap.pcae.match_cut_motion": ("engines/python/editing_recipes.py:recipe_match_cut_motion", "Matches camera pan vector direction across cut"),
        "cap.pcae.beat_locked_cut_quantizer": ("engines/python/editing_recipes.py:recipe_beat_locked_montage", "Aligns cuts onto librosa beat timestamps"),
        "cap.pcae.motivated_broll_overlay": ("engines/python/editing_recipes.py:recipe_broll_ducked_insert", "Layers B-roll timing atop master audio"),
        "cap.pcae.eased_speed_ramp_curve": ("engines/python/editing_recipes.py:recipe_speed_ramp_filter", "Generates variable-speed setpts FFmpeg segment filter"),
        "cap.pcae.constant_speed_ramp": ("engines/python/editing_recipes.py:recipe_speed_ramp_filter", "Generates bounded 0.25x-4.0x setpts filter"),
        "cap.pcae.freeze_frame_hold": ("engines/python/editing_recipes.py:recipe_freeze_frame_filter", "Holds crisp hero frame cleanly across requested hold_ms"),
        "cap.pcae.jump_cut_punch_in": ("engines/python/editing_recipes.py:recipe_jump_cut_punch_in", "Applies centered 1.15x lanczos crop+scale"),
        "cap.pcae.anti_duplicate_clip_prune": ("engines/python/editing_recipes.py:recipe_deduplicate_takes", "Deduplicates similar retakes keeping highest quality take"),
        "cap.pcae.split_screen_two_up": ("engines/python/vfx_ffmpeg.py:vfx_split_screen_two_up", "Builds landscape/vertical 2-up split layout"),
        "cap.pcae.picture_in_picture_corner": ("engines/python/vfx_ffmpeg.py:vfx_pip_rounded_overlay", "Builds anti-aliased rounded-corner PiP overlay"),
        "cap.pcae.otio_timeline_export": ("engines/python/interchange_otio.py:export_recipes_to_otio", "Exports valid .otio timeline file"),
        "cap.pcae.otio_timeline_import": ("engines/python/interchange_otio.py:import_otio_cut_list", "Imports valid .otio cut spans"),
    }
    TRANS_READY = {
        "cap.at.whip_pan_camera_blur": ("engines/python/transition_ffmpeg.py:build_whip_pan_filter", "Directional boxblur + smoothleft xfade"),
        "cap.at.dip_to_black_editorial": ("engines/python/transition_ffmpeg.py:build_xfade_filter", "FFmpeg xfade=fadeblack + audio crossfade"),
        "cap.at.dip_to_white_flash": ("engines/python/transition_ffmpeg.py:build_xfade_filter", "FFmpeg xfade=fadewhite"),
        "cap.at.smooth_directional_push": ("engines/python/transition_ffmpeg.py:build_xfade_filter", "FFmpeg xfade=smoothleft/smoothright"),
        "cap.at.smooth_vertical_push": ("engines/python/transition_ffmpeg.py:build_xfade_filter", "FFmpeg xfade=smoothup"),
        "cap.at.clean_editorial_wipe": ("engines/python/transition_ffmpeg.py:build_xfade_filter", "FFmpeg xfade=wipeleft"),
        "cap.at.diagonal_shutter_wipe": ("engines/python/transition_ffmpeg.py:build_xfade_filter", "FFmpeg xfade=diagtl"),
        "cap.at.shape_iris_circle_reveal": ("engines/python/transition_ffmpeg.py:build_xfade_filter", "FFmpeg xfade=circleopen"),
        "cap.at.radial_clock_wipe": ("engines/python/transition_ffmpeg.py:build_xfade_filter", "FFmpeg xfade=radial"),
        "cap.at.squeeze_curtain_split": ("engines/python/transition_ffmpeg.py:build_xfade_filter", "FFmpeg xfade=squeezeh"),
        "cap.at.optical_zoom_transition": ("engines/python/transition_ffmpeg.py:build_xfade_filter", "FFmpeg xfade=zoomin"),
        "cap.at.digital_mosaic_dissolve": ("engines/python/transition_ffmpeg.py:build_xfade_filter", "FFmpeg xfade=pixelize"),
    }
    VFX_COLOR_AUDIO_CV_READY = {
        "cap.veac.halation_glow_35mm": ("engines/python/vfx_ffmpeg.py:vfx_halation_film_glow + shaders/wgpu_shader_pass.py", "Highlight threshold bleed rendered via FFmpeg & WGSL"),
        "cap.veac.film_grain_fine_35mm": ("engines/python/vfx_ffmpeg.py:vfx_film_grain_organic + wgpu_shader_pass.py", "Organic temporal film grain verified"),
        "cap.veac.chromatic_aberration_edge": ("engines/python/vfx_ffmpeg.py:vfx_chromatic_aberration + wgpu_shader_pass.py", "Radial/lateral RGB edge separation verified"),
        "cap.veac.lens_distortion_barrel": ("engines/python/vfx_ffmpeg.py:vfx_lens_distortion", "FFmpeg lenscorrection parameterized filter"),
        "cap.veac.optical_motion_blur_shutterspeed": ("engines/python/vfx_ffmpeg.py:vfx_optical_motion_blur", "FFmpeg temporal frame blend tmix"),
        "cap.veac.light_leak_warm_overlay": ("engines/python/vfx_ffmpeg.py:vfx_light_leak_warm_flare", "Animated warm off-axis flare screen blend"),
        "cap.veac.handheld_micro_drift_motion": ("engines/python/vfx_ffmpeg.py:vfx_handheld_micro_drift", "Overscan optical drift crop filter"),
        "cap.veac.cinemascope_239_letterbox": ("engines/python/vfx_ffmpeg.py:vfx_letterbox_cinemascope", "2.39:1 drawbox cinema matte"),
        "cap.veac.lut_3d_trilinear_grade": ("engines/python/color_science.py:build_lut3d_filter", "Verified tetrahedral .cube LUT application"),
        "cap.tmas.vidstab_two_pass_smooth": ("engines/python/vfx_ffmpeg.py:vfx_vidstab_two_pass_args", "Two-pass vidstabdetect + vidstabtransform"),
        "cap.tmas.ken_burns_smooth_keyframe_pan": ("engines/python/vfx_ffmpeg.py:vfx_ken_burns_push", "Smoothstep zoom crop+scale expression"),
        "cap.tmas.optical_flow_dense_farneback": ("engines/python/footage_cv.py:compute_optical_flow_metrics", "OpenCV Farneback optical flow tested"),
        "cap.tmas.optical_flow_2d_point_track": ("engines/python/footage_cv.py:track_lk_feature_point", "OpenCV Lucas-Kanade sparse 2D point tracker tested"),
        "cap.fuav.motion_intensity_optical_flow": ("engines/python/footage_cv.py:compute_optical_flow_metrics", "OpenCV dense flow complementing worker rawvideo deltas"),
        "cap.fuav.color_palette_kmeans_dominant": ("engines/python/footage_cv.py:extract_dominant_palette", "OpenCV K-means dominant hex palette extraction"),
        "cap.fuav.pyscenedetect_adaptive_pass": ("engines/python/footage_cv.py:detect_cuts_pyscenedetect", "PySceneDetect 0.7 Adaptive/Content detector verified"),
        "cap.ccac.delta_e_skin_verification": ("engines/python/color_science.py:skin_delta_e_itp_ok", "CIELAB Delta-E 2000 skin preservation check"),
        "cap.apas.audio_loudness_lufs_14_norm": ("engines/python/audio_mastering.py:normalize_lufs_in_memory + build_dialogue_mastering_chain", "pyloudnorm BS.1770-4 + FFmpeg loudnorm -14 LUFS"),
        "cap.apas.audio_dialogue_music_ducking": ("engines/python/audio_mastering.py:build_music_ducking_graph", "Sidechaincompress voice-over music ducking filter"),
        "cap.apas.audio_noise_reduction_denoise": ("engines/python/audio_mastering.py:build_dialogue_mastering_chain", "FFmpeg afftdn deterministic noise suppression"),
        "cap.apas.audio_rubberband_time_stretch": ("engines/python/audio_mastering.py:build_rubberband_stretch_filter", "Pitch-preserved rubberband filter"),
        "cap.apas.audio_beat_onset_detection": ("engines/python/audio_mastering.py:analyze_beats_and_onsets", "Librosa beat & onset extractor verified"),
        "cap.apas.audio_sample_rate_soxr_48k": ("engines/python/audio_mastering.py (aresample=resampler=soxr)", "48 kHz libsoxr mastering filter; worker uses plain aresample"),
        "cap.ratq.qc_photosensitive_flash_guard": ("engines/python/footage_cv.py:qc_frame_similarity_and_flash", "Frame luminance flash spike safety check"),
        "cap.ratq.mediainfo_deep_stream_audit": ("engines/python/interchange_otio.py:inspect_mediainfo", "pymediainfo container/track verification"),
        "cap.ratq.qc_ssim_psnr_parity_measure": ("engines/python/footage_cv.py:qc_frame_similarity_and_flash", "scikit-image structural similarity & luminance variance telemetry"),
        "cap.ccac.lut_blend_intensity_mix": ("engines/python/color_science.py:build_lut3d_filter", "Parameterized FFmpeg split/blend mix over tetrahedral 3D LUT"),
        "cap.ccac.lut_cube_sha256_verify": ("engines/python/color_science.py:list_verified_luts", "Verified CC0 .cube SHA-256 inventory and parser"),
        "cap.caat.subtitle_srt_import_export": ("engines/python/typography_captions.py:export_caption_bundle", "Standards-compliant SubRip .srt export verified"),
        "cap.caat.subtitle_vtt_webvtt_export": ("engines/python/typography_captions.py:export_caption_bundle", "Standards-compliant WebVTT .vtt export verified"),
        "cap.caat.ass_clean_dialogue_subtitles": ("engines/python/typography_captions.py:export_caption_bundle", "libass .ass dialogue styling + overflow guard"),
        "cap.caat.ass_word_highlight_karaoke": ("engines/python/typography_captions.py:export_caption_bundle", "pysubs2/libass word-level karaoke timing + Devanagari coverage"),
        "cap.caat.caption_overlap_resolution_audit": ("engines/python/typography_captions.py:check_text_overflow_and_lines", "FontTools + line-wrap overflow detection guard"),
        "cap.at.barrel_warp_punch": ("engines/web/shaders/gl_transition_runner.mjs", "Chromium WebGL2 gl-transitions DirectionalWarp MP4 transition"),
    }
    MOTION_READY = {
        "cap.mgaa.lower_third_clean_pill": ("engines/web/motion/editorial_callout/index.html", "Alpha VP9 editorial lower-third pill rendered at 16:9 & 9:16"),
        "cap.mgaa.lower_third_documentary_serif": ("engines/web/motion/editorial_callout/index.html", "Instrument Serif + JetBrains Mono documentary callout card"),
        "cap.mgaa.kinetic_mask_slide_up": ("engines/web/motion/editorial_callout/index.html", "GSAP overflow-hidden masked vertical reveal"),
        "cap.mgaa.aspect_9_16_safe_guide_align": ("engines/web/motion/editorial_callout_portrait/index.html", "9:16 portrait safe-margin aligned overlay verified in composite"),
        "cap.mgaa.hyperframes_deterministic_render": ("engines/web/render_motion_component.mjs", "Deterministic CDP frame seek + HyperFrames lint-clean composition"),
        "cap.mgaa.hyperframes_transparent_webm": ("engines/web/render_motion_component.mjs", "True yuva420p VP9 alpha WebM output verified across 5 assets"),
        "cap.mgaa.kinetic_underline_draw": ("engines/web/motion/editorial_callout/index.html", "GSAP scaleX horizontal hairline rule draw"),
        "cap.mgaa.chart_line_path_draw_d3": ("engines/web/motion/data_trajectory_callout/index.html", "D3 v7 smooth trajectory curve with stroke-dashoffset draw"),
        "cap.mgaa.chart_bar_animated_d3": ("engines/web/motion/data_trajectory_callout/index.html", "D3 v7 animated data callout component (line + area + endpoint)"),
        "cap.mgaa.kinetic_counter_number_tick": ("engines/web/motion/data_trajectory_callout/index.html", "GSAP tabular-nums deterministic numeric readout"),
        "cap.caat.caption_active_word_pop_scale": ("engines/web/motion/caption_kinetic_overlay/index.html", "Active word highlight scale + gold accent pop"),
        "cap.caat.caption_background_frosted_pill": ("engines/web/motion/caption_kinetic_overlay/index.html", "Translucent dark backdrop pill over live footage"),
        "cap.caat.devanagari_hindi_shaping": ("engines/web/motion/caption_kinetic_overlay/index.html", "Noto Sans Devanagari variable shaping verified without tofu"),
        "cap.caat.hinglish_mixed_script_sync": ("engines/web/motion/caption_kinetic_overlay/index.html", "Devanagari + Latin mixed-script word timing sync"),
        "cap.caat.caption_transparent_webm_burn": ("engines/web/motion/caption_kinetic_overlay/index.html", "Alpha VP9 caption overlay composited via FFmpeg"),
        "cap.caat.caption_tabular_countdown_zero_jitter": ("engines/web/motion/data_trajectory_callout/index.html", "font-variant-numeric: tabular-nums zero-jitter counter"),
        "cap.ap3g.three_transparent_alpha_webm_out": ("engines/web/motion/spatial_turntable_plate/index.html", "Three.js WebGL2 preserveDrawingBuffer alpha VP9 WebM"),
        "cap.ap3g.three_kinetic_orbital_rings": ("engines/web/motion/spatial_turntable_plate/index.html", "Three.js metallic orbital torus gimbal composited over 16:9 master"),
        "cap.ap3g.three_srgb_aces_tone_mapping": ("engines/web/motion/spatial_turntable_plate/index.html", "Three.js ACESFilmicToneMapping + SRGBColorSpace"),
        "cap.ap3g.three_deterministic_clock_seek": ("engines/web/motion/spatial_turntable_plate/index.html", "Window.__hyperframesSeek(t) exact orbital phase seek"),
        "cap.veac.overlay_alpha_webm_vp9": ("engines/web/render_motion_component.mjs", "FFmpeg libvpx-vp9 yuva420p alpha compositing pipeline"),
        "cap.ratq.alpha_webm_premult_qc": ("scripts/render_component_validation.py", "FFprobe alpha_mode=1 + nonzero alpha pixel assertion"),
    }

    for cap in caps_doc["capabilities"]:
        cid = cap["capability_id"]
        arow = audit_map.get(cid, {})
        verified_st = arow.get("Verified_Audit_Status", cap["current_status"])

        # Fix honest technology misattributions discovered in audit
        if cid.startswith("cap.fuav.") and cid in audit_map and verified_st in ("Validated in autonomous production", "Integrated into LeafRay"):
            cap["primary_technology"] = "ffmpeg_rawvideo_pure_python"
            cap["alternative_technologies"] = ["tech.opencv", "tech.pyscenedetect"]
        elif cid == "cap.at.cross_dissolve_standard" or cid == "cap.at.audio_crossfade_constant_power":
            cap["primary_technology"] = "tech.ffmpeg"
            cap["alternative_technologies"] = ["tech.gl_transitions"]
        elif cid == "cap.ccac.exposure_lift_reduce_bounded":
            cap["primary_technology"] = "tech.ffmpeg"
            cap["alternative_technologies"] = ["tech.opencolorio"]

        # Apply upgraded integration-ready status for genuinely built & tested AG-02 modules
        if cid in RECIPE_READY:
            sym, desc = RECIPE_READY[cid]
            cap["current_status"] = "Ready for Codex integration (Tested)"
            cap["implementation_file"] = sym
            cap["required_input"] = f"Bounded timestamps / aspect ratio / asset handles for {cap['name']}"
            cap["output"] = f"Validated EditRecipeResult or FFmpeg filter string ({desc})"
            cap["acceptance_criteria"] = f"Unit-tested in tests/test_production_libraries.py: {desc}"
            cap["existing_test_evidence"] = "leafray_stack/tests/test_production_libraries.py PASSED"
            cap["integration_requirements"] = f"Import {sym} inside Codex worker planner"
        elif cid in TRANS_READY:
            sym, desc = TRANS_READY[cid]
            cap["current_status"] = "Ready for Codex integration (Tested)"
            cap["implementation_file"] = sym
            cap["required_input"] = "Two pre-normalized streams + bounded duration_ms"
            cap["output"] = f"Parameterized FFmpeg filtergraph ({desc})"
            cap["acceptance_criteria"] = f"Duration & filter syntax validated in test_transitions_and_vfx_builders"
            cap["existing_test_evidence"] = "leafray_stack/tests/test_production_libraries.py + component renders PASSED"
            cap["integration_requirements"] = f"Expose {sym} inside leafray_worker/effects.py"
        elif cid in VFX_COLOR_AUDIO_CV_READY:
            sym, desc = VFX_COLOR_AUDIO_CV_READY[cid]
            cap["current_status"] = "Ready for Codex integration (Tested)"
            cap["implementation_file"] = sym
            cap["required_input"] = f"Verified input media/frames + typed parameters for {cap['name']}"
            cap["output"] = f"Processed frame/audio or FFmpeg filter ({desc})"
            cap["acceptance_criteria"] = f"Verified in test_production_libraries.py and component renders"
            cap["existing_test_evidence"] = "leafray_stack/tests/test_production_libraries.py + component renders PASSED"
            cap["integration_requirements"] = f"Wire {sym} into leafray_worker"
        elif cid in MOTION_READY:
            sym, desc = MOTION_READY[cid]
            cap["current_status"] = "Ready for Codex integration (Tested)"
            cap["implementation_file"] = sym
            cap["required_input"] = "HyperFrames/CDP parameters JSON + target aspect/duration"
            cap["output"] = f"Alpha yuva420p VP9 WebM + composite frame verification ({desc})"
            cap["acceptance_criteria"] = "hyperframes lint 0 errors + render_motion_component.mjs alpha composite PASSED"
            cap["existing_test_evidence"] = "contracts/hyperframes_components.json + component_validation_report.json PASSED"
            cap["integration_requirements"] = "Invoke render_motion_component.mjs or HyperFrames CLI via AppContainer/sandboxed Chrome"
        else:
            # Preserve strict audited status & eliminate boilerplate strings
            cap["current_status"] = verified_st
            cap["implementation_file"] = arow.get("Implementation_File_Or_Asset", "None")
            cap["required_input"] = f"{cap['category']} inputs ({cap['primary_technology']})"
            cap["output"] = f"{cap['name']} deliverable or parameter plan"
            cap["acceptance_criteria"] = f"Verify {cap['professional_use_case']} within 16 GiB RAM & A/V sync bounds"
            cap["existing_test_evidence"] = arow.get("Existing_Test_Evidence", "None")
            cap["integration_requirements"] = arow.get("Remaining_Implementation_Requirements", "Implement adapter & test")

    caps_doc["schema_version"] = "2.0"
    caps_doc["status_summary"] = dict(Counter(c["current_status"] for c in caps_doc["capabilities"]))
    caps_doc["anti_inflation_statement"] = (
        "All statuses strictly follow verified 2026-12-09 audit & pytest/render evidence: "
        "'Ready for Codex integration (Tested)' is distinct from 'Integrated into LeafRay', and real-footage validation remains 0 until approved real clips run end-to-end."
    )
    caps_path.write_text(json.dumps(caps_doc, indent=2) + "\n", encoding="utf-8")
    print("UPDATED_CAPABILITY_STATUSES:", json.dumps(caps_doc["status_summary"], indent=2))
    print("UPDATED_TECH_TOTAL:", tech_doc["total_technologies"])


if __name__ == "__main__":
    main()
