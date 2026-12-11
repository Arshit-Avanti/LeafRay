# LeafRay V08 handover

## Checkpoint and setup

**VERIFIED** V08 starts at `af3769f`. All 420 source archive files at `D:LeafRayDataLEAFRAY_af3769f.zip` matched this checkpoint after newline normalization. The existing desktop shortcut targets the older Assignment 05 checkout and was preserved. No separate V07 source delta or V07 benchmark receipt was found in these inspected locations. V08 uses its own launcher and the existing project store.

```powershell
.\Start-LeafRay.ps1 -Check
.\Start-LeafRay.ps1
```

**VERIFIED** The preflight reused Windows Python 3.12.10, Qt 6.12.1 and the pinned FFmpeg/FFprobe 9.1 executables. It launched FFprobe inside the existing AppContainer. The AG-02 installation reports HyperFrames 0.10.23, GSAP 3.15.1, Three.js 0.187.0 and GL Transitions 3.7.0. The existing HyperFrames-compatible compositor also rendered a synthetic 640 × 360 GSAP plate to VP9 with alpha using the V08 process policy. This exercises LeafRay’s Chromium adapter. The upstream HyperFrames CLI renderer remains unverified.

| Need | One-time setup | Required |
| --- | --- | --- |
| Windows x64 Python 3.12.10 and desktop wheels | Reuse the Stage 00-C interpreter. On a fresh machine create an isolated 3.12 environment, install `requirements-mcp.txt` plus `PySide6-Essentials==6.12.1 PySide6-Addons==6.12.1` using its pip, then run the launcher with `-PythonInterpreter`. Plan for several hundred MiB for the Qt environment. [Python](https://www.python.org/downloads/release/python-31210/) · [Qt for Python](https://doc.qt.io/qtforpython-6/quickstart.html) | Yes |
| Pinned FFmpeg 9.1 full build and decoder profile | Use the Gyan WinGet build expected by `leafray_worker/decoder.py`. Run `leafray_worker_cli.py setup-decoder` once with operator authorization, then verify both SHA-256 pins and the runtime probe. Reserve at least 1 GiB for installation and separate render workspace. [FFmpeg Windows builds](https://www.gyan.dev/ffmpeg/builds/) | Yes |
| AG-02 composition and analysis | Reuse the local Node and AG-02 installations. A fresh installation without the AG-02 Python executable uses the existing native frame-grid director. Setup verification downloads no packages or models. [Existing AG-02 lock](leafray_stack/manifests/dependency_lock_manifest.json) · [Node.js](https://nodejs.org/en/download) | Optional |
| Verified free AI, CapCut, and YouTube | OpenRouter requires the existing free-tier credential and explicit approved-data authorization. CapCut remains optional and its launcher requires existing eligibility and Proton verification. YouTube requires a separately authorized Google project, OAuth client, and account. [OpenRouter free models](https://openrouter.ai/collections/free-models/) · [CapCut](HANDOVER_A07.md) · [YouTube upload](https://developers.google.com/youtube/v3/guides/implementation/uploading_a_video) | Optional |

## Source survey and integration decision

Reviewed source files and licenses on December 11, 2026. These are source findings. Execution on this laptop is marked separately. Source-only inspection was sufficient to exclude duplicate engines and paths that need a separate agent or cloud setup.

| Candidate | Findings and disposition |
| --- | --- |
| ContentSkills | MIT. The render tool and compositing pipeline are separate from its worker infrastructure. The local compositing patterns are relevant. A hosted worker stack would duplicate LeafRay. [Render tool](https://github.com/blotato/contentskills/blob/c89ce124c32571e0011061659efc2fafd7a8e024/packages/mcp-server/src/tools/render.tools.ts) |
| WeftCut | MIT. Typed MCP catalog, Rust/Tauri native timeline and feature-gated export. Windows binary, export quality and resource parity **UNVERIFIED** locally. Candidate for interactive interchange after a synthetic pilot. [Native catalog](https://github.com/WeftCut/WeftCut/blob/7f833e7c09212d1bd89f02177c1f23af0dfde749/apps/desktop/native/src/mcp/catalog.rs) |
| HyperFrames | Apache-2.0 at inspected revision. Producer exposes render job creation/execution. Reuse the installed version behind the existing validated local composition adapter. Browser and FFmpeg integration overlap the current stack. [Render entry](https://github.com/heygen-com/hyperframes/blob/e8d371eece0cd042ca9e7e771ebe7c74c4b6cb05/packages/producer/we-render.mjs) |
| Video Use and VIVID | MIT. Video Use implements FFmpeg cuts/grades and transcription helpers. VIVID provides bounded audiovisual evidence through a server and an agent backend. Reuse the workflow principles of cut-boundary inspection and durable evidence through LeafRay’s existing local analysis and evaluator. [Video Use renderer](https://github.com/browser-use/video-use/blob/43cfc566833548093455c9d4a46bd69913b7e552/helpers/render.py) · [VIVID server](https://github.com/yuwenhan07/VIVID/blob/d0dcc42a085ec2452fc3f40894fa0d5f0d5b601f/src/vivid/server.py) |
| OpenMontage and OpenChatCut | AGPL-3.0. Manifest-based pipeline loader, typed tool registration, and bounded export QA are useful references. Full app and agent runtimes would duplicate current components and need license review. [OpenMontage pipeline loader](https://github.com/OpenMontageInc/OpenMontage/blob/d56b9ab8d55af571f53b13f74257dd8e2929bc74/lib/pipeline_loader.py) · [OpenChatCut QA](https://github.com/0xsline/OpenChatCut/blob/1d555c2b0684fd765a97652e5ce59989cb8cfed2/src/export/autoQa.ts) |
| OpenCut and Diffusion Studio | OpenCut MIT Rust desktop timeline panel is early in the inspected source. Diffusion Studio’s MPL-2.0 editor uses Mediabunny for browser codec checks and export. The old Diffusion Studio core has different non-commercial terms. Windows parity **UNVERIFIED**. [OpenCut timeline](https://github.com/OpenCut-app/OpenCut/blob/e668010778568641babef2cc40be4703ae6916d6/apps/desktop/src/panels/timeline.rs) · [Diffusion Studio export](https://github.com/diffusionstudio/editor/blob/af570c164a5d0ee961040feb1f8d1d40617c291d/apps/web/src/dapi/handlers/export.ts) · [Legacy core](https://github.com/wittech/diffusionstudio-core) |
| MLT, Kdenlive, Shotcut, libopenshot | Real XML/tractor, multitrack, and FFmpeg writer implementations. MLT module licensing varies and its melt CLI source is GPL. Kdenlive and Shotcut are GPL, libopenshot is LGPL. Keep MLT XML as an interchange candidate. No MLT executable was found on PATH and no independent renderer was integrated. [MLT XML producer](https://github.com/mltframework/mlt/blob/5325661b16c4ed363c296763d87b0553cb6fcec6/src/modules/xml/producer_xml.c) · [Kdenlive](https://github.com/KDE/kdenlive/blob/e04053a389110f5254848237d56d9ff6fbb8d433/src/render/renderrequest.cpp) · [Shotcut](https://github.com/mltframework/shotcut/blob/149041061577c3c38c7b1163ecfdfce5882f96e9/src/docks/encodedock.cpp) · [libopenshot](https://github.com/OpenShot/libopenshot/blob/714dac60dd02a1c384867b5c0675753f717b6c67/src/Timeline.cpp) |
| Motion Canvas and Revideo | MIT. Actual frame renderer and server/client rendering interfaces. Browser and Node overlap HyperFrames. Keep as alternatives for a documented composition gap. [Motion Canvas renderer](https://github.com/motion-canvas/motion-canvas/blob/7b91435c301d530351dcf5ebb91dd139c002e405/packages/core/src/app/Renderer.ts) · [Revideo](https://github.com/redotvideo/revideo/blob/b5de67a009a55aa2768a1e178b0446b2479a0b4e/packages/renderer/client/render.ts) |
| GL Transitions, LYGIA, Three.js, GSAP, OpenColorIO | Reuse existing transitions after per-shader review, Three.js MIT compositing and the installed GSAP under its own license. LYGIA’s Prosperity/Patron terms need commercial-use review before reuse. OpenColorIO BSD-3-Clause processor is appropriate for explicit color transforms. [GL Transitions](https://github.com/gl-transitions/gl-transitions/blob/f95aa4a67716b2e05e25d480361a12d8571abdf8/transitions/CrossWarp.glsl) · [LYGIA license](https://github.com/patriciogonzalezvivo/lygia/blob/aa7580bec667100068038fbeb36fa37d961035ee/LICENSE.md) · [Three.js](https://github.com/mrdoob/three.js/blob/51054acfac921668a5224013627cecffdfc76ecd/src/renderers/WebGLRenderer.js) · [GSAP](https://gsap.com/community/standard-license/) · [OpenColorIO](https://github.com/AcademySoftwareFoundation/OpenColorIO/blob/056325d88424627381572baa039c297ec9411de3/src/OpenColorIO/Processor.cpp) |

**Decision** Retain the native LeafRay/FFmpeg timeline, the current desktop and the existing HyperFrames stack. Reuse footage intelligence, editable timelines, the render evaluator and worker recovery. Prioritize removing the desktop’s implicit agent route over installing a replacement editor. CapCut’s normal launcher is preserved. Unattended CapCut editing remains **BLOCKED** without a vendor-permitted integration.

## Independent desktop production and delivery

- **VERIFIED** The current worker uses the installed FFmpeg, AG-02 media helpers and existing template catalog. Independent production disables the old Antigravity preference and Gemini fallback. A per-production Studio checkbox permits OpenRouter for synthetic or approved public input only. Switching projects or changing the asset set clears that approval. Existing Windows credentials and CapCut launch controls are preserved.
- **VERIFIED** The production runtime denies undeclared subprocesses and network calls. A live OpenRouter image request correctly identified a synthetic blue frame using the existing free-tier model, with zero denied calls in the final probe. The controller verified zero-priced terms and the provider’s zero-cost usage response. Other audited providers remain disabled for production pending qualification.
- **VERIFIED** Delivery prepares a 1280 × 720 JPEG from a hash-verified finished video by comparing four rendered frames. The desktop exposes a local metadata draft and thumbnail save. Thumbnail guidance adapts text location and contrast to the selected frame. Tests reject preview and cross-project delivery. The draft defaults to private visibility. Its metadata uses the project title, known duration and cautious tags.
- **VERIFIED** All five original benchmark files matched the locked manifest. Only synthetic fixtures were rendered in development. One complete software smoke rendered through the existing native director in 106.0 seconds, with a degraded creative-review state. Its receipt at `D:\LeafRayData\temp\v08-software-agf8idxd\acceptance-receipt.json` records FFmpeg/FFprobe and AG-02 process participation, zero endpoints and zero denied operations.

```powershell
$python = 'D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe'
& $python -B -m unittest discover -s tests -p 'test_v08*.py' -v
& $python -B -m unittest discover -s tests -p 'test_assignment07*.py' -v
& $python -B -m unittest discover -s tests -p 'test_capcut_launcher.py' -v
& $python -B -m pip check
```

## Operator acceptance

Run `.Start-LeafRay.ps1` from this worktree. In Studio, create or select a dedicated project with the five hash-verified assets under `D:LeafRayDataproduction_evolutionenchmark_001
aw`. Select AI Auto Director and enter exactly **Use this raw footage and edit the video.** Use OpenRouter only if these assets and prompt are approved for that external route. Click Create, review the final video, and compare it to the accepted baseline before promotion. Use **Prepare Thumbnail and Metadata** on the final delivery page. Existing versions and source media stay in place.

**UNVERIFIED** Operator creative acceptance, the 600-second representative target, direct audio/transcription through an API, broader provider qualification, topic research using authorized external sources, feedback-based strategy learning, and additional renderer adoption.

**BLOCKED** Live YouTube OAuth and upload acceptance require an authorized Google Cloud project, OAuth consent and a test channel. This increment prepares local delivery assets. A durable resumable uploader is still **MISSING**. The next implementation step is to bind a private-upload permission to the exact channel and final artifact, then exercise official OAuth and resumable upload in an explicitly authorized test. [YouTube Data API upload guide](https://developers.google.com/youtube/v3/guides/implementation/uploading_a_video)
