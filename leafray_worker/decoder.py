"""Launch the pinned codecs in a capability-free Windows AppContainer and Job Object."""

import asyncio
from contextlib import ExitStack, contextmanager
import ctypes as ct
from ctypes import wintypes as w
import hashlib
import msvcrt
import os
from pathlib import Path
import struct
import subprocess
import time

import pywintypes
import win32api
import win32con
import win32event
import win32job
import win32pipe
import win32process

from .control_runtime import record_pinned_codec
from .errors import WorkerError, WorkerFailure
from .local_files import locked_reader

BIN = (Path(os.environ["LOCALAPPDATA"]) / "Microsoft/WinGet/Packages"
       / "Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.1-full_build/bin")
PINS = {
    "ffmpeg": "3ab4a9c404504ebff6662d6a48661db952f88ee7fb7d5949a711cad7a763b2cf",
    "ffprobe": "ff181a5b52664aae7a9f673c3a718440706b33511e8a3e38064ff4f21f1a7bed",
}
DEFAULT_JOB_MEMORY_BYTES = 768 * 1024 ** 2
RENDER_JOB_MEMORY_BYTES = 2560 * 1024 ** 2
DEFAULT_CPU_LIMIT_SECONDS = 60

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
    _fields_ = [
        ("cb", w.DWORD), ("reserved", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR),
        ("x", w.DWORD), ("y", w.DWORD), ("width", w.DWORD), ("height", w.DWORD),
        ("cols", w.DWORD), ("rows", w.DWORD), ("fill", w.DWORD), ("flags", w.DWORD),
        ("show", w.WORD), ("cbReserved2", w.WORD), ("lpReserved2", _ptr),
        ("stdin", w.HANDLE), ("stdout", w.HANDLE), ("stderr", w.HANDLE), ("attributes", _ptr),
    ]


class Process(ct.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE),
                ("pid", w.DWORD), ("tid", w.DWORD)]


class Capabilities(ct.Structure):
    _fields_ = [("sid", _ptr), ("capabilities", _ptr), ("count", w.DWORD), ("reserved", w.DWORD)]


def _checked(ok):
    if not ok:
        raise ct.WinError(ct.get_last_error())


@contextmanager
def _launch(
    executable,
    args,
    stdin,
    stdout,
    stderr,
    cwd,
    *,
    extra_inputs=(),
    memory_limit_bytes=DEFAULT_JOB_MEMORY_BYTES,
    cpu_limit_seconds=DEFAULT_CPU_LIMIT_SECONDS,
    stats=None,
):
    # Attach the job, explicit handle list, CRT fd block (for fd:3..N), and lowbox token at creation.
    with ExitStack() as stack:
        job = win32job.CreateJobObject(None, "")
        stack.callback(job.Close)
        limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
        basic = limits["BasicLimitInformation"]
        basic.update(
            ActiveProcessLimit=1,
            PerJobUserTimeLimit=cpu_limit_seconds * 10_000_000,
            LimitFlags=(
                win32job.JOB_OBJECT_LIMIT_ACTIVE_PROCESS
                | win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                | win32job.JOB_OBJECT_LIMIT_JOB_MEMORY
                | win32job.JOB_OBJECT_LIMIT_JOB_TIME
            ),
        )
        limits["JobMemoryLimit"] = memory_limit_bytes
        win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)

        current = win32api.GetCurrentProcess()
        fd_specs = [(stdin, True), (stdout, False), (stderr, False), *[(f, True) for f in extra_inputs]]
        count = len(fd_specs)
        handles = (w.HANDLE * count)()
        dup_ints = []
        for idx, (file_obj, is_read) in enumerate(fd_specs):
            dup = win32api.DuplicateHandle(
                current,
                msvcrt.get_osfhandle(file_obj.fileno()),
                current,
                win32con.GENERIC_READ if is_read else win32con.GENERIC_WRITE,
                True,
                0,
            )
            stack.callback(dup.Close)
            handles[idx] = int(dup)
            dup_ints.append(int(dup))

        reserved_buf = None
        cb_reserved2 = 0
        lp_reserved2 = None
        if extra_inputs:
            # Windows CRT _pioinfo inheritance layout: int32 count + N flag bytes + N uint64 handles.
            reserved_bytes = (
                struct.pack("<I", count)
                + bytes([0x01] * count)
                + struct.pack(f"<{count}Q", *dup_ints)
            )
            reserved_buf = ct.create_string_buffer(reserved_bytes)
            cb_reserved2 = len(reserved_bytes)
            lp_reserved2 = ct.addressof(reserved_buf)

        startup = Startup(
            cb=ct.sizeof(Startup),
            desktop="",
            flags=win32con.STARTF_USESTDHANDLES,
            cbReserved2=cb_reserved2,
            lpReserved2=lp_reserved2,
            stdin=dup_ints[0],
            stdout=dup_ints[1],
            stderr=dup_ints[2],
        )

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
        record_pinned_codec(executable.stem)
        try:
            yield process.process
        finally:
            if stats is not None:
                try:
                    info = win32job.QueryInformationJobObject(
                        job, win32job.JobObjectExtendedLimitInformation
                    )
                    stats["peak_job_memory_bytes"] = int(info.get("PeakJobMemoryUsed", 0))
                    stats["peak_process_memory_bytes"] = int(info.get("PeakProcessMemoryUsed", 0))
                except pywintypes.error:
                    pass
            win32job.TerminateJobObject(job, 1)
            win32event.WaitForSingleObject(process.process, 3000)
            win32api.CloseHandle(process.process)


def _verify_and_read_pinned(executable: Path, tool: str) -> None:
    with locked_reader(executable) as image:
        if hashlib.file_digest(image, "sha256").hexdigest() != PINS[tool]:
            raise WorkerError(WorkerFailure.DENIED)


async def run_codec_multi(
    tool,
    args,
    inputs,
    output,
    *,
    limit,
    cancel=None,
    timeout=60,
    memory_limit_bytes=DEFAULT_JOB_MEMORY_BYTES,
    cpu_limit_seconds=DEFAULT_CPU_LIMIT_SECONDS,
    total_duration_us=0,
    on_progress=None,
    use_stdin_for_single=False,
    stats=None,
    on_stderr_line=None,
):
    """Run pinned codec in AppContainer with inherited input handles (fd:0 or fd:3..N)."""
    if tool not in PINS:
        raise WorkerError(WorkerFailure.INVALID_INPUT)
    executable = BIN / (tool + ".exe")
    try:
        await asyncio.to_thread(_verify_and_read_pinned, executable, tool)
        read_fd, write_fd = os.pipe()
        err_read_fd = err_write_fd = None
        if on_progress is not None or on_stderr_line is not None:
            err_read_fd, err_write_fd = os.pipe()
        with ExitStack() as stack:
            reader = stack.enter_context(os.fdopen(read_fd, "rb", buffering=0))
            writer = stack.enter_context(os.fdopen(write_fd, "wb", buffering=0))
            if err_read_fd is not None and err_write_fd is not None:
                err_reader = stack.enter_context(os.fdopen(err_read_fd, "rb", buffering=0))
                err_writer = stack.enter_context(os.fdopen(err_write_fd, "wb", buffering=0))
                err_pipe = msvcrt.get_osfhandle(err_reader.fileno())
            else:
                err_reader = None
                err_writer = stack.enter_context(open(os.devnull, "wb"))
                err_pipe = None

            for f in inputs:
                f.seek(0)
            if use_stdin_for_single and len(inputs) == 1:
                stdin_file = inputs[0]
                extra_inputs = ()
            else:
                stdin_file = stack.enter_context(open(os.devnull, "rb"))
                extra_inputs = tuple(inputs)

            t0 = time.monotonic()
            with _launch(
                executable,
                args,
                stdin_file,
                writer,
                err_writer,
                executable.parent,
                extra_inputs=extra_inputs,
                memory_limit_bytes=memory_limit_bytes,
                cpu_limit_seconds=cpu_limit_seconds,
                stats=stats,
            ) as proc:
                pipe = msvcrt.get_osfhandle(reader.fileno())
                deadline = t0 + timeout
                total = 0
                err_total = 0
                err_buf = b""
                last_pct = -1.0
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

                    err_avail = 0
                    if err_reader is not None and err_pipe is not None:
                        err_avail = win32pipe.PeekNamedPipe(err_pipe, 0)[1]
                        if err_avail:
                            err_chunk = err_reader.read(min(err_avail, 16 * 1024))
                            err_total += len(err_chunk)
                            if on_stderr_line is not None and err_total > 8 * 1024 ** 2:
                                raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
                            err_buf += err_chunk
                            while b"\n" in err_buf:
                                line, err_buf = err_buf.split(b"\n", 1)
                                if on_stderr_line is not None:
                                    on_stderr_line(line.rstrip(b"\r"))
                                text = line.decode("utf-8", "replace").strip()
                                if on_progress is not None and text.startswith("out_time_us=") and total_duration_us > 0:
                                    try:
                                        us = int(text.split("=", 1)[1])
                                        pct = max(0.0, min(0.95, us / total_duration_us))
                                        if pct - last_pct >= 0.1:
                                            last_pct = pct
                                            await on_progress(pct, "rendering")
                                    except ValueError:
                                        pass
                            if len(err_buf) > 64 * 1024:
                                raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)

                    if not available and not err_avail and ended:
                        if stats is not None:
                            stats["elapsed_seconds"] = round(time.monotonic() - t0, 4)
                            stats["output_bytes"] = total
                        if win32process.GetExitCodeProcess(proc):
                            raise WorkerError(WorkerFailure.TASK_FAILED)
                        return
                    if not available and not err_avail:
                        await asyncio.sleep(0.002)
    except (OSError, pywintypes.error):
        raise WorkerError(WorkerFailure.DENIED) from None


async def run_codec(tool, args, source, output, *, limit, cancel=None, timeout=45):
    """Single-input backwards-compatible wrapper using stdin (fd:0)."""
    return await run_codec_multi(
        tool,
        args,
        [source] if source is not None else [],
        output,
        limit=limit,
        cancel=cancel,
        timeout=timeout,
        use_stdin_for_single=True,
    )
