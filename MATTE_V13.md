# V13 matte qualification · 13 December 2026

**MISSING** No RVM ONNX file among the five weights under `D:\LeafRayData\models`. Specific weight licensing and provider support remain unverified. Neon's recurrent-state example and mocked tests were inspected only. The existing pinned MediaPipe Landscape CPU path uses the cut reset and light-wrap concepts without adding a dependency.

**VERIFIED** The V12 model, MediaPipe DLL and launcher SHA-256 values matched. The Python launcher is now suspended until assigned to the memory-, CPU- and process-limited kill-on-close Windows job. The V12 inference mutex, admission threshold, 30 s deadline, 768 MiB cap and 60-frame 640×360 maximum remain. The model receives packed RGB24 only. Any rejected window raises `MatteRejected` before returning pixels. Retain the entire original in that case.

**PARTIAL** `segment(..., cuts=(4,))` clears temporal history before zero-based frame 4. Only supply starts of known new shots. Unexpected abrupt color or layout changes reject the window. Aligned overlap and local solid-patch disagreement guard against occlusion. A luminance guide adjusts uncertain boundaries while retaining hard foreground and background. Visible behind-layer light wraps into the subject edge before the traveling rim and foreground plate. These heuristics can reject legitimate movement and miss small cuts or occlusions.

**VERIFIED** Six V12 checks passed across both environments. Four repeated public NASA portrait frames reached aligned IoU 1.0 with a behind layer. Portrait followed by black was rejected. A separate in-memory synthetic translation of the same portrait used offsets 0, 4, 8, 12, 80, 84, 88 pixels and a reset at frame 4 with cyan rim. Measured 0.98635 minimum aligned IoU across within-shot pairs, 108.49 ms total segmentation, 5.705 s elapsed and 110,256,128 bytes peak job commit. Four additional lightweight checks passed for invalid cuts, abrupt scene changes, local occlusion, guided edge treatment and layer spill.

Repeat using [the V12 public fixture and environments](MATTE_V12.md). Run `-B -m unittest tests.test_v12_matte.MatteLimits tests.test_v13_matte.MatteWindows` under worker Python with `LEAFRAY_V12_MATTE=1`, then `-B -m unittest tests.test_v12_matte.MatteMath tests.test_v13_matte.MatteEdges` under AG02.

**BLOCKED** A translated still establishes neither real human movement nor strand-level quality. This first probe preceded public clip authorization. See below. The Job Object does not block network or filesystem access. Unattended private-media processing remains disabled.


## Public moving footage | 14 December

**VERIFIED** [Overhead Kettlebell Squat](https://commons.wikimedia.org/wiki/File:Overhead_Kettlebell_Squat.webm), Cavemantraining, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). See [the source pin and output records](HANDOVER_V13.md). The first test omitted the timestamp reset after trimming, repeated one image and gave invalid motion evidence. The corrected 6.000–7.000 s original-clock probe used the pinned AppContainer decoder with fps=30, trim=start_frame=180, setpts=PTS-STARTPTS, scale=384:216 and 30 RGB24 frames. Thirty distinct masks, minimum aligned IoU 0.89437, 377.8 ms model time, 6.636 s elapsed, 92,946,432 bytes peak job commit. The Studio path instead measures a window on the graded stem, rejects static masks or a nearby cut and generates an outer amber rim at full resolution using inherited descriptors. The light is below title graphics. No hair accuracy or universal action tracking claim.
