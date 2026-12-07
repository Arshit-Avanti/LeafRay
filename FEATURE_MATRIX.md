# Feature matrix

| Capability | Baseline delivery | Optional or later | Evidence |
| --- | --- | --- | --- |
| Short prompt and 11 templates | Typed prompt and adaptive template policy | Provider-assisted creative direction | PROPOSED. All families specified in [TEMPLATE_SCHEMA.md](TEMPLATE_SCHEMA.md). |
| Professional video editing | Proxy preview, cuts, scaling, crop, grade, transitions, overlays, track and caption controls | Keyframe curves, advanced masking, movement tracking, HDR and complex composites | VERIFIED synthetic render primitives. PROPOSED manual tools, advanced effects and original CapCut-class breadth. |
| Motion graphics and audio | Versioned lower thirds, titles, sound mix and caption render | SVG animation, shaders and optional Blender shots | VERIFIED basic text, fade and audio mix. PROPOSED authoring and extensions. |
| Video and visual generation | Procedural sequences, typography, storyboard, approved media and original composites | Small local asset model and higher-demand video models only if feasible under hardware and cost limits | UNVERIFIED for learned local video generation. BLOCKED for paid-only generation. |
| Captions and scene understanding | Imported captions, local heuristics, optional small local transcription | Free Gemini interpretation of approved public/synthetic samples | VERIFIED synthetic caption burn-in. UNVERIFIED recognition accuracy and cloud model access. |
| Thumbnail and YouTube SEO | Candidate stills, typography and deterministic metadata draft | AI refinement within eligible quotas | PROPOSED. |
| Publishing and analytics | Verified local export and user approval for publishing | Explicit autopilot policy, OAuth, private upload testing and opt-in analytics | UNVERIFIED API project eligibility. No publishing implemented. |
| Hardware acceleration | QSV H.264 and CPU fallback | HEVC/AV1 profiles, additional decode matrices and OpenVINO | VERIFIED on one fixture for QSV encode/decode and CPU encode. |
| Codex and Antigravity | Isolated development and controlled agent tasks | Shared project tools backed by the worker | VERIFIED six-tool discovery in both clients, direct Codex invocation, live Antigravity Hydrogen six-tool invocation, and dual-client shared worker state over Named Pipe IPC. |
| MCP, plugins and controlled improvement | Six read-only MCP tools + optional Stage 00-D worker bridge | Project skills, packaging plugin and additional approved capability modules | VERIFIED local adapter, synthetic media probe, Stage 00-D SQLite worker, and 38 automated tests (37 passed, 1 skipped). App operates offline without external AI. |
