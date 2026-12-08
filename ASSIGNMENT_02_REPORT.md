# Assignment 02/33 — Timeline, compositing and keyframe engine

Baseline `f542117` · Windows 11 · Intel Core Ultra 5 125H · ₹0 additional spend.

## Implemented contracts

- **VERIFIED** Rendering pins the project timeline ID, revision and canonical SHA-256 in the enqueue transaction. The idempotency hash includes the pin. An implicit replay keeps the original pin, and changing the requested revision under the same key conflicts. Retries and restart recovery load the historical spec, verify its hash, and match staged publication metadata to the pin. For legacy unpinned jobs, already-validated artifacts can reconcile. Jobs that still need rendering require resubmission with a known revision. V4 adds proposal receipts without rewriting v1 specs or hashes.
- **VERIFIED** V2 tracks composite in ascending list order. Inside a track, later list entries are above earlier entries, including during overlap. Hidden tracks and muted clips or tracks retain their extent. Gaps expose the canvas background or silence. Sound clips mix on the 48 kHz stereo grid, with bounded gain and a peak limiter. Separate audio clips select source audio explicitly.
- **VERIFIED** Video source addresses are frame indices after resampling the oriented stream from its first decoded timestamp onto the composition's reduced rational frame grid. Video placement is in composition frames. Audio source and placement addresses are samples at 48 kHz. Clip intervals are half-open, and composition video and audio extents round up when converting grids.
- **VERIFIED** Visual order is oriented source → normalized source crop → aspect-preserving fit or fill (or explicit stretch) → uniform scale → clockwise rotation → multiply source alpha by opacity → position the box anchor in normalized canvas coordinates and composite. Transparent PNG pixels and fit padding reveal underlying layers. The final canvas is SDR H.264/AAC.
- **VERIFIED** Position, scale, rotation and opacity can animate simultaneously. Curves hold their endpoint values outside the keyed range. The outgoing key selects hold, linear, quadratic ease-in, quadratic ease-out or smoothstep ease-in-out. Duplicate or unsorted addresses are rejected. Rotation interpolates signed degrees directly, so authors can specify direction and multiple turns. Trim adjusts the animation clock with the source offset, split carries the clock into the second piece, and move changes placement independently.

## Local editing and AI interfaces

| Contract | Worker behavior |
| --- | --- |
| `PlanningContext` 1.0 | Reads an exact project timeline revision, current composition, user brief, independent niche and template inputs, audience and objective, platform, brand constraints, assets, optional time-coded evidence, capabilities and resource bounds. |
| `EditProposal` 1.0 | Binds a proposal ID, base revision and hash, provenance, rationale, evidence IDs and typed operations. Operations cover layer/track configuration, clip insertion or replacement, move, trim, split, removal and historical restore. |
| `EditValidation` 1.0 and application | Validation requires `project:read` and returns a candidate or a fixed diagnostic code and operation index where available. Apply requires `timeline:edit`, verifies permission and current revision transactionally, records an idempotency receipt, and returns the committed revision. Restore adds a revision with the selected historical contents. |

The CLI creates v2 timelines with `timeline-create --composition`. Use `--fps 30000 --fps-denominator 1001` for NTSC cadence. `timeline-validate-proposal` and `timeline-apply-proposal` accept the proposal JSON and an optional evidence JSON array and prompt for the grant token. `timeline-show --revision` and `render-timeline --revision` select historical revisions. The deterministic fixture demonstrates the same worker interface a future planner would use.

## Rendering and parity

V2 preview and final share the same original timestamps and frame rate. Cached v1 proxies are ineligible for v2 because they lack verified source-frame equivalence. Preview keeps the same normalized geometry at lower resolution. The fixture compares normalized colored-motion bounds within six preview pixels, verifies exact frame count and cadence, and checks A/V start sync within one frame. It samples source trim, inset crop and ordering, transparent pixels, motion onset, rotation, opacity and the split boundary, and verifies the overlapping audio raises signal energy.

The worker retains pinned FFmpeg, AppContainer containment, inherited handles, progress, cancellation, staged export and the existing 1,536 MiB Job Object cap. V2 preflights 16 distinct inputs, eight simultaneous visual clips, graph and Windows argument length, Full HD pixel count, 300 seconds of timeline duration and estimated memory. The estimate accounts for source decode surfaces, animation surfaces, and audio delay buffers. The OS limit remains authoritative. The existing wall and CPU timeouts still apply.

## Runtime evidence

**VERIFIED** Local synthetic benchmark with pinned codecs and the existing 1,536 MiB limit. The 42-frame animation uses three simultaneous visual layers, two overlapping audio branches and VFR input at a 30000/1001 composition rate. The 54-frame stress case composites six Full HD surfaces concurrently from one shared synthetic source. Elapsed time is the codec process interval.

| Output | Encoder | Elapsed | Peak Job RAM | Bytes | Local artifact under `D:\LeafRayData\temp\assignment02\demo-b0z14wye\projects\demo\outputs` |
| --- | --- | ---: | ---: | ---: | --- |
| Landscape preview 960×540 | QSV | 2.016 s | 238.2 MiB | 68,789 | `job-9c3154c231e94418.mp4` |
| Landscape 1920×1080 | QSV | 4.594 s | 307.3 MiB | 119,199 | `job-64ce3b9bd98de947.mp4` |
| Portrait preview 540×960 | QSV | 1.953 s | 231.5 MiB | 50,299 | `job-82258e241bdd5f96.mp4` |
| Portrait 1080×1920 | QSV | 4.578 s | 303.8 MiB | 78,829 | `job-b2623d5466526c08.mp4` |
| Landscape 1920×1080 | Controlled CPU fallback | 3.734 s | 318.2 MiB | 203,817 | `job-48a66dbae75bc169.mp4` |
| Six-layer stress 1920×1080 | Controlled CPU fallback | 3.047 s | 375.9 MiB | 13,914 | `job-1b5c3ec38c4fb98c.mp4` |

The CPU runs injected the first QSV failure and executed real sandboxed libx264 encodes. The six-layer estimate was 750.0 MiB and the measured peak left roughly 1,160 MiB under the cap. Segmentation remains deferred.

**VERIFIED** The deterministic local proposal exercised non-mutating validation, typed input rejection, scoped denial, application, replay and conflict, undo and revocation. The job tested restart recovery after it was claimed for revision 2 and the head changed to revision 3. The recovered preview and final both rendered revision 2 and recorded its hash. A separate local CLI smoke test exercised v2 create, validation, application and historical lookup. The Assignment 01 IPC failure reproduced at baseline and passed after closing the per-connection pipe instance directly so a pending response can drain.

**VERIFIED** A populated synthetic v3 database migrated to v4 with the exact v1 spec JSON and hash preserved. Replaying its legacy submission returned the existing job. Executing the unpinned job failed with `REVISION_CONFLICT` before rendering.

**VERIFIED** The final full suite ran 63 tests in 124.886 seconds. 62 passed, zero failed, and the existing symlink fixture skipped because Windows denied symlink creation with error 1314. `pip check` reported no broken requirements in the existing environment.

## Remaining limits and Assignment 03 handover

- **UNVERIFIED** V2 proxy timestamp/geometry equivalence for cached media and sustained throughput for long timelines or many simultaneous high-resolution decodes. Original-backed preview preserves the tested edit semantics.
- **MISSING** V2 implementations for legacy transition families, advanced effects, masks, captions, HDR and multichannel delivery. Existing v1 timelines continue through the v1 compiler. Brand rules in planning context are inputs for the future planning layer.
- Use the v2 local edit contract and exact revision identity for the next authorized phase. Capture time-coded evidence from local analysis, keep policy evaluation upstream of the compiler, and render only committed revisions. Set acceptance limits from measured workflows before expanding the render envelope.

## Changed files and checkpoint

- New worker modules `composition.py`, `composition_render.py` and `editing.py`.
- Worker integration in `__init__.py`, `cli.py`, `compiler.py`, `db.py`, `ipc.py`, `media_store.py`, `scheduler.py`, `security.py`, `tasks.py`, `timeline.py` and `worker.py`.
- Fixtures in `tests/test_assignment01.py` and `tests/test_assignment02.py`.
- Documentation in this report, `DATABASE_SCHEMA.md`, `DECISIONS.md`, `JOB_LIFECYCLE.md`, `KNOWN_ISSUES.md`, `PROGRESS.md`, `SECURITY.md`, `TESTING.md` and `WORKER_ARCHITECTURE.md`.

The validated local checkpoint is tagged `leafray-assignment-02`.
