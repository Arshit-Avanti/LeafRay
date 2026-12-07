---
name: leafray-design
description: Design intuitive, original, accessible desktop UI/UX specs and visual systems for LeafRay's Tauri 2 + React + TypeScript interface. Use when designing screens, workflows, layout, typography, or color tokens. Do not implement production UI code or copy third-party editor layouts.
compatibility: Designed for Codex and Antigravity planning LeafRay's Windows-first creative studio UI.
metadata:
  project: leafray
  version: "1.0"
---

# LeafRay Design

## Purpose
Preserve LeafRay's calm, focused primary creative flow—drop/select footage, enter a 2–3 line prompt, choose 1 of 11 templates, and click Generate—while designing an original, high-craft studio interface for Stage 01+ UI gates.

## Activation & Boundaries
- **Use when:** Defining UI flows, layout wireframes, design tokens, typography/color systems, accessibility checks, or visual QA criteria for LeafRay.
- **Do not use when:** Writing backend Python worker code (`leafray-engineering`), building the production desktop app during un-authorized stages, or copying proprietary CapCut/external editor chrome.

## Required Context
- `MASTER_SPEC.md`, `ARCHITECTURE.md`, `PLANS.md` (Stage 01 UI memory/seek gates: ≤450 MiB idle, ≤5 s warm launch, ≤500 ms p95 seek across 20 seeks of 540p proxy)

## Available Tools
- Documentation and design review tools; browser/visual tools only when inspecting an approved local preview

## Workflow
1. **Protect the primary 3-step workflow:** Keep the default landing surface focused on (1) media drop/picker, (2) 2–3 line prompt input, and (3) 11-template selector + Generate CTA. Progressive disclosure reveals stage status, cancellation, preview, Export, and optional Edit view (trim/split/reorder, captions, keyframes, audio) without cluttering first-run creation.
2. **Keep publishing gated:** Hide or clearly lock YouTube publishing controls until explicitly enabled and authorized (`SECURITY.md`).
3. **Establish original studio visual system:**
   - Neutral dark-room editing surfaces (`#0E1116`-range neutral slate/charcoal rather than generic purple-neon AI gradients) so footage color stays perceptually accurate.
   - One restrained primary accent for active selection/CTAs and semantic status colors (`queued`, `running`, `blocked`, `failed`, `succeeded`).
   - Clear typographic hierarchy (tabular numerals for timecodes, frame counts, and progress percentages).
4. **Enforce accessibility & responsiveness:** Keyboard navigation for transport/trim/modal controls, visible focus rings, WCAG AA text contrast (≥4.5:1), reduced-motion fallbacks, and clean scaling at standard 1080p/1440p Windows desktop sizes (with 125%/150% DPI scaling).
5. **Avoid generic AI UI anti-patterns:** No fake metrics, decorative glowing cards, unrequested dashboards, or placeholder "AI magic" spinners without real stage/progress telemetry from `leafray_worker`.

## Constraints
- Design for WebView2 + React + TypeScript packaged assets only (no localhost server dependency).
- Keep SVG/Canvas preview overlays lightweight to respect the 16 GiB shared RAM and ≤450 MiB UI+worker idle budget.

## Expected Outputs & Validation
- Concise UI/UX spec, component hierarchy, token table, or visual review checklist referencing real worker states and Stage 01 latency/memory gates.
