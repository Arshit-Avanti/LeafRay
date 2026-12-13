# Qwen V13 qualification · 2026-12-13

**BLOCKED** The real first CPU admission check returned `MemoryError` at 3,499 MiB available against a 9,216 MiB requirement. No model started. Operator-reported b13171 CPU prompt/generation rates were 7.8/3.8 tokens/s for text and 16.5/4.7 for vision. V13 has no new throughput, accuracy, peak RAM, unloading, video comprehension or GPU evidence.

**VERIFIED** The [b13171 release metadata](https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/b13171) gave the SHA-256 pins in `local_inference.py`. The installed CPU archive matched. The approved model inventory contained the existing GGUF and projector. Both remain pinned and verified at launch. **MISSING** The Vulkan archive and extracted runtime at `D:\LeafRayData\temp\v12\llama-vulkan.zip` and `llama-vulkan\`. No downloads. The qualification code expects the official `llama-b13171-bin-win-vulkan-x64.zip` bytes, an exact matching DLL inventory and executable, and existing locked local model files.

**PARTIAL** Adapted Neon's benchmark, server and structured client ideas. The offline single-shot process exits before returning. No listening port, disk slots or cross-project prompt state. One batch call can reuse validated responses to identical RGB bytes and dimensions under a fixed prompt, schema, model and settings. The cache dies with the call. Studio currently sends a single sheet, so there is no demonstrated acceleration from caching. Thread counts do not enforce affinity. The [b13171 parser](https://github.com/ggml-org/llama.cpp/blob/b13171/common/arg.cpp) limits the reasoning switch to specific executables. Text uses it, vision uses a no-thinking instruction, schema and 96-token cap. No private unattended qualification. A job object limits resources without isolating network access.

Run from the repo with the stage00c Python environment.

```powershell
$p = 'D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe'
& $p -B -m tests.qualify_v13_qwen
& $p -B -m unittest tests.test_v13_qwen tests.test_v12_local.LocalChecks.test_resource_gate
& $p -B -m tests.qualify_v13_qwen --run
```

**VERIFIED** Seven focused tests passed. The first command is preflight only. The final command attempts sequential synthetic text and blue-image probes on CPU and four offloaded layers. Optional `--tune` adds CPU profiles. Optional `--full` requires both modalities at four and twelve layers first. Stop on missing counters, wrong answer, invalid JSON, unexpected offload, excessive poll lag or inadequate reserve. The metrics use runtime timing lines, job peak committed memory, the process working-set high-water mark sampled every 200 ms, minimum sampled physical headroom and scheduler lag. The final sampling interval can miss a peak. Poll lag is only a proxy for responsiveness. The two color questions test basic correctness and schema compliance. **UNVERIFIED** CLI execution, repeated reliability and comparative performance require enough memory and a verified runtime. No promotion to Studio GPU inference.
