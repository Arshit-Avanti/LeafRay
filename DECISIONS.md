# Decisions and open questions

## Confirmed for Stage 00-A

- **VERIFIED** Native Windows has the essential local tools. Use the installed FFmpeg for baseline measurements. Keep CPU H.264 available as a fallback when Quick Sync encounters an unsupported input or filter chain.
- **VERIFIED** Google and OpenAI document local stdio MCP. A Windows-compatible stdio server implementation is the smallest shared test candidate, with each client launching its own process. Actual interoperability remains UNVERIFIED. Consider loopback Streamable HTTP if a single long-running instance is needed. [Codex MCP](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) · [Antigravity MCP](https://antigravity.google/docs/mcp/)
- **VERIFIED** C: is constrained and D: has more free space. Use a user-approved, local-only D: folder for future media and scratch benchmarking. Git was initialized on main with no initial commit.
- Retain local software rendering, template-driven motion graphics and thumbnails as the baseline. Evaluate hosted generative video only if a compatible, verifiably free option exists. [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing)

## Stage 00-B questions in suggested order

1. With a short synthetic 1080p fixture, how do QSV and CPU paths compare for decoding, scaled/captioned rendering, MP4 playback, speed, quality and peak memory? How much scratch space does a job consume? What changes with representative phone VFR, HEVC 10-bit, or 4K input?
2. Can both clients discover and invoke the same harmless read-only stdio tool with confined access and no unnecessary plugins? Record transport, scope, launch quoting, timeout, confirmation behavior and failure handling. Verify supported headless flags and exit/output semantics using one bounded run per client.
3. Which available Gemini free model supports the minimum planning task on this account, what is its active quota, and does local planning remain usable when quota is exhausted? Use an approved synthetic prompt only after confirming billing is off.
4. Can a small local caption model handle target languages at acceptable latency and quality? Start with CPU, then test iGPU or NPU only for a model that can compile and run on this driver.
5. What are the 11 templates, reference outputs and acceptance thresholds? Which effects and thumbnail refinements can ship with local tools? Defer publishing until user approval, OAuth, quota and any Google audit requirements are validated.
