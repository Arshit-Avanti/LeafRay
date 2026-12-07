---
name: leafray-quality-assurance
description: Design and execute risk-based tests, security boundary checks, failure injection, and reproducible media/worker verification for LeafRay. Use when writing tests, running validation suites, or auditing acceptance gates. Never fabricate results or suppress skipped/failed checks.
compatibility: Designed for Codex and Antigravity in the LeafRay Windows 11 / Python 3.12 test environment.
metadata:
  project: leafray
  version: "1.0"
---

# LeafRay Quality Assurance

## Purpose
Enforce evidence-based verification across `leafray_worker`, `leafray_mcp`, SQLite persistence, and future media/UI pipelines using reproducible synthetic fixtures and honest reporting.

## Activation & Boundaries
- **Use when:** Adding unit/integration tests, validating security boundaries, injecting failures (timeouts, crashes, conflicts), checking dependency health, or verifying stage acceptance criteria.
- **Do not use when:** Repeating full Stage 00-A hardware audits (`ENVIRONMENT.md`) or Stage 00-B encoding benchmarks (`BENCHMARKS.md`), or altering Windows OS security settings just to make `test_symlink` pass.

## Required Context
- `TESTING.md`, `PLANS.md`, `KNOWN_ISSUES.md`, `SECURITY.md`
- Exact test commands and synthetic fixture setup: read `references/test-commands.md` in this skill directory when executing or extending tests.

## Available Tools
- Isolated Python 3.12 test runner: `D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`
- Dependency verification: `pip check`
- FFmpeg/FFprobe for synthetic fixture creation and stream/sync inspection

## Workflow
1. **Use approved synthetic fixtures only:** Generate disposable `testsrc2` + `sine` MP4 fixtures via FFmpeg (`-n` / temp dirs under `D:\LeafRayData\temp`). Never use private footage in automated tests.
2. **Test boundaries & failure modes:** Verify:
   - SQLite migrations, `PRAGMA integrity_check`, online backup/restore, `REVISION_CONFLICT`, `IDEMPOTENCY_CONFLICT`, and restart recovery.
   - Security boundaries: traversal, UNC/ADS, junctions, hard links, revoked/expired grants, cross-project denial, and secret absence from logs/SQLite.
   - Resource & process limits: timeouts, cancellations, retry exhaustion, dependency blocking, and `RESOURCE_BLOCKED`.
   - Dual-client consistency over Named Pipe IPC (`tests/test_worker.py`).
3. **Clean up Windows file handles:** Always close `sqlite3.Connection` objects and terminate child processes before `TemporaryDirectory.cleanup()` to avoid `WinError 32`.
4. **Report exact evidence:** Run tests *after* the final edit and report exact total, passed, failed, and skipped counts (e.g., `test_symlink` skipped on `WinError 1314`). Label unverified paths explicitly as `UNVERIFIED` or `BLOCKED`.

## Constraints
- Never relax assertions, mock away the behavior under test in integration gates, or claim a check passed without running it.
- Do not modify Windows privileges (`SeCreateSymbolicLinkPrivilege`) solely to pass `test_symlink`.

## Expected Outputs & Validation
- Reproducible test cases in `tests/`, exact command outputs, and updated `TESTING.md` / `KNOWN_ISSUES.md` records when warranted.
