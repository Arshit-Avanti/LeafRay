# Security and privacy

## Stage 00-D worker & IPC controls

- **VERIFIED**: `leafray_worker` enforces same-user Windows Named Pipe IPC (`win32security` current-user SID DACL + `PIPE_REJECT_REMOTE_CLIENTS`), SHA-256-hashed revocable/expiring grants in `scoped_permissions` (no plaintext tokens stored in SQLite), execution-time scope/project verification, strict Pydantic task payload validation (rejecting arbitrary Python/SQL/shell payloads), and optimistic revision checks (`REVISION_CONFLICT`).
- **VERIFIED**: Write-capable MCP tools (`leafray_job_submit`, `leafray_job_cancel`) are disabled by default and require explicit `--enable-worker-write-tools`. AI agents cannot issue or escalate their own grants.
- **VERIFIED**: Worker media submissions (`local_render`, `synthetic_probe`, `synthetic_preview`) are closed through MCP and raw IPC, and operator imports/renders require `D:\LeafRayData` (or `D:\LeafRayData\temp` for tests), ancestor `FILE_READ_ATTRIBUTES` directory locking, handle-verified files (`nlink == 1`, no reparse points), no-clobber `FILE_RENAME_INFO`, and SHA-256-pinned FFmpeg/FFprobe execution inside the zero-capability Windows AppContainer (`LeafRay.LocalDecoder`, `Low` integrity `S-1-16-4096`) + Job Object (`768 MiB` RAM / `60 s` CPU / `ActiveProcessLimit=1`).
- **VERIFIED**: `WorkerPipeServer` enforces `FILE_FLAG_FIRST_PIPE_INSTANCE`, bounded overlapped `5000 ms` I/O timeouts, strict Pydantic request schemas, and pre-grant server verification (`GetNamedPipeServerProcessId` + user SID + image path + optional HMAC `ipc_challenge`). Grant authorization executes inside the mutation SQLite transaction (`authorize_in_conn`). See [STAGE_00_R_REPORT.md](STAGE_00_R_REPORT.md).

## Assignment 02 editing controls

- **VERIFIED** V2 edit validation requires `project:read`. Application checks the revocable `timeline:edit` grant inside the same database transaction as the optimistic revision check and idempotency receipt. The local CLI reads the grant token from an interactive prompt. IPC and MCP retain their existing timeline read surface.
- **VERIFIED** Proposals use closed operation schemas and project-scoped asset IDs. Numeric transforms lower to internally generated filter expressions. Proposal text and provenance are data. Render admission checks inputs, layers, graph size, geometry, duration, and estimated memory before FFmpeg runs.

## Assignment 03 footage controls

- **VERIFIED** Footage jobs accept project asset IDs and bounded time ranges. The worker applies the current project manifest, fixed-drive boundary, locked ancestors, final handle path, single link, NTFS identity, size and SHA-256 checks before decode or cache reuse. AppContainer codecs operate on inherited descriptors with pinned binaries and allowlisted demuxers.
- **VERIFIED** The named pipe requires a scoped `project:read` grant for `footage_list` and `footage_read`. Reads are paged and return path-free evidence. The local operator enqueues media analysis. Timeline proposals continue to require scoped grants and validated operations.
- **VERIFIED** The worker bounds codec logs, output, CPU, RAM, and job duration. Parsed metadata and optional observations are data. Failed and cancelled attempts cannot publish a successful report or populate the reusable cache. The pipeline has no external media route. [Assignment 03 evidence](ASSIGNMENT_03_REPORT.md)

## Stage 00-C MCP controls

- The read-only stdio adapter exposes no shell, arbitrary file, or network tools. The operator supplies the absolute FFprobe executable and approved project root. Callers supply only typed IDs and bounded test nonces. Tool errors and logs contain fixed code/message values and omit raw inputs, paths and subprocess stderr.
- Only the fixed synthetic MP4 is eligible. The adapter rejects reparse ancestors and hard links, verifies the opened Windows handle path and checks the fixture digest before handing approved bytes to FFprobe over stdin. FFprobe uses only the pipe protocol, a fixed MOV/MP4 demuxer and disabled data references. A deadline, 2 MiB fixture limit, 16 KiB stdout limit, 16 KiB JSON-RPC line limit and one probe slot per server bound work. See [TESTING.md](TESTING.md).
- The stdio server runs as its launching user. Its in-app policy protects the tool surface. OS isolation for hostile media and a central worker-wide resource budget remain future work. The production path must retain the separate approval controls below.

## Data, credentials and execution

- Scope reads and writes to LeafRay and explicitly approved paths. Verify the local-only root at setup. Keep original media immutable, identify assets by opaque IDs and record hashes. Restrict scratch cleanup to recognized job paths with no active lease. Back up using SQLite's online backup route and test restoration. An export or revision rollback never deletes originals.
- Keep confidential footage, derived audio, frames and transcripts local and outside OneDrive roots. Use synthetic or explicitly approved public material for the unpaid Gemini path. Google describes product improvement and possible human review for unpaid services. [Gemini API terms](https://ai.google.dev/gemini-api/terms)
- Resolve an asset ID against a worker-owned manifest. Canonicalize encodings and Windows path components. Reject traversal, unexpected UNC/device/ADS paths, and reparse points that can escape the permitted root. Verify the final handle path when opening untrusted inputs and avoid reopening by a mutable unchecked path. Accept source imports only through explicit user selection.
- Use Windows OS-backed credential storage and least-scope OAuth for optional integrations. Never include tokens, OAuth session URLs or raw provider settings in logs, model prompts, Git, exports or diagnostics. Keep accounts and entitlement routing within official clients.
- Run FFmpeg with a pinned executable, argument arrays, a job-specific directory, limited protocol/demuxer allowances and validated numeric/filter values. Keep media inputs distinct from command syntax. Restrict environment and network where supported. Use job-owned process trees and bounded CPU, time, memory and disk. A Windows Job Object manages limits and process cancellation. It does not grant an access-control boundary, so pair it with concrete privilege and file/network restrictions. [Windows Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)
- Treat prompts, text in media, captions, model output and third-party tools as untrusted. Convert plan suggestions into strictly validated IDs and typed parameters. Keep plugin permissions explicit. Require hash/provenance verification and license review for dependencies, models, fonts and assets.
- Keep Codex and Antigravity in development checkouts with synthetic fixtures and no production credentials. Stage AI-generated changes for review, run tests in isolation and require human promotion. Keep updates reversible with pinned builds, database migration backups and recorded input and output hashes.

## Publishing and duplicate prevention

Publishing defaults off. Manual mode requires confirmation of exact channel, visibility, render hash, metadata and thumbnail. Autopilot requires separate user consent recorded as a revocable policy scoped to an account and channel, eligible project/template, visibility, time window, max uploads, data rights and quota. Pause on changed parameters, a revoked policy, an unknown prior outcome, quota exhaustion or quality failures. Always send explicit visibility. Use the narrow upload scope where supported and separately authorize any analytics access. Unverified API projects may be restricted by Google. Verify the account's current quota and compliance requirements before enabling either mode. [YouTube insert](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert) · [Quota and compliance](https://developers.google.com/youtube/data/guides/quota_and_compliance_audits)

Use a unique key over channel plus render hash and approved publishing intent, with a second duplicate-content guard per channel unless the user explicitly authorizes a republish. Persist upload intent, claim, resumable session and receipt in the durable job store. Protect the upload session URI as a secret. Reuse the existing session on retry. After ambiguous completion, reconcile the session or ask the user to confirm channel state before starting another upload. Record actor, consent revision, timestamps, render hash, state changes and video ID when available. Never log the media, token, session URI or unredacted provider payload. [YouTube resumable uploads](https://developers.google.com/youtube/data/guides/using_resumable_upload_protocol)

## Audit and budget controls

Rotate redacted local logs. Audit authorization, route, usage, job transitions, exports, publication and rollback. Apply [ZERO_COST_POLICY.md](ZERO_COST_POLICY.md) and [AI_ROUTING.md](AI_ROUTING.md) on every cloud request. When eligibility is unknown or included quota is exhausted, stop cloud work and continue locally or pause. User confirmation is mandatory for credential changes, external publishing outside a recorded grant, system changes, and destructive actions.

## CX-01 production controls

The authenticated desktop or operator CLI submits a typed graph in one database transaction. The worker snapshots asset IDs, checks project scope and immutable source hashes, and retains one heavy execution slot. Raw worker IPC and the generic submit grant cannot enqueue the production task. Cancel checks and graph transitions are transactional. Internally-generated effect filters receive typed inputs. Staged output stays unpublished until its pinned timeline, format, stream integrity, file identity and digest are checked. User-selected export copies are hash-verified and use no-clobber publication.

The optional Gemini route is isolated from the desktop and worker production graph. Its outbound schema has no text, media or paths from a project. It accepts only independently verified billing-disabled projects and approved coarse fixture data. Credentials come from a fixed Windows Credential Manager entry when the operator explicitly runs the route. The route enforces a pinned origin, a short deadline, a bounded response and a no-retry budget. [Provider verification and limitations](CX01_REPORT.md)

## CX-01 continuation adapters

**VERIFIED.** The pinned AG-02 VP9 overlay uses the existing checked import and staged file identity. Imported WebMs decode and composite in the pinned FFmpeg AppContainer. The culinary SDR LUT must match its expected SHA-256 and approved Rec.709 source color fields. The worker parses only an agreed RGB table, generates a bounded Hald image and supplies it by inherited fd. Generated HTML, Javascript, GLSL and browser sessions stay outside these routes. [Adapter evidence](CX01_CONTINUATION.md)

## CX-01 Assignment 03

**VERIFIED** The V2 compositor selects a specific pinned decoder for imported VP9 visual streams. The checked media path and inherited descriptor boundary remain in effect. The production director consumes persisted footage and audio evidence for the submitted project. J/L cuts and beat alignment use checked asset IDs and bounded offsets. The renderer verifies the selected immutable comparison revision, job scope and artifact digest before publication.

**VERIFIED** Live Antigravity evidence used a synthetic text nonce. Gemini verification used authenticated model metadata and a single synthetic text generation attempt. Project data and footage remain local. See [CX-01 Assignment 03](CX01_ASSIGNMENT_03.md) for results and the attachment and containment blockers.

## Assignment 07-C application control

**VERIFIED** Structured edit sessions accept project asset IDs and never use a provider or agent to select application actions. Application-control jobs deny undeclared network and process operations. The existing pinned decoder launches are recorded in the verified artifact receipt. Proton probes require operator authorization for launch or live TLS verification, and the launcher must have a valid Proton AG signature. The CapCut integration gate blocks live automation and registration while vendor permission is unresolved. The optional creative planning command uses a pinned free API route after live entitlement and price checks. [Implementation and runtime evidence](HANDOVER_A07.md)
