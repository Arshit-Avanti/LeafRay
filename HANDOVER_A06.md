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
