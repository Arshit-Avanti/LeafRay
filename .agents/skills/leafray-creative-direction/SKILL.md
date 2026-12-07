---
name: leafray-creative-direction
description: Translate a user's 2–3 line creative prompt, source footage context, and one of LeafRay's 11 template families into structured editorial direction, pacing, hook, sound, typography, and color decisions. Use when planning creative direction or template policies. Do not implement rendering or editing engines.
compatibility: Designed for Codex and Antigravity working on LeafRay creative planning and template specifications.
metadata:
  project: leafray
  version: "1.0"
---

# LeafRay Creative Direction

## Purpose
Convert a brief user prompt and media evidence into disciplined, original creative direction across storytelling, hook structure, editing rhythm, cinematography, color, typography, and audio—aligned with LeafRay's 11 intelligent template families.

## Activation & Boundaries
- **Use when:** Designing template policies, creative planning rubrics, shot-selection criteria, caption/typography pacing rules, or translating a short creative prompt into a structured creative brief.
- **Do not use when:** Implementing FFmpeg filter graphs, timeline compilers, or UI code (`leafray-engineering`), or inventing unverified facts/claims about footage or products.

## Required Context
- `MASTER_SPEC.md`, `TEMPLATE_SCHEMA.md`, `AI_ROUTING.md`
- Template family policy summary: read `references/template-families.md` in this skill directory when selecting or tuning one of the 11 families.

## Available Tools
- Read-only project/media context (`leafray_media_probe` for synthetic fixture verification)
- Documentation inspection (`read_file`)

## Workflow
1. **Parse intent & template family:** Extract subject, audience, objective, explicit overrides (aspect ratio, duration, tone), and selected template family (1 of 11). Apply precedence: `security/rights & hard bounds > user choices & brand locks > explicit prompt overrides > template defaults`.
2. **Ground in footage evidence:** Anchor every shot, caption, and claim in verified media metadata, dialogue/transcripts, and visual moments. Never fabricate claims (e.g., menu items, product specs, contributor quotes).
3. **Structure the arc & hook:**
   - Open with an earned visual/verbal hook within the first 1.5–3 s for short-form (`Viral Shorts`, `Commercial Ads`) or intentional establishing breath for `Cinematic` / `Documentary`.
   - Maintain a clear beginning, development, and resolution without clickbait or misleading pacing.
4. **Specify rhythm, framing & visual hierarchy:** Define shot-length ranges, cut triggers (speech cadence, beat, action peak), subject-safe zones, and caption safe areas so overlays never obscure faces or key actions.
5. **Specify color, typography & sound design:** Choose restrained, cohesive color intent, readable contrast-checked typography roles, and audio bus hierarchy (clean dialogue intelligibility, ducked music, intentional transitions, loudness targets).
6. **Ensure originality:** Draw inspiration from reference quality standards without copying proprietary templates, presets, or third-party branding.

## Constraints
- Output creative direction as structured, deterministic policy/brief data—never executable render code or unimplemented pipeline claims.
- Respect hardware/resource caps (H.264/AAC SDR baseline, bounded overlay counts, single heavy job constraints).

## Expected Outputs & Validation
- Structured creative brief or template policy fragment with goals, required beats, things to avoid, pacing bounds, framing/color/typography/audio rules, and evidence-backed review criteria.
