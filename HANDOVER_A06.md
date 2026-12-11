# Assignment 06 handover

Base is 2af5169 on ag/assignment-05. Continue on codex/assignment-06 in this worktree. Run git log -1 --oneline for the exact current checkpoint.

## Provider budget increment

**VERIFIED** Both Windows Generic Credential targets are supported. The desktop worker uses one explicitly selected billing-disabled project for a run. A 401, 403 or 429 suspends that Gemini route for the run. Failed attempts consume the budget and a shared time window bounds new requests. Antigravity remains available within included quota. Unattested Gemini and unapproved media transfers are disabled in the desktop worker.

Changed leafray_stack/autonomous/ai_provider.py, leafray_worker/autonomous_bridge.py, leafray_stack/tests/test_autonomous_pipeline.py and tests/test_assignment06.py. Four focused tests passed, including the existing scoped Antigravity settings test. Live entitlement for each Gemini target and actual multimodal analysis are **UNVERIFIED**.

    $env:PYTHONPATH = 'tests'
    & 'D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe' -B -m unittest -v test_assignment06.ProviderBudgetTests test_recovery_a04.RecoveryComponentsAndSecurityTests.test_ai_policy_strict_gemini_38_flash_and_scoped_agy_settings

Next implement and test actual per-frame camera motion, then create the V06 desktop benchmark from the five locked originals. Preserve V04 and V05 through operator review.

## Camera motion increment

**VERIFIED** Shot preparation now applies real per-frame focal zoom with linear, eased, cubic and spring timing. A synthetic FFmpeg test verified subject scale changes for both push and pull at the correct times and preserved all 60 frames. Four Assignment 06 tests passed. Changed leafray_stack/autonomous/multi_engine_executor.py and tests/test_assignment06.py.

Next run the locked V06 desktop benchmark and the repository regression suite. Benchmark uses the standard 1080p profile, only the supplied brief, and requires matching source and prior-export digests. Artistic improvement remains **UNVERIFIED** pending operator review.

## Provider test compatibility

**VERIFIED** Updated the existing mock transport for bounded response reads. The AG-02 multimodal effort and authorization test passed in its isolated environment. Worker pip check passed. V06 is running from 891bd8c with neither Gemini billing attestation nor project media transfer enabled.

    & 'D:\LeafRayData\ag02\py_env\Scripts\python.exe' -B -m pytest leafray_stack/tests/test_autonomous_pipeline.py -q -k effort

Check D:\LeafRayData\temp\cx06-v06-desktop-acceptance.log and wait for its terminal state. Run the full worker regression after the benchmark to avoid competing heavy codec processes.

## Handoff continuation — Dual Gemini verification & bounded inference increment

**VERIFIED** Codex's initial V06 benchmark finished in `519.41s` (`LEAFRAY_V06.mp4` SHA-256 `31865610bfc6f5f908658891744aa663258131995feca4af57ea652c37d5778e`), with Vision & Evaluator offline (`ai_unavailable`) because operator confirmation was not yet set. Operator explicitly confirmed both `LeafRay/GeminiFree` and `LeafRay/GeminiFree2` are billing-disabled free-tier projects and authorized external media processing for Assignment 06.

Added `verify_gemini_credential_target`, `verify_dual_gemini_configurations`, `billing_disabled_confirmed`, `escalation_effort`, and `verify-gemini-routes` CLI command in `leafray_stack/autonomous/ai_provider.py`, `leafray_worker/autonomous_bridge.py`, and `leafray_worker/cli.py`. Live verification on `gemini-3.8-flash` confirmed both keys present and `models/gemini-3.8-flash` metadata OK (with live generation returning `HTTP 429` on `LeafRay/GeminiFree` and `HTTP 503` on `LeafRay/GeminiFree2`), while Antigravity (`agy.exe v1.5.28`, `gemini-4-hydrogen-low`) passed multimodal image contact-sheet inspection in `87.3s`. Five Assignment 06/04 focused tests passed.

Next implement Increment 2 (composite filmstrip multimodal restoration, causal evaluation & structural corrective re-edit) and Increment 3 (AI creative programming, camera tracking, mature VFX, color grade & sound upgrades).

## Multimodal restoration, VFX/tracking, split-screen, and AI programming increment

**VERIFIED** Restored compact labeled multi-clip overview sheets (`master_clips_contact_sheet.jpg` + `audio_waveform_sheet.png`) and `story_order_hint` in `leafray_stack/autonomous/footage_intelligence.py`, exact rendered cut-time evaluation (`cut_times_s_override`) + causal `reorder_story_arc` & `upgrade_color_and_optical` refinements in `leafray_stack/autonomous/evaluator.py`, LK-tracked camera zoom/pan + `anchor_xy`, mature `vfx_ffmpeg` optical passes (`halation`, `light_leak`, `chromatic_aberration`, `lens_distortion`, `handheld_drift`), exposure/Kelvin/curves balancing, AI-authored WGSL & up-to-2 custom plates in `leafray_stack/autonomous/multi_engine_executor.py`, causal/custom authoring guidance in `leafray_stack/autonomous/research_director.py` & `creative_programmer.py`, and V2 `split_left`/`split_right` SubComposition + J/L bridge/refinement deadline upgrades in `leafray_worker/autonomous_bridge.py`.

Verified 10/10 tests (`test_assignment06` + `test_assignment05`) cleanly on `stage00c\.venv` (`78.3s`). Next regenerate `LEAFRAY_V06.mp4` via `LeafRay Studio` with explicit operator authorization (`LeafRay/GeminiFree2` + `LEAFRAY_MEDIA_TRANSFER_AUTHORIZED=1`) while preserving V04 and V05.

## Latency budget & Director/Evaluator restoration increment

Fixed the hidden `120s` Gemini timeout override in `ai_provider.py` and tuned the Antigravity/Gemini latency budget.

**VERIFIED** Run2 (`526d1b3`) succeeded with multimodal Vision (`antigravity/gemini-4-hydrogen-low`), AI Director, and live AI-authored `CreativeProgrammer` SVG+GSAP plate (`motion_plate_00_opening_beat`, `"THIRD-WAVE RITUAL / Dialed by Hand"` with animated calibrated pressure-gauge arc + `anchor_xy` tether reticle), then failed (`INTERNAL`) inside the segment loop because `vfx_light_leak_warm_flare` evaluated per-pixel `geq` at full 1080p (>120s timeout) and the worktree lacked the gitignored `leafray_stack/creative_assets/audio/*.wav` SFX stems.

Fixed `vfx_light_leak_warm_flare` (240x135 + `scale2ref`) and `vfx_halation_film_glow` (downscaled glow + `scale2ref`) in `leafray_stack/engines/python/vfx_ffmpeg.py`, added `reuse_plates` for fast Candidate B re-edits in `multi_engine_executor.py` + `autonomous_bridge.py`, synced `creative_assets/audio/*.wav` into the worktree, and verified `6/6` `test_assignment06` + `7/7` `test_production_libraries.py`.

**VERIFIED** Fixed `box_width=0.05` (`split_divider`) and `out_w`/`out_h` ordering (`UnboundLocalError`) in `leafray_worker/autonomous_bridge.py:_materialize_plan_timeline`, plus `CreativeAuthorSpec` Pydantic bounds (`duration_s=0.5` for `custom_glsl` and `width=128, height=128` for `wgsl_compute`) and crisp `2.6s` motion-plate cap in `leafray_stack/autonomous/multi_engine_executor.py`.

**VERIFIED** Desktop run at `44dca81` completed end-to-end in `559.81s` (`LEAFRAY_V06.mp4` `20,316,189 B`, `h264_qsv` 1080p/30fps, `-13.92 LUFS`), restoring live multimodal Vision (`antigravity/gemini-4-hydrogen-low`: `specialty coffee / barista espresso preparation`) and Candidate B structural re-edit (`66 -> 74`, `8` cuts, `7` SFX stems, `4` J/L bridges); Director and Evaluator fell back only because Antigravity's 5-hour quota hit `0%` mid-run (`2026-12-10T16:30Z`).

**VERIFIED** Run6 at `79c5349` succeeded through Vision (`antigravity`), Director (`antigravity/gemini-4-hydrogen-medium`), 3 motion plates, `glsl_bridge_7`, `split_panel_4` SubComposition (`tl-c070c8eb749466e9`), Preview A, and Evaluator, failing only at 92% Final 1080p encode (`peak_job_memory_bytes=1,614,753,792` vs `1,610,612,736` / `1536 MiB` Job Object limit across 21 inputs). Fixed by scaling decoder threads for >10 inputs (`-threads 1`, `-filter_complex_threads 2` in `leafray_worker/composition_render.py`) and raising `MEMORY_BUDGET` / `RENDER_JOB_MEMORY_BYTES` (`leafray_worker/decoder.py`) to `2560 MiB` (`direct h264_qsv` 1080p reproduce on `tl-c070c8eb749466e9` passed in `113.5s` at `1993.9 MiB`, `21,629,229 B`). Also tightened `custom_glsl` AI authoring guard (`_remaining_seconds() > 400`) with `hasattr` mock-hub safety in `creative_programmer.py` and `multi_engine_executor.py`. Verified `6/6` `tests/test_assignment06.py` (`56.5s`), `15/15` `pytest leafray_stack/tests/test_autonomous_pipeline.py leafray_stack/tests/test_production_libraries.py` (`71.0s`), and earlier `12/12` `test_assignment06 + test_recovery_a04`.

**VERIFIED** Studio acceptance run7 at `6e79b5f` completed cleanly in `512.72s` (`h264_qsv`, `20,368,688 B`), but receipt audit caught `vision_provider=ai_unavailable` (`disabled: sha_mismatch`) because Antigravity CLI auto-updated from `1.5.28` to `1.5.29` (`1e6bc614f11310a6c6e9c6d643d3309f071d7d9f099e7e24c9007f0fea59e88c`, Authenticode `Valid`, Google LLC). Pinned `1.5.29` SHA-256 in `AGY_PINNED_SHA256S` (`leafray_stack/autonomous/ai_provider.py`).

**VERIFIED** Run8 at `5ad8a18` completed in `792.75s` (`21,857,213 B`, `1978.6 MiB` peak, `director_provider=antigravity (gemini-4-hydrogen-medium)`, `6/6` techniques, 3 motion plates, split-screen, `h264_qsv`), yet visual & receipt inspection revealed three subtle defects: (1) `agy 1.5.29` auto-denied `ReadFile` on staged frames under `"toolPermission": "strict"`, (2) FFmpeg `blend=all_mode=screen` on non-planar `rgb24`/`yuva444p` shifted halation & light leaks magenta (`dR=+27.7, dG=-16.4, dB=+32.2`), and (3) `wgsl_optical_look` + 10-request cap starved `Evaluator`. Fixed all three: resolved temp dirs + scoped `request-review` (`allowNonWorkspaceAccess=False`, `deny` unchanged) + multi-line JSON parsing in `ai_provider.py`, switched VFX screen blends to planar `format=gbrp`/`gbrap` in `vfx_ffmpeg.py` & `composition_render.py` (verified warm/neutral `dR=+0.3, dG=-0.5, dB=-0.9`), raised `max_requests_per_run=14` in `autonomous_bridge.py`, and guarded `wgsl_optical_look` to `_remaining_seconds() > 400` in `multi_engine_executor.py`. Verified live multimodal Vision on the 5 locked RAW files (`antigravity/gemini-4-hydrogen-low`: `Specialty coffee / cafe barista workflow`, causal `story_order_hint`), `10/10` unittest (`30.6s`), and `15/15` pytest (`42.5s`).

**VERIFIED** Final Studio acceptance at `97969f4` produced `D:\LeafRayData\production_evolution\benchmark_001\LEAFRAY_V06.mp4` (`21,484,709 B`, SHA-256 `6a0a7aca881a64d195e0ef308bac2c11c8e24e48d2304f8717ecc735ae3967af`, `845.66s` wall, `29.29s` `1920x1080` `30fps` `h264_qsv` / `aac` 48kHz, `-13.95 LUFS`, `-2.63 dBTP`, `peak_job_memory_bytes=2,263,769,088` = `2158.9 MiB`, `V04` and `V05` untouched). Receipt & visual inspection confirmed live `antigravity (gemini-4-hydrogen-low)` Vision (`Specialty coffee / cafe barista workflow`), live `antigravity (gemini-4-hydrogen-medium)` Director (`restaurant_appetizing_v1.cube`, causal coffee narrative from sunlit prep -> tamp -> double-shot extraction -> latte art reveal), live AI-authored `CreativeProgrammer` plate (`motion_plate_00_opening_beat`, `ai_authored=true` with tracked LK reticle), plus `svg_kinetic` & `threejs_webgl+gsap` plates (`12` engines, `6/6` techniques), and clean warm neutral color (magenta tint eliminated). Note: `Evaluator` hit `wall_budget_seconds=585` (`gemini-3.8-flash TimeoutError`) after `CreativeProgrammer` AI authoring, logging honest `classical_technical_only` (`78`) with `missing=["multimodal_creative_review"]`.
