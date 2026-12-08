# AG-02 Codex Handoff — Production Stack, Creative Library & Registries

- **Antigravity Worktree**: `D:\LeafRayData\worktrees\leafray-ag02` (branch `ag/ag02-production-stack`, forked cleanly off `736525d`).
- **Isolation Guarantee**: Left `C:\Users\Arshit Anand\.codex\worktrees\leafray-cx01\LeafRay` (`codex/cx01-production`), `main`, and `D:\LeafRayData\temp\stage00c\.venv` completely untouched. All new Python/Node environments, caches, and test renders reside under `D:\LeafRayData\ag02\` (`₹0` spend, **no Blender**, **no local AI model weights**).

## 01 — Isolated Runtimes & Locks

1. **Python Multimedia Env (`D:\LeafRayData\ag02\py_env`)**:
   - Python `3.12.10` (`pip check` -> `No broken requirements found.`).
   - Verified binary wheels: `numpy 2.5.5`, `scipy 1.18.1`, `opencv-python 5.1.0.95`, `scenedetect 0.7.4`, `scikit-image 0.26.0`, `pillow 13.0.0`, `imageio 2.38.2`, `av 19.0.2`, `colour-science 0.4.7`, `librosa 1.0.1`, `soundfile 0.14.0`, `pysubs2 1.9.1`, `fonttools 4.69.1`, `opentimelineio 0.18.1`, `pymediainfo 7.0.1`, `pydantic 2.14.4`, `psutil 7.2.2`, `pytest 9.2.0`, `hypothesis 6.170.33`.
   - Full freeze + SHA-256 lock recorded in [dependency_lock_manifest.json](manifests/dependency_lock_manifest.json).
2. **JavaScript Motion & 3D Stack (`D:\LeafRayData\ag02\node_stack`)**:
   - Node.js `v24.22.3` + npm `11.19.1` (cache on `D:\LeafRayData\ag02\npm_cache`).
   - Verified packages: `hyperframes@0.10.23` (`Apache-2.0`), `gsap@3.15.1` (`Standard 'no charge' license`), `three@0.187.0` (`MIT`), `pixi.js@8.23.0` (`MIT`), `animejs@5.0.0` (`MIT`), `lottie-web@5.13.0` (`MIT`), `@motion-canvas/core@3.17.2` (`MIT`), `@theatre/core@0.7.2` (`Apache-2.0`), `d3@7.9.2` (`ISC`), `konva@10.13.0` (`MIT`), `@svgdotjs/svg.js@3.2.8` (`MIT`), `@resvg/resvg-js@2.6.2` (`MPL-2.0`), `gl-transitions@3.7.0` (`MIT`), `regl@2.1.1` (`MIT`), `glslify@7.1.1` (`MIT`), `playwright-core` (`Apache-2.0`).
   - **Browser Reuse**: Pass `PUPPETEER_EXECUTABLE_PATH='C:\Program Files\Google\Chrome\Application\chrome.exe'` to reuse host Chrome cleanly with zero extra browser download.
3. **FFmpeg 9.1 Full Build Capabilities Already Compiled**:
   - `h264_qsv`, `hevc_qsv`, `av1_qsv`, `libx264`, `libx265`, `libsvtav1`, `libaom`, `libvpx`, `libopus`, `libvpl`, `d3d11va`, `vulkan`, `libplacebo`, `libzimg`, `libvidstab`, `libopencolorio`, `lcms2`, `libass`, `libharfbuzz`, `libfribidi`, `libfreetype`, `frei0r`, `librubberband`, `libsoxr`, `cairo`, `ladspa` (untrusted external plugins blocked).

## 02 — Machine-Readable Registries for Codex Ingestion

All under `leafray_stack/manifests/`:
- [production_technologies.json](manifests/production_technologies.json): `130` technologies (`120` across Categories A–L + `10` supporting/excluded items including Blender policy exclusion).
- [production_capabilities.json](manifests/production_capabilities.json): **1,100** unique capability IDs across all **15** categories (`80/100/120/150/65/85/50/50/60/60/80/50/60/40/50`), zero parameter padding, honest implementation status tags (`Integrated into LeafRay`: 114, `Tested`: 88, `Creative resource ready`: 560, `Already available`: 5, `Identified`: 4, `Planned`: 306, `Blocked`: 22, `License-restricted`: 1).
- [technology_licenses.json](manifests/technology_licenses.json): Explicit compliance flags:
  - **LYGIA (`1.4.1`)**: Prosperity/Patron non-commercial license -> **excluded**; replaced by original MIT GLSL shaders.
  - **Remotion (`4.0.549`)**: Free `<= 3` team size only (`Company` paid license `>= 4`); install deferred/conditional -> **Apache-2.0 HyperFrames is default**.
  - **Essentia / JUCE / FFTW**: AGPL/GPL/paid gates -> avoided; use `librosa` (ISC) + `scipy` (BSD) + FFmpeg.
  - **FFmpeg (`9.1-full_build`)**: Local execution clean; GPLv3/codec distribution review required before shipping installer.
- [adaptive_templates_registry.json](manifests/adaptive_templates_registry.json): Deep policy specs matching all 11 IDs in `leafray_worker/templates.py`.
- [niche_creative_knowledge.json](manifests/niche_creative_knowledge.json): 20 niche playbooks + dynamic unfamiliar-niche derivation protocol.
- [creative_effects_registry.json](manifests/creative_effects_registry.json) & [creative_assets_manifest.json](manifests/creative_assets_manifest.json): Typed parameter schemas + SHA-256 digests.
- [creative_compositions_registry.json](manifests/creative_compositions_registry.json) & [production_benchmarks.json](manifests/production_benchmarks.json): Tested HTML/3D/D3/caption compositions + measured render benchmarks.
- [creative_direction_playbooks.json](manifests/creative_direction_playbooks.json) & [creative_quality_evaluation.json](manifests/creative_quality_evaluation.json): BUCK / Ordinary Folk / ManvsMachine / Tendril / Territory Studio direction principles, storyboards, 13-axis quality rubric, and Round 1 → Round 2 visual critiques across the 5 cinema benchmark films (`benchmark_a_luxury` through `benchmark_e_documentary`). Use `-w 2` for HyperFrames parallel workers on 16 GiB RAM laptops (`2.4–3.2 GiB` peak RSS).

## 03 — Reusable Creative Library & Integration Contracts

1. **HyperFrames Integration Pattern (`leafray_stack/compositions/`)**:
   - All 4 compositions bundle `vendor/gsap.min.js`, `vendor/d3.min.js`, `vendor/three.module.js` locally (`zero external network dependency`).
   - Run safely without downloading local speech/music/background models (`NEVER invoke hyperframes models/tts/transcribe/remove-background`).
   - Example headless render:
     ```powershell
     $env:PUPPETEER_EXECUTABLE_PATH = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
     & 'D:\LeafRayData\ag02\node_stack\node_modules\.bin\hyperframes.cmd' render leafray_stack/compositions/hf_product_reveal -q looks -o out.mp4
     ```
   - For transparent overlays atop FFmpeg timelines (`hf_hindi_hinglish_captions`, `hf_documentary_lowerthird`), render `--format webm` and composite in FFmpeg using `-c:v libvpx-vp9 -i overlay.webm` + `overlay=0:0:format=auto`.
   - **Security Note for Codex**: Enforce headless Chromium network isolation (`--host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, localhost"`, `--disable-extensions`, `--refuse-outside-files` or checked staged directory) before executing LLM-generated HTML/JS.
2. **Adobe `.cube` 3D LUTs (`leafray_stack/creative_assets/luts/`, 13 CC0 files)**:
   - Rec.709 `17×17×17` `.cube` LUTs with skin-tone protection and soft highlight shoulder. Apply via `lut3d=file='{lut_path}':interp=tetrahedral` inside `LeafRay.LocalDecoder` after SHA-256 verification.
3. **MIT GLSL Shaders (`leafray_stack/creative_assets/shaders/`, 6 original shaders)**:
   - `whip_pan_blur.glsl`, `directional_luma_wipe.glsl`, `chromatic_pulse_transition.glsl`, `liquid_wave_dissolve.glsl`, `split_panel_parallax.glsl`, `film_halation_glow.glsl`.
4. **Hindi Devanagari & Hinglish Typography (`leafray_stack/creative_assets/typography/caption_engine.py`)**:
   - `verify_font_coverage()` + `sanitize_word_cues()` + `build_ass_karaoke()` generating `.ass`/`.srt`/`.vtt` verified 100% against `C:\Windows\Fonts\Nirmala.ttc` + HyperFrames alpha captions (`line-height: 1.42`).
5. **Procedural CC0 Audio SFX & Beds (`leafray_stack/scripts/build_creative_assets.py`)**:
   - Deterministic `48 kHz` stereo PCM WAV generator (`whoosh_clean_045s.wav`, `sub_impact_090s.wav`, `kinetic_riser_180s.wav`, `callout_chime_065s.wav`, `tactile_pop_014s.wav`, `warm_ambient_600s.wav`). Regenerate locally under `leafray_stack/creative_assets/audio/` (binary `.wav` ignored by repo `.gitignore`). Always append `-ar 48000` after `loudnorm` so outputs stay strictly `48000 Hz`.
