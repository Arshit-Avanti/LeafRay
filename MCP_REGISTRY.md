# LeafRay MCP registry

**VERIFIED** Server 0.1.0 on local stdio. Tools support JSON Schema inputs and typed structured results. All six are read-only and have closed input and output objects. The registered name lists the operation exposed by the server.

| Tool | Inputs | Structured result |
| --- | --- | --- |
| `leafray_health` | `{}` | Server version, protocol readiness, dependency versions and FFprobe availability, capability groups. |
| `leafray_echo` | `{nonce}`, 1–64 letters, digits, underscores or hyphens | `{nonce, status:"ok", api_version:"1", fixture:true}` |
| `leafray_capabilities` | `{}` | API version and distinct implemented, planned, and unavailable groups. |
| `leafray_environment_summary` | `{}` | Sanitized Stage 00-A hardware snapshot and current runtime dependencies. |
| `leafray_project_status` | `{project_id:"stage00c"}` | Project revision, read-only fixture state and approved media IDs. |
| `leafray_media_probe` | `{project_id:"stage00c",media_id:"synthetic-clip"}` | Duration in seconds, width, height, frame rate, video/audio codec, audio channels and bytes. |

Errors return `isError: true` and structured `{code,message}`. Stable codes are defined in [errors.py](leafray_mcp/errors.py). Tool results never include the configured directory, executable path, environment variables, or raw subprocess output. Echo intentionally reflects the supplied nonce. Supply test nonces only.

See [MCP_DESIGN.md](MCP_DESIGN.md) for the extension boundary and [AGENT_INTEGRATION.md](AGENT_INTEGRATION.md) for client evidence.
