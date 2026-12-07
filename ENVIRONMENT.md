# Environment inventory

Audited 2026-12-07 in `%USERPROFILE%\OneDrive\Desktop\LeafRay`. **VERIFIED** means locally observed or supported by linked official documentation, as indicated. **UNVERIFIED** means reported or still awaiting a test. **MISSING** means no match in the relevant targeted checks. **BLOCKED** marks an explicit policy constraint.

## Hardware and storage

| Status | Item | Finding |
| --- | --- | --- |
| VERIFIED | Host and OS | Acer Aspire AG14-71M. Windows 11 Home Single Language 26H2 x64, build 26300.10075 as reported by Windows. |
| VERIFIED | CPU | Intel Core Ultra 5 125H, x86-64, 14 cores and 18 threads. Intel specifies AVX2, up to 4.5 GHz turbo and Quick Sync Video. [Intel product specifications](https://www.intel.com/content/www/us/en/products/sku/236848/intel-core-ultra-5-processor-125h-18m-cache-up-to-4-50-ghz/specifications.html) |
| VERIFIED | GPU | One present display adapter, Intel(R) Graphics, status OK. Integrated Intel media engine. No dedicated GPU surfaced in Windows. Intel driver 32.0.101.8331, dated 2025-11-26. |
| VERIFIED | NPU | Intel(R) AI Boost, present and OK, PnP class ComputeAccelerator. Intel driver 32.0.100.2820, dated 2024-08-23. |
| VERIFIED | RAM | 16 GiB physically installed, 15.58 GiB visible to Windows, approximately 3.14 GiB physically free during the audit. |
| VERIFIED | SSD | Healthy Phison M8512GV7ECS-E152 NVMe SSD, 512.11 GB decimal. Windows maps both volumes to disk 0. C: 231.28 GiB usable, 18.85 GiB free. D: 244.14 GiB usable, 242.89 GiB free. |
| UNVERIFIED | Virtualization | The CPU CIM flag reported firmware virtualization disabled. No BIOS, hypervisor or WSL runtime validation was performed. |

### Hardware acceleration

- **VERIFIED** FFmpeg 9.1 completed 30-frame, 640×360, 30 fps synthetic encodes to the null muxer with `h264_qsv`, `hevc_qsv`, `av1_qsv`, and software `libx264`, all exit 0. The input was `testsrc2`, with `format=nv12` before each encoder. D3D11VA device initialization also completed with exit 0.
- **VERIFIED** The build advertises QSV, DXVA2, D3D11VA, D3D12VA, Vulkan, OpenCL, CUDA, VAAPI and AMF. This is build capability. The tested runtime paths were QSV encode and D3D11VA device initialization. [FFmpeg CLI documentation](https://ffmpeg.org/ffmpeg.html)
- **UNVERIFIED** Hardware decode, QSV filters, output playback/quality, real-world throughput, 4K/10-bit workloads, and NPU inference. Confirm model compilation and driver compatibility before relying on the NPU. [OpenVINO Intel NPU configuration](https://docs.openvino.ai/2026/get-started/install-openvino/configurations/configurations-intel-npu.html)

## Installed software

Paths use Windows environment variables for portability. CLI versions were read directly, while GUI paths and versions were cross-checked with package, registry, start-menu or file metadata.

| Status | Software | Version and location |
| --- | --- | --- |
| VERIFIED | Codex desktop | 26.1201.5006.0, WindowsApps package `OpenAI.Codex_26.1201.5006.0_x64__2p2nqsd0c76g0` under `%ProgramFiles%\WindowsApps`. Bundled primary runtime 26.1205.1369.0. |
| VERIFIED | Codex CLI | 0.146.0, `%LOCALAPPDATA%\Programs\OpenAI\Codex\bin\codex.exe`. |
| VERIFIED | Google Antigravity desktop | 2.38.0, `%LOCALAPPDATA%\Programs\antigravity\Antigravity.exe`. |
| VERIFIED | Antigravity CLI | 1.5.23, `%LOCALAPPDATA%\agy\bin\agy.exe`. CLI command is `agy`. |
| VERIFIED | Python and pip | Python 3.12.10 on PATH at `%LOCALAPPDATA%\Programs\Python\Python312\python.exe`, with pip 25.0.1. The launcher at `%LOCALAPPDATA%\Programs\Python\Launcher\py.exe` defaults to registered Python 3.14.6 at `%LOCALAPPDATA%\Programs\Python\Python314\python.exe`. Use an explicit interpreter when creating future environments. |
| VERIFIED | Node.js and npm | Node.js 24.22.3 and npm 11.19.1 under `%ProgramFiles%\nodejs`. npm was checked via `npm.cmd`. |
| VERIFIED | Git | 2.55.0.windows.3, `%ProgramFiles%\Git\cmd\git.exe`. |
| VERIFIED | FFmpeg and FFprobe | Both 9.1 Gyan full build, `%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin`. |
| VERIFIED | CapCut | Registered 9.9.0.4252, with binary at `%LOCALAPPDATA%\CapCut\Apps\9.9.0.4252\CapCut.exe`. Licensing and export behavior untested. |
| VERIFIED | Proton VPN | 5.1.10, `%ProgramFiles%\Proton\VPN\ProtonVPN.Launcher.exe`. |
| VERIFIED | Other tools and runtimes | PowerShell 7.7.0 from Codex primary runtime, WinGet exposed through App Installer 1.29.380.0, GitHub CLI 2.96.0 under `%ProgramFiles%\GitHub CLI`, WebView2 158.0.4370.61 under `%ProgramFiles(x86)%\Microsoft\EdgeWebView\Application`, and system `wsl.exe` present with distro/runtime status unverified. NumPy 2.5.2 and opencv-python 5.1.0.95 detected in Python 3.12. |
| MISSING | Editors and AI tools | Kdenlive, Shotcut, Blender, DaVinci Resolve, Intel OpenVINO, Ollama, Intel AI Playground, ComfyUI. No match in applicable PATH, registry, AppX, Start menu, common application locations or Python 3.12 package checks. |
| MISSING | Other tooling | Docker, a standalone .NET CLI, and VS Code were not detected in the checked PATH and standard locations. No Visual Studio/C++ toolchain surfaced in the targeted checks. The Google Antigravity Python SDK package was absent from Python 3.12. |

Arbitrary portable binaries, alternate Python environments and embedded runtimes were outside the targeted inventory. See [dependency priorities](DEPENDENCIES.md).

## Codex integration

- **VERIFIED** `codex login status` identified ChatGPT authentication. The user reports Plus. CLI model invocation, remaining allowance and SDK execution are **UNVERIFIED**.
- **VERIFIED** `~/.codex/config.toml` exists. `codex mcp list --json` showed `cua_repl` and `node_repl` enabled and `codex_app` disabled, all as stdio registrations in that CLI output. Desktop chat tools have a separate inventory and permissions. LeafRay had no project MCP config.
- **VERIFIED** Fifteen Codex plugin IDs were explicitly enabled in local configuration. Bundled: browser, chrome, codex-app-tools, computer-use, plan, unified-computer-use, visualize. Primary runtime: documents, pdf, presentations, spreadsheets, template-creator. Curated: google-calendar, slack, vercel. The cache also contained 10 curated-remote directories, including GitHub, OpenAI Developers, Pages, Sites, Work Pets and Cloud Environment. Cache presence and configuration flags do not prove connector sign-in. Runtime tools exposed in this chat included GitHub, OpenAI Platform, Context7 and Sites.
- **VERIFIED** Six system skills and 1,834 first-level skill folders with `SKILL.md` were found in `~/.codex/skills/.system` and `~/.agents/skills` respectively. Relevant examples include openai-docs, imagegen, architecture, audio-transcriber and backend-security-coder. No LeafRay-specific skill existed.
- **VERIFIED** OpenAI documents local stdio and Streamable HTTP MCP, plugins, `codex exec --json`, the TypeScript SDK, and the App Server for client integration. Installed CLI help exposes JSON, sandbox, output-schema and ephemeral execution flags. Projects must satisfy Codex trust requirements to load project-defined MCP configurations. Existing ChatGPT authentication is the candidate path for development tests under included usage. OpenAI Platform API billing is separate. [MCP](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) · [Plugins](https://learn.chatgpt.com/docs/plugins) · [Non-interactive CLI](https://learn.chatgpt.com/docs/non-interactive-mode) · [SDK](https://learn.chatgpt.com/docs/codex-sdk) · [App Server](https://learn.chatgpt.com/docs/app-server) · [Authentication](https://learn.chatgpt.com/docs/auth)

## Antigravity integration

- **VERIFIED** `agy usage --json` succeeded, returned quota data and mentioned Hydrogen. This verifies the CLI account-quota surface. A live Hydrogen agent run and desktop sign-in were **UNVERIFIED**. No new login was indicated by the CLI check.
- **VERIFIED** `~/.gemini/config/mcp_config.json` exists. `agy mcp list` recognized nine entries. Stdio: figma, mobbin-local, playwright, rea. HTTP-configured: mcpproxy, mobbin, motion, motion-plus, stitch. Values and endpoints were withheld. Transport classification came from config fields. Server health and authentication are **UNVERIFIED**. There is no LeafRay `.agents/mcp_config.json`.
- **VERIFIED** `agy plugins list` reported 30 enabled entries: android-cli-plugin, anthropics-skills, auth0, canva, chemistry, chrome-devtools-plugin, cloudflare, data-agent-kit-plugin, egm, figma, firebase, flutter, gdrive, gemini-api, genomics, gmail, google-antigravity-sdk, google_maps_platform, harness-antigravity, invideo, mobbin, modern-web-guidance-plugin, motion, science-overview, scientific-literature, semrush, structural-biology, supabase, ui-ux-pro-max and vercel-plugin. Provider authentication and free feature availability remain **UNVERIFIED**.
- **VERIFIED** One shared skill directory with a manifest exists in `~/.gemini/config/skills` and 17 in the additional CLI discovery path `~/.gemini/skills`, including design and Three.js skills. Plugins can contribute further skills and tools. [Antigravity skills](https://antigravity.google/docs/skills/) · [Plugins](https://antigravity.google/docs/cli/plugins/)
- **VERIFIED** Installed CLI exposes headless `agy -p` with JSON/stream-JSON, ACP stdio, MCP management, sandbox and execution mode flags. Google documents shared global and workspace MCP config, local stdio and Streamable HTTP. Google supports headless integration through the unmodified harness. Raw model proxying, credential reuse outside the official runtime and entitlement pooling are outside Google's supported use. The separate Python SDK uses its documented API-key, Cloud ADC, or offline local-model paths. [Headless mode](https://antigravity.google/docs/cli/headless/) · [MCP](https://antigravity.google/docs/mcp/) · [Usage terms FAQ](https://antigravity.google/docs/faq/) · [SDK authentication](https://antigravity.google/docs/sdk/authentication/)

## Gemini and shared integration feasibility

- **VERIFIED** Google documents free-tier availability for selected Gemini models, video understanding on supported models, and account-specific active rate limits in AI Studio. Verify the exact model and input/output pricing together. The pricing page lists Veo on the paid tier. [Pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) · [Video understanding](https://ai.google.dev/gemini-api/docs/video-understanding)
- **UNVERIFIED** The actual Gemini Developer API project, billing state, model access and quotas. No Gemini inference or media upload was performed. The user should check these in AI Studio before any test. Retain the local path when a model or quota is unavailable.
- **UNVERIFIED** A shared local MCP implementation is protocol-compatible on paper. Runtime discovery, permissions and tool invocation in both clients are Stage 00-B tests. No server was added or started.
- **BLOCKED** Paid API calls, paid generative video, and private footage on the unpaid Gemini path are outside the project constraints. [Zero-cost policy](ZERO_COST_POLICY.md) · [Security and privacy](SECURITY.md)
