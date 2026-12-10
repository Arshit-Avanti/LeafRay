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

**VERIFIED** During the `34924b6` desktop run (`535.59s`), Vision succeeded via Antigravity (`antigravity/gemini-4-hydrogen-low`, `coffee_preparation`), but an internal `max(req_timeout, 120)` override on `av_parts` and `"high"` requests burned `90–120s` per stalled `gemini-3.8-flash` call and `120s` on `high`-effort Director before reaching Evaluator. Removed the hidden `120s` override in `ai_provider.py`, short-circuited repeated socket timeouts cleanly, tuned Director to `effort="medium"` (`agy_timeout_seconds=145`), CreativeProgrammer AI authoring to `effort="low"` (`ai_authored_budget=1`), and `wall_budget_seconds=500`. Focused provider/effort tests passed (`5/5` unittest + `pytest -k effort`). Next re-running `LeafRay Studio` V06 acceptance.
