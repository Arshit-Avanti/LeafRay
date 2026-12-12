# TEST A — MISSING INTEGRATED LEAFRAY MOTION DESIGN CAPABILITIES

**Conclusion**: **Current integrated LeafRay (`main` + `codex/cx01-production` `leafray_worker/`) IS NOT READY for original, professional motion design.**
Verified empirically against `C:\Users\Arshit Anand\.codex\worktrees\leafray-cx01\LeafRay\leafray_worker\` via live read-only probe ([TEST_A_WORKER_PROBE.json](TEST_A_WORKER_PROBE.json)).

## 01 — 11-Axis Capability Verification Matrix

| Capability | Available Dependencies (`ag02/`) | Standalone Agent-Authored Status (Test B) | Actual Integrated `leafray_worker/` Status | Exact Missing Integrated Functionality |
|---|---|---|---|---|
| **1. Custom procedural animation** | `GSAP 3.15.1`, `Three.js 0.187.0`, `HyperFrames 0.10.23` | Executable standalone (`scene.js` + CDP) | **NOT INTEGRATED** | `composition_render.py` animates only static raster/video clips (`<= 8` overlay tracks, `<= 16` keyframes/axis); `components.py` marks `hyperframes` **`blocked_until_host_isolation_verified`**. |
| **2. Advanced kinetic typography** | `Instrument Serif`, `JetBrains Mono`, `Inter`, `Noto`, `GSAP`, `HarfBuzz`, `libass` | Executable standalone (3D CanvasTexture louvers + per-glyph subpixel transforms) | **NOT INTEGRATED** | Zero worker text/glyph node, zero `.ass`/SVG/HTML kinetic text compiler in `leafray_worker/`. |
| **3. Procedural 3D geometry** | `Three.js 0.187.0` (`ExtrudeGeometry`, `InstancedMesh`, splines) | Executable standalone (`64` extruded shards + 6-blade prism + `IcosahedronGeometry`) | **UNAVAILABLE IN WORKER** | Zero 3D scene graph, camera rig, lighting, or WebGL runner inside `leafray_worker/`. |
| **4. Animated materials & lighting** | `Three.js` PBR `MeshStandardMaterial` + dynamic studio lights + GLSL shaders | Executable standalone | **UNAVAILABLE IN WORKER** | Only 2D `eq` brightness (+/-0.045) in `effects.py`. |
| **5. Complex shape transformations** | `Three.js` vertex GLSL + spline morphing + SVG stroke/path math | Executable standalone (`Chaos -> Helix -> Iris -> Fibonacci -> Optical Prism`) | **UNAVAILABLE IN WORKER** | Only fixed `fit`/`fill` bounding-box `crop` & `scale` in `composition_render.py`. |
| **6. Frame-accurate choreography** | `GSAP` deterministic `.seek(t, false)` (`540 frames @ 30fps`) | Executable standalone (`0` lint errors) | **PARTIAL (2D Clips Only)** | `composition.py` models frame/sample timing for FFmpeg clips, not sub-pixel HTML/WebGL timelines. |
| **7. Custom shader effects** | `wgpu 0.33.0` (`Vulkan` WGSL), `WebGL2` GLSL, `gl-transitions` | Executable standalone (`coreFrag` simplex crystal + portal shader + WGSL filmic pass) | **UNAVAILABLE IN WORKER** | Zero matches for `glsl`, `wgsl`, `wgpu`, or `shader` across all 34 `.py` files in `leafray_worker/`. |
| **8. Advanced compositing** | `FFmpeg 9.1` + WebGL additive/screen + `wgpu` compute | Executable standalone | **BASIC 2D ONLY** | `effects.py` exposes only 4 non-keyframed FFmpeg primitives (`video.exposure`, `video.dissolve`, `video.intro_accent`, `audio.finish`). |
| **9. Original programmable motion compositions** | `HyperFrames 0.10.23` (`lint`), Chromium CDP, TypeScript | Executable standalone (`chaos_to_creation/`) | **BLOCKED / REJECTED** | Calling `submit_production()` with `custom-video-generation` and `0` video assets raises **`ValidationError`** / **`WorkerFailure.INVALID_INPUT`** (`production.py:102`). |
| **10. Synchronized sound design** | `NumPy`, `SciPy`, `SoundFile`, `pyloudnorm`, `librosa`, `FFmpeg soxr` | Executable standalone (48 kHz procedural + CC0 foley score) | **BASIC BUS ONLY** | `audio.finish` runs static `highpass + acompressor + alimiter`; zero beat-grid foley synthesis or harmonic event cues. |
| **11. Autonomous creative planning** | Prompts / JSON specs (`MASTER_SPEC`, `creative_advice.py` mock) | **MANUAL AGENT-AUTHORED** in Test B | **NOT OPERATIONAL** | No live LLM/VLM/Antigravity agentic code generation or self-verification loop is wired into `leafray_worker/`. |
