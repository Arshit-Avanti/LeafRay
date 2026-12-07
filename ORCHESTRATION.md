# LeafRay Agent Orchestration Foundation

**VERIFIED** `leafray_worker/orchestration.py` defines provider-independent interfaces separating untrusted plan generation (`PlanRequest` -> `PlanProposal`) from authorized worker execution.

## Registered provider descriptors

| Provider ID | Kind | Available | Network | Policy |
| --- | --- | --- | --- | --- |
| `deterministic-local-v1` | `deterministic_local` | `true` | `false` | `unlimited_local` (default offline fallback) |
| `antigravity-hydrogen` | `antigravity_hydrogen` | `false` | `true` | `included_hydrogen_only_no_credit_fallback` |
| `gemini-free-api` | `gemini_free` | `false` | `true` | `explicit_free_tier_allowlist_only` |
| `local-model-slot` | `local_model` | `false` | `false` | `checksum_pinned_local_slot` |
| `codex-dev` | `codex_dev` | `false` | `true` | `development_only_never_production` |

## Boundaries

- `OrchestrationRouter.generate_plan()` rejects `development_only` providers (`codex-dev`) in production routing and falls back to `deterministic-local-v1` whenever an external provider is unavailable or `allow_cloud=False`.
- All proposals are validated with strict Pydantic models (`extra="forbid"`, bounded step counts, allowlisted `task_type` values only). AI agents cannot grant themselves permissions or submit arbitrary code, SQL, or shell payloads.
