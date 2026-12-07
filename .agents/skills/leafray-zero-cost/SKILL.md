---
name: leafray-zero-cost
description: Enforce LeafRay's ₹0 additional expenditure ceiling, free-tier verification, quota preservation, and laptop-optimized Intel hardware/resource limits. Use when selecting AI routes, dependencies, rendering profiles, or resource budgets. Never recommend paid fallback, billing activation, or quota rotation.
compatibility: Designed for Codex and Antigravity targeting Acer Aspire AG14-71M (Intel Core Ultra 5 125H, 16 GiB RAM, Windows 11).
metadata:
  project: leafray
  version: "1.0"
---

# LeafRay Zero-Cost & Hardware Discipline

## Purpose
Keep LeafRay strictly at ₹0 additional software and API expenditure while optimizing local workflows for the target laptop (Intel Core Ultra 5 125H, 16 GiB shared RAM, Intel integrated graphics, limited C:, `D:\LeafRayData`).

## Activation & Boundaries
- **Use when:** Choosing AI routing paths, evaluating dependencies/models, configuring render/concurrency limits, or reviewing quota/billing risks.
- **Do not use when:** Writing purely stylistic UI tokens (`leafray-design`) or non-resource unit test assertions without cost/dependency decisions.

## Required Context
- `ZERO_COST_POLICY.md`, `AI_ROUTING.md`, `ENVIRONMENT.md`, `ARCHITECTURE.md`, `leafray_worker/resources.py`

## Available Tools
- Official pricing/rate-limit docs (`search_web`), local `ResourceManager` checks, `pip list` / `pip check`

## Workflow
1. **Enforce ₹0 ceiling:** Reject purchases, credit top-ups, billing activation, metered fallback, or paid-only features (e.g., Veo paid tier).
2. **Separate entitlements cleanly:** Treat Gemini Developer API, Antigravity consumer Hydrogen quota, and Codex account usage as separate entitlements. Never rotate accounts, pool accounts, or bypass rate limits—stop or continue locally when exhausted.
3. **Preflight free-tier AI calls:** Before any optional cloud call, confirm billing is disabled, the exact model/modality is on the verified free-tier allowlist, and AI-credit fallback is off. Keep `DeterministicLocalProvider` (`deterministic-local-v1`) working offline.
4. **Optimize for target hardware:**
   - Limit heavy render/inference jobs to **1 active slot** (`max_heavy_jobs = 1`) and bounded lightweight tasks (`max_light_jobs = 2`).
   - Prefer 540p H.264 proxies, Intel `h264_qsv` with CPU `libx264` atomic fallback, bounded threads (`-threads 1` for light/proxy tasks), and model unloading between phases.
   - Store temp/projects/artifacts on `D:\LeafRayData` (preserving C: free space) and enforce RAM/disk headroom checks before dispatch.
5. **Avoid dependency bloat:** Prefer stdlib and already-installed packages (`pydantic`, `anyio`, `mcp`, `pywin32`) over heavy frameworks or speculative model downloads.

## Constraints
- Never recommend credential sharing, account rotation, proxy wrappers, or paid SaaS queues/databases.

## Expected Outputs & Validation
- Cost/resource verification note confirming ₹0 expenditure, local fallback availability, and hardware budget compliance.
