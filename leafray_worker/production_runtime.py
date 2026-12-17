"""Allowlisted process and HTTPS audit for the desktop production worker."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
import re
import shutil
import socket
import sys
from threading import Lock

from .decoder import BIN
from leafray_stack.engines.python import PY_ENV_PYTHON


@dataclass
class ProductionAudit:
    tools: dict[Path, str]
    processes: dict[str, int] = field(default_factory=dict)
    endpoints: dict[str, int] = field(default_factory=dict)
    denied: int = 0

    def snapshot(self) -> dict:
        return {
            "policy": "leafray_independent_production_v09",
            "processes": dict(self.processes),
            "endpoints": dict(self.endpoints),
            "denied": self.denied,
        }

    def process(self, role: str) -> None:
        self.processes[role] = self.processes.get(role, 0) + 1


_active = ContextVar("leafray_production_audit", default=None)
_api_addresses = ContextVar("leafray_openrouter_addresses", default=None)
_api_targets = ContextVar("leafray_openrouter_targets", default=())
_install_lock = Lock()
_installed = False


def record_inference_launch(binary: Path) -> None:
    """Audit the suspended native process after runtime and weight verification."""
    audit = _active.get()
    root = Path(r"D:\LeafRayData\temp\v12")
    role = {root / "whisper/Release/whisper-cli.exe": "whisper_cpp",
            root / "llama/llama-mtmd-cli.exe": "llama_cpp",
            root / "llama/llama-completion.exe": "llama_cpp"}.get(binary)
    # Qualification only. Do not expand the set admitted during Studio production.
    if audit is None and binary in {
        root / "llama-vulkan/llama-completion.exe",
        root / "llama-vulkan/llama-mtmd-cli.exe",
    }:
        return
    if not role:
        if audit:
            audit.denied += 1
        raise PermissionError("Undeclared local model runtime")
    if audit:
        audit.process(role)


_NETWORK = {
    "socket.connect", "socket.sendto", "socket.getaddrinfo", "socket.gethostbyname",
    "socket.gethostbyname_ex", "socket.gethostbyaddr", "urllib.Request",
}


def _audit(event, args):
    audit = _active.get()
    if audit is None:
        return
    if event == "subprocess.Popen":
        executable = args[0]
        if executable is None and isinstance(args[1], str):
            token = re.match(r'\s*(?:"([^"]+)"|(\S+))', args[1])
            executable = next((part for part in token.groups() if part), None) if token else None
        if executable:
            path = Path(executable)
            role = audit.tools.get(path.resolve()) if path.is_absolute() else None
            if role is not None:
                audit.process(role)
                return
    elif event in _NETWORK:
        addresses = _api_addresses.get()
        if addresses is not None:
            if event == "socket.getaddrinfo" and args[:2] == ("openrouter.ai", 443):
                return
            if event == "socket.connect" and isinstance(args[1], tuple) and args[1][:2] in addresses:
                return
    elif event not in {"os.system", "os.exec", "os.spawn", "os.startfile", "os.startfile/2"}:
        return
    audit.denied += 1
    raise PermissionError("Undeclared production process or network operation.")


@contextmanager
def production_runtime():
    global _installed
    with _install_lock:
        if not _installed:
            sys.addaudithook(_audit)
            _installed = True
    tools = {
        (BIN / "ffmpeg.exe").resolve(): "ffmpeg",
        (BIN / "ffprobe.exe").resolve(): "ffprobe",
        PY_ENV_PYTHON.resolve(): "ag02_python",
    }
    # The composition adapter resolves Node from the same installed PATH.
    node = shutil.which("node")
    if node:
        tools[Path(node).resolve()] = "node"
    audit = ProductionAudit(tools)
    token = _active.set(audit)
    try:
        yield audit
    finally:
        _active.reset(token)


@contextmanager
def openrouter_transport():
    """Scope network to DNS and the TLS endpoint used by the fixed API client."""
    audit = _active.get()
    if audit is None:
        yield
        return
    addresses = set()
    token = _api_addresses.set(addresses)
    try:
        targets = socket.getaddrinfo("openrouter.ai", 443, type=socket.SOCK_STREAM)
        addresses.update(record[4][:2] for record in targets)
        target_token = _api_targets.set(targets)
        try:
            audit.endpoints["openrouter.ai"] = audit.endpoints.get("openrouter.ai", 0) + 1
            yield
        finally:
            _api_targets.reset(target_token)
    finally:
        _api_addresses.reset(token)


def configure_openrouter_connection(connection) -> None:
    if _api_addresses.get() is None:
        return

    def dial(endpoint, timeout, source_address):
        if endpoint != ("openrouter.ai", 443) or source_address is not None:
            raise PermissionError("Unexpected API destination.")
        targets = sorted(_api_targets.get(), key=lambda record: record[0] != socket.AF_INET)
        for family, socktype, proto, _, address in targets:
            transport = socket.socket(family, socktype, proto)
            try:
                transport.settimeout(timeout)
                transport.connect(address)
                return transport
            except OSError:
                transport.close()
        raise OSError("OpenRouter HTTPS endpoint unavailable.")

    connection._create_connection = dial


def current_production_audit() -> ProductionAudit | None:
    return _active.get()
