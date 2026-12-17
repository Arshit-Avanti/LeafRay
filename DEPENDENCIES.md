# Dependency priorities

See [ENVIRONMENT.md](ENVIRONMENT.md) for observed versions and paths and [ARCHITECTURE.md](ARCHITECTURE.md) for alternatives.

| Priority | Dependencies | Stage and rationale |
| --- | --- | --- |
| Required now | Git, Python 3.12.10, FFmpeg/FFprobe 9.1 | Present. Use native Windows and the explicit 3.12 interpreter. Stdlib SQLite is the selected job store, with runtime checks in the core stage. |
| Required for selected desktop shell | Python 3.12.10, `PySide6-Essentials 6.12.1`, `PySide6-Addons 6.12.1`, `shiboken6 6.12.1`, Qt Multimedia | Verified at ₹0 cost in `D:\LeafRayData\temp\stage00c\.venv`. Tauri 2 deferred because Rust, MSVC C++ Build Tools, and Windows SDK are absent and `C:` free space is tight (`~13.89 GiB`). |
| Required for the MCP adapter | Official MCP Python SDK 1.30.0, AnyIO 4.16.0, Pydantic 2.14.4 and JSON Schema validator 4.26.0 | Verified on Python 3.12.10 in the isolated Stage 00-C environment. Install from `requirements-mcp.txt`. Use stdlib unittest. [Official SDK release](https://pypi.org/project/mcp/1.30.0/) |
| Recommended for connectivity validation | Codex CLI and Antigravity CLI | Both client surfaces tested. See [AGENT_INTEGRATION.md](AGENT_INTEGRATION.md). |
| Recommended when captioning is implemented | One small local speech model such as whisper.cpp | Verify language coverage, memory, latency and licensed model provenance first. [whisper.cpp](https://github.com/ggml-org/whisper.cpp) |
| Optional | Gemini Developer API client, Google Antigravity SDK, Codex SDK, OpenVINO, pinned SVG renderer, Blender, Kdenlive/Shotcut, YouTube OAuth | Each requires a demonstrated use case and local or verified free operation. Keep the existing CapCut installation outside the runtime dependency chain. |
| Unnecessary for baseline | Proton VPN, Docker/WSL, Ollama, ComfyUI, AI Playground, DaVinci Resolve, database servers, paid models | Native tools cover initial rendering and validation. |

Use the installed FFmpeg locally. The build exposes libx264, so complete GPL/build, source and codec patent review before any redistribution. Verify executable hashes, sources, transitive dependencies, model and asset licenses. Review Rust/MSVC build requirements and any distributor terms before packaging. [FFmpeg legal](https://www.ffmpeg.org/legal.html)

## Estimated additional operating cost

The proposed single-laptop workflow is **₹0 in additional software and API fees** using the existing machine and installed tools. SQLite and local rendering need no subscription or cloud compute. Eligible free API requests and included agent quota also cost ₹0 when their exact route is verified. Storage, electricity and network usage are outside the software/API estimate. If a quota expires, an endpoint is chargeable or entitlement cannot be verified, LeafRay keeps the work local or pauses the optional feature.

## Assignment 03 & 04 runtime dependencies

**VERIFIED** Footage analysis uses the installed pinned FFmpeg/FFprobe 9.1, Python standard library, Pydantic (`2.14.4`), and pywin32 (`312`). The desktop application adds `PySide6-Essentials 6.12.1`, `PySide6-Addons 6.12.1`, and `shiboken6 6.12.1` inside the isolated Stage 00-C virtual environment. `pip check` exited `0` (`No broken requirements found.`). OpenCV, ONNX Runtime, OpenVINO, PyTorch and MediaPipe remain absent from that environment. Candidate models, licenses and the limits of the local evaluation are recorded in the [Assignment 03 report](ASSIGNMENT_03_REPORT.md), and desktop measurements are recorded in the [Assignment 04 report](ASSIGNMENT_04_REPORT.md).

## Standalone V14 Studio

**VERIFIED** The desktop and its authenticated worker use the Stage 00-C environment. Studio subprocesses use `D:\LeafRayData\ag02\py_env\Scripts\python.exe` from the active checkout, with Python environment overrides and user site packages disabled. Install the direct Studio dependencies from [requirements-pro-studio.txt](requirements-pro-studio.txt) into AG02. MediaPipe 0.10.35 and the pinned matte DLL are installed there. Use a single OpenCV distribution in this environment. On an existing environment, stage the wheels before replacing `opencv-python` with the pinned `opencv-contrib-python` wheel because both provide `cv2`.

**VERIFIED** Studio imports OpenCV 5.1 and MediaPipe Tasks from AG02. **WARNING** AG02 `pip check` reports that PySceneDetect 0.7.4 declares the distribution name `opencv-python`. AG02 supplies `cv2` through the matching contrib wheel.

## CX-01 continuation runtime dependency manifest · 2026-12-09

| Runtime or asset | Pin and isolation | Worker evidence |
|---|---|---|
| FFmpeg and FFprobe | Gyan 9.1 full build, binary SHA-256 pins in decoder.py, AppContainer and Job Object | Integrated. Both portrait QSV and landscape libx264 technical fixtures with full decode. |
| libebur128 filter and resampling | Bundled in pinned FFmpeg, no separate installation | Integrated. Preview and master integrated loudness and true peak were measured. |
| libvpx-vp9 decoder | Bundled in pinned FFmpeg, activated for VP9 overlay sources | Integrated in V1 compositing. Transparent AG-02 footage tested at both aspect ratios. |
| Hald CLUT filter | Bundled in pinned FFmpeg, 16-bit Hald table passes via inherited fd | Integrated. Source transform version and hash in color_look.py. Matched Rec.709 tags checked on both exports. |
| AG-02 reviewed render and LUT | Commit 8c0435a. Individual byte pins in components.py and color_look.py | Integrated as local media or bounded data. Executable asset and browser integration is awaiting isolation evidence. |
| Antigravity CLI | Official 1.5.25, local binary pin in antigravity.py | Quota and ACP initialization verified. Operator nonce inference remains unverified. |
| AG-02 Python 3.12.10 and Node 24.22.3 | Separate D: environments with AG-02 lock manifest | Available for integration. Selected AG-02 rendered assets enter via the worker's existing media boundary. |

The worker retains its existing pinned environment. No shared environment modifications or local model downloads were needed. [Evidence and status](CX01_CONTINUATION.md)
