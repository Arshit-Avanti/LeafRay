# Assignment 05 Capability & Technology Audit Report

Run via `leafray_stack/scripts/audit_capabilities_truth.py` (`schema_version = "3.0-audited"`).

## Anti-Inflation Audit Summary (1,100 Capabilities)

Every capability in `Validated in autonomous production`, `Integrated into LeafRay`, or `Ready for Codex integration (Tested)` now requires an explicit file path and verified source symbol/token witness on disk (`DISTINCT_IMPL_SYMBOLS = 195`, zero aliases, zero blanket catch-all mappings).

| Status | Pre-Audit (Inflated) | Post-Audit (Verified) | Notes |
| --- | --- | --- | --- |
| Validated in autonomous production | 48 | 103 | Expanded via V2 composition/multibus/blend/subcomp, OCIO+WGSL 16-bit Hald, CreativeProgrammer GLSL/WGSL/Three.js/HTML, librosa onsets, MediaInfo QC, and calibration/eval gates |
| Integrated into LeafRay | 268 | 68 | Removed unverified catch-alls (`composition_engine.py` x109, `research_director.py` x57, `custom_capability.py` x25) and misattributed rows |
| Ready for Codex integration (Tested) | 278 | 24 | Removed blanket `capability_families.py` catch-alls (x268); retained exact tested functions |
| Tested independently | 20 | 0 | Consolidated into witness-verified statuses or demoted to Underlying/Defined |
| Underlying technology available | 326 | 525 | Honest baseline for installed engines awaiting direct discrete capability paths |
| Defined only | 130 | 350 | Honest specification baseline |
| Partially implemented | 7 | 7 | Unchanged |
| Blocked | 23 | 23 | Hardware/licensed/cloud exclusions preserved |
| **Total** | **1,100** | **1,100** | Exact accounting across all 15 categories |

## Integrated Production Technologies (`28 / 132`)

Active verified technologies (`Integrated into LeafRay`): `ffmpeg`, `ffprobe`, `qsv`, `libx264`, `libvpx`, `pydantic`, `sqlite`, `pyside6`, `mcp_sdk`, `pyav`, `opencv`, `pyscenedetect`, `numpy`, `pillow`, `librosa`, `libebur128`, `opencolorio`, `wgpu`, `webgpu`, `chromium`, `playwright`, `gsap`, `threejs`, `gl_transitions`, `hyperframes`, `otio`, `mediainfo`, `colour_science`.
