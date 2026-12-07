# Creative template schema

**PROPOSED** A template is a versioned policy that maps a prompt and measured footage characteristics to planning constraints, defaults and preferences. Any generated timeline still validates against capabilities, media rights, user settings and [AI routing](AI_ROUTING.md). One registry and validator serve both deterministic and optional AI planning.

| Object | Required fields and validation |
| --- | --- |
| Identity | `schema_version` major/minor, immutable `id` slug, `revision` positive integer, `name`, `description`. Reject unsupported major versions. |
| Objectives | Ordered `goals[]`, `required_beats[]`, `avoid[]`, and pacing profile with target duration range, shot-length range, beat priority and allowed overlaps. |
| Visual language | Composition, framing, subject-safe zones and aspect hints, color intent and approved grade IDs, typography roles with approved font IDs, size bounds and caption safe areas. |
| Effects and audio | Approved transition, effect and motion graphic IDs, optional transition durations and intensity bounds. Audio bus policy defines dialogue/music balance, ducking, loudness targets, reference units and allowed sources. |
| Output and branding | Allowlisted output profile IDs and caption modes. Brand prefs use local asset IDs, palette, approved fonts and protected elements. Enforce preview/export dimensions and clip durations. |
| Prompt overrides | Allowlisted paths, type, ranges and priority. Precedence is project security/rights and hard bounds, then user choices and brand locks, then explicit allowed prompt overrides, then template defaults. Record conflicts and downgrade unsupported controls. |
| Quality | Technical checks and creative rubrics with thresholds, correction budget and review triggers. Each creative score records the evidence or the human decision. |
| Resources | Maximum resolution, duration, overlays, model downloads, local/remote calls, per-stage deadline and fallback policy. Scheduler policy and current headroom can lower limits. |

Example policy fragment:

```json
{
  "schema_version": "1.0",
  "id": "viral-shorts",
  "revision": 1,
  "pacing": { "target_duration_s": [15, 45], "shot_length_s": [0.5, 3.0] },
  "output_profiles": ["vertical-1080p-h264"],
  "prompt_overrides": { "pacing.target_duration_s": "narrow_range" },
  "quality": { "caption_safe_area": true, "max_correction_cycles": 1 },
  "resources": { "heavy_slots": 1, "remote_requests": 0 }
}
```

| Family | Adaptive policy |
| --- | --- |
| AI Auto Director | Selects pacing and style from intent, footage, dialogue and shot coverage. Produces a coherent beginning, development and ending. |
| Viral Shorts | Prioritizes an early hook, vertical subject framing, readable captions and short beats around speech or actions. |
| Cinematic | Preserves intentional movement and quieter beats, uses restrained grading and audio continuity. |
| Commercial Ads | Surfaces approved product benefits, supporting evidence, brand blocks and an explicit CTA. Flags unsupported claims. |
| Restaurant and Food | Highlights texture, presentation, preparation and venue context. Protects appetizing color and avoids invented menu facts. |
| Podcast | Builds around speaker cadence, long-form sections, clean dialogue, captions and optional excerpts. |
| Personal Branding | Favors voice, identity cues, consistent typography and brand-safe recurring graphics. |
| Educational | Aligns chapters, diagrams, labels and summaries with spoken explanations and readable pacing. |
| Documentary | Preserves context, chronology, attribution, contributor permissions and evidence-led narration. |
| High-Energy Motion | Uses beat-aware cuts and modular typography, with intensity caps and accessibility constraints. |
| Custom Video Generation | Builds a storyboard using supplied media, type, shapes, procedural motion and licensed reusable assets. Local AI asset/video generation is capability-gated, with motion-graphics or storyboard fallback. |
