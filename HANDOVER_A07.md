# LeafRay Assignment 07-C handover

Branch `codex/assignment-07c` starts at `21ce9ec` and includes `e31d025`. The initial controller checkpoint is `1d8ad94`. `git log -3 --oneline` shows the current checkpoint. No V07 production job was submitted.

## CapCut launcher continuation from e5861ff

**VERIFIED** After the operator confirmed location and account eligibility independently of the VPN exit, LeafRay verified the active Proton tunnel and launched the Authenticode-valid CapCut executable at the requested installation path. The launcher PID 32044 handed off to PID 4016 running the installed 9.9.0.4252 executable. LeafRay observed a stable, responsive 1295 × 815 CapCut window with handle 1968084. This verifies ordinary desktop readiness. Project registration, internal UI automation, and service-dependent editing and export remain **BLOCKED**.

The launch receipt records Windows Proton probes, the CapCut signature probe, and the CapCut launcher. Its only network endpoint was the Proton TLS verification service. The command returned an explicit eligibility blocker without launching any child when confirmation was omitted. The receipt is retained at `D:\LeafRayData\temp\a07c-live-d1c64f19\capcut-launch-receipt.json`.

Reproduce only when CapCut is permitted in the computer's actual location and for the account. The optional `--connect-vpn` flag authorizes using Proton's existing connection configuration.

```powershell
$python = 'D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe'
& $python -B leafray_worker_cli.py application-launch-capcut --authorize --confirm-eligibility
& $python -B -m unittest discover -s tests -p test_capcut_launcher.py -v
```

## Evidence through e5861ff

### Implemented

- **VERIFIED** Local worker commands discover CapCut and Proton, validate typed instructions, route a request to an eligible engine, create immutable timeline revisions, and queue dependent preview and final jobs. The worker applies resource limits, cancellation, bounded retries, startup recovery, and idempotent job IDs. The synchronous execution option claims only jobs in that edit session.
- **VERIFIED** Application-control jobs deny undeclared Python process launches and network operations. The receipt records the actual pinned AppContainer codec launches. The separate VPN command uses a fixed Windows probe, the signed Proton launcher, the supported Connect control when available, and a TLS connection bound to the tunnel interface. The operation audits identify the controller's subprocesses and network destinations. Optional Win32 capture observes the identified client window and reports dimensions and a digest. The image pixels stay in memory. [Windows PrintWindow API](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-printwindow)
- **VERIFIED** CapCut 9.9.0.4252 was discovered, including the draft directory. The earlier draft compiler remains available for offline fixtures. Live launch, UI automation and draft database registration are gated. Public CapCut terms prohibit automated interaction with the Services, and an applicable vendor-authorized desktop interface or permission is **MISSING**. Captured shortcuts and the previous UI Automation experiment are insufficient to establish permission or reliable control. [CapCut Terms of Service](https://article.capcut.com/clause/terms-of-service) · [CapCut Desktop shortcut documentation](https://www.capcut.com/resource/capcut-desktop-tutorial)
- **VERIFIED** The native compatibility compiler consumes worker asset IDs. It maps supported trimmed ranges, sequencing, constant speed, uniform transform/opacity/rotation keyframes, named fades, and audio mixing to the V2 renderer. It blocks ambiguous or incompatible edits such as path operands, effect packs, or typography in the legacy format. A V2 composition can directly request the supported native operations.
- **VERIFIED** API planning is a separate command. It accepts approved fixture descriptions and opaque asset IDs, validates a typed composition, and performs no editing itself. The retained OpenRouter route requires the audited model, current zero prices, and a free-tier key before a single permitted inference call. The other five credential targets are listed with their audit dispositions. The prior provider audit remains available at `21ce9ec`. [OpenRouter free model rules](https://openrouter.ai/collections/free-models/) · [OpenRouter model lookup](https://openrouter.ai/docs/api/api-reference/models/get-model)

## Independent runtime verification

| Gate | Result |
| --- | --- |
| Proton installation and launch | **VERIFIED** LeafRay discovered 5.1.10 and launched the Authenticode-valid Proton AG executable. The client reached its connected UI under its existing configuration. A separate diagnostic verified the certificate handshake while bound to the Proton interface. |
| Non-India endpoint | **VERIFIED** The connected Proton UI identified a Netherlands Free server. The final watch observed two successful certificate-validated TLS handshakes bound to the tunnel. A separate capture verified the 1942×1222 client window. Earlier TLS attempts timed out, and the controller returned an unverified status for those attempts. [Proton Windows connection guide](https://protonvpn.com/support/protonvpn-windows-vpn-application) |
| CapCut service preflight and launch | **BLOCKED** Vendor permission and permitted service eligibility are unresolved. The controller performs no CapCut service request or launch while gated. |
| CapCut project load, import, editing, preview, save and export | **BLOCKED** These operations were not exercised in CapCut. Offline draft serialization is a fixture check. |
| Native fallback | **VERIFIED** LeafRay imported generated color bars and a sine tone, saved revision 1 with two cuts, a speed change, an opacity-animated overlay and audio fades, and rendered both preview and final. Each passed H.264/AAC, 480×270, 30 fps, 60 decoded video frames, duration and A/V sync checks. The receipts distinguish the requested CapCut route from the actual native engine. |
| Optional API planner | **VERIFIED** After the pre-authored run, OpenRouter generated a validated edit from synthetic descriptions at zero reported cost. The plan rendered through native QSV with the same validation checks. Preview `job-f77b23b692fd083e`, final `job-48a2f181ea545dea`. |
| No agent inference | **VERIFIED** The native preview and export receipts each contain `ffmpeg` and `ffprobe`, an empty endpoints list, and no denied operations. A separate test intentionally attempted an undeclared process launch and DNS lookup and confirmed both were rejected. |

Retained fixture and receipts are under `D:\LeafRayData\temp\a07c-live-d1c64f19`. Preview job `job-c29e00019b50bfda`, final job `job-dfe786b8aa6acdcf`. Final file SHA-256 `a69a7783dd2bbf153be342f9923fd275e90425ee310a9423ee7c3fa776507791`. All four native media files matched their published receipt hashes. `vpn-receipt.json` and `window-receipt.json` contain the Proton evidence. `planner-output.json` and `planner-production-receipt.json` capture the separate API-backed workflow. `final-engine-receipt.json` records the actual engine in each final-code job result. Replaying its request in a new CLI process returned the same job IDs and artifact digests with both attempt counts still at one. The two native jobs completed in about 3.4 seconds from first start to final completion on this fixture. Representative production latency and capacity for hundreds of queued sessions remain **UNVERIFIED**.

## Reproduction

Run in this worktree. **VERIFIED** All 8 focused tests passed after the final code change and `pip check` reported no broken requirements. The broader regression run returned 115 passed and one skipped out of 116. Windows denied symlink creation with error 1314. The full run began before the final receipt change, which was covered by the focused rerun and the live replay. The focused suite generates and imports synthetic media into a disposable local workspace. It exercises request isolation and replays the same request to verify the job IDs stay stable.

```powershell
$python = 'D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe'
& $python -B -m unittest discover -s tests -p 'test_assignment07*.py' -v
& $python -B leafray_worker_cli.py application-discover
& $python -B leafray_worker_cli.py application-providers
& $python -B leafray_worker_cli.py application-schema
```

With operator authorization for the Proton connection and live endpoint verification:

```powershell
& $python -B leafray_worker_cli.py application-vpn --authorize --connect --require-non-india --watch-seconds 10 --capture-window
```

Replay the retained native fixture using a new request ID after testing the existing receipt. Omit `--wait` to queue via the worker. Use `job-status --job-id <job>` and `job-cancel --project-id <project> --job-id <job>` against the same data root.

```powershell
$root = 'D:\LeafRayData\temp\a07c-live-d1c64f19'
& $python -B leafray_worker_cli.py --data-root $root application-run --project-id a07c-fixture --request-id a07c-reproduce-001 --instructions (Join-Path $root 'instructions.json') --wait
```

A single optional free-tier plan request for the retained synthetic brief can be run separately from local production.

```powershell
& $python -B leafray_worker_cli.py application-plan --provider 'LeafRay/OpenRouter' --brief (Join-Path $root 'planner-fixture.json') --approved-fixture
```

## Remaining work

- **BLOCKED** Live CapCut acceptance needs a vendor-permitted integration surface and validated service eligibility independently of the VPN exit. Where permitted, implement a versioned CapCut adapter, persist VPN evidence as a mandatory gate, and verify load, edit, preview, save, and native-to-CapCut export provenance through that adapter.
- **UNVERIFIED** Proton UIA Connect invocation after a genuine disconnection. The live client connected through its existing configuration. Recovery after a VPN loss and long-running monitoring need further live evidence.
- **UNVERIFIED** Screenshot-based state classification and version-specific CapCut edit features. Proton state is determined from Windows UI Automation and network evidence.
- **UNVERIFIED** Additional creative API routes, sustained queue capacity and representative production latency. Approved native intermediates can be imported as scoped overlay assets through the existing worker. The prior provider audit remains available in the branch history.
