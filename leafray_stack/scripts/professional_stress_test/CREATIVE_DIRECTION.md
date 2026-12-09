# CREATIVE DIRECTION — KAVIR ROASTERY (36-SECOND COMMERCIAL STRESS TEST)

## 01 — Creative Concept & Brand Identity
- **Campaign Title**: *Taste the Craft* (`KAVIR ROASTERY — Single-Origin Highland Espresso`)
- **Duration / Cadence**: `36.00 seconds` (`1,080 frames @ 30.00 fps`)
- **Formats**: Aspect-adapted independently for **9:16 Vertical (`1080×1920`)** and **16:9 Widescreen (`1920×1080`)** — using native portrait camera plates for `9:16` and native landscape camera plates for `16:9`, with OpenCV Lucas-Kanade dynamic reframing where cross-aspect hero shots bridge both masters.
- **Template Lineage**: Built on **Commercial Ads + Restaurant & Food + Cinematic** hybrid policy (`leafray-creative-direction`).
- **Studio Reference Principles Applied (Zero Copied Assets)**:
  - **BUCK & Ordinary Folk**: Tactile physical material honesty, eased overshoot/settle curves, negative-space restraint around key focal subjects, clean hairline graphic leaders rather than heavy card boxes.
  - **ManvsMachine & Tendril**: Macro sensory texture escalation (matte dark beans → brass mechanical crank → glossy bottomless tiger-stripe espresso crema → translucent warm amber halation).
  - **Territory Studio**: Subtly motion-tracked monospace micro-telemetry (`92°C · 9.0 BAR`) anchored directly onto live physical pouring/basket coordinates via OpenCV optical flow rather than corner dashboards.

## 02 — Beat-Synchronized Narrative Storyboard (`100.45 BPM` Grid)

| Beat Window | Frames (`30fps`) | Editorial Technique | 16:9 Source Plate | 9:16 Source Plate | VFX / Color / Motion Overlay | Sound Layer |
|---|---:|---|---|---|---|---|
| **0.000 → 4.233s** *(Hook)* | `127f` | Calm tactile macro establish + L-cut into grind | `coffee_mill_beans_ccby3.webm` (`4.10s`) | Center-macro crop `coffee_mill_beans_ccby3.webm` | `WebGPU WGSL` halation + grain + `luxury_warm_editorial` LUT + SVG animated crest **`KAVIR`** | `Warm Sunset` guitar intro + tumbling roasted beans (`WWS CoffeeRoaster`) |
| **4.233 → 7.333s** | `93f` | Cutting on clockwise hand motion + `1.28x` speed ramp | `coffee_mill_beans_ccby3.webm` (`16.0s` brass mill) | Center-macro burr mill (`16.0s`) | Crisp warm contrast grade | **J-cut** (`-350ms` pre-roll) mechanical grinder crunch (`Coffee grinder.ogg`) |
| **7.333 → 7.833s** *(Trans A)* | `15f` | Motivated whip-pan camera push on beat 11 | **WebGL2 `whip_pan_blur.glsl`** (moving frames) | **WebGL2 `whip_pan_blur.glsl`** (moving frames) | Directional 12-tap optical smear | `whoosh_clean_045s.wav` |
| **7.833 → 11.433s** | `108f` | Preparation intensity cut (`1.10x` cadence) | `7488717.mp4` (leather-apron tamper press) | `7487673.mp4` (brass grouphead lock-in) | Luma-matched exposure lift + espresso contrast | Cafe ambience bed + subtle room tone |
| **11.433 → 16.233s** | `144f` | Breathing craft beat + gentle push | `7488719.mp4` (barista craft + `Ken Burns 1.07x`) | `7488720.mp4` (gooseneck bloom swirl) | **9:16 OpenCV LK-tracked D3 hairline HUD** (`92°C · SLOW BLOOM`) | Music phrase lift (`Warm Sunset` harmonic swell) |
| **16.233 → 21.033s** | `144f` | Peak sensory extraction (`1.18x` speed ramp) | `7487671.mp4` (`unsharp` + bottomless macro) | `7487674.mp4` (portrait bottomless pull) | **`WebGPU WGSL`** amber halation + **`16:9` LK-tracked D3 curve** (`9.0 BAR · 28s`) + `sub_impact` | Real pressurized espresso extraction hiss (`Espresso machine.ogg`, music sidechain-ducked) |
| **21.033 → 21.633s** *(Trans B)* | `18f` | Optical zoom + RGB pulse bridge on beat 34 | **WebGL2 `chromatic_pulse_transition.glsl`** | **WebGL2 `chromatic_pulse_transition.glsl`** | Radial zoom dispersion (0 strobing) | `whoosh_clean_045s.wav` |
| **21.633 → 25.833s** | `126f` | Tactile porcelain pour | `coffee_mill_beans_ccby3.webm` (`261.2s` scale pour) | `7488728.mp4` (`5.8s` porcelain pour) | Warm appetizing LUT + highlight shoulder preserve | Real ASMR porcelain pour foley extracted from `coffee_mill_beans` + `highpass/afftdn` |
| **25.833 → 30.633s** | `144f` | Crema richness + masked editorial statement | `coffee_mill_beans_ccby3.webm` (`205.2s` crema bubble) | `7488726.mp4` (`8.2s` plunger bloom) | **Masked kinetic phrase**: *Roasted slow. Poured for the first sip.* | Sidechain releases into full acoustic cadence |
| **30.633 → 36.000s** *(Resolve)* | `161f` | Servings push-in + brand lockup | `7487669.mp4` (`VidStab` 2-pass + Ken Burns) | `7487669.mp4` (`VidStab` + **LK cup-tracked crop**) | **Three.js WebGL2 metallic gold orbital arc** + `KAVIR ROASTERY · Taste the Craft.` endplate | `callout_chime_065s` glint + acoustic tail fade (`-14.0 LUFS` EBU R128 master) |

## 03 — Typography & Palette Architecture
- **Display Serif**: `Instrument Serif` (Regular & Italic, SIL OFL) — editorial poise without thick geometric weight clashing over macro foam and brass reflections.
- **Technical Monospace**: `JetBrains Mono` (tabular tracking `0.16em–0.34em`) — extraction metrics (`92°C`, `9.0 BAR`) with zero numeric bounce.
- **UI Sans**: `Inter` Variable (SIL OFL) — secondary descriptors kept subordinate and high-contrast.
- **Color Palette Anchors** (derived from `footage_intelligence_report.json` K-means clustering across real shots):
  - Roasted Umber `#180A06` / Soft Espresso `#513E37`
  - Champagne Crema Accent `#DFB574` / Steamed Ivory Ink `#F7F3EC`
  - Subtle soft linear top/bottom scrims only (`rgba(9,9,11,0.58–0.84)`) — **zero opaque SaaS cards**.
