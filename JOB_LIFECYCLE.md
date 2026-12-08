# LeafRay Job Lifecycle

**VERIFIED** `JobScheduler` enforces an explicit transition table across eight states: `queued`, `running`, `succeeded`, `failed`, `cancellation_requested`, `cancelled`, `interrupted`, and `blocked`. Terminal states (`succeeded`, `failed`, `cancelled`) have no outgoing transitions.

## State flow

- `queued` -> `running` | `blocked` | `cancelled` | `cancellation_requested`
- `blocked` -> `queued` | `failed` | `cancelled`
- `running` -> `succeeded` | `failed` | `queued` (retry) | `cancellation_requested` | `cancelled` | `interrupted`
- `cancellation_requested` -> `cancelled` | `interrupted` | `succeeded` | `failed`
- `interrupted` -> `queued` (recovery retry) | `failed` | `cancelled`

## Guarantees

- **Idempotency**: Submitting with the same `(project_id, idempotency_key)` and identical canonical `request_hash` (including scheduling options) returns the existing job without re-execution even across subsequent project revisions; reusing the key with different parameters raises `IDEMPOTENCY_CONFLICT`.
- **Dependencies**: A job claims only when all `job_dependencies` are `succeeded`; if any dependency is `failed`, `cancelled`, or `interrupted`, the dependent job transitions to `blocked` (`DEPENDENCY_FAILED`).
- **Resources**: A ready job that cannot acquire capacity stays `blocked` (`RESOURCE_BLOCKED`) without consuming an attempt. Admission retries when capacity returns.
- **Timeouts & cancellation**: `asyncio.wait_for` enforces `timeout_seconds`, and cooperative/forced cancellation sets the task `cancel_event` and terminates child subprocesses (including AppContainer Job Objects via `TerminateJobObject`). Late cancellation of a `validated` `local_render` intent is rejected (`INVALID_TRANSITION`).
- **Restart recovery**: `MediaStore.recover()` cleans up incomplete `rendering` `.part` files and atomically reconciles `validated` exports; `recover_on_startup()` transitions remaining stale `running` jobs to `interrupted` and re-queues them if `attempt_count < max_attempts`, or marks `cancellation_requested` jobs `cancelled`.
- **Timeline render identity**. Enqueue resolves the head or selected historical revision and records its canonical SHA-256 in the job and request hash. Replaying an implicit revision with the same idempotency key reuses its original pin. Explicitly changing the revision under that key conflicts. Execution, retries and staged publication use the same pin. Legacy unpinned jobs can reconcile an already-validated artifact. If they still need rendering, they fail with `REVISION_CONFLICT` and require resubmission with a known revision.
