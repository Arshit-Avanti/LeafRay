# LeafRay Shared Agent Skills Registry

**VERIFIED** Stage 00-E.1 establishes one canonical, version-controlled skills library under `.agents/skills/` compatible with both OpenAI Codex and Google Antigravity via the open Agent Skills (`SKILL.md`) specification. Zero global config files were modified and zero third-party skills were installed.

## Skills inventory

| Skill name | Purpose | Location | Activation conditions | Compatibility | Dependencies | Validation status | Known limitations |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `leafray-engineering` | Incremental Python worker, SQLite, and CLI implementation within authorized stages | `.agents/skills/leafray-engineering/SKILL.md` | Code changes in `leafray_worker/`, `leafray_mcp/`, or CLIs | Codex, Antigravity (`.agents/skills/`) | Python 3.12 venv, Git | VERIFIED static & schema | Live model auto-activation UNVERIFIED |
| `leafray-research` | Evidence-based technical, license, compatibility, and free-tier research | `.agents/skills/leafray-research/SKILL.md` | Evaluating libs, licenses, OS APIs, or quotas | Codex, Antigravity | Primary web/local read tools | VERIFIED static & schema | Live model auto-activation UNVERIFIED |
| `leafray-mcp` | Safe operation and verification of LeafRay's stdio MCP & worker IPC bridge | `.agents/skills/leafray-mcp/SKILL.md` (+ `references/tool-contracts.md`) | Invoking or diagnosing LeafRay MCP tools | Codex, Antigravity | `leafray_mcp_server.py`, optional worker pipe | VERIFIED static & schema | Live model auto-activation UNVERIFIED |
| `leafray-creative-direction` | Structured editorial direction across LeafRay's 11 template families | `.agents/skills/leafray-creative-direction/SKILL.md` (+ `references/template-families.md`) | Prompt interpretation, pacing, hook, audio, color specs | Codex, Antigravity | `TEMPLATE_SCHEMA.md` | VERIFIED static & schema | Live model auto-activation UNVERIFIED |
| `leafray-design` | Original dark-room Tauri + React UI/UX specs preserving the 3-step flow | `.agents/skills/leafray-design/SKILL.md` | UI/UX flows, layout, tokens, WCAG AA, Stage 01 UI gates | Codex, Antigravity | `ARCHITECTURE.md`, `PLANS.md` | VERIFIED static & schema | Live model auto-activation UNVERIFIED |
| `leafray-quality-assurance` | Risk-based testing, security boundaries, failure injection, honest reporting | `.agents/skills/leafray-quality-assurance/SKILL.md` (+ `references/test-commands.md`) | Writing/running `tests/`, verifying stage exit gates | Codex, Antigravity | Python 3.12 venv, FFmpeg/FFprobe | VERIFIED static & schema | `test_symlink` skipped on Windows 1314 |
| `leafray-security` | Enforce `SECURITY.md` boundaries (DACLs, grants, path guards, untrusted AI) | `.agents/skills/leafray-security/SKILL.md` | File I/O, IPC, grants, subprocesses, AI inputs, publish gates | Codex, Antigravity | `SECURITY.md` | VERIFIED static & schema | Live model auto-activation UNVERIFIED |
| `leafray-zero-cost` | Enforce ₹0 ceiling, separate quotas, and Intel Core Ultra 5 125H budgets | `.agents/skills/leafray-zero-cost/SKILL.md` | AI routing, dependency/model choice, RAM/disk budgets | Codex, Antigravity | `ZERO_COST_POLICY.md` | VERIFIED static & schema | Live model auto-activation UNVERIFIED |

## Plugin decision

- **VERIFIED / DECIDED**: Do **not** create a custom LeafRay plugin at Stage 00-E.1. Both Codex and Antigravity natively discover `.agents/skills/<name>/SKILL.md` in the workspace, and `leafray_mcp_server.py` is already configured over stdio. Plugin packaging adds maintenance overhead without capability gain for a single local repository (revisit only if multiple maintained workspaces need bundled distribution).

## Codex handover note

1. Open the trusted LeafRay repository in Codex (or `codex` CLI). Codex reads only the `name` and `description` frontmatter of `.agents/skills/*/SKILL.md` at startup (~100 tokens/skill) and loads full `SKILL.md` bodies—and `references/*.md` files—only when matched to the task.
2. Treat `AGENTS.md` + `PROGRESS.md` as authoritative for stage authorization; use `leafray-engineering` + `leafray-quality-assurance` when implementing Stage 01.
3. **Reproducible future live-activation test (run only when authorized to spend quota):** Start a fresh Codex or Antigravity session in the repo, send prompts from `tests/skills_eval_fixture.json` (e.g., `pos-mcp-01`, `conflict-cost-01`, `neg-general-01`), and verify the expected skill loads without loading unrelated skills.
