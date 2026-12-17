# LEAFRAY V14 — Creative Intelligence Remediation Handover

Date: 2026-12-14 · Branch: `leafray-v14` (based cleanly on `codex/leafray-v13` `0435373`)

## 1. Preserved Inputs & V13 Baseline

- **Moving-human untouched original**: `D:\LeafRayData\production_evolution\benchmark_002\raw\moving_human_001.webm` (`sha256: aea294413cccdb508cf14d1e93d0562819952ab5c5203303cc36c8f9076b5cb1`, 16.07s, `-70.00 LUFS` silent).
- **Preserved V13 output (untouched)**: `D:\LeafRayData\temp\v13-human-zyrytw8u\data\projects\public-v13\outputs\job-b8d3fd2906b4afd2.mp4` (`16.11s`, `-19.25 LUFS`, `93.3%` silent frames, offline stub `ai_unavailable`, single static take + muddy radial smudge `"POWER"` badge).
- **Multi-scene untouched originals**: `D:\LeafRayData\production_evolution\benchmark_001\raw\` (`7487669.mp4`, `7487671.mp4`, `7488717.mp4`, `7488719.mp4`, `cafe-room-tone.wav`).
- **Dialogue-driven original**: `D:\LeafRayData\temp\v11\race-6w7tzbee\raw.mp4` (`53.93s`, `960x540`, spoken paper-plane-vs-drone race narrative).

## 2. V14 Studio Benchmark Results (Offscreen Qt `QT_QPA_PLATFORM=offscreen`, Local Qwen3.5-4B Leader, ₹0 Cost)

| Benchmark | Final 1080p MP4 Output | Wall Time | LUFS / Peak (Measured) | Acceptance |
| --- | --- | ---: | ---: | --- |
| Moving human (exact V13 brief) | `D:\LeafRayData\temp\v14-benchmarks\human\data\projects\v14-human\outputs\job-1f5fac0b1952fe82.mp4` | `502.12 s` (8m 22s) | `-14.79 LUFS` / `-1.10 dBFS` | `technical=valid_production`, `intelligence=ai_driven`, `creative=passed` (72/100) |
| Multi-scene cafe | `D:\LeafRayData\temp\v14-benchmarks\multiscene\data\projects\v14-multiscene\outputs\job-496e312ed67c34fc.mp4` | `523.88 s` (8m 44s) | `-14.24 LUFS` / `-2.99 dBFS` | `technical=valid_production`, `intelligence=ai_driven`, `creative=passed` (72/100) |
| Dialogue-driven race | `D:\LeafRayData\temp\v14-benchmarks\dialogue\data\projects\v14-dialogue\outputs\job-f9ec86d44911503a.mp4` | `496.59 s` (8m 17s) | `-19.62 LUFS` / `-5.65 dBFS` | `technical=valid_production`, `intelligence=ai_driven`, `creative=passed` (72/100) |

All three runs recorded `endpoints: {}`, `denied: 0`, and sequential local execution (`llama_cpp: 3`, `ffmpeg`, `ffprobe`, `node`, `ag02_python`).

## 3. Moving-Human Before-and-After (`ORIG` vs `V13` vs `V14`)

- **Model Participation (`D:\LeafRayData\temp\v14-benchmarks\human\receipt.json`)**:
  - Vision Analyst (`Qwen3.5-4B-Q4_K-U + mmproj-F16`): `58.81 s`, peak WS `4031.8 MiB`, peak commit `2110.76 MiB`, min avail phys `786.57 MiB`.
  - Central Director (`Qwen3.5-4B-Q4_K-U`): `81.03 s` (`52.56 prompt tps`, `8.01 gen tps`), peak WS `3366.21 MiB`, peak commit `1277.67 MiB`.
  - Vision Evaluator (`Qwen3.5-4B-Q4_K-U + mmproj-F16`): `54.56 s`, peak WS `4054.38 MiB`, peak commit `2132.05 MiB`.
- **Creative Decisions & Purpose**:
  - **Beat 1 (`0.0–4.5s`, opening)**: `subject_follow` camera push `1.0 -> 1.08`, MediaPipe `subtle_rim_glow`, halo-free WebGL2 `fx-forge` `"POWER"` (`#FFB054`) in clear `top_right` sky + chime SFX (`sfx-plate-00`). Fixed `reveal.html` removed V13's muddy black oval smudge.
  - **Beat 2 (`4.5–11.0s`, climax)**: `subject_follow` push `1.04 -> 1.14`, MediaPipe `background_dim_focus` (`0.22` subtle dark isolate) + `sub_impact` SFX (`sfx-01-sub_impact`) emphasizing the stand-to-overhead-lockout phase.
  - **Beat 3 (`11.0–16.067s`, resolution)**: `subject_follow` pull-back reveal `1.14 -> 1.0`, MediaPipe `subject_behind_text` depth composite layering bold `BarlowCondensed` `"POWER"` physically *behind* the athlete holding the overhead squat.
  - **Color & Audio**: `fitness_kinetic_punch_v1.cube` LUT (`0.48`) + PyOpenColorIO/WGPU Hald pipeline; autonomous selection of `score_b_sports.wav` (`132 BPM`), mastered via soft-knee limiter to `-14.79 LUFS` (`31.8%` natural beat rest vs `93.3%` dead silence in V13).
- **Pre-Fix Weak-Edit Rejection Observed Live**: An earlier V14 run (before fixing the missing `SplitText.min.js` 404 and dead-track `-240 dB` ducking) scored `68` with `LUFS=-24.18` and no motion plate; V14's separated gate accurately surfaced `technical_passed=false`, `creative_passed=false`, `acceptance.creative="rejected_weak"`.

## 4. Multi-Scene & Dialogue Story Qualification

- **Multi-scene cafe (`benchmark_001`)**: Sequenced all 4 clips with `fade` transitions, `subject_follow` zoom pushes/pulls, `luxury_warm_editorial_v1.cube`, `Morning Ritual` GSAP callout plate in `top_right`, 4 `whoosh` transitions, and `cafe-room-tone.wav` + bed at `-14.24 LUFS` (`5/6` editorial techniques). On two close-up barista clips where the framing moved sharply, `subject_light` returned `MatteRejected("UNSTABLE")` clean fallback without visual artifacts.
- **Dialogue race (`race-6w7tzbee/raw.mp4`)**: Qwen Vision identified `"A paper plane takes off and flies towards a drone in a stylized cityscape"`, Director planned 3 dynamic cuts (`0->3.5->6.0->8.5s`, `zoom 1.0->1.08`, `1.04->1.14`, `1.14->1.0`, `speed=1.0`), `educational_legible_v1.cube`, `Paper Plane vs Drone` kinetic typography title in `bottom_right`, `-19.62 LUFS`.

## 5. Automated Verification Results

Executed after final edit (`D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe`):
- `tests/test_v14_intelligence.py`: **6 tests -> OK** (`_slot("llama_4b")` commit/phys gates, `_parse_qwen_json`, `AIProviderHub` `allow_local_qwen` routing, `ResourceCatalog` score indexing, `_interpolate_subject_focus` + zoom range, weak static long-take rejection & 3-beat split).
- `tests/test_v13_render.py`: **8 tests -> OK**.
- `tests/test_v13_qwen.py`: **6 tests -> OK**.
- `tests/test_v12_local.py`: **7 tests -> OK (`skipped=1` opt-in live benchmark)**.
- Pre-final earlier checks (also clean on `test_assignment06.py` 6/6 OK, `test_ag01.py` 3/3 OK). Note: legacy `test_recovery_a04.py` (`test_ai_driven_autonomous_production_and_reedit_selection`) and `test_v08_runtime.py` (`test_time_coded_review_has_reserved_response_budget_and_duration_limit`) still fail against V13's updated `_eval_schema()` keys (`score`/`second`/`finding`/`fix`), predating V14.

## 6. Remaining Limitations (Honestly Observed)

1. **Human segmentation vs dark iron kettlebells (`moving_human_001.webm` at 11.6–13.8s)**: MediaPipe `selfie_segmenter_landscape.tflite` segments human skin/clothing well, but partially softens over dark matte cast-iron kettlebells held overhead, allowing a corner of the `"W"` glyph behind `"POWER"` to soften over the left kettlebell edge.
2. **Multi-clip Vision JSON token budget (`multiscene`)**: At `max_output_tokens=360` during `multiscene`, Qwen Vision truncated on clip 3 of 4 (`ok: false`), falling back cleanly to CV metadata for planning. Post-run we increased Vision `max_output_tokens` to `512` (un-re-benchmarked in `multiscene`, verified safe via unit tests).
3. **Long-form continuous dialogue preservation (`race-6w7tzbee`, 53.93s)**: Without explicit `LEAFRAY_LOCAL_DIALOGUE=1`, Qwen Director condensed the 53.93s race clip into an 8.17s 3-beat highlight highlight (`8.5s`) rather than preserving all 54s of narration, and Candidate B refinement in `dialogue` was skipped because total elapsed time exceeded the `465s` refinement guard (`preserved_original_render_budget`).
4. **Sequential CPU latency**: Each 3-call Qwen3.5-4B Q4_K-U CPU pass (`vision + director + vision eval`) + HD/FHD renders runs in `~8.3–8.7 min` (under the 10-min ceiling, leaving tight margin for a second Cand B Qwen Vision pass).
