"""Same-user Windows Named Pipe IPC server and client for LeafRay worker."""

import json
import os
import threading
from typing import Any

import pywintypes
import win32api
import win32con
import win32file
import win32pipe
import win32security

from .errors import WorkerError, WorkerFailure, audit_event
from .worker import LeafRayWorker

MAX_IPC_BYTES = 64 * 1024


def _current_user_security_attributes() -> win32security.SECURITY_ATTRIBUTES:
    """Build a DACL granting pipe access strictly to the current Windows user SID."""
    token = win32security.OpenProcessToken(
        win32api.GetCurrentProcess(), win32security.TOKEN_QUERY
    )
    user_sid = win32security.GetTokenInformation(token, win32security.TokenUser)[0]
    dacl = win32security.ACL()
    dacl.AddAccessAllowedAce(
        win32security.ACL_REVISION,
        win32con.GENERIC_READ | win32con.GENERIC_WRITE,
        user_sid,
    )
    sd = win32security.SECURITY_DESCRIPTOR()
    sd.SetSecurityDescriptorDacl(1, dacl, 0)
    sa = win32security.SECURITY_ATTRIBUTES()
    sa.SECURITY_DESCRIPTOR = sd
    sa.bInheritHandle = False
    return sa


def _dispatch_request(worker: LeafRayWorker, req: dict[str, Any]) -> dict[str, Any]:
    """Dispatch a single validated JSON IPC request to LeafRayWorker."""
    method = req.get("method")
    params = req.get("params") or {}
    if not isinstance(method, str) or not isinstance(params, dict):
        raise WorkerError(WorkerFailure.INVALID_INPUT)

    if method == "worker_health":
        return worker.health()
    if method == "project_status":
        return worker.client_project_status(
            grant_id=str(params.get("grant_id", "")),
            token=str(params.get("token", "")),
            project_id=str(params.get("project_id", "")),
        )
    if method == "project_advance_revision":
        return worker.client_advance_revision(
            grant_id=str(params.get("grant_id", "")),
            token=str(params.get("token", "")),
            project_id=str(params.get("project_id", "")),
            expected_revision=int(params.get("expected_revision", 0)),
            summary=str(params.get("summary", "")),
        )
    if method == "job_submit":
        if params.get("task_type") in ("synthetic_probe", "synthetic_preview"):
            # Fixture-only handlers require operator-controlled storage.
            raise WorkerError(WorkerFailure.DENIED)
        return worker.client_submit_job(
            grant_id=str(params.get("grant_id", "")),
            token=str(params.get("token", "")),
            project_id=str(params.get("project_id", "")),
            task_type=str(params.get("task_type", "")),
            payload=params.get("payload") if isinstance(params.get("payload"), dict) else {},
            priority=int(params.get("priority", 50)),
            max_attempts=int(params.get("max_attempts", 3)),
            retry_delay_seconds=float(params.get("retry_delay_seconds", 0.2)),
            timeout_seconds=float(params.get("timeout_seconds", 30.0)),
            idempotency_key=params.get("idempotency_key"),
            depends_on=params.get("depends_on"),
            expected_revision=params.get("expected_revision"),
        )
    if method == "job_status":
        return worker.client_job_status(
            grant_id=str(params.get("grant_id", "")),
            token=str(params.get("token", "")),
            project_id=str(params.get("project_id", "")),
            job_id=str(params.get("job_id", "")),
        )
    if method == "job_list":
        return {
            "jobs": worker.client_job_list(
                grant_id=str(params.get("grant_id", "")),
                token=str(params.get("token", "")),
                project_id=str(params.get("project_id", "")),
                status=params.get("status"),
                limit=int(params.get("limit", 50)),
            )
        }
    if method == "job_cancel":
        return worker.client_cancel_job(
            grant_id=str(params.get("grant_id", "")),
            token=str(params.get("token", "")),
            project_id=str(params.get("project_id", "")),
            job_id=str(params.get("job_id", "")),
        )
    raise WorkerError(WorkerFailure.INVALID_INPUT)


class WorkerPipeServer:
    """Threaded same-user Named Pipe server exposing LeafRayWorker over local IPC."""

    def __init__(self, worker: LeafRayWorker, pipe_name: str):
        if os.name != "nt" or not pipe_name.startswith(r"\\.\pipe\leafray_"):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        self.worker = worker
        self.pipe_name = pipe_name
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._sa = _current_user_security_attributes()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._serve_loop, daemon=True)
        self._thread.start()
        audit_event("ipc_pipe_started")

    def stop(self) -> None:
        self._stop_event.set()
        # Wake ConnectNamedPipe by briefly connecting as client.
        try:
            handle = win32file.CreateFile(
                self.pipe_name,
                win32file.GENERIC_READ | win32file.GENERIC_WRITE,
                0,
                None,
                win32file.OPEN_EXISTING,
                0,
                None,
            )
            win32file.CloseHandle(handle)
        except pywintypes.error:
            pass
        if self._thread is not None:
            self._thread.join(timeout=3.0)
        audit_event("ipc_pipe_stopped")

    def _serve_loop(self) -> None:
        pipe_mode = win32pipe.PIPE_TYPE_MESSAGE | win32pipe.PIPE_READMODE_MESSAGE | win32pipe.PIPE_WAIT
        if hasattr(win32pipe, "PIPE_REJECT_REMOTE_CLIENTS"):
            pipe_mode |= win32pipe.PIPE_REJECT_REMOTE_CLIENTS

        while not self._stop_event.is_set():
            pipe = win32pipe.CreateNamedPipe(
                self.pipe_name,
                win32pipe.PIPE_ACCESS_DUPLEX,
                pipe_mode,
                win32pipe.PIPE_UNLIMITED_INSTANCES,
                MAX_IPC_BYTES,
                MAX_IPC_BYTES,
                5000,
                self._sa,
            )
            try:
                win32pipe.ConnectNamedPipe(pipe, None)
                if self._stop_event.is_set():
                    break
                _, raw = win32file.ReadFile(pipe, MAX_IPC_BYTES)
                try:
                    req = json.loads(raw.decode("utf-8"))
                    result = _dispatch_request(self.worker, req)
                    resp = {"ok": True, "result": result}
                except WorkerError as exc:
                    resp = {"ok": False, "code": exc.failure.name, "message": exc.failure.value}
                except Exception:
                    resp = {"ok": False, "code": WorkerFailure.INTERNAL.name, "message": WorkerFailure.INTERNAL.value}
                win32file.WriteFile(pipe, json.dumps(resp).encode("utf-8"))
            except pywintypes.error:
                pass
            finally:
                try:
                    win32pipe.DisconnectNamedPipe(pipe)
                except pywintypes.error:
                    pass
                win32file.CloseHandle(pipe)


class WorkerPipeClient:
    """Synchronous same-user Named Pipe client for MCP adapter and CLI."""

    def __init__(self, pipe_name: str):
        if os.name != "nt" or not pipe_name.startswith(r"\\.\pipe\leafray_"):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        self.pipe_name = pipe_name

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = json.dumps({"method": method, "params": params or {}}).encode("utf-8")
        if len(payload) > MAX_IPC_BYTES:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        try:
            win32pipe.WaitNamedPipe(self.pipe_name, 3000)
            handle = win32file.CreateFile(
                self.pipe_name,
                win32file.GENERIC_READ | win32file.GENERIC_WRITE,
                0,
                None,
                win32file.OPEN_EXISTING,
                0,
                None,
            )
        except pywintypes.error:
            raise WorkerError(WorkerFailure.DATABASE_ERROR) from None
        try:
            win32pipe.SetNamedPipeHandleState(handle, win32pipe.PIPE_READMODE_MESSAGE, None, None)
            win32file.WriteFile(handle, payload)
            _, raw = win32file.ReadFile(handle, MAX_IPC_BYTES)
        finally:
            win32file.CloseHandle(handle)
        resp = json.loads(raw.decode("utf-8"))
        if not resp.get("ok"):
            code = resp.get("code", "INTERNAL")
            failure = WorkerFailure.__members__.get(code, WorkerFailure.INTERNAL)
            raise WorkerError(failure)
        return resp["result"]
