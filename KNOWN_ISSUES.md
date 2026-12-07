# Known issues and validation limits

| Status | Finding | Follow-up |
| --- | --- | --- |
| VERIFIED | Limited free C: storage and 16 GiB shared RAM. C: and D: share one NVMe drive. The source lives in OneDrive. | Recheck the local D: root and verify proposed limits with realistic jobs. See [ARCHITECTURE.md](ARCHITECTURE.md). |
| UNVERIFIED | Future sync or redirection of D:\LeafRayData and independent backup availability. | Revalidate resolved path at creation. Use separately approved backup media if available. |
| UNVERIFIED | GPU utilization, client/player interoperability, real VFR/4K/HDR output, long-run quality, speed and resource usage. | Expand the one-fixture evidence with repeated authorized tests. See [BENCHMARKS.md](BENCHMARKS.md). |
| UNVERIFIED | OpenVINO/NPU and compact model quality, memory, licensing and throughput. | Validate real model execution before adopting. |
| UNVERIFIED | Antigravity live inference under included quota, Codex/Antigravity MCP tool execution, plugin isolation and Gemini project billing and allowance. | Check supported zero-cost routes and isolated client configuration in [PLANS.md](PLANS.md). |
| UNVERIFIED | Tauri packaging, preview playback and CPU/FFmpeg graph performance on realistic projects. | Use measured gates before expanding the UI or shipping. |
| UNVERIFIED | YouTube OAuth, account quotas, audit restrictions and recovery against actual upload endpoints. | First validate mocked resume and reconciliation. Any live upload requires separate explicit authorization. |
| BLOCKED | Private media through the unpaid Gemini path and paid-only inference or generation. | Preserve a local workflow. |
| BLOCKED | Redistribution of the installed FFmpeg build is pending license and codec review. | Review actual build options, distribution model and grants first. |
