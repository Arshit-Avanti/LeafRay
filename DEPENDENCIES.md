# Dependency priorities

See [ENVIRONMENT.md](ENVIRONMENT.md) for observed versions and paths and [ARCHITECTURE.md](ARCHITECTURE.md) for alternatives.

| Priority | Dependencies | Stage and rationale |
| --- | --- | --- |
| Required now | Git, Python 3.12.10, FFmpeg/FFprobe 9.1 | Present. Use native Windows and the explicit 3.12 interpreter. Stdlib SQLite is the selected job store, with runtime checks in the core stage. |
| Required for selected desktop shell | Node.js/npm and WebView2, then Rust and Windows MSVC/C++ build prerequisites | Node, npm and WebView2 were verified in 00-A. Rust/MSVC installation is deferred until the desktop packaging gate. Confirm current supported toolchain. [Tauri Windows prerequisites](https://tauri.app/start/prerequisites/) |
| Required for the MCP adapter | Official MCP Python SDK 1.30.0, AnyIO 4.16.0, Pydantic 2.14.4 and JSON Schema validator 4.26.0 | Verified on Python 3.12.10 in the isolated Stage 00-C environment. Install from `requirements-mcp.txt`. Use stdlib unittest. [Official SDK release](https://pypi.org/project/mcp/1.30.0/) |
| Recommended for connectivity validation | Codex CLI and Antigravity CLI | Both client surfaces tested. See [AGENT_INTEGRATION.md](AGENT_INTEGRATION.md). |
| Recommended when captioning is implemented | One small local speech model such as whisper.cpp | Verify language coverage, memory, latency and licensed model provenance first. [whisper.cpp](https://github.com/ggml-org/whisper.cpp) |
| Optional | Gemini Developer API client, Google Antigravity SDK, Codex SDK, OpenVINO, pinned SVG renderer, Blender, Kdenlive/Shotcut, YouTube OAuth | Each requires a demonstrated use case and local or verified free operation. Keep the existing CapCut installation outside the runtime dependency chain. |
| Unnecessary for baseline | Proton VPN, Docker/WSL, Ollama, ComfyUI, AI Playground, DaVinci Resolve, database servers, paid models | Native tools cover initial rendering and validation. |

Use the installed FFmpeg locally. The build exposes libx264, so complete GPL/build, source and codec patent review before any redistribution. Verify executable hashes, sources, transitive dependencies, model and asset licenses. Review Rust/MSVC build requirements and any distributor terms before packaging. [FFmpeg legal](https://www.ffmpeg.org/legal.html)

## Estimated additional operating cost

The proposed single-laptop workflow is **₹0 in additional software and API fees** using the existing machine and installed tools. SQLite and local rendering need no subscription or cloud compute. Eligible free API requests and included agent quota also cost ₹0 when their exact route is verified. Storage, electricity and network usage are outside the software/API estimate. If a quota expires, an endpoint is chargeable or entitlement cannot be verified, LeafRay keeps the work local or pauses the optional feature.

## Assignment 03 footage analysis

**VERIFIED** Footage analysis uses the installed pinned FFmpeg/FFprobe 9.1, Python standard library, Pydantic and pywin32. `pip check` passed with the existing environment. OpenCV, ONNX Runtime, OpenVINO, PyTorch and MediaPipe were absent from that environment. Candidate models, licenses and the limits of the local evaluation are recorded in the [Assignment 03 report](ASSIGNMENT_03_REPORT.md).
