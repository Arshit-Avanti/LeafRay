# LEAFRAY V14 — Qwen3.5-4B Local Creative Director Qualification

Date: 2026-12-14 · Branch: `leafray-v14`

## 1. Verified Local Model Inventory (`D:\LeafRayData\models`)

| Artifact | Size (bytes) | SHA-256 | License | Role |
| --- | ---: | --- | --- | --- |
| `Qwen3.5-4B-Q4_K-U.gguf` | 2,740,912,800 | `7cbf259fe3ea8685721dd90f17ff57211c4f61cfbbac28a334e5ea4e5927124e` | `apache-2.0` (`qwen35`, file_type=17) | Central Creative Director (`llama-completion.exe` CPU b13171) |
| `mmproj-Qwen3.5-4B-F16.gguf` | 672,423,488 | `659b59dd44b73b1cd34af6cc424669484b06dc80f4340adf8ea84ad776eef813` | `apache-2.0` (`bartowski` F16 projector) | Multimodal Footage Analyst & Vision Critic (`llama-mtmd-cli.exe` CPU b13171) |
| `ggml-small-q5_1.bin` | 190,085,487 | `ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb` | MIT (`whisper.cpp`) | Speech Recognition (`whisper-cli.exe`) |
| `selfie_segmenter_landscape.tflite` | 250,177 | `490e9ea734313e0de10fa0cd9e3c6133e36ea4db2b7a49bde9ef019f72796b8e` | Apache-2.0 (`MediaPipe`) | Human Segmentation & Matte Compositing (AppContainer `PY_ENV_PYTHON`) |
| `selfie_multiclass_256x256.tflite` | 16,371,837 | `c6748b1253a99067ef71f7e26ca71096cd4f9baefa8f101900ea23016507e0e0` | Apache-2.0 (`MediaPipe`) | Discovered on disk; retained unused by current landscape matte wrapper |

Runtime archives verified in `D:\LeafRayData\temp\v12`:
- `llama.zip` (`b13171` CPU, sha256 `5d91f747a77f5418ba825ec7f6b7a51c31fdbada720a51ad6ba3c3982525fbef`)
- `whisper.zip` (sha256 `ecca07b277d943e9b9f4712856a144b857271a6b333104e511e1988e80db582b`)
- `llama-vulkan.zip` (`b13171` Vulkan, sha256 `71436f810fce3195ce5f90603184cc14da31f5401c60d1624ef8c723ff74a0cd`, extracted to `D:\LeafRayData\temp\v12\llama-vulkan`)

## 2. CPU vs Vulkan Qualification (Host: Windows 11, 15,955 MiB Physical RAM, Intel Graphics)

- **VERIFIED CPU (`-ngl 0 -t 6 -tb 8 -b 512 -ub 256 --offline`) — SELECTED**:
  - Synthetic text JSON: `12.94 s`, `5.09` prompt t/s, `6.04` gen t/s, `3267.5 MiB` peak WS, `1205.5 MiB` peak commit.
  - Synthetic vision JSON: `24.30 s`, `3942.4 MiB` peak WS, `2036.5 MiB` peak commit.
  - Real 6-panel `moving_human_001.webm` contact sheet (`--image-max-tokens 512`): `43.17 s`, `4052.3 MiB` peak WS, `2130.3 MiB` peak commit, `726.2 MiB` min avail phys RAM; identified athlete, red shorts, overhead kettlebell phase, daylight lighting, and `bottom_right` clear space.
  - Real 4-beat creative direction (`-c 4096`): `65.73 s`, `36.86` prompt t/s, `7.13` gen t/s, `3351.7 MiB` peak WS, `1275.8 MiB` peak commit, `600.4 MiB` min avail phys RAM.
- **REJECTED Vulkan (`-ngl 99` on shared-RAM Intel Graphics)**:
  - Synthetic text JSON: `41.42 s`, `1.25` prompt t/s, `1.35` gen t/s, `4086.0 MiB` commit, `9.1 MiB` min avail phys RAM.
  - Synthetic vision: timed out past `120 s` (cancelled). Production runtime (`leafray_worker/production_runtime.py`) continues to deny `llama-vulkan`.

## 3. Memory & Security Remediation

- Added `available_commit_bytes()` in [leafray_worker/resources.py](leafray_worker/resources.py) and sequential `llama_4b` (`4608 MiB` commit / `768 MiB` phys floor) and `llama_4b_vision` (`5632 MiB` commit / `768 MiB` phys floor) slots in [leafray_stack/autonomous/local_inference.py](leafray_stack/autonomous/local_inference.py).
- Preserved legacy `_slot("llama")` (`8192 MiB`) and `qualify_v13_qwen` gates so `tests/test_v12_local.py` and `tests/test_v13_qwen.py` remain strictly intact.
- `record_inference_launch` in [leafray_worker/production_runtime.py](leafray_worker/production_runtime.py) now admits `llama/llama-completion.exe` alongside `llama-mtmd-cli.exe` while retaining `endpoints: {}, denied: 0` during Studio execution.
- Removed hardcoded offline fallback substitution in `run_autonomous_production` when `allow_local_qwen=True` so leader failures raise `WorkerFailure.RESOURCE_BLOCKED` / `TASK_FAILED` instead of silently substituting deterministic templates.
