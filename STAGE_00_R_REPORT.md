# LeafRay Stage 00-R — Critical Foundation Remediation Report

Date: 2026-12-07 · Branch: `main` · Baseline: `0b8919f`

## Verdict: **READY WITH NON-CRITICAL LIMITATIONS**

All critical and high-severity defects identified in [FOUNDATION_AUDIT.md](FOUNDATION_AUDIT.md) and the Astra synchronization report have been remediated and verified with live Windows AppContainer, Job Object, Named Pipe IPC, Intel Quick Sync (`h264_qsv`), forced CPU (`libx264`) fallback, crash reconciliation, and regression tests. Stage 01 has **not** been started automatically.

---

## 1. Astra's Preserved Implementation
- **Schema v2** (`media_assets` and `export_intents`) in [db.py](leafray_worker/db.py) and staged no-clobber `backup_to()`.
- **Fixed-drive & handle-pinned primitives** (`check_data_root`, `locked_directory`, `locked_reader`, `owned_file`, `rename_new`, `discard_owned`) in [local_files.py](leafray_worker/local_files.py) and [publication.py](leafray_worker/publication.py).
- **Windows AppContainer & Job Object codec sandbox** (`LeafRay.LocalDecoder`, `768 MiB` RAM cap, `60 s` user CPU time cap, `ActiveProcessLimit=1`, `KILL_ON_JOB_CLOSE`, pinned FFmpeg/FFprobe SHA-256 hashes) in [decoder.py](leafray_worker/decoder.py).
- **Worker-owned media import & 6 s H.264 render/reconciliation** in [media_store.py](leafray_worker/media_store.py) and [tasks.py](leafray_worker/tasks.py).

## 2. Corrections & Completed Components
1. **AppContainer Desktop & Environment Fix ([decoder.py](leafray_worker/decoder.py))**:
   - **Root cause found empirically**: `Startup(desktop=None)` caused `0xC0000142` (`STATUS_DLL_INIT_FAILED`) on every FFmpeg/FFprobe child launch under `LeafRay.LocalDecoder` (whereas `cmd.exe` passed because it does not import `USER32.dll`). Setting `Startup(desktop="")` resolved `0xC0000142` without weakening any AppContainer or ACL boundaries.
   - Replaced real `LOCALAPPDATA`/`USERPROFILE`/`TEMP` exposure in the sandbox environment block with `LOCALAPPDATA=C:\NonExistent`, moved binary SHA-256 verification onto `asyncio.to_thread`, and caught `(OSError, pywintypes.error)`.
2. **`MediaStore` SQL, Transaction, AAC Sync & Reconciliation Fixes ([media_store.py](leafray_worker/media_store.py), [worker.py](leafray_worker/worker.py))**:
   - Fixed the 7-placeholder SQL bug (`INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?)` — 8 columns).
   - Updated `inspect_media(..., output=True)` AAC duration tolerance (`<= 0.05 s`) to account for 48 kHz 1024-sample AAC packet quantization + priming (`6.037333 s` measured on fragmented MP4) while preserving strict video duration (`<= 1/30 s`), 180-frame count, and A/V onset sync (`<= 1/30 s`).
   - Moved media copy, `fsync`, and SHA-256 hashing out of SQLite's `BEGIN IMMEDIATE` transaction and onto `asyncio.to_thread` using one locked source handle (`_stage_import_copy`).
   - Ordered SQL commits before `rename_new()` in `import_file()` and `reconcile()`, emitted `audit_event("job_succeeded")` on reconciliation, eliminated duplicate `reconcile()` calls in `worker.py` (`reconciled` flag), and prevented `complete_failure()` in [scheduler.py](leafray_worker/scheduler.py) from overwriting `'validated'` or `'published'` export intents.
3. **Atomic Grant Auth, Idempotency & Compact Queries ([security.py](leafray_worker/security.py), [scheduler.py](leafray_worker/scheduler.py), [repository.py](leafray_worker/repository.py))**:
   - Added `PermissionManager.authorize_in_conn()` so grant checks run inside the same `BEGIN IMMEDIATE` transaction as `advance_revision`, `submit_job`, and `request_cancel`.
   - Included scheduling options (`priority`, `max_attempts`, `retry_delay_seconds`, `timeout_seconds`) in `compute_request_hash()`, checked idempotent replay before `expected_revision`, and defaulted `list_jobs(..., include_events=False)`.
4. **Hardened Named Pipe IPC & MCP Bridge ([ipc.py](leafray_worker/ipc.py), [leafray_mcp/config.py](leafray_mcp/config.py), [leafray_mcp/service.py](leafray_mcp/service.py))**:
   - Added `FILE_FLAG_FIRST_PIPE_INSTANCE` (squatting protection -> `WORKER_BUSY`), overlapped I/O with bounded `5000 ms` connect/read/write deadlines (`CancelIoEx`), `ThreadPoolExecutor(max_workers=8)` so one slow client cannot stall others, strict Pydantic request models (`extra="forbid"`), and pre-grant server verification (`GetNamedPipeServerProcessId` + same-user SID + image path + optional HMAC `ipc_challenge`).
5. **Operator CLI Completion & Stray File Cleanup ([cli.py](leafray_worker/cli.py))**:
   - Added `setup-decoder`, `import-media`, and `local-render [--wait]` commands; archived and removed the two stray shell-redirection files (`less` help and truncated `git diff`) to `D:\LeafRayData\temp\stage00r_astra_snapshot`.

## 3. Actual Runtime, Security, QSV/CPU & Recovery Evidence
- **Baseline before changes**: 47 tests ran, 46 passed, 1 skipped (`test_symlink`, `WinError 1314`).
- **AppContainer containment (`VERIFIED`)**: `whoami /all` inside `LeafRay.LocalDecoder` confirmed `Low Mandatory Level` (`S-1-16-4096`) and `BUILTIN\Administrators` `Group used for deny only`. Direct filesystem read (`Permission denied`), write (`Access is denied`), and network (`tcp://127.0.0.1:9` error `-138`) escape probes failed as expected.
- **QSV & CPU Fallback (`VERIFIED`)**:
  - Real `leafray_worker_cli.py` workflow (`setup-decoder` → `create-project` → `import-media` → `local-render --wait`) executed `h264_qsv` inside `LeafRay.LocalDecoder` using `-protocol_whitelist fd -i fd:`, produced a 180-frame 320×180 30 fps H.264/AAC MP4 with `0.000000 s` A/V onset sync, and committed `artifacts` + `export_intents='published'` + `jobs='succeeded'`.
  - Controlled `h264_qsv` failure injection (`TASK_FAILED`) triggered `"hardware_encode_failed_cpu_retry"`, switched cleanly to `libx264`, validated 180 frames, and succeeded.
- **Crash Recovery & No-Clobber (`VERIFIED`)**:
  - `state='validated'` recovery atomically renamed `<stage_id>.part` → `outputs/<job_id>.mp4` and committed success.
  - Existing destination conflict marked `conflict` / `failed` while preserving `PROTECTED_ORIGINAL` intact.
  - `state='rendering'` recovery deleted stale `.part` via `FileDispositionInfo` and re-queued the job.
  - In-flight `run_codec` cancellation terminated the Job Object and returned `CANCELLED`.
- **Full Regression & Adversarial Suite (`VERIFIED`)**: `unittest discover -s tests -v` ran **53 tests in 67.842 s** after all final edits: **52 passed**, **0 failures**, **1 skipped** (`test_symlink`: `Symlink unavailable (1314)`). `pip check` exited `0` (`No broken requirements found.`). See [TESTING.md](TESTING.md).

## 4. Remaining Limitations & Blockers
- **UNVERIFIED**: `test_symlink` skipped on this host (`WinError 1314`, missing `SeCreateSymbolicLinkPrivilege`; Windows security policy left unmodified); junction and hardlink protections passed.
- **UNVERIFIED**: Multi-clip / VFR phone media, 1080p/4K realistic project timelines, Tauri UI seek/memory gates, live model-selected skill activation, and isolated headless `agy` CLI credit-fallback exclusion.
- **INTENTIONAL POLICY RESTRICTION**: Media task submission (`local_render`, `synthetic_probe`, `synthetic_preview`) remains closed over MCP/IPC and restricted to the operator CLI/worker boundary.
- **BLOCKED**: Redistribution of GPL-enabled FFmpeg builds pending license/codec review; paid APIs/billing and private footage on unpaid Gemini remain blocked.

## 5. Changed Files & Local Git Checkpoint
- **Code & Test Checkpoint**: `b3cc06b` on `main` (`Complete LeafRay Stage 00-R critical foundation remediation`, 25 files changed, ₹0 expenditure, no remote pushed).
- **Created**: `STAGE_00_R_REPORT.md`, `leafray_worker/decoder.py`, `leafray_worker/local_files.py`, `leafray_worker/media_store.py`, `leafray_worker/publication.py`, `tests/test_stage00r.py`.
- **Modified**: `leafray_worker/__init__.py`, `leafray_worker/cli.py`, `leafray_worker/db.py`, `leafray_worker/ipc.py`, `leafray_worker/repository.py`, `leafray_worker/scheduler.py`, `leafray_worker/security.py`, `leafray_worker/tasks.py`, `leafray_worker/worker.py`, `leafray_mcp/config.py`, `leafray_mcp/service.py`, `DATABASE_SCHEMA.md`, `DECISIONS.md`, `JOB_LIFECYCLE.md`, `KNOWN_ISSUES.md`, `PROGRESS.md`, `SECURITY.md`, `TESTING.md`, `WORKER_ARCHITECTURE.md`.
- **Preserved Pre-Modification Snapshot**: `D:\LeafRayData\temp\stage00r_astra_snapshot` (`astra.patch`, Astra modules, and removed stray files).

## 6. Handover for Codex Independent Verification
1. Inspect the Stage 00-R commit on `main` (and optional preserved snapshot at `D:\LeafRayData\temp\stage00r_astra_snapshot`).
2. Run the full suite from repo root:
   ```powershell
   $stageTemp = 'D:\LeafRayData\temp\stage00c'
   $env:TEMP = $stageTemp; $env:TMP = $stageTemp
   & (Join-Path $stageTemp '.venv\Scripts\python.exe') -B -m unittest discover -s tests -v
   & (Join-Path $stageTemp '.venv\Scripts\python.exe') -m pip check
   ```
3. Optionally smoke-test the operator CLI against a disposable `D:\LeafRayData\temp\...` root using `leafray_worker_cli.py setup-decoder` and `local-render --wait`.
4. Only start Stage 01 after independent verification confirms readiness.
