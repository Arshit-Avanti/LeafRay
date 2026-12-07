# Architecture decisions

Stage 00-A findings remain recorded in [ENVIRONMENT.md](ENVIRONMENT.md). Stage 00-B measures the local pipeline in [BENCHMARKS.md](BENCHMARKS.md) and advances the following decisions.

| Decision | Status and rationale | Deferred option and revisit trigger |
| --- | --- | --- |
| Local checkpoint | VERIFIED commit `39dc430` on `main` contains the nine Stage 00-A documents and tested ignore rules. | No remote needed for this stage. |
| FFmpeg renderer and LeafRay timeline | PROPOSED. Direct FFmpeg builds on the measured Windows/QSV paths. A project-owned timeline supports validation, manual revision history and multiple render adapters. | Revisit MLT when preview parity or timeline playback cannot meet measured needs. Defer GStreamer until live capture or streaming. Use bespoke shaders only after profiling. |
| QSV H.264 and CPU fallback | VERIFIED fixture paths. PROPOSED H.264/AAC delivery default for broad compatibility. | Promote optional HEVC/AV1 after playback and compatibility coverage, and add OpenVINO only after a model/driver test. |
| Tauri UI, Python worker and local SQLite | PROPOSED. CLI-first core gives a testable worker and zero network dependency. React supports the progressive editor UI. SQLite permits a single durable writer. | Revisit PySide6 if Tauri fails packaging, memory or seek gate. Defer external queues and DB servers until local capacity is exhausted by a real use case. |
| Local data root | VERIFIED proposed path outside currently discovered OneDrive configuration. PROPOSED adopt D:\LeafRayData on approval and keep the present checkout until an authorized move. | Recheck resolved path and sync policy on setup. Move source to a clean local checkout later for build reliability and privacy. |
| Provider routing and agent isolation | PROPOSED deterministic/local defaults, verified free-tier opt-in and supported harness usage. | Reject paid and unverified fallback routes. Revisit broader model use once actual limits, licenses and performance are measured. |
| Shared stdio MCP | PROPOSED one adapter implementation and one state-owning worker. | A persistent HTTP service or plugin packaging requires a measured distribution or lifecycle benefit. |
| Publish policy | PROPOSED explicit manual approval or scoped, revocable prior consent. | Only enable after OAuth, quota, upload recovery and duplicate protection are proven. |

Open questions and owners are in [KNOWN_ISSUES.md](KNOWN_ISSUES.md). Test order and acceptance gates are in [PLANS.md](PLANS.md).
