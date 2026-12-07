# Local MCP startup and client evidence

## Startup

Stage 00-C verified the local data root against discovered OneDrive roots and existing reparse points. The synthetic fixture is under `D:\LeafRayData\projects\stage00c\media`, and the Python 3.12.10 environment is under `D:\LeafRayData\temp\stage00c\.venv`. The active Antigravity registration is in the user's local profile.

From the source checkout, run the following to recreate a missing environment or fixture in a previously validated local-only data root. Do not use a private clip in its place. FFmpeg's `-n` avoids overwriting an existing fixture.

```powershell
$stageTemp = 'D:\LeafRayData\temp\stage00c'
$project = 'D:\LeafRayData\projects\stage00c'
$media = Join-Path $project 'media'
$fixture = Join-Path $media 'synthetic.mp4'
$venv = Join-Path $stageTemp '.venv'
$python = Join-Path $venv 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    py -3.12 -m venv $venv
}
& $python -m pip install -r requirements-mcp.txt
if (-not (Test-Path -LiteralPath $fixture)) {
    ffmpeg -hide_banner -nostdin -loglevel error -n -f lavfi -i 'testsrc2=size=160x90:rate=12:duration=1' -f lavfi -i 'sine=frequency=440:sample_rate=48000:duration=1' -map 0:v -map 1:a -c:v libx264 -threads 1 -c:a aac -ac 1 -movflags +faststart $fixture
}
$entry = (Resolve-Path -LiteralPath 'leafray_mcp_server.py').Path
$probe = (Get-Command ffprobe).Source
$digest = (Get-FileHash -LiteralPath $fixture -Algorithm SHA256).Hash.ToLowerInvariant()
$serverArgs = @('-E','-s','-B',$entry,'--project-root',$project,'--fixture-sha256',$digest,'--ffprobe',$probe)
& $python @serverArgs
```

Run the launcher directly only to start an MCP stdio session or use [TESTING.md](TESTING.md) to drive it. It waits for a client when stdin stays open. Keep the hash tied to a fixture generated in this stage. A replaced clip requires a new approved fixture and updated trusted launch configuration.

## Configuration examples

Use absolute paths for the executable and the launcher. Replace placeholders below with the values from startup. For a disposable Codex run, put the example in a fresh `CODEX_HOME\config.toml` and set that environment variable only in the test terminal. A trusted project's `.codex/config.toml` is also documented. Leave the user's existing configuration in place. If later merging entries into an existing config, back it up, merge only the `leafray` entry and start a fresh client session to load it. [Codex MCP](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)

```toml
[mcp_servers.leafray]
command = 'D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe'
args = ['-E', '-s', '-B', '<absolute-path-to-leafray_mcp_server.py>', '--project-root', 'D:\LeafRayData\projects\stage00c', '--fixture-sha256', '<approved-synthetic-sha256>', '--ffprobe', '<absolute-ffprobe-path>']
startup_timeout_sec = 15
tool_timeout_sec = 8
required = true
```

Antigravity documents `.agents/mcp_config.json` for a folder attached to a project and `~/.gemini/config/mcp_config.json` for the shared personal profile. The workspace-only entry was tried first. The active desktop had no LeafRay cache, and the default-profile `agy mcp list` did not show it. The standalone/global MCP list is separate from workspace discovery. This correction uses the normal profile's `%USERPROFILE%\.gemini\config\mcp_config.json` so that LeafRay is available outside a folder-scoped conversation. The workspace candidate was archived locally on D: to avoid two entries named `leafray`. Windows backslashes must be escaped in JSON. [Antigravity MCP](https://antigravity.google/docs/mcp/) · [Customization discovery](https://antigravity.google/docs/customization-discovery/)

```json
{
  "mcpServers": {
    "leafray": {
      "command": "D:\\LeafRayData\\temp\\stage00c\\.venv\\Scripts\\python.exe",
      "args": ["-E", "-s", "-B", "<absolute-path-to-leafray_mcp_server.py>", "--project-root", "D:\\LeafRayData\\projects\\stage00c", "--fixture-sha256", "<approved-synthetic-sha256>", "--ffprobe", "<absolute-ffprobe-path>"],
      "cwd": "<absolute-LeafRay-checkout-path>",
      "timeoutSeconds": 20,
      "disabled": false,
      "enabledTools": ["leafray_health", "leafray_echo", "leafray_capabilities", "leafray_environment_summary", "leafray_project_status", "leafray_media_probe"],
      "disabledTools": []
    }
  }
}
```

## Codex CLI and App Server 0.146.0

**VERIFIED** Isolated `codex mcp list --json` returned enabled stdio `leafray`. A temporary `codex app-server --listen stdio://` session opened an ephemeral read-only thread and `mcpServerStatus/list` returned all six tools plus echo input and output schemas. The documented `mcpServer/tool/call` method returned this structured result:

```json
{"nonce":"codex-00c-4229cb48189143758c79bae02abc493c","status":"ok","api_version":"1","fixture":true}
```

The same thread fetched the capability registry. An out-of-bound media ID was rejected as `INVALID_INPUT`. To repeat, initialize the App Server, send `initialized`, create an ephemeral `thread/start`, then call `mcpServerStatus/list` with its `threadId`. Call `mcpServer/tool/call` with `{threadId, server:"leafray", tool:"leafray_echo", arguments:{nonce:"codex-test-unique"}}`. **UNVERIFIED** Model-selected Codex invocation and desktop UI. The App Server proof used a direct client tool call with no model turn. [Codex App Server](https://learn.chatgpt.com/docs/app-server)

## Antigravity CLI 1.5.23 and ACP v1

**VERIFIED** Isolated `agy mcp list` recognized `leafray`. `agy acp --stdio` negotiated ACP v1, opened a disposable session with the same stdio launcher, then cached all six LeafRay schemas under its isolated `.gemini/antigravity-cli/mcp/leafray/` directory. The cached echo schema requires only `nonce`, caps it at 64 characters and rejects extra keys. The probe schema requires `project_id` and `media_id`. The tested existing Antigravity MCP/settings files were unchanged. No existing Codex user config was written.

**VERIFIED** Live Antigravity desktop Hydrogen invocation (2026-12-07). After restarting the Antigravity desktop session, `%USERPROFILE%\.gemini\antigravity\mcp\leafray\` cached all six schema files (`leafray_health.json`, `leafray_echo.json`, `leafray_capabilities.json`, `leafray_environment_summary.json`, `leafray_project_status.json`, `leafray_media_probe.json`). All six read-only tools were invoked live in the Hydrogen desktop session:
- `leafray_echo` (`nonce: "LEAFRAY-HYDROGEN-002"`) returned `{"nonce":"LEAFRAY-HYDROGEN-002","status":"ok","api_version":"1","fixture":true}`.
- `leafray_capabilities` returned `api_version: "1"`, `implemented: ["health", "echo", "environment", "fixture_project", "media_probe"]`, `planned` (12 groups), and `unavailable: ["arbitrary_file_access", "shell_execution", "network_tools"]`.
- `leafray_health` returned `server_version: "0.1.0"`, `protocol_ready: true`, `python: "3.12.10"`, `mcp_sdk: "1.30.0"`, `ffprobe_available: true`.
- `leafray_environment_summary` returned `profile: "stage00a_verified_host_snapshot"` (`Intel Core Ultra 5 125H`, `16` GiB, `Intel integrated graphics`, `Intel AI Boost`, `Windows 11`).
- `leafray_project_status` (`project_id: "stage00c"`) returned `revision: 1`, `state: "read_only_fixture"`, `media_ids: ["synthetic-clip"]`.
- `leafray_media_probe` (`project_id: "stage00c"`, `media_id: "synthetic-clip"`) returned `duration_seconds: 1.0`, `160x90`, `12.0` fps, `h264`/`aac`, `1` channel, `22217` bytes.

**UNVERIFIED** Isolated headless `agy` CLI prompt turn with explicit credit-fallback exclusion (no `session/prompt` was sent in the isolated CLI).

## Persistent Antigravity desktop registration

**VERIFIED** Desktop 2.38.0 and CLI 1.5.25 use the normal profile on this machine. The global MCP file `%USERPROFILE%\.gemini\config\mcp_config.json` was backed up as `mcp_config.json.leafray-20261207T104211Z.bak` in the same private profile directory. The merge added only `mcpServers.leafray` (`disabled: false`, `timeoutSeconds: 20`, all six tools in `enabledTools`), and a structural comparison against the backup confirmed all nine prior entries (10 total servers) and other fields were preserved. Plugins, permission policy and billing were left intact.

**VERIFIED** A fresh normal-profile `agy mcp list` reported enabled stdio `leafray`. Starting the exact saved executable, working directory and arguments negotiated MCP 2025-11-25, listed all six allowlisted schemas and returned the direct protocol nonce `desktop-config-stdio`. After restarting the desktop session, `%USERPROFILE%\.gemini\antigravity\mcp\leafray\` contains all six fresh schema files and all six tools execute live in the Antigravity desktop session.

### Refresh the normal desktop session

1. Open **Customizations → Installed → MCP Servers** in the normal Antigravity desktop app. Reopening Customizations refreshes the list.
2. For `leafray`, choose **⋮ → Restart**, then check that it is connected. If it is absent, quit and reopen Antigravity, select the LeafRay project, and open a fresh **Local** conversation. Recheck **Customizations → Installed → MCP Servers**. Use **Copy Config File Path** to diagnose any alternate profile.
3. Confirm the six enabled tools. Opening a fresh local conversation and inspecting discovery does not require sending a model prompt. Only run a model-selected nonce after the included-quota and credit-fallback checks below.

For the normal CLI, start a fresh `agy` in the LeafRay folder. Enter `/mcp`, select `leafray`, and choose **Restart** to reload if needed. [Antigravity MCP](https://antigravity.google/docs/mcp/) · [Customization refresh](https://antigravity.google/docs/customization-discovery/)

### Resume the live proof

1. Open a fresh Antigravity CLI session from the disposable fixture workspace, with only the reviewed LeafRay MCP server available. For ACP clients, send the exact stdio server in a fresh `session/new` request. Leave existing global plugins and servers intact.
2. Confirm the active route is personal Google OAuth with available Hydrogen plan quota and AI-credit overages disabled. Use the official model/quota and settings surfaces. Confirm that there is no Gemini API-key or Cloud pay-as-you-go route in the test process. A fresh sign-in is needed only if the isolated test profile requests it.
3. With a 60-second outer deadline, send one prompt with a pinned, available Hydrogen model. Ask it to call `leafray_echo` once with a new nonce and no other tools. Record the actual tool event and exact structured result. A model repeating a nonce in prose does not establish MCP invocation. Stop on quota or route ambiguity. [Headless mode](https://antigravity.google/docs/cli/headless/) · [Settings](https://antigravity.google/docs/settings/?app=cli) · [Antigravity authentication](https://antigravity.google/docs/install/?tab=cli)
