# Dependency priorities

Priorities describe the current local prototype path. Verified versions and locations are in [ENVIRONMENT.md](ENVIRONMENT.md).

| Priority | Dependencies | Use and status |
| --- | --- | --- |
| Essential | Git, FFmpeg, FFprobe, Python 3.12 and pip | Present. Repository, local render/probe, and a candidate scripting baseline. |
| Recommended | Codex app/CLI, Antigravity App/CLI, Node.js/npm | Present. Development and agent integration research. Node is available if the selected SDK or MCP implementation needs it. |
| Recommended | One small local speech-to-text engine such as whisper.cpp | Candidate for captions. Verify accuracy, latency and memory with a short fixture before adopting. |
| Optional | Gemini Developer API, Codex SDK, Google Antigravity Python SDK, future MCP implementation library | Add only after the use case, quotas and authentication route are validated. |
| Optional | OpenVINO and small quantized models | Compare CPU first, then Intel GPU/NPU if the chosen model and driver support it. |
| Optional | Kdenlive or Shotcut, Blender, CapCut, DaVinci Resolve | One editor suffices for manual QA if needed. Blender is a later candidate for motion graphics or rendering. CapCut is present. Keep proprietary features and licensing out of the core requirement. |
| Optional | Ollama, Intel AI Playground, ComfyUI | Defer until a measured need. Avoid large model downloads and concurrent inference on this host. |
| Optional | YouTube Data API and OAuth | Publishing extension. First validate current quota and verification requirements. |
| Unnecessary for the baseline | Proton VPN, Docker, WSL, Visual Studio/.NET toolchain, additional editors, paid models/services | Use native Windows tools for the first benchmark. PostgreSQL, cloud infrastructure and dedicated GPUs have no current requirement. |

Use [FFmpeg](https://ffmpeg.org/ffmpeg.html) with a software encode fallback. Recheck the license of the exact FFmpeg build and each model or asset before redistribution. Free editing alternatives include [Kdenlive](https://kdenlive.org/) and [Shotcut](https://shotcut.org/). Local inference references include [whisper.cpp](https://github.com/ggml-org/whisper.cpp) and [OpenVINO system requirements](https://docs.openvino.ai/2026/about-openvino/release-notes-openvino/system-requirements.html).
