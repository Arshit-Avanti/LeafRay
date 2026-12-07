---
name: leafray-security
description: Enforce LeafRay security, privacy, credential hygiene, path/reparse confinement, safe subprocess execution, and publishing authorization boundaries. Use when reviewing or designing file I/O, IPC, permissions, subprocesses, AI inputs, or external publishing. Never weaken fail-closed controls.
compatibility: Designed for Codex and Antigravity enforcing LeafRay Windows 11 security policies.
metadata:
  project: leafray
  version: "1.0"
---

# LeafRay Security

## Purpose
Ensure every LeafRay feature, skill, test, and configuration adheres to `SECURITY.md` without duplicating or contradicting canonical security rules.

## Activation & Boundaries
- **Use when:** Reviewing or implementing file path resolution, SQLite storage, Named Pipe IPC, scoped grants, FFmpeg/FFprobe subprocess calls, untrusted AI outputs, or future YouTube publishing flows.
- **Do not use when:** Pure creative copy/rhythm work (`leafray-creative-direction`) with no system, file, credential, or network boundary impact.

## Required Context
- `SECURITY.md`, `AGENTS.md`, `leafray_worker/security.py`, `leafray_mcp/workspace.py`

## Available Tools
- Static code/config inspection (`read_file`), security regression tests (`tests/test_mcp.py`, `tests/test_worker.py`)

## Workflow
1. **Enforce data & OneDrive boundaries:** Keep confidential footage, derived audio/frames/transcripts, SQLite databases, and model caches under `D:\LeafRayData` (verified outside OneDrive) and out of Git. Use only approved synthetic/public media for unpaid Gemini or test paths.
2. **Validate paths & handles:** Reject `..` traversal, UNC/device/ADS paths, symlinks, junctions, and hard links (`nlink != 1`). Verify the final Windows handle path (`GetFinalPathNameByHandleW`) before trusting file contents (`unlinked_path`, `verify_opened_file`).
3. **Enforce least-privilege grants & IPC:**
   - Named Pipes (`\\.\pipe\leafray_*`) require a current-user SID DACL and `PIPE_REJECT_REMOTE_CLIENTS`.
   - Store only SHA-256 `token_hash` in `scoped_permissions`—never plaintext tokens, passwords, or API keys in SQLite, CLI args, logs, or Git.
   - Verify grant revocation, expiration, `project_id`, and capability scope at execution time. AI agents must never issue or escalate grants.
4. **Isolate subprocesses:** Invoke FFmpeg/FFprobe with pinned absolute paths, argument arrays, stripped `env`, `-protocol_whitelist pipe`, `-enable_drefs 0`, bounded output/timeouts, and job-owned temp directories. Never accept arbitrary Python, PowerShell, SQL, or shell code as payloads.
5. **Treat prompts & AI outputs as untrusted:** Validate all LLM/agent plans against strict Pydantic schemas (`extra="forbid"`) and allowlisted IDs before execution.
6. **Gate publishing:** Keep YouTube publishing off by default; require explicit user confirmation or revocable scoped consent, explicit visibility, and duplicate-upload idempotency checks.

## Constraints
- Never bypass access controls, extract credentials, or log raw tokens, private paths, or subprocess stderr.

## Expected Outputs & Validation
- Explicit security checklist findings labeled `VERIFIED`, `UNVERIFIED`, or `BLOCKED`, backed by targeted tests in `tests/`.
