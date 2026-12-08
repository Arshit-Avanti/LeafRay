# Assignment 03/33 — Footage intelligence

**VERIFIED** on Windows 11 with Python 3.12.10 and the installed, pinned FFmpeg/FFprobe 9.1. LeafRay now produces time-coded visual and audio evidence from imported original media. Worker version 0.4.0 uses SQLite schema v5 and emits `FootageAnalysis` schema 1.0. The engine version is `leafray-footage-1`. Additional software and API expenditure was ₹0.

## Footage evidence

| Area | Implemented and exercised |
| --- | --- |
| Source clock | Original decoded presentation times in integer microseconds relative to the container onset. The report records that onset separately. Windows are half-open, and a representative frame has the actual sampled PTS and the SHA-256 of its normalized RGB bytes. Still images have a single observation at zero. |
| Shots and similarity | A periodic 200 ms or 125 ms sample interval, with extra samples on abrupt changes, feeds spatial color-distance and temporal-consistency detectors. The report includes hard cuts, gradual transition intervals, visually grouped scenes, shot order and durations. Representative and five ordered spatial samples plus duration support duplicate candidates within a window. |
| Quality | Luminance mean and quantiles, dark/bright pixel fractions and regions, robust contrast, Laplacian spread, color variation, and black, blank or pixel-identical runs. Time-coded review evidence includes likely softness, detail, redundancy, possible obstruction from a persistent dark side band, and possible freeze. A quality flag has a numerical basis and an uncalibrated confidence score. |
| Motion and framing | Spatial sample changes support static/dynamic classification. Agreement among textured blocks estimates image-plane translation and possible shake. A contrast-salient region carries a normalized box, prominence and center offset. Movement of salient regions is a framing cue. |
| Audio | Native-level statistics on the first audio stream. RMS and peak dBFS, silence and activity, near-full-scale clipping candidates, possible steady noise beds, timestamp gaps/overlaps, sudden level changes, rhythm onsets, and estimated tempo where periodic evidence supports it. The report measures per-shot overlap with audio, including silence and activity fractions. |
| Semantics | A typed extension accepts bounded local RGB inputs and validates time ranges, labels, regions, confidence and model identity. Output includes explicit capability limitations. Niche and sub-niche live in the planning brief independently of the template. |

The quality evidence retains dark, bright and soft imagery for contextual editorial judgment. Translation, scene grouping, saliency, rhythmic estimates and quality findings are heuristics. The pipeline derives them from measurable image or sound changes. Thresholds and confidence values are engineering decisions calibrated on synthetic fixtures. Intentional blur, lighting, letterboxing, locked cameras and creative choices can produce identical measurements. Audio activity can include any sound.

The worker uses `showinfo` timing and bounded RGB at 96×64, with separate periodic and change-triggered sampling. The low-resolution spatial grid keeps Python per-frame work bounded. FFmpeg `astats` runs on decoded audio in the sandbox and emits only time-coded statistics to the worker. Fifty-millisecond bins hold energy, peak and coverage. A silence run uses a −50 dBFS RMS threshold and a minimum 100 ms span. Audio above −0.1 dBFS is a clipping candidate. Peak/RMS measurements have no broadcast-loudness calibration. [FFmpeg filters](https://ffmpeg.org/ffmpeg-filters.html)

## Model availability and licensing

**VERIFIED** The isolated environment had no OpenCV, ONNX Runtime, OpenVINO, PyTorch or MediaPipe module. The production path used the pinned local codecs and standard-library measurements. The installed FFmpeg build identified itself as GPLv3 or later. No binaries, weights or fixture media are distributed in this checkpoint. [FFmpeg licensing](https://ffmpeg.org/legal.html)

| Candidate evaluated against this laptop | Availability and remaining evidence |
| --- | --- |
| OpenCV Zoo YuNet 2023mar for face regions | **VERIFIED** Upstream publishes the ONNX artifact with an MIT license and documents the input-shape and face-size constraints. **MISSING** A pinned local runtime and a face-region validation set. **UNVERIFIED** End-to-end local latency, memory and accuracy. [Model card](https://raw.githubusercontent.com/opencv/opencv_zoo/main/models/face_detection_yunet/README.md) · [MIT license](https://raw.githubusercontent.com/opencv/opencv_zoo/main/models/face_detection_yunet/LICENSE) |
| OpenVINO person-detection-retail-0013 | **VERIFIED** Upstream describes 0.723 million parameters, 320×544 input and an upright pedestrian use case. The Open Model Zoo project uses Apache-2.0. **MISSING** A local runtime and artifact-specific redistribution review. **UNVERIFIED** Accuracy for varied subject poses, full memory use and local throughput. [Model specifications](https://docs.openvino.ai/2023.3/omz_models_model_person_detection_retail_0013.html) · [Project license](https://github.com/openvinotoolkit/open_model_zoo/blob/master/LICENSE) |
| Open Model Zoo MobileNet-SSD for basic objects | **VERIFIED** The catalog specifies a 300×300 input, 5.783 million parameters and 20 VOC classes. **MISSING** A pinned local model/runtime and verified redistribution terms for the original weights. **UNVERIFIED** Local memory, speed and reliability for LeafRay footage. [Model specifications](https://docs.openvino.ai/2023.3/omz_models_model_mobilenet_ssd.html) · [Original project](https://github.com/chuanqi305/MobileNet-SSD) |
| Silero VAD for voice activity | **VERIFIED** Upstream publishes MIT-licensed 8/16 kHz models and an ONNX path. **MISSING** Local installation and annotated speech, music and noise fixtures. **UNVERIFIED** On-device timing, memory, and false alarms in the editing mix. [Model repository](https://github.com/snakers4/silero-vad) · [MIT license](https://github.com/snakers4/silero-vad/blob/master/LICENSE) |

The optional worker interface accepts up to 32 representative frames per window, with an eight-second aggregate budget. A synthetic adapter verified version/hash/coverage propagation. An injected model failure produced the base measurements with `vision_model_failed` and was eligible for reanalysis. The default worker reports `vision_model_unavailable` and `speech_model_unavailable`. Person, face-region, object and shot-scale classification and speech-like activity remain **MISSING** in the baseline. Production semantic model memory and latency remain **UNVERIFIED**. The report has observation fields for later time-coded speech, speakers, transcripts and beats.

## Annotated synthetic evidence

The fixture generator is versioned in [tests/test_assignment03.py](tests/test_assignment03.py). It produces a 7.5-second landscape VFR source, an equivalent portrait source, offset MOV/MKV samples, and synthetic picture and audio controls under the approved D: temporary root.

| Check | Observed result |
| --- | --- |
| VFR frame clock | Maximum sampled PTS error 0 µs against independently extracted original FFprobe timestamps. The source used multiple frame spacings. |
| Hard cuts | 4 true positives, 0 false positives and 0 missed cuts at the 50 ms matching tolerance. Annotated and detected times were 1.500 s, 4.000 s, 5.500 s and 6.500 s. Mean and maximum observed boundary error were both 0 ms. |
| Gradual transition | 1 true positive, 0 false positives and 0 missed transitions at a 200 ms midpoint tolerance. Midpoint 3.450 s against annotation 3.500 s. The evidence interval ran from 2.950 s to 3.950001 s. |
| Similarity and image quality | Repeated spatial pattern at 0–1.5 s and 4.0–5.5 s linked as a near duplicate. The motion comparison found distinct static and dynamic shots. Black and bright tails were flagged. The decoded sharp and blurred PNG pair measured Laplacian spread 58.48 and 3.60. A translated synthetic grid exercised camera reversal, and a persistent dark side band exercised the obstruction candidate. |
| Audio | The fixture's 1–2 s silence, near-full-scale interval and 120 BPM pulse train were detected. Whole-window audio measured −10.21 dBFS RMS and 0.00 dBFS peak. Additional fixtures checked a native 44.1 kHz mono stream and a 100 ms timestamp gap. |
| Delayed audio and origin | Both synthetic MOV and MKV used a 2.250 s container origin. Video evidence began at 0 with a measured end at 1.000 s. Audio activity began approximately 0.250 s later. A 0.400–0.820 s request retained that original clock. |
| Failures and reuse | Live codec cancellation and injected codec failure produced no reusable report. Restart recovered an interrupted job on attempt 2. Resubmission after success reused the receipt, including after another restart. A modified original failed the integrity check before reuse. |

These metrics apply to the annotated synthetic checks. General transition, saliency, obstruction and audio-event precision on real footage remain **UNVERIFIED**.

## Processing benchmarks

**VERIFIED** Single runs on the LeafRay Windows laptop using the existing environment. Worker time includes source integrity checking, fresh probe, decode and evidence generation. CLI wall time also includes a new Python process and worker startup. The sandbox value is the highest individual FFmpeg video/audio Job Object memory reading. Python peak working set is from the separate CLI process and includes its runtime overhead.

| Synthetic input and operation | Samples | Worker time | CLI wall | FFmpeg peak job memory | Python CLI peak working set |
| --- | ---: | ---: | ---: | ---: | ---: |
| 24 s Full HD H.264 at 30 fps with 48 kHz stereo AAC, first analysis | 108 | 7.324 s | 8.893 s | 39.0 MiB | 46.2 MiB |
| Same Full HD request, verified reuse | 108 from cache | — | 2.388 s | — | 45.1 MiB |
| First 120 s of a 121 s 160×90 silent H.264 clip at 4 fps | 480 | 6.932 s | 8.508 s | 22.6 MiB | 60.3 MiB |
| Final 1 s of that clip, requested separately | 4 | 1.248 s | 2.794 s | 21.9 MiB | 44.3 MiB |

In the full regression process the 7.5 s annotated VFR clip took 1.804 s of worker time, used about 22.3 MiB peak in its FFmpeg Job Objects, and reused its receipt in 0.088 s measured from the worker API. The portrait window with the failing model adapter took 1.422 s and used 22.2 MiB peak in its codecs. Peak process values from the shared regression runner include other tests.

The job uses the shared heavy slot, one decode thread, bounded RGB and audio statistics streams, per-pass AppContainer and Job Object limits, and cancellation checks. A job processes up to 120 seconds per request. Specify adjacent windows to cover longer media. Transitions, duplicate-shot comparisons and scene grouping are local to each analyzed window.

## Operator and planner entry points

```powershell
python leafray_worker_cli.py analyze-footage --project-id <project> --asset-id <asset> --wait
python leafray_worker_cli.py footage-list --project-id <project> --asset-id <asset>
python leafray_worker_cli.py footage-get --project-id <project> --analysis-id <receipt>
python leafray_worker_cli.py timeline-planning-context --reference reference.json --brief brief.json --grant-id <grant> --analysis-id <receipt>
```

Use `--sampling detailed` for 125 ms periodic sampling. Give `--start-us` and `--end-us` for a specific half-open range. Omit `--end-us` to start with up to 120 seconds from the requested start. The same project, asset, original hash, requested window, sampling mode, binary pins, engine/schema and optional model identity select the reusable result. For a running worker, queue the job without `--wait` and use the existing job status and cancel commands.

**VERIFIED** Scoped IPC methods `footage_list` and `footage_read` return an index, summary or bounded section page. The local operator submits analysis jobs. Planning can select up to eight receipt IDs, including work from multiple assets or windows. Proposals validate and apply with the same `--analysis-id` values and can cite stable IDs derived from a report and shot index. The planner receives at most 128 evidence items and can page the complete report for additional observations. A test validated, applied and replayed an evidence-backed proposal through the existing revision path.

## Security and regression

**VERIFIED** Persistence uses a worker-owned database transaction that writes the validated report and succeeds the exact job attempt together. Original bytes stay inside the existing path and decode boundary. The worker verifies file identity, size and SHA-256 before each analysis or cache hit. The subprocess uses only the inherited original handle, allowlisted demuxer and pinned codec. The report contains no source path, codec stderr, frame pixels or audio samples. Metadata and optional observations are parsed as bounded data. The broker rejects cross-project and revoked-grant reads and raw analysis job submissions. [Security controls](SECURITY.md)

The focused Assignment 02 suite exercised the baseline at `fcf1276`. The final `python -B -m unittest discover -s tests -v` run executed 74 cases in 173.733 seconds. 73 passed, zero failed and the existing Windows symlink test skipped with error 1314. `python -m pip check` reported no broken requirements. The standalone CLI exercised project creation, original import, first analysis, identical-request reuse, fetching a receipt, and two adjacent windows over a 121-second source. [Regression evidence](TESTING.md#assignment-0333-footage-analysis-2026-12-08)

## Changed files and local checkpoint

- Analysis, validation and persistence in `footage.py`, `footage_visual.py`, `footage_audio.py`, `analysis_store.py` and `db.py`.
- Worker integration in `__init__.py`, `worker.py`, `tasks.py`, `decoder.py`, `media_store.py`, `ipc.py`, `cli.py` and `editing.py`.
- Synthetic gates in `tests/test_assignment03.py`. Project records in `BENCHMARKS.md`, `DATABASE_SCHEMA.md`, `DECISIONS.md`, `DEPENDENCIES.md`, `FEATURE_MATRIX.md`, `KNOWN_ISSUES.md`, `PROGRESS.md`, `SECURITY.md`, `TESTING.md` and `WORKER_ARCHITECTURE.md`.

Parent checkpoint `fcf1276` (`leafray-assignment-02`). Assignment 03 checkpoint `leafray-assignment-03` records the implementation and evidence locally. The tag resolves to the validated commit.

## Handover for Assignment 04/33

Use the structured coverage and limitations alongside the creative brief. Fetch the stored shot, time range and model provenance before grounding editing or reframing decisions. When an authorized stage adds a model, validate it on consented or synthetic labeled media, pin the artifact and runtime, and measure subject or speech accuracy, latency and memory independently of the baseline. Broader footage validation, scene continuity across windows, reliable semantic labels and supported multi-stream audio interpretation remain open.
