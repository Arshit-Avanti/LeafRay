"""Same-user Windows Named Pipe IPC server and client with overlapped deadlines and server identity checks."""

from concurrent.futures import ThreadPoolExecutor
import ctypes as ct
from ctypes import wintypes as w
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import threading
import time
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
import pywintypes
import win32api
import win32con
import win32event
import win32file
import win32pipe
import win32security

from .errors import WorkerError, WorkerFailure, audit_event
from .composition import AssetId
from .footage import AnalysisId, AnalysisSection, analysis_page
from .worker import LeafRayWorker

MAX_IPC_BYTES = 64 * 1024
DEFAULT_IPC_TIMEOUT_MS = 5000
FILE_FLAG_FIRST_PIPE_INSTANCE = 0x00080000

_kernel32 = ct.WinDLL("kernel32", use_last_error=True)
_get_pipe_server_pid = _kernel32.GetNamedPipeServerProcessId
_get_pipe_server_pid.argtypes = [w.HANDLE, ct.POINTER(w.DWORD)]
_get_pipe_server_pid.restype = w.BOOL

_query_image_name = _kernel32.QueryFullProcessImageNameW
_query_image_name.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ct.POINTER(w.DWORD)]
_query_image_name.restype = w.BOOL

_cancel_io_ex = _kernel32.CancelIoEx
_cancel_io_ex.argtypes = [w.HANDLE, w.LPVOID]
_cancel_io_ex.restype = w.BOOL

Identifier = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[a-z][a-z0-9-]*$")]
GrantId = Annotated[str, Field(min_length=1, max_length=64)]
TokenStr = Annotated[str, Field(min_length=1, max_length=256)]
JobId = Annotated[str, Field(min_length=5, max_length=40, pattern=r"^job-[a-f0-9]+$")]
TimelineId = Annotated[str, Field(min_length=5, max_length=32, pattern=r"^tl-[a-f0-9]{16}$")]


class StrictIPCModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ChallengeParams(StrictIPCModel):
    nonce: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class EmptyParams(StrictIPCModel):
    pass


class ProjectStatusParams(StrictIPCModel):
    grant_id: GrantId
    token: TokenStr
    project_id: Identifier


class AdvanceRevisionParams(StrictIPCModel):
    grant_id: GrantId
    token: TokenStr
    project_id: Identifier
    expected_revision: int = Field(ge=1)
    summary: str = Field(min_length=1, max_length=240)


class JobSubmitParams(StrictIPCModel):
    grant_id: GrantId
    token: TokenStr
    project_id: Identifier
    task_type: Literal["noop_echo"]
    payload: dict[str, Any]
    priority: int = Field(default=50, ge=0, le=100)
    max_attempts: int = Field(default=3, ge=1, le=10)
    retry_delay_seconds: float = Field(default=0.2, ge=0.0, le=86400.0)
    timeout_seconds: float = Field(default=30.0, gt=0.0, le=3600.0)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=80)
    depends_on: list[JobId] | None = Field(default=None, max_length=20)
    expected_revision: int | None = Field(default=None, ge=1)


class JobLookupParams(StrictIPCModel):
    grant_id: GrantId
    token: TokenStr
    project_id: Identifier
    job_id: JobId


class JobListParams(StrictIPCModel):
    grant_id: GrantId
    token: TokenStr
    project_id: Identifier
    status: str | None = Field(default=None, max_length=32)
    limit: int = Field(default=50, ge=1, le=100)


class TimelineLookupParams(StrictIPCModel):
    grant_id: GrantId
    token: TokenStr
    project_id: Identifier
    timeline_id: TimelineId


class FootageListParams(ProjectStatusParams):
    asset_id: AssetId
    limit: int = Field(default=20, ge=1, le=50)
    offset: int = Field(default=0, ge=0, le=100_000)


class FootageReadParams(ProjectStatusParams):
    analysis_id: AnalysisId
    section: AnalysisSection = "summary"
    limit: int = Field(default=24, ge=1, le=32)
    offset: int = Field(default=0, ge=0, le=100_000)


class IPCEnvelope(StrictIPCModel):
    method: str = Field(min_length=1, max_length=40)
    params: dict[str, Any] = Field(default_factory=dict)


def _current_user_sid() -> Any:
    token = win32security.OpenProcessToken(
        win32api.GetCurrentProcess(), win32security.TOKEN_QUERY
    )
    try:
        return win32security.GetTokenInformation(token, win32security.TokenUser)[0]
    finally:
        win32api.CloseHandle(token)


def _current_user_security_attributes() -> win32security.SECURITY_ATTRIBUTES:
    """Build a DACL granting pipe access strictly to the current Windows user SID."""
    user_sid = _current_user_sid()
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


def _verify_pipe_server_process(
    pipe_handle: Any,
    *,
    expected_pid: int | None = None,
    expected_image: str | None = None,
) -> int:
    """Verify the Named Pipe server PID belongs to the current user (and expected PID/image if set)."""
    pid = w.DWORD()
    if not _get_pipe_server_pid(int(pipe_handle), ct.byref(pid)) or pid.value == 0:
        raise WorkerError(WorkerFailure.UNAUTHORIZED)
    server_pid = int(pid.value)
    if expected_pid is not None and server_pid != expected_pid:
        raise WorkerError(WorkerFailure.UNAUTHORIZED)

    proc = win32api.OpenProcess(0x1000, False, server_pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    try:
        proc_tok = win32security.OpenProcessToken(int(proc), win32security.TOKEN_QUERY)
        try:
            server_sid = win32security.GetTokenInformation(proc_tok, win32security.TokenUser)[0]
        finally:
            win32api.CloseHandle(proc_tok)
        if server_sid != _current_user_sid():
            raise WorkerError(WorkerFailure.UNAUTHORIZED)

        buf = ct.create_unicode_buffer(32768)
        size = w.DWORD(len(buf))
        if not _query_image_name(int(proc), 0, buf, ct.byref(size)):
            raise WorkerError(WorkerFailure.UNAUTHORIZED)
        image_path = buf.value
        if expected_image is not None and image_path.lower() != expected_image.lower():
            raise WorkerError(WorkerFailure.UNAUTHORIZED)
    finally:
        win32api.CloseHandle(proc)
    return server_pid


def _overlapped_read(handle: Any, max_bytes: int, timeout_ms: int) -> bytes:
    ev = win32event.CreateEvent(None, True, False, None)
    try:
        ov = pywintypes.OVERLAPPED()
        ov.hEvent = ev
        buf = win32file.AllocateReadBuffer(max_bytes)
        rc, _ = win32file.ReadFile(handle, buf, ov)
        if rc == 997:  # ERROR_IO_PENDING
            wait = win32event.WaitForSingleObject(ev, timeout_ms)
            if wait != win32event.WAIT_OBJECT_0:
                _cancel_io_ex(int(handle), None)
                win32event.WaitForSingleObject(ev, 50)
                raise WorkerError(WorkerFailure.TASK_TIMEOUT)
        nbytes = win32file.GetOverlappedResult(handle, ov, False)
        return bytes(buf[:nbytes])
    finally:
        win32api.CloseHandle(ev)


def _overlapped_write(handle: Any, data: bytes, timeout_ms: int) -> None:
    ev = win32event.CreateEvent(None, True, False, None)
    try:
        ov = pywintypes.OVERLAPPED()
        ov.hEvent = ev
        rc, _ = win32file.WriteFile(handle, data, ov)
        if rc == 997:  # ERROR_IO_PENDING
            wait = win32event.WaitForSingleObject(ev, timeout_ms)
            if wait != win32event.WAIT_OBJECT_0:
                _cancel_io_ex(int(handle), None)
                win32event.WaitForSingleObject(ev, 50)
                raise WorkerError(WorkerFailure.TASK_TIMEOUT)
        written = win32file.GetOverlappedResult(handle, ov, False)
        if written != len(data):
            raise WorkerError(WorkerFailure.DATABASE_ERROR)
    finally:
        win32api.CloseHandle(ev)


def _dispatch_request(
    worker: LeafRayWorker,
    req: dict[str, Any],
    *,
    server_auth_key: bytes | None = None,
) -> dict[str, Any]:
    """Dispatch a single strictly validated JSON IPC request to LeafRayWorker."""
    try:
        envelope = IPCEnvelope.model_validate(req)
    except ValidationError:
        raise WorkerError(WorkerFailure.INVALID_INPUT) from None

    method = envelope.method
    raw_params = envelope.params

    if method == "ipc_challenge":
        try:
            p = ChallengeParams.model_validate(raw_params)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        pid = os.getpid()
        proof = ""
        if server_auth_key is not None:
            msg = f"{p.nonce}|{pid}|{worker.worker_id}".encode("utf-8")
            proof = hmac.new(server_auth_key, msg, hashlib.sha256).hexdigest()
        return {"worker_id": worker.worker_id, "pid": pid, "proof": proof}

    if method == "worker_health":
        try:
            EmptyParams.model_validate(raw_params)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        return worker.health()

    if method == "project_status":
        try:
            p = ProjectStatusParams.model_validate(raw_params)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        return worker.client_project_status(
            grant_id=p.grant_id, token=p.token, project_id=p.project_id
        )

    if method == "project_advance_revision":
        try:
            p = AdvanceRevisionParams.model_validate(raw_params)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        return worker.client_advance_revision(
            grant_id=p.grant_id,
            token=p.token,
            project_id=p.project_id,
            expected_revision=p.expected_revision,
            summary=p.summary,
        )

    if method == "job_submit":
        if raw_params.get("task_type") in ("synthetic_probe", "synthetic_preview", "local_render", "timeline_render",
                                           "footage_analysis", "production_render"):
            # Fixture-only and media-store handlers require operator-controlled storage.
            raise WorkerError(WorkerFailure.DENIED)
        try:
            p = JobSubmitParams.model_validate(raw_params)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        return worker.client_submit_job(
            grant_id=p.grant_id,
            token=p.token,
            project_id=p.project_id,
            task_type=p.task_type,
            payload=p.payload,
            priority=p.priority,
            max_attempts=p.max_attempts,
            retry_delay_seconds=p.retry_delay_seconds,
            timeout_seconds=p.timeout_seconds,
            idempotency_key=p.idempotency_key,
            depends_on=p.depends_on,
            expected_revision=p.expected_revision,
        )

    if method == "job_status":
        try:
            p = JobLookupParams.model_validate(raw_params)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        return worker.client_job_status(
            grant_id=p.grant_id, token=p.token, project_id=p.project_id, job_id=p.job_id
        )

    if method == "job_list":
        try:
            p = JobListParams.model_validate(raw_params)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        return {
            "jobs": worker.client_job_list(
                grant_id=p.grant_id,
                token=p.token,
                project_id=p.project_id,
                status=p.status,
                limit=p.limit,
            )
        }

    if method == "job_cancel":
        try:
            p = JobLookupParams.model_validate(raw_params)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        return worker.client_cancel_job(
            grant_id=p.grant_id, token=p.token, project_id=p.project_id, job_id=p.job_id
        )

    if method == "timeline_list":
        try:
            p = ProjectStatusParams.model_validate(raw_params)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        return {
            "timelines": worker.client_timeline_list(
                grant_id=p.grant_id, token=p.token, project_id=p.project_id
            )
        }

    if method == "timeline_status":
        try:
            p = TimelineLookupParams.model_validate(raw_params)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        return worker.client_timeline_get(
            grant_id=p.grant_id, token=p.token, project_id=p.project_id, timeline_id=p.timeline_id
        )

    if method == "footage_list":
        try:
            p = FootageListParams.model_validate(raw_params)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        return {"analyses": worker.client_footage_list(**p.model_dump())}

    if method == "footage_read":
        try:
            p = FootageReadParams.model_validate(raw_params)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        report = worker.client_footage_get(grant_id=p.grant_id, token=p.token, project_id=p.project_id,
                                           analysis_id=p.analysis_id)
        return analysis_page(report, p.section, p.offset, p.limit)

    raise WorkerError(WorkerFailure.INVALID_INPUT)


class WorkerPipeServer:
    """Overlapped, concurrent same-user Named Pipe server exposing LeafRayWorker over local IPC."""

    def __init__(
        self,
        worker: LeafRayWorker,
        pipe_name: str,
        *,
        server_auth_key: bytes | None = None,
        timeout_ms: int = DEFAULT_IPC_TIMEOUT_MS,
        max_workers: int = 8,
    ):
        if os.name != "nt" or not pipe_name.startswith(r"\\.\pipe\leafray_"):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        self.worker = worker
        self.pipe_name = pipe_name
        self.server_auth_key = server_auth_key if server_auth_key is not None else secrets.token_bytes(32)
        self.timeout_ms = timeout_ms
        self.max_workers = max_workers
        self._stop_event = threading.Event()
        self._stop_win_event = win32event.CreateEvent(None, True, False, None)
        self._thread: threading.Thread | None = None
        self._pool: ThreadPoolExecutor | None = None
        self._sa = _current_user_security_attributes()
        self._first_pipe: Any = None

    def _create_instance(self, *, first: bool) -> Any:
        open_mode = win32pipe.PIPE_ACCESS_DUPLEX | win32file.FILE_FLAG_OVERLAPPED
        if first:
            open_mode |= FILE_FLAG_FIRST_PIPE_INSTANCE
        pipe_mode = win32pipe.PIPE_TYPE_MESSAGE | win32pipe.PIPE_READMODE_MESSAGE | win32pipe.PIPE_WAIT
        if hasattr(win32pipe, "PIPE_REJECT_REMOTE_CLIENTS"):
            pipe_mode |= win32pipe.PIPE_REJECT_REMOTE_CLIENTS
        return win32pipe.CreateNamedPipe(
            self.pipe_name,
            open_mode,
            pipe_mode,
            win32pipe.PIPE_UNLIMITED_INSTANCES,
            MAX_IPC_BYTES,
            MAX_IPC_BYTES,
            self.timeout_ms,
            self._sa,
        )

    def start(self) -> None:
        if self._thread is not None:
            return
        try:
            self._first_pipe = self._create_instance(first=True)
        except pywintypes.error:
            raise WorkerError(WorkerFailure.WORKER_BUSY) from None
        self._pool = ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="leafray-ipc")
        self._thread = threading.Thread(target=self._serve_loop, daemon=True)
        self._thread.start()
        audit_event("ipc_pipe_started")

    def stop(self) -> None:
        self._stop_event.set()
        win32event.SetEvent(self._stop_win_event)
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None
        if self._pool is not None:
            self._pool.shutdown(wait=True, cancel_futures=False)
            self._pool = None
        if self._first_pipe is not None:
            try:
                win32file.CloseHandle(self._first_pipe)
            except pywintypes.error:
                pass
            self._first_pipe = None
        if self._stop_win_event is not None:
            try:
                win32api.CloseHandle(self._stop_win_event)
            except pywintypes.error:
                pass
            self._stop_win_event = None
        audit_event("ipc_pipe_stopped")

    def _handle_client(self, pipe: Any) -> None:
        try:
            # Handle up to 2 message exchanges per connection (optional ipc_challenge + method call).
            for _ in range(2):
                try:
                    raw = _overlapped_read(pipe, MAX_IPC_BYTES, self.timeout_ms)
                except (pywintypes.error, WorkerError):
                    break
                if not raw:
                    break
                try:
                    req = json.loads(raw.decode("utf-8"))
                    result = _dispatch_request(self.worker, req, server_auth_key=self.server_auth_key)
                    resp = {"ok": True, "result": result}
                    method = req.get("method")
                except WorkerError as exc:
                    resp = {"ok": False, "code": exc.failure.name, "message": exc.failure.value}
                    method = None
                except Exception:
                    resp = {"ok": False, "code": WorkerFailure.INTERNAL.name, "message": WorkerFailure.INTERNAL.value}
                    method = None
                encoded = json.dumps(resp).encode("utf-8")
                if len(encoded) > MAX_IPC_BYTES:
                    encoded = json.dumps(
                        {"ok": False, "code": WorkerFailure.RESOURCE_BLOCKED.name, "message": WorkerFailure.RESOURCE_BLOCKED.value}
                    ).encode("utf-8")
                _overlapped_write(pipe, encoded, self.timeout_ms)
                if method != "ipc_challenge":
                    break
        except (pywintypes.error, WorkerError):
            pass
        finally:
            # DisconnectNamedPipe can discard a completed write before the client
            # drains it. Each connection owns its instance, so close it directly.
            try:
                win32file.CloseHandle(pipe)
            except pywintypes.error:
                pass

    def _serve_loop(self) -> None:
        next_pipe = self._first_pipe
        self._first_pipe = None
        try:
            while not self._stop_event.is_set():
                pipe = next_pipe if next_pipe is not None else self._create_instance(first=False)
                next_pipe = None
                connect_ev = win32event.CreateEvent(None, True, False, None)
                try:
                    ov = pywintypes.OVERLAPPED()
                    ov.hEvent = connect_ev
                    try:
                        rc = win32pipe.ConnectNamedPipe(pipe, ov)
                    except pywintypes.error as exc:
                        if exc.winerror == 535:  # ERROR_PIPE_CONNECTED
                            rc = 0
                        else:
                            raise
                    if rc == 997:  # ERROR_IO_PENDING
                        wait = win32event.WaitForMultipleObjects(
                            (self._stop_win_event, connect_ev), False, win32event.INFINITE
                        )
                        if wait == win32event.WAIT_OBJECT_0:
                            _cancel_io_ex(int(pipe), None)
                            win32event.WaitForSingleObject(connect_ev, 50)
                            win32file.CloseHandle(pipe)
                            break
                    if self._stop_event.is_set():
                        win32file.CloseHandle(pipe)
                        break
                    # Pre-create the next instance before dispatching so clients never see 0 listening pipes.
                    try:
                        next_pipe = self._create_instance(first=False)
                    except pywintypes.error:
                        next_pipe = None
                    assert self._pool is not None
                    self._pool.submit(self._handle_client, pipe)
                except pywintypes.error:
                    try:
                        win32file.CloseHandle(pipe)
                    except pywintypes.error:
                        pass
                finally:
                    win32api.CloseHandle(connect_ev)
        finally:
            if next_pipe is not None:
                try:
                    win32file.CloseHandle(next_pipe)
                except pywintypes.error:
                    pass


def write_endpoint_descriptor(
    endpoint_path: Path,
    *,
    pipe_name: str,
    pid: int,
    server_auth_key: bytes,
) -> Path:
    """Persist active IPC server endpoint identity and HMAC auth key atomically."""
    endpoint_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = endpoint_path.with_suffix(".tmp")
    payload = {
        "pipe_name": pipe_name,
        "expected_server_pid": pid,
        "server_auth_key_hex": server_auth_key.hex(),
    }
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp, endpoint_path)
    return endpoint_path


def read_endpoint_descriptor(endpoint_path: Path) -> dict[str, Any]:
    """Load and validate a worker endpoint descriptor."""
    try:
        data = json.loads(endpoint_path.read_text(encoding="utf-8"))
        pipe_name = data["pipe_name"]
        pid = int(data["expected_server_pid"])
        auth_hex = data["server_auth_key_hex"]
        if (
            not isinstance(pipe_name, str)
            or not pipe_name.startswith(r"\\.\pipe\leafray_")
            or pid <= 0
            or not isinstance(auth_hex, str)
            or len(auth_hex) != 64
        ):
            raise ValueError
        return {
            "pipe_name": pipe_name,
            "expected_server_pid": pid,
            "server_auth_key": bytes.fromhex(auth_hex),
        }
    except (OSError, KeyError, TypeError, ValueError):
        raise WorkerError(WorkerFailure.INVALID_INPUT) from None


def remove_endpoint_descriptor(endpoint_path: Path) -> None:
    try:
        endpoint_path.unlink(missing_ok=True)
    except OSError:
        pass


class WorkerPipeClient:
    """Overlapped same-user Named Pipe client verifying server identity before sending grants."""

    def __init__(
        self,
        pipe_name: str,
        *,
        expected_server_pid: int | None = None,
        expected_server_image: str | None = None,
        server_auth_key: bytes | None = None,
        timeout_ms: int = DEFAULT_IPC_TIMEOUT_MS,
    ):
        if os.name != "nt" or not pipe_name.startswith(r"\\.\pipe\leafray_"):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        self.pipe_name = pipe_name
        self.expected_server_pid = expected_server_pid
        self.expected_server_image = expected_server_image
        self.server_auth_key = server_auth_key
        self.timeout_ms = timeout_ms

    @classmethod
    def from_endpoint_file(
        cls,
        endpoint_path: Path,
        *,
        expected_server_image: str | None = None,
        timeout_ms: int = DEFAULT_IPC_TIMEOUT_MS,
    ) -> "WorkerPipeClient":
        info = read_endpoint_descriptor(endpoint_path)
        return cls(
            info["pipe_name"],
            expected_server_pid=info["expected_server_pid"],
            expected_server_image=expected_server_image,
            server_auth_key=info["server_auth_key"],
            timeout_ms=timeout_ms,
        )

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = json.dumps({"method": method, "params": params or {}}).encode("utf-8")
        if len(payload) > MAX_IPC_BYTES:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        connect_deadline = time.monotonic() + min(self.timeout_ms, 3000) / 1000.0
        not_found_deadline = time.monotonic() + 0.15
        handle = None
        while True:
            try:
                handle = win32file.CreateFile(
                    self.pipe_name,
                    win32file.GENERIC_READ | win32file.GENERIC_WRITE,
                    0,
                    None,
                    win32file.OPEN_EXISTING,
                    win32file.FILE_FLAG_OVERLAPPED,
                    None,
                )
                break
            except pywintypes.error as exc:
                now = time.monotonic()
                if exc.winerror == 231 and now < connect_deadline:  # ERROR_PIPE_BUSY
                    remaining_ms = max(1, int((connect_deadline - now) * 1000))
                    try:
                        win32pipe.WaitNamedPipe(self.pipe_name, min(remaining_ms, 200))
                    except pywintypes.error:
                        time.sleep(0.01)
                    continue
                if exc.winerror == 2 and now < not_found_deadline:  # Transient accept turnaround
                    time.sleep(0.01)
                    continue
                raise WorkerError(WorkerFailure.DATABASE_ERROR) from None

        try:
            win32pipe.SetNamedPipeHandleState(handle, win32pipe.PIPE_READMODE_MESSAGE, None, None)
            server_pid = _verify_pipe_server_process(
                handle,
                expected_pid=self.expected_server_pid,
                expected_image=self.expected_server_image,
            )
            if self.server_auth_key is not None and method != "ipc_challenge":
                nonce = secrets.token_urlsafe(18)
                challenge_req = json.dumps({"method": "ipc_challenge", "params": {"nonce": nonce}}).encode("utf-8")
                _overlapped_write(handle, challenge_req, self.timeout_ms)
                c_raw = _overlapped_read(handle, MAX_IPC_BYTES, self.timeout_ms)
                c_resp = json.loads(c_raw.decode("utf-8"))
                if not c_resp.get("ok"):
                    raise WorkerError(WorkerFailure.UNAUTHORIZED)
                c_res = c_resp["result"]
                expected_msg = f"{nonce}|{server_pid}|{c_res.get('worker_id', '')}".encode("utf-8")
                expected_proof = hmac.new(self.server_auth_key, expected_msg, hashlib.sha256).hexdigest()
                if not hmac.compare_digest(str(c_res.get("proof", "")), expected_proof):
                    raise WorkerError(WorkerFailure.UNAUTHORIZED)

            _overlapped_write(handle, payload, self.timeout_ms)
            raw = _overlapped_read(handle, MAX_IPC_BYTES, self.timeout_ms)
        except pywintypes.error:
            raise WorkerError(WorkerFailure.DATABASE_ERROR) from None
        finally:
            win32file.CloseHandle(handle)

        resp = json.loads(raw.decode("utf-8"))
        if not resp.get("ok"):
            code = resp.get("code", "INTERNAL")
            failure = WorkerFailure.__members__.get(code, WorkerFailure.INTERNAL)
            raise WorkerError(failure)
        return resp["result"]
