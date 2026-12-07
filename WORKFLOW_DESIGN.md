# Durable production workflow

**PROPOSED** A SQLite queue and idempotent stages. One production job advances by validated artifacts identified by content hash and versioned inputs. Edits create a new revision and invalidate its dependent stages only. The heavy-job lease is singular on this machine. UI progress comes from persisted stage events.

| Steps | Execution | Checkpoint and recovery |
| --- | --- | --- |
| 1. Prompt and template interpretation | Normalize brief, template and allowed overrides. | Save job intent and template revision. Ask for a choice when requirements conflict. |
| 2. Media validation | Resolve user-approved inputs, record hashes, check codecs, timestamps, dimensions and duration. | Save manifest and verification results. Unavailable or unreadable files pause the job. |
| 3. Media analysis | Probe keyframes, scene candidates, loudness, silence and proxies. | Cache analysis per media hash and analyzer version. |
| 4. Transcription and scene understanding | Build timed evidence from imported captions, local transcription and content analysis. | Save timed segments and confidence. Manual captions can replace unavailable inference. |
| 5. Creative planning | Produce ranked beats and evidence-linked shot choices. | Persist schema-checked plan. Use deterministic template fallback on provider denial or exhaustion. |
| 6. Structured timeline | Compile ordered tracks, clip bounds, overlap and effects. | Commit a revision only after validation. User edits create a new timeline revision. |
| 7–11. Editing, effects, graphics, audio and captions | Resolve edits, transitions, motion assets, mix rules and captions against versioned registries. | Save render plan and any reusable generated assets. Reject unbounded or unknown effects. |
| 12. Preview | Render a proxy-scale MP4 with job progress and cancellation. | Probe and atomically place validated preview. Keep prior successful preview until replaced. |
| 13–14. Technical and creative review | Check continuity, A/V, loudness, dimensions, caption bounds and playback frames. Score pacing, clarity, crop, relevance and brand adherence. | Save findings by time span, disposition and evidence. Route ambiguous creative choices to preview review. |
| 15. Targeted corrections | Retry only impacted decisions or segments. | Default at most one automatic creative correction. Further changes need review. |
| 16. Final render | Render approved revision and export profile, with CPU fallback if required. | Check file integrity, boundary continuity and output hash before atomic promotion. |
| 17–18. Thumbnail and SEO | Compose thumbnail candidates and draft metadata from evidence. | Save output hashes, provenance and a publish preview. |
| 19. Optional publish | Match exact render hash, thumbnail, metadata and destination with the human approval or preauthorized autopilot policy. | Resume a tracked upload session. Save receipt, video ID or reconciliation status. See [SECURITY.md](SECURITY.md). |
| 20. Analytics and feedback | Record local corrections and opt-in results. Fetch publication metrics only under separate scoped authorization and quota. | Keep metrics separate from original content. Changes to templates become reviewable new revisions. |

Persist job, revision, stage, attempt, idempotency key, lease expiry, resource class, error category, timestamps and artifact hashes. State transitions are queued, running, paused, needs_review, complete, failed, or cancelled. Restart expires stale leases, reconciles staged outputs against expected hashes and retries only safe work. Use a temporary file on the destination volume, validate it, then atomically rename. If the process dies between rename and database commit, reconcile via the manifest. Final media and originals are protected during cleanup.

Retry transient local errors at most twice with bounded backoff. For input, policy, schema or quota problems, pause, ask for review or fall back as defined in [AI_ROUTING.md](AI_ROUTING.md). Render cancellation signals the worker, waits a short cooperative deadline and then terminates the job-owned process tree. Resume reruns incomplete stages or segments only. Failed or cancelled publishing follows the separate reconciliation rules so a retry never silently creates a second upload.
