---
name: leafray-mcp
description: Operate, test, and extend LeafRay's local stdio MCP server and worker IPC bridge safely using strict schemas and scoped permissions. Use when invoking LeafRay MCP tools, diagnosing MCP connectivity, or verifying shared worker state. Do not advertise planned tools as operational or bypass scoped grants.
compatibility: Designed for Codex and Antigravity with the local LeafRay stdio MCP server and Windows Named Pipe worker IPC.
metadata:
  project: leafray
  version: "1.0"
---

# LeafRay MCP

## Purpose
Ensure agents select the right LeafRay MCP tools, respect read-only vs write-capable boundaries, and verify shared state through `leafray_worker` without bypassing permissions or simulating tool responses.

## Activation & Boundaries
- **Use when:** Invoking LeafRay MCP tools, testing Codex/Antigravity MCP discovery, configuring local profiles, or troubleshooting `leafray_mcp` / `WorkerPipeClient` connectivity.
- **Do not use when:** Modifying core worker business logic (`leafray-engineering`) or requesting unimplemented timeline/render/publish MCP tools.

## Required Context
- `MCP_REGISTRY.md`, `MCP_DESIGN.md`, `AGENT_INTEGRATION.md`
- Detailed input/output contracts and failure codes: read `references/tool-contracts.md` in this skill directory when constructing or validating tool calls.

## Available Tools
- **Always available (Stage 00-C read-only):** `leafray_health`, `leafray_echo`, `leafray_capabilities`, `leafray_environment_summary`, `leafray_project_status`, `leafray_media_probe`.
- **Available only with `--worker-pipe` + `--worker-grant-file` (Stage 00-D read-only):** `leafray_worker_health`, `leafray_worker_project_status`, `leafray_job_status`, `leafray_job_list`.
- **Disabled by default (requires `--enable-worker-write-tools`):** `leafray_job_submit`, `leafray_job_cancel`.
- **Planned / NOT operational:** `timeline`, `rendering`, `effects`, `motion_graphics`, `audio_production`, `transcription`, `thumbnail_generation`, `seo`, `publishing`, `agent_orchestration`, `resource_management`, `quality_assurance`.

## Workflow
1. **Check capability availability:** Inspect `leafray_capabilities` or `MCP_REGISTRY.md` before assuming a tool exists. Never claim planned tools are available.
2. **Validate inputs strictly:** All MCP schemas use `extra="forbid"`. Supply only typed fields (e.g., `nonce` matching `^[A-Za-z0-9_-]+$`, `project_id` matching `^[a-z][a-z0-9-]*$`).
3. **Preserve shared worker ownership:** Never bypass `WorkerPipeClient` to mutate `leafray.sqlite3` directly. Pass `expected_revision` / `idempotency_key` on submissions when preventing stale writes or duplicates.
4. **Verify connectivity safely:** Back up `%USERPROFILE%\.gemini\config\mcp_config.json` or `CODEX_HOME\config.toml` before edits, keep unrelated servers intact, and verify live invocation with a test nonce (`leafray_echo`) rather than prose simulation.
5. **Handle failures sanitarily:** Map failures to fixed `Failure` codes; never log or return grant tokens, file paths, or raw subprocess stderr.

## Constraints
- Never expose arbitrary task execution, SQL execution, filesystem access, or shell execution over MCP.
- Keep write-capable worker MCP tools disabled unless explicitly enabled for an authorized disposable project.

## Expected Outputs & Validation
- Exact structured JSON responses from live MCP calls, or explicit `BLOCKED` / `UNVERIFIED` status if the server or route is not connected.
