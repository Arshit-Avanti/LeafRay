# LeafRay V13 | 13–14 December 2026

From V12 `c7cfd2027b6776d643370a4c933233d1bdeba043` on `codex/leafray-v13`. Same seven-day schedule. ₹0 added spend. No hosted calls, model downloads, private inputs or media in Git. Checkpoint `43f1920` covers effects, matte and Qwen. Professional acceptance remains **BLOCKED**.

## Matched Studio run

**VERIFIED** Existing offline `tests/measure_v12_studio.py`, same synthetic V11 master and V12 prompt. Qt Create 555.2 s versus 661.5 s, 106.3 s saved (16.1%). One observation, not a hardware-independent estimate. First preview 322.9 s versus 315.0, evaluation 15.0 s versus 16.4, correction and comparison 99.3 s versus 229.9. Click-to-result differs from the 576.33 s harness, which sampled 1,678,028,800 peak tree RSS bytes over 744 samples. Reported timings precede the later continuous-audio and local event selection edits.

Under `D:\LeafRayData\temp` see `v12\bench-qg56cvmq\{studio.log,metrics.json,samples.csv}` and `v12-studio-fr8z68qd\receipt.json`. Output `v12-studio-fr8z68qd\data\projects\synthetic-v12\outputs\job-176ce6f84f332dd2.mp4` SHA-256 `ca14bec0e060ed1b8a7c1177e1b488c5e3445e478827b2c33825f0d561cbaf3b` matched. QSV H.264 1080p30 43.000 s, AAC 43.029 s. Strict decode, 1,290 preview frames, zero flash candidates. At 0–4.100 s the darkest qualifying segment had median luma 0.1526. This triggered a local exposure trial. Materialization 31.297 s, segment 0 rebuilt and 1–10 reused. Technical 74 vs 74, original preserved. No artistic gain demonstrated. Metric 32.456 s and price 36.173 s still lag V11 synthesis markers by 68 and 203 ms.

**VERIFIED** Adapted Neon's dirty-segment concept to the existing per-job cache. Keys cover the actual input bytes, LUT and Hald, executable digest, filter/codec arguments, frame grid and audio settings. Video stems are pre-transition. Edited neighbours feed fresh transitions. Plate bytes and stem hashes are rechecked at locked import. Final mixing, composition, temporal review and atomic publication stay authoritative. The alternative still renders a full comparison preview. No cross-project or persistent cache. Retained 30 fps to inspect motion. Continuous masters use one source audio span without internal shot fades. Omit empty music stems. No unrestricted pipe adapter added. Existing AG02 helper subprocesses are distinct from the pinned AppContainer export and remain unsuitable for unattended private processing.

**PARTIAL** Neon's hybrid and compact patch ideas informed motion-aware beat prioritization and a validated exposure patch. Local directions retain later cues beyond the old eight-event limit. Review measures cut-indexed luminance and full-preview audio, records nearest mix onsets and rejects mismatched evidence grids. A mix onset does not establish effect identity. A contact sheet cannot certify fluidity. No hosted reviewer authorized for this footage.

## Public original

**VERIFIED** [Overhead Kettlebell Squat](https://commons.wikimedia.org/wiki/File:Overhead_Kettlebell_Squat.webm), Cavemantraining, 7 October 2020, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Original VP9/Vorbis 1280×720 25 fps, 16.067 s, 9,704,710 bytes. Commons SHA-1 `85c87180e39f07355eeb705fee5b190ef6b021df` matched. SHA-256 `aea294413cccdb508cf14d1e93d0562819952ab5c5203303cc36c8f9076b5cb1`. Preserved at `D:\LeafRayData\production_evolution\benchmark_002\raw\moving_human_001.webm` with adjacent attribution. Local derivatives include frame-rate conversion, grading, title, sound and optional subject lighting, CC BY-SA 4.0. No endorsement implied.

**VERIFIED** Desktop media_import in isolated project public-v13 checked the original and returned `asset-a0e9f75708330f4e2f35e4d1b76bed66` with matching SHA-256. See `v13-human-k3j5p_ag\asset.json` under the temp root. Use worker Python with QT_QPA_PLATFORM=offscreen and LEAFRAY_V13_PUBLIC=1, `-B -m unittest discover -s tests -p test_v13_studio.py`. New project each time. Public effect requires LEAFRAY_PUBLIC_MATTE=1, exact asset SHA, offline review, landscape and a Subject reveal prompt. No manual timeline.

**VERIFIED** The source is near-silent with no observed onsets. Its video packets start at 0.043 s and end at 15.403 s plus one 40 ms frame. Audio continues to 16.067 s. The initial production failed the continuity guard after decoding only 15.433 s of pictures. The second (`v13-human-qcjmcao8`) preserved the opening offset and held the last picture, but 482 frames failed preview validation. A pinned AppContainer 64×64 synthetic mux reproduced 16.066667 s video and 16.106667 s AAC, outside the one-frame tolerance. Covering the final partial frame yielded 483 frames, 16.100 s video and 16.128 s AAC. Only the approved source gets this bounded hold, with no relaxed validator.

**VERIFIED** First successful public run `v13-human-z7w3xf59\data\projects\public-v13\outputs\job-c775059658059d96.mp4`, SHA-256 `b031464d08b8701827d1057995d6d56cb29b42ba1f24045c550102215ddee1a7` matched. 251.1 s elapsed. POWER metal at 0, 30 distinct masks from frame 446, minimum aligned IoU 0.91135. Full 483-frame preview scan, no flash. Strict decode and A/V sync passed. **PARTIAL** The technical reviewer failed the mix at −31.21 LUFS, with silence from 0.586 to 16.107 s. The glow extended into the closing hold. Preserved this output. Follow-up limits the effect to active footage, adds a short motion accent when available and tries a peak-bounded gain adjustment on an independently verified preview. The first comparison sheet beside the receipt is left source, right export at frames 30, 60, 446, 461 and 475.

## Qualification

**BLOCKED** `-B -m tests.qualify_v13_alpha` sends three 128×64 straight BGRA frames by inherited handle to the pinned FFmpeg AppContainer. Software returned (0,0,254), (128,0,124), (253,0,0) as expected. QSV hardware upload failed texture allocation (80070057). DXVA2 failed session creation (−9). System-memory overlay produced (0,133,0) for every alpha, a silent failure without pixel checks. Keep software composition and existing QSV encoding with CPU fallback. No production BGRA switch, universal PNG elimination or hardware grading gain claimed.

|Gate|Status|Scope|
|---|---|---|
|1 CPU vs Vulkan|BLOCKED|Memory gate refused launch. Vulkan package missing. [Qwen](QWEN_V13.md)|
|2 Admission and unloading|PARTIAL|Memory refusal and scoped process tests. Live Qwen exit and memory recovery unmeasured.|
|3 Cache reuse|VERIFIED|10 SHA-verified video stems in the synthetic run.|
|4 Local correction|VERIFIED|One dirty video stem. Full composition preview still verified.|
|5 Speed vs V12|VERIFIED|555.2 vs 661.5 s on one matching run.|
|6 Cinematic composition|PARTIAL|[FX probes](FX_V13.md), two Studio metallic titles. No independent quality comparison.|
|7 Moving human matte|VERIFIED|[MediaPipe](MATTE_V13.md), one authorized exercise clip. RVM absent.|
|8 Subject effects|VERIFIED|Opt-in Studio foreground rim on this approved hash only.|
|9 Independent creative review|BLOCKED|No external media permission. Technical evidence only.|
|10 Real autonomous production|VERIFIED|Qt Create completed without a supplied timeline. Silent exercise footage cannot establish dialogue or multi-scene storytelling quality.|
|11 Regression compatibility|VERIFIED|59 targeted V09–13 tests across two environments plus the separate Create runs. Full historical discovery untested.|

## Latest local production and checkpoint

**VERIFIED** 14 December, `D:\LeafRayData\temp\v13-human-zyrytw8u`. Registered the same original via Desktop media_import as `asset-d83aa3d545270f6159f0c9f3aee7bc89`. See `asset.json`, `receipt.json` and `data\projects\public-v13\outputs\job-b8d3fd2906b4afd2.mp4`. Locked recheck matched SHA-256 `f69490a2017c29c42fee292df7286307bab20841498510d6680ebe74a1f6fc14`. Original SHA-256 also rechecked after processing. No audited endpoints or denials. Click to result 202.3 s. QSV 1920×1080 30 fps, 483 frames, 16.100 s, AAC 16.128 s. Strict decode, exact grid and sync passed.

**VERIFIED** POWER from the prompt at 0, action sample at 6.280 s. One-second light beginning at frame 173 (5.767 s), 30 distinct masks, minimum aligned IoU 0.8723, 260 ms model inference, 4.550 s total, 84,312,064 bytes peak job commit. Sweep at 5.767 s, nearby mix onset +57 ms. No flash candidates. `-B -m tests.compare_v13_public v13-human-zyrytw8u` wrote `comparison.jpg` with original left, export right at frames 30, 60, 173, 188 and 202. Local operator visual review pending. The sheet cannot establish animation quality.

**VERIFIED** The first preview failed the quiet-mix check at −31.27 LUFS. The offline technical reviewer selected the second preview at −19.26 LUFS, −5.19 dBTP, 62 vs 44. Gain +12 dB. Existing imported assets, zero regenerated picture stems, 0.016 s to materialize the alternative, complete preview verification. Final −19.2 LUFS, −5.2 dBTP. Silence remains 0.625–5.776 and 6.202–16.107 s. This is sparse accent design on near-silent footage. The opening chime has no supported detected onset. Ignore the distant 5,824 ms nearest match in the receipt. After this run the evaluator limited matches to ±250 ms and prefers the video stream duration for tile sampling to avoid AAC padding. The original receipt recorded 11 actual sampled images. Those telemetry changes passed focused tests but were not part of that export.

**VERIFIED** Final implementation `40df757abd8569d310796a84279138e58f5c3513` after `d979b68`. The documentation commit containing this section is the delivery checkpoint on `codex/leafray-v13`. Resolve with `git log -1 --format=%H -- HANDOVER_V13.md`. [Test commands](TESTING.md#v13-offline-regression). No Docker, Blender, publishing or account changes. No new weights or inference services.
