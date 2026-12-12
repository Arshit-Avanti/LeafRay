# V09 creative production

Base b5ab606. Run Start-LeafRay.cmd from this checkout. Existing V08 dependencies only.

**VERIFIED** Synthetic orange circle on blue recognized correctly through the authenticated OpenRouter free tier. Meta Muse Ember 1.1 served by Google took 4.58 s, Nvidia Nemotron 3.5 Super VL served by Nvidia took 8.00 s. Both passed price and returned cost checks. Gemma 4 31B returned 429 and is excluded. Studio routes approved stills and text via OpenRouter only. Distinct serving providers share one gateway. Per-job budget is seven attempts including retries, with two reserved for review. A bounded worker-memory cache reuses schema-validated vision results for identical source hashes, media, instructions and model.

**BLOCKED** Catalog auth worked for both Gemini 3.8 Flash projects, Groq, NVIDIA and SambaNova. Current billing-disabled status was unavailable. No direct inference or audio transfers. No account rotation. Do not infer entitlement from model listings.

## Execution manifest

Pinned versions come from the installed AG-02 stack. No installs, downloaded models or new services. The paths below are relative to leafray_stack.

| Dependency | License | Implementation and observed evidence |
| --- | --- | --- |
| [GSAP 3.15.1](https://github.com/greensock/GSAP) | GSAP Standard, proprietary terms | New SplitText word animation in autonomous/creative_programmer.py and engines/web/render_motion_component.mjs. In the first Studio run, frame 0 of 50 was transparent, frame 24 had 60,160 nontransparent pixels and frame 48 was fading out. The encoded final showed the title at lower left. |
| [PySceneDetect 0.7.4](https://github.com/Breakthrough/PySceneDetect) and [OpenCV 5.1.0.95](https://github.com/opencv/opencv-python) | BSD-3-Clause and Apache-2.0 core | autonomous/footage_intelligence.py uses detected cuts to add samples on both sides and restrict shot windows. Synthetic 14-second clip test detected the red-to-blue cut at 6 s. Studio produced source measurements and chronological sheets. |
| [librosa 1.0.1](https://github.com/librosa/librosa) and [pyloudnorm 0.2.0](https://github.com/csteinmetz1/pyloudnorm) | ISC and MIT | Same analyzer measures onsets and loudness alongside visual analysis. Two-second RMS windows captured an isolated tone after 13 s. Studio returned measured audio coverage for both sources. |
| [OpenColorIO 2.6.0](https://github.com/AcademySoftwareFoundation/OpenColorIO) | BSD-3-Clause | Existing autonomous/multi_engine_executor.py Hald transform and WGPU pass reported by Studio alongside FFmpeg 9.1, see receipt. |

Other projects from the V08 survey are not claimed as new integrations. The full HyperFrames CLI, standalone editors and other shader libraries were not qualified here.

## Checks and scope

- 36313f6 routing, 656df40 adaptive analysis and type animation, 64c9415 critique, 366d835 recut and route tuning.
- First synthetic Qt Create receipt D:\LeafRayData\temp\v09-studio-5jits_0m\receipt.json. 101.6 s, 1080p. A truncated Nemotron review fell back to validated Muse critique. Manual frame inspection confirmed replay, contradicted the reported title placement and black borders. Original run had no recut. The test looked for the wrong runtime key after receipt creation. The actual production_runtime recorded zero denied operations. This prompted overlap correction, larger type and preferring Muse for long reviews.
- The analysis is sampled. Up to ten representative cuts augment the regular grid. Semantic input covers up to twelve strips across two sheets with a 3 MiB cap. Audio measurements cover up to 120 seconds per source. No native video inference, verified speech recognition or live creative web research. The critic sees rendered previews and measured audio. Treat observations as fallible. Technical export and operator creative judgment remain separate.

## Studio result and continuation

**VERIFIED** D:\LeafRayData\temp\v09-studio-0dsi5b9u\receipt.json. Second synthetic Studio Create passed in 188.1 s with 1920 x 1080 QSV H.264/AAC, 5.967 s, strict decode, sync and frame-grid validation. Final encoder job peaked at 538,382,336 bytes. Five OpenRouter scopes, zero denied operations, no Codex or Antigravity runtime calls. The two clips each yielded eight measured frames and 3200 ms of audio analysis. Nvidia vision passed. Muse direction hit HTTP 429, Nemotron fallback truncated, and the local planner produced the edit. A Nemotron review flagged pacing. The worker rendered a tighter B. The second AI response truncated, so B's local 74 could not displace A's AI 27. The worker preserved A and marked creative acceptance pending. Visual inspection confirmed lower-left animated type and full-frame closing bars. No claim of representative quality or ten-minute benchmark acceptance.

**VERIFIED** Follow-up bounded the Nemotron reasoning allowance to 1024 on long tasks and labeled paired cut samples. A separate check on the same final SHA-256 returned time-coded observations in 11.297 s (bounded-review.json next to the receipt). Both reviews are now retained in comparison evidence. The additional telemetry, timestamp and budget changes have focused coverage only. The complete Studio workflow has not been rerun since those changes. [Reasoning controls](https://openrouter.ai/docs/guides/best-practices/reasoning-tokens)

**VERIFIED** Four Assignment 05, six Assignment 06, nine V08 and four V09 tests passed in focused runs. The opt-in Studio test passed separately. All five original raw hashes matched PROVENANCE_AND_HASHES.json. No benchmark edit or previous production was overwritten.

Run from the V09 checkout using the existing V08 environment. Only set the probe flag for authorized synthetic data and available free quota.

~~~powershell
$python = 'D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe'
& $python -B -m unittest discover -s tests -p 'test_v0[89]*.py' -v
$env:LEAFRAY_V09_SYNTHETIC = '1'
$env:LEAFRAY_V09_FREE_PROBE = '1'
& $python -B -m unittest discover -s tests -p test_v09_studio.py -v
Remove-Item Env:LEAFRAY_V09_SYNTHETIC, Env:LEAFRAY_V09_FREE_PROBE
~~~

**UNVERIFIED** Next inspect provider_attempts, review_evidence and the actual selected video on the next approved run. Require validated direction and two comparable reviews in one run before claiming end-to-end creative acceptance. Prioritize qualified speech transcription with separate operator consent, per-source batching beyond twelve strips, and additional executable editing integrations. No direct provider may be enabled from catalog success alone. The operator alone should run the five locked inputs via Studio with exactly "Use this raw footage and edit the video." Keep all older versions pending acceptance.
