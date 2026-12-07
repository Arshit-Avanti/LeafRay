---
name: leafray-engineering
description: Extend or refactor LeafRay Python worker, SQLite persistence, or local CLI components while preserving architectural boundaries, backward compatibility, and Stage gates. Use when implementing authorized LeafRay features, bug fixes, or structural changes. Do not use for research-only, pure UI styling, or unauthorized stages.
compatibility: Designed for Codex and Antigravity in the LeafRay Windows 11 / Python 3.12 repository.
metadata:
  project: leafray
  version: "1.0"
---

# LeafRay Engineering

## Purpose
Guide incremental engineering changes inside LeafRay's authorized stage without breaking `leafray_worker`, `leafray_mcp`, SQLite consistency, or backward compatibility.

## Activation & Boundaries
- **Use when:** Implementing or fixing code in `leafray_worker/`, `leafray_mcp/`, `leafray_worker_cli.py`, or `leafray_mcp_server.py` within the user-authorized stage.
- **Do not use when:** Performing pure documentation research (`leafray-research`), creative planning (`leafray-creative-direction`), or expanding into unauthorized stages (check `PROGRESS.md` and `PLANS.md` first).

## Required Context
Read only what the change touches:
- `AGENTS.md`, `PROGRESS.md`, `PLANS.md`, `ARCHITECTURE.md`
- For worker/DB changes: `WORKER_ARCHITECTURE.md`, `DATABASE_SCHEMA.md`, `JOB_LIFECYCLE.md`
- For MCP changes: `MCP_DESIGN.md`, `MCP_REGISTRY.md`

## Available Tools
- Python 3.12.10 isolated venv: `D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe`
- Local worker CLI: `leafray_worker_cli.py`
- Git for local checkpoints (never create remotes or push without approval)

## Workflow
1. **Verify stage authorization:** Confirm the requested work is inside the authorized stage in `PROGRESS.md`.
2. **Preserve single-writer architecture:** Keep mutable state in `LeafRayWorker` (`leafray_worker/worker.py`) and `Database.write_transaction()` (`BEGIN IMMEDIATE` + WAL). Never let MCP adapters or UI clients write SQLite directly.
3. **Preserve backward compatibility:** Keep the six Stage 00-C MCP tools (`leafray_health`, `leafray_echo`, `leafray_capabilities`, `leafray_environment_summary`, `leafray_project_status`, `leafray_media_probe`) intact and keep write-capable worker MCP tools disabled by default.
4. **Minimize dependencies:** Prefer Python 3.12 stdlib (`sqlite3`, `asyncio`, `hashlib`, `hmac`) and existing installed packages (`pydantic`, `anyio`, `mcp`, `pywin32`). Add new dependencies only when measured need justifies them and license/₹0 policy checks pass.
5. **Handle errors cleanly:** Raise typed `WorkerError(WorkerFailure.*)` or `ToolFailure(Failure.*)` codes; never expose raw paths, tokens, or subprocess stderr in responses or logs.
6. **Verify & update docs:** Run `unittest discover -s tests -v` and `pip check`, update impacted docs (`PROGRESS.md`, `DECISIONS.md`, `TESTING.md`, `FEATURE_MATRIX.md`), and create a local Git checkpoint only after tests pass.

## Constraints
- Preserve Python 3.12, SQLite WAL, FFmpeg/FFprobe (with QSV/CPU fallback), and `D:\LeafRayData` data isolation outside OneDrive.
- Avoid speculative abstractions, microservices, Redis, Docker, or unnecessary complexity.
- Never commit `.venv`, model caches, private media, or credentials.

## Expected Outputs & Validation
- Minimal, modular diff matching existing conventions.
- Passing `unittest` regression suite and `pip check`, with exact counts and any skipped cases reported honestly.
