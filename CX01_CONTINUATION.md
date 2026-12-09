# CX-01 continuation · 2026-12-09

## Recovery and ownership

**VERIFIED** The audit's 85-test log recorded an idle-versus-succeeded restart assertion and a Windows sharing violation on the finished MP4. The AG-01 integration checkpoint **3438632** shuts the bridge down before Qt releases playback sinks. The recovery test waits for durable state and verifies that the reopened artifact can be exported with its original SHA-256. The recovery gate ran 7 tests and all passed. See [TESTING.md](TESTING.md).

The worker runs in the existing Stage 00-C environment. AG-02 source and assets were reviewed at **8c0435a** in the separate Antigravity worktree. Its active Python, Node, shader and contract files were kept separate. The audit inventory and capability counts describe reported coverage. The evidence below updates individual implementations only.

## Provider verification

| Route | Verified evidence | Production status |
| --- | --- | --- |
| Antigravity account and CLI | Version 1.5.25. Official quota command returned a positive weekly and five-hour Hydrogen balance. The model list identifies gemini-4-hydrogen-low. ACP initialize returned protocol 1 and the Antigravity agent identity. | ACP transport and quota metadata VERIFIED. A headless nonce timed out and the pinned operator probe exited with a CLI failure. Live inference UNVERIFIED. Use the reviewed JSON handoff. |
| Gemini Developer API | The operator confirmed billing-disabled Free-tier eligibility and authorized one text-only synthetic request. The exact Generic Credential lookup returned Win32 1168 and the adapter stopped before HTTP. | BLOCKED until the operator adds the confirmed key as a Generic Credential named LeafRay/GeminiFree. The probe remains unspent. |
| Existing MCP | Stage 00-C evidence and retained local protocol tests. | LeafRay tool access is separate from Antigravity inference. |

The one-shot Antigravity check uses an empty local workspace, a pinned executable, a reduced environment, explicit tool denials and disabled AI credit fallback for the session. A Windows Job Object provides subprocess cleanup. The worker production graph remains offline by default. The verified ACP call initialized the protocol without sending a model prompt. [Antigravity headless](https://antigravity.google/docs/cli/headless/) · [ACP](https://antigravity.google/docs/ide/extensions/acp/) · [CLI permissions](https://antigravity.google/docs/permissions/)

## Implemented production path

- **VERIFIED** Director policy 2 ranks time-coded shots by the measured quality and motion evidence. It can take multiple distinct shots from an asset, filter black or blank alternatives, avoid exact duplicate sources in montage and trim continuity-oriented material at measured audio boundaries. Output retains chronology, per-shot reasons, opening/development/closing positions and the immutable policy version. Existing queued policy-1 jobs and request replays keep their original policy.
- **VERIFIED** Cross-dissolves require neighboring shots with compatible luminance and low motion. Matching-aspect footage can fill the canvas. Fill is conservative when subject location is uncertain. Intro accents require an explicit brand and a supported template.
- **VERIFIED** Final rendering can apply bounded gain based on EBU R128 loudness and true-peak measurements from the validated preview. Technical inspection reports the measured result. This is gain matching with a peak ceiling, plus existing source-gain and compressor/limiter processing.
- **VERIFIED** For compatible tagged limited-range Rec.709 material, the restaurant policy can use a hash-pinned AG-02 17-point look, resampled to a 25-point Hald table. FFmpeg receives a generated RGB table by inherited handle inside AppContainer. Export verifies the Rec.709 VUI fields. Mixed, untagged and HDR inputs do not meet this look's eligibility gate.
- **VERIFIED** The worker can import the pinned AG-02 documentary WebM into a disposable D: project and composite its VP9 alpha through the V1 timeline. Visual inspection showed embedded benchmark labels and small text in portrait, so the component is restricted to technical fixtures. The supported CLI takes a component ID and imports fixed, hashed media. The source's producer and checkpoint remain in the catalog.
- **BLOCKED** Live HyperFrames execution requires a verified browser filesystem, network and subprocess boundary. The pre-rendered overlays supply an incremental integration route. Free-form semantic planning, ASR, dynamic multilingual caption integration and creative evaluation remain unavailable. Creative quality awaits the operator's actual footage.

## Synthetic technical evidence

These checks validate the components under controlled conditions. They are separate from the visual quality acceptance gate.

- Reproducible fixture harness at D:\LeafRayData\temp\cx01-continuation-color-check.py. Receipts and source fixtures at D:\LeafRayData\temp\cx01-continuation-evidence-el5mta9_\receipts.json.
- Landscape grade test. The 5-second source contains black for the first second and two measured shots. The director selected 1.000–3.000 s and 3.000–5.000 s, used a hard cut and omitted the unbranded intro accent. The 1920×1080 H.264/AAC export is 4.000 s of video at 30 fps. CPU encode took 14.250 s and peaked at 525.2 MiB of codec job memory. Output measured −14.7 LUFS and −13.9 dBTP. Output: D:\LeafRayData\temp\cx01-continuation-evidence-el5mta9_\data\projects\editorial-fixture\outputs\job-c09121d2ce00f9b1.mp4.
- AG-02 alpha test. At a sampled point in the 960×540 preview, 11,972 of 14,400 pixels remained within four RGB difference levels of the original background and 1,837 changed by at least 28 levels. CPU encode took 1.438 s and peaked at 163.1 MiB. Output: D:\LeafRayData\temp\cx01-continuation-evidence-el5mta9_\data\projects\overlay-fixture\outputs\job-1dc6d1643f367e32.mp4.

## Continuation

Use the current desktop Create Video path with an explicitly approved folder under D:\LeafRayData containing three to eight original clips of one restaurant, product, talking-head or personal-branding subject. The acceptance run should have enough footage for a coherent 20–45 second edit and should include source audio. Keep the footage local. Compare the storyboard to the media and inspect the actual cuts, speech continuity, framing, color, typography and audio in each applicable aspect ratio. The approved AG-02 benchmarks directory contains finished renders and their pre-master HyperFrames intermediates. The confirmed Gemini probe still needs the designated local credential. The real-camera acceptance needs camera originals or explicit approval to use publicly licensed camera footage.


### Portrait verification

The 1080×1920 restaurant-policy master used QSV and passed Rec.709 verification. Encode time was 9.968 s and peak codec-job memory was 283.3 MiB. The 540×960 alpha preview used QSV at 2.968 s and peaked at 281.1 MiB. Comparing the preview with a geometry-matched background, 13,521 of 14,400 pixels stayed within four RGB levels and 570 changed by at least 28. Retained files and receipts are at D:\LeafRayData\temp\cx01-continuation-evidence-su8sg3fe\verified-receipts.json.
