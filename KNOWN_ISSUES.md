# Known issues and validation limits

| Status | Finding |
| --- | --- |
| VERIFIED | The 16 GiB laptop had about 3.14 GiB of free physical RAM during the snapshot. Concurrent agents, editors, inference and rendering can cause contention. No discrete adapter was detected. |
| VERIFIED | C: had 18.85 GiB free, while D: had 242.89 GiB free on the same NVMe SSD. Using D: can relieve C: capacity pressure, while both volumes share the same drive and I/O bandwidth. The workspace is in OneDrive. |
| UNVERIFIED | Quick Sync success covers short synthetic encodes. Hardware decode, real footage, 4K, 10-bit workflows, effects throughput and thermal behavior still need representative measurement. |
| UNVERIFIED | Intel AI Boost is present. No NPU model compiled or ran during the audit. Confirm the relevant OpenVINO, driver and model combination. |
| UNVERIFIED | Configured MCP entries, third-party plugins and SDK documentation establish discovery and supported interfaces. Application credentials, provider connections and shared-server calls need explicit smoke tests. |
| UNVERIFIED | Gemini AI Studio access is user-reported. The project tier, model quota and privacy eligibility were not inspected. |
| BLOCKED | Private footage is outside the approved unpaid Gemini path under the project's privacy policy. Paid-only services are outside the zero-cost budget. |
| MISSING | No essential dependency is missing for Stage 00-A or the initial local render benchmark. Tool negatives in the inventory are limited to targeted checks and cannot rule out arbitrary portable installs. |
