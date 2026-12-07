# Known issues and validation limits

| Status | Finding | Follow-up |
| --- | --- | --- |
| BLOCKED | Critical production media isolation gap. Worker media paths are fixture-only and IPC media submission is closed. | Establish approved immutable imports, local-only storage, handle-safe publication and decoder containment. [Foundation audit](FOUNDATION_AUDIT.md) |
| VERIFIED | Named Pipe identity and I/O deadlines, and durable reconciliation of an artifact with its job result, have gaps. | Bound IPC lifecycle, authenticate the worker endpoint and verify return to a consistent state after a real process crash. [Foundation audit](FOUNDATION_AUDIT.md) |
| UNVERIFIED | Stage 00-D worker QSV render with forced CPU fallback and measured A/V sync. Prior hardware benchmark ran outside the worker. | Verify one worker-owned synthetic QSV and CPU fallback run before Stage 01. |
| VERIFIED | Limited free C: storage and 16 GiB shared RAM. C: and D: share one NVMe drive. The source lives in OneDrive. | Recheck the local D: root and verify proposed limits with realistic jobs. See [ARCHITECTURE.md](ARCHITECTURE.md). |
| UNVERIFIED | Future sync or redirection of D:\LeafRayData and independent backup availability. | Stage 00-C validated the root at setup. Recheck before confidential use and use separately approved backup media if available. |
| UNVERIFIED | GPU utilization, client/player interoperability, real VFR/4K/HDR output, long-run quality, speed and resource usage. | Expand the one-fixture evidence with repeated authorized tests. See [BENCHMARKS.md](BENCHMARKS.md). |
| UNVERIFIED | OpenVINO/NPU and compact model quality, memory, licensing and throughput. | Validate real model execution before adopting. |
| VERIFIED | Normal Antigravity desktop session refreshed `%USERPROFILE%\.gemini\antigravity\mcp\leafray\` with all six schemas and invoked all six read-only tools live (including `leafray_echo` with `LEAFRAY-HYDROGEN-002` and `leafray_capabilities`). | Handover validation complete. See [AGENT_INTEGRATION.md](AGENT_INTEGRATION.md). |
| UNVERIFIED | Isolated headless `agy` CLI prompt turn with explicit credit-fallback exclusion, model-selected Codex tool calls, and Gemini project billing and allowance. | Keep cloud workflows optional. See [PLANS.md](PLANS.md). |
| UNVERIFIED | Live model-selected activation of `.agents/skills/*` in fresh Codex and Antigravity sessions (static structure, frontmatter, references, and 16-case eval fixture verified without consuming Codex quota). | Run the reproducible future activation test in [SKILLS_REGISTRY.md](SKILLS_REGISTRY.md) when authorized. |
| UNVERIFIED | The host denied symbolic-link creation in the test process (`WinError 1314`). | Repeat the symlink case in an authorized symlink-capable environment without altering host Windows security policy. Junction and hard-link rejections passed on this host. |
| UNVERIFIED | Tauri packaging, preview playback and CPU/FFmpeg graph performance on realistic projects. | Use measured gates before expanding the UI or shipping. |
| UNVERIFIED | YouTube OAuth, account quotas, audit restrictions and recovery against actual upload endpoints. | First validate mocked resume and reconciliation. Any live upload requires separate explicit authorization. |
| BLOCKED | Private media through the unpaid Gemini path and paid-only inference or generation. | Preserve a local workflow. |
| BLOCKED | Redistribution of the installed FFmpeg build is pending license and codec review. | Review actual build options, distribution model and grants first. |
