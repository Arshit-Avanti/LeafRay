# LeafRay product brief

LeafRay is a Windows-first autonomous creative production platform. A user supplies raw footage, a two- or three-line creative prompt, and one of 11 intelligent templates. The intended output is a polished video with appropriate visual effects, motion graphics and captions, plus a thumbnail and SEO metadata. YouTube publishing is optional and requires user approval.

The laptop is the initial rendering and validation target. The product must operate at ₹0 additional software and API expenditure. Explore Codex, Google Antigravity, Gemini Developer API free tiers, shared local MCP tools, local multimedia engines, and specialized agents only where each adds value and meets the cost and privacy constraints. Retain local rendering, previews, and exports when optional AI or publishing is unavailable.

Stage 00-A covers environment, integration surfaces, feasibility, and project documentation. Template definitions, quality targets, architecture, production deployment and implementations remain future work. See [DECISIONS.md](DECISIONS.md).

## CX-01 product target

The product targets 1,100 meaningful capabilities, 120+ technologies, eleven adaptive production templates and two studios, 9:16 and 16:9. Every registry entry is tracked by stable ID, engine, supported parameters, dependencies, hardware and security requirements, license, implementation status, validation criteria and evidence. Parameter variants and aliases share the underlying capability record. [CX-01 implementation status](CX01_REPORT.md)

| Production category | Capability target |
| --- | ---: |
| Professional cutting and editing | 80 |
| Advanced transitions | 100 |
| Visual effects and compositing | 120 |
| Motion graphics and animation | 150 |
| Color correction and grading | 65 |
| Audio production and sound design | 85 |
| Footage understanding | 50 |
| Tracking, masking and stabilization | 50 |
| Captions and typography | 60 |
| Video generation and enhancement | 60 |
| Creative composition and storytelling | 80 |
| Rendering and quality control | 50 |
| Advanced procedural 3D graphics | 60 |
| Reference-based creative production | 40 |
| Autonomous custom effect creation | 50 |

### Technology candidates

- Core production: FFmpeg, FFprobe, HyperFrames, Remotion, MLT Framework, GStreamer, libopenshot, VapourSynth, PyAV and MoviePy.
- Motion: GSAP, Three.js, PixiJS, Anime.js, Motion Canvas, Lottie, p5.js, D3.js, Motion and Theatre.js.
- Compositing: Skia, resvg, ThorVG, rlottie, Cairo, Paper.js, Fabric.js, Konva.js, SVG.js and tiny-skia.
- Effects: frei0r, GL Transitions, LYGIA, regl, glslify, OpenFX, VidStab, libplacebo, zimg and AviSynth+.
- Analysis: OpenCV, PySceneDetect, scikit-image, NumPy, SciPy, Pillow, ImageMagick, libvips, imageio and Mahotas.
- Color: OpenColorIO, ACES, OpenImageIO, OpenEXR, Little CMS, LibRaw, Colour Science, libpng, libjpeg-turbo and libwebp.
- Sound processing: librosa, Rubber Band, SoundTouch, Essentia, aubio, SoX, libsoxr, libsamplerate, SpeexDSP and libebur128.
- Audio engineering: LADSPA, LV2, Vamp Plugin SDK, JUCE, miniaudio, PortAudio, libsndfile, FFTW, KissFFT and opus-tools.
- Typography: libass, HarfBuzz, FreeType, FontTools, Noto Fonts, Pango, ICU, FriBidi, pysubs2 and Subtitle Edit.
- Acceleration: Intel Quick Sync, oneVPL, Direct3D 11, D3D11VA, ANGLE, wgpu, Vulkan, OpenGL, WebGPU and Chromium.
- Export: libx264, libx265, SVT-AV1, libaom, libvpx, libopus, FLAC, GPAC, Bento4 and MKVToolNix.
- Quality and interchange: OpenTimelineIO, MediaInfo, VMAF, QCTools, ExifTool, BWF MetaEdit, Playwright, Puppeteer, libyuv and OpenJPEG.
- Supporting technologies and metrics: Pydantic, SQLite, SSIM, PSNR, pytest, Hypothesis and psutil.

FFmpeg remains the authoritative multimedia engine. HyperFrames is the priority programmable composition engine, with Remotion conditional on licensing. Other candidates enter through scoped adapters once availability, license, resource bounds, compatibility and runtime evidence are established.
