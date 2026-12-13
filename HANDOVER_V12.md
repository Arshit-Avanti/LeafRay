# LeafRay V12 | December 13, 2026

Branch `codex/leafray-v12` from `de69f97`. Seven-day clock unchanged. Professional acceptance remains **BLOCKED**. Use only public or synthetic tests. No paid or hosted inference was used for these V12 runs. No model weights, executables or media in Git.

## Execution gates

|Gate|State|Evidence and scope|
|---|---|---|
|Qwen multimodal inference|BLOCKED|Pinned GGUF and projector. Only 2,529 MiB free at recheck vs 9,216 required. The optional observation parser and CPU launcher have no successful inference evidence.|
|Whisper transcription|VERIFIED|Whisper Small Q5_1, CPU, 90 words in English through Qt Create. A misrecognition of racing as missing illustrates the limits. Hindi and Hinglish UNTESTED.|
|Segmentation on human footage|PARTIAL|Landscape ran on four repeats of a public NASA portrait. No moving human test. See [matte probe](MATTE_V12.md).|
|Resource-aware loading and unloading|VERIFIED|Whisper and Landscape exit after inference. Named mutex, admission check, timeouts, Windows job memory limits, kill on close. Qwen memory refusal tested. These limits do not provide a network sandbox.|
|AI-generated or customized graphics|PARTIAL|Speech-driven composition from bounded authored code, measured palette, clear zone, display value and operator intent. No new AI-generated program demonstrated.|
|Cinematic 3D type|VERIFIED|WebGL2 ray-marched metallic extrusion, alpha and repeat seek tested, ₹499 in Studio. No mesh export or professional acceptance implied.|
|Two advanced VFX compositions|VERIFIED|Portal and windfall rendered separately, SwiftShader. No Neon package used. Character energy reveal and luxury product isolation remain open.|
|Subject-aware layers|PARTIAL|Portrait occlusion and layer order tested, coarse collar edge. Failed confidence or motion checks reject the window. No temporal RVM or Studio matte.|
|Timestamped graphics and sound|PARTIAL|Three graphics and five audio accents in the first export. Numeric timings differ from synthesis references.|
|Meaningful Studio production|VERIFIED|Real offscreen Qt Create click on 43 s pre-edited synthetic master. No supplied timeline or timed prompt. No representative creator acceptance.|
|Independent creative review|BLOCKED|Offline. V11's 48/100 AI critique cannot be compared with V12 technical scores. Gemini 3.8 Flash only under existing API controls.|
|Within-run correction|VERIFIED|First successful export compared two rendered previews for exposure/LUT change, tied at 74 technical, preserved original. No creative gain established.|
|Regression compatibility|VERIFIED|V09–11 regression suite and new tests below. Existing 98 cards retained, no blanket enabling disabled cards.|
|Performance and memory|PARTIAL|One synthetic workflow, sampled RSS and isolated job commit. No typical-workload or model accelerator benchmark.|

## Evidence on this workstation

All following relative evidence paths start at `D:\LeafRayData\temp`. Do not clean these scratch directories until archived by the operator.

- `v12-studio-4wm9a6qo/receipt.json` and `v12-studio-4wm9a6qo/data/projects/synthetic-v12/outputs/job-09a30af241828e40.mp4`. SHA-256 `435959b4b0dc7026be5d73f1a109e467409400b720f48903ef62c267c4f1a122` matched. 1920×1080 H.264 QSV 43.000 s, AAC 43.029 s. Strict decode and sync passed. 1,290 preview frames checked with no detected flash. Click to result 456.1 s. Job events give about 39 s through planning, 250.6 s first preview, 10.1 s evaluation, 131.1 s refinement including review, then final output. Whisper 24.641 s, 984.27 MiB peak job commit. First RSS log stopped early. No measured cache speedup. `v12/studio3.log` lists executed engines including Chromium/Herk, OpenColorIO, wgpu Vulkan, FFmpeg, librosa, pyloudnorm and OpenTimelineIO.
- `v12/explain.jpg`, `v12/score-late.jpg`, `v12/price.jpg`. Compared with corrected V11, the metallic reveal adds depth. The full-screen ring hides the action and the explanation has a redundant label. First ASR cues 33.040 and 36.790 s lag the V11 synthesis markers at 32.388 and 35.970 s. Those markers are a fixture reference, not listener validation.
- `v12-fx-oivhw9uy/report.json` and `{fx-portal,fx-windfall,fx-forge}_frames/f_0011.png` inside that directory. 960×540, 24 frames each, 12 fps, VP9 with alpha, shader execution and repeat seek. Portal 33.25 s / 1,005,916,160 bytes, windfall 13.297 s / 973,598,720 bytes, forge 22.735 s / 895,008,768 bytes sampled peak summed RSS. `v12-matte/check.jpg` is separate. See `tests/qualify_v12_fx.py`.
- Initial `v12-studio-om37mdl7` failed publication after a failed refinement. Skips and failures now stay outside the strict two-preview comparison. No change to publication validation. Reuse checks input bytes, LUT, command and previous output digest. A full color change invalidates all affected segments.

## Local setup and limits

`D:\LeafRayData\models` contained five files. SHA-256 pins in `local_inference.py` match [Whisper weights](https://huggingface.co/ggerganov/whisper.cpp) (MIT) and [Qwen quantization and projector](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF) (Apache-2.0). MediaPipe Landscape is pinned separately. Selfie Multiclass present, UNTESTED. Preserve the verified MIT CPU runtime archives under `temp\v12`, [whisper.zip](https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip) extracted under `whisper\Release` and [llama.zip](https://github.com/ggml-org/llama.cpp/releases/download/b13171/llama-b13171-bin-win-cpu-x64.zip) under `llama`. Hash and lock archive, binaries, DLLs and weights before launching. The CLI accepts decoded proxies only. These are opt-in experiments. Do not enable unattended private media without stronger process isolation.

**MISSING** RVM MobileNetV3 FP16/FP32, BiRefNet Lite, Pyannote Segmentation 3.0, NeMo TitaNet Small, DeepFilterNet, Silero VAD ONNX, BlazeFace, Face Landmarker, Pose Landmarker Lite, quantized Depth Anything V2 Small ONNX, YAMNet and RNNoise. No duplicate or replacement weights downloaded. Verify exact artifact provenance, commercial rights, dependencies and measured execution before activation. No executable Neon ZIP required.

Set `LEAFRAY_LOCAL_DIALOGUE=1`, use one mastered 16:9 clip with sound (2–120 s), disable external review and start the prompt with `Local dialogue `, for example `Local dialogue Paper plane versus drone. Metallic price reveal. Keep the punchline.` The separate `LEAFRAY_LOCAL_VISION=1` switch is experimental and off by default. Creative cues are currently rule-based. Speech ranges join motion, cuts and audio onsets. An eligible short price, reaction or title can use one effect. Preserve original dialogue. No global models, arbitrary generated JS, new scheduler or database.

## Added candidate checks

Upstream evidence only. The exact files are absent and all five candidates remain disabled.

- [RVM](https://github.com/PeterL1n/RobustVideoMatting) identifies GPL-3.0 for source. Verify terms of specific MobileNetV3 ONNX release weights separately and review distribution obligations before reuse.
- [BiRefNet Lite](https://huggingface.co/ZhengPeng7/BiRefNet_lite) lists MIT and custom code. Do not enable remote code loading. Verify any ONNX conversion independently.
- [Pyannote](https://huggingface.co/pyannote/segmentation-3.0) lists MIT with gated access. No account terms accepted. Segmentation alone does not assign identities across windows.
- [TitaNet Small](https://catalog.ngc.nvidia.com/orgs/nvidia/nemo/models/titanet_small) refers to the NeMo Toolkit license. Check the matching release and conversion before use.
- [DeepFilterNet](https://github.com/Rikorose/DeepFilterNet#license) covers repository code and weights under MIT or Apache-2.0. Test latency compensation and intelligibility on authorized dialogue before enabling.

## Repeat

From the repository root use `D:\LeafRayData\ag02\py_env\Scripts\python.exe -B tests/measure_v12_studio.py` for the isolated synthetic run with a new output folder and RSS samples. Requires the existing `temp\v11\race-6w7tzbee` fixture. Run `tests.test_v09 tests.test_v10 tests.test_v11 tests.test_v12_fx tests.test_v12_review tests.test_v12_local tests.test_v12_matte` via `-B -m unittest` with `temp\stage00c\.venv\Scripts\python.exe`, `TEMP` and `TMP` set to `D:\LeafRayData\temp\v12`, `PYTHONUTF8=1`, `LEAFRAY_V12_ASR=1`, `LEAFRAY_V12_MATTE=1`. Run `tests.test_v12_matte.MatteMath` under AG02 for the skipped array tests.

The intermediate memory-control run `v12-studio-ul3yfzzd` still had the previous planner loaded. It finished in 454.7 s with a sampled peak summed working set of 1,687,605,248 bytes (`v12/rss4.log`). Use the subsequent run for the compact score and speech timing changes.

## Latest Studio result | 7e96c3b

**VERIFIED** `v12-studio-qlac_lyh/data/projects/synthetic-v12/outputs/job-d2d843a02226512d.mp4` and `v12-studio-qlac_lyh/receipt.json`. SHA-256 `ff1bd329b34c83036a9264d4ab97320688058bd445fb87c5d4dcd47c0a09c9ad` matched. Strict decode, exact frame grid, A/V sync, 43.000 s H.264 QSV video, 43.029 s AAC. The selected preview passed the 1,290-frame flash scan. Two technical scores of 74 retained the original. No independent AI verdict.

**VERIFIED** Inspected `explain.jpg`, `score.jpg`, `price.jpg` beside the receipt. Compact metric keeps the scene visible. Explanation is still small. Heuristic pause anchoring rescaled 75 of 90 word estimates without changing audio or raw ASR. Graphics at 8.020, 32.456, 36.173 s. Score and price lag synthesis references by 68 and 203 ms. Accents at 8.020, 18.300, 23.780, 32.347, 36.047 s. No precision guarantee on natural speech. Local transcripts without graphic opportunities retain source duration in planner tests.

**PARTIAL** Click through receipt 661.5 s, 61.5 s above target, about 0.065 output seconds per wall second. Queue through plan 53.1 s including 38.86 s Whisper CPU (983.17 MiB peak committed). First preview 315.0 s, evaluation 16.4 s, correction and comparison 229.9 s, remaining delivery and UI about 47 s. `v12/bench-vg31if_f/metrics.json`, `samples.csv`, `studio.log` cover the 667.99 s harness. Peak sampled tree working set 1,681,489,920 bytes across 860 samples, including Studio and descendants. Sampling can miss spikes and count shared pages twice. No speedup claim.

**VERIFIED** 38 distinct tests passed, 34 in the worker and four skipped there then run in AG02. `v12/regression-v12.log` and the separate successful Create test. Rechecked six matte tests after removing disconnected glow artifacts. New portrait proof and limitations in `MATTE_V12.md`.

## Next in dependency order

1. Qualify moving public human footage and cut rejection, evaluate RVM when present, harden model isolation, then attach the bounded compositor to eligible Studio windows with an untouched fallback.
2. Retry Qwen only with enough memory. Qualify VAD and multilingual timings, then use verified observations for reaction, product and B-roll decisions. No iGPU or NPU model results yet.
3. Profile preview grading and correction. Demonstrate actual reuse on a localized defect, avoid redundant whole-frame grading. Test with a consented independent critic using the same reviewer and rubric on both candidates.
4. Require representative footage before acceptance. Review story and dialogue fidelity, pacing and continuity, typography and contrast, animation and depth, occlusion stability, audio timing and clarity, then decode and performance. Keep timecoded defects and separate technical, creative and human verdicts.
