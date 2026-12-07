# LeafRay master architecture

**PROPOSED** A Windows-first desktop editor for one user and one active heavy job. A host worker runs a modular Python 3.12 application, SQLite persists jobs and revisions, and installed FFmpeg/FFprobe render and inspect media. The first implementation should exercise the worker from a CLI. For the product UI, select Tauri 2 with React and TypeScript, conditional on the packaging and playback gate in [PLANS.md](PLANS.md).

```mermaid
flowchart LR
    UI["Tauri UI"] --> Host["Native host"]
    CLI["Local CLI"] --> Worker["Python worker / job service"]
    Host --> Worker
    MCP["Local MCP adapter"] --> Worker
    Worker --> DB["SQLite and artifact store"]
    Worker --> Render["FFmpeg and FFprobe"]
    Worker --> AI["Optional provider adapters"]
    Worker --> Publish["Optional YouTube adapter"]
```

The host launches a fixed worker executable and uses versioned structured IPC over stdio. It exposes narrow native commands for pickers, job submission, events and preview access. The webview serves packaged assets only. It receives safe artifact IDs or limited preview streams. Privileged operations, credential access and the SQLite writer belong to the worker. The independent MCP adapter uses a same-user broker for coordinated state access as described in [MCP_DESIGN.md](MCP_DESIGN.md). A local CLI provides equivalent job commands and remains usable when the shell or an AI provider is unavailable.

## Experience and rendering model

Choose files with drop or a picker, enter a two- or three-line prompt, choose one of the 11 templates, and select Generate. Show the current job stage, status, cancellation, preview and Export. Publishing appears only when enabled. A separate Edit view exposes trim/split/reorder, multi-track timing, caption edits, keyframes, effects and audio controls as those capabilities mature. Both automatic planning and manual changes write the same immutable, undoable timeline revisions. Use original interface design and effect implementations.

Model projects with media IDs, ordered tracks and clips, source and timeline ranges, transforms, keyframes, transition overlaps, captions, audio buses and output profiles. Define video composition on an integer frame grid and audio positions in integer samples with rational time conversions for source timebases. Retain original VFR time mapping during proxy generation. Validate the timeline before compiling it to explicit FFmpeg filter graphs. Standard SDR delivery begins with H.264/AAC MP4. HEVC/AV1 are opt-in export profiles pending device tests. Complex transitions may fall on CPU. Capture the selected device, filter graph capabilities and fallback reason without logging private paths.

## Editing engine comparison

Ratings describe expected engineering effort and memory footprint. The benchmark measured FFmpeg only.

| Approach | Quality and flexibility | Windows and acceleration | Memory, automation and extensibility | Licensing and decision |
| --- | --- | --- | --- | --- |
| FFmpeg/FFprobe | Strong decode, filter, color, text, audio and delivery support. Compile LeafRay timelines to graphs. | Native Windows with measured QSV. CPU fallback for filters and encoding. | Bounded child process, CLI automation and extensive filters. Graph compiler and preview semantics are LeafRay work. Medium effort. | Build-dependent LGPL/GPL and codec obligations. **Selected** renderer. [FFmpeg CLI](https://ffmpeg.org/ffmpeg.html) · [Legal](https://www.ffmpeg.org/legal.html) |
| MLT | Mature multitrack effects, transitions and timeline playback. Similar output fidelity when using equivalent codecs/filters. | Windows packages exist. Validate enabled modules and device paths for a chosen build. | XML/melt automation, plugin modules and additional native dependencies. Preview and render integration add maintenance. | LGPL core with module-dependent obligations. **Deferred** until FFmpeg preview parity or seek latency warrants it. [MLT documentation](https://www.mltframework.org/docs/) · [MLT repository](https://github.com/mltframework/mlt) |
| Kdenlive project exchange | Useful optional manual handoff. Round-trip only an agreed cut/caption/effect subset. | Windows desktop. Device acceleration depends on editor build and profile. | GUI consumes resources and project format couples to Kdenlive/MLT versions. Keep mapping adapters versioned. | Review editor and format redistribution separately. **Optional** interchange. [Kdenlive project files](https://docs.kdenlive.org/en/project_and_asset_management/file_management/project_files.html) |
| GStreamer | Strong streaming, live capture, clocks and composable media graphs. | Windows builds and D3D11 plugins; packaging has a separate plugin/runtime matrix. | Flexible APIs and streaming automation. A second pipeline doubles graph, quality and support work. | LGPL framework with plugin-specific licensing. **Deferred** until live capture or streaming is required. [Windows](https://gstreamer.freedesktop.org/documentation/installing/on-windows.html) · [D3D11](https://gstreamer.freedesktop.org/documentation/d3d11/index.html) |
| Custom timeline and effects engine | Strong domain control and versionable semantics. Writing a full media engine would duplicate demux, timing, decode, A/V sync and filters. | Windows-portable domain schema. Native acceleration depends on the renderer. | Small domain model and deterministic compiler. A custom compositor would require frame caches, testing and profiling. | Own schema and effects. **Select** the timeline/compiler. **Reject** a replacement renderer for the baseline. |
| GPU shader compositor | Enables custom realtime transitions, multi-pass effects and interpolation. | Candidate wgpu/D3D12 path. Verify shared-memory traffic, device loss and CPU/GPU color parity. | Textures and frame uploads can exhaust shared RAM. High shader and testing effort. | Review wgpu and asset licenses. **Deferred** until repeatable preview or render bottleneck. [wgpu](https://github.com/gfx-rs/wgpu) |
| SVG and Canvas | SVG is suitable for crisp logos, layout, lower thirds and thumbnails. Canvas gives interactive UI previews. | WebView2 for previews and a pinned local SVG rasterizer for export once needed. | Low cost for static assets. Rasterize at target dimensions with pinned fonts and test parity. Split animation into bounded templates. | Review rasterizer, fonts, artwork and logos. **Selected** as an incremental graphics strategy. [Canvas](https://developer.mozilla.org/en-US/docs/Web/API/Canvas_API) · [resvg](https://github.com/linebender/resvg) |
| Blender | Strong 3D and compositing for premium shots. | Windows CLI rendering. Actual GPU backend compatibility varies by scene/driver. | High memory and startup overhead. CLI automation can render bounded shots offline. | GPL application, with asset licenses reviewed separately. **Optional** render adapter. [Blender CLI](https://docs.blender.org/manual/en/latest/advanced/command_line/render.html) |
| External editors | Useful for manual finishing and formats LeafRay has yet to support. | CapCut observed. Other editors optional and untested. | A user-initiated package export is easier to support than driving proprietary editor UI or APIs. | Terms and capabilities vary. **Optional** handoff via documented interchange only. |

## Desktop comparison

| Option | Decision |
| --- | --- |
| Tauri 2, React and TypeScript, Python worker | **Selected provisionally.** Uses installed WebView2 and gives structured UI commands and a narrow sidecar boundary. Rust/MSVC packaging, code signing/distribution options, seeking and idle resource use require measurement. [Tauri prerequisites](https://tauri.app/start/prerequisites/) · [Sidecars](https://v2.tauri.app/develop/sidecar/) |
| Python and PySide6 | **Fallback** if Tauri packaging, preview or memory misses its gate. Simpler single-language application logic, with Qt runtime distribution, LGPL/GPL/commercial compliance and Windows media behavior to verify. [Qt for Python licenses](https://doc.qt.io/qtforpython-6/licenses.html) |
| Native Windows .NET UI | **Deferred.** Windows-only integration is strong. It adds a toolchain and IPC boundary, while Python media/AI logic remains. |
| Browser plus localhost service or Electron | **Deferred.** A browser prototype can validate UX. Production introduces a listening port or bundled browser runtime and extra deployment or memory work. |
| External workflow scheduler, database server or microservices | **Rejected** for a single machine. Use one durable SQLite queue with transactions, a writer, bounded local workers and versioned artifacts. [SQLite WAL](https://sqlite.org/wal.html) |

## Storage and hardware

**VERIFIED** `D:\LeafRayData` did not exist. Its expected path was outside the configured OneDrive roots found through environment variables and registered Windows account/sync mount metadata. D: had no reparse ancestor. The existing repository is under a known OneDrive root. The audit made no writes on D:. **UNVERIFIED** Future redirection or another sync provider. Recheck the resolved folder path, reparse points and configured roots on setup before accepting confidential media.

| Folder under D:\LeafRayData | Purpose |
| --- | --- |
| originals | Imported immutable copies or manifests for explicitly selected external source files. Verify content hashes. |
| projects | Active SQLite database and project manifests. |
| proxies | Regenerable low-resolution media and source timestamp maps. |
| renders | Validated user exports, captions and thumbnails. |
| temp | Per-job staging, partial outputs and render segments. |
| models | Optional checksum-pinned model files. |
| cache | Regenerable frames, waveforms and approved asset cache. |
| logs | Rotated, redacted diagnostic and audit events. |
| backups | SQLite online snapshots with manifests and revisions. A backup here shares the same physical SSD. Export a second copy to user-authorized separate storage if available. |

Keep the current repository in place until the owner chooses a move. Recommend a future local-only checkout such as `D:\Dev\LeafRay` for build caches, Git metadata, file watchers and privacy. Verify the intended new checkout and local recovery copy before any change. Never synchronize live SQLite files, model caches or private media.

Initial limits are **PROPOSED**. Allow one heavy render or inference job at a time. Pause dispatch when available RAM is under 2 GiB, start heavy jobs only with about 3 GiB free, and start with a 2 GiB worker/child working-set budget subject to pilot/RSS measurements. Apply a configurable 20 GiB scratch budget and preserve a 25 GiB D: reserve after estimated writes. Prefer 540p H.264 proxies, low thread counts, a bounded frame cache and streamed filters. Evict caches LRU after closing leases. Give long jobs checkpointed independent segments with identical encode settings, handle transition overlaps with preroll, then check boundaries and audio continuity before concat or re-encode. Unload models between phases. On low resources, checkpoint and pause. On a QSV driver or profile failure, retry the atomic segment with CPU and retain a reason. Promote OpenVINO only after the selected model compiles and runs on this driver with comparable outputs, lower latency or resource usage. [OpenVINO NPU](https://docs.openvino.ai/2026/get-started/install-openvino/configurations/configurations-intel-npu.html)

See [BENCHMARKS.md](BENCHMARKS.md) for measured evidence and [SECURITY.md](SECURITY.md) for trust boundaries.
