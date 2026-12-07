# Zero-cost policy

**Budget ceiling: ₹0 of additional software and API expenditure.** Existing entitlements may be used within their terms and included limits.

- No purchases, billing activation, metered fallback, credit purchases, paid API requests, or paid feature dependencies. Keep experimental endpoints and models on an explicit free-tier allowlist after checking the actual project tier and pricing.
- Respect quotas and rate limits. Stop or queue work when capacity is exhausted, or continue locally. Never rotate accounts or use another mechanism to evade limits.
- Treat Gemini Developer API, Antigravity consumer quota and Codex account usage as separate entitlements. Apply a per-workflow request budget and bounded retries before enabling automation.
- Use supported client interfaces. Keep raw cloud credentials within their intended official runtimes. Preflight price, project tier, and features before any optional cloud test.
- Record date, model and entitlement assumptions when they influence a decision. Model selection, quotas and paid feature boundaries can change. [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Gemini limits](https://ai.google.dev/gemini-api/docs/rate-limits) · [Antigravity plans](https://antigravity.google/pricing/) · [Codex authentication](https://learn.chatgpt.com/docs/auth)
