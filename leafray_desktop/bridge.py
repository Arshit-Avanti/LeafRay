"""Authoritative worker process host and async-safe Desktop Named Pipe bridge."""

import json
import os
from pathlib import Path
from queue import Empty, Queue
import secrets
import subprocess
import sys
import threading
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from leafray_stack.runtime_paths import configure_runtime_paths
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
        self.client: DesktopPipeClient | None = None
        self.signals = _CallSignals()

    def run(self) -> None:
        try:
            self.client = self.client_fn()
            res = self.client.call(self.method, self.params)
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
        self.data_root = configure_runtime_paths(data_root)
        self._proc: subprocess.Popen | None = None
        self._client: DesktopPipeClient | None = None
        self._lock = threading.Lock()
        self._stopped = False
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
        client, health = self._connect(timeout_s)
        return health if health is not None else client.call("worker_health")

    def _connect(self, timeout_s: float = 10.0) -> tuple[DesktopPipeClient, dict | None]:
        with self._lock:
            if self._stopped:
                raise RuntimeError("The desktop worker is shutting down.")
            if self.is_connected and self._client is not None:
                return self._client, None
            self._stop_locked()
            session_key = secrets.token_bytes(32)
            pipe_name = rf"\\.\pipe\leafray_desktop_{secrets.token_hex(8)}"
            # pythonw.exe has no console streams. Use its companion in the same
            # environment with explicit pipes even when Explorer launched the GUI.
            interpreter = Path(sys.executable).with_name("python.exe") if os.name == "nt" else Path(sys.executable)
            cmd = [
                str(interpreter), "-E", "-s", "-X", "utf8", "-B",
                str(CLI_ENTRY),
                "--data-root",
                str(self.data_root),
                "desktop-serve",
                "--pipe-name",
                pipe_name,
            ]
            self._proc = subprocess.Popen(
                cmd,
                cwd=str(REPO_ROOT),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            proc = self._proc
            assert proc.stdin is not None and proc.stdout is not None
            reader = proc.stdout
            ready: Queue[str] = Queue(maxsize=1)

            def read_ready() -> None:
                try:
                    ready.put(reader.readline(2048))
                except (OSError, UnicodeError, ValueError):
                    ready.put("")

            threading.Thread(target=read_ready, daemon=True).start()
            try:
                proc.stdin.write(json.dumps({"session_key_hex": session_key.hex(), "parent_pid": os.getpid()}) + "\n")
                proc.stdin.flush()
                try:
                    ready_line = ready.get(timeout=timeout_s)
                except Empty:
                    raise RuntimeError("Local engine startup timed out.") from None
                if not ready_line:
                    raise RuntimeError("Local engine exited before it was ready.")
                info = json.loads(ready_line)
                if info.get("failure") == "WORKER_BUSY":
                    raise RuntimeError("Another LeafRay window owns this data folder. Close it, then retry.")
                if not info.get("ready") or info.get("pipe_name") != pipe_name:
                    raise RuntimeError("Local engine reported an invalid readiness response.")
                base = Path(getattr(sys, "_base_executable", sys.executable))
                expected_image = base.with_name(interpreter.name).resolve()
                client = DesktopPipeClient(
                    pipe_name, expected_server_pid=int(info["pid"]),
                    expected_server_image=str(expected_image), session_auth_key=session_key,
                )
                health = client.call("worker_health")
                self._client = client
            except Exception:
                self._stop_locked()
                raise
        self.worker_ready.emit(health)
        return client, health

    def _get_client(self) -> DesktopPipeClient:
        return self._connect()[0]

    def call_sync(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._get_client().call(method, params or {})

    def call_async(
        self,
        method: str,
        params: dict[str, Any] | None,
        on_success: Callable[[dict[str, Any]], None],
        on_error: Callable[[str, str], None] | None = None,
    ) -> None:
        task = _IpcTask(self._get_client, method, params or {})
        self._pending_tasks.add(task)

        def _done(res: dict[str, Any]) -> None:
            self._pending_tasks.discard(task)
            if not self._stopped and self._client is task.client:
                on_success(res)

        def _fail(code: str, msg: str) -> None:
            self._pending_tasks.discard(task)
            if self._stopped or (task.client is not None and self._client is not task.client):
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
            self._stopped = True
            self._stop_locked(graceful=True)

    def _stop_locked(self, *, graceful: bool = False) -> None:
        proc, client = self._proc, self._client
        self._client = self._proc = None
        if proc is None:
            return
        if graceful and client is not None and proc.poll() is None:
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
                proc.wait(timeout=2.0)
        for pipe in (proc.stdout, proc.stderr):
            try:
                if pipe and not pipe.closed:
                    pipe.close()
            except OSError:
                pass
