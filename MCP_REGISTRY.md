# LeafRay MCP registry

**VERIFIED** Server 0.1.0 on local stdio. Tools support JSON Schema inputs and typed structured results. All six core tools are read-only and have closed input and output objects.

| Tool | Inputs | Structured result |
| --- | --- | --- |
| `leafray_health` | `{}` | Server version, protocol readiness, dependency versions and FFprobe availability, capability groups. |
| `leafray_echo` | `{nonce}`, 1–64 letters, digits, underscores or hyphens | `{nonce, status:"ok", api_version:"1", fixture:true}` |
| `leafray_capabilities` | `{}` | API version and distinct implemented, planned, and unavailable groups. |
| `leafray_environment_summary` | `{}` | Sanitized Stage 00-A hardware snapshot and current runtime dependencies. |
| `leafray_project_status` | `{project_id:"stage00c"}` | Project revision, read-only fixture state and approved media IDs. |
| `leafray_media_probe` | `{project_id:"stage00c",media_id:"synthetic-clip"}` | Duration in seconds, width, height, frame rate, video/audio codec, audio channels and bytes. |

Errors return `isError: true` and structured `{code,message}`. Stable codes are defined in [errors.py](leafray_mcp/errors.py). Tool results never include the configured directory, executable path, environment variables, or raw subprocess output.

## Optional worker tools (`--worker-pipe`)

**VERIFIED** When `leafray_mcp_server.py` is launched with `--worker-pipe` and `--worker-grant-file` (and optionally `--worker-endpoint-file` to load `expected_server_pid` and `server_auth_key_hex` by default), it exposes read-only worker & timeline visibility tools. Write-capable tools remain **disabled by default** unless `--enable-worker-write-tools` is explicitly passed, and media/render job types remain strictly operator-CLI-only (denied over IPC).

| Tool | Inputs | Structured result | Default state |
| --- | --- | --- | --- |
| `leafray_worker_health` | `{}` | Worker version, schema version, DB integrity, active counts, registered tasks. | Enabled with `--worker-pipe` |
| `leafray_worker_project_status` | `{project_id}` | Project status, monotonic revision, artifact count, job counts. | Enabled with `--worker-pipe` |
| `leafray_job_status` | `{project_id, job_id}` | Job status, progress, attempt count, error code. | Enabled with `--worker-pipe` |
| `leafray_job_list` | `{project_id, status?, limit?}` | List of job summaries for the authorized project. | Enabled with `--worker-pipe` |
| `leafray_timeline_list` | `{project_id}` | List of project timeline summaries (`timeline_id`, `revision`, `total_duration_ms`, `output`, track/clip counts). | Enabled with `--worker-pipe` |
| `leafray_timeline_status` | `{project_id, timeline_id}` | Read-only summary and output profile for an authorized timeline. | Enabled with `--worker-pipe` |
| `leafray_job_submit` | `{project_id, task_type: "noop_echo", payload, idempotency_key?, expected_revision?}` | Submitted or idempotent-hit job summary. | Disabled by default (`--enable-worker-write-tools`) |
| `leafray_job_cancel` | `{project_id, job_id}` | Cancelled or `cancellation_requested` job summary. | Disabled by default (`--enable-worker-write-tools`) |

See [MCP_DESIGN.md](MCP_DESIGN.md) for the extension boundary and [AGENT_INTEGRATION.md](AGENT_INTEGRATION.md) for client evidence.
