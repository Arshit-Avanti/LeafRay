# Assignment 04/33 — Strict Reference-Matched UI Reconstruction & Functional Desktop Application

**VERIFIED** on Windows 11 (`Intel Core Ultra 5 125H`, Integrated Intel Graphics, `16 GiB` RAM, storage on `D:\LeafRayData`) with Python 3.12.10, PySide6 6.12.1 (`PySide6-Essentials`, `PySide6-Addons`, `shiboken6`), and pinned FFmpeg/FFprobe 9.1 inside `LeafRay.LocalDecoder`. `leafray_worker` runs `v0.5.0` (SQLite Schema v6) with ₹0 additional software or API expenditure.

## 01 — Desktop Technology Validation

Tauri 2 + React + TypeScript remains materially blocked on this host without multi-gigabyte `C:` installations (`rustc`, `cargo`, `rustup`, Visual Studio MSVC `cl.exe`/`vswhere`, and `Windows Kits\10\Lib` are absent; `C:` had `~13.89 GiB` free vs `~242.8 GiB` on `D:`). The documented **Python 3.12 + PySide6 6.12.1** shell operates with built-in Qt SVG, `QGraphicsScene`/`QGraphicsBlurEffect`, perspective `QTransform.quadToQuad`, and `QVideoSink` hardware-accelerated playback without adding Chromium/WebEngine memory or dependency overhead (`pip check` exited `0`).

## 02 — Reference Frame Analysis & Measurable Specifications

Extracted 13 frames (`850×686`, `30 fps`, `12.67 s`) from the supplied Maily Framer recording into `ref_frames/ref_sec_01..13.png` inside the session artifact folder (`ref_sec_07.png` & `ref_sec_11.png`–`13.png` show the primary blue hero showcase; `ref_sec_01.png`–`05.png` show the cards, colored categorization halo, and blue footer):

- **Canvas & Atmospheric Hero**: Pure white outer gallery canvas (`#FFFFFF`) surrounding a centered rounded blue hero (`radius 30 px`) illuminated by diagonal cyan/white light shafts (`-25°`), cobalt depth shadows (`#0968E0`), and soft Gaussian blur diffusion (`scene_art.py` `render_atmospheric_blue_panel`).
- **Floating White Capsule Navigation**: Centered `#FFFFFF` capsule (`height 52 px`, `radius 26 px`, ambient shadow `blur=28, y=8`) housing a `34×34` glossy obsidian LeafRay icon left, minimal borderless links center, and a dark glossy pill CTA right (`#CapsuleCta`), paired with a crisp white context pill (`#HeroContextPill`) above the headline.
- **Typography & Dimensional Buttons**: Rounded geometric bold white hero headline (`Arial Rounded MT Bold` / `Segoe UI Variable Display` bold, `34 pt`, tight tracking `97.5%`, white sparkle shoulder ticks) above dual `46 px`-tall dimensional controls: glossy charcoal gradient `PrimaryPill` (**Vertical Studio · 9:16**) and frosted pearl `PearlPill` (**Landscape Studio · 16:9**), plus a translucent `light_on_blue` Editing/Generation switch.
- **3D Depth & Video-Production Props**: Five perspective-projected frosted porcelain/acrylic cinema frames, 9:16 reel cards, play prisms, and waveform slates (`tl_frame`, `tr_vertical`, `mr_mini`, `bl_wave`, `br_cinema`) straddling the rounded blue hero corners onto the white canvas with contact shadows and depth-of-field blur (`render_3d_prop_pixmap`).

## 03 — Complete Application Reconstruction & Side-by-Side Comparison

Every view in [leafray_desktop](leafray_desktop/__init__.py) applies the same pure-white stage, rounded display headings, borderless ambient-shadowed surfaces, dimensional controls, and saturated blue `AtmosphericBanner` headers:

| Screen / Module | Reconstructed Presentation |
| --- | --- |
| **Opening Experience** ([home_view.py](leafray_desktop/views/home_view.py)) | Pure white canvas → Volumetric blue hero with 5 corner-breaking 3D props + Vertical 9:16 (black) & Landscape 16:9 (pearl) CTAs → 3 white cards with saturated blue atmospheric headers (`AI Video Editing`, `AI Video Generation`, `Project Library`) → Glowing colored niche pills (`Podcast`, `Food & Cafe`, `Viral Shorts`, `Cinematic`) → Recent Creations → Radiant blue `LEAFRAY` footer. |
| **Vertical (9:16) & Landscape (16:9) Studios** ([create_video_view.py](leafray_desktop/views/create_video_view.py)) | Saturated blue `AtmosphericBanner` hosting `light_on_blue` Editing/Generation switcher, raw footage dropzone & thumbnails, optional brief, **Niche: Auto-Detect (In Development)** pill with optional progressive-disclosure override, and 11-template strip. |
| **Media Library & Footage Analysis** ([media_view.py](leafray_desktop/views/media_view.py), [analysis_view.py](leafray_desktop/views/analysis_view.py)) | AppContainer JPEG thumbnails, 540p proxy prep, `QVideoSink` rounded playback (`video_player.py`), source-clock shot/audio strip, and honest semantic roadmap tab. |
| **Timeline, Styles, Projects, Activity & Settings** ([timeline_view.py](leafray_desktop/views/timeline_view.py), [styles_view.py](leafray_desktop/views/styles_view.py), [projects_view.py](leafray_desktop/views/projects_view.py), [activity_view.py](leafray_desktop/views/activity_view.py), [settings_view.py](leafray_desktop/views/settings_view.py), [engine_view.py](leafray_desktop/views/engine_view.py)) | Revisioned trim/split/reorder/fade & QSV/CPU render, 11-style & project `AtmosphericBanner` galleries, unified Render Queue + Output History SHA-256 export copy, reduced-motion accessibility toggle, and isolated PID/schema/RAM diagnostics. |

### Side-by-Side Comparison & Unavoidable Differences
Captured 14 verification screenshots across `1360×860`, `1024×826` (`850×686` aspect match), and `1024×680` (`maily_01_home.png`–`maily_11_projects.png` + `maily_ref_ratio_1024x826.png` vs `ref_frames/ref_sec_01..13.png`) outside Git in the artifact folder:
- **Iteration fixes caught via visual loop**: Resolved a parent `#FFFFFF` QSS scroll-body cascade that had washed out blue hero backdrops and dark buttons, added `QWidget#WhiteScrollBody`, eliminated hero/halo multi-line subtitle clipping (`line-height` QSS bug), expanded prop corner overhang (`_HERO_PAD_X = 72`), and tuned `light_on_blue` segment contrast.
- **Unavoidable differences explained**: (1) Reference frames show a `850×686` marketing website scrolling video (`X` player bar at bottom) with 3D paper mail envelopes and 4 nav items, whereas LeafRay is an interactive `1360×860`/`1024×680` desktop video production studio requiring 9 workspace links (`Activity` CTA + project switcher/settings controls) and custom video/reel/waveform 3D props; (2) Typography uses locally installed Windows `Arial Rounded MT Bold` / `Segoe UI Variable` rather than commercial Framer web fonts (`₹0` policy).

## 04 — Worker Preservation, Verification & Benchmarks

All `leafray_worker` boundaries remain intact: Schema v6 `project_briefs`, parent-PID-pinned HMAC `DesktopOperatorServer` (`desktop_ipc.py`) isolated from MCP `WorkerPipeServer`, AppContainer codec sandboxing (`LeafRay.LocalDecoder`), QSV + `libx264` fallback (`compiler.py` `settb=1/{target_fps}`), transient `RESOURCE_BLOCKED` drain retry (`worker.py`), and `clear_media()` handle release on shutdown.

- **Measured Desktop Runtime (`capture_liquid_sky.py` E2E run)**:
  - Launch to connected worker: `1,693.4 ms` (`1.69 s`); clean shutdown (`win.close()`): `378.5 ms` (`connected_after_close = false`).
  - Idle memory: UI `167.2 MiB` WS (`116.8 MiB` private) + worker `4.2 MiB` WS (`0.8 MiB` private); active loaded video playback: UI `494.2 MiB` WS (`455.2 MiB` private).
  - Live `QVideoSink` scrub latency (15 seeks across `2,500 ms` clip): `19.49 ms` p50, `46.57 ms` p95/max.
- **Full Regression Suite & Dependency Check** (after final edit):
  - `python -B -m unittest discover -s tests -v`: **78 tests ran in `171.986 s` — 77 passed, 0 failed, 1 skipped** (`test_symlink`: `Symlink unavailable (1314)`).
  - `python -m pip check`: **No broken requirements found.**
- **Honest Boundaries**: Automatic niche detection, autonomous AI cut generation, generative synthesis, captions, thumbnails, SEO, and YouTube publishing remain **In Development / Planned** without fake behavior.

## 05 — Launch Instructions & Checkpoint

```powershell
$stageTemp = 'D:\LeafRayData\temp\stage00c'
$env:TEMP = $stageTemp
$env:TMP = $stageTemp
& (Join-Path $stageTemp '.venv\Scripts\python.exe') -B leafray_desktop_app.py --data-root D:\LeafRayData
```

Committed locally and tagged `leafray-assignment-04`. Pending operator visual review before proceeding to Assignment 05.
