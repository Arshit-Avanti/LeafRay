# Shared local MCP design

**VERIFIED** Stage 00-C ships one Windows-tested read-only stdio adapter using the official MCP Python SDK. Each client can launch its own adapter with fixed operator configuration. Both launchers use the same immutable project fixture. [MCP transports](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) · [Tool registry](MCP_REGISTRY.md) · [Client evidence](AGENT_INTEGRATION.md)

| Component | Responsibility |
| --- | --- |
| `leafray_mcp/server.py` | SDK lifecycle, JSON-RPC framing guard, discovery, dispatch, typed result/error conversion and one concurrent media slot per client process. |
| `leafray_mcp/tools.py` | Tool descriptors, input/output models, handler bindings and read-only annotations. |
| `leafray_mcp/service.py` | Protocol-independent service methods, dependency health, hardware snapshot and capability catalogue. |
| `leafray_mcp/config.py` and `workspace.py` | Operator-selected root, fixed ID policy, absolute executable, fixture digest, normalized paths, Windows path/handle verification. |
| `leafray_mcp/media.py` and `errors.py` | Fixed FFprobe process, timeout and I/O limits, validated metadata, fixed error codes and redacted stderr events. |

The SDK negotiates the protocol, with 2025-11-25 observed in the direct test. LeafRay API v1 schemas use closed, bounded objects. The server rejects oversized input before SDK dispatch, allows one media probe at a time per instance and writes sanitized diagnostics to stderr. Stage 00-C has no mutable project state. Permission checks select the single approved synthetic project and media ID. Separate clients see the same revision and read-only data.

## Extension boundary

**VERIFIED (Stage 00-D)** Stateful operations delegate to `LeafRayWorker` (`leafray_worker`), the single SQLite writer under `<data_root>\projects\leafray.sqlite3`, over a same-user Windows Named Pipe (`\\.\pipe\leafray_*` with current-user SID DACL and `PIPE_REJECT_REMOTE_CLIENTS`). Clients authenticate via `--worker-grant-file` (`grant_id` + `token` verified against SHA-256 `token_hash` in `scoped_permissions`), with offline/missing grants failing closed. Write-capable MCP tools (`leafray_job_submit`, `leafray_job_cancel`) are disabled by default unless `--enable-worker-write-tools` is explicitly passed. Two independent MCP client processes were verified sharing consistent project revisions and job state through the worker.

Domain commands can later cover timeline, rendering, effects, motion graphics, audio, transcription, thumbnails, SEO, publishing, agent orchestration, resource management and quality assurance. Publishing remains a separate approval-controlled application boundary. Custom plugins add distribution value if several maintained workspaces benefit from installing the same adapter plus project skills. **Deferred** until that need is demonstrated. [Codex plugins](https://learn.chatgpt.com/docs/plugins) · [Antigravity plugins](https://antigravity.google/docs/cli/plugins/)
