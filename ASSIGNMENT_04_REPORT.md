# Assignment 04/33 & AG-01 — Autonomous Production Experience & Maily-Matched Desktop Application

**VERIFIED** on Windows 11 (`Intel Core Ultra 5 125H`, Integrated Intel Graphics, `16 GiB` RAM, storage on `D:\LeafRayData`) with Python 3.12.10, PySide6 6.12.1 (`PySide6-Essentials`, `PySide6-Addons`, `shiboken6`), and pinned FFmpeg/FFprobe 9.1 inside `LeafRay.LocalDecoder`. `leafray_worker` runs `v0.5.0` (SQLite Schema v6) with ₹0 additional software or API expenditure.

## 01 — Desktop Technology Validation

Tauri 2 + React + TypeScript remains materially blocked on this host without multi-gigabyte `C:` installations (`rustc`, `cargo`, `rustup`, Visual Studio MSVC `cl.exe`/`vswhere`, and `Windows Kits\10\Lib` are absent; `C:` had `~13.89 GiB` free vs `~242.8 GiB` on `D:`). The documented **Python 3.12 + PySide6 6.12.1** shell operates with built-in Qt SVG, `QGraphicsScene`/`QGraphicsBlurEffect`, perspective `QTransform.quadToQuad`, and `QVideoSink` hardware-accelerated playback without adding Chromium/WebEngine memory or dependency overhead (`pip check` exited `0`).

## 02 — Reference Frame Analysis & Visual Fidelity Specifications

Extracted 13 frames (`850×686`, `30 fps`, `12.67 s`) from the supplied Maily Framer recording into `ref_frames/ref_sec_01..13.png` inside the session artifact folder (`ref_sec_07.png` & `ref_sec_11.png`–`13.png` show the primary blue hero showcase; `ref_sec_01.png`–`05.png` show the lower white cards, colored categorization halo, and blue footer):

- **Canvas & Atmospheric Hero**: Pure white outer gallery canvas (`#FFFFFF`) surrounding a centered rounded blue hero (`radius 30 px`) illuminated by diagonal cyan/white light shafts (`-25°`), cobalt depth shadows (`#0968E0`), and soft Gaussian blur diffusion (`scene_art.py` `render_atmospheric_blue_panel`).
- **Floating White Capsule Navigation (5-Item Simplified Architecture)**: Centered `#FFFFFF` capsule (`height 52 px`, `radius 26 px`, ambient shadow `blur=28, y=8`) housing a `34×34` glossy obsidian LeafRay icon left, clean links (`Studio`, `Projects`, `Brands`, `Settings`), and the dark glossy pill CTA right (`Activity` `#CapsuleCta`), paired with a crisp white context pill (`#HeroContextPill`) above the headline and a separate top-right **Manual Editor** button for optional fine-grained tools.
- **Typography & Dimensional Buttons**: Rounded geometric bold white hero headline (`Arial Rounded MT Bold` / `Segoe UI Variable Display` bold, `34 pt`, tight tracking `97.5%`, white sparkle shoulder ticks) above dual `46 px`-tall dimensional controls: glossy charcoal gradient `PrimaryPill` (**Vertical Studio · 9:16**) and frosted pearl `PearlPill` (**Landscape Studio · 16:9**), plus a translucent `light_on_blue` Editing/Generation switch.
- **3D Depth & Video-Production Props**: Five perspective-projected frosted porcelain/acrylic cinema frames, 9:16 reel cards, play prisms, and waveform slates (`tl_frame`, `tr_vertical`, `mr_mini`, `bl_wave`, `br_cinema`) straddling the rounded blue hero corners onto the white canvas with contact shadows and depth-of-field blur (`render_3d_prop_pixmap`).

## 03 — AG-01 Autonomous-First Architecture & Optional Manual Workspace

The AG-01 reconstruction replaces multi-tab manual navigation with a unified three-phase autonomous flow ([studio_view.py](leafray_desktop/views/studio_view.py) + [orchestrator.py](leafray_desktop/orchestrator.py)):

1. **Unified Studio Entry & Creation Workspace (Phase 0)**:
   - Dual **Vertical Studio · 9:16** (Reels, Shorts, Stories, vertical ads) and **Landscape Studio · 16:9** (YouTube, commercials, cinema, documentaries, podcasts) entry points switch studio format live.
   - Single-screen creation pipeline: (1) drop raw video, images, and optional audio; (2) select creative template (**AI Auto Director** selected by default alongside all 11 templates in a clean 3-column grid); (3) optional creative instructions with collapsible advanced settings (**Niche: Auto-Detect (In Development)** default + optional override, brand profile, target duration, platform, reference style); and primary CTA **`CREATE PROFESSIONAL VIDEO`**.
2. **Autonomous Multi-Stage Execution & Live Production Activity (Phase 1)**:
   - `AutonomousRunCoordinator` automatically executes all currently supported AppContainer worker stages without intermediate approvals: `project_save_brief` → `media_generate_proxy` → `analysis_submit` / `job_get` → `timeline_create` / `timeline_add_clip` → `timeline_render` (`h264_qsv` / CPU fallback) → `artifact_list` / `artifact_preview_path`.
   - `Production Activity` displays clean human-readable pipeline progress across Stages 01–11 (labeling unsupported autonomous intelligence stages — automatic niche inference, kinetic VFX/Whisper mastering, automated QC loop, and SEO/YouTube deliverables — honestly as `Planned (Codex)`), supports navigation away without cancelling, reconciles interrupted runs via `QSettings` + SQLite `job_list` in `recover_on_startup()`, and supports clean cancellation via `job_cancel`.
   - Honest failure gates: audio-only runs fail validation before worker launch; `Generate a Video` without footage transitions cleanly to `blocked_capability` with retry/switch options instead of simulating generative synthesis.
3. **Final Production Delivery & Optional Publishing (Phase 2)**:
   - Presents the finished output inside `VideoPreviewPlayer` (`QVideoSink`) with SHA-256 specs (`1080×1920` / `1920×1080`, bitrate, encoder), **`Save Video Copy...`**, **`Refine in Manual Timeline`**, planned natural-language revisions panel (`Planned (Codex Backend)`), and a strictly separated **Optional Publishing** section defaulting to `Private (Default)` (`Publishing Offline / Disabled`).
4. **Workspace Screens, Modes, Providers & Future Readiness**:
   - **Manual Editor Workspace** ([advanced_workspace_view.py](leafray_desktop/views/advanced_workspace_view.py)): Houses optional `Media Library`, `Footage Analysis`, `Timeline`, and `Creative Styles` tabs outside the autonomous path.
   - **Brands Workspace** ([brands_view.py](leafray_desktop/views/brands_view.py)): Local reusable brand identity presets (niche, tone, palette, platform, constraints) applied directly to Studio runs.
   - **Settings, Modes, Providers & Diagnostics** ([settings_view.py](leafray_desktop/views/settings_view.py), [engine_view.py](leafray_desktop/views/engine_view.py)): Three Operating Modes (`Fully Autonomous` default, `AI-Assisted`, `Professional Manual Editing`), Antigravity/AI provider routing panel (no plaintext secret persistence, local fallback preserved), optional RSI self-improvement opt-in controls, and isolated `Engine Diagnostics` listing operational FFmpeg/FFprobe + Codex's planned 170+ multimodal engines (**Blender explicitly excluded**).

## 04 — End-to-End Verification (Tests A–F) & Side-by-Side Comparison

- **Tests A & B (Vertical 9:16 & Landscape 16:9 Autonomous End-to-End)**: `tests/test_ag01.py` (`test_a_and_b_vertical_and_landscape_autonomous_production`) drove real UI clicks from creation to Delivery over `DesktopOperatorServer` IPC and `LeafRay.LocalDecoder`, verifying H.264/AAC outputs (`1080×1920` and `1920×1080`, `h264_qsv`, zero intermediate confirmations).
- **Tests C & E (Navigation, Restart Recovery & Manual Workspace)**: Verified navigation between `Studio`, `Projects`, `Brands`, `Activity`, `Settings`, and contextual `Manual Editor` while running and across simulated restart reconciliation (`recover_on_startup()`).
- **Test D (Honest Capability & Input Gates)**: Verified `blocked_capability` on empty `Generate a Video` runs and non-crash error handling on audio-only input.
- **Test F (Side-by-Side Reference Frame Comparison)**: Inspected `ag01_01_studio_hero.png`–`ag01_08_studio_1024x826.png` against extracted reference frames `ref_frames/ref_sec_07.png` & `ref_sec_11.png`. Resolved header crowding at `1024×826`, 4-column template tagline clipping, missing scroll-to-top on phase changes, and preview stretch pushing `Save Video Copy...` below the fold on Delivery.
  - **Unavoidable differences**: Reference video (`850×686` marketing webpage with `X` web player chrome, 3D paper mail envelopes, and Framer commercial fonts) vs interactive desktop studio (`1360×860` / `1024×826`, video/reel/waveform 3D props, local `Arial Rounded MT Bold` / `Segoe UI Variable`, and 5-item nav capsule + external project/manual controls).
- **Measured Desktop Runtime (`capture_liquid_sky.py` post-polish run)**:
  - Launch to connected worker: `3,950.4 ms`; clean shutdown (`win.close()` + `release_handles()`): `804.7 ms` (`connected_after_close = false`).
  - Idle memory: UI `162.5 MiB` WS (`112.0 MiB` private, `205.9 MiB` peak) + worker `4.3 MiB` WS (`0.8 MiB` private); active video playback: UI `826.1 MiB` WS (`797.3 MiB` private).
  - Live `QVideoSink` scrub latency across `5,034 ms` rendered vertical video: `93.63 ms` p50, `259.29 ms` p95/max.
- **Full Regression Suite & Dependency Check** (after final edit):
  - `D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`: **81 tests ran in `324.967 s` — 80 passed, 0 failed, 1 skipped** (`test_symlink`: `Symlink unavailable (1314)`).
  - `python -m pip check`: **No broken requirements found.**

## 05 — Launch Instructions & Checkpoint

```powershell
$stageTemp = 'D:\LeafRayData\temp\stage00c'
$env:TEMP = $stageTemp
$env:TMP = $stageTemp
& (Join-Path $stageTemp '.venv\Scripts\python.exe') -B leafray_desktop_app.py --data-root D:\LeafRayData
```

Committed locally for AG-01 (`leafray-ag-01`), without starting `AG-02` engine integration or exceeding ₹0 additional software/API spend.
