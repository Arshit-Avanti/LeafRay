"""Optional Proton VPN discovery, authorized launch, and connection verification.

Policy & Security Boundaries:
- Strictly optional; LEAFRAY never requires Proton VPN for normal workflows.
- Never used to circumvent regional restrictions, provider terms, or access controls.
- Launching or network-probing requires explicit operator authorization
  (``authorized=True`` or ``LEAFRAY_PROTON_VPN_AUTHORIZED=1``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any

from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS


@dataclass
class ProtonVpnInstallation:
    installed: bool
    launcher_path: Path | None = None
    client_path: Path | None = None
    version: str = ""


@dataclass
class ProtonVpnStatus:
    installed: bool
    authorized: bool
    launched: bool = False
    launched_pid: int | None = None
    client_running: bool = False
    services: dict[str, str] = field(default_factory=dict)
    vpn_adapters_up: list[dict[str, str]] = field(default_factory=list)
    connected: bool = False
    note: str = ""


def discover_proton_vpn(program_files: Path | None = None) -> ProtonVpnInstallation:
    """Discover installed Proton VPN launcher, versioned client, and version."""
    pf = program_files or Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    base = pf / "Proton" / "VPN"
    launcher = base / "ProtonVPN.Launcher.exe"
    if not base.is_dir() or not launcher.is_file():
        return ProtonVpnInstallation(installed=False)

    ver_dirs = sorted(
        [p for p in base.iterdir() if p.is_dir() and re.match(r"^v\d+\.\d+\.\d+", p.name)],
        key=lambda p: [int(x) for x in re.findall(r"\d+", p.name)[:4]],
        reverse=True,
    )
    version = ""
    client_path: Path | None = None
    for vd in ver_dirs:
        cand = vd / "ProtonVPN.Client.exe"
        if cand.is_file():
            version = vd.name.lstrip("v")
            client_path = cand
            break

    return ProtonVpnInstallation(
        installed=True,
        launcher_path=launcher,
        client_path=client_path,
        version=version,
    )


def check_proton_vpn_connection(*, authorized: bool | None = None, timeout_s: int = 10) -> ProtonVpnStatus:
    """Verify Proton VPN service, process, and WireGuard/TAP adapter status non-destructively."""
    inst = discover_proton_vpn()
    auth = bool(authorized) if authorized is not None else (os.environ.get("LEAFRAY_PROTON_VPN_AUTHORIZED") == "1")
    if not inst.installed:
        return ProtonVpnStatus(installed=False, authorized=auth, note="Proton VPN is not installed.")

    ps = r'''
$svcs = @{}
Get-Service "*Proton*" -ErrorAction SilentlyContinue | ForEach-Object { $svcs[$_.Name] = $_.Status.ToString() }
$procRunning = [bool](Get-Process -Name "ProtonVPN.Client" -ErrorAction SilentlyContinue)
$adapters = @(Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object { $_.InterfaceDescription -match "Proton|WireGuard|TAP" } | ForEach-Object {
    @{ name = $_.Name; description = $_.InterfaceDescription; status = $_.Status.ToString() }
})
@{ services = $svcs; client_running = $procRunning; adapters = $adapters } | ConvertTo-Json -Compress -Depth 4
'''
    services: dict[str, str] = {}
    client_running = False
    adapters_up: list[dict[str, str]] = []
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, timeout=timeout_s, **SAFE_SUBPROCESS_KWARGS,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            data = json.loads(proc.stdout.strip().splitlines()[-1])
            raw_svcs = data.get("services") or {}
            if isinstance(raw_svcs, dict):
                services = {str(k): str(v) for k, v in raw_svcs.items()}
            client_running = bool(data.get("client_running"))
            raw_ad = data.get("adapters") or []
            if isinstance(raw_ad, dict):
                raw_ad = [raw_ad]
            adapters_up = [a for a in raw_ad if str(a.get("status", "")).lower() == "up"]
    except Exception as exc:
        return ProtonVpnStatus(
            installed=True,
            authorized=auth,
            note=f"Status probe failed: {type(exc).__name__}",
        )

    connected = bool(adapters_up)
    note = "Connected via active Proton/WireGuard adapter." if connected else "Installed; no active Proton/WireGuard tunnel adapter is currently Up."
    return ProtonVpnStatus(
        installed=True,
        authorized=auth,
        client_running=client_running,
        services=services,
        vpn_adapters_up=adapters_up,
        connected=connected,
        note=note,
    )


def launch_proton_vpn(*, authorized: bool | None = None) -> ProtonVpnStatus:
    """Launch Proton VPN desktop client ONLY when explicitly authorized by the operator."""
    inst = discover_proton_vpn()
    auth = bool(authorized) if authorized is not None else (os.environ.get("LEAFRAY_PROTON_VPN_AUTHORIZED") == "1")
    if not inst.installed or inst.launcher_path is None:
        return ProtonVpnStatus(installed=False, authorized=auth, note="Proton VPN is not installed.")
    if not auth:
        return ProtonVpnStatus(
            installed=True,
            authorized=False,
            note="Proton VPN launch blocked: explicit operator authorization required.",
        )

    proc = subprocess.Popen([str(inst.launcher_path)], **SAFE_SUBPROCESS_KWARGS)
    st = check_proton_vpn_connection(authorized=True)
    st.launched = True
    st.launched_pid = int(proc.pid)
    if not st.connected:
        st.note = "Proton VPN launcher started; operator sign-in/connect in Proton UI required if not auto-connected."
    return st
