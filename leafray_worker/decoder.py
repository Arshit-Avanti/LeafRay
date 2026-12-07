"""Launch the pinned codecs in a capability-free Windows AppContainer and Job Object."""

import asyncio
from contextlib import ExitStack, contextmanager
import ctypes as ct
from ctypes import wintypes as w
import hashlib
import msvcrt
import os
from pathlib import Path
import subprocess
import time

import pywintypes
import win32api
import win32con
import win32event
import win32file
import win32job
import win32pipe
import win32process

from .errors import WorkerError, WorkerFailure
from .local_files import locked_reader

BIN = (Path(os.environ["LOCALAPPDATA"]) / "Microsoft/WinGet/Packages"
       / "Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.1-full_build/bin")
PINS = {
    "ffmpeg": "3ab4a9c404504ebff6662d6a48661db952f88ee7fb7d5949a711cad7a763b2cf",
    "ffprobe": "ff181a5b52664aae7a9f673c3a718440706b33511e8a3e38064ff4f21f1a7bed",
}
_kernel = ct.WinDLL("kernel32", use_last_error=True)
_ptr = ct.c_void_p
_size = ct.c_size_t


def _api(name, args, result=w.BOOL):
    fn = getattr(_kernel, name)
    fn.argtypes, fn.restype = args, result
    return fn


_init = _api("InitializeProcThreadAttributeList", [_ptr, w.DWORD, w.DWORD, ct.POINTER(_size)])
_update = _api("UpdateProcThreadAttribute", [_ptr, w.DWORD, _size, _ptr, _size, _ptr, _ptr])
_delete = _api("DeleteProcThreadAttributeList", [_ptr], None)
_create = _api("CreateProcessW", [w.LPCWSTR, w.LPWSTR, _ptr, _ptr, w.BOOL, w.DWORD,
                                  _ptr, w.LPCWSTR, _ptr, _ptr])
_derive = ct.WinDLL("userenv").DeriveAppContainerSidFromAppContainerName
_derive.argtypes, _derive.restype = [w.LPCWSTR, ct.POINTER(_ptr)], ct.c_long
_free_sid = ct.WinDLL("advapi32").FreeSid
_free_sid.argtypes, _free_sid.restype = [_ptr], _ptr


def setup_decoder_profile():
    """Explicit operator setup. Windows stores this zero-capability profile per user."""
    create_profile = ct.WinDLL("userenv").CreateAppContainerProfile
    create_profile.argtypes = [w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, _ptr, w.DWORD, ct.POINTER(_ptr)]
    create_profile.restype = ct.c_long
    sid = _ptr()
    result = create_profile("LeafRay.LocalDecoder", "LeafRay Local Decoder",
                            "Local media processing", None, 0, ct.byref(sid))
    if result == 0:
        _free_sid(sid)
    elif result & 0xffffffff != 0x800700b7:  # HRESULT_FROM_WIN32(ERROR_ALREADY_EXISTS)
        raise WorkerError(WorkerFailure.DENIED)


class Startup(ct.Structure):
    _fields_ = [("cb", w.DWORD), ("reserved", w.LPWSTR), ("desktop", w.LPWSTR),
                ("title", w.LPWSTR)] + [(n, w.DWORD) for n in
                ("x", "y", "width", "height", "cols", "rows", "fill", "flags")] + [
                ("show", w.WORD), ("reserved_size", w.WORD), ("reserved2", _ptr),
                ("stdin", w.HANDLE), ("stdout", w.HANDLE), ("stderr", w.HANDLE),
                ("attributes", _ptr)]


class Process(ct.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE),
                ("pid", w.DWORD), ("tid", w.DWORD)]


class Capabilities(ct.Structure):
    _fields_ = [("sid", _ptr), ("capabilities", _ptr), ("count", w.DWORD), ("reserved", w.DWORD)]


def _checked(ok):
    if not ok:
        raise ct.WinError(ct.get_last_error())


@contextmanager
def _launch(executable, args, stdin, stdout, stderr, cwd):
    # Attach the job and lowbox token at creation, including during worker death.
    with ExitStack() as stack:
        job = win32job.CreateJobObject(None, "")
        stack.callback(job.Close)
        limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
        basic = limits["BasicLimitInformation"]
        basic.update(ActiveProcessLimit=1, PerJobUserTimeLimit=60 * 10_000_000,
                     LimitFlags=(win32job.JOB_OBJECT_LIMIT_ACTIVE_PROCESS |
                                 win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE |
                                 win32job.JOB_OBJECT_LIMIT_JOB_MEMORY | win32job.JOB_OBJECT_LIMIT_JOB_TIME))
        limits["JobMemoryLimit"] = 768 * 1024 ** 2
        win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)

        startup = Startup(cb=ct.sizeof(Startup), desktop="", flags=win32con.STARTF_USESTDHANDLES)
        handles = (w.HANDLE * 3)()
        current = win32api.GetCurrentProcess()
        for idx, (name, file) in enumerate(zip(("stdin", "stdout", "stderr"), (stdin, stdout, stderr))):
            dup = win32api.DuplicateHandle(current, msvcrt.get_osfhandle(file.fileno()), current,
                                           win32con.GENERIC_READ if name == "stdin" else win32con.GENERIC_WRITE, True, 0)
            stack.callback(dup.Close)
            setattr(startup, name, int(dup))
            handles[idx] = int(dup)
        jobs = (w.HANDLE * 1)(int(job))
        attributes_to_set = [(0x20002, handles), (0x2000D, jobs)]
        sid = _ptr()
        if _derive("LeafRay.LocalDecoder", ct.byref(sid)) != 0:
            raise WorkerError(WorkerFailure.DENIED)
        stack.callback(_free_sid, sid)
        caps = Capabilities(sid=sid)
        attributes_to_set.append((0x20009, caps))
        size = _size()
        _init(None, len(attributes_to_set), 0, ct.byref(size))
        attributes = ct.create_string_buffer(size.value)
        _checked(_init(attributes, len(attributes_to_set), 0, ct.byref(size)))
        stack.callback(_delete, attributes)
        for key, value in attributes_to_set:
            _checked(_update(attributes, 0, key, ct.byref(value), ct.sizeof(value), None, None))
        startup.attributes = ct.addressof(attributes)
        process = Process()
        command = ct.create_unicode_buffer(subprocess.list2cmdline([str(executable), *args]))
        system = win32api.GetSystemDirectory()
        # AppContainer creation requires LOCALAPPDATA in the env block; pass a non-existent placeholder
        # instead of leaking real user profile/temp paths into the sandboxed child.
        env = ct.create_unicode_buffer(
            f"LOCALAPPDATA=C:\\NonExistent\0PATH={system}\0SystemRoot={Path(system).parent}\0\0"
        )
        flags = 0x80000 | subprocess.CREATE_NO_WINDOW | 0x400  # extended startup + Unicode env
        _checked(_create(str(executable), command, None, None, True, flags, env, str(cwd),
                         ct.byref(startup), ct.byref(process)))
        win32api.CloseHandle(process.thread)
        try:
            yield process.process
        finally:
            win32job.TerminateJobObject(job, 1)
            win32event.WaitForSingleObject(process.process, 3000)
            win32api.CloseHandle(process.process)


def _verify_and_read_pinned(executable: Path, tool: str) -> None:
    with locked_reader(executable) as image:
        if hashlib.file_digest(image, "sha256").hexdigest() != PINS[tool]:
            raise WorkerError(WorkerFailure.DENIED)


async def run_codec(tool, args, source, output, *, limit, cancel=None, timeout=45):
    """Caller supplies validated, fixed argument templates and an already-open source."""
    if tool not in PINS:
        raise WorkerError(WorkerFailure.INVALID_INPUT)
    executable = BIN / (tool + ".exe")
    try:
        await asyncio.to_thread(_verify_and_read_pinned, executable, tool)
        read_fd, write_fd = os.pipe()
        with (os.fdopen(read_fd, "rb", buffering=0) as reader,
              os.fdopen(write_fd, "wb", buffering=0) as writer, open(os.devnull, "wb") as err):
            source.seek(0)
            with _launch(executable, args, source, writer, err, executable.parent) as proc:
                pipe = msvcrt.get_osfhandle(reader.fileno())
                deadline = time.monotonic() + timeout
                total = 0
                while True:
                    if cancel and cancel.is_set():
                        raise WorkerError(WorkerFailure.CANCELLED)
                    if time.monotonic() >= deadline:
                        raise WorkerError(WorkerFailure.TASK_TIMEOUT)
                    ended = win32event.WaitForSingleObject(proc, 0) == 0
                    available = win32pipe.PeekNamedPipe(pipe, 0)[1]
                    if available:
                        data = reader.read(min(available, 64 * 1024))
                        total += len(data)
                        if total > limit:
                            raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
                        output.write(data)
                    elif ended:
                        if win32process.GetExitCodeProcess(proc):
                            raise WorkerError(WorkerFailure.TASK_FAILED)
                        return
                    else:
                        await asyncio.sleep(0.002)
    except (OSError, pywintypes.error):
        raise WorkerError(WorkerFailure.DENIED) from None
