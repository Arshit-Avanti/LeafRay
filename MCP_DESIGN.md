# Shared local MCP design

**PROPOSED** A single modular LeafRay MCP adapter with stdio transport. Codex and Antigravity each launch an instance of the same binary with fixed arguments and a minimal environment. Each instance delegates approved commands to the same LeafRay worker, which is the only SQLite writer. Production UI and CLI call the worker independently of MCP. An authenticated loopback Streamable HTTP transport can be considered if an approved multi-client service demonstrates a need. [MCP transports](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)

## Contract

Use MCP discovery through initialize, tools/list and tools/call. Negotiate protocol version and emit only supported capabilities. Pin client and server versions actually tested. Use API v1 for the additive application contract, with a new major for breaking changes. Use strict JSON Schemas with `additionalProperties: false`, input/output bounds and opaque identifiers. MCP stdio has JSON-RPC on stdout only. Log to stderr or the redacted app audit sink.

| Tool | Input schema summary | Successful structured output | Capability |
| --- | --- | --- | --- |
| leafray_ping | `{nonce: string[1..64]}` | `{nonce, status:"ok", api_version:"1", fixture:true}` in the smoke test | Read only |
| leafray_project_summary | `{project_id: UUID}` | `{project_id,revision,media_count,job_state}` | Project read |
| leafray_job_status | `{job_id: UUID}` | `{job_id,state,stage,percent,artifact_ids[]}` | Project read |
| leafray_validate_timeline | `{project_id,revision: integer >= 1}` | `{valid,issues:[{code,field}]}` | Project read |
| leafray_enqueue_preview | `{project_id,revision,idempotency_key: UUID}` | `{job_id,created,state}` | Explicit preview grant |
| leafray_cancel_job | `{job_id,idempotency_key: UUID}` | `{job_id,state}` | Explicit cancel grant |

Return client/schema violations as protocol errors where appropriate. For domain failures, expose `{code, request_id, retryable, message}` in the tool error result. Stable codes include INVALID_INPUT, DENIED, NOT_FOUND, REVISION_CONFLICT, BUSY, RESOURCE_EXHAUSTED and TIMEOUT. Apply deadlines, cancellation and bounded responses. UI broker grants project scope, operation scope and expiry. A proposed same-user named pipe uses Windows ACLs plus a worker-issued scoped session grant. If the broker is offline or the grant expired, fail closed. No implicit folder scans, generic shell, direct database write, arbitrary render flags, raw media, credentials, or publishing operations through MCP.

Each client gets a bounded queue and one pending write request. The worker applies one heavy-job admission lock, per-project write serialization, SQLite uniqueness for idempotency keys, revision comparison and expiring worker leases. Log tool, caller, project ID, request ID, version, elapsed time and decision. No argument dumps. Register approved extensions with a fixed tool descriptor, permission scope, request handler and versioned validator. Any plugin must be pinned, reviewed and allowed by policy. Install no downloadable extension at runtime.

## Client integration and test gates

- **Stage 00-C** Use a standalone read-only fixture adapter with `leafray_ping` and no production access. In a clean synthetic project, use each client's documented scoped configuration and absolute paths, leaving global plugin credentials untouched. Verify initialize, discovery, strict argument rejection, deterministic nonce echo, stderr separation and timeout handling in a direct MCP harness. Verify Codex and Antigravity client discovery. A tool invocation via a client is contingent on verified included quota and tool confinement. If account or routing evidence is insufficient, record discovery separately from any inference-dependent result. Use a denied negative check without reading an external file.
- **Stage 00-D** Connect the same adapter to the local worker on a disposable fixture project. Both clients must get the same revision and status. Test invalid IDs, out-of-project grants, expired capabilities, stale revisions, cancellation and concurrent duplicate enqueue. Only one preview may be admitted for a duplicate key.
- Add project skills for request schemas, workflow examples and expected permission boundaries. A custom plugin becomes worthwhile for packaging the adapter, skills and controlled installation together across several maintained workspaces. Defer plugins until core contracts and versions stabilize. [Codex MCP](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) · [Antigravity MCP](https://antigravity.google/docs/mcp/) · [Codex plugins](https://learn.chatgpt.com/docs/plugins) · [Antigravity plugins](https://antigravity.google/docs/cli/plugins/)
