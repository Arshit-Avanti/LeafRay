"""Discover Proton VPN and verify authorized connections independently of editors."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import subprocess
import time

from leafray_worker.control_runtime import (
    capture_proton_window,
    launch_signed_proton,
    local_runtime,
    run_proton_probe,
    verify_proton_egress,
)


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
    version: str = ""
    ui_state: str = ""
    country: str | None = None
    tunnel_egress: bool = False


def discover_proton_vpn(program_files: Path | None = None) -> ProtonVpnInstallation:
    if program_files is None:
        if os.name != "nt":
            return ProtonVpnInstallation(installed=False)
        from win32com.shell import shell, shellcon
        program_files = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_PROGRAM_FILES, 0, 0))
    base = program_files / "Proton" / "VPN"
    launcher = base / "ProtonVPN.Launcher.exe"
    if not launcher.is_file():
        return ProtonVpnInstallation(installed=False)
    versions = sorted(
        (p for p in base.iterdir() if re.fullmatch(r"v\d+\.\d+\.\d+(?:\.\d+)?", p.name)
         and (p / "ProtonVPN.Client.exe").is_file()),
        key=lambda p: tuple(map(int, p.name[1:].split("."))), reverse=True,
    )
    if not versions:
        return ProtonVpnInstallation(True, launcher)
    version = versions[0]
    return ProtonVpnInstallation(True, launcher, version / "ProtonVPN.Client.exe", version.name[1:])


class ProtonVpnController:
    """Drive the documented Connect control and verify the OS route and live tunnel."""

    def __init__(self, *, authorized: bool):
        self.authorized = authorized
        self.installation = discover_proton_vpn()

    def observe(
        self, *, connect: bool = False, verify_egress: bool = True, require_non_india: bool = False,
        probe_timeout_s: float = 12,
    ) -> ProtonVpnStatus:
        status = ProtonVpnStatus(self.installation.installed, self.authorized, version=self.installation.version)
        if not status.installed:
            status.note = "proton_not_installed"
            return status
        if connect and not self.authorized:
            status.note = "Proton VPN connection blocked: explicit operator authorization required."
            return status
        try:
            evidence = json.loads(run_proton_probe("connect" if connect else "status", timeout_s=probe_timeout_s).stdout)
        except (OSError, ValueError, subprocess.SubprocessError):
            status.note = "proton_status_probe_failed"
            return status
        status.client_running = evidence["client_running"]
        status.ui_state = evidence["ui_state"]
        server = re.fullmatch(r"([A-Z]{2})(?:-FREE)?#[0-9]+", evidence.get("server") or "")
        status.country = server[1] if server else None
        adapters = evidence["adapters"]
        status.vpn_adapters_up = [{"status": "Up", "interface_index": str(item["index"])} for item in adapters]
        status.note = "proton_tunnel_route_unavailable"
        if len(adapters) == 1:
            status.note = "proton_tunnel_egress_unverified"
            if self.authorized and verify_egress:
                adapter = adapters[0]
                try:
                    status.tunnel_egress = verify_proton_egress(adapter["address"], adapter["index"])
                except (OSError, ValueError):
                    pass
        status.connected = status.client_running and status.tunnel_egress
        if status.connected:
            status.note = "proton_tunnel_egress_verified"
            if require_non_india and status.country in {None, "IN"}:
                status.connected = False
                status.note = "proton_non_india_exit_unverified"
        return status

    def capture_window(self) -> dict:
        if not self.authorized:
            return {"status": "window_capture_authorization_required"}
        try:
            evidence = json.loads(run_proton_probe("status").stdout)
            window = evidence.get("window")
            if not window:
                return {"status": "window_unavailable"}
            return capture_proton_window(window["handle"], window["process_id"])
        except (OSError, ValueError, subprocess.SubprocessError):
            return {"status": "window_capture_failed"}

    def ensure_connected(self, *, timeout_s: int = 35, require_non_india: bool = False) -> ProtonVpnStatus:
        if not 0 < timeout_s <= 120:
            raise ValueError("Proton connection timeout out of range.")
        status = self.observe(verify_egress=False)
        if not status.installed:
            return status
        if not self.authorized:
            status.note = "Proton VPN launch blocked: explicit operator authorization required."
            return status
        deadline = time.monotonic() + timeout_s
        pid = None
        if not status.client_running and status.note != "proton_status_probe_failed":
            try:
                pid = launch_signed_proton()
            except (OSError, subprocess.SubprocessError):
                status.note = "proton_launcher_failed"
                return status
        requested = False
        while time.monotonic() < deadline:
            status = self.observe()
            if status.connected:
                break
            if not requested and status.ui_state == "connect_available":
                requested = True
                status = self.observe(connect=True, verify_egress=False)
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(min(1, remaining))
        status.launched = pid is not None
        status.launched_pid = pid
        if require_non_india and status.connected and status.country in {None, "IN"}:
            status.connected = False
            status.note = "proton_non_india_exit_unverified"
        elif (not status.connected and not status.vpn_adapters_up
              and status.ui_state in {"control_unavailable", "window_unavailable"}):
            status.note = "proton_connect_control_unavailable"
        return status


def _authorized(authorized: bool | None) -> bool:
    if authorized is not None:
        return authorized
    return os.environ.get("LEAFRAY_PROTON_VPN_AUTHORIZED") == "1"


def check_proton_vpn_connection(*, authorized: bool | None = None, timeout_s: int = 10) -> ProtonVpnStatus:
    """Check the tunnel. Only an authorized check attempts the Proton egress probe."""
    with local_runtime():
        return ProtonVpnController(authorized=_authorized(authorized)).observe(probe_timeout_s=timeout_s)


def launch_proton_vpn(*, authorized: bool | None = None) -> ProtonVpnStatus:
    """Use the installed Proton client's Connect mechanism with operator authorization."""
    with local_runtime():
        return ProtonVpnController(authorized=_authorized(authorized)).ensure_connected()
