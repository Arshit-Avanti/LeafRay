"""Execution boundary and redacted audit for the local application controller."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
import ipaddress
import json
import os
from pathlib import Path
import socket
import ssl
import struct
import subprocess
import sys
import threading


@dataclass
class RuntimeReceipt:
    processes: list[str] = field(default_factory=list)
    endpoints: list[str] = field(default_factory=list)
    denied: int = 0

    def snapshot(self) -> dict:
        return {
            "policy": "local_application_control_v1",
            "processes": list(self.processes),
            "endpoints": list(self.endpoints),
            "denied": self.denied,
        }


_runtime: ContextVar[RuntimeReceipt | None] = ContextVar("control_runtime", default=None)
_permit: ContextVar[str | None] = ContextVar("control_process_permit", default=None)
_network_permit: ContextVar[tuple[str, tuple] | None] = ContextVar("control_network_permit", default=None)
_lock = threading.Lock()
_PROTON_EGRESS_HOSTS = ("ip.me", "protonvpn.com")
_hook_installed = False


def _audit(event, args):
    receipt = _runtime.get()
    if receipt is None:
        return
    network = _network_permit.get()
    if network is not None and event == network[0] and args[:2] == network[1]:
        return
    if event == "subprocess.Popen":
        role = _permit.get()
        if role is not None:
            _permit.set(None)
            receipt.processes.append(role)
            return
    elif event not in {
        "os.system", "os.startfile", "os.startfile/2", "os.exec", "os.spawn",
        "socket.connect", "socket.sendto", "socket.getaddrinfo", "socket.gethostbyname",
        "socket.gethostbyname_ex", "socket.gethostbyaddr", "urllib.Request",
    }:
        return
    receipt.denied += 1
    raise PermissionError("Application control runtime denied an undeclared process or network operation.")


@contextmanager
def local_runtime():
    global _hook_installed
    with _lock:
        if not _hook_installed:
            sys.addaudithook(_audit)
            _hook_installed = True
    receipt = RuntimeReceipt()
    token = _runtime.set(receipt)
    try:
        yield receipt
    finally:
        _runtime.reset(token)


@contextmanager
def _application_child(role: str):
    if _runtime.get() is None or role not in {
        "windows_proton_probe", "proton_vpn_launcher", "proton_window_capture",
        "capcut_signature_probe", "capcut_launcher",
    }:
        raise PermissionError("Application process requires a local controller session.")
    token = _permit.set(role)
    try:
        yield
    finally:
        _permit.reset(token)


def run_proton_probe(action: str, *, timeout_s: float = 12) -> subprocess.CompletedProcess:
    if action not in {"status", "connect", "signature"}:
        raise ValueError("Unknown Proton probe action.")
    import win32api

    powershell = Path(win32api.GetSystemDirectory()) / "WindowsPowerShell/v1.0/powershell.exe"
    with _application_child("windows_proton_probe"):
        return subprocess.run(
            [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive",
             "-File", str(Path(__file__).with_name("proton_probe.ps1")), action],
            capture_output=True, timeout=timeout_s, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
            env={**os.environ, "PSModulePath": str(powershell.parent / "Modules")},
        )


def capture_proton_window(hwnd: int, process_id: int) -> dict:
    from leafray_stack.autonomous.proton_vpn import discover_proton_vpn

    installed = discover_proton_vpn()
    if not installed.client_path or not hwnd or not process_id:
        return {"status": "window_unavailable"}
    with _application_child("proton_window_capture"):
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).with_name("window_capture.py")),
             str(hwnd), str(process_id), str(installed.client_path)],
            capture_output=True, timeout=8, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    return json.loads(proc.stdout)


def launch_signed_proton() -> int:
    from leafray_stack.autonomous.proton_vpn import discover_proton_vpn

    installation = discover_proton_vpn()
    signature = run_proton_probe("signature").stdout.strip()
    if not installation.launcher_path or signature != b"proton_signed":
        raise PermissionError("Proton VPN launcher signature could not be verified.")
    with _application_child("proton_vpn_launcher"):
        process = subprocess.Popen(
            [str(installation.launcher_path)], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    return process.pid


def capcut_executable() -> Path:
    from win32com.shell import shell, shellcon

    local = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_LOCAL_APPDATA, 0, 0))
    executable = local / "CapCut/Apps/CapCut.exe"
    if executable.resolve() != executable:
        raise PermissionError("capcut_signature_unverified")
    return executable


def launch_signed_capcut() -> subprocess.Popen:
    import win32api

    executable = capcut_executable()
    powershell = Path(win32api.GetSystemDirectory()) / "WindowsPowerShell/v1.0/powershell.exe"
    check = r"""
$ErrorActionPreference = 'Stop'
$path = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'CapCut\Apps\CapCut.exe'
$sig = Get-AuthenticodeSignature -LiteralPath $path
if ($sig.Status -eq 'Valid' -and
    $sig.SignerCertificate.GetNameInfo('SimpleName', $false) -eq 'Bytedance Pte. Ltd.') {
    'capcut_signed'
}
"""
    try:
        with _application_child("capcut_signature_probe"):
            signature = subprocess.run(
                [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", check],
                capture_output=True, timeout=12, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
                env={**os.environ, "PSModulePath": str(powershell.parent / "Modules")},
            )
    except subprocess.SubprocessError:
        raise PermissionError("capcut_signature_unverified") from None
    if signature.stdout.strip() != b"capcut_signed":
        raise PermissionError("capcut_signature_unverified")
    with _application_child("capcut_launcher"):
        return subprocess.Popen(
            [str(executable)], cwd=executable.parent, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )


@contextmanager
def _network_event(event: str, args: tuple):
    token = _network_permit.set((event, args))
    try:
        yield
    finally:
        _network_permit.reset(token)


def verify_proton_egress(source: str, interface_index: int) -> bool:
    """Verify a TLS handshake with a Proton host over a tunnel-bound socket."""
    receipt = _runtime.get()
    if receipt is None or not 0 < interface_index < 2**32:
        raise PermissionError("An active Proton controller session is required.")
    address = ipaddress.IPv4Address(source)
    if not address.is_private or address.is_loopback or address.is_link_local:
        return False
    context = ssl.create_default_context()
    for host in _PROTON_EGRESS_HOSTS:
        try:
            with _network_event("socket.getaddrinfo", (host, 443)):
                targets = socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)
        except OSError:
            continue
        addresses = list(dict.fromkeys(target[4] for target in targets))
        for target in addresses[:2]:
            if not ipaddress.IPv4Address(target[0]).is_global:
                continue
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as transport:
                    transport.settimeout(3)
                    # Windows IP_UNICAST_IF uses a network-order interface index.
                    transport.setsockopt(socket.IPPROTO_IP, 31, struct.pack("!I", interface_index))
                    transport.bind((str(address), 0))
                    receipt.endpoints.append("proton_ip_service_tls" if host == "ip.me" else "proton_website_tls")
                    with _network_event("socket.connect", (transport, target)):
                        transport.connect(target)
                    # TCP alone is insufficient. Verify the server certificate over the tunnel.
                    transport.settimeout(8)
                    with context.wrap_socket(transport, server_hostname=host):
                        return True
            except OSError:
                continue
    return False


def runtime_snapshot() -> dict | None:
    receipt = _runtime.get()
    return receipt.snapshot() if receipt is not None else None


def record_pinned_codec(tool: str) -> None:
    """Record the Win32 launch performed by the existing pinned AppContainer decoder."""
    from .production_runtime import current_production_audit

    audit = current_production_audit()
    if audit is not None:
        audit.process(tool)
    receipt = _runtime.get()
    if receipt is not None:
        if tool not in {"ffmpeg", "ffprobe"}:
            raise PermissionError("Unexpected AppContainer executable.")
        receipt.processes.append(tool)
