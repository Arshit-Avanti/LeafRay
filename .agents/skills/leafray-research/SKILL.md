---
name: leafray-research
description: Conduct evidence-based technical, licensing, compatibility, and free-tier research for LeafRay using primary sources and explicit VERIFIED/PROPOSED/UNVERIFIED/BLOCKED labels. Use when evaluating tools, libraries, FFmpeg/QSV flags, AI quotas, or OS APIs. Do not use for routine code edits or repeating completed hardware audits.
compatibility: Designed for Codex and Antigravity in the LeafRay workspace.
metadata:
  project: leafray
  version: "1.0"
---

# LeafRay Research

## Purpose
Produce reproducible, source-verified technical evaluations that strictly separate observed facts from engineering recommendations and unverified assumptions.

## Activation & Boundaries
- **Use when:** Evaluating new dependencies, licenses, free-tier API eligibility/quotas, Windows APIs, FFmpeg/OpenVINO behavior, or agent platform specifications.
- **Do not use when:** Implementing already-decided code (`leafray-engineering`), or repeating completed Stage 00-A hardware audits (`ENVIRONMENT.md`) or Stage 00-B FFmpeg benchmarks (`BENCHMARKS.md`).

## Required Context
- `ENVIRONMENT.md`, `BENCHMARKS.md`, `DEPENDENCIES.md`, `DECISIONS.md`, `ZERO_COST_POLICY.md`

## Available Tools
- Web search (`search_web`) prioritizing official documentation and primary vendor/spec domains
- Local read-only inspection (`read_file`, `run_command` for version/flag checks without modifying state)

## Workflow
1. **Check existing records first:** Confirm the question is not already answered in `ENVIRONMENT.md`, `BENCHMARKS.md`, `DEPENDENCIES.md`, or `KNOWN_ISSUES.md`.
2. **Verify primary sources:** Consult official vendor documentation, specifications, or actual installed binary/package metadata rather than blog summaries. Record exact version numbers and dates.
3. **Check license & ₹0 compatibility:** Verify redistributable license terms (e.g., MIT/Apache/LGPL vs GPL codec obligations) and confirm zero-cost/free-tier boundaries (separate input/output pricing, rate limits, data handling terms).
4. **Check host compatibility:** Evaluate against LeafRay's actual target: Windows 11 x64, Intel Core Ultra 5 125H, 16 GiB shared RAM, Intel integrated graphics / AI Boost NPU, Python 3.12.10, limited C: space, `D:\LeafRayData`.
5. **Classify every claim:** Label findings explicitly as:
   - `VERIFIED`: Directly observed locally or confirmed in primary documentation retrieved this session.
   - `PROPOSED`: Engineering recommendation awaiting implementation/test.
   - `UNVERIFIED`: Reported or inferred, not yet tested on target hardware/account.
   - `BLOCKED`: Prohibited by security, privacy, license, or ₹0 policy.

## Constraints
- Never extrapolate unprinted quotas, benchmarks, or model pricing.
- Never repeat full hardware audits or rendering benchmarks without explicit authorization.

## Expected Outputs & Validation
- Concise comparison table or decision memo with clickable primary-source URLs, version numbers, date checked, and explicit status labels.
- Updates to `DECISIONS.md` or `KNOWN_ISSUES.md` only when authorized and relevant.
