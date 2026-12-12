# LeafRay AG-02 Continuation Report — Dependency Completion, Multi-Language Production Libraries & Codex Handoff

- **Assignment**: AG-02 Continuation — Dependency Completion, Professional Effects, Creative Components and Codex Handoff
- **Worktree / Branch**: `D:\LeafRayData\worktrees\leafray-ag02` (`ag/ag02-production-stack`)
- **Compliance Verified**: Strictly **₹0** expenditure, **0 Blender**, **0 local AI model downloads**, **0 real-footage overclaims**, and **Codex's active worktree (`codex/cx01-production`) & `stage00c\.venv` left 100% untouched**.
- **Test Discipline Label**: All component videos and composite validation frames generated during this work are strictly labeled **`COMPONENT TEST`** (constructed from approved procedural/benchmark sources; real user camera footage = **0**).

---

## 01 — Baseline Audit vs Post-Continuation Delta (Strict Separation)

### 1.1 Production Technology Stack (`120` Baseline + `11` Supporting = `131` Total)

| Metric (Baseline 120 Only Unless Noted) | 2026-12-09 Read-Only Audit (Before) | AG-02 Continuation (After) | Verification Source |
|---|---:|---:|---|
| **Baseline A–L Technologies Tracked** | 120 | **120** | `production_technologies.json` |
| **Supporting / Policy Entries Tracked** | 15 | **11** *(consolidated TypeScript + active runtime rows)* | `production_technologies.json` (`total_technologies = 131`) |
| **Integrated inside `leafray_worker` (Codex-owned)** | 7 *(4 baseline JSON + 4 support integrated)* | **4 baseline + 4 support** *(unchanged; worker untouched)* | `leafray_worker/` |
| **Installed in `D:\LeafRayData\ag02\py_env` (`pip check` clean)** | 15 baseline | **20 baseline** *(+PyOpenColorIO 2.6.0, OpenEXR 3.5.5, rawpy/LibRaw 0.28.0, pyloudnorm 0.2.0, wgpu 0.33.0)* | `pip list` + `codex_smoke_runner.py` |
| **Installed in `D:\LeafRayData\ag02\node_stack` (`0` audit vulns)** | 16 baseline | **18 baseline + 1 support** *(+@thorvg/lottie-player, p5 1.11.3, TypeScript 7.0.2)* | `package-lock.json` + `NODE_OK:17` |
| **Functionally / GPU / Integration-Ready Tested Modules** | 16 baseline | **17 newly upgraded/tested** (`9` integration-ready adapters + `8` newly installed/tested runtimes) alongside **14** pre-tested + **10** installed + **31** FFmpeg/OS bundled | `test_production_libraries.py` + `component_validation_report.json` |
| **Incomplete FFmpeg Hooks Audited** | 6 uninvestigated hooks | **6 resolved by policy/classification** (`frei0r` deferred, `LADSPA` blocked by AppContainer DLL rule, `VMAF` blocked on model weights, `AviSynth+`/`VapourSynth`/`SpeexDSP` deferred) | `LEAFRAY_TECHNOLOGY_AUDIT.csv` + `ffmpeg -filters` |
| **License-Restricted / Excluded Entries** | 4 (+Remotion warning) | **5 triaged** (`LYGIA`, `Essentia`, `JUCE`, `FFTW`, `Remotion`) with ₹0 replacements implemented | `technology_licenses.json` |
| **Remaining Deferred / Identified / Blocked (Uninstalled)** | 35 Missing | **27 Deferred/Identified/Missing remaining** (plus 2 Blocked, 6 incomplete hooks, 5 restricted) | `production_technologies.json` |

### 1.2 1,100 Production Capabilities Matrix (Zero-Inflation Accounting)

| Capability Status | 2026-12-09 Audit (Before) | AG-02 Continuation (After) | Honest Meaning |
|---|---:|---:|---|
| **Production-validated using real footage** | **0** | **0** | Zero real user camera footage exists on host (`D:\LeafRayData` checked) |
| **Validated in autonomous production (`CX-01` synthetic)** | 48 | **48** | Existing Codex `test_cx01.py` pipeline (Codex worktree untouched) |
| **Integrated into LeafRay (`leafray_worker` manual/core)** | 36 | **36** | Existing worker APIs (Antigravity did not modify `leafray_worker/`) |
| **Ready for Codex integration (Tested)** | 0 *(did not exist yet)* | **61** | Newly implemented, typed, `pytest`-passed & rendered modules in `leafray_stack/engines/` |
| **Tested independently (AG-02 benchmarks/prototypes only)** | 88 | **56** | Prior standalone round-2 benchmark / asset demonstrations |
| **Partially implemented** | 14 | **8** | 6 promoted via full standalone recipe/CV/audio/caption implementations |
| **Underlying technology available (not yet wrapped)** | 638 | **616** | Library or FFmpeg flag present; parameter wrapper queued for Codex/AG |
| **Defined only** | 253 | **252** | Architectural intent / planned director behavior |
| **Blocked (Model AI / VMAF / External Provider / Policy)** | 23 | **23** | Unapproved local AI weights (`Whisper`, `SAM 2`, `Demucs`, `VMAF`, etc.) remain blocked |
| **TOTAL UNIQUE CAPABILITIES** | **1,100** | **1,100** | Zero duplicates, zero param-padding, zero boilerplate placeholders |

---

## 02 — Missing & Incomplete Technology Remediation Summary

### 2.1 Installed & Verified Missing Technologies (`₹0`, Isolated Under `D:\LeafRayData\ag02\`)
1. **`opencolorio==2.6.0` (`PyOpenColorIO`)**: Apache-2.0 / BSD-3-Clause; verified linear ↔ Rec.709 color transform in Python (`apply_ocio_srgb_transform`).
2. **`OpenEXR==3.5.5`**: BSD-3-Clause; verified float16/float32 HDR EXR scanline write & readback roundtrip (`write_and_read_exr`).
3. **`rawpy==0.28.0` (`LibRaw 0.22.2`)**: LGPL-2.1 / MIT wrapper; verified import and camera RAW 16-bit metadata ingest contract (`ingest_camera_raw_info`).
4. **`pyloudnorm==0.2.0`**: MIT; verified ITU-R BS.1770-4 / EBU R128 integrated LUFS measurement and `-14.0 LUFS` in-memory normalization (`measure_ebu_r128_lufs`, `normalize_lufs_in_memory`).
5. **`wgpu==0.33.0` (`rendercanvas==3.1.0`)**: BSD-2-Clause; verified Vulkan compute execution on host `Intel(R) Graphics` running `WGSL_FILMIC_POST` shader (`wgpu_wgsl_filmic_split_check.png`).
6. **`@thorvg/lottie-player`**: MIT WASM runtime installed in `node_stack` and resolved cleanly.
7. **`p5`**: LGPL-2.1 (`1.11.3`) installed in `node_stack` for generative canvas compositions.
8. **`typescript@7.0.2`**: Apache-2.0 compiler (`tsc --noEmit` verified 0 errors on `engines/web/src/contracts.ts`).

### 2.2 Intentionally Withheld / Deferred Technologies (Technical or Policy Rationale)
- **`moviepy`**: `pip install --dry-run` attempted to downgrade `pillow 13.0.0 -> 11.3.0`; withheld to preserve host env integrity (`PyAV` + `FFmpeg` + `editing_recipes.py` covers deterministic cutting cleanly).
- **`motion` (`framer-motion`)**: React `18/19` peer dependency conflict; LeafRay desktop shell uses PySide6 + TypeScript component contracts.
- **`Remotion`**: Source-available license restricts free commercial use to teams `<= 3` (`Apache-2.0` `HyperFrames 0.10.23` + CDP runner fulfills deterministic DOM/WebGL video rendering at `₹0`).
- **Remaining Native C++/CLI Packages** (`MLT`, `GStreamer`, `libopenshot`, `OpenFX`, `ImageMagick`, `libvips`, `Mahotas`, `OpenImageIO`, `SoundTouch`, `aubio`, `SoX`, `libsamplerate`, `LV2`, `Vamp SDK`, `miniaudio`, `PortAudio`, `KissFFT`, `Pango`, `Subtitle Edit`, `Paper.js`, `Fabric.js`, `rlottie`, `GPAC`, `Bento4`, `MKVToolNix`, `QCTools`, `ExifTool`, `BWF MetaEdit`): Evaluated; either superseded by already-verified stack components (`FFmpeg 9.1` + `PySide6` + `librosa` + `scipy` + `Pillow` + `OpenCV` + `pymediainfo` + `Konva`/`SVG.js`) or deferred to future native milestone without bloating dependencies.

### 2.3 Incomplete FFmpeg Compile Hook Investigation
- **`frei0r` (`--enable-frei0r`)**: `FREI0R_PATH` unset, 0 `.dll` plugins present on host; deferred and marked non-functional (`LeafRay` MIT GLSL/WGSL + built-in FFmpeg filters prioritized for AppContainer safety).
- **`LADSPA` (`--enable-ladspa`)**: 0 `.dll` plugins present; third-party native DLL loading conflicts with AppContainer isolation (`highpass`, `afftdn`, `equalizer`, `acompressor`, `loudnorm`, `alimiter` built into FFmpeg cleanly handle dialogue/music DSP).
- **`VMAF` (`--enable-libvmaf`)**: Model weight files explicitly excluded under **no-local-AI-models** policy; deterministic `SSIM` + `PSNR` + `scikit-image` luminance flash checks implemented cleanly instead.
- **`AviSynth+` / `VapourSynth` / `SpeexDSP`**: Host DLLs/scripts absent; Python frame/audio pipelines (`PyAV`, `OpenCV`, `FFmpeg`) supersede them without external DLL complexity.

---

## 03 — Reassessed License & Commercial Distribution Matrix

Full machine-readable record in [technology_licenses.json](manifests/technology_licenses.json):

| Technology | License | Internal Local Use | Desktop Redistribution | SaaS / Server Use | LeafRay ₹0 Approved Alternative |
|---|---|---|---|---|---|
| `PyOpenColorIO`, `OpenEXR`, `pyloudnorm`, `wgpu`, `HyperFrames`, `Three.js`, `OpenCV`, `librosa`, `SciPy`, `TypeScript` | BSD / MIT / ISC / Apache-2.0 | Permitted | Commercial-eligible (preserve copyright notices) | Permitted | **Core ₹0 Permissive Stack** |
| `FFmpeg 9.1 full_build` (Gyan.dev) + `libx264` / `libx265` / `VidStab` / `RubberBand` | GPL-3.0-or-later | Permitted | Triggers GPL-3.0 source offer + codec patent review | Backend server execution permitted | Switch to LGPL FFmpeg + `SVT-AV1` + Intel QSV for closed commercial installer |
| `GSAP 3.15.1` | GSAP Standard No-Charge | Permitted | Permitted for rendered video outputs (no competing no-code web builder SaaS) | Permitted for video automation | `Anime.js` (MIT) + Web Animations API |
| `Remotion` | Source-Available | Free if `<= 3` team / individual | Paid Company license if `>= 4` team | Paid license required | `HyperFrames 0.10.23` + `render_motion_component.mjs` (`Apache-2.0`) |
| `LYGIA` | Prosperity Public 3.0 | 30-day non-commercial only | Paid Patron License required | Prohibited at ₹0 | Original LeafRay MIT `.glsl` + `.wgsl` shaders |
| `Essentia` | AGPLv3 | Permitted | AGPLv3 copyleft | Network triggers full AGPLv3 source disclosure | `librosa` (ISC) + `scipy` (BSD) + `pyloudnorm` (MIT) |
| `JUCE` / `FFTW` | GPLv2/v3 or Commercial | GPL mode only | Paid commercial license required for proprietary app | Same | FFmpeg built-in DSP + `SciPy pocketfft` + `PySide6` LGPL |

---

## 04 — Multi-Language Library & Verification Results

### 4.1 Automated Unit & Integration Suite (`test_production_libraries.py`)
Executed **after all final code changes**:
- Command: `D:\LeafRayData\ag02\py_env\Scripts\python.exe -B -m pytest leafray_stack\tests\test_production_libraries.py -v`
- Result: **7 passed, 0 failed, 3 warnings** (colour-science optional matplotlib usage warning).
  - Covers: Editing recipes (J-cut, L-cut, cut-on-action, match-cut, beat-locked montage, B-roll duck, speed ramp, freeze frame, punch-in, deduplicate), FFmpeg `xfade`/VFX filter builders, PyOpenColorIO transform, OpenEXR HDR float16 roundtrip, 13 CC0 `.cube` SHA-256 verification, Delta-E 2000 skin preservation, `pyloudnorm` `-14.0 LUFS` normalization + `librosa` beat extraction, Hindi/Devanagari `FontTools` codepoint coverage + `.ass`/`.srt`/`.vtt` bundle, real Vulkan `wgpu` WGSL shader pass, OpenCV Farneback optical flow + Lucas-Kanade tracker + K-means dominant palette + `qc_frame_similarity_and_flash`, `PySceneDetect` shot boundary detection, `OpenTimelineIO` `.otio` roundtrip, `pymediainfo` container audit, and live FFmpeg `9.1` multi-filter compilation.

### 4.2 Component Render & Visual Inspection Loop (`render_component_validation.py`)
Rendered and visually verified (`read_file` PNG inspection on all 3 sheets) under `D:\LeafRayData\ag02\renders\components\` (`COMPONENT TEST` labeled):

| Artifact | Engine Stack | Resolution & Codec | Render Time / Peak RAM | Visual Inspection Outcome |
|---|---|---|---|---|
| `overlay_editorial_callout_16x9_alpha.webm` | Chromium CDP + GSAP 3.15 + VP9 alpha | `1920x1080` `vp9` (`alpha_mode=1`) | Deterministic seek (`4.5s`, `30fps`) | Clean Instrument Serif typography, zero clip/overflow |
| `overlay_editorial_callout_9x16_alpha.webm` | Chromium CDP + GSAP 3.15 + VP9 alpha | `1080x1920` `vp9` (`alpha_mode=1`) | Deterministic seek (`4.5s`, `30fps`) | **Iteration 1 caught overlap with top plate header (`top: 180px`) -> fixed to `top: 295px`; Iteration 2 verified crisp separation** |
| `overlay_captions_hindi_hinglish_9x16_alpha.webm` | Chromium CDP + Noto Sans Devanagari | `1080x1920` `vp9` (`alpha_mode=1`) | Deterministic seek (`3.6s`, `30fps`) | Sharp Devanagari conjuncts (`हर फ़्रेम की अपनी Natural रफ़्तार`), zero tofu boxes |
| `overlay_data_trajectory_16x9_alpha.webm` | Chromium CDP + D3 7.9.2 + GSAP | `1920x1080` `vp9` (`alpha_mode=1`) | Deterministic seek (`4.5s`, `30fps`) | Smooth trajectory reveal + `tabular-nums` metric |
| `overlay_spatial_rings_16x9_alpha.webm` | Chromium CDP + Three.js 0.187 WebGL2 | `1920x1080` `vp9` (`alpha_mode=1`) | Deterministic seek (`4.0s`, `30fps`) | `43,374+` nonzero alpha ring pixels, true alpha over bottle plate |
| `transition_webgl_directional_warp.mp4` | WebGL2 `gl-transitions` (`DirectionalWarp`) | `1280x720` `h264` (`0.6s`) | `13.75s` / `754.7 MiB` | Fixed duplicate GLSL `uniform` parsing; crisp warp transition frame 9/18 |
| `wgpu_wgsl_filmic_split_check.png` | Python `wgpu 0.33` Vulkan WGSL compute | `1280x720` RGBA split compare | Sub-second on Intel Graphics | Clear RGB aberration fringe + warm halation halo + fine grain on right half |
| `component_validation_16x9_composite.mp4` | FFmpeg `xfade` + `lut3d` + `-14 LUFS` + VP9 alphas | `1920x1080` `h264` + `48 kHz` AAC (`7.0s`) | `22.06s` / `2055.8 MiB` | Multi-engine layers composite seamlessly (`sheet_component_16x9.png`) |
| `component_validation_9x16_composite.mp4` | FFmpeg `lut3d` + `-14 LUFS` + portrait VP9 alphas | `1080x1920` `h264` + `48 kHz` AAC (`6.0s`) | `12.91s` / `1559.8 MiB` | Zero header overlap; Hindi/Hinglish captions & card crisp (`sheet_component_9x16.png`) |

### 4.3 HyperFrames CLI Lint & Chrome 158 Workaround
- `hyperframes lint` returned **`0 errors, 0 warnings`** on all 5 component folders (`editorial_callout`, `editorial_callout_portrait`, `caption_kinetic_overlay`, `data_trajectory_callout`, `spatial_turntable_plate`).
- `hyperframes render` CLI stalled inside Chrome `158` `captureScreenshot` on host Windows (`framesCompleted: 0`). Implemented [render_motion_component.mjs](engines/web/render_motion_component.mjs) using direct CDP `Emulation.setDefaultBackgroundColorOverride` + `Page.captureScreenshot`, resolving the hang completely and providing Codex a deterministic, network-isolated fallback renderer.

---

## 05 — Remaining Gaps & Codex Next Steps

1. **Worker / Env Integration (Codex)**:
   - Wire `leafray_stack/engines/python/*` and tested dependencies into `D:\LeafRayData\temp\stage00c\.venv` + `leafray_worker` (`leafay_worker/effects.py`, `compiler.py`, `footage_visual.py`).
   - Add scoped AppContainer / temp directory handling for `render_motion_component.mjs`, `gl_transition_runner.mjs`, and `wgpu_shader_pass.py`.
2. **Real-Footage Acceptance Gate**:
   - Approved real camera footage fixtures must be provided and run through Codex's unified pipeline before upgrading any `Real-footage validated` metric from `0`.
3. **External Authorized AI & Semantic Understanding (Codex)**:
   - ASR transcripts, object/face/shot-scale classification, and autonomous Creative Director selection require Codex's external authorized AI provider boundary (strictly without installing local AI weights).
