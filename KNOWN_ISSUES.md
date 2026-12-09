# Known issues and validation limits

- **UNVERIFIED** Current v1 proxies have no validated source-frame map for v2. V2 preview uses originals, with potentially higher decode cost. Parity is verified on the synthetic rational-rate VFR fixture only.
- **UNVERIFIED** Sustained long-form, multiple simultaneous high-resolution source decodes, and animated canvases beyond the documented resource envelope. V2 delivers SDR H.264/AAC and applies graph, memory, and duration limits. See [Assignment 02](ASSIGNMENT_02_REPORT.md).

| Status | Finding | Follow-up |
| --- | --- | --- |
| VERIFIED | Stage 00-R & Assignment 01/33 multi-clip video engine passed 60 tests (59 passed, 1 skipped `test_symlink`), `pip check` exited 0, with QSV/CPU 1080p renders, 540p proxies, and crash-safe publication verified. Media submission over MCP/IPC remains closed by policy. | Ready for Assignment 02/33 when explicitly authorized. See [ASSIGNMENT_01_REPORT.md](ASSIGNMENT_01_REPORT.md). |
| UNVERIFIED | Sustained multi-minute 4K multi-stream saturation, long-clip audio drift over 30-minute exports, and consumer media player compatibility outside FFprobe/FFmpeg inspection. | Add extended duration/4K soak benchmarks when needed. |
| VERIFIED | Limited free C: storage and 16 GiB shared RAM. C: and D: share one NVMe drive. The source lives in OneDrive. | Recheck the local D: root and verify proposed limits with realistic jobs. See [ARCHITECTURE.md](ARCHITECTURE.md). |
| UNVERIFIED | Future sync or redirection of D:\LeafRayData and independent backup availability. | Stage 00-C validated the root at setup. Recheck before confidential use and use separately approved backup media if available. |
| UNVERIFIED | GPU utilization, client/player interoperability, real VFR/4K/HDR output, long-run quality, speed and resource usage. | Expand the one-fixture evidence with repeated authorized tests. See [BENCHMARKS.md](BENCHMARKS.md). |
| UNVERIFIED | OpenVINO/NPU and compact model quality, memory, licensing and throughput. | Validate real model execution before adopting. |
| VERIFIED | Normal Antigravity desktop session refreshed `%USERPROFILE%\.gemini\antigravity\mcp\leafray\` with all six schemas and invoked all six read-only tools live (including `leafray_echo` with `LEAFRAY-HYDROGEN-002` and `leafray_capabilities`). | Handover validation complete. See [AGENT_INTEGRATION.md](AGENT_INTEGRATION.md). |
| UNVERIFIED | Isolated headless `agy` CLI prompt turn with explicit credit-fallback exclusion, model-selected Codex tool calls, and Gemini project billing and allowance. | Keep cloud workflows optional. See [PLANS.md](PLANS.md). |
| UNVERIFIED | Live model-selected activation of `.agents/skills/*` in fresh Codex and Antigravity sessions (static structure, frontmatter, references, and 16-case eval fixture verified without consuming Codex quota). | Run the reproducible future activation test in [SKILLS_REGISTRY.md](SKILLS_REGISTRY.md) when authorized. |
| UNVERIFIED | The host denied symbolic-link creation in the test process (`WinError 1314`). | Repeat the symlink case in an authorized symlink-capable environment without altering host Windows security policy. Junction and hard-link rejections passed on this host. |
| VERIFIED | Tauri 2 + React + TypeScript desktop packaging & MSVC toolchain unavailable on host without major C: disk installs (`rustc`/`cargo`/MSVC/Windows SDK missing, `C:` ~13.89 GiB free). Switched to documented PySide6 6.12.1 desktop shell (`1.69 s` launch, `167.2 MiB` idle UI + `4.2 MiB` worker WS, `19.49 ms` p50 `QVideoSink` seek). | Revisit Tauri or PyInstaller/briefcase redistribution only when dedicated packaging headroom exists. |
| UNVERIFIED | YouTube OAuth, account quotas, audit restrictions and recovery against actual upload endpoints. | First validate mocked resume and reconciliation. Any live upload requires separate explicit authorization. |
| BLOCKED | Private media through the unpaid Gemini path and paid-only inference or generation. | Preserve a local workflow. |
| BLOCKED | Redistribution of the installed FFmpeg build is pending license and codec review. | Review actual build options, distribution model and grants first. |

| Assignment 03 & 04 limits | See below | Record semantic AI & desktop packaging boundaries explicitly. |

## Assignment 03 footage analysis

- **MISSING** Production person, face-region, object, framing scale and speech-like classification models. The default path reports unavailable capabilities. [Model evaluation](ASSIGNMENT_03_REPORT.md#model-availability-and-licensing)
- **UNVERIFIED** Natural-footage precision for cuts, dissolves, scene grouping, duplicate detection, quality flags and rhythmic activity. Synthetic accuracy applies to the annotated fixtures only.
- **VERIFIED scope limit** Scene and duplicate relationships are local to a window of up to 120 seconds. Analysis measures video and the first audio stream. Context-dependent classifications should remain review evidence. [Assignment 03 report](ASSIGNMENT_03_REPORT.md)

## Assignment 04 desktop shell

- **VERIFIED boundary** Windows Qt desktop app requires explicit media-handle release (`VideoPreviewPlayer.release_handles()` detaching `QVideoSink`/`QAudioOutput` + `QUrl()`) on shutdown to prevent `WinError 32` cleanup locks; wired cleanly into `MainWindow.closeEvent`.
- **UNVERIFIED** Long-duration >1080p consumer footage drag-and-drop stress testing, standalone signed `.exe` installer packaging, and AG-02 autonomous creative AI / generative / YouTube OAuth execution (honestly marked `Planned (Codex)` / `Unavailable` until AG-02). [Assignment 04 report](ASSIGNMENT_04_REPORT.md)
