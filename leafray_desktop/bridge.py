"""Authoritative worker process host and async-safe Desktop Named Pipe bridge."""

import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from leafray_worker.desktop_ipc import DesktopPipeClient
from leafray_worker.errors import WorkerError

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI_ENTRY = REPO_ROOT / "leafray_worker_cli.py"


class _CallSignals(QObject):
    finished = Signal(object)
    failed = Signal(str, str)


class _IpcTask(QRunnable):
    def __init__(self, client_fn: Callable[[], DesktopPipeClient], method: str, params: dict[str, Any]):
        super().__init__()
        self.client_fn = client_fn
        self.method = method
        self.params = params
        self.signals = _CallSignals()

    def run(self) -> None:
        try:
            client = self.client_fn()
            res = client.call(self.method, self.params)
            self.signals.finished.emit(res)
        except WorkerError as exc:
            self.signals.failed.emit(exc.failure.name, exc.failure.value)
        except Exception as exc:
            self.signals.failed.emit("INTERNAL", str(exc)[:180])


class WorkerBridge(QObject):
    """Launches leafray_worker desktop-serve with private stdin auth and exposes typed calls."""

    worker_ready = Signal(dict)
    worker_error = Signal(str, str)

    def __init__(self, data_root: Path | None = None, parent: QObject | None = None):
        super().__init__(parent)
        self.data_root = data_root or Path(r"D:\LeafRayData")
        self._session_key = secrets.token_bytes(32)
        self._pipe_name = rf"\\.\pipe\leafray_desktop_{secrets.token_hex(8)}"
        self._proc: subprocess.Popen | None = None
        self._client: DesktopPipeClient | None = None
        self._lock = threading.Lock()
        self._pool = QThreadPool.globalInstance()
        self._pool.setMaxThreadCount(max(4, self._pool.maxThreadCount()))
        self._pending_tasks: set[_IpcTask] = set()

    @property
    def is_connected(self) -> bool:
        return self._proc is not None and self._proc.poll() is None and self._client is not None

    @property
    def worker_pid(self) -> int | None:
        return self._proc.pid if self._proc is not None else None

    def start(self, timeout_s: float = 10.0) -> dict[str, Any]:
        """Spawn the authoritative worker subprocess and complete the private stdin handshake."""
        with self._lock:
            if self.is_connected:
                return self._client.call("worker_health")  # type: ignore[union-attr]

            creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            cmd = [
                sys.executable,
                "-B",
                str(CLI_ENTRY),
                "--data-root",
                str(self.data_root),
                "desktop-serve",
                "--pipe-name",
                self._pipe_name,
            ]
            self._proc = subprocess.Popen(
                cmd,
                cwd=str(REPO_ROOT),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                creationflags=creationflags,
            )
            assert self._proc.stdin is not None and self._proc.stdout is not None
            handshake = json.dumps({
                "session_key_hex": self._session_key.hex(),
                "parent_pid": os.getpid(),
            })
            self._proc.stdin.write(handshake + "\n")
            self._proc.stdin.flush()

            deadline = time.monotonic() + timeout_s
            ready_line = ""
            while time.monotonic() < deadline:
                if self._proc.poll() is not None:
                    raise RuntimeError(f"Worker exited prematurely with code {self._proc.returncode}")
                line = self._proc.stdout.readline()
                if line:
                    ready_line = line.strip()
                    break
                time.sleep(0.02)

            if not ready_line:
                self.stop()
                raise RuntimeError("Worker desktop-serve did not become ready before timeout.")
            info = json.loads(ready_line)
            if not info.get("ready"):
                self.stop()
                raise RuntimeError("Worker desktop-serve reported invalid readiness state.")

            expected_image = str(Path(getattr(sys, "_base_executable", sys.executable)).resolve())
            self._client = DesktopPipeClient(
                self._pipe_name,
                expected_server_pid=int(info["pid"]),
                expected_server_image=expected_image,
                session_auth_key=self._session_key,
            )
            health = self._client.call("worker_health")
        self.worker_ready.emit(health)
        return health

    def _get_client(self) -> DesktopPipeClient:
        with self._lock:
            if self._client is None or self._proc is None or self._proc.poll() is not None:
                raise RuntimeError("Worker connection is not active.")
            return self._client

    def call_sync(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._get_client().call(method, params or {})

    def call_async(
        self,
        method: str,
        params: dict[str, Any] | None,
        on_success: Callable[[dict[str, Any]], None],
        on_error: Callable[[str, str], None] | None = None,
    ) -> None:
        client = self._client
        if client is None:
            if on_error is not None:
                on_error("DATABASE_ERROR", "Worker connection is not active.")
            else:
                self.worker_error.emit("DATABASE_ERROR", "Worker connection is not active.")
            return
        task = _IpcTask(lambda: client, method, params or {})
        self._pending_tasks.add(task)

        def _done(res: dict[str, Any]) -> None:
            self._pending_tasks.discard(task)
            if self._client is client:
                on_success(res)

        def _fail(code: str, msg: str) -> None:
            self._pending_tasks.discard(task)
            if self._client is not client:
                return
            if on_error is not None:
                on_error(code, msg)
            else:
                self.worker_error.emit(code, msg)

        task.signals.finished.connect(_done)
        task.signals.failed.connect(_fail)
        self._pool.start(task)

    def stop(self) -> None:
        with self._lock:
            proc = self._proc
            client = self._client
            self._client = None
            self._proc = None
        if proc is None:
            return
        if client is not None and proc.poll() is None:
            try:
                client.call("desktop_shutdown")
            except Exception:
                pass
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=4.0)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                proc.kill()
        for pipe in (proc.stdout, proc.stderr):
            try:
                if pipe and not pipe.closed:
                    pipe.close()
            except OSError:
                pass
