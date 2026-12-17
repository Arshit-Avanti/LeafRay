# LEAFRAY Pro Studio — Autonomous Production Deliverables & Creative Assessment

Date: 2026-12-15 · ₹0 Additional Spend · Local Qwen3.5-4B Q4_K-U + Edge D3D11 WebGL2 / GSAP / Three.js / MediaPipe / OpenCV AVX2 / FFmpeg 9.1 (`h264_qsv`)

---

## 1. Deliverables Inventory (All Playable 1080p H.264/AAC MP4s Verified via Pinned `ffprobe`)

### Benchmark A — Commercial Advertisement (Luxury Artisan Cafe)
- **Original Untouched Footage**:
  - `D:\LeafRayData\production_evolution\benchmark_001\raw\7487669.mp4`
  - `D:\LeafRayData\production_evolution\benchmark_001\raw\7487671.mp4`
  - `D:\LeafRayData\production_evolution\benchmark_001\raw\7488717.mp4`
  - `D:\LeafRayData\production_evolution\benchmark_001\raw\7488719.mp4`
  - `D:\LeafRayData\production_evolution\benchmark_001\raw\cafe-room-tone.wav`
- **Previous LEAFRAY Production (V14)**: `D:\LeafRayData\temp\v14-benchmarks\multiscene\data\projects\v14-multiscene\outputs\job-496e312ed67c34fc.mp4` (`23.957s`, `1920x1080`, `523.88s` wall, `-14.24 LUFS`)
- **New Initial Production (`v1`)**: `D:\LeafRayData\pro_deliverables\benchmark_a_commercial\benchmark_a_commercial_initial.mp4` (`8.772s`, `1920x1080 @ 24fps`, `4.89 MB`, `-13.73 LUFS` / `-1.56 dBTP`) · Contact Sheet: `D:\LeafRayData\pro_deliverables\benchmark_a_commercial\benchmark_a_commercial_sheet_v1.jpg` · Composition: `D:\LeafRayData\pro_deliverables\benchmark_a_commercial\benchmark_a_commercial_composition_v1.json`
- **Creatively Improved Final Production (`v2`)**: `D:\LeafRayData\pro_deliverables\benchmark_a_commercial\benchmark_a_commercial_final.mp4` (`8.772s`, `1920x1080 @ 24fps`, `4.59 MB`, `-14.00 LUFS` / `-2.44 dBTP`) · Contact Sheet: `D:\LeafRayData\pro_deliverables\benchmark_a_commercial\benchmark_a_commercial_sheet_v2.jpg` · Composition: `D:\LeafRayData\pro_deliverables\benchmark_a_commercial\benchmark_a_commercial_composition_v2.json`
- **Workflow Report**: `D:\LeafRayData\pro_deliverables\benchmark_a_commercial\benchmark_a_commercial_report.json`

### Benchmark B — Cinematic VFX (Moving Athlete, No "POWER" / No Tacky Full-Body Glow)
- **Original Untouched Footage**: `D:\LeafRayData\production_evolution\benchmark_002\raw\moving_human_001.webm` (`16.07s`, `-70.00 LUFS` silent)
- **Previous LEAFRAY Productions**:
  - V13: `D:\LeafRayData\temp\v13-human-zyrytw8u\data\projects\public-v13\outputs\job-b8d3fd2906b4afd2.mp4` (`16.11s`, `-19.25 LUFS`)
  - V14: `D:\LeafRayData\temp\v14-benchmarks\human\data\projects\v14-human\outputs\job-1f5fac0b1952fe82.mp4` (`15.232s`, `502.12s` wall, `-14.79 LUFS`)
- **New Initial Production (`v1`)**: `D:\LeafRayData\pro_deliverables\benchmark_b_vfx\benchmark_b_vfx_initial.mp4` (`17.107s`, `1920x1080 @ 24fps`, `13.06 MB`, `-13.99 LUFS` / `-1.68 dBTP`) · Contact Sheet: `D:\LeafRayData\pro_deliverables\benchmark_b_vfx\benchmark_b_vfx_sheet_v1.jpg` · Composition: `D:\LeafRayData\pro_deliverables\benchmark_b_vfx\benchmark_b_vfx_composition_v1.json`
- **Creatively Improved Final Production (`v2`)**: `D:\LeafRayData\pro_deliverables\benchmark_b_vfx\benchmark_b_vfx_final.mp4` (`17.107s`, `1920x1080 @ 24fps`, `13.09 MB`, `-13.99 LUFS` / `-2.28 dBTP`) · Contact Sheet: `D:\LeafRayData\pro_deliverables\benchmark_b_vfx\benchmark_b_vfx_sheet_v2.jpg` · Composition: `D:\LeafRayData\pro_deliverables\benchmark_b_vfx\benchmark_b_vfx_composition_v2.json`
- **Workflow Report**: `D:\LeafRayData\pro_deliverables\benchmark_b_vfx\benchmark_b_vfx_report.json`

### Benchmark C — Spoken Dialogue Narrative (Paper Plane vs Drone)
- **Original Untouched Footage**: `D:\LeafRayData\temp\v11\race-6w7tzbee\raw.mp4` (`53.93s`, `960x540`)
- **Previous LEAFRAY Production (V14)**: `D:\LeafRayData\temp\v14-benchmarks\dialogue\data\projects\v14-dialogue\outputs\job-f9ec86d44911503a.mp4` (`8.192s` compressed highlight, `496.59s` wall, `-19.62 LUFS`)
- **New Initial Production (`v1`)**: `D:\LeafRayData\pro_deliverables\benchmark_c_dialogue\benchmark_c_dialogue_initial.mp4` (`39.933s`, `1920x1080 @ 30fps`, `12.81 MB`, `-14.34 LUFS` / `-1.47 dBTP`) · Contact Sheet: `D:\LeafRayData\pro_deliverables\benchmark_c_dialogue\benchmark_c_dialogue_sheet_v1.jpg` · Composition: `D:\LeafRayData\pro_deliverables\benchmark_c_dialogue\benchmark_c_dialogue_composition_v1.json`
- **Creatively Improved Final Production (`v2`)**: `D:\LeafRayData\pro_deliverables\benchmark_c_dialogue\benchmark_c_dialogue_final.mp4` (`39.940s`, `1920x1080 @ 24fps`, `11.49 MB`, `-14.51 LUFS` / `-1.45 dBTP`) · Contact Sheet: `D:\LeafRayData\pro_deliverables\benchmark_c_dialogue\benchmark_c_dialogue_sheet_v2.jpg` · Composition: `D:\LeafRayData\pro_deliverables\benchmark_c_dialogue\benchmark_c_dialogue_composition_v2.json`
- **Workflow Report**: `D:\LeafRayData\pro_deliverables\benchmark_c_dialogue\benchmark_c_dialogue_report.json`

---

## 2. Production Architecture & Executed Technologies

All productions were planned autonomously by local `Qwen3.5-4B-Q4_K-U` + `mmproj-Qwen3.5-4B-F16` via isolated subprocess workers (`scout_worker.py`, `composition_engine.py`, `pro_critic.py`) orchestrated by a lean `~36.8 MiB` RSS coordinator (`pro_director.py`) and wired into `leafray_worker/autonomous_bridge.py` (`worker_runner.py`):

| Technology | Role Executed |
| :--- | :--- |
| `pro_composition_engine` | Declarative Draft 2020-12 JSON composition validator & frame-by-frame orchestrator |
| `chromium_d3d11_webgl2` + `gsap_3` + `threejs_webgl` | Headless Windows Edge D3D11 WebGL2 shader / 3D ring / kinetic typography / glass card / caption / end card RGBA `qtrle` renderer serving SIL-OFL local vendor fonts on `127.0.0.1` |
| `mediapipe_selfie_segmenter` | 640px working-scale human segmentation + morphological prop closing + temporal EMA matte smoothing |
| `mediapipe_pose_landmarker` | Joint trajectory pre-pass (`right_wrist`/`left_wrist`) driving `subject_callout` kinematics |
| `opencv_lk_optical_flow` | Lucas-Kanade optical flow point tracking (`Benchmark C`) |
| `perspective_homography_plane` | Perspective warp onto floor/turf quad (`[0,0.72] -> [1,0.78] -> [1,1] -> [0,0.94]`) occluded behind segmented foreground |
| `vfx_volumetric_shafts`, `vfx_anamorphic_streak`, `vfx_atmospheric_particles` | Quarter/sixth-res integer C++ screen-blended crepuscular light rays, anamorphic specular streaks, and bokeh dust motes |
| `cinematic_filmic_grader` | OpenCV AVX2 `cv2.LUT` + `cv2.transform` + `cv2.blendLinear` 3-way lift/gamma/gain, S-curve, highlight rolloff, skin protection, halation, vignette, grain (`~0.033s/frame` vs `1.821s/frame` baseline) |
| `sound_engine_r128` | Domain-matched procedural beds, SFX cues, J/L-cuts, dialogue ducking, room-tone mixing, EBU R128 mastering via pinned `ffmpeg_9.1` |
| `h264_qsv` | Intel Quick Sync Video hardware 1080p H.264 encoding |

---

## 3. Timestamped Creative Decisions & Before-and-After Comparisons

### Benchmark A — Commercial Advertisement
- **Before (V14 `job-496e312ed67c34fc.mp4`)**: Put the finished latte cup clip (`c0`) *first*, appended full-length clips (`23.96s`) with a single `Morning Ritual` callout plate, two close-up clips hitting `MatteRejected("UNSTABLE")`, and raw Vision truncated past `360` tokens.
- **After (Pro Studio `v2_final`, `8.772s`, `-14.00 LUFS`)**:
  - Vision intake classified every distinct clip role (`c3` `[prep]` barista tamping -> `c2` `[process]` portafilter grounds -> `c0` `[climax]`/`c1` `[final_reveal]` cup reveals).
  - `0.00s`: Shot 1 (`c3`, `prep`, `fade_from_black`, `ramp_slow_center`) + `Cormorant Garamond` `kinetic_title` `"ARTISAN COFFEE"` (`"CRAFTED WITH PRECISION"`).
  - `2.10s`: `glass_card` `"SIGNATURE / Signature Roast"` in `bottom_right` clear corner.
  - `3.34s`: Shot 2 (`c2`, `process`, `light_sweep`, `ramp_slow_center`).
  - `4.60s`: `glass_card` `"DAILY / Daily Roised"` (`top_right`).
  - `6.37s–7.57s`: Shot 3 (`c0`, `climax`, `cross_dissolve`) -> Shot 4 (`c1`, `final_reveal`, `fade_from_black`) beneath diamond-monogram `end_card` `"LUXURY ARTISAN SPECIALTY CAFE"`.
  - Revision `v1 -> v2`: Qwen Critic identified overlay overlap/contrast issues and `v2` tightened copy (`"Served with warmth"` -> `"Signature Roast"`, `"Small batch"` -> `"Daily Roasted"`, `"Peak freshness"` -> `"Latte Pour"`).

### Benchmark B — Cinematic VFX
- **Before (V13 `job-b8d3fd2906b4afd2.mp4` / V14 `job-1f5fac0b1952fe82.mp4`)**: V13 rendered a single static take with a muddy radial `"POWER"` badge and `93.3%` silence; V14 improved audio (`-14.79 LUFS`) and beat split but repeated `"POWER"` + uniform subject rim glow softening over the left dark-iron kettlebell.
- **After (Pro Studio `v2_final`, `17.107s`, `-13.99 LUFS`, 14 engines executed)**:
  - `0.00s`: Left-offset `Syne` `kinetic_title` `"STRENGTH / IRON / LEAFRAY"` clear of center athlete; rhythmic percussion + `sub_impact` at `0.05s`.
  - `0.25s–16.81s`: Perspective `ground_telemetry` grid (`01M..09M`, `"TELEMETRY"`) warped onto the grass turf behind ankles; directional-only key-light rim wrap (eliminating V14/early-B white sticker halo).
  - `12.00s–14.66s`: Monumental behind-subject typography `"I R O N"` physically behind the athlete and both overhead kettlebells during lockout/squat control with subtle shadow (`t=13.88s` contact sheet verified).
  - `14.00s`: Pose-tracked `subject_callout` + diamond `<LEAF>` `end_card` (`14.81s–17.11s`) + Shot 2 `light_sweep` peak replay.

### Benchmark C — Dialogue Narrative
- **Before (V14 `job-f9ec86d44911503a.mp4`)**: Compressed the 53.93s paper-plane-vs-drone story into an `8.192s` highlight (`-19.62 LUFS`), losing most narrative context and skipping Candidate B refinement.
- **After (Pro Studio `v2_final`, `39.940s`, `-14.51 LUFS`, 12 engines executed)**:
  - Preserved all **9 narrative beats** chronologically (`0.0s–53.3s` source span mapped cleanly to `39.94s`), surgically removing `"Mic check 1-2"` (`17.92–19.20s`) and the duplicate `"test the wings and measure the balance"` retake (`10.64–13.33s`) while keeping `"5 second head start"`, `"drone forgot to charge"`, `"72%"`, `"499 rupees"`, and `"spare battery"` ending.
  - Synchronized Whisper word-level broadcast caption pill with amber/orange keyword emphasis (`"build"`, `"499"`), `chapter_badge` (`0.00s`), `emphasis_card` (`"Wing Balance"` at `14.20s`, `"Wait for it"` at `25.72s`), `infographic_panel` (`"5s Head Start"` at `19.82s`), J/L audio cuts (`+0.25s`/`+0.35s`), dialogue-ducked bed, and `opencv_lk_optical_flow` tracking.

---

## 4. Measured Execution Time, Peak Memory & Verification Results

| Metric | Benchmark A (Commercial) | Benchmark B (VFX) | Benchmark C (Dialogue) |
| :--- | ---: | ---: | ---: |
| **Total Workflow Wall Time** | `580.64 s` (`9m 41s`) | `1001.78 s` (`16m 42s`) | `1574.5 s` (`26m 15s`) |
| **Initial Render Time (`v1`)** | `62.30 s` (`8.77s` @ 24fps) | `357.72 s` (`17.11s` @ 24fps) | `598.31 s` (`39.93s` @ 30fps) |
| **Final Render Time (`v2`)** | `68.24 s` (`8.77s` @ 24fps) | `299.42 s` (`17.11s` @ 24fps) | `528.53 s` (`39.94s` @ 24fps) |
| **Qwen Vision Intake (Peak WS / Time)** | `3992.76 MiB` / `63.00 s` | `3991.21 MiB` / `25.38 s` | `3991.65 MiB` / `26.70 s` |
| **Qwen Text Director v1 (Peak WS / Time)** | `3335.31 MiB` / `189.53 s` | `3334.18 MiB` / `129.00 s` | `3335.09 MiB` / `186.63 s` |
| **Qwen Text Revision v2 (Peak WS / Time)** | `3334.01 MiB` / `51.58 s` | `3333.55 MiB` / `48.58 s` | `3334.16 MiB` / `50.25 s` |
| **Python Render Peak RSS (`v2`)** | `796.8 MB` | `482.5 MB` | `542.0 MB` |
| **Final Audio Loudness / True Peak** | `-14.00 LUFS` / `-2.44 dBTP` | `-13.99 LUFS` / `-2.28 dBTP` | `-14.51 LUFS` / `-1.45 dBTP` |
| **Temporal Flicker p90 / Black Frac** | `0.0289` / `0.0095` | `0.0045` / `0.0000` | `0.0019` / `0.0021` |

### Automated Checks Executed After Final Edit
- `tests/test_pro_studio.py`: **5 passed in 0.023s (`OK`)**
- `tests/test_v14_intelligence.py`, `test_v13_render.py`, `test_v13_qwen.py`, `test_v12_local.py`, `test_worker.py`: **42 run: 41 passed, 1 skipped (`Requires synthetic master`), 0 failed (`4.827s`)**
- `tests/test_mcp.py` (solo run): **26 run: 25 passed, 1 skipped (`Symlink unavailable (1314)`), 0 failed (`17.157s`)** (Note: in an earlier combined 6-module run `task-683`, `test_mcp.ProbeTests.test_timeout` hit a transient Windows `PermissionError [WinError 32]` temp cleanup lock, which passed cleanly on solo re-run)
- `pip check`: **No broken requirements found** in both `stage00c\.venv` and `ag02\py_env`.

---

## 5. Exact Remaining Creative & Runtime Limitations (Honestly Observed)

1. **Operator acceptance is NOT yet granted**: Qwen Vision Critic left `creative_ready: false` on all three `v2` reports (`vision_findings` persisted), and operator audiovisual review of the 6 MP4 deliverables is pending.
2. **CPU wall-time target (`~10 min` ceiling) exceeded on full-duration VFX & Dialogue double-passes**: Benchmark A finished inside budget (`580.64 s` / `9m 41s`), whereas two full 1080p renders + MediaPipe per-frame segmentation/flow + 4 Qwen CPU passes pushed Benchmark B to `1001.78 s` (`16m 42s`) and 39.94s Benchmark C to `1574.5 s` (`26m 15s`).
3. **Baked-in source titles vs. AI card repositioning (Benchmark C `v2`)**: Raw footage `race-6w7tzbee/raw.mp4` contains baked-in vector chapter headers (`"Head start"`, `"Wing lab"`) in the top-left corner and ground/sky text; in Benchmark C `v2`, Qwen Critic Revision moved `"Wing Balance"` `emphasis_card` from clear `bottom_right` (`v1`) to `top_left` (`v2`), overlapping the baked-in `"Head start"` title (`t=14.83s`). Additionally, Qwen kept Whisper artifacts `"rissing"` / `"raise"` in caption text and left `enable_segmentation`/`ground_plane` active on a 2D vector animation.
4. **Commercial `end_card` overlap & glass metric copy quirks (Benchmark A `v2`)**: In `composition_v2.json`, Qwen Critic Revision emitted minor typo `"Daily Roised"`, generic `"revision_rationale": "Briefly explain the fix strategy."`, and placed `Shot 3` + `Shot 4` (`6.37s–8.77s`) directly underneath the translucent dark `end_card` (`6.47s–8.77s`) instead of holding `1.5s–2.0s` of un-occluded finished latte hero reveal before fading into the brand card.
5. **Subject callout timing on Benchmark B (`v2`)**: Pose-tracked `subject_callout` fell in the brief `14.0s–14.66s` window right before the `14.81s` `end_card` rather than showcasing sustained wrist velocity tracking during the clean/jerk drive (`2.0s–5.5s`).

---

## 6. Official LEAFRAY Desktop Software Productions (2026-12-17)

All three productions below were created end-to-end inside the `LEAFRAY` Windows desktop application (`C:\Users\Arshit Anand\OneDrive\Desktop\LEAFRAY.lnk` -> `leafray_desktop` -> `desktop-serve` -> `worker_runner.py` -> `leafray_worker`), with SQLite provenance in `D:\LeafRayData\projects\leafray.sqlite3`, preserved `_initial.mp4` / `_final.mp4` / `_report.json` versions, and screen recordings under `D:\LeafRayData\demonstration\`:

| Production | Project ID & Final Job | Exported Master (`D:\LeafRayData\exports\`) | Screen Recording | Verified Specs & Metrics |
| :--- | :--- | :--- | :--- | :--- |
| **1. Commercial Ad** | `roast-craft-final` (`job-a20a1bcd301953b3`) | `leafray_01_commercial_final.mp4` (`8,573,747` bytes, SHA-256 `0af6a753...`) | `leafray_demo_01_commercial.mp4` (`1738.0 s`) | `1920x1080`, `24/1` fps, `13.952 s`, `-15.74 LUFS`, `-1.49 dBTP`, `0.0119` flicker, 9 engines, 0 objective issues (all 4 raw clips in craft sequence + opaque brand end card, improving on `benchmark_a_commercial_final.mp4`'s `8.772 s` / 2 clips / `0.0289` flicker) |
| **2. Cinematic VFX** | `kettlebell-vfx-cinema` (`job-dad5cc38762a717c`) | `leafray_02_vfx_final.mp4` (`13,466,015` bytes, SHA-256 `4abf60b8...`) | `leafray_demo_02_vfx.mp4` (`2577.0 s`) | `1920x1080`, `24/1` fps, `17.067 s`, `-14.32 LUFS`, `-3.79 dBTP`, `0.0026` flicker, 15 engines (`mediapipe_selfie_segmenter`, `perspective_homography_plane`, volumetric shafts, anamorphic streak, atmospheric particles) |
| **3. Dialogue Story** | `paper-plane-vs-drone-viii` (`job-00f16f681f8a384e`) | `leafray_03_dialogue_final.mp4` (`19,295,078` bytes, SHA-256 `3d538467...`) | `leafray_demo_03_dialogue.mp4` (`40.0 s` launch/review/AI direction/export/playback) | `1920x1080`, `30/1` fps, `39.915 s`, `-14.46 LUFS`, `-1.45 dBTP`, `0.0012` flicker, 12 engines, internal initial + Qwen critic + v2 revision executed inside LEAFRAY |

> [!NOTE]
> `leafray_demo_03_dialogue.mp4` records launching via `LEAFRAY.lnk`, opening the succeeded `Paper Plane vs Drone VIIi` job (`job-00f16f681f8a384e`), inspecting AI Creative Direction & Selected Capabilities, previewing, exporting `leafray_03_dialogue_final.mp4` via `Save Video Copy...`, and playing the exported master (`An earlier uninterrupted full-capture attempt was cut short by a Windows lock/antivirus dialog`).
