# LeafRay MCP Tool Contracts

## Stage 00-C Read-Only Tools (Always Registered)
- `leafray_health({})` -> `{server_version, protocol_ready, dependencies: {python, mcp_sdk, ffprobe_available}, capability_groups}`
- `leafray_echo({nonce})` -> `{nonce, status: "ok", api_version: "1", fixture: true}` (`nonce`: 1–64 chars `^[A-Za-z0-9_-]+$`)
- `leafray_capabilities({})` -> `{api_version: "1", implemented, planned, unavailable}`
- `leafray_environment_summary({})` -> `{profile, cpu_model, memory_gib, gpu, npu, os, dependencies}`
- `leafray_project_status({project_id: "stage00c"})` -> `{project_id, revision, state: "read_only_fixture", media_ids}`
- `leafray_media_probe({project_id: "stage00c", media_id: "synthetic-clip"})` -> `{duration_seconds, width, height, frame_rate, video_codec, audio_codec, audio_channels, size_bytes}`

## Stage 00-D Worker Bridge Tools (`--worker-pipe` + `--worker-grant-file`)
Read-only when `--worker-pipe` is set:
- `leafray_worker_health({})` -> `{worker_version, schema_version, integrity_ok, active_counts, registered_tasks}`
- `leafray_worker_project_status({project_id})` -> `{project_id, status, revision, artifact_count, job_counts}`
- `leafray_job_status({project_id, job_id})` -> `{job_id, project_id, task_type, status, progress, attempt_count, error_code}`
- `leafray_job_list({project_id, status?, limit?})` -> `{jobs: [...]}`

Write-capable (**disabled by default**, requires `--enable-worker-write-tools`):
- `leafray_job_submit({project_id, task_type, payload, idempotency_key?, expected_revision?})` -> `JobSummaryResult` (`task_type` in `noop_echo`, `synthetic_probe`, `synthetic_preview`)
- `leafray_job_cancel({project_id, job_id})` -> `JobSummaryResult`

## Stable Error Codes (`leafray_mcp/errors.py`)
`INVALID_INPUT`, `UNKNOWN_TOOL`, `DENIED`, `MEDIA_UNAVAILABLE`, `MEDIA_INVALID`, `PROBE_UNAVAILABLE`, `PROBE_TIMEOUT`, `PROBE_FAILED`, `RESOURCE_LIMIT`, `BUSY`, `WORKER_UNAVAILABLE`, `WORKER_REJECTED`, `INTERNAL`.
